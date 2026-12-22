"""CustomTkinter application shell: sidebar navigation, pages, status bar."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from github_manager.app import AppContext
from github_manager.ui.components.dialogs import (
    DeviceFlowDialog,
    LoginMethodDialog,
    TokenDialog,
)
from github_manager.ui.components.toast import Toast
from github_manager.ui.pages.base import copy_text, make_copyable
from github_manager.ui.theme import apply_appearance, colors_for_current_theme
from github_manager.ui.worker import run_in_thread
from github_manager.version import __version__

NAV = [
    ("dashboard", "Dashboard", "▦"),
    ("accounts", "Accounts", "👤"),
    ("repositories", "Repository", "★"),
    ("star", "Star", "★"),
    ("follow", "Follow", "➕"),
    ("activity", "Activity", "≡"),
    ("settings", "Settings", "⚙"),
]


class GAMApp(ctk.CTk):
    def __init__(self, ctx: AppContext | None = None) -> None:
        self.ctx = ctx or AppContext()
        apply_appearance(self.ctx.settings.theme)
        super().__init__()
        self.title("GitHub Account Manager")
        self.geometry("1180x760")
        self.minsize(980, 620)
        self._star_results: dict[str, str] = {}
        self._follow_results: dict[str, str] = {}
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._pages: dict[str, ctk.CTkFrame] = {}
        self._current: str | None = None
        self._account_count = 0

        self.toast = Toast(self)
        self._build_layout()
        self.show_page("dashboard")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # Pages read services off the shell; proxy them to the shared context.
    @property
    def accounts(self):
        return self.ctx.accounts

    @property
    def repositories(self):
        return self.ctx.repositories

    @property
    def stars(self):
        return self.ctx.stars

    @property
    def follows(self):
        return self.ctx.follows

    @property
    def activity(self):
        return self.ctx.activity

    @property
    def database(self):
        return self.ctx.database

    # ----- layout ---------------------------------------------------------
    def _build_layout(self) -> None:
        colors = colors_for_current_theme()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=210, corner_radius=0, fg_color=colors["sidebar"])
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(len(NAV) + 2, weight=1)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=16, pady=(20, 18))
        ctk.CTkLabel(
            brand, text="GitHub", font=ctk.CTkFont(size=20, weight="bold"), anchor="w"
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand,
            text="Account Manager",
            font=ctk.CTkFont(size=12),
            text_color=colors["muted"],
            anchor="w",
        ).pack(anchor="w")

        for i, (key, label, icon) in enumerate(NAV, start=1):
            button = ctk.CTkButton(
                sidebar,
                text=f"  {icon}   {label}",
                anchor="w",
                height=38,
                corner_radius=8,
                fg_color="transparent",
                text_color=colors["muted"],
                hover_color=colors["sidebar_hover"],
                command=lambda k=key: self.show_page(k),
            )
            button.grid(row=i, column=0, sticky="ew", padx=10, pady=2)
            self._nav_buttons[key] = button

        self._count_label = ctk.CTkLabel(
            sidebar,
            text="0 accounts",
            text_color=colors["muted"],
            anchor="w",
            font=ctk.CTkFont(size=12),
        )
        self._count_label.grid(row=len(NAV) + 1, column=0, sticky="w", padx=20, pady=(12, 0))

        footer = ctk.CTkFrame(sidebar, fg_color="transparent")
        footer.grid(row=len(NAV) + 3, column=0, sticky="ew", padx=12, pady=(0, 14))
        ctk.CTkButton(
            footer,
            text="+ Add account",
            height=36,
            corner_radius=8,
            fg_color=colors["accent"],
            hover_color=colors["accent_hover"],
            command=self.open_add_account,
        ).pack(fill="x")
        ctk.CTkLabel(
            footer, text=f"v{__version__}", text_color=colors["muted"], font=ctk.CTkFont(size=11)
        ).pack(pady=(10, 0))

        self.content = ctk.CTkFrame(self, fg_color=colors["bg"], corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self._status = ctk.CTkLabel(
            self,
            text="Ready",
            anchor="w",
            text_color=colors["muted"],
            font=ctk.CTkFont(size=11),
        )
        self._status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=16, pady=(2, 4))
        make_copyable(self, self.copy)

    def copy(self, text: str) -> None:
        if copy_text(self, text):
            self.notify("Copied to clipboard.")

    # ----- navigation -----------------------------------------------------
    def _create_page(self, key: str) -> ctk.CTkFrame:
        from github_manager.ui.pages.accounts import AccountsPage
        from github_manager.ui.pages.activity import ActivityPage
        from github_manager.ui.pages.dashboard import DashboardPage
        from github_manager.ui.pages.follow import FollowPage
        from github_manager.ui.pages.repositories import RepositoriesPage
        from github_manager.ui.pages.settings import SettingsPage
        from github_manager.ui.pages.star import StarPage

        mapping: dict[str, Callable[[tk.Misc, GAMApp], ctk.CTkFrame]] = {
            "dashboard": DashboardPage,
            "accounts": AccountsPage,
            "repositories": RepositoriesPage,
            "star": StarPage,
            "follow": FollowPage,
            "activity": ActivityPage,
            "settings": SettingsPage,
        }
        page = mapping[key](self.content, self)
        page.grid(row=0, column=0, sticky="nsew")
        page.bind_copy()
        return page

    def show_page(self, key: str) -> None:
        if key not in self._pages:
            self._pages[key] = self._create_page(key)
        page = self._pages[key]
        page.tkraise()
        self._current = key
        colors = colors_for_current_theme()
        for nav_key, button in self._nav_buttons.items():
            active = nav_key == key
            button.configure(
                fg_color=colors["sidebar_hover"] if active else "transparent",
                text_color=colors["accent"] if active else colors["muted"],
            )
        on_show = getattr(page, "on_show", None)
        if callable(on_show):
            on_show()
        else:
            page.refresh()
        page.bind_copy()

    def on_theme_changed(self) -> None:
        """Rebuild pages so resolved colours follow the new appearance mode.

        Deferred: CustomTkinter widgets schedule focus callbacks after a click, and
        destroying them in the same handler makes those callbacks fail.
        """
        self.after(50, self._rebuild_for_theme)

    def _rebuild_for_theme(self) -> None:
        current = self._current or "dashboard"
        for page in self._pages.values():
            page.destroy()
        self._pages.clear()
        for child in list(self.winfo_children()):
            child.destroy()
        self.toast = Toast(self)
        self._nav_buttons.clear()
        self._build_layout()
        self.show_page(current)

    # ----- shared UI helpers ---------------------------------------------
    def notify(self, message: str, kind: str = "success") -> None:
        self.toast.show(message, kind)

    def set_status(self, text: str) -> None:
        try:
            self._status.configure(text=text)
        except tk.TclError:
            pass

    def set_account_count(self, count: int) -> None:
        self._account_count = count
        try:
            self._count_label.configure(text=f"{count} account{'s' if count != 1 else ''}")
        except tk.TclError:
            pass

    def star_label(self, username: str) -> str:
        return self._star_results.get(username, "—")

    def follow_label(self, username: str) -> str:
        return self._follow_results.get(username, "—")

    def set_star_results(self, mapping: dict[str, str]) -> None:
        self._star_results.update({k: v for k, v in mapping.items() if v})

    def set_follow_results(self, mapping: dict[str, str]) -> None:
        self._follow_results.update({k: v for k, v in mapping.items() if v})

    def set_star_result(self, username: str, label: str) -> None:
        self._star_results[username] = label

    def set_follow_result(self, username: str, label: str) -> None:
        self._follow_results[username] = label

    def _refresh_current(self) -> None:
        if self._current and self._current in self._pages:
            self._pages[self._current].refresh()

    # ----- account dialogs -----------------------------------------------
    def open_add_account(self) -> None:
        """Add an account: GitHub OAuth (device flow, recommended) or an optional PAT."""

        def submit(token: str) -> None:
            self.set_status("Validating token…")
            self.notify("Validating token with GitHub…", "info")

            def done(view) -> None:
                self.set_status("Ready")
                self.notify(f"Connected {view.username} with a personal access token.", "success")
                self._refresh_current()

            run_in_thread(
                self,
                self.ctx.accounts.add_account,
                token,
                on_success=done,
                on_error=lambda exc: (self.set_status("Ready"), self.notify(str(exc), "error")),
            )

        LoginMethodDialog(
            self,
            on_oauth=self._open_oauth_dialog,
            on_token=lambda: TokenDialog(self, "Add GitHub account", on_submit=submit),
        )

    def open_relogin(self, username: str) -> None:
        """Re-authorise one existing account via the OAuth App device flow."""
        self._open_oauth_dialog(relogin=username)

    def _open_oauth_dialog(self, relogin: str | None = None) -> None:
        def done(view) -> None:
            self.set_status("Ready")
            verb = "Re-authenticated" if relogin else "Connected"
            self.notify(f"{verb} {view.username} via {view.auth_label}.", "success")
            self._refresh_current()

        DeviceFlowDialog(self, self.ctx.accounts, relogin=relogin, on_success=done)

    def open_update_token(self, username: str) -> None:
        """Optional: replace a PAT account's stored token with a new PAT."""

        def submit(token: str) -> None:
            self.notify(f"Updating token for {username}…", "info")

            def done(view) -> None:
                self.notify(f"Token updated for {view.username}.", "success")
                self._refresh_current()

            run_in_thread(
                self,
                self.ctx.accounts.update_token,
                username,
                token,
                on_success=done,
                on_error=lambda exc: self.notify(str(exc), "error"),
            )

        TokenDialog(self, f"Update token — {username}", on_submit=submit)

    def _on_close(self) -> None:
        try:
            self.ctx.close()
        finally:
            self.destroy()


def run_gui() -> None:
    app = GAMApp()
    app.mainloop()
