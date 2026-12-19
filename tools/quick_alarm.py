"""
ChronoBell - المنبه والتايمر الذكي الخارق
مؤقت تنازلي سريع (10د، 20د [ثلث ساعة]، 30د، 1ساعة)، منبه بوقت محدد، ونظام رنين إنذار عالي ومستمر.
"""

import sys
import os
import json
import math
import time
import ctypes
import tempfile
import threading
import winsound
from datetime import datetime, timedelta

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QSpinBox, QTimeEdit, QComboBox,
    QCheckBox, QMessageBox, QTabWidget, QSystemTrayIcon, QMenu,
    QProgressBar, QScrollArea, QGridLayout
)
from PyQt6.QtCore import Qt, QTimer, QTime
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
import ui_theme

APP_BRAND = "ChronoBell"
ACCENT = "#ec4899"
ACCENT_HOVER = "#f472b6"
ACCENT_LIP = "#9d174d"

CONFIG_PATH = os.path.join(_TOOLS_DIR, "quick_alarm_config.json")
ICON_PATH = os.path.join(_TOOLS_DIR, "icons", "chronobell.ico")


def load_config() -> dict:
    defaults = {
        "sound_index": 0,
        "always_on_top": False,
        "custom_hours": 0,
        "custom_mins": 20,
        "custom_secs": 0,
    }
    if not os.path.exists(CONFIG_PATH):
        return defaults
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return defaults
        return {
            "sound_index": max(0, min(3, int(data.get("sound_index", 0)))),
            "always_on_top": bool(data.get("always_on_top", False)),
            "custom_hours": max(0, min(23, int(data.get("custom_hours", 0)))),
            "custom_mins": max(0, min(59, int(data.get("custom_mins", 20)))),
            "custom_secs": max(0, min(59, int(data.get("custom_secs", 0)))),
        }
    except Exception:
        return defaults


def save_config(cfg: dict) -> None:
    try:
        folder = os.path.dirname(CONFIG_PATH)
        fd, tmp_path = tempfile.mkstemp(prefix=".qa_cfg_", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, CONFIG_PATH)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    except Exception:
        pass


def _theme_tokens(mode: str) -> dict:
    if str(mode).lower() == "light":
        return {
            "hdr_top": "#FCFBF8",
            "hdr_bot": "#EFEAE1",
            "hdr_border_top": "#FFFFFF",
            "hdr_border_side": "#DCD6CB",
            "hdr_border_bot": "#C4BDB0",
            "sunk_bg": "#EAE5DC",
            "sunk_border": "#CFC8BC",
            "sunk_top": "#CFC8BC",
            "sunk_bot": "#FFFFFF",
            "text": "#1C1B19",
            "sub": "#5C574F",
            "accent_txt": "#BE185D",
            "green_txt": "#047857",
            "amber_txt": "#B45309",
            "amber_bg": "rgba(217, 119, 6, 0.14)",
            "amber_border": "#D97706",
            "red_txt": "#B91C1C",
            "purple_txt": "#6D28D9",
            "flash_alt": "#1C1B19",
        }
    return {
        "hdr_top": "#27272F",
        "hdr_bot": "#1C1C22",
        "hdr_border_top": "#444450",
        "hdr_border_side": "#30303A",
        "hdr_border_bot": "#09090B",
        "sunk_bg": "#111114",
        "sunk_border": "#2A2A33",
        "sunk_top": "#09090B",
        "sunk_bot": "#2F2F38",
        "text": "#F2F2F5",
        "sub": "#A1A1AA",
        "accent_txt": "#F472B6",
        "green_txt": "#34D399",
        "amber_txt": "#FBBF24",
        "amber_bg": "rgba(245, 158, 11, 0.14)",
        "amber_border": "#F59E0B",
        "red_txt": "#F87171",
        "purple_txt": "#C084FC",
        "flash_alt": "#FFFFFF",
    }


