"""Shared page scaffold: title row, actions area, scrollable body, busy state."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from github_manager.clipboard import copy_to_clipboard
from github_manager.ui.theme import colors_for_current_theme


def copy_text(widget: tk.Misc, text: str) -> bool:
    """Put text on the clipboard; returns True when it reached the system clipboard."""
    if not text:
        return False
    try:
        widget.clipboard_clear()
        widget.clipboard_append(text)
        return True
    except tk.TclError:
        return copy_to_clipboard(text)


def _walk(widget: tk.Misc):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def _attach_label_copy(label: tk.Label, copy_func) -> None:
    if getattr(label, "_gam_copy", False):
        return
    text = str(label.cget("text") or "")
    if not text or text.startswith("CTk"):
        return
    label._gam_copy = True
    # Focus on click so Ctrl+C knows which caption/text is meant.
    label.bind("<Button-1>", lambda _e, w=label: w.focus_set(), add="+")

    def copy(_event=None, w=label) -> str:
        copy_func(str(w.cget("text") or ""))
        return "break"

    label.bind("<Control-c>", copy, add="+")
    label.bind("<Control-C>", copy, add="+")

    def menu(event, w=label) -> None:
        root = w.winfo_toplevel()
        m = tk.Menu(root, tearoff=0)
        m.add_command(label="Copy", command=lambda: copy_func(str(w.cget("text") or "")))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    label.bind("<Button-3>", menu, add="+")


def _attach_entry_menu(entry: tk.Entry) -> None:
    if getattr(entry, "_gam_menu", False):
        return
    entry._gam_menu = True

    def select_all(_event=None) -> str:
        entry.selection_range(0, "end")
        return "break"

    def menu(event) -> None:
        m = tk.Menu(entry, tearoff=0)
        m.add_command(label="Cut", command=lambda: entry.event_generate("<<Cut>>"))
        m.add_command(label="Copy", command=lambda: entry.event_generate("<<Copy>>"))
        m.add_command(label="Paste", command=lambda: entry.event_generate("<<Paste>>"))
        m.add_separator()
        m.add_command(label="Select all", command=select_all)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    entry.bind("<Button-3>", menu, add="+")
    entry.bind("<Control-a>", select_all, add="+")
    entry.bind("<Control-A>", select_all, add="+")


def make_copyable(root: tk.Misc, copy_func) -> None:
    """Let every label in root be copied (right-click / Ctrl+C) and give entries a clipboard menu."""
    for child in _walk(root):
        if isinstance(child, tk.Label):
            _attach_label_copy(child, copy_func)
        elif isinstance(child, tk.Entry):
            _attach_entry_menu(child)


class BasePage(ctk.CTkFrame):
    title = "Page"
    subtitle = ""

    def __init__(self, master: tk.Misc, app) -> None:
        colors = colors_for_current_theme()
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.colors = colors

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 4))
        header.grid_columnconfigure(0, weight=1)

        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            titles, text=self.title, font=ctk.CTkFont(size=24, weight="bold"), anchor="w"
        ).pack(anchor="w")
        if self.subtitle:
            ctk.CTkLabel(
                titles,
                text=self.subtitle,
                font=ctk.CTkFont(size=13),
                text_color=colors["muted"],
                anchor="w",
            ).pack(anchor="w", pady=(2, 0))

        self.actions = ctk.CTkFrame(header, fg_color="transparent")
        self.actions.grid(row=0, column=1, sticky="e")

        self.body = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0, border_width=0
        )
        self.body.grid(row=2, column=0, sticky="nsew", padx=16, pady=(8, 16))
        self.body.grid_columnconfigure(0, weight=1)

        self._busy: ctk.CTkProgressBar | None = None
        self._copy_bind_scheduled = False

    def _schedule_bind_copy(self) -> None:
        """Bind copy handlers once the widgets built in this turn exist."""
        if self._copy_bind_scheduled:
            return
        self._copy_bind_scheduled = True
        try:
            self.after_idle(self._bind_copy_now)
        except tk.TclError:
            self._copy_bind_scheduled = False

    def _bind_copy_now(self) -> None:
        self._copy_bind_scheduled = False
        try:
            self.bind_copy()
        except tk.TclError:
            pass

    # ----- helpers --------------------------------------------------------
    def card(self, master: tk.Misc | None = None) -> ctk.CTkFrame:
        parent = master if master is not None else self.body
        # Every dynamic card is created through here, so this keeps labels and
        # entries created after a refresh copyable too.
        self._schedule_bind_copy()
        return ctk.CTkFrame(
            parent,
            fg_color=self.colors["card"],
            corner_radius=12,
            border_width=1,
            border_color=self.colors["card_border"],
        )

    def button(
        self,
        master: tk.Misc,
        text: str,
        command,
        *,
        kind: str = "accent",
        width: int = 120,
    ) -> ctk.CTkButton:
        palette = self.colors
        fg = {
            "accent": palette["accent"],
            "danger": palette["danger"],
            "ghost": "transparent",
        }.get(kind, palette["accent"])
        hover = {
            "accent": palette["accent_hover"],
            "danger": palette["danger_hover"],
            "ghost": palette["sidebar_hover"],
        }.get(kind, palette["accent_hover"])
        kwargs: dict = {"fg_color": fg, "hover_color": hover, "text_color": "#ffffff"}
        if kind == "ghost":
            kwargs.update(
                text_color=palette["muted"],
                border_width=1,
                border_color=palette["card_border"],
            )
        return ctk.CTkButton(master, text=text, width=width, command=command, **kwargs)

    def entry(
        self, master: tk.Misc, placeholder: str = "", textvariable: tk.StringVar | None = None
    ) -> ctk.CTkEntry:
        return ctk.CTkEntry(
            master, placeholder_text=placeholder, height=34, textvariable=textvariable
        )

    def copy(self, text: str, label: str = "Copied to clipboard.") -> None:
        if copy_text(self, text):
            self.notify(label, "success")

    def bind_copy(self, root: tk.Misc | None = None) -> None:
        """(Re)attach copy handlers to every label/entry under this page."""
        make_copyable(root if root is not None else self, self.copy)

    def paste_into(self, entry: ctk.CTkEntry) -> None:
        try:
            entry.delete(0, "end")
            entry.insert(0, self.app.clipboard_get().strip())
        except tk.TclError:
            self.notify("Clipboard is empty.", "info")

    def set_busy(self, busy: bool, text: str = "Working…") -> None:
        if busy:
            if self._busy is None:
                self._busy = ctk.CTkProgressBar(self, mode="indeterminate", height=3)
                self._busy.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 8))
                self._busy.start()
            self.app.set_status(text)
        elif self._busy is not None:
            self._busy.stop()
            self._busy.destroy()
            self._busy = None
            self.app.set_status("Ready")

    def notify(self, message: str, kind: str = "success") -> None:
        self.app.notify(message, kind)

    def clear_body(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()

    def empty_state(self, message: str) -> None:
        frame = self.card()
        frame.grid(row=0, column=0, sticky="ew", pady=8, padx=8)
        ctk.CTkLabel(
            frame,
            text=message,
            text_color=self.colors["muted"],
            pady=32,
            font=ctk.CTkFont(size=13),
        ).pack()

    def refresh(self) -> None:  # overridden by pages with remote data
        pass
