"""PyQt5 desktop GUI for GitHub Account Manager."""

from __future__ import annotations


def launch() -> None:
    """Start the Qt GUI (preferred to importing app directly so Qt is only loaded on demand)."""
    try:
        from github_manager.gui.app import main
    except ImportError as exc:  # pragma: no cover - PyQt5 is a hard dependency now
        raise SystemExit(
            "The desktop GUI needs PyQt5. Install it with: pip install 'PyQt5>=5.15'"
        ) from exc
    main()
