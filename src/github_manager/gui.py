"""GUI entry point."""

from __future__ import annotations

import os
import subprocess
import sys


def launch() -> None:
    if (
        sys.platform == "win32"
        and not os.environ.get("_GAM_GUI_RELAUNCH")
        and sys.getwindowsversion().platform != 2
    ):
        # Some Windows machines report platform 1 (Win9x), which makes Tcl abort
        # init. Relaunch once with the Win8 compat layer so version APIs report NT.
        env = {
            **os.environ,
            "_GAM_GUI_RELAUNCH": "1",
            "__COMPAT_LAYER": os.environ.get("__COMPAT_LAYER") or "WIN8RTM",
        }
        raise SystemExit(subprocess.call([sys.executable, "-m", "github_manager.gui"], env=env))
    from github_manager.ui.app import run_gui

    run_gui()


if __name__ == "__main__":
    launch()
