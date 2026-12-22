"""GUI entry point."""

from __future__ import annotations


def launch() -> None:
    from github_manager.ui.app import run_gui

    run_gui()


if __name__ == "__main__":
    launch()
