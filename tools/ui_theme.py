"""
Shared 3D Tactile Theme Engine for Kareem Khaled's Desktop Studio Suite.
Supports:
  - "dark"  -> Obsidian Charcoal (neutral warm-dark, NOT navy blue)
  - "light" -> Warm Ivory Off-White (gentle on eyes, NOT harsh pure white)
Zero extra RAM/CPU overhead: pure QSS gradients & beveled borders (no heavy blur/drop-shadow shaders).
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Callable, Optional

TOOLS_DIR = Path(__file__).resolve().parent
THEME_FILE = TOOLS_DIR / "suite_theme.json"
LOGOS_DIR = TOOLS_DIR.parent / "logos"
ICONS_DIR = TOOLS_DIR / "icons"

BRAND_REGISTRY = {
    "PulseNet": {
        "file": str(TOOLS_DIR.parent / "main.py"),
        "icon": str(ICONS_DIR / "pulsenet.ico"),
        "logo": str(LOGOS_DIR / "PulseNet.png"),
        "accent": "#10b981",
        "accent_hover": "#34d399",
        "accent_lip": "#065f46",
    },
    "PortSentinel": {
        "file": str(TOOLS_DIR / "server_watch.py"),
        "icon": str(ICONS_DIR / "portsentinel.ico"),
        "logo": str(LOGOS_DIR / "PortSentinel.png"),
        "accent": "#f59e0b",
        "accent_hover": "#fbbf24",
        "accent_lip": "#92400e",
    },
    "TapForge": {
        "file": str(TOOLS_DIR / "auto_clicker.py"),
        "icon": str(ICONS_DIR / "tapforge.ico"),
        "logo": str(LOGOS_DIR / "TapForge.png"),
        "accent": "#f97316",
        "accent_hover": "#fb923c",
        "accent_lip": "#9a3412",
    },
    "SleepTimer": {
        "file": str(TOOLS_DIR / "auto_shutdown.py"),
        "icon": str(ICONS_DIR / "sleeptimer.ico"),
        "logo": str(LOGOS_DIR / "SleepTimer.png"),
        "accent": "#8b5cf6",
        "accent_hover": "#a78bfa",
        "accent_lip": "#5b21b6",
    },
    "PingRoute": {
        "file": str(TOOLS_DIR / "dns_switcher.py"),
        "icon": str(ICONS_DIR / "pingroute.ico"),
        "logo": str(LOGOS_DIR / "PingRoute.png"),
        "accent": "#14b8a6",
        "accent_hover": "#2dd4bf",
        "accent_lip": "#115e59",
    },
    "NetCut": {
        "file": str(TOOLS_DIR / "net_kill_switch.py"),
        "icon": str(ICONS_DIR / "netcut.ico"),
        "logo": str(LOGOS_DIR / "NetCut.png"),
        "accent": "#ef4444",
        "accent_hover": "#f87171",
        "accent_lip": "#991b1b",
    },
    "LaunchDock": {
        "file": str(TOOLS_DIR / "quick_launch.py"),
        "icon": str(ICONS_DIR / "launchdock.ico"),
        "logo": str(LOGOS_DIR / "LaunchDock.png"),
        "accent": "#eab308",
        "accent_hover": "#facc15",
        "accent_lip": "#854d0e",
    },
    "ChronoBell": {
        "file": str(TOOLS_DIR / "quick_alarm.py"),
        "icon": str(ICONS_DIR / "chronobell.ico"),
        "logo": str(LOGOS_DIR / "ChronoBell.png"),
        "accent": "#ec4899",
        "accent_hover": "#f472b6",
        "accent_lip": "#9d174d",
    },
    "SonicRip": {
        "file": str(TOOLS_DIR / "youtube_to_mp3.py"),
        "icon": str(ICONS_DIR / "sonicrip.ico"),
        "logo": str(LOGOS_DIR / "SonicRip.png"),
        "accent": "#f43f5e",
        "accent_hover": "#fb7185",
        "accent_lip": "#9f1239",
    },
    "StreamVault": {
        "file": str(TOOLS_DIR / "youtube_video_pro.py"),
        "icon": str(ICONS_DIR / "streamvault.ico"),
        "logo": str(LOGOS_DIR / "StreamVault.png"),
        "accent": "#dc2626",
        "accent_hover": "#ef4444",
        "accent_lip": "#7f1d1d",
    },
    "SoundDeck": {
        "file": str(TOOLS_DIR / "audio_switcher.py"),
        "icon": str(ICONS_DIR / "sounddeck.ico"),
        "logo": str(LOGOS_DIR / "SoundDeck.png"),
        "accent": "#22c55e",
        "accent_hover": "#4ade80",
        "accent_lip": "#166534",
    },
    "FrameCast": {
        "file": str(TOOLS_DIR / "screen_recorder.py"),
        "icon": str(ICONS_DIR / "framecast.ico"),
        "logo": str(LOGOS_DIR / "FrameCast.png"),
        "accent": "#e11d48",
        "accent_hover": "#f43f5e",
        "accent_lip": "#881337",
    },
    "SnapLens": {
        "file": str(TOOLS_DIR / "quick_shot.py"),
        "icon": str(ICONS_DIR / "snaplens.ico"),
        "logo": str(LOGOS_DIR / "SnapLens.png"),
        "accent": "#06b6d4",
        "accent_hover": "#22d3ee",
        "accent_lip": "#155e75",
    },
    "MorphOrb": {
        "file": str(TOOLS_DIR / "quick_convert_overlay.py"),
        "icon": str(ICONS_DIR / "morphorb.ico"),
        "logo": str(LOGOS_DIR / "MorphOrb.png"),
        "accent": "#a855f7",
        "accent_hover": "#c084fc",
        "accent_lip": "#6b21a8",
    },
    "AirBridge": {
        "file": str(TOOLS_DIR / "quick_drop.py"),
        "icon": str(ICONS_DIR / "airbridge.ico"),
        "logo": str(LOGOS_DIR / "AirBridge.png"),
        "accent": "#0ea5e9",
        "accent_hover": "#38bdf8",
        "accent_lip": "#075985",
    },
    "DeckView": {
        "file": str(TOOLS_DIR / "quick_slides_pro.py"),
        "icon": str(ICONS_DIR / "deckview.ico"),
        "logo": str(LOGOS_DIR / "DeckView.png"),
        "accent": "#ea580c",
        "accent_hover": "#f97316",
        "accent_lip": "#9a3412",
    },
    "ScriptPull": {
        "file": str(TOOLS_DIR / "quick_transcript_pro.py"),
        "icon": str(ICONS_DIR / "scriptpull.ico"),
        "logo": str(LOGOS_DIR / "ScriptPull.png"),
        "accent": "#65a30d",
        "accent_hover": "#84cc16",
        "accent_lip": "#3f6212",
    },
    "JellyCube": {
        "file": str(TOOLS_DIR / "jelly_desktop.py"),
        "icon": str(ICONS_DIR / "jellycube.ico"),
        "logo": str(LOGOS_DIR / "JellyCube.png"),
        "accent": "#d946ef",
        "accent_hover": "#e879f9",
        "accent_lip": "#86198f",
    },
    "VoxType": {
        "file": str(TOOLS_DIR.parent / "apps" / "voxtype" / "app.py"),
        "icon": str(ICONS_DIR / "voxtype.ico"),
        "logo": str(LOGOS_DIR / "VoxType.png"),
        "accent": "#10b981",
        "accent_hover": "#34d399",
        "accent_lip": "#065f46",
    },
}


def get_saved_theme() -> str:
    try:
        if THEME_FILE.exists():
            data = json.loads(THEME_FILE.read_text(encoding="utf-8"))
            mode = str(data.get("theme", "dark")).lower()
            if mode in ("dark", "light"):
                return mode
    except Exception:
        pass
    return "dark"


def set_saved_theme(mode: str) -> str:
    mode = "light" if str(mode).lower() == "light" else "dark"
    try:
        fd, tmp_path = tempfile.mkstemp(dir=str(TOOLS_DIR), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"theme": mode}, f, indent=2)
        os.replace(tmp_path, THEME_FILE)
    except Exception:
        pass
    return mode


def get_ctk_palette(mode: str = "dark", accent: str = "#10b981", accent_hover: str = "#34d399") -> dict:
    """3D Obsidian Dark & Warm Ivory Off-White palette for CustomTkinter/Tkinter apps."""
    if str(mode).lower() == "light":
        return {
            "mode": "light",
            "ctk_appearance": "Light",
            "bg": "#F2EFE9",
            "surface": "#FAF8F4",
            "surface_alt": "#EAE5DC",
            "surface_sunk": "#E4DFD5",
            "border": "#D1CBC0",
            "border_top": "#FFFFFF",
            "border_lip": "#BDB6A8",
            "text": "#1C1B19",
            "text_muted": "#5C574F",
            "btn_bg": "#FAF8F4",
            "btn_hover": "#EDE8DF",
            "btn_border": "#C5BEB2",
            "btn_text": "#1C1B19",
            "entry_bg": "#FFFFFF",
            "entry_border": "#C5BEB2",
            "accent": accent,
            "accent_hover": accent_hover,
            "accent_text": "#FFFFFF",
            "danger": "#DC2626",
            "danger_hover": "#B91C1C",
            "success": "#059669",
            "warning": "#D97706",
            "theme_dark_fg": "#E6E0D6",
            "theme_dark_text": "#4A463F",
            "theme_light_fg": accent,
            "theme_light_text": "#FFFFFF",
        }
    return {
        "mode": "dark",
        "ctk_appearance": "Dark",
        "bg": "#141416",
        "surface": "#1F1F24",
        "surface_alt": "#26262C",
        "surface_sunk": "#111114",
        "border": "#32323B",
        "border_top": "#474752",
        "border_lip": "#09090B",
        "text": "#F2F2F5",
        "text_muted": "#A1A1AA",
        "btn_bg": "#2B2B33",
        "btn_hover": "#393944",
        "btn_border": "#464652",
        "btn_text": "#F4F4F6",
        "entry_bg": "#121215",
        "entry_border": "#3A3A44",
        "accent": accent,
        "accent_hover": accent_hover,
        "accent_text": "#FFFFFF",
        "danger": "#DC2626",
        "danger_hover": "#EF4444",
        "success": "#10B981",
        "warning": "#F59E0B",
        "theme_dark_fg": accent,
        "theme_dark_text": "#FFFFFF",
        "theme_light_fg": "#2A2A32",
        "theme_light_text": "#A1A1AA",
    }


def get_pyqt_stylesheet(
    mode: str = "dark",
    accent: str = "#10b981",
    accent_hover: str = "#34d399",
    accent_lip: str = "#065f46",
) -> str:
    """
    Returns a studio-grade 3D tactile PyQt6 stylesheet.
    - dark  = Obsidian Charcoal (#141416, NOT navy!)
    - light = Warm Ivory Off-White (#F2EFE9, NOT harsh pure white!)
    - All labels/checkboxes/radios explicitly use transparent backgrounds so NO black boxes appear inside cards.
    """
    is_light = str(mode).lower() == "light"
    if is_light:
        bg = "#F2EFE9"
        card_top = "#FCFBF8"
        card_bot = "#F2EDE4"
        card_border_top = "#FFFFFF"
        card_border_side = "#DCD6CB"
        card_border_bot = "#C4BDB0"
        sunk_bg = "#EAE5DC"
        sunk_border = "#CFC8BC"
        text = "#1C1B19"
        subtext = "#5C574F"
        btn_top = "#FFFFFF"
        btn_bot = "#E7E1D7"
        btn_hover_top = "#FFFFFF"
        btn_hover_bot = "#EFEAE1"
        btn_border_top = "#FFFFFF"
        btn_border_side = "#D1C9BC"
        btn_border_bot = "#B5ACA0"
        input_bg = "#FFFFFF"
        input_border = "#CBC4B8"
        tab_idle = "#E7E2D9"
        tab_sel_top = "#FCFBF8"
        tab_sel_bot = "#F2EDE4"
        table_bg = "#FAF8F4"
        table_alt = "#F0ECE3"
        grid = "#DFD9CE"
        hdr_top = "#EFEAE1"
        hdr_bot = "#E2DCD1"
        scroll_bg = "#EAE5DC"
        scroll_handle = "#C4BDB0"
        scroll_hover = "#A8A093"
        sel_text = "#FFFFFF"
        danger_top = "#EF4444"
        danger_bot = "#DC2626"
        danger_lip = "#991B1B"
        disabled_bg = "#E5E0D7"
        disabled_fg = "#9C9589"
        disabled_border = "#D2CCC1"
        theme_seg_bg = "#E4DFD5"
        theme_seg_lip = "#CCC5B8"
    else:
        bg = "#141416"
        card_top = "#24242A"
        card_bot = "#1B1B20"
        card_border_top = "#3E3E48"
        card_border_side = "#2C2C34"
        card_border_bot = "#09090B"
        sunk_bg = "#111114"
        sunk_border = "#282830"
        text = "#F2F2F5"
        subtext = "#A1A1AA"
        btn_top = "#34343D"
        btn_bot = "#25252C"
        btn_hover_top = "#42424E"
        btn_hover_bot = "#2F2F38"
        btn_border_top = "#4E4E5A"
        btn_border_side = "#35353F"
        btn_border_bot = "#0B0B0F"
        input_bg = "#101013"
        input_border = "#363640"
        tab_idle = "#1C1C21"
        tab_sel_top = "#2B2B33"
        tab_sel_bot = "#202026"
        table_bg = "#16161A"
        table_alt = "#1C1C22"
        grid = "#272730"
        hdr_top = "#2B2B33"
        hdr_bot = "#202026"
        scroll_bg = "#141417"
        scroll_handle = "#3B3B46"
        scroll_hover = "#525260"
        sel_text = "#FFFFFF"
        danger_top = "#EF4444"
        danger_bot = "#B91C1C"
        danger_lip = "#6B1111"
        disabled_bg = "#1A1A1F"
        disabled_fg = "#52525B"
        disabled_border = "#26262D"
        theme_seg_bg = "#101013"
        theme_seg_lip = "#2E2E36"

    return f"""
QMainWindow, QDialog {{
    background-color: {bg};
    color: {text};
    font-family: "Segoe UI", "Cairo", "Tahoma", sans-serif;
    font-size: 13px;
}}
QWidget {{
    background-color: {bg};
    color: {text};
    font-family: "Segoe UI", "Cairo", "Tahoma", sans-serif;
    font-size: 13px;
}}
/* Transparent labels/checks so NO black boxes ever appear inside 3D cards */
QLabel, QCheckBox, QRadioButton {{
    background-color: transparent;
    border: none;
    color: {text};
}}
QLabel#Subtitle, QLabel#StatLabel, QLabel#Muted {{
    color: {subtext};
    font-size: 12px;
    background-color: transparent;
}}
QLabel#Title {{
    color: {text};
    font-size: 19px;
    font-weight: 800;
    background-color: transparent;
}}
QLabel#AccentTitle {{
    color: {accent};
    font-size: 19px;
    font-weight: 800;
    background-color: transparent;
}}
QLabel#StatValue {{
    color: {text};
    font-size: 17px;
    font-weight: 800;
    background-color: transparent;
}}
QLabel#Badge {{
    background-color: {sunk_bg};
    color: {accent};
    border: 1px solid {accent};
    border-radius: 9px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

