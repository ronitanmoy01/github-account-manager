"""Repository page: info, per-account star status, star/unstar for one or many accounts."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from github_manager.ui.components.badges import make_badge
from github_manager.ui.pages.base import BasePage
from github_manager.ui.worker import run_in_thread


class RepositoriesPage(BasePage):
    title = "Repository"
    subtitle = "Look up a repository and star or unstar it for one or several accounts."

    _info_card = None
    _status_card = None

    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master, app)
        self._ref = tk.StringVar()
        self._account = tk.StringVar()
        self._info = None
        self._statuses: list = []
        self._checks: dict[str, tk.BooleanVar] = {}
        self._build_actions()
        self._build_controls()

    def _build_actions(self) -> None:
        self.button(self.actions, "Refresh", self.refresh, kind="ghost", width=90).pack(side="left")

    def _build_controls(self) -> None:
        card = self.card()
        card.grid(row=0, column=0, sticky="ew", padx=8, pady=(0, 12))
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card, text="Repository reference", font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 2))
        self._ref_entry = self.entry(
            card, "owner/repository or https://github.com/owner/repo", textvariable=self._ref
        )
        self._ref_entry.grid(row=1, column=0, sticky="ew", padx=(16, 8), pady=(0, 14))
        self.button(
            card, "Paste", lambda: self.paste_into(self._ref_entry), kind="ghost", width=80
        ).grid(row=1, column=1, padx=(0, 8), pady=(0, 14))
        self.button(card, "Look up", self.lookup, width=100).grid(
            row=1, column=2, padx=(0, 16), pady=(0, 14)
        )

        actions = self.card()
        actions.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 12))
        actions.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            actions, text="Change star status", font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(
            actions,
            text="Pick one account, or tick several accounts for a bulk change. "
            "“All accounts” targets every connected account.",
            text_color=self.colors["muted"],
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 8))
        self._account_menu = ctk.CTkOptionMenu(
            actions,
            values=["(no accounts)"],
            variable=self._account,
            width=220,
            command=lambda _v: self._sync_checks(),
        )
        self._account_menu.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 14))
        self.button(actions, "Star", lambda: self._change(True), width=100).grid(
            row=2, column=1, padx=(0, 8), pady=(0, 14)
        )
        self.button(actions, "Unstar", lambda: self._change(False), kind="ghost", width=100).grid(
            row=2, column=2, padx=(0, 16), pady=(0, 14)
        )

    def _sync_checks(self) -> None:
        """Reflect the dropdown selection onto the per-account checkboxes."""
        choice = self._account.get()
        for username, var in self._checks.items():
            var.set(choice == "All accounts" or username == choice)

    def _selected_accounts(self) -> list[str]:
        return [username for username, var in self._checks.items() if var.get()]

    def on_show(self) -> None:
        self._reload_accounts()

    def _reload_accounts(self) -> None:
        names = [v.username for v in self.app.accounts.list_accounts()]
        options = ["All accounts", *names] if names else ["(no accounts)"]
        self._account_menu.configure(values=options)
        if not names:
            self._account.set("(no accounts)")
        elif self._account.get() not in options:
            self._account.set(names[0])

    def refresh(self) -> None:
        self._reload_accounts()
        if self._ref.get().strip():
            self.lookup()

    # ----- lookup ---------------------------------------------------------
    def lookup(self) -> None:
        reference = self._ref.get().strip()
        if not reference:
            self.notify("Enter owner/repository or a GitHub URL.", "info")
            return
        self.set_busy(True, "Fetching repository…")

        def done(info) -> None:
            self._info = info
            self._render_info()
            self._load_statuses()

        run_in_thread(
            self,
            self.app.repositories.get_info,
            reference,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _load_statuses(self) -> None:
        self.set_busy(True, "Checking star status per account…")

        def done(statuses) -> None:
            self.set_busy(False)
            self._statuses = statuses
            self._render_statuses()

        run_in_thread(
            self,
            self.app.stars.status_for_all,
            self._info.full_name,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _render_info(self) -> None:
        info = self._info
        if self._info_card is not None:
            self._info_card.destroy()
        card = self.card()
        card.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 12))
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)
        self._info_card = card
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        ctk.CTkLabel(top, text=info.full_name, font=ctk.CTkFont(size=18, weight="bold")).pack(
            side="left"
        )
        ctk.CTkLabel(top, text=f"  {info.visibility}", text_color=self.colors["muted"]).pack(
            side="left"
        )
        if info.archived:
            ctk.CTkLabel(top, text="  archived", text_color=self.colors["warn"]).pack(side="left")
        ctk.CTkLabel(
            card,
            text=info.description or "(no description)",
            wraplength=760,
            justify="left",
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=16)
        meta = ctk.CTkFrame(card, fg_color="transparent")
        meta.grid(row=2, column=0, sticky="w", padx=16, pady=(8, 14))
        for label in (
            f"★ {info.stargazers_count:,} stars",
            f"owner: {info.owner}",
            f"branch: {info.default_branch or '—'}",
            info.language or "—",
        ):
            ctk.CTkLabel(meta, text=label, text_color=self.colors["muted"]).pack(
                side="left", padx=(0, 18)
            )
        ctk.CTkLabel(card, text=info.html_url, text_color=self.colors["info"]).grid(
            row=3, column=0, sticky="w", padx=16, pady=(0, 14)
        )
        self.button(
            card,
            "Copy URL",
            lambda: self.copy(info.html_url, "Repository URL copied."),
            kind="ghost",
            width=90,
        ).grid(row=3, column=1, sticky="e", padx=(0, 16), pady=(0, 14))

    def _render_statuses(self) -> None:
        if self._status_card is not None:
            self._status_card.destroy()
        card = self.card()
        card.grid(row=3, column=0, sticky="ew", padx=8)
        card.grid_columnconfigure(1, weight=1)
        self._status_card = card
        ctk.CTkLabel(
            card, text="Per-account star status", font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(12, 6))
        if not self._statuses:
            ctk.CTkLabel(card, text="No accounts connected.", text_color=self.colors["muted"]).grid(
                row=1, column=0, sticky="w", padx=16, pady=(0, 14)
            )
            return
        self._checks = {}
        choice = self._account.get()
        for i, status in enumerate(self._statuses, start=1):
            var = tk.BooleanVar(value=choice == "All accounts" or status.account == choice)
            self._checks[status.account] = var
            ctk.CTkCheckBox(card, text="", width=24, variable=var).grid(
                row=i, column=0, sticky="w", padx=(16, 4), pady=4
            )
            ctk.CTkLabel(card, text=status.account, anchor="w").grid(
                row=i, column=1, sticky="w", padx=4, pady=4
            )
            make_badge(card, status.label).grid(row=i, column=2, sticky="w", padx=8)
            if status.message:
                ctk.CTkLabel(
                    card,
                    text=status.message[:90],
                    text_color=self.colors["danger"],
                    font=ctk.CTkFont(size=11),
                    wraplength=480,
                    justify="left",
                ).grid(row=i, column=3, sticky="w", padx=(0, 16))

    # ----- star / unstar --------------------------------------------------
    def _change(self, starred: bool) -> None:
        if self._info is None:
            self.notify("Look up a repository first.", "info")
            return
        targets = self._selected_accounts()
        if not targets:
            self.notify("Select at least one account.", "info")
            return
        self._apply(targets, starred)

    def _after_change(self, info) -> None:
        self._info = info
        self._render_info()
        self._load_statuses()

    def _apply(self, accounts: list[str], starred: bool) -> None:
        self.set_busy(True, f"{'Starring' if starred else 'Unstarring'}…")

        def worker():
            return self.app.stars.set_starred_many(accounts, self._info.full_name, starred)

        def done(results) -> None:
            failed = [r for r in results if r.starred is None]
            for result in results:
                if result.starred is not None:
                    self.app.set_star_result(result.account, result.label)
            if failed:
                self.notify(
                    f"{len(results) - len(failed)}/{len(results)} updated; "
                    f"{len(failed)} failed: {failed[0].message}",
                    "error",
                )
            else:
                self.notify(f"{len(results)} account(s) updated.", "success")
            # Re-fetch so the stargazers count reflects the change.
            run_in_thread(
                self,
                self.app.repositories.get_info,
                self._info.full_name,
                on_success=self._after_change,
                on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
            )

        run_in_thread(
            self,
            worker,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )
