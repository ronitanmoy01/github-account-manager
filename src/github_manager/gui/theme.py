"""GitHub-inspired dark/light palettes and the application QSS stylesheet."""

from __future__ import annotations

from string import Template

from PyQt5.QtCore import Qt  # noqa: F401
from PyQt5.QtGui import QGuiApplication

THEMES = ("system", "dark", "light")

DARK = {
    "bg": "#0D1117",
    "sidebar": "#161B22",
    "card": "#21262D",
    "card_alt": "#1C2128",
    "hover": "#30363D",
    "input": "#0D1117",
    "border": "#30363D",
    "text": "#F0F6FC",
    "muted": "#8B949E",
    "primary": "#238636",
    "primary_hover": "#2EA043",
    "success": "#3FB950",
    "warning": "#D29922",
    "error": "#F85149",
    "error_hover": "#DA3633",
    "accent": "#58A6FF",
    "selection": "rgba(56, 139, 253, 0.22)",
    "log_bg": "#0D1117",
}

LIGHT = {
    "bg": "#F6F8FA",
    "sidebar": "#FFFFFF",
    "card": "#FFFFFF",
    "card_alt": "#F6F8FA",
    "hover": "#EAEEF2",
    "input": "#FFFFFF",
    "border": "#D0D7DE",
    "text": "#1F2328",
    "muted": "#59636E",
    "primary": "#1F883D",
    "primary_hover": "#1A7F37",
    "success": "#1A7F37",
    "warning": "#9A6700",
    "error": "#CF222E",
    "error_hover": "#A40E26",
    "accent": "#0969DA",
    "selection": "rgba(9, 105, 218, 0.12)",
    "log_bg": "#F6F8FA",
}

_BADGES = {
    "connected": "success",
    "valid": "success",
    "success": "success",
    "starred": "warning",
    "following": "accent",
    "oauth app": "success",
    "pat": "accent",
    "invalid": "error",
    "spammy": "error",
    "public": "success",
    "error": "error",
    "expired": "error",
    "github app (retired)": "warning",
    "unknown": "muted",
    "not starred": "muted",
    "not following": "muted",
}

_active: dict[str, str] = dict(DARK)


def resolve(theme: str) -> str:
    """Resolve ``system`` against the OS colour scheme."""
    if theme in ("dark", "light"):
        return theme
    app = QGuiApplication.instance()
    if app is not None:
        try:
            # Qt 5 has no styleHints().colorScheme(); read the Windows AppsUseLightTheme value.
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            light, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if light else "dark"
        except Exception:
            pass
    return "light"


def mode() -> str:
    return "dark" if _active is DARK else "light"


def color(name: str) -> str:
    return _active.get(name, _active["text"])


def badge_color(label: str) -> str | None:
    """Token name for a status label / badge text, or None when it is plain text."""
    return _BADGES.get(label.strip().lower())