/* 3D Raised Tactile Cards */
QFrame#Card, QFrame#card, QGroupBox {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {card_top}, stop:1 {card_bot});
    border-top: 1px solid {card_border_top};
    border-left: 1px solid {card_border_side};
    border-right: 1px solid {card_border_side};
    border-bottom: 3px solid {card_border_bot};
    border-radius: 13px;
}}
QGroupBox {{
    margin-top: 14px;
    padding: 14px 12px 10px 12px;
    font-weight: 700;
    color: {accent};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    background-color: {bg};
    color: {accent};
}}
QFrame#ThemeSegment {{
    background-color: {theme_seg_bg};
    border: 1px solid {theme_seg_lip};
    border-radius: 10px;
    padding: 2px;
}}

/* Scroll Areas */
QScrollArea {{
    background-color: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background-color: {bg};
}}

/* 3D Extruded Tactile Buttons (physically depress on :pressed) */
QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {btn_top}, stop:1 {btn_bot});
    color: {text};
    border-top: 1px solid {btn_border_top};
    border-left: 1px solid {btn_border_side};
    border-right: 1px solid {btn_border_side};
    border-bottom: 3px solid {btn_border_bot};
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 700;
}}
QPushButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {btn_hover_top}, stop:1 {btn_hover_bot});
    border-top: 1px solid {accent};
    border-left: 1px solid {accent};
    border-right: 1px solid {accent};
    border-bottom: 3px solid {accent_lip};
}}
QPushButton:pressed {{
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid {btn_border_bot};
}}
QPushButton:disabled {{
    background: {disabled_bg};
    color: {disabled_fg};
    border: 1px solid {disabled_border};
    border-bottom: 2px solid {disabled_border};
}}

