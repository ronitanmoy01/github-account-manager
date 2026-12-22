"""Success / error notification banners."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from github_manager.ui.pages.base import copy_text, make_copyable

_STYLES = {
    "success": ("#2da44e", "✓"),
    "error": ("#cf222e", "✕"),
    "info": ("#0969da", "ℹ"),
    "warning": ("#bf8700", "!"),
}


class Toast:
    """A single transient banner anchored at the bottom-right of the window."""

    def __init__(self, master: ctk.CTkBaseClass) -> None:
        self._master = master
        self._frame: ctk.CTkFrame | None = None
        self._after_id: str | None = None

    def show(self, message: str, kind: str = "success", duration_ms: int = 4000) -> None:
        self._dismiss()
        color, icon = _STYLES.get(kind, _STYLES["info"])
        frame = ctk.CTkFrame(self._master, fg_color=color, corner_radius=10, border_width=0)
        label = ctk.CTkLabel(
            frame,
            text=f"{icon}  {message}",
            text_color="#ffffff",
            wraplength=380,
            justify="left",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        label.pack(padx=16, pady=10)
        make_copyable(frame, lambda text: copy_text(frame, text))
        frame.place(relx=1.0, rely=1.0, x=-24, y=-24, anchor="se")
        frame.lift()
        self._frame = frame
        try:
            self._after_id = self._master.after(duration_ms, self._dismiss)
        except tk.TclError:
            self._after_id = None

    def _dismiss(self) -> None:
        if self._after_id is not None:
            try:
                self._master.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._frame is not None:
            try:
                self._frame.destroy()
            except tk.TclError:
                pass
            self._frame = None
