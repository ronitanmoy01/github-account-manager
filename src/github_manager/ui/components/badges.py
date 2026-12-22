"""Small status badges used across pages."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

_COLORS = {
    "valid": "#2da44e",
    "connected": "#2da44e",
    "starred": "#bf8700",
    "following": "#0969da",
    "invalid": "#cf222e",
    "expired": "#cf222e",
    "error": "#cf222e",
    "unknown": "#6e7781",
    "muted": "#6e7781",
}

_ALIASES = {
    "Valid": "valid",
    "Connected": "connected",
    "Starred": "starred",
    "Following": "following",
    "Invalid": "invalid",
    "Expired": "expired",
    "Unknown": "unknown",
    "Not starred": "muted",
    "Not following": "muted",
}


def badge_color(label: str) -> str:
    return _COLORS.get(_ALIASES.get(label, label.lower()), "#6e7781")


def make_badge(master: tk.Misc, label: str) -> ctk.CTkLabel:
    return ctk.CTkLabel(
        master,
        text=label,
        text_color=badge_color(label),
        font=ctk.CTkFont(size=12, weight="bold"),
        anchor="w",
    )
