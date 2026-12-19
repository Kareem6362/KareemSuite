"""
TapForge - النقر التلقائي فائق السرعة
أداة خفيفة وعصرية للنقر التلقائي بالماوس للألعاب والتطبيقات مع مفتاح تشغيل سريع (HotKey F6).
"""

import sys
import os
import json
import time
import tempfile
import threading
import ctypes
from ctypes import wintypes

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QSpinBox, QComboBox, QCheckBox,
    QScrollArea, QGridLayout
)
from PyQt6.QtCore import Qt, pyqtSignal, QObject
from PyQt6.QtGui import QIcon

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
import ui_theme

APP_BRAND = "TapForge"
ACCENT = "#f97316"
ACCENT_HOVER = "#fb923c"
ACCENT_LIP = "#9a3412"

# Windows mouse event constants
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
INPUT_MOUSE = 0

# Virtual key codes for supported hotkeys (F6 default)
HOTKEY_OPTIONS = [
    ("F6", 0x75),
    ("F7", 0x76),
    ("F8", 0x77),
    ("F9", 0x78),
]
VK_F6 = 0x75

CONFIG_PATH = os.path.join(_TOOLS_DIR, "auto_clicker_config.json")
ICON_PATH = os.path.join(_TOOLS_DIR, "icons", "tapforge.ico")


# Win32 SendInput structures for reliable low-latency clicking
ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


def _send_mouse_click(user32, down_flag: int, up_flag: int) -> None:
    """Send a down+up mouse click via SendInput with safe mouse_event fallback."""
    try:
        inputs = (INPUT * 2)()
        inputs[0].type = INPUT_MOUSE
        inputs[0].mi = MOUSEINPUT(0, 0, 0, down_flag, 0, 0)
        inputs[1].type = INPUT_MOUSE
        inputs[1].mi = MOUSEINPUT(0, 0, 0, up_flag, 0, 0)
        sent = user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(INPUT))
        if sent == 2:
            return
    except Exception:
        pass
    try:
        user32.mouse_event(down_flag, 0, 0, 0, 0)
        user32.mouse_event(up_flag, 0, 0, 0, 0)
    except Exception:
        pass


def load_config() -> dict:
    defaults = {
        "interval_ms": 100,
        "button_index": 0,
        "type_index": 0,
        "click_limit": 0,
        "hotkey_index": 0,
        "always_on_top": False,
    }
    if not os.path.exists(CONFIG_PATH):
        return defaults
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return defaults
        out = dict(defaults)
        out["interval_ms"] = max(5, min(10000, int(data.get("interval_ms", 100))))
        out["button_index"] = max(0, min(2, int(data.get("button_index", 0))))
        out["type_index"] = max(0, min(1, int(data.get("type_index", 0))))
        out["click_limit"] = max(0, min(1000000, int(data.get("click_limit", 0))))
        out["hotkey_index"] = max(0, min(len(HOTKEY_OPTIONS) - 1, int(data.get("hotkey_index", 0))))
        out["always_on_top"] = bool(data.get("always_on_top", False))
        return out
    except Exception:
        return defaults


