"""Dashboard: account overview and cross-account status checks."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from github_manager.ui.components.avatar import AvatarWidget
from github_manager.ui.components.badges import make_badge
from github_manager.ui.pages.base import BasePage
from github_manager.ui.worker import run_in_thread


class DashboardPage(BasePage):
    title = "Dashboard"
    subtitle = "Every connected account, token health, and optional star/follow checks."

    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master, app)
        self._repo_var = tk.StringVar()
        self._user_var = tk.StringVar()
        self._status_card: ctk.CTkFrame | None = None
        self._build_actions()
        self._build_controls()

    def _build_actions(self) -> None:
        self.button(self.actions, "Add account", self.app.open_add_account, width=120).pack(
            side="left", padx=(0, 8)
        )
        self.button(self.actions, "Validate all", self.validate_all, kind="ghost", width=110).pack(
            side="left", padx=(0, 8)
        )
        self.button(self.actions, "Refresh", self.refresh, kind="ghost", width=90).pack(side="left")

    def _build_controls(self) -> None:
        card = self.card()
        card.grid(row=0, column=0, sticky="ew", pady=(0, 12), padx=8)
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text="Status check", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 2)
        )
        ctk.CTkLabel(
            card,
            text="Optional: check one repository star status and one user follow status "
            "across all accounts.",
            text_color=self.colors["muted"],
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 10))

        self.entry(
            card, "owner/repository or https://github.com/owner/repo", textvariable=self._repo_var
        ).grid(row=2, column=0, sticky="ew", padx=(16, 8), pady=(0, 14))
        self.entry(card, "github username", textvariable=self._user_var).grid(
            row=2, column=1, sticky="ew", padx=(0, 8), pady=(0, 14)
        )
        self.button(card, "Run status check", self.run_status_check, width=140).grid(
            row=2, column=2, padx=(0, 16), pady=(0, 14)
        )

    def refresh(self) -> None:
        self.clear_body()
        self._status_card = None
        views = self.app.accounts.list_accounts()
        self.app.set_account_count(len(views))
        if not views:
            self.empty_state(
                "No accounts connected yet. Click “Add account” to sign in with GitHub "
                "(OAuth device flow) or paste a personal access token."
            )
            return
        self._render_summary(self.app.database.stats())
        self._render_table(views)

    def _render_summary(self, stats: dict[str, int]) -> None:
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", pady=(0, 12), padx=8)
        entries = (
            ("Accounts", stats["accounts"], self.colors["info"]),
            ("Connected", stats["connected"], self.colors["ok"]),
            ("Invalid", stats["invalid"], self.colors["danger"]),
            ("Activity entries", stats["activity_entries"], self.colors["muted"]),
        )
        for i, (label, value, color) in enumerate(entries):
            card = self.card(row)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
            row.grid_columnconfigure(i, weight=1)
            ctk.CTkLabel(
                card, text=str(value), font=ctk.CTkFont(size=26, weight="bold"), text_color=color
            ).pack(anchor="w", padx=16, pady=(14, 0))
            ctk.CTkLabel(card, text=label, text_color=self.colors["muted"]).pack(
                anchor="w", padx=16, pady=(0, 14)
            )

    def _render_table(self, views) -> None:
        table = self.card()
        table.grid(row=2, column=0, sticky="ew", padx=8)
        table.grid_columnconfigure(1, weight=1)
        headers = ["Account", "", "Status", "Token", "Star", "Follow"]
        for col, text in enumerate(headers):
            ctk.CTkLabel(
                table,
                text=text,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=self.colors["muted"],
                anchor="w",
            ).grid(row=0, column=col, sticky="w", padx=(16 if col == 0 else 8, 8), pady=(12, 6))
        for i, view in enumerate(views, start=1):
            self._render_row(table, i, view)

    def _render_row(self, table: ctk.CTkFrame, row: int, view) -> None:
        rec = view.record
        AvatarWidget(table, view.username, view.avatar_url, size=28).grid(
            row=row, column=0, padx=(16, 6), pady=6, sticky="w"
        )
        name = ctk.CTkFrame(table, fg_color="transparent")
        name.grid(row=row, column=1, sticky="w", padx=8)
        ctk.CTkLabel(name, text=view.username, font=ctk.CTkFont(size=13, weight="bold")).pack(
            anchor="w"
        )
        if rec.last_error:
            ctk.CTkLabel(
                name,
                text=rec.last_error[:80],
                text_color=self.colors["danger"],
                font=ctk.CTkFont(size=11),
                wraplength=420,
                justify="left",
            ).pack(anchor="w")
        make_badge(table, view.status).grid(row=row, column=2, sticky="w", padx=8)
        ctk.CTkLabel(
            table,
            text=view.masked_token,
            font=ctk.CTkFont(family="Consolas", size=12),
            text_color=self.colors["muted"],
        ).grid(row=row, column=3, sticky="w", padx=8)
        ctk.CTkLabel(
            table, text=self.app.star_label(view.username), text_color=self.colors["muted"]
        ).grid(row=row, column=4, sticky="w", padx=8)
        ctk.CTkLabel(
            table, text=self.app.follow_label(view.username), text_color=self.colors["muted"]
        ).grid(row=row, column=5, sticky="w", padx=(8, 16))

    # ----- actions --------------------------------------------------------
    def validate_all(self) -> None:
        if not self.app.accounts.list_accounts():
            self.notify("No accounts to validate.", "info")
            return
        self.set_busy(True, "Validating accounts…")

        def done(results) -> None:
            self.set_busy(False)
            valid = sum(1 for r in results if r.valid)
            self.notify(f"Validated {len(results)} account(s): {valid} valid.", "success")
            self.refresh()

        run_in_thread(
            self,
            self.app.accounts.validate_all,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def run_status_check(self) -> None:
        if not self.app.accounts.list_accounts():
            self.notify("Add an account first.", "info")
            return
        repo = self._repo_var.get().strip() or None
        user = self._user_var.get().strip() or None
        self.set_busy(True, "Checking accounts…")

        def done(rows) -> None:
            self.set_busy(False)
            self.app.set_star_results({r.username: r.star for r in rows})
            self.app.set_follow_results({r.username: r.follow for r in rows})
            self._render_status_table(rows)
            self.notify("Status check complete.", "success")

        run_in_thread(
            self,
            self.app.check_status,
            repository=repo,
            follow_user=user,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _render_status_table(self, rows) -> None:
        if self._status_card is not None:
            self._status_card.destroy()
        card = self.card()
        card.grid(row=3, column=0, sticky="ew", padx=8, pady=(12, 0))
        card.grid_columnconfigure(0, weight=1)
        self._status_card = card
        ctk.CTkLabel(card, text="Status table", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=16, pady=(12, 6)
        )
        table = ctk.CTkFrame(card, fg_color="transparent")
        table.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 14))
        table.grid_columnconfigure(0, weight=1)
        for col, text in enumerate(["Username", "Auth", "Star", "Follow"]):
            ctk.CTkLabel(
                table,
                text=text.upper(),
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=self.colors["muted"],
                anchor="w",
            ).grid(row=0, column=col, sticky="w", padx=(0, 24), pady=(0, 6))
        for i, row in enumerate(rows, start=1):
            ctk.CTkLabel(table, text=row.username, anchor="w").grid(
                row=i, column=0, sticky="w", padx=(0, 24), pady=3
            )
            make_badge(table, row.auth).grid(row=i, column=1, sticky="w", padx=(0, 24))
            ctk.CTkLabel(table, text=row.star, anchor="w").grid(
                row=i, column=2, sticky="w", padx=(0, 24)
            )
            ctk.CTkLabel(table, text=row.follow, anchor="w").grid(row=i, column=3, sticky="w")
