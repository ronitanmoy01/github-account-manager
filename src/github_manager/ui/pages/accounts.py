"""Accounts page: searchable account list with per-account actions."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from github_manager.ui.components.avatar import AvatarWidget
from github_manager.ui.components.badges import make_badge
from github_manager.ui.components.dialogs import ConfirmDialog
from github_manager.ui.pages.base import BasePage
from github_manager.ui.worker import run_in_thread


class AccountsPage(BasePage):
    title = "Accounts"
    subtitle = "Add, validate, update or remove GitHub accounts. Tokens are encrypted at rest."

    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master, app)
        self._search = tk.StringVar()
        self._status_filter = tk.StringVar(value="All")
        self._sort = tk.StringVar(value="Username")
        self._selected: set[str] = set()
        self._build_actions()
        self._build_controls()

    def _build_actions(self) -> None:
        self.button(self.actions, "Add account", self.app.open_add_account, width=120).pack(
            side="left", padx=(0, 8)
        )
        self.button(
            self.actions, "Validate selected", self.validate_selected, kind="ghost", width=130
        ).pack(side="left", padx=(0, 8))
        self.button(self.actions, "Refresh", self.refresh, kind="ghost", width=90).pack(side="left")

    def _build_controls(self) -> None:
        bar = self.card()
        bar.grid(row=0, column=0, sticky="ew", padx=8, pady=(0, 12))
        bar.grid_columnconfigure(0, weight=1)
        entry = self.entry(bar, "Search username…", textvariable=self._search)
        entry.grid(row=0, column=0, sticky="ew", padx=(16, 8), pady=14)
        self._search.trace_add("write", lambda *_: self._render())
        ctk.CTkOptionMenu(
            bar,
            values=["All", "Connected", "Invalid"],
            variable=self._status_filter,
            width=120,
            command=lambda _v: self._render(),
        ).grid(row=0, column=1, padx=(0, 8), pady=14)
        ctk.CTkOptionMenu(
            bar,
            values=["Username", "Status", "Recently checked"],
            variable=self._sort,
            width=150,
            command=lambda _v: self._render(),
        ).grid(row=0, column=2, padx=(0, 16), pady=14)

    def refresh(self) -> None:
        self._selected.clear()
        self._render()

    def _render(self) -> None:
        views = self.app.accounts.list_accounts()
        self.app.set_account_count(len(views))
        self.clear_body()
        query = self._search.get().strip().lower()
        status = self._status_filter.get()
        filtered = [
            v
            for v in views
            if (not query or query in v.username.lower())
            and (status == "All" or v.status == status)
        ]
        if self._sort.get() == "Status":
            filtered.sort(key=lambda v: (v.status, v.username.lower()))
        elif self._sort.get() == "Recently checked":
            filtered.sort(key=lambda v: v.record.last_checked_at or "", reverse=True)

        if not views:
            self.empty_state(
                "No accounts yet. Click “Add account” to sign in with GitHub, "
                "or paste a personal access token instead."
            )
            return
        if not filtered:
            self.empty_state("No accounts match the current search and filter.")
            return
        for i, view in enumerate(filtered):
            self._render_card(i, view)

    def _render_card(self, index: int, view) -> None:
        rec = view.record
        card = self.card()
        card.grid(row=index, column=0, sticky="ew", padx=8, pady=(0, 8))
        card.grid_columnconfigure(2, weight=1)

        var = tk.BooleanVar(value=rec.username in self._selected)
        ctk.CTkCheckBox(
            card,
            text="",
            width=24,
            variable=var,
            command=lambda u=rec.username, v=var: self._toggle(u, v),
        ).grid(row=0, column=0, rowspan=2, padx=(16, 4))

        AvatarWidget(card, view.username, view.avatar_url, size=44).grid(
            row=0, column=1, rowspan=2, padx=(0, 12), pady=14
        )

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.grid(row=0, column=2, sticky="w", pady=(12, 0))
        line = ctk.CTkFrame(info, fg_color="transparent")
        line.pack(anchor="w")
        ctk.CTkLabel(line, text=view.username, font=ctk.CTkFont(size=15, weight="bold")).pack(
            side="left"
        )
        make_badge(line, view.status).pack(side="left", padx=(10, 0))
        make_badge(line, view.auth_label).pack(side="left", padx=(6, 0))
        detail = f"Token {view.masked_token}"
        if view.refresh_label != "—":
            detail += f"  •  refresh token: {view.refresh_label}"
        if view.scopes:
            detail += "  •  scopes: " + ", ".join(view.scopes)
        ctk.CTkLabel(
            info,
            text=detail,
            font=ctk.CTkFont(size=12),
            text_color=self.colors["muted"],
            anchor="w",
            justify="left",
        ).pack(anchor="w", pady=(2, 0))
        if rec.last_error:
            ctk.CTkLabel(
                info,
                text=rec.last_error,
                text_color=self.colors["danger"],
                font=ctk.CTkFont(size=11),
                wraplength=520,
                justify="left",
            ).pack(anchor="w")
        if rec.last_checked_at:
            ctk.CTkLabel(
                info,
                text=f"Last checked: {rec.last_checked_at.replace('T', ' ')[:19]}",
                text_color=self.colors["muted"],
                font=ctk.CTkFont(size=11),
            ).pack(anchor="w")

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=0, column=3, rowspan=2, sticky="e", padx=16)
        self.button(
            buttons, "Validate", lambda: self._validate(rec.username), kind="ghost", width=90
        ).pack(side="left", padx=(0, 6))
        if view.auth_method in ("github_app", "oauth_app"):
            self.button(
                buttons,
                "Re-login",
                lambda: self.app.open_relogin(rec.username),
                kind="ghost",
                width=90,
            ).pack(side="left", padx=(0, 6))
        else:
            self.button(
                buttons,
                "Update token",
                lambda: self.app.open_update_token(rec.username),
                kind="ghost",
                width=110,
            ).pack(side="left", padx=(0, 6))
        self.button(
            buttons, "Remove", lambda: self._remove(rec.username), kind="danger", width=90
        ).pack(side="left")

    def _toggle(self, username: str, var: tk.BooleanVar) -> None:
        if var.get():
            self._selected.add(username)
        else:
            self._selected.discard(username)

    def _validate(self, username: str) -> None:
        self.set_busy(True, f"Validating {username}…")

        def done(result) -> None:
            self.set_busy(False)
            kind = "success" if result.valid else "error"
            self.notify(f"{username}: {result.message}", kind)
            self._render()

        run_in_thread(
            self,
            self.app.accounts.validate_account,
            username,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def validate_selected(self) -> None:
        targets = sorted(self._selected)
        if not targets:
            self.notify("Select at least one account first.", "info")
            return
        self.set_busy(True, "Validating selected accounts…")

        def worker():
            return [self.app.accounts.validate_account(u) for u in targets]

        def done(results) -> None:
            self.set_busy(False)
            valid = sum(1 for r in results if r.valid)
            self.notify(
                f"{valid}/{len(results)} valid.", "success" if valid == len(results) else "warning"
            )
            self._render()

        run_in_thread(
            self,
            worker,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _remove(self, username: str) -> None:
        def confirmed() -> None:
            self.app.accounts.remove_account(username)
            self._selected.discard(username)
            self.notify(f"Removed {username}.", "success")
            self._render()

        def attempt() -> None:
            try:
                confirmed()
            except Exception as exc:
                self.notify(str(exc), "error")

        ConfirmDialog(
            self.app,
            "Remove account",
            f"Remove {username} from this app?\n\nThe stored token will be deleted. "
            "This does not affect your GitHub account.",
            confirm_label="Remove",
            danger=True,
            on_confirm=attempt,
        )
