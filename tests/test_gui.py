"""PyQt5 GUI construction and page wiring, run headless via the offscreen platform."""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx  # noqa: E402
import pytest  # noqa: E402

pytest.importorskip("PyQt5")

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QPixmap  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from github_manager.app import AppContext  # noqa: E402
from github_manager.github.client import GitHubClient  # noqa: E402

TOKEN = "tok_alice_0000000000"


def _wait(app, predicate, timeout_ms: int = 5000) -> bool:
    deadline = time.monotonic() + timeout_ms / 1000
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(scope="module")
def context(tmp_path_factory, qapp):
    from tests.conftest import FakeGitHub, FakeKeyring

    github = FakeGitHub()
    ctx = AppContext(
        config_dir=tmp_path_factory.mktemp("gui") / "cfg",
        client=GitHubClient(transport=httpx.MockTransport(github.handler), sleep=lambda _s: None),
        keyring_backend=FakeKeyring(),
    )
    ctx.accounts.add_account(TOKEN)
    yield ctx
    ctx.close()


@pytest.fixture(scope="module")
def gui(qapp, context):
    from github_manager.gui import theme
    from github_manager.gui.main_window import MainWindow

    theme.apply(qapp, "dark")
    window = MainWindow(context)
    yield window
    window.close()


def test_gui_initialises_with_all_pages(gui, qapp):
    assert gui._current == "dashboard"
    for key in ("dashboard", "accounts", "repositories", "following", "activity", "settings"):
        gui.show_page(key)
        qapp.processEvents()
        assert key in gui._pages


def test_gui_reflects_accounts_added_via_services(gui, qapp):
    gui.show_page("dashboard")
    qapp.processEvents()
    gui.show_page("accounts")
    qapp.processEvents()
    assert [v.username for v in gui.accounts.list_accounts()] == ["alice"]
    assert gui._count_label.text() == "1 account"


def test_gui_service_proxies_point_at_shared_context(gui):
    assert gui.accounts is gui.ctx.accounts
    assert gui.stars is gui.ctx.stars
    assert gui.follows is gui.ctx.follows
    assert gui.database is gui.ctx.database


def test_gui_repository_and_follow_pages_load_accounts(gui, qapp):
    gui.show_page("repositories")
    qapp.processEvents()
    combo = gui._pages["repositories"]._account
    assert [combo.itemText(i) for i in range(combo.count())] == ["All accounts", "alice"]
    gui.show_page("following")
    qapp.processEvents()
    combo = gui._pages["following"]._account
    assert [combo.itemText(i) for i in range(combo.count())] == ["All accounts", "alice"]


def test_gui_accounts_search_and_status_filter(gui, qapp):
    page = gui._pages["accounts"]
    page._search.setText("zzz")
    qapp.processEvents()
    assert page._proxy.rowCount() == 0
    page._search.setText("ali")
    qapp.processEvents()
    assert page._proxy.rowCount() == 1
    page._search.setText("")


def test_gui_accounts_table_shows_avatar_pixmap(gui, qapp):
    page = gui._pages["accounts"]
    gui.show_page("accounts")
    qapp.processEvents()
    assert page._views and page._views[0].avatar_url
    pix = page._model.data(page._model.index(0, 0), Qt.DecorationRole)
    assert isinstance(pix, QPixmap) and not pix.isNull()
    proxy_pix = page._proxy.data(page._proxy.index(0, 0), Qt.DecorationRole)
    assert isinstance(proxy_pix, QPixmap) and not proxy_pix.isNull()


def test_gui_status_check_runs_in_worker_and_updates_labels(gui, qapp):
    dashboard = gui._pages["dashboard"]
    dashboard._repo_input.setText("octo/demo")
    dashboard.run_status_check()
    assert _wait(qapp, lambda: gui.star_label("alice") != "—")
    assert gui.star_label("alice") in ("Starred", "Not starred")
    assert gui.follow_label("alice") == "Unknown"


def test_gui_repository_lookup_and_star(gui, qapp):
    page = gui._pages["repositories"]
    gui.show_page("repositories")
    page._ref.setText("octo/demo")
    page.lookup()
    assert _wait(qapp, lambda: page._info is not None and page._statuses)
    assert page._info.full_name == "octo/demo"
    assert page._selected_accounts() == ["alice"]
    page._change(True)
    assert _wait(qapp, lambda: gui.star_label("alice") == "Starred")
    assert _wait(qapp, lambda: page._statuses and page._statuses[0].label == "Starred")


def test_gui_follow_lookup_and_follow(gui, qapp):
    page = gui._pages["following"]
    gui.show_page("following")
    page._target.setText("target")
    page.lookup()
    assert _wait(qapp, lambda: page._user is not None and page._statuses)
    assert page._user.username == "target"
    page._change(True)
    assert _wait(qapp, lambda: gui.follow_label("alice") == "Following")


def test_gui_latest_results_survive_reopen(gui, qapp, context):
    from github_manager.gui.main_window import MainWindow

    # Results recorded through `gui` were written to the DB; a new window reads them back.
    assert context.database.state_prefix("star:").get("alice") == "Starred"
    second = MainWindow(context)
    try:
        assert second.star_label("alice") == "Starred"
        assert second.follow_label("alice") == "Following"
    finally:
        second.close()


def test_gui_activity_lists_recorded_actions(gui, qapp):
    page = gui._pages["activity"]
    gui.show_page("activity")
    qapp.processEvents()
    assert page._model.rowCount() > 0
    assert any("star" == row[2] for row in page._model.rows())


def test_gui_theme_switch_rebuilds_without_error(gui, qapp):
    gui.show_page("settings")
    qapp.processEvents()
    gui._pages["settings"]._apply_theme("dark")
    qapp.processEvents()
    assert gui.ctx.settings.theme == "dark"
    assert "settings" in gui._pages
    gui._pages["settings"]._apply_theme("light")
    qapp.processEvents()
    assert gui.ctx.settings.theme == "light"


def test_gui_notifications_do_not_raise(gui, qapp):
    gui.notify("hello", "success")
    gui.notify("boom", "error")
    qapp.processEvents()


def test_gui_dialogs_construct(gui, qapp, context):
    from github_manager.gui.dialogs import ConfirmDialog, LoginMethodDialog, TokenDialog

    calls = []
    token_dialog = TokenDialog(gui, "Add", calls.append)
    token_dialog._submit()
    assert token_dialog._error.text() == "Paste a token first."
    token_dialog.entry.setText("ghp_test")
    token_dialog._submit()
    assert calls == ["ghp_test"]

    confirm = ConfirmDialog(gui, "Remove", "Sure?", on_confirm=lambda: calls.append("ok"))
    confirm._confirm()
    assert calls[-1] == "ok"

    choice = LoginMethodDialog(
        gui,
        on_oauth=lambda: calls.append("oauth"),
        on_token=lambda: calls.append("token"),
    )
    choice._choose_oauth()
    assert calls[-1] == "oauth"
