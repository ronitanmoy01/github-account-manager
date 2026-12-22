"""Palette and appearance helpers for the GUI."""

from __future__ import annotations

import customtkinter as ctk

THEME_CHOICES = ("system", "dark", "light")

PALETTE = {
    "accent": "#2da44e",
    "accent_hover": "#2c974b",
    "danger": "#cf222e",
    "danger_hover": "#a40e26",
    "warn": "#bf8700",
    "ok": "#2da44e",
    "info": "#0969da",
    "muted": ("#57606a", "#8b949e"),
    "card": ("#ffffff", "#161b22"),
    "card_border": ("#d0d7de", "#30363d"),
    "sidebar": ("#f6f8fa", "#0d1117"),
    "sidebar_hover": ("#eaeef2", "#21262d"),
    "bg": ("#f6f8fa", "#0d1117"),
    "log_bg": ("#ffffff", "#0d1117"),
}


def apply_appearance(theme: str) -> None:
    ctk.set_appearance_mode(theme if theme in THEME_CHOICES else "system")
    ctk.set_default_color_theme("blue")


def colors_for_current_theme() -> dict[str, str]:
    """Resolve the tuple colours against the active appearance mode."""
    dark = ctk.get_appearance_mode().lower() == "dark"
    return {k: (v[1] if dark else v[0]) if isinstance(v, tuple) else v for k, v in PALETTE.items()}
