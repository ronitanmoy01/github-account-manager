"""Circular avatar loading with in-memory caching."""

from __future__ import annotations

import io
import tkinter as tk

import customtkinter as ctk
import httpx
from PIL import Image, ImageDraw

from github_manager.ui.theme import colors_for_current_theme

_CACHE: dict[tuple[str, int], ctk.CTkImage] = {}
MAX_AVATAR_BYTES = 2_000_000


def _circular(image: Image.Image, size: int) -> Image.Image:
    image = image.convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    image.putalpha(mask)
    return image


class AvatarWidget(ctk.CTkLabel):
    """Shows initials immediately, then the real avatar when it downloads."""

    def __init__(self, master: tk.Misc, username: str, url: str = "", size: int = 32) -> None:
        super().__init__(master, text=username[:1].upper() or "?", width=size, height=size)
        self._size = size
        self._url = url
        colors = colors_for_current_theme()
        self.configure(
            fg_color=colors["card_border"],
            corner_radius=size // 2,
            font=ctk.CTkFont(size=max(11, size // 2), weight="bold"),
        )
        if url:
            self._load()

    def _load(self) -> None:
        key = (self._url, self._size)
        cached = _CACHE.get(key)
        if cached is not None:
            self.configure(image=cached, text="")
            return
        import threading

        threading.Thread(target=self._fetch, daemon=True, name="avatar").start()

    def _fetch(self) -> None:
        try:
            resp = httpx.get(
                self._url, timeout=8.0, follow_redirects=True, headers={"User-Agent": "GAM"}
            )
            if resp.status_code != 200 or len(resp.content) > MAX_AVATAR_BYTES:
                return
            image = _circular(Image.open(io.BytesIO(resp.content)), self._size * 2)
            ctk_image = ctk.CTkImage(
                light_image=image, dark_image=image, size=(self._size, self._size)
            )
        except Exception:
            return  # avatars are cosmetic; initials stay visible
        _CACHE[(self._url, self._size)] = ctk_image
        # winfo_exists() must not be called off the main thread; _apply guards itself.
        try:
            self.after(0, lambda: self._apply(ctk_image))
        except (RuntimeError, tk.TclError):
            pass  # widget gone or no main loop (e.g. during teardown)

    def _apply(self, image: ctk.CTkImage) -> None:
        try:
            self.configure(image=image, text="")
        except tk.TclError:
            pass