/* 3D Accent / Start Buttons */
QPushButton#AccentBtn, QPushButton#StartBtn, QPushButton#PrimaryBtn, QPushButton#ThemeBtnActive {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {accent_hover}, stop:1 {accent});
    color: #FFFFFF;
    border-top: 1px solid {accent_hover};
    border-left: 1px solid {accent};
    border-right: 1px solid {accent};
    border-bottom: 3px solid {accent_lip};
}}
QPushButton#AccentBtn:hover, QPushButton#StartBtn:hover, QPushButton#PrimaryBtn:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {accent_hover}, stop:1 {accent_hover});
}}
QPushButton#AccentBtn:pressed, QPushButton#StartBtn:pressed, QPushButton#PrimaryBtn:pressed {{
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid {accent_lip};
}}

/* 3D Danger / Stop Buttons */
QPushButton#DangerBtn, QPushButton#StopBtn, QPushButton#StopRunBtn, QPushButton#RecBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {danger_top}, stop:1 {danger_bot});
    color: #FFFFFF;
    border-top: 1px solid #FCA5A5;
    border-left: 1px solid {danger_bot};
    border-right: 1px solid {danger_bot};
    border-bottom: 3px solid {danger_lip};
}}
QPushButton#DangerBtn:pressed, QPushButton#StopBtn:pressed, QPushButton#StopRunBtn:pressed, QPushButton#RecBtn:pressed {{
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid {danger_lip};
}}