QSS = Template(
    """
* { font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif; font-size: 13px; color: $text; }
QMainWindow, QDialog { background: $bg; }
QWidget#sidebar { background: $sidebar; border-right: 1px solid $border; }
QLabel#brand { font-size: 20px; font-weight: 700; color: $text; }
QLabel#brandSub { font-size: 12px; color: $muted; }
QLabel#pageTitle { font-size: 26px; font-weight: 700; }
QLabel#sectionTitle { font-size: 15px; font-weight: 600; }
QLabel#statLabel { font-size: 12px; font-weight: 600; color: $muted; }
QLabel#statValue { font-size: 28px; font-weight: 700; }
QLabel[role="muted"] { color: $muted; }
QLabel[role="error"] { color: $error; }
QLabel[role="link"] { color: $accent; }
QLabel[role="big"] { font-size: 19px; font-weight: 700; }
QFrame#card { background: $card; border: 1px solid $border; border-radius: 12px; }
QFrame#card QLabel { background: transparent; }
QFrame#card QCheckBox, QFrame#card QPushButton { background: $card; }
QFrame#card QPushButton[variant="primary"] { background: $primary; }
QFrame#card QPushButton[variant="primary"]:hover { background: $primary_hover; }
QFrame#card QPushButton[variant="danger"] { background: $error; }
QFrame#card QPushButton[variant="danger"]:hover { background: $error_hover; }
QFrame#card QPushButton[variant="ghost"] { background: transparent; }
QFrame#card QPushButton[variant="ghost"]:hover { background: $hover; }
QFrame#card QPushButton:disabled { background: $card; color: $muted; }
QFrame#divider { background: $border; border: none; max-height: 1px; min-height: 1px; }
QPushButton { background: $card; border: 1px solid $border; border-radius: 7px; padding: 7px 15px; color: $text; font-weight: 500; }
QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $border; }
QPushButton:focus { border-color: $accent; }
QPushButton:disabled { color: $muted; background: $card; border-color: $border; }
QPushButton[variant="primary"] { background: $primary; border: 1px solid $primary; color: #ffffff; font-weight: 600; }
QPushButton[variant="primary"]:hover { background: $primary_hover; border-color: $primary_hover; }
QPushButton[variant="primary"]:focus { border-color: #ffffff; }
QPushButton[variant="primary"]:disabled { background: $card; border-color: $border; color: $muted; }
QPushButton[variant="danger"] { background: $error; border: 1px solid $error; color: #ffffff; font-weight: 600; }
QPushButton[variant="danger"]:hover { background: $error_hover; border-color: $error_hover; }
QPushButton[variant="danger"]:disabled { background: $card; border-color: $border; color: $muted; }
QPushButton[variant="ghost"] { background: transparent; border-color: transparent; }
QPushButton[variant="ghost"]:hover { background: $hover; }
QLineEdit, QComboBox { background: $input; border: 1px solid $border; border-radius: 7px; padding: 6px 11px; color: $text; selection-background-color: $accent; selection-color: #ffffff; }
QLineEdit:hover, QComboBox:hover { border-color: $muted; }
QLineEdit:focus, QComboBox:focus { border-color: $accent; }
QLineEdit:disabled { color: $muted; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background: $card; border: 1px solid $border; color: $text; selection-background-color: $hover; outline: 0; padding: 4px; }
QTableView, QTableWidget { background: $card; alternate-background-color: $card_alt; border: 1px solid $border; border-radius: 10px; gridline-color: transparent; selection-background-color: $selection; selection-color: $text; outline: 0; }
QTableView::item, QTableWidget::item { padding: 4px 6px; }
QTableView::item:hover, QTableWidget::item:hover { background: $hover; }
QHeaderView::section { background: transparent; color: $muted; border: none; border-bottom: 1px solid $border; padding: 9px 8px; font-size: 12px; font-weight: 600; }
QTableCornerButton::section { background: transparent; border: none; }
QCheckBox { spacing: 8px; background: transparent; }
QListWidget#nav { background: transparent; border: none; outline: 0; }
QListWidget#nav::item { padding: 8px 12px; margin: 2px 10px; border-radius: 7px; color: $muted; }
QListWidget#nav::item:hover { background: $hover; color: $text; }
QListWidget#nav::item:selected { background: $selection; color: $accent; font-weight: 600; }
QProgressBar { background: $hover; border: none; border-radius: 2px; max-height: 4px; }
QProgressBar::chunk { background: $accent; border-radius: 2px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QWidget#body { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 3px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border; border-radius: 3px; min-width: 28px; }
QScrollBar::handle:horizontal:hover { background: $muted; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QStatusBar { background: $sidebar; border-top: 1px solid $border; color: $muted; }
QStatusBar::item { border: none; }
QToolTip { background: $card; color: $text; border: 1px solid $border; padding: 4px; }
QMenu { background: $card; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 5px 18px; border-radius: 4px; }
QMenu::item:selected { background: $hover; }
"""
)


def apply(app, theme: str) -> str:
    """Apply the QSS for *theme* to *app*; returns the resolved mode."""
    global _active
    resolved = resolve(theme)
    _active = DARK if resolved == "dark" else LIGHT
    app.setStyle("Fusion")
    app.setStyleSheet(QSS.substitute(_active))
    return resolved