def _build_stylesheet(mode: str) -> str:
    t = _theme_tokens(mode)
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=ACCENT, accent_hover=ACCENT_HOVER, accent_lip=ACCENT_LIP
    )
    extra = f"""
QFrame#Header {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['hdr_top']}, stop:1 {t['hdr_bot']});
    border-top: 1px solid {t['hdr_border_top']};
    border-left: 4px solid {ACCENT};
    border-right: 1px solid {t['hdr_border_side']};
    border-bottom: 3px solid {t['hdr_border_bot']};
    border-radius: 14px;
}}
QLabel#HeaderTitle {{
    color: {t['text']};
    font-size: 20px;
    font-weight: 900;
}}
QLabel#HeaderDesc {{
    color: {t['sub']};
    font-size: 12px;
}}
QFrame#DisplayCard {{
    background-color: {t['sunk_bg']};
    border-top: 2px solid {t['sunk_top']};
    border-left: 1px solid {t['sunk_border']};
    border-right: 1px solid {t['sunk_border']};
    border-bottom: 1px solid {t['sunk_bot']};
    border-radius: 16px;
}}
QLabel#DigitalTimer {{
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 50px;
    font-weight: 900;
    color: {t['accent_txt']};
    qproperty-alignment: AlignCenter;
}}
QLabel#TimerStatus {{
    font-size: 13px;
    color: {t['sub']};
    qproperty-alignment: AlignCenter;
    font-weight: 700;
}}
QLabel#SectionHint {{
    font-weight: 700;
    color: {t['sub']};
    font-size: 12px;
}}
QLabel#AlarmDescLbl {{
    color: {t['accent_txt']};
    font-size: 13px;
    font-weight: 800;
}}
QPushButton#PresetBtn {{
    padding: 9px 10px;
    font-size: 12px;
    font-weight: 700;
}}
QPushButton#StartBtn, QPushButton#StopRunBtn {{
    font-size: 15px;
    font-weight: 900;
    border-radius: 11px;
    padding: 12px 18px;
}}
QPushButton#PauseBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fbbf24, stop:1 #f59e0b);
    color: #1C1B19;
    border-top: 1px solid #fde68a;
    border-left: 1px solid #f59e0b;
    border-right: 1px solid #f59e0b;
    border-bottom: 3px solid #92400e;
    font-size: 14px;
    font-weight: 800;
    border-radius: 11px;
    padding: 12px 14px;
}}
QPushButton#PauseBtn:pressed {{
    padding-top: 14px;
    padding-bottom: 10px;
    border-bottom: 1px solid #92400e;
}}
QPushButton#PauseBtn:disabled {{
    background: {t['sunk_bg']};
    color: {t['sub']};
    border: 1px solid {t['sunk_border']};
}}
QPushButton#StopAlarmBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f87171, stop:1 #dc2626);
    color: #FFFFFF;
    font-size: 16px;
    font-weight: 900;
    border-top: 1px solid #fca5a5;
    border-left: 1px solid #dc2626;
    border-right: 1px solid #dc2626;
    border-bottom: 4px solid #7f1d1d;
    border-radius: 12px;
    padding: 13px 18px;
}}
QPushButton#SnoozeBtn {{
    background-color: {t['amber_bg']};
    color: {t['amber_txt']};
    font-size: 14px;
    font-weight: 800;
    border: 1.5px solid {t['amber_border']};
    border-bottom: 3px solid {t['amber_border']};
    border-radius: 12px;
    padding: 13px 14px;
}}
QPushButton#ResetBtn {{
    font-size: 14px;
    font-weight: 800;
    border-radius: 11px;
    padding: 12px 14px;
}}
"""
    return base + "\n" + extra


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


class QuickAlarmApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — المنبه والمؤقت الذكي")
        self.resize(640, 720)
        self.setMinimumSize(460, 460)

        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        self._cfg = load_config()
        self._theme_mode = ui_theme.get_saved_theme()
        self._is_hidden_to_tray = False
        self._status_tone = "muted"
        self._status_bold = False
        self._status_size = 13

        # Timer / Alarm state (monotonic & wall-clock accurate)
        self.mode = "timer"  # 'timer' or 'alarm'
        self.total_seconds = 1200  # Default 20 mins (ثلث ساعة)
        self.remaining_seconds = 1200
        self.is_running = False
        self.is_paused = False
        self._end_monotonic = None
        self.target_alarm_time = None  # datetime when mode == 'alarm'
        self._alarm_qtime = None

        # Ringing & preview state
        self.is_ringing = False
        self._ring_stop_event = threading.Event()
        self.ringing_thread = None
        self._preview_lock = threading.Lock()
        self.flash_state = False

        self.timer_ticker = QTimer(self)
        self.timer_ticker.setInterval(250)
        self.timer_ticker.timeout.connect(self.on_tick)

        self.flash_ticker = QTimer(self)
        self.flash_ticker.setInterval(400)
        self.flash_ticker.timeout.connect(self.on_flash)

        self.init_ui()
        self._apply_theme(self._theme_mode)
        self._apply_loaded_config()
        self._configure_tray_menu()

        # Escape key stops ringing immediately
        self._esc_shortcut = QShortcut(QKeySequence("Escape"), self)
        self._esc_shortcut.activated.connect(self._on_escape_pressed)

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)

        # 1. Header
        header = QFrame()
        header.setObjectName("Header")
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(14, 11, 14, 11)
        h_layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        title = QLabel(f"🔔 {APP_BRAND}")
        title.setObjectName("HeaderTitle")

        self._theme_widget, self._sync_theme_btns = ui_theme.make_theme_switcher(
            on_change=self._apply_theme, initial_mode=self._theme_mode
        )
        self._hide_btn, self.tray_icon = ui_theme.attach_tray_minimize(
            self,
            APP_BRAND,
            ICON_PATH,
            on_hide=self._on_tray_hide,
            on_show=self._on_tray_show,
            on_quit=self.force_exit,
        )

        top_row.addWidget(title)
        top_row.addStretch()
        top_row.addWidget(self._hide_btn)
        top_row.addWidget(self._theme_widget)
        h_layout.addLayout(top_row)

        desc = QLabel("المنبه والمؤقت الذكي فائق الدقة مع أصوات إنذار عالية ووضع خلفية موفر للرام")
        desc.setObjectName("HeaderDesc")
        desc.setWordWrap(True)
        h_layout.addWidget(desc)
        outer.addWidget(header)

        # Scrollable main body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        main_layout = QVBoxLayout(scroll_content)
        main_layout.setContentsMargins(0, 2, 4, 4)
        main_layout.setSpacing(12)

        # 2. Main Display Card
        display_card = QFrame()
        display_card.setObjectName("DisplayCard")
        d_layout = QVBoxLayout(display_card)
        d_layout.setContentsMargins(16, 16, 16, 16)
        d_layout.setSpacing(8)

        self.display_label = QLabel("00:20:00")
        self.display_label.setObjectName("DigitalTimer")
        d_layout.addWidget(self.display_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        d_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("جاهز للبدء - ثلث ساعة (20 دقيقة)")
        self.status_label.setObjectName("TimerStatus")
        self.status_label.setWordWrap(True)
        d_layout.addWidget(self.status_label)

        # Ringing Alert Box (Hidden initially)
        self.ringing_widget = QWidget()
        rw_layout = QHBoxLayout(self.ringing_widget)
        rw_layout.setContentsMargins(0, 8, 0, 0)
        rw_layout.setSpacing(10)

        self.stop_alarm_btn = QPushButton("⏹️ إيقاف الرنين الآن! (Esc)")
        self.stop_alarm_btn.setObjectName("StopAlarmBtn")
        self.stop_alarm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_alarm_btn.clicked.connect(self.stop_alarm)

        self.snooze_btn = QPushButton("💤 غفوة +5د")
        self.snooze_btn.setObjectName("SnoozeBtn")
        self.snooze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.snooze_btn.clicked.connect(self.snooze_alarm)

        rw_layout.addWidget(self.stop_alarm_btn, 2)
        rw_layout.addWidget(self.snooze_btn, 1)
        self.ringing_widget.setVisible(False)
        d_layout.addWidget(self.ringing_widget)

        main_layout.addWidget(display_card)

        # 3. Mode Tabs (Countdown Timer vs Alarm Clock)
        self.tabs = QTabWidget()

        # Tab A: Countdown Timer
        timer_tab = QWidget()
        tt_layout = QVBoxLayout(timer_tab)
        tt_layout.setContentsMargins(14, 14, 14, 14)
        tt_layout.setSpacing(12)

        preset_lbl = QLabel("⚡ اختصارات سريعة بنقرة واحدة:")
        preset_lbl.setObjectName("SectionHint")
        tt_layout.addWidget(preset_lbl)

        preset_grid = QGridLayout()
        preset_grid.setSpacing(8)
        presets = [
            ("10 دقائق", 10 * 60),
            ("ثلث ساعة (20د)", 20 * 60),
            ("نصف ساعة (30د)", 30 * 60),
            ("ساعة كاملة (60د)", 60 * 60),
        ]
        for idx, (label, secs) in enumerate(presets):
            btn = QPushButton(label)
            btn.setObjectName("PresetBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, s=secs, l=label: self.set_preset(s, l))
            preset_grid.addWidget(btn, idx // 2, idx % 2)
        tt_layout.addLayout(preset_grid)

        custom_lbl = QLabel("⏱️ أو حدد وقت مخصص:")
        custom_lbl.setObjectName("SectionHint")
        tt_layout.addWidget(custom_lbl)

        custom_grid = QGridLayout()
        custom_grid.setSpacing(8)
        self.spin_hours = QSpinBox()
        self.spin_hours.setRange(0, 23)
        self.spin_hours.setSuffix(" س")

        self.spin_mins = QSpinBox()
        self.spin_mins.setRange(0, 59)
        self.spin_mins.setValue(20)
        self.spin_mins.setSuffix(" د")

        self.spin_secs = QSpinBox()
        self.spin_secs.setRange(0, 59)
        self.spin_secs.setValue(0)
        self.spin_secs.setSuffix(" ث")

        custom_set_btn = QPushButton("تطبيق الوقت المخصص")
        custom_set_btn.setObjectName("AccentBtn")
        custom_set_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        custom_set_btn.clicked.connect(self.apply_custom_timer)

        custom_grid.addWidget(QLabel("ساعات:"), 0, 0)
        custom_grid.addWidget(self.spin_hours, 0, 1)
        custom_grid.addWidget(QLabel("دقائق:"), 0, 2)
        custom_grid.addWidget(self.spin_mins, 0, 3)
        custom_grid.addWidget(QLabel("ثواني:"), 0, 4)
        custom_grid.addWidget(self.spin_secs, 0, 5)
        custom_grid.addWidget(custom_set_btn, 1, 0, 1, 6)
        tt_layout.addLayout(custom_grid)
        tt_layout.addStretch()

        self.tabs.addTab(timer_tab, "⏳ مؤقت تنازلي (Timer)")

        # Tab B: Alarm Clock (Specific time of day)
        alarm_tab = QWidget()
        at_layout = QVBoxLayout(alarm_tab)
        at_layout.setContentsMargins(14, 14, 14, 14)
        at_layout.setSpacing(12)

        alarm_lbl = QLabel("🔔 ضبط المنبه ليرن في توقيت محدد اليوم:")
        alarm_lbl.setObjectName("SectionHint")
        at_layout.addWidget(alarm_lbl)

        alarm_row = QHBoxLayout()
        self.time_edit = QTimeEdit()
        now_plus_30 = QTime.currentTime().addSecs(1800)
        self.time_edit.setTime(now_plus_30)
        self.time_edit.setDisplayFormat("hh:mm AP")

        set_alarm_time_btn = QPushButton("🎯 ضبط توقيت المنبه")
        set_alarm_time_btn.setObjectName("AccentBtn")
        set_alarm_time_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        set_alarm_time_btn.clicked.connect(self.apply_alarm_time)

        alarm_row.addWidget(QLabel("الساعة المستهدفة:"))
        alarm_row.addWidget(self.time_edit, 1)
        alarm_row.addWidget(set_alarm_time_btn)
        at_layout.addLayout(alarm_row)

        self.alarm_desc_lbl = QLabel("المنبه مضبوط ليرن بعد: --")
        self.alarm_desc_lbl.setObjectName("AlarmDescLbl")
        self.alarm_desc_lbl.setWordWrap(True)
        at_layout.addWidget(self.alarm_desc_lbl)
        at_layout.addStretch()

        self.tabs.addTab(alarm_tab, "🔔 منبه بميعاد (Alarm Clock)")
        main_layout.addWidget(self.tabs)

        # 4. Sound & Options Panel
        opts_frame = QFrame()
        opts_frame.setObjectName("Card")
        opts_v = QVBoxLayout(opts_frame)
        opts_v.setContentsMargins(12, 10, 12, 10)
        opts_v.setSpacing(8)

        sound_row = QHBoxLayout()
        sound_row.addWidget(QLabel("🔊 نغمة الصوت:"))
        self.sound_combo = QComboBox()
        self.sound_combo.addItems([
            "🚨 إنذار طوارئ حاد (High Alert)",
            "⏰ منبه ديجيتال متقطع (Classic Digital)",
            "⚡ زعيق نيون قوي (Fast Beep Pulse)",
            "🎶 تنبيه هادئ (Soft Chime)",
        ])
        self.sound_combo.currentIndexChanged.connect(self._persist_settings)
        sound_row.addWidget(self.sound_combo, 1)

        test_sound_btn = QPushButton("🎵 تجربة")
        test_sound_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        test_sound_btn.clicked.connect(self.preview_sound)
        sound_row.addWidget(test_sound_btn)
        opts_v.addLayout(sound_row)

        self.pin_checkbox = QCheckBox("📌 تثبيت النافذة في المقدمة دائماً (Always on Top)")
        self.pin_checkbox.toggled.connect(self.toggle_pin)
        opts_v.addWidget(self.pin_checkbox)

        main_layout.addWidget(opts_frame)

        # 5. Bottom Action Controls (Start / Pause / Reset)
        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(10)

        self.start_btn = QPushButton("▶️ تشغيل المؤقت")
        self.start_btn.setObjectName("StartBtn")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.toggle_timer)

        self.pause_btn = QPushButton("⏸️ إيقاف مؤقت")
        self.pause_btn.setObjectName("PauseBtn")
        self.pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_btn.clicked.connect(self.pause_timer)
        self.pause_btn.setEnabled(False)

        self.reset_btn = QPushButton("🔄 إعادة ضبط")
        self.reset_btn.setObjectName("ResetBtn")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.clicked.connect(self.reset_timer)

        controls_layout.addWidget(self.start_btn, 2)
        controls_layout.addWidget(self.pause_btn, 1)
        controls_layout.addWidget(self.reset_btn, 1)
        main_layout.addLayout(controls_layout)

        main_layout.addStretch()
        scroll.setWidget(scroll_content)
        outer.addWidget(scroll, 1)

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        if hasattr(self, "_sync_theme_btns"):
            self._sync_theme_btns(self._theme_mode)
        self._refresh_status_style()
        if not self.is_ringing:
            self._refresh_display_color()
        _repolish(self.start_btn)

    def _refresh_display_color(self):
        t = _theme_tokens(self._theme_mode)
        self.display_label.setStyleSheet(f"color: {t['accent_txt']};")

    def _refresh_status_style(self):
        t = _theme_tokens(self._theme_mode)
        tone_map = {
            "accent": t["accent_txt"],
            "green": t["green_txt"],
            "amber": t["amber_txt"],
            "red": t["red_txt"],
            "purple": t["purple_txt"],
            "muted": t["sub"],
        }
        col = tone_map.get(self._status_tone, t["sub"])
        weight = "900" if self._status_size >= 14 else ("700" if self._status_bold else "600")
        self.status_label.setStyleSheet(f"color: {col}; font-size: {self._status_size}px; font-weight: {weight};")

    def _set_status(self, text: str, tone: str = "muted", bold: bool = False, size: int = 13):
        self._status_tone = tone
        self._status_bold = bold
        self._status_size = size
        self.status_label.setText(text)
        self._refresh_status_style()

    def _on_tray_hide(self):
        self._is_hidden_to_tray = True
        if self.flash_ticker.isActive() and not self.isVisible():
            self.flash_ticker.stop()

    def _on_tray_show(self):
        self._is_hidden_to_tray = False
        self.update_display()
        if self.is_ringing and not self.flash_ticker.isActive():
            self.flash_ticker.start()

    def _apply_loaded_config(self):
        self.sound_combo.blockSignals(True)
        self.pin_checkbox.blockSignals(True)
        self.sound_combo.setCurrentIndex(self._cfg["sound_index"])
        self.pin_checkbox.setChecked(self._cfg["always_on_top"])
        self.spin_hours.setValue(self._cfg["custom_hours"])
        self.spin_mins.setValue(self._cfg["custom_mins"])
        self.spin_secs.setValue(self._cfg["custom_secs"])
        self.sound_combo.blockSignals(False)
        self.pin_checkbox.blockSignals(False)

        if self._cfg["always_on_top"]:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

    def _persist_settings(self, *_args):
        save_config({
            "sound_index": self.sound_combo.currentIndex(),
            "always_on_top": self.pin_checkbox.isChecked(),
            "custom_hours": self.spin_hours.value(),
            "custom_mins": self.spin_mins.value(),
            "custom_secs": self.spin_secs.value(),
        })

    def _on_escape_pressed(self):
        if self.is_ringing:
            self.stop_alarm()

    def format_time(self, seconds: int) -> str:
        s_val = max(0, int(seconds))
        h = s_val // 3600
        m = (s_val % 3600) // 60
        s = s_val % 60
        return f"{h:02d}:{m:02d}:{s:02d}"

    def update_display(self):
        self.display_label.setText(self.format_time(self.remaining_seconds))
        if self.total_seconds > 0:
            frac = min(1.0, max(0.0, 1.0 - (self.remaining_seconds / self.total_seconds)))
            self.progress_bar.setValue(int(frac * 1000))
        else:
            self.progress_bar.setValue(0)

    def set_preset(self, seconds: int, label: str):
        if self.is_running:
            self.stop_timer_logic()
        if self.is_ringing:
            self.stop_alarm()
        self.mode = "timer"
        self.target_alarm_time = None
        self._alarm_qtime = None
        self.total_seconds = seconds
        self.remaining_seconds = seconds
        self.update_display()
        self._set_status(f"تم اختيار: {label}", "accent", bold=True)

    def apply_custom_timer(self):
        if self.is_running:
            self.stop_timer_logic()
        if self.is_ringing:
            self.stop_alarm()
        h = self.spin_hours.value()
        m = self.spin_mins.value()
        s = self.spin_secs.value()
        total = (h * 3600) + (m * 60) + s
        if total <= 0:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد وقت أكبر من صفر!")
            return
        self.mode = "timer"
        self.target_alarm_time = None
        self._alarm_qtime = None
        self.total_seconds = total
        self.remaining_seconds = total
        self.update_display()
        self._set_status(f"مؤقت مخصص: {self.format_time(total)}", "accent", bold=True)
        self._persist_settings()

    def _compute_next_alarm_dt(self, target_qtime: QTime) -> datetime:
        now = datetime.now()
        target_dt = datetime(now.year, now.month, now.day, target_qtime.hour(), target_qtime.minute(), 0)
        if target_dt <= now:
            target_dt += timedelta(days=1)
        return target_dt

    def apply_alarm_time(self):
        if self.is_running:
            self.stop_timer_logic()
        if self.is_ringing:
            self.stop_alarm()
        target_qtime = self.time_edit.time()
        target_dt = self._compute_next_alarm_dt(target_qtime)
        diff = max(1, math.ceil((target_dt - datetime.now()).total_seconds()))

        self.mode = "alarm"
        self._alarm_qtime = target_qtime
        self.target_alarm_time = target_dt
        self.total_seconds = diff
        self.remaining_seconds = diff
        self.update_display()
        self.alarm_desc_lbl.setText(
            f"المنبه سيرن الساعة: {target_qtime.toString('hh:mm AP')} (بعد {self.format_time(diff)})"
        )
        self._set_status(f"منبه مضبوط للساعة {target_qtime.toString('hh:mm AP')}", "purple", bold=True)

    def toggle_timer(self):
        if not self.is_running:
            if self.is_ringing:
                self.stop_alarm()

            # In alarm mode, refresh remaining seconds against current wall clock so waiting idle never causes stale countdown
            if self.mode == "alarm" and self._alarm_qtime is not None:
                self.target_alarm_time = self._compute_next_alarm_dt(self._alarm_qtime)
                diff = max(1, math.ceil((self.target_alarm_time - datetime.now()).total_seconds()))
                self.total_seconds = diff
                self.remaining_seconds = diff
                self.update_display()

            if self.remaining_seconds <= 0:
                QMessageBox.information(self, "انتهى الوقت", "يرجى ضبط وقت جديد للبدء!")
                return

            self.is_running = True
            self.is_paused = False
            self._end_monotonic = time.monotonic() + self.remaining_seconds
            self.timer_ticker.start()

            self.start_btn.setText("⏹️ إنهاء المؤقت")
            self.start_btn.setObjectName("StopRunBtn")
            _repolish(self.start_btn)
            self.pause_btn.setEnabled(self.mode == "timer")
            if self.mode == "alarm" and self.target_alarm_time is not None:
                self._set_status(
                    f"🔔 المنبه نشط — سيرن الساعة {self.target_alarm_time.strftime('%I:%M %p')}",
                    "green", bold=True,
                )
            else:
                self._set_status("⏱️ العداد شغال الآن...", "green", bold=True)
        else:
            self.stop_timer_logic()

    def pause_timer(self):
        if self.is_running and self.mode == "timer":
            if not self.is_paused:
                self.timer_ticker.stop()
                if self._end_monotonic is not None:
                    self.remaining_seconds = max(0, math.ceil(self._end_monotonic - time.monotonic()))
                self.is_paused = True
                self.pause_btn.setText("▶️ استئناف")
                self._set_status("⏸️ المؤقت متوقف مؤقتاً", "amber", bold=True)
            else:
                self._end_monotonic = time.monotonic() + self.remaining_seconds
                self.timer_ticker.start()
                self.is_paused = False
                self.pause_btn.setText("⏸️ إيقاف مؤقت")
                self._set_status("⏱️ جاري العد...", "green", bold=True)

    def stop_timer_logic(self):
        self.timer_ticker.stop()
        self.is_running = False
        self.is_paused = False
        self._end_monotonic = None
        self.start_btn.setText("▶️ تشغيل المؤقت")
        self.start_btn.setObjectName("StartBtn")
        _repolish(self.start_btn)
        self.pause_btn.setText("⏸️ إيقاف مؤقت")
        self.pause_btn.setEnabled(False)
        self._set_status("تم الإيقاف", "muted")

    def reset_timer(self):
        self.stop_alarm()
        self.stop_timer_logic()
        if self.mode == "alarm" and self._alarm_qtime is not None:
            self.target_alarm_time = self._compute_next_alarm_dt(self._alarm_qtime)
            diff = max(1, math.ceil((self.target_alarm_time - datetime.now()).total_seconds()))
            self.total_seconds = diff
            self.remaining_seconds = diff
        else:
            self.remaining_seconds = self.total_seconds
        self.update_display()
        self._set_status("تمت إعادة الضبط", "muted")

    def on_tick(self):
        if not self.is_running or self.is_paused:
            return

        if self.mode == "alarm" and self.target_alarm_time is not None:
            rem = max(0, math.ceil((self.target_alarm_time - datetime.now()).total_seconds()))
        elif self._end_monotonic is not None:
            rem = max(0, math.ceil(self._end_monotonic - time.monotonic()))
        else:
            rem = max(0, self.remaining_seconds - 1)

        if rem != self.remaining_seconds:
            self.remaining_seconds = rem
            if not self._is_hidden_to_tray:
                self.update_display()
            if self.tray_icon is not None and self.tray_icon.isVisible():
                self.tray_icon.setToolTip(f"{APP_BRAND}: متبقي {self.format_time(self.remaining_seconds)}")

        if self.remaining_seconds <= 0:
            self.trigger_alarm()

    def trigger_alarm(self):
        self.stop_timer_logic()
        self.is_ringing = True
        self._ring_stop_event.clear()
        self.remaining_seconds = 0
        self.display_label.setText("00:00:00")
        self.progress_bar.setValue(1000)
        self._set_status("🚨🚨 انتهى الوقت! رنين التنبيه شغال الآن! 🚨🚨", "red", bold=True, size=15)
        self.ringing_widget.setVisible(True)

        self._is_hidden_to_tray = False
        self.flash_ticker.start()
        self.show_and_activate()

        if self.tray_icon is not None and self.tray_icon.isVisible():
            self.tray_icon.showMessage(
                f"🚨 {APP_BRAND} — انتهى الوقت!",
                "انطلق رنين التنبيه الآن! انقر لإيقافه فوراً.",
                QSystemTrayIcon.MessageIcon.Warning,
                6000,
            )

        sound_type = self.sound_combo.currentIndex()
        self.ringing_thread = threading.Thread(target=self._ring_loop, args=(sound_type,), daemon=True)
        self.ringing_thread.start()

    def _ring_loop(self, sound_type: int):
        while self.is_ringing and not self._ring_stop_event.is_set():
            try:
                if sound_type == 0:
                    for freq in (1200, 1600, 2000, 1600):
                        if self._ring_stop_event.is_set():
                            break
                        winsound.Beep(freq, 150)
                elif sound_type == 1:
                    for _ in range(4):
                        if self._ring_stop_event.is_set():
                            break
                        winsound.Beep(1400, 115)
                        if self._ring_stop_event.wait(0.06):
                            break
                    self._ring_stop_event.wait(0.45)
                elif sound_type == 2:
                    for freq in (1800, 2200):
                        if self._ring_stop_event.is_set():
                            break
                        winsound.Beep(freq, 100)
                    self._ring_stop_event.wait(0.18)
                else:
                    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
                    self._ring_stop_event.wait(0.75)
            except Exception:
                self._ring_stop_event.wait(0.5)

    def on_flash(self):
        if not self.is_ringing:
            self.flash_ticker.stop()
            self._refresh_display_color()
            return
        t = _theme_tokens(self._theme_mode)
        self.flash_state = not self.flash_state
        if self.flash_state:
            self.display_label.setStyleSheet(f"color: {t['red_txt']};")
        else:
            self.display_label.setStyleSheet(f"color: {t['flash_alt']};")

    def stop_alarm(self):
        was_ringing = self.is_ringing
        self.is_ringing = False
        self._ring_stop_event.set()
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        self.flash_ticker.stop()
        self.ringing_widget.setVisible(False)
        self._refresh_display_color()
        if was_ringing:
            self._set_status("تم إيقاف الرنين بنجاح.", "green", bold=True)

    def snooze_alarm(self):
        """Stop ringing and immediately start a 5-minute snooze timer."""
        self.stop_alarm()
        self.mode = "timer"
        self.target_alarm_time = None
        self._alarm_qtime = None
        self.total_seconds = 5 * 60
        self.remaining_seconds = 5 * 60
        self.update_display()
        self.toggle_timer()
        self._set_status("💤 غفوة نشطة لمدة 5 دقائق...", "amber", bold=True)

    def preview_sound(self):
        if not self._preview_lock.acquire(blocking=False):
            return
        sound_type = self.sound_combo.currentIndex()

        def _preview():
            try:
                if sound_type == 0:
                    for freq in (1200, 1600, 2000):
                        winsound.Beep(freq, 150)
                elif sound_type == 1:
                    for _ in range(3):
                        winsound.Beep(1400, 115)
                        time.sleep(0.06)
                elif sound_type == 2:
                    for freq in (1800, 2200, 2500):
                        winsound.Beep(freq, 100)
                else:
                    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS)
            except Exception:
                pass
            finally:
                self._preview_lock.release()

        threading.Thread(target=_preview, daemon=True).start()

    def toggle_pin(self, checked: bool):
        geo = self.geometry()
        if checked:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.setGeometry(geo)
        self.show()
        self._persist_settings()

    def _configure_tray_menu(self):
        if self.tray_icon is None:
            return
        self._tray_menu = QMenu(self)
        act_show = self._tray_menu.addAction(f"🔔 إظهار {APP_BRAND}")
        act_show.triggered.connect(self.show_and_activate)

        act_stop = self._tray_menu.addAction("⏹️ إيقاف الرنين / المؤقت")
        act_stop.triggered.connect(self.stop_alarm_or_timer)

        self._tray_menu.addSeparator()
        act_exit = self._tray_menu.addAction("إغلاق نهائي")
        act_exit.triggered.connect(self.force_exit)

        self.tray_icon.setContextMenu(self._tray_menu)

    def show_and_activate(self):
        self._is_hidden_to_tray = False
        self.showNormal()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
        self.activateWindow()
        self.raise_()
        self._on_tray_show()

    def stop_alarm_or_timer(self):
        self.stop_alarm()
        self.stop_timer_logic()

    def force_exit(self):
        self._force_quit_from_tray = True
        self.stop_alarm()
        self.timer_ticker.stop()
        self.flash_ticker.stop()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event):
        force = getattr(self, "_force_quit_from_tray", False)
        has_tray = self.tray_icon is not None and self.tray_icon.isVisible() and QSystemTrayIcon.isSystemTrayAvailable()
        if not force and (self.is_running or self.is_ringing) and has_tray:
            event.ignore()
            self.hide()
            self._on_tray_hide()
            self.tray_icon.showMessage(
                f"{APP_BRAND} [يعمل في الخلفية]",
                "المؤقت لا زال يعمل في الخلفية ولن يفوتك الموعد بدقة 🔔\nيمكنك النقر على الأيقونة بجانب الساعة في أي وقت.",
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )
        else:
            self.stop_alarm()
            self.timer_ticker.stop()
            self.flash_ticker.stop()
            if self.tray_icon is not None:
                self.tray_icon.hide()
            event.accept()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemKhaled.ChronoBell.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    window = QuickAlarmApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
