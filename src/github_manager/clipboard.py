"""Best-effort cross-platform clipboard copy without extra dependencies.

Used by the CLI (and as a fallback elsewhere) to put the GitHub device-flow
one-time code on the clipboard automatically. Every strategy is optional: a
failure simply returns ``False`` so callers can fall back to showing the code.
"""

from __future__ import annotations

import shutil
import subprocess
import sys


def _run(command: list[str], text: str) -> bool:
    try:
        completed = subprocess.run(
            command,
            input=text.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


def _tk_clipboard(text: str) -> bool:
    try:
        import tkinter as tk
    except Exception:
        return False
    try:
        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
    except Exception:
        return False
    return True


def copy_to_clipboard(text: str) -> bool:
    """Copy ``text`` to the system clipboard. Returns True on success."""
    if not text:
        return False

    if sys.platform == "win32":
        if shutil.which("clip") and _run(["clip"], text):
            return True
    elif sys.platform == "darwin":
        if shutil.which("pbcopy") and _run(["pbcopy"], text):
            return True
    else:
        candidates = (
            ["wl-copy"],
            ["xclip", "-selection", "clipboard"],
            ["xsel", "--clipboard", "--input"],
        )
        for command in candidates:
            if shutil.which(command[0]) and _run(command, text):
                return True

    return _tk_clipboard(text)
