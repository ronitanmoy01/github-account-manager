"""Circular avatars: initials immediately, the downloaded picture once cached."""

from __future__ import annotations

from collections.abc import Callable

import httpx
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPixmap
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QWidget

from github_manager.gui import theme
from github_manager.gui.worker import run_task

MAX_AVATAR_BYTES = 2_000_000
_CACHE: dict[tuple[str, int], QPixmap] = {}
_PLACEHOLDERS: dict[tuple[str, int, str], QPixmap] = {}
_INFLIGHT: set[tuple[str, int]] = set()
_WAITERS: dict[tuple[str, int], list[Callable[[], None]]] = {}


def _fetch(url: str, size: int) -> QImage | None:
    """Worker-thread part: download and circular-crop into a QImage (GUI-thread safe)."""
    try:
        resp = httpx.get(url, timeout=8.0, follow_redirects=True, headers={"User-Agent": "GAM"})
        if resp.status_code != 200 or len(resp.content) > MAX_AVATAR_BYTES:
            return None
        source = QImage.fromData(resp.content)
        if source.isNull():
            return None
        d = size * 2
        source = source.scaled(
            d,
            d,
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation,
        )
        result = QImage(d, d, QImage.Format_ARGB32_Premultiplied)
        result.fill(Qt.transparent)
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addEllipse(QRectF(0, 0, d, d))
        painter.setClipPath(clip)
        painter.drawImage((d - source.width()) // 2, (d - source.height()) // 2, source)
        painter.end()
        return result
    except Exception:
        return None  # avatars are cosmetic; initials stay visible


def _finish(key: tuple[str, int], image: QImage | None) -> None:
    _INFLIGHT.discard(key)
    waiters = _WAITERS.pop(key, [])
    if image is None:
        return  # download failed; initials stay visible
    pix = QPixmap.fromImage(image)
    pix.setDevicePixelRatio(2.0)
    _CACHE[key] = pix
    for notify in waiters:
        try:
            notify()
        except RuntimeError:
            pass  # widget/model was destroyed while the download was in flight


def _placeholder(username: str, size: int) -> QPixmap:
    initial = (username[:1] or "?").upper()
    key = (initial, size, theme.mode())
    cached = _PLACEHOLDERS.get(key)
    if cached is not None:
        return cached
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(theme.color("hover")))
    painter.drawEllipse(0, 0, size * 2, size * 2)
    font = QFont()
    font.setPixelSize(int(size * 0.85))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor(theme.color("muted")))
    painter.drawText(QRectF(0, 0, size * 2, size * 2), Qt.AlignCenter, initial)
    painter.end()
    pix.setDevicePixelRatio(2.0)
    _PLACEHOLDERS[key] = pix
    return pix


def avatar_pixmap(
    username: str,
    url: str,
    size: int = 28,
    on_loaded: Callable[[], None] | None = None,
) -> QPixmap:
    """Cached circular avatar, or an initials placeholder while the download runs."""
    key = (url, size)
    pix = _CACHE.get(key) if url else None
    if pix is not None:
        return pix
    if url:
        if on_loaded is not None:
            waiters = _WAITERS.setdefault(key, [])
            if on_loaded not in waiters:
                waiters.append(on_loaded)
        if key not in _INFLIGHT:
            _INFLIGHT.add(key)
            run_task(_fetch, url, size, on_result=lambda image, k=key: _finish(k, image))
    return _placeholder(username, size)


class AvatarWidget(QLabel):
    def __init__(
        self, username: str, url: str = "", size: int = 32, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._url = url
        self._initial = (username[:1] or "?").upper()
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignCenter)
        self._show_initials()
        if url:
            self._load(url)

    def _show_initials(self) -> None:
        self.setPixmap(QPixmap())
        self.setText(self._initial)
        self.setStyleSheet(
            f"background: {theme.color('hover')}; border-radius: {self._size // 2}px; "
            f"color: {theme.color('muted')}; font-weight: 700; "
            f"font-size: {max(11, self._size // 2)}px;"
        )

    def _load(self, url: str) -> None:
        key = (url, self._size)
        cached = _CACHE.get(key)
        if cached is not None:
            self._apply(key, cached)
            return
        avatar_pixmap(
            self._initial,
            url,
            self._size,
            on_loaded=lambda: self._apply(key, _CACHE[key]),
        )

    def _apply(self, key: tuple[str, int], pix: QPixmap) -> None:
        if key[0] != self._url:
            return
        try:
            self.setText("")
            self.setStyleSheet("background: transparent;")
            self.setPixmap(pix)
        except RuntimeError:
            pass  # widget was destroyed while the download was in flight


class AvatarLabel(QWidget):
    """Avatar + username side by side, for detail rows."""

    def __init__(self, username: str, url: str = "", size: int = 24, parent: QWidget | None = None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(AvatarWidget(username, url, size))
        row.addWidget(QLabel(username), 1)