/* Compact 3D Theme Segment Buttons */
QPushButton#ThemeBtnIdle {{
    background: transparent;
    color: {subtext};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 700;
}}
QPushButton#ThemeBtnIdle:hover {{
    color: {text};
    background-color: {sunk_bg};
}}
QPushButton#ThemeBtnActive {{
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 800;
}}

/* Sunken 3D Inputs */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox {{
    background-color: {input_bg};
    color: {text};
    border-top: 2px solid {card_border_bot};
    border-left: 1px solid {input_border};
    border-right: 1px solid {input_border};
    border-bottom: 1px solid {card_border_top};
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: {accent};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {accent};
    border-top: 2px solid {accent};
}}
QComboBox QAbstractItemView {{
    background-color: {card_top};
    color: {text};
    border: 1px solid {accent};
    selection-background-color: {accent};
    selection-color: #FFFFFF;
}}
QComboBox::drop-down {{
    border: none;
    padding-right: 6px;
}}

/* Tabs with 3D lift */
QTabWidget::pane {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {card_top}, stop:1 {card_bot});
    border-top: 1px solid {card_border_top};
    border-left: 1px solid {card_border_side};
    border-right: 1px solid {card_border_side};
    border-bottom: 3px solid {card_border_bot};
    border-radius: 12px;
    top: -1px;
}}
QTabBar::tab {{
    background-color: {tab_idle};
    color: {subtext};
    padding: 8px 16px;
    margin-right: 4px;
    border: 1px solid {card_border_side};
    border-bottom: none;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    font-weight: 700;
}}
QTabBar::tab:selected {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {tab_sel_top}, stop:1 {tab_sel_bot});
    color: {accent};
    border-top: 2px solid {accent};
    border-left: 1px solid {card_border_top};
    border-right: 1px solid {card_border_top};
}}
QTabBar::tab:hover:!selected {{
    color: {text};
}}