def save_config(cfg: dict) -> None:
    """Atomic JSON persistence (write temp file in same dir, then os.replace)."""
    try:
        folder = os.path.dirname(CONFIG_PATH)
        fd, tmp_path = tempfile.mkstemp(prefix=".ac_cfg_", suffix=".tmp", dir=folder)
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
            "accent_txt": "#C2410C",
            "green_txt": "#047857",
            "green_bg": "rgba(5, 150, 105, 0.14)",
            "green_border": "#059669",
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
        "accent_txt": "#FB923C",
        "green_txt": "#34D399",
        "green_bg": "rgba(16, 185, 129, 0.16)",
        "green_border": "#10B981",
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
QLabel#HeaderBadge {{
    background-color: {t['sunk_bg']};
    color: {t['accent_txt']};
    font-size: 11px;
    font-weight: 800;
    padding: 4px 10px;
    border-radius: 7px;
    border: 1px solid {ACCENT};
}}
QLabel#HeaderDesc {{
    color: {t['sub']};
    font-size: 12px;
}}
QLabel#FieldLabel {{
    color: {t['text']};
    font-weight: 700;
    font-size: 13px;
}}
QLabel#HintLabel {{
    color: {t['sub']};
    font-size: 11px;
}}
QFrame#MetricBox {{
    background-color: {t['sunk_bg']};
    border-top: 2px solid {t['sunk_top']};
    border-left: 1px solid {t['sunk_border']};
    border-right: 1px solid {t['sunk_border']};
    border-bottom: 1px solid {t['sunk_bot']};
    border-radius: 12px;
}}
QLabel#MetricVal {{
    font-family: 'Consolas', monospace;
    font-size: 20px;
    font-weight: 900;
    color: {t['accent_txt']};
}}
QLabel#MetricSub {{
    font-size: 11px;
    color: {t['sub']};
    font-weight: 700;
}}
QPushButton#PresetBtn {{
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 700;
}}
QPushButton#StartBtn {{
    padding: 13px 18px;
    font-size: 15px;
    font-weight: 900;
    border-radius: 11px;
}}
QPushButton#StopBtn {{
    padding: 13px 18px;
    font-size: 15px;
    font-weight: 900;
    border-radius: 11px;
}}
QLabel#StatusIdle {{
    background-color: {t['sunk_bg']};
    color: {t['sub']};
    border-top: 2px solid {t['sunk_top']};
    border-left: 1px solid {t['sunk_border']};
    border-right: 1px solid {t['sunk_border']};
    border-bottom: 1px solid {t['sunk_bot']};
    border-radius: 9px;
    padding: 9px 12px;
    font-size: 12px;
    font-weight: 700;
}}
QLabel#StatusActive {{
    background-color: {t['green_bg']};
    color: {t['green_txt']};
    border: 1px solid {t['green_border']};
    border-bottom: 3px solid {t['green_border']};
    border-radius: 9px;
    padding: 9px 12px;
    font-size: 12px;
    font-weight: 800;
}}
"""
    return base + "\n" + extra


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


class ClickSignals(QObject):
    toggled = pyqtSignal(bool)
    hotkey_pressed = pyqtSignal()
    stats_updated = pyqtSignal(int)
    limit_reached = pyqtSignal(int)


class AutoClickerApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — النقر التلقائي فائق السرعة")
        self.resize(540, 650)
        self.setMinimumSize(380, 420)

        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        # Thread-safe shared configuration & synchronization
        self._cfg = load_config()
        self._theme_mode = ui_theme.get_saved_theme()
        self._is_hidden_to_tray = False
        self._latest_click_count = 0
        self._state_lock = threading.Lock()
        self._app_stop_event = threading.Event()
        self._click_stop_event = threading.Event()
        self._click_thread = None
        self._session_token = 0

        self.is_clicking = False
        self._interval_ms = self._cfg["interval_ms"]
        self._btn_idx = self._cfg["button_index"]
        self._is_double = (self._cfg["type_index"] == 1)
        self._click_limit = self._cfg["click_limit"]
        self._hotkey_vk = HOTKEY_OPTIONS[self._cfg["hotkey_index"]][1]
        self._click_count = 0

        self.signals = ClickSignals()
        self.signals.toggled.connect(self.on_state_changed)
        self.signals.hotkey_pressed.connect(self._on_hotkey_triggered)
        self.signals.stats_updated.connect(self._on_stats_updated)
        self.signals.limit_reached.connect(self._on_limit_reached)

        self.init_ui()
        self._apply_theme(self._theme_mode)
        self._apply_loaded_config()
        self.start_hotkey_listener()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)

        # Header
        header = QFrame()
        header.setObjectName("Header")
        hl = QVBoxLayout(header)
        hl.setContentsMargins(14, 11, 14, 11)
        hl.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        ht = QLabel(f"🖱️ {APP_BRAND}")
        ht.setObjectName("HeaderTitle")
        self.hk_badge = QLabel("HOTKEY: F6")
        self.hk_badge.setObjectName("HeaderBadge")

        self._theme_widget, self._sync_theme_btns = ui_theme.make_theme_switcher(
            on_change=self._apply_theme, initial_mode=self._theme_mode
        )
        self._hide_btn, self._tray_icon = ui_theme.attach_tray_minimize(
            self,
            APP_BRAND,
            ICON_PATH,
            on_hide=self._on_tray_hide,
            on_show=self._on_tray_show,
            on_quit=self._force_quit,
        )

        top_row.addWidget(ht)
        top_row.addWidget(self.hk_badge)
        top_row.addStretch()
        top_row.addWidget(self._hide_btn)
        top_row.addWidget(self._theme_widget)
        hl.addLayout(top_row)

        hd = QLabel("نقر تلقائي فائق السرعة مع زر تشغيل/إيقاف سريع ووضع الخلفية الموفر للرام")
        hd.setObjectName("HeaderDesc")
        hd.setWordWrap(True)
        hl.addWidget(hd)
        outer.addWidget(header)

        # Scrollable main body so resizing smaller never clips controls
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(0, 2, 4, 4)
        layout.setSpacing(12)

        # Live Telemetry Strip (CPS + Click Counter)
        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(10)

        cps_box = QFrame()
        cps_box.setObjectName("MetricBox")
        cbl = QVBoxLayout(cps_box)
        cbl.setContentsMargins(10, 10, 10, 10)
        cbl.setSpacing(2)
        self.cps_val_lbl = QLabel("10.0 CPS")
        self.cps_val_lbl.setObjectName("MetricVal")
        self.cps_val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cps_sub = QLabel("معدل النقر المتوقع")
        cps_sub.setObjectName("MetricSub")
        cps_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cbl.addWidget(self.cps_val_lbl)
        cbl.addWidget(cps_sub)

        cnt_box = QFrame()
        cnt_box.setObjectName("MetricBox")
        nbl = QVBoxLayout(cnt_box)
        nbl.setContentsMargins(10, 10, 10, 10)
        nbl.setSpacing(2)
        self.count_val_lbl = QLabel("0")
        self.count_val_lbl.setObjectName("MetricVal")
        self.count_val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cnt_sub = QLabel("عدد النقرات (الجلسة)")
        cnt_sub.setObjectName("MetricSub")
        cnt_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nbl.addWidget(self.count_val_lbl)
        nbl.addWidget(cnt_sub)

        metrics_row.addWidget(cps_box)
        metrics_row.addWidget(cnt_box)
        layout.addLayout(metrics_row)

        # Speed Card
        s_card = QFrame()
        s_card.setObjectName("Card")
        sl = QVBoxLayout(s_card)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(10)

        row1 = QHBoxLayout()
        r1_lbl = QLabel("الفاصل الزمني بين النقرات (مللي ثانية):")
        r1_lbl.setObjectName("FieldLabel")
        r1_lbl.setWordWrap(True)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(5, 10000)
        self.interval_spin.setValue(100)
        self.interval_spin.setSuffix(" ms")
        self.interval_spin.valueChanged.connect(self._sync_settings)
        row1.addWidget(r1_lbl, 1)
        row1.addWidget(self.interval_spin)
        sl.addLayout(row1)

        presets_row = QHBoxLayout()
        presets_row.setSpacing(6)
        for ms, label in [(10, "10ms"), (50, "50ms"), (100, "100ms"), (250, "250ms"), (1000, "1s")]:
            btn = QPushButton(label)
            btn.setObjectName("PresetBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, v=ms: self.interval_spin.setValue(v))
            presets_row.addWidget(btn)
        sl.addLayout(presets_row)

        cps_hint = QLabel("💡 100 مللي ثانية = 10 نقرات/ثانية • 10 مللي ثانية = 100 نقرة/ثانية")
        cps_hint.setObjectName("HintLabel")
        cps_hint.setWordWrap(True)
        sl.addWidget(cps_hint)
        layout.addWidget(s_card)

        # Options Card
        o_card = QFrame()
        o_card.setObjectName("Card")
        ol = QVBoxLayout(o_card)
        ol.setContentsMargins(14, 12, 14, 12)
        ol.setSpacing(10)

        row_btn = QHBoxLayout()
        b_lbl = QLabel("زر الفأرة:")
        b_lbl.setObjectName("FieldLabel")
        self.btn_combo = QComboBox()
        self.btn_combo.addItems(["الزر الأيسر (Left Click)", "الزر الأيمن (Right Click)", "الزر الأوسط (Middle Click)"])
        self.btn_combo.currentIndexChanged.connect(self._sync_settings)
        row_btn.addWidget(b_lbl)
        row_btn.addWidget(self.btn_combo, 1)
        ol.addLayout(row_btn)

        row_type = QHBoxLayout()
        t_lbl = QLabel("نوع النقر:")
        t_lbl.setObjectName("FieldLabel")
        self.type_combo = QComboBox()
        self.type_combo.addItems(["نقرة واحدة (Single Click)", "نقرة مزدوجة (Double Click)"])
        self.type_combo.currentIndexChanged.connect(self._sync_settings)
        row_type.addWidget(t_lbl)
        row_type.addWidget(self.type_combo, 1)
        ol.addLayout(row_type)

        extra_grid = QGridLayout()
        extra_grid.setSpacing(8)
        lim_lbl = QLabel("حد النقرات:")
        lim_lbl.setObjectName("FieldLabel")
        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(0, 1000000)
        self.limit_spin.setSpecialValueText("غير محدود")
        self.limit_spin.setToolTip("0 = نقر مستمر بلا حد")
        self.limit_spin.valueChanged.connect(self._sync_settings)

        hk_lbl = QLabel("المفتاح:")
        hk_lbl.setObjectName("FieldLabel")
        self.hotkey_combo = QComboBox()
        for name, _ in HOTKEY_OPTIONS:
            self.hotkey_combo.addItem(name)
        self.hotkey_combo.currentIndexChanged.connect(self._sync_settings)

        extra_grid.addWidget(lim_lbl, 0, 0)
        extra_grid.addWidget(self.limit_spin, 0, 1)
        extra_grid.addWidget(hk_lbl, 0, 2)
        extra_grid.addWidget(self.hotkey_combo, 0, 3)
        extra_grid.setColumnStretch(1, 1)
        ol.addLayout(extra_grid)

        self.pin_checkbox = QCheckBox("📌 تثبيت النافذة في المقدمة دائماً (Always on Top)")
        self.pin_checkbox.toggled.connect(self._toggle_pin)
        ol.addWidget(self.pin_checkbox)
        layout.addWidget(o_card)

        # Control Button
        self.toggle_btn = QPushButton("▶ بدء النقر (أو اضغط F6)")
        self.toggle_btn.setObjectName("StartBtn")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(lambda: self.toggle_clicking(from_button=True))
        layout.addWidget(self.toggle_btn)

        # Live Status Badge
        self.status_lbl = QLabel("الحالة: متوقف حالياً • يمكنك الضغط على F6 في أي شاشة للبدء والإيقاف")
        self.status_lbl.setObjectName("StatusIdle")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setWordWrap(True)
        layout.addWidget(self.status_lbl)

        layout.addStretch()
        scroll.setWidget(scroll_content)
        outer.addWidget(scroll, 1)

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        if hasattr(self, "_sync_theme_btns"):
            self._sync_theme_btns(self._theme_mode)
        _repolish(self.toggle_btn)
        _repolish(self.status_lbl)

    def _on_tray_hide(self):
        self._is_hidden_to_tray = True

    def _on_tray_show(self):
        self._is_hidden_to_tray = False
        self.count_val_lbl.setText(f"{self._latest_click_count:,}")

    def _force_quit(self):
        self._force_quit_from_tray = True
        self.close()
        QApplication.quit()

    def _apply_loaded_config(self):
        self.interval_spin.blockSignals(True)
        self.btn_combo.blockSignals(True)
        self.type_combo.blockSignals(True)
        self.limit_spin.blockSignals(True)
        self.hotkey_combo.blockSignals(True)
        self.pin_checkbox.blockSignals(True)

        self.interval_spin.setValue(self._cfg["interval_ms"])
        self.btn_combo.setCurrentIndex(self._cfg["button_index"])
        self.type_combo.setCurrentIndex(self._cfg["type_index"])
        self.limit_spin.setValue(self._cfg["click_limit"])
        self.hotkey_combo.setCurrentIndex(self._cfg["hotkey_index"])
        self.pin_checkbox.setChecked(self._cfg["always_on_top"])

        self.interval_spin.blockSignals(False)
        self.btn_combo.blockSignals(False)
        self.type_combo.blockSignals(False)
        self.limit_spin.blockSignals(False)
        self.hotkey_combo.blockSignals(False)
        self.pin_checkbox.blockSignals(False)

        if self._cfg["always_on_top"]:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

        self._sync_settings(persist=False)

    def _current_hotkey_name(self) -> str:
        idx = self.hotkey_combo.currentIndex()
        if 0 <= idx < len(HOTKEY_OPTIONS):
            return HOTKEY_OPTIONS[idx][0]
        return "F6"

    def _sync_settings(self, *_args, persist: bool = True):
        interval_ms = max(5, self.interval_spin.value())
        btn_idx = self.btn_combo.currentIndex()
        type_idx = self.type_combo.currentIndex()
        click_limit = self.limit_spin.value()
        hk_idx = max(0, min(len(HOTKEY_OPTIONS) - 1, self.hotkey_combo.currentIndex()))
        hk_name, hk_vk = HOTKEY_OPTIONS[hk_idx]

        with self._state_lock:
            self._interval_ms = interval_ms
            self._btn_idx = btn_idx
            self._is_double = (type_idx == 1)
            self._click_limit = click_limit
            self._hotkey_vk = hk_vk

        # Update expected CPS & hotkey labels
        cps = 1000.0 / interval_ms
        if type_idx == 1:
            cps *= 2.0
        self.cps_val_lbl.setText(f"{cps:.1f} CPS")
        self.hk_badge.setText(f"HOTKEY: {hk_name}")
        if not self.is_clicking:
            self.toggle_btn.setText(f"▶ بدء النقر (أو اضغط {hk_name})")
            self.status_lbl.setText(f"الحالة: متوقف حالياً • اضغط {hk_name} في أي شاشة للبدء والإيقاف")
        else:
            self.toggle_btn.setText(f"⏹ إيقاف النقر (اضغط {hk_name})")

        if persist:
            save_config({
                "interval_ms": interval_ms,
                "button_index": btn_idx,
                "type_index": type_idx,
                "click_limit": click_limit,
                "hotkey_index": hk_idx,
                "always_on_top": self.pin_checkbox.isChecked(),
            })

    def _toggle_pin(self, checked: bool):
        geo = self.geometry()
        if checked:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.setGeometry(geo)
        self.show()
        self._sync_settings(persist=True)

    def _on_hotkey_triggered(self):
        self.toggle_clicking(from_button=False)

    def toggle_clicking(self, from_button: bool = False):
        if not self.is_clicking:
            self._start_clicking(startup_delay=0.45 if from_button else 0.0)
        else:
            self._stop_clicking()

    def _start_clicking(self, startup_delay: float = 0.0):
        with self._state_lock:
            if self.is_clicking:
                return
            self.is_clicking = True
            self._click_count = 0
            self._session_token += 1
            token = self._session_token
            self._click_stop_event.clear()

        self.count_val_lbl.setText("0")
        self.signals.toggled.emit(True)
        self._click_thread = threading.Thread(
            target=self.click_loop,
            args=(token, startup_delay),
            daemon=True,
            name="AutoClickerWorker",
        )
        self._click_thread.start()

    def _stop_clicking(self):
        with self._state_lock:
            if not self.is_clicking:
                return
            self.is_clicking = False
            self._session_token += 1
            self._click_stop_event.set()
        self.signals.toggled.emit(False)

    def on_state_changed(self, active: bool):
        hk_name = self._current_hotkey_name()
        if active:
            self.toggle_btn.setText(f"⏹ إيقاف النقر (اضغط {hk_name})")
            self.toggle_btn.setObjectName("StopBtn")
            _repolish(self.toggle_btn)
            self.status_lbl.setText(f"🟢 النقر التلقائي نشط الآن! اضغط {hk_name} للإيقاف الفوري")
            self.status_lbl.setObjectName("StatusActive")
            _repolish(self.status_lbl)
        else:
            self.toggle_btn.setText(f"▶ بدء النقر (أو اضغط {hk_name})")
            self.toggle_btn.setObjectName("StartBtn")
            _repolish(self.toggle_btn)
            self.status_lbl.setText(f"الحالة: متوقف حالياً • اضغط {hk_name} للبدء")
            self.status_lbl.setObjectName("StatusIdle")
            _repolish(self.status_lbl)

    def _on_stats_updated(self, total_clicks: int):
        self._latest_click_count = total_clicks
        if not self._is_hidden_to_tray:
            self.count_val_lbl.setText(f"{total_clicks:,}")

    def _on_limit_reached(self, total_clicks: int):
        self._latest_click_count = total_clicks
        self._stop_clicking()
        self.count_val_lbl.setText(f"{total_clicks:,}")
        self.status_lbl.setText(f"✓ اكتمل حد النقرات ({total_clicks:,} نقرة) وتوقف تلقائياً")

    def click_loop(self, token: int, startup_delay: float = 0.0):
        """Worker thread: reads ONLY thread-safe cached state, never touches QWidgets."""
        try:
            user32 = ctypes.windll.user32
        except Exception:
            return

        if startup_delay > 0:
            if self._click_stop_event.wait(startup_delay):
                return

        clicks_done = 0
        last_ui_emit = 0.0

        while not self._app_stop_event.is_set():
            with self._state_lock:
                if not self.is_clicking or token != self._session_token:
                    break
                interval = max(0.005, self._interval_ms / 1000.0)
                btn_idx = self._btn_idx
                is_double = self._is_double
                click_limit = self._click_limit

            if btn_idx == 0:
                down, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
            elif btn_idx == 1:
                down, up = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
            else:
                down, up = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP

            _send_mouse_click(user32, down, up)
            clicks_done += 1

            if is_double:
                if self._click_stop_event.wait(0.045):
                    break
                with self._state_lock:
                    if not self.is_clicking or token != self._session_token:
                        break
                _send_mouse_click(user32, down, up)
                clicks_done += 1

            now = time.monotonic()
            if now - last_ui_emit >= 0.08:
                last_ui_emit = now
                self.signals.stats_updated.emit(clicks_done)

            if click_limit > 0 and clicks_done >= click_limit:
                self.signals.limit_reached.emit(clicks_done)
                break

            if self._click_stop_event.wait(interval):
                break

        self.signals.stats_updated.emit(clicks_done)

    def start_hotkey_listener(self):
        def listen():
            try:
                user32 = ctypes.windll.user32
            except Exception:
                return
            last_state = 0
            last_vk = None
            while not self._app_stop_event.is_set():
                with self._state_lock:
                    vk = self._hotkey_vk
                if vk != last_vk:
                    last_vk = vk
                    last_state = user32.GetAsyncKeyState(vk)
                state = user32.GetAsyncKeyState(vk)
                if (state & 0x8000) and not (last_state & 0x8000):
                    self.signals.hotkey_pressed.emit()
                last_state = state
                self._app_stop_event.wait(0.035)

        self._hotkey_thread = threading.Thread(target=listen, daemon=True, name="HotkeyListener")
        self._hotkey_thread.start()

    def closeEvent(self, event):
        self._stop_clicking()
        self._app_stop_event.set()
        self._click_stop_event.set()
        tray = getattr(self, "_studio_tray_icon", None)
        if tray is not None:
            tray.hide()
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemKhaled.TapForge.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    window = AutoClickerApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
