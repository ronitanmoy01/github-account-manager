"""Run blocking service calls off the Tk main thread and deliver to it safely."""

from __future__ import annotations

import threading
import tkinter as tk
from collections.abc import Callable
from typing import Any


def run_in_thread(
    widget: tk.Misc,
    func: Callable[..., Any],
    *args: Any,
    on_success: Callable[[Any], None] | None = None,
    on_error: Callable[[Exception], None] | None = None,
    on_done: Callable[[], None] | None = None,
    **kwargs: Any,
) -> threading.Thread:
    """Execute ``func`` on a daemon thread; callbacks run on the Tk main loop."""

    def deliver(callback: Callable[[Any], None] | None, value: Any) -> None:
        if callback is None:
            return
        # Tk calls must come from the main thread; if the loop is gone, drop the update.
        try:
            widget.after(0, lambda: callback(value))
        except (RuntimeError, tk.TclError):
            pass

    def runner() -> None:
        try:
            result = func(*args, **kwargs)
        except Exception as exc:  # surfaced to the caller via on_error
            deliver(on_error, exc)
            return
        deliver(on_success, result)
        deliver(on_done, None)

    thread = threading.Thread(target=runner, daemon=True, name="gam-worker")
    thread.start()
    return thread
