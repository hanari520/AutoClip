# -*- coding: utf-8 -*-
"""AutoClip Studio Design Tokens & Dual-Theme QSS Engine.

Follows a 4px spacing grid, tonal surface hierarchy (canvas -> surface -> elevated),
1px hairline borders, and complete widget interaction states for both Light and Dark themes.
"""

STUDIO_LIGHT = {
    # Surfaces
    "canvas": "#F4F5F7",
    "rail": "#ECEEF2",
    "surface": "#FFFFFF",
    "surface_alt": "#F8F9FB",
    "input": "#FFFFFF",
    "hover": "#EEF2FF",
    "pressed": "#E0E7FF",
    "active_bg": "#E8F0FE",
    "badge_bg": "#EEF1F5",
    # Borders
    "border": "#E2E5EC",
    "border_strong": "#CBD2DF",
    # Brand & Semantic
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "primary_pressed": "#1E40AF",
    "secondary": "#EA580C",
    "secondary_hover": "#C2410C",
    "secondary_pressed": "#9A3412",
    "success": "#16A34A",
    "success_bg": "#DCFCE7",
    "warning": "#D97706",
    "warning_bg": "#FEF3C7",
    "error": "#DC2626",
    "error_bg": "#FEE2E2",
    "info_bg": "#DBEAFE",
    # Text
    "text": "#0F172A",
    "text_secondary": "#475569",
    "muted": "#64748B",
    "disabled": "#94A3B8",
    # Track & Accents
    "progress_track": "#E2E8F0",
    "scrollbar": "#CBD5E1",
    "scrollbar_hover": "#94A3B8",
    "log_bg": "#F8FAFC",
}

STUDIO_DARK = {
    # Surfaces
    "canvas": "#0B0F17",
    "rail": "#111622",
    "surface": "#161C2B",
    "surface_alt": "#1C2436",
    "input": "#0F1420",
    "hover": "#1F2A40",
    "pressed": "#263552",
    "active_bg": "#172554",
    "badge_bg": "#1E293B",
    # Borders
    "border": "#242E42",
    "border_strong": "#334155",
    # Brand & Semantic
    "primary": "#3B82F6",
    "primary_hover": "#60A5FA",
    "primary_pressed": "#2563EB",
    "secondary": "#F97316",
    "secondary_hover": "#FB923C",
    "secondary_pressed": "#EA580C",
    "success": "#22C55E",
    "success_bg": "#14532D",
    "warning": "#F59E0B",
    "warning_bg": "#451A03",
    "error": "#EF4444",
    "error_bg": "#450A0A",
    "info_bg": "#1E3A8A",
    # Text
    "text": "#F1F5F9",
    "text_secondary": "#CBD5E1",
    "muted": "#94A3B8",
    "disabled": "#64748B",
    # Track & Accents
    "progress_track": "#1E293B",
    "scrollbar": "#334155",
    "scrollbar_hover": "#475569",
    "log_bg": "#0D121D",
}

STUDIO_TOKENS = dict(STUDIO_LIGHT)


def set_studio_theme(theme_name: str) -> dict:
    """Mutate STUDIO_TOKENS in place so all modules share the active palette."""
    src = STUDIO_DARK if theme_name == "dark" else STUDIO_LIGHT
    STUDIO_TOKENS.clear()
    STUDIO_TOKENS.update(src)
    return STUDIO_TOKENS


