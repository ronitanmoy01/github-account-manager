"""Activity page: recent actions recorded in the shared database."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from github_manager.ui.components.dialogs import ConfirmDialog
from github_manager.ui.pages.base import BasePage


class ActivityPage(BasePage):
    title = "Activity"
    subtitle = "Actions performed through the GUI and CLI, newest first."

    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master, app)
        self._account = tk.StringVar(value="All accounts")
        self._entries: list = []
        self._build_actions()

    def _build_actions(self) -> None:
        self._filter_menu = ctk.CTkOptionMenu(
            self.actions,
            values=["All accounts"],
            variable=self._account,
            width=170,
            command=lambda _v: self.refresh(),
        )
        self._filter_menu.pack(side="left", padx=(0, 8))
        self.button(self.actions, "Refresh", self.refresh, kind="ghost", width=90).pack(
            side="left", padx=(0, 8)
        )
        self.button(self.actions, "Clear log", self._clear, kind="danger", width=90).pack(
            side="left"
        )

    def on_show(self) -> None:
        names = ["All accounts"] + [v.username for v in self.app.accounts.list_accounts()]
        self._filter_menu.configure(values=names)
        if self._account.get() not in names:
            self._account.set("All accounts")
        self.refresh()

    def refresh(self) -> None:
        self.clear_body()
        account = self._account.get()
        self._entries = self.app.activity.list(
            limit=300, account=None if account == "All accounts" else account
        )
        if not self._entries:
            self.empty_state("No activity recorded yet.")
            return
        card = self.card()
        card.grid(row=0, column=0, sticky="ew", padx=8)
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text=f"{len(self._entries)} entries  •  drag to select text, then Ctrl+C, "
            "right-click → Copy, or Ctrl+A to select all.",
            text_color=self.colors["muted"],
            font=ctk.CTkFont(size=11),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(10, 6))
        self._text = ctk.CTkTextbox(
            card,
            height=460,
            font=ctk.CTkFont(family="Consolas", size=11),
            wrap="none",
            fg_color=self.colors["log_bg"],
            border_width=1,
            border_color=self.colors["card_border"],
            corner_radius=8,
            border_spacing=6,
            padx=8,
            pady=8,
            spacing1=1,
            spacing3=3,
        )
        self._text.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        self._text.tag_config("header", foreground=self.colors["muted"])
        self._text.tag_config("rule", foreground=self.colors["card_border"])
        self._text.tag_config("ok", foreground=self.colors["ok"])
        self._text.tag_config("err", foreground=self.colors["danger"])
        self._text.tag_config("muted", foreground=self.colors["muted"])
        self._write_text()
        self._text.configure(state="disabled")
        self._text.bind("<Control-a>", lambda _e: self._select_all())
        self._text.bind("<Control-A>", lambda _e: self._select_all())
        self._text.bind("<Button-3>", self._text_menu)

    def _write_text(self) -> None:
        table, tags = self._format_entries(self._entries)
        self._text.delete("1.0", "end")
        self._text.insert("1.0", table)
        for tag, start, end in tags:
            self._text.tag_add(tag, start, end)

    @staticmethod
    def _format_entries(entries) -> tuple[str, list[tuple[str, str, str]]]:
        rows = [
            (
                entry.timestamp.replace("T", " ")[:19],
                entry.account or "—",
                entry.action,
                entry.target or "—",
                entry.status,
                entry.message[:160].replace("\n", " "),
            )
            for entry in entries
        ]
        headers = ("TIME (UTC)", "ACCOUNT", "ACTION", "TARGET", "STATUS", "DETAILS")
        widths = [max(len(headers[i]), *(len(row[i]) for row in rows)) for i in range(len(headers))]
        # Keep short columns tight so the table uses the width of the window well.
        widths[1] = min(widths[1], 18)
        widths[2] = min(widths[2], 16)
        widths[3] = min(widths[3], 24)

        def fmt(cells) -> str:
            padded = [cell[: widths[i]].ljust(widths[i]) for i, cell in enumerate(cells[:-1])]
            return "  ".join(padded) + "  " + cells[-1]

        status_col = sum(widths[:4]) + 8
        details_col = status_col + widths[4] + 2
        header_line = fmt(headers)
        rule_line = "  ".join("─" * w for w in widths)
        lines = [header_line, rule_line]
        tags: list[tuple[str, str, str]] = [
            ("header", "1.0", f"1.{len(header_line)}"),
            ("rule", "2.0", f"2.{len(rule_line)}"),
        ]
        for line_no, row in enumerate(rows, start=3):
            line = fmt(row)
            lines.append(line)
            status_tag = "ok" if row[4] == "success" else "err"
            tags.append(
                (status_tag, f"{line_no}.{status_col}", f"{line_no}.{status_col + len(row[4])}")
            )
            if details_col < len(line):
                tags.append(("muted", f"{line_no}.{details_col}", f"{line_no}.{len(line)}"))
        return "\n".join(lines), tags

    def _select_all(self) -> str:
        self._text.tag_add("sel", "1.0", "end-1c")
        return "break"

    def _text_menu(self, event: tk.Event) -> None:
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Copy", command=lambda: self._text.event_generate("<<Copy>>"))
        menu.add_command(label="Select all", command=self._select_all)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _clear(self) -> None:
        def confirmed() -> None:
            removed = self.app.activity.clear()
            self.notify(f"Cleared {removed} activity entries.", "success")
            self.refresh()

        ConfirmDialog(
            self.app,
            "Clear activity log",
            "Delete all recorded activity entries? This cannot be undone.",
            confirm_label="Clear",
            danger=True,
            on_confirm=confirmed,
        )