/* Tables & Lists */
QTableWidget, QListWidget, QTreeWidget {{
    background-color: {table_bg};
    alternate-background-color: {table_alt};
    color: {text};
    border: 1px solid {sunk_border};
    border-radius: 9px;
    gridline-color: {grid};
    selection-background-color: {accent};
    selection-color: {sel_text};
}}
QHeaderView::section {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {hdr_top}, stop:1 {hdr_bot});
    color: {text};
    padding: 7px 8px;
    border: none;
    border-right: 1px solid {grid};
    border-bottom: 2px solid {card_border_bot};
    font-weight: 700;
    font-size: 12px;
}}

/* Progress & Sliders */
QProgressBar {{
    background-color: {sunk_bg};
    color: {text};
    border-top: 2px solid {card_border_bot};
    border-bottom: 1px solid {card_border_top};
    border-radius: 7px;
    height: 15px;
    text-align: center;
    font-size: 11px;
    font-weight: 700;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {accent}, stop:1 {accent_hover});
    border-radius: 6px;
}}
QSlider::groove:horizontal {{
    height: 7px;
    background-color: {sunk_bg};
    border: 1px solid {sunk_border};
    border-radius: 4px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {accent}, stop:1 {accent_hover});
    border-radius: 4px;
}}
QSlider::handle:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 {accent_hover});
    border: 2px solid {accent_lip};
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}}