def build_studio_qss(t: dict = None) -> str:
    t = t or STUDIO_TOKENS
    return f"""
/* ===== Base ===== */
QMainWindow, QDialog {{
    background: {t["canvas"]};
    color: {t["text"]};
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QWidget {{
    color: {t["text"]};
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QWidget#studioRoot, QWidget#studioWorkspace, QWidget#studioPage, QStackedWidget {{
    background: {t["canvas"]};
}}

QScrollArea {{
    border: none;
    background: {t["canvas"]};
}}

QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{
    background: {t["canvas"]};
}}

/* ===== Top Bar ===== */
QFrame#studioTopBar {{
    background: {t["surface"]};
    border: none;
    border-bottom: 1px solid {t["border"]};
}}

/* ===== Left Navigation Rail ===== */
QFrame#studioRail {{
    background: {t["rail"]};
    border: none;
    border-right: 1px solid {t["border"]};
}}

QLabel[railSection="true"] {{
    color: {t["muted"]};
    font-size: 11px;
    font-weight: 700;
    padding: 8px 12px 4px 12px;
    background: transparent;
}}

QPushButton[railNav="true"] {{
    background: transparent;
    color: {t["text_secondary"]};
    border: none;
    border-left: 3px solid transparent;
    border-radius: 6px;
    text-align: left;
    min-height: 34px;
    padding: 0 10px;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton[railNav="true"]:hover {{
    background: {t["hover"]};
    color: {t["text"]};
}}

QPushButton[railNav="true"][active="true"] {{
    background: {t["active_bg"]};
    border-left: 3px solid {t["primary"]};
    color: {t["primary"]};
    font-weight: 700;
}}

/* ===== Cards & GroupBoxes ===== */
QFrame[card="true"], QWidget[card="true"], QGroupBox {{
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QFrame[stepCard="true"] {{
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QFrame[stepCard="true"]:hover {{
    border: 1px solid {t["primary"]};
}}

QGroupBox {{
    margin-top: 12px;
    padding: 16px 14px 12px 14px;
    font-size: 13px;
    font-weight: 700;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {t["text"]};
    background: {t["surface"]};
}}

/* ===== Typography ===== */
QLabel {{
    color: {t["text"]};
    background: transparent;
}}

QLabel[heading="true"] {{
    font-size: 18px;
    font-weight: 700;
    color: {t["text"]};
}}

QLabel[title="true"] {{
    font-size: 14px;
    font-weight: 700;
    color: {t["text"]};
}}

QLabel[muted="true"] {{
    color: {t["muted"]};
    font-size: 12px;
}}

/* ===== Status Pills ===== */
QLabel[pill="done"] {{
    background: {t["success_bg"]};
    color: {t["success"]};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel[pill="pending"] {{
    background: {t["warning_bg"]};
    color: {t["warning"]};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel[pill="active"] {{
    background: {t["info_bg"]};
    color: {t["primary"]};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel[pill="error"] {{
    background: {t["error_bg"]};
    color: {t["error"]};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel[pill="idle"] {{
    background: {t["badge_bg"]};
    color: {t["muted"]};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}}

/* ===== Inputs ===== */
QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit {{
    background: {t["input"]};
    color: {t["text"]};
    border: 1px solid {t["border_strong"]};
    border-radius: 6px;
    padding: 5px 10px;
    min-height: 20px;
    selection-background-color: {t["primary"]};
    selection-color: #FFFFFF;
}}

QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{
    border: 1px solid {t["primary"]};
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 1px solid {t["primary"]};
}}

QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
    color: {t["disabled"]};
    background: {t["surface_alt"]};
    border-color: {t["border"]};
}}

QComboBox::drop-down {{
    border: none;
    width: 22px;
}}

QComboBox QAbstractItemView {{
    background: {t["surface"]};
    color: {t["text"]};
    border: 1px solid {t["border_strong"]};
    selection-background-color: {t["active_bg"]};
    selection-color: {t["primary"]};
    outline: 0;
}}

QCheckBox {{
    spacing: 6px;
    color: {t["text"]};
    background: transparent;
}}

/* ===== Buttons ===== */
QPushButton, QToolButton {{
    background: {t["surface"]};
    color: {t["text"]};
    border: 1px solid {t["border_strong"]};
    border-radius: 6px;
    min-height: 30px;
    padding: 0 12px;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton:hover, QToolButton:hover {{
    background: {t["hover"]};
    border-color: {t["primary"]};
    color: {t["primary"]};
}}

QPushButton:pressed, QToolButton:pressed {{
    background: {t["pressed"]};
}}

QPushButton:disabled, QToolButton:disabled {{
    color: {t["disabled"]};
    background: {t["surface_alt"]};
    border-color: {t["border"]};
}}

QPushButton[role="primary"] {{
    background: {t["primary"]};
    color: #FFFFFF;
    border: 1px solid {t["primary"]};
    min-height: 34px;
    padding: 0 16px;
    font-weight: 700;
}}

QPushButton[role="primary"]:hover {{
    background: {t["primary_hover"]};
    border-color: {t["primary_hover"]};
    color: #FFFFFF;
}}

QPushButton[role="primary"]:pressed {{
    background: {t["primary_pressed"]};
    border-color: {t["primary_pressed"]};
}}

QPushButton[role="secondary"] {{
    background: {t["secondary"]};
    color: #FFFFFF;
    border: 1px solid {t["secondary"]};
    min-height: 34px;
    padding: 0 14px;
    font-weight: 700;
}}

QPushButton[role="secondary"]:hover {{
    background: {t["secondary_hover"]};
    border-color: {t["secondary_hover"]};
    color: #FFFFFF;
}}

QPushButton[role="secondary"]:pressed {{
    background: {t["secondary_pressed"]};
}}

QPushButton[role="danger"] {{
    background: {t["error"]};
    color: #FFFFFF;
    border: 1px solid {t["error"]};
    min-height: 30px;
    font-weight: 700;
}}

QPushButton[role="ghost"] {{
    background: transparent;
    border: 1px solid transparent;
    color: {t["text_secondary"]};
    min-height: 28px;
    padding: 0 8px;
}}

QPushButton[role="ghost"]:hover {{
    background: {t["hover"]};
    color: {t["primary"]};
}}

QPushButton[chip="true"] {{
    background: {t["active_bg"]};
    color: {t["primary"]};
    border: 1px solid {t["border"]};
    border-radius: 12px;
    min-height: 24px;
    padding: 0 10px;
    font-size: 12px;
}}

QPushButton[chip="true"]:hover {{
    background: {t["error_bg"]};
    color: {t["error"]};
    border-color: {t["error"]};
}}

/* ===== Bottom Status & Log Dock ===== */
QFrame#studioBottomDock {{
    background: {t["surface"]};
    border: none;
    border-top: 1px solid {t["border"]};
}}

QProgressBar {{
    background: {t["progress_track"]};
    border: none;
    border-radius: 4px;
    min-height: 8px;
    max-height: 8px;
    text-align: center;
    color: transparent;
}}

QProgressBar::chunk {{
    background: {t["primary"]};
    border-radius: 4px;
}}

/* ===== Tabs / Scrollbars / Splitters ===== */
QTabWidget::pane {{
    border: none;
    background: transparent;
}}

QTabBar::tab {{
    height: 0px;
    width: 0px;
    margin: 0px;
    padding: 0px;
    border: none;
}}

QScrollArea {{
    border: none;
    background: {t["canvas"]};
}}

/* ===== Tables & Headers ===== */
QTableWidget, QTableView {{
    background: {t["input"]};
    alternate-background-color: {t["surface_alt"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 6px;
    gridline-color: {t["border"]};
    selection-background-color: {t["active_bg"]};
    selection-color: {t["primary"]};
    outline: 0;
}}

QTableWidget::item, QTableView::item {{
    padding: 4px 8px;
    color: {t["text"]};
    border: none;
}}

QTableWidget::item:hover, QTableView::item:hover {{
    background: {t["hover"]};
}}

QTableWidget::item:selected, QTableView::item:selected {{
    background: {t["active_bg"]};
    color: {t["primary"]};
}}

QHeaderView::section {{
    background: {t["surface_alt"]};
    color: {t["text_secondary"]};
    border: none;
    border-bottom: 1px solid {t["border"]};
    border-right: 1px solid {t["border"]};
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 700;
}}

QTableCornerButton::section {{
    background: {t["surface_alt"]};
    border: none;
    border-bottom: 1px solid {t["border"]};
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {t["scrollbar"]};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t["scrollbar_hover"]};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: {t["scrollbar"]};
    border-radius: 4px;
    min-width: 24px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {t["scrollbar_hover"]};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: none;
    width: 0px;
}}

QSplitter::handle {{
    background: {t["border"]};
}}

QSplitter::handle:vertical {{
    height: 4px;
}}

QSplitter::handle:horizontal {{
    width: 4px;
}}
"""
