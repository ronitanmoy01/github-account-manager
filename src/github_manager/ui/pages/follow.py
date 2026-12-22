"""Follow page: target profile, per-account follow status, follow/unfollow (one or --all)."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from github_manager.ui.components.avatar import AvatarWidget
from github_manager.ui.components.badges import make_badge
from github_manager.ui.pages.base import BasePage
from github_manager.ui.worker import run_in_thread


class FollowPage(BasePage):
    title = "Follow Manager"
    subtitle = "Follow or unfollow a GitHub user from one or several accounts."

    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master, app)
        self._target = tk.StringVar()
        self._account = tk.StringVar()
        self._user = None
        self._statuses: list = []
        self._checks: dict[str, tk.BooleanVar] = {}
        self._user_card: ctk.CTkFrame | None = None
        self._status_card: ctk.CTkFrame | None = None
        self._build_actions()
        self._build_controls()

    def _build_actions(self) -> None:
        self.button(self.actions, "Refresh", self.refresh, kind="ghost", width=90).pack(side="left")

    def _build_controls(self) -> None:
        card = self.card()
        card.grid(row=0, column=0, sticky="ew", padx=8, pady=(0, 12))
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(card, text="GitHub username", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 2)
        )
        self._target_entry = self.entry(card, "github username", textvariable=self._target)
        self._target_entry.grid(row=1, column=0, sticky="ew", padx=(16, 8), pady=(0, 14))
        self.button(
            card, "Paste", lambda: self.paste_into(self._target_entry), kind="ghost", width=80
        ).grid(row=1, column=1, padx=(0, 8), pady=(0, 14))
        self.button(card, "Look up", self.lookup, width=100).grid(
            row=1, column=2, padx=(0, 16), pady=(0, 14)
        )

        actions = self.card()
        actions.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 12))
        ctk.CTkLabel(
            actions, text="Change follow status", font=ctk.CTkFont(size=14, weight="bold")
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
        self.button(actions, "Follow", lambda: self._change(True), width=100).grid(
            row=2, column=1, padx=(0, 8), pady=(0, 14)
        )
        self.button(actions, "Unfollow", lambda: self._change(False), kind="ghost", width=100).grid(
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
        if self._target.get().strip():
            self.lookup()

    # ----- lookup ---------------------------------------------------------
    def lookup(self) -> None:
        username = self._target.get().strip()
        if not username:
            self.notify("Enter a GitHub username.", "info")
            return
        self.set_busy(True, "Fetching user…")

        def done(user) -> None:
            self._user = user
            self._render_user()
            self._load_statuses()

        run_in_thread(
            self,
            self.app.follows.get_user,
            username,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _load_statuses(self) -> None:
        self.set_busy(True, "Checking follow status per account…")

        def done(statuses) -> None:
            self.set_busy(False)
            self._statuses = statuses
            self._render_statuses()

        run_in_thread(
            self,
            self.app.follows.status_for_all,
            self._user.username,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _render_user(self) -> None:
        if self._user_card is not None:
            self._user_card.destroy()
        user = self._user
        card = self.card()
        card.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 12))
        card.grid_columnconfigure(1, weight=1)
        self._user_card = card
        AvatarWidget(card, user.username, user.avatar_url, size=56).grid(
            row=0, column=0, rowspan=2, padx=(16, 12), pady=14
        )
        info = ctk.CTkFrame(card, fg_color="transparent")
        info.grid(row=0, column=1, sticky="w", pady=(14, 0))
        title = ctk.CTkFrame(info, fg_color="transparent")
        title.pack(anchor="w")
        ctk.CTkLabel(title, text=user.username, font=ctk.CTkFont(size=18, weight="bold")).pack(
            side="left"
        )
        if user.name:
            ctk.CTkLabel(title, text=f"  {user.name}", text_color=self.colors["muted"]).pack(
                side="left"
            )
        ctk.CTkLabel(
            info,
            text=f"{user.followers:,} followers  •  {user.following:,} following",
            text_color=self.colors["muted"],
        ).pack(anchor="w")
        if user.bio:
            ctk.CTkLabel(info, text=user.bio, wraplength=620, justify="left", anchor="w").pack(
                anchor="w", pady=(2, 0)
            )
        link = ctk.CTkFrame(info, fg_color="transparent")
        link.pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(link, text=user.html_url, text_color=self.colors["info"]).pack(side="left")
        self.button(
            link,
            "Copy URL",
            lambda: self.copy(user.html_url, "Profile URL copied."),
            kind="ghost",
            width=90,
        ).pack(side="left", padx=(10, 0))

    def _render_statuses(self) -> None:
        if self._status_card is not None:
            self._status_card.destroy()
        card = self.card()
        card.grid(row=3, column=0, sticky="ew", padx=8)
        card.grid_columnconfigure(1, weight=1)
        self._status_card = card
        ctk.CTkLabel(
            card, text="Per-account follow status", font=ctk.CTkFont(size=14, weight="bold")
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

    # ----- follow / unfollow ---------------------------------------------
    def _change(self, following: bool) -> None:
        if self._user is None:
            self.notify("Look up a user first.", "info")
            return
        targets = [a for a in self._selected_accounts() if a.lower() != self._user.username.lower()]
        if not targets:
            self.notify("Select at least one account (not the target itself).", "info")
            return
        self._apply(targets, following)

    def _apply(self, accounts: list[str], following: bool) -> None:
        self.set_busy(True, f"{'Following' if following else 'Unfollowing'}…")

        def worker():
            return self.app.follows.set_following_many(accounts, self._user.username, following)

        def done(results) -> None:
            failed = [r for r in results if r.following is None]
            for result in results:
                if result.following is not None:
                    self.app.set_follow_result(result.account, result.label)
            if failed:
                self.notify(
                    f"{len(results) - len(failed)}/{len(results)} updated; "
                    f"{len(failed)} failed: {failed[0].message}",
                    "error",
                )
            else:
                self.notify(f"{len(results)} account(s) updated.", "success")
            self._load_statuses()

        run_in_thread(
            self,
            worker,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )
