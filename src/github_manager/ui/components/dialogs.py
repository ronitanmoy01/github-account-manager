"""Modal dialogs: OAuth device flow, optional PAT input, login choice, confirmations."""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from collections.abc import Callable

import customtkinter as ctk

from github_manager.clipboard import copy_to_clipboard
from github_manager.ui.pages.base import copy_text, make_copyable
from github_manager.ui.theme import colors_for_current_theme
from github_manager.ui.worker import run_in_thread


def _bind_copy(dialog: tk.Misc) -> None:
    make_copyable(dialog, lambda text: copy_text(dialog, text))


class ConfirmDialog(ctk.CTkToplevel):
    """Ask the user to confirm an API-changing or destructive action."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        title: str,
        message: str,
        *,
        confirm_label: str = "Confirm",
        danger: bool = False,
        on_confirm: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.title(title)
        self.geometry("440x220")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self._on_confirm = on_confirm
        colors = colors_for_current_theme()
        self.configure(fg_color=colors["bg"])

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=20)
        ctk.CTkLabel(
            body,
            text=message,
            wraplength=380,
            justify="left",
            font=ctk.CTkFont(size=13),
            anchor="w",
        ).pack(anchor="w", fill="x")

        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", pady=(20, 0))
        ctk.CTkButton(
            buttons,
            text="Cancel",
            width=100,
            fg_color="transparent",
            border_width=1,
            border_color=colors["card_border"],
            text_color=colors["muted"],
            hover_color=colors["sidebar_hover"],
            command=self._cancel,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            buttons,
            text=confirm_label,
            width=120,
            fg_color=colors["danger"] if danger else colors["accent"],
            hover_color=colors["danger_hover"] if danger else colors["accent_hover"],
            command=self._confirm,
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self._cancel())
        self.bind("<Return>", lambda _e: self._confirm())
        _bind_copy(self)
        self.after(50, self._focus)

    def _focus(self) -> None:
        try:
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass

    def _cancel(self) -> None:
        self.grab_release()
        self.destroy()

    def _confirm(self) -> None:
        callback = self._on_confirm
        self.grab_release()
        self.destroy()
        if callback:
            callback()


class TokenDialog(ctk.CTkToplevel):
    """Optional PAT entry in a masked field; the value stays in memory only."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        title: str,
        prompt: str = "Personal Access Token (classic with public_repo scope, or fine-grained):",
        *,
        on_submit: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.title(title)
        self.geometry("480x240")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self._on_submit = on_submit
        self._show = tk.BooleanVar(value=False)
        colors = colors_for_current_theme()
        self.configure(fg_color=colors["bg"])

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=20)
        ctk.CTkLabel(body, text=title, font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(
            body, text=prompt, wraplength=420, justify="left", text_color=colors["muted"]
        ).pack(anchor="w", pady=(4, 10))

        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")
        self.entry = ctk.CTkEntry(row, placeholder_text="ghp_… / github_pat_…", show="•")
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _e: self._submit())
        ctk.CTkCheckBox(
            row, text="Show", variable=self._show, command=self._toggle_show, width=70
        ).pack(side="left", padx=(10, 0))

        self._error = ctk.CTkLabel(body, text="", text_color=colors["danger"], wraplength=420)
        self._error.pack(anchor="w", pady=(4, 0))

        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", pady=(10, 0))
        ctk.CTkButton(
            buttons,
            text="Cancel",
            width=100,
            fg_color="transparent",
            border_width=1,
            border_color=colors["card_border"],
            text_color=colors["muted"],
            hover_color=colors["sidebar_hover"],
            command=self._cancel,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(buttons, text="Validate & Save", width=140, command=self._submit).pack(
            side="right"
        )

        self.bind("<Escape>", lambda _e: self._cancel())
        _bind_copy(self)
        self.after(60, self._focus)

    def _focus(self) -> None:
        try:
            self.lift()
            self.focus_force()
            self.entry.focus_set()
        except tk.TclError:
            pass

    def _toggle_show(self) -> None:
        self.entry.configure(show="" if self._show.get() else "•")

    def _cancel(self) -> None:
        self.grab_release()
        self.destroy()

    def _submit(self) -> None:
        token = self.entry.get().strip()
        if not token:
            self._error.configure(text="Paste a token first.")
            return
        callback = self._on_submit
        self.grab_release()
        self.destroy()
        if callback:
            callback(token)


class LoginMethodDialog(ctk.CTkToplevel):
    """Pick how to sign in: GitHub OAuth (device flow, recommended) or a PAT."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        *,
        on_oauth: Callable[[], None],
        on_token: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self.title("Add GitHub account")
        self.geometry("520x320")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self._on_oauth = on_oauth
        self._on_token = on_token
        colors = colors_for_current_theme()
        self.configure(fg_color=colors["bg"])

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=20)
        ctk.CTkLabel(
            body, text="How do you want to sign in?", font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            body,
            text="Both methods connect a real GitHub account. Credentials are encrypted "
            "with the OS keyring before they touch disk.",
            wraplength=460,
            justify="left",
            text_color=colors["muted"],
        ).pack(anchor="w", pady=(4, 14))

        def option(title: str, description: str, command: Callable[[], None]) -> None:
            card = ctk.CTkFrame(
                body,
                fg_color=colors["card"],
                corner_radius=10,
                border_width=1,
                border_color=colors["card_border"],
            )
            card.pack(fill="x", pady=(0, 10))
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=14, weight="bold")).grid(
                row=0, column=0, sticky="w", padx=14, pady=(10, 0)
            )
            ctk.CTkLabel(
                card,
                text=description,
                text_color=colors["muted"],
                wraplength=320,
                justify="left",
                font=ctk.CTkFont(size=12),
            ).grid(row=1, column=0, sticky="w", padx=14, pady=(2, 10))
            ctk.CTkButton(card, text="Continue", width=100, command=command).grid(
                row=0, column=1, rowspan=2, padx=14
            )

        option(
            "Sign in with GitHub (OAuth, recommended)",
            "Open github.com/login/device and type a short code. No token to create or paste.",
            self._choose_oauth,
        )
        option(
            "Personal access token (optional)",
            "Paste a classic or fine-grained PAT you created on github.com.",
            self._choose_token,
        )

        ctk.CTkButton(
            body,
            text="Cancel",
            width=100,
            fg_color="transparent",
            border_width=1,
            border_color=colors["card_border"],
            text_color=colors["muted"],
            hover_color=colors["sidebar_hover"],
            command=self._cancel,
        ).pack(anchor="e")

        self.bind("<Escape>", lambda _e: self._cancel())
        _bind_copy(self)
        self.after(60, self._focus)

    def _focus(self) -> None:
        try:
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass

    def _cancel(self) -> None:
        self.grab_release()
        self.destroy()

    def _choose_oauth(self) -> None:
        callback = self._on_oauth
        self.grab_release()
        self.destroy()
        callback()

    def _choose_token(self) -> None:
        callback = self._on_token
        self.grab_release()
        self.destroy()
        callback()


class DeviceFlowDialog(ctk.CTkToplevel):
    """GitHub OAuth App device flow: show the code, poll off-thread, report the result."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        accounts,
        *,
        relogin: str | None = None,
        on_success: Callable[[object], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._relogin = relogin
        self.title(f"Re-login — {relogin}" if relogin else "Sign in with GitHub")
        self.geometry("520x390")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self._accounts = accounts
        self._on_success = on_success
        self._cancelled = threading.Event()
        self._code = None
        colors = colors_for_current_theme()
        self.configure(fg_color=colors["bg"])

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=20)
        heading = f"Re-authenticate {relogin} with GitHub" if relogin else "Sign in with GitHub"
        ctk.CTkLabel(body, text=heading, font=ctk.CTkFont(size=18, weight="bold")).pack(
            anchor="w"
        )
        ctk.CTkLabel(
            body,
            text="Open https://github.com/login/device and enter the code below. "
            "Authorising grants the public_repo scope only. "
            "This window updates automatically once you approve.",
            wraplength=460,
            justify="left",
            text_color=colors["muted"],
        ).pack(anchor="w", pady=(4, 12))

        code_card = ctk.CTkFrame(
            body,
            fg_color=colors["card"],
            corner_radius=10,
            border_width=1,
            border_color=colors["card_border"],
        )
        code_card.pack(fill="x")
        self._code_label = ctk.CTkLabel(
            code_card,
            text="Requesting code…",
            font=ctk.CTkFont(size=26, weight="bold"),
        )
        self._code_label.pack(side="left", padx=18, pady=16)
        ctk.CTkButton(code_card, text="Copy code", width=100, command=self._copy_code).pack(
            side="right", padx=(6, 12)
        )
        ctk.CTkButton(
            code_card,
            text="Open GitHub",
            width=110,
            fg_color="transparent",
            border_width=1,
            border_color=colors["card_border"],
            text_color=colors["muted"],
            hover_color=colors["sidebar_hover"],
            command=self._open_browser,
        ).pack(side="right", padx=(6, 0))

        self._progress = ctk.CTkProgressBar(body, mode="indeterminate", height=3)
        self._progress.pack(fill="x", pady=(16, 8))
        self._progress.start()
        self._status = ctk.CTkLabel(
            body, text="Contacting GitHub…", text_color=colors["muted"], wraplength=460
        )
        self._status.pack(anchor="w")

        self._cancel_button = ctk.CTkButton(
            body,
            text="Cancel",
            width=100,
            fg_color="transparent",
            border_width=1,
            border_color=colors["card_border"],
            text_color=colors["muted"],
            hover_color=colors["sidebar_hover"],
            command=self._cancel,
        )
        self._cancel_button.pack(side="bottom", anchor="e")

        self.bind("<Escape>", lambda _e: self._cancel())
        _bind_copy(self)
        self.after(60, self._focus)
        run_in_thread(
            self,
            lambda: accounts.start_device_login(),
            on_success=self._show_code,
            on_error=self._fail,
        )

    def _focus(self) -> None:
        try:
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass

    def _show_code(self, code) -> None:
        if self._cancelled.is_set():
            return
        self._code = code
        self._code_label.configure(text=code.user_code)
        copied = copy_to_clipboard(code.user_code)
        prefix = "Code copied to the clipboard. " if copied else ""
        self._status.configure(
            text=f"{prefix}Waiting for approval at {code.verification_uri} …"
        )
        self._open_browser()
        run_in_thread(
            self,
            lambda: self._complete(code),
            on_success=self._done,
            on_error=self._fail,
        )

    def _complete(self, code):
        if self._relogin:
            return self._accounts.complete_device_relogin(
                self._relogin, code, should_cancel=self._cancelled.is_set
            )
        return self._accounts.complete_device_login(code, should_cancel=self._cancelled.is_set)

    def _copy_code(self) -> None:
        if not self._code:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(self._code.user_code)
            self._status.configure(text="Code copied to the clipboard.")
            return
        except tk.TclError:
            pass
        if copy_to_clipboard(self._code.user_code):
            self._status.configure(text="Code copied to the clipboard.")

    def _open_browser(self) -> None:
        if self._code:
            try:
                webbrowser.open(self._code.verification_uri)
            except Exception:
                pass  # the URL is shown in the dialog anyway

    def _done(self, view) -> None:
        if self._cancelled.is_set():
            return
        callback = self._on_success
        self._stop()
        if callback:
            callback(view)

    def _fail(self, exc: Exception) -> None:
        if self._cancelled.is_set():
            return
        try:
            self._progress.stop()
            self._progress.pack_forget()
            self._status.configure(text=str(exc), text_color=colors_for_current_theme()["danger"])
            self._cancel_button.configure(text="Close")
            self.grab_release()
        except tk.TclError:
            pass

    def _stop(self) -> None:
        try:
            self._progress.stop()
            self.grab_release()
            self.destroy()
        except tk.TclError:
            pass

    def _cancel(self) -> None:
        self._cancelled.set()
        self._stop()
