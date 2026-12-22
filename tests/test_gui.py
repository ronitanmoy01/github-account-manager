"""GUI construction and page wiring (skipped when Tk is unavailable)."""

from __future__ import annotations

import httpx
import pytest

pytest.importorskip("tkinter")

try:
    import customtkinter as ctk
except Exception:  # pragma: no cover - Tk DLL problems on some Windows builds
    pytest.skip("CustomTkinter/Tk unavailable", allow_module_level=True)

from github_manager.app import AppContext
from github_manager.github.client import GitHubClient

TOKEN = "tok_alice_0000000000"


@pytest.fixture(scope="module")
def gui(tmp_path_factory):
    # One Tk root per process: this Tk build cannot re-init after destroy().
    from tests.conftest import FakeGitHub, FakeKeyring

    try:
        ctk.CTk().destroy()
    except Exception:
        pytest.skip("No usable display for Tk")

    from github_manager.ui.app import GAMApp

    github = FakeGitHub()
    context = AppContext(
        config_dir=tmp_path_factory.mktemp("gui") / "cfg",
        client=GitHubClient(transport=httpx.MockTransport(github.handler), sleep=lambda _s: None),
        keyring_backend=FakeKeyring(),
    )
    context.accounts.add_account(TOKEN)
    app = GAMApp(context)
    app.update_idletasks()
    yield app
    try:
        app.destroy()
    except Exception:
        pass
    context.close()


def test_gui_initialises_with_all_pages(gui):
    assert gui._current == "dashboard"
    for key in ("dashboard", "accounts", "repositories", "follow", "activity", "settings"):
        gui.show_page(key)
        gui.update_idletasks()
        assert key in gui._pages


def test_gui_reflects_accounts_added_via_services(gui):
    gui.show_page("dashboard")
    gui.update_idletasks()
    gui.show_page("accounts")
    gui.update_idletasks()
    assert [v.username for v in gui.accounts.list_accounts()] == ["alice"]
    assert gui._count_label.cget("text") == "1 account"


def test_gui_service_proxies_point_at_shared_context(gui):
    assert gui.accounts is gui.ctx.accounts
    assert gui.stars is gui.ctx.stars
    assert gui.follows is gui.ctx.follows
    assert gui.database is gui.ctx.database


def test_gui_repository_and_follow_pages_load_accounts(gui):
    gui.show_page("repositories")
    gui.update_idletasks()
    assert gui._pages["repositories"]._account_menu.cget("values") == ["All accounts", "alice"]
    gui.show_page("follow")
    gui.update_idletasks()
    assert gui._pages["follow"]._account_menu.cget("values") == ["All accounts", "alice"]


def test_gui_theme_switch_rebuilds_without_error(gui):
    gui.show_page("settings")
    gui.update_idletasks()
    gui._pages["settings"]._apply_theme("dark")
    gui.update()
    gui.after(120, gui.quit)
    gui.mainloop()
    assert gui.ctx.settings.theme == "dark"
    assert "settings" in gui._pages


def test_gui_notifications_do_not_raise(gui):
    gui.notify("hello", "success")
    gui.notify("boom", "error")
    gui.update_idletasks()