/* Checkboxes & Radios */
QCheckBox, QRadioButton {{
    spacing: 7px;
    padding: 2px;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 17px;
    height: 17px;
    background-color: {input_bg};
    border: 1px solid {input_border};
    border-radius: 5px;
}}
QRadioButton::indicator {{
    border-radius: 9px;
}}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background-color: {accent};
    border: 2px solid {accent_lip};
}}

/* Smooth Scrollbars */
QScrollBar:vertical {{
    background: {scroll_bg};
    width: 11px;
    border-radius: 5px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {scroll_handle};
    min-height: 28px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical:hover {{
    background: {scroll_hover};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    background: {scroll_bg};
    height: 11px;
    border-radius: 5px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {scroll_handle};
    min-width: 28px;
    border-radius: 5px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {scroll_hover};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Tooltips & Menus */
QToolTip {{
    background-color: {card_top};
    color: {text};
    border: 1px solid {accent};
    border-radius: 6px;
    padding: 4px 8px;
}}
QMenu {{
    background-color: {card_top};
    color: {text};
    border: 1px solid {card_border_side};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item:selected {{
    background-color: {accent};
    color: #FFFFFF;
    border-radius: 5px;
}}
"""


def _repolish(widget) -> None:
    try:
        st = widget.style()
        st.unpolish(widget)
        st.polish(widget)
        widget.update()
    except Exception:
        pass


def make_theme_switcher(on_change: Optional[Callable[[str], None]] = None, initial_mode: Optional[str] = None):
    """
    Creates a 3D segmented pair of TWO explicit buttons: [🌙 داكن] [☀️ أوف وايت].
    Returns (widget, set_mode_func).
    """
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton

    mode = initial_mode if initial_mode in ("dark", "light") else get_saved_theme()
    box = QFrame()
    box.setObjectName("ThemeSegment")
    lay = QHBoxLayout(box)
    lay.setContentsMargins(2, 2, 2, 2)
    lay.setSpacing(3)

    btn_dark = QPushButton("🌙 داكن")
    btn_dark.setCursor(Qt.CursorShape.PointingHandCursor)
    btn_dark.setToolTip("الوضع الليلي (Obsidian Charcoal)")

    btn_light = QPushButton("☀️ أوف وايت")
    btn_light.setCursor(Qt.CursorShape.PointingHandCursor)
    btn_light.setToolTip("الوضع الفاتح المريح (Warm Ivory Off-White)")

    lay.addWidget(btn_dark)
    lay.addWidget(btn_light)

    def _sync(m: str):
        m = "light" if str(m).lower() == "light" else "dark"
        btn_dark.setObjectName("ThemeBtnActive" if m == "dark" else "ThemeBtnIdle")
        btn_light.setObjectName("ThemeBtnActive" if m == "light" else "ThemeBtnIdle")
        _repolish(btn_dark)
        _repolish(btn_light)

    def _pick(m: str):
        saved = set_saved_theme(m)
        _sync(saved)
        if on_change is not None:
            on_change(saved)

    btn_dark.clicked.connect(lambda: _pick("dark"))
    btn_light.clicked.connect(lambda: _pick("light"))
    _sync(mode)
    return box, _sync


def attach_tray_minimize(
    window,
    app_name: str,
    icon_path: Optional[str] = None,
    on_hide: Optional[Callable[[], None]] = None,
    on_show: Optional[Callable[[], None]] = None,
    on_quit: Optional[Callable[[], None]] = None,
):
    """
    Attaches a low-RAM background System Tray icon + returns a 3D '🫥 إخفاء في الخلفية' button.
    When hidden, calls on_hide() so apps can pause UI repaint timers and minimize RAM/CPU use.
    """
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QAction, QIcon
    from PyQt6.QtWidgets import QApplication, QMenu, QPushButton, QSystemTrayIcon

    btn_hide = QPushButton("🫥 إخفاء")
    btn_hide.setCursor(Qt.CursorShape.PointingHandCursor)
    btn_hide.setToolTip("إخفاء الواجهة وتشغيل البرنامج في الخلفية لتقليل استهلاك الرام")

    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(window)
        ico = QIcon(icon_path) if (icon_path and os.path.exists(icon_path)) else window.windowIcon()
        tray.setIcon(ico)
        tray.setToolTip(f"{app_name} (يعمل في الخلفية)")

        menu = QMenu()
        act_show = QAction(f"إظهار {app_name}", window)
        act_quit = QAction("إغلاق نهائي", window)

        def _do_show():
            window.showNormal()
            window.raise_()
            window.activateWindow()
            if on_show is not None:
                on_show()

        def _do_hide():
            window.hide()
            if on_hide is not None:
                on_hide()
            try:
                tray.showMessage(
                    app_name,
                    "الواجهة مخفية الآن لتوفير الرام — اضغط مرتين على الأيقونة لإظهارها.",
                    QSystemTrayIcon.MessageIcon.Information,
                    2200,
                )
            except Exception:
                pass

        def _do_quit():
            tray.hide()
            if on_quit is not None:
                on_quit()
            else:
                setattr(window, "_force_quit_from_tray", True)
                window.close()
                QApplication.quit()

        act_show.triggered.connect(_do_show)
        act_quit.triggered.connect(_do_quit)
        menu.addAction(act_show)
        menu.addSeparator()
        menu.addAction(act_quit)
        tray.setContextMenu(menu)
        tray.activated.connect(
            lambda reason: _do_show()
            if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger)
            else None
        )
        tray.show()
        btn_hide.clicked.connect(_do_hide)
    else:
        btn_hide.clicked.connect(lambda: window.showMinimized())

    setattr(window, "_studio_tray_icon", tray)
    return btn_hide, tray
