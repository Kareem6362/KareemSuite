"""
SoundDeck — محول مخارج الصوت الفوري وإصلاح صوت الشاشة
تطبيق خفيف وعصري للتبديل الفوري بين مخارج الصوت:
- شاشة العرض (HDMI / Toshiba TV / Monitor)
- سماعات الكمبيوتر (PC Speakers - Realtek)
- سماعة الرأس (Headphones)
- مضخم الصوت (FxSound Enhancer)
مع أدوات تشخيص وحل مشكلة اختفاء صوت الشاشة والأيقونة المزدوجة.
"""

import sys
import os
import ctypes
import warnings
import subprocess
from pathlib import Path
import comtypes
from comtypes import GUID, COMMETHOD, HRESULT, IUnknown
import comtypes.client
import winsound

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QFrame, QScrollArea, QMessageBox,
    QDialog, QTextEdit, QSlider
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QKeySequence, QShortcut

from pycaw.pycaw import AudioUtilities

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import ui_theme

APP_BRAND = "SoundDeck"
APP_ACCENT = "#22c55e"
APP_HOVER = "#4ade80"
APP_LIP = "#166534"
ICON_PATH = TOOLS_DIR / "icons" / "sounddeck.ico"

NO_WINDOW_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


# COM Interface for Default Audio Endpoint
class IPolicyConfig(IUnknown):
    _iid_ = GUID('{f8679f50-850a-41cf-9c72-430f290290c8}')
    _methods_ = [
        COMMETHOD([], HRESULT, 'GetMixFormat'),
        COMMETHOD([], HRESULT, 'GetDeviceFormat'),
        COMMETHOD([], HRESULT, 'ResetDeviceFormat'),
        COMMETHOD([], HRESULT, 'SetDeviceFormat'),
        COMMETHOD([], HRESULT, 'GetProcessingPeriod'),
        COMMETHOD([], HRESULT, 'SetProcessingPeriod'),
        COMMETHOD([], HRESULT, 'GetShareMode'),
        COMMETHOD([], HRESULT, 'SetShareMode'),
        COMMETHOD([], HRESULT, 'GetPropertyValue'),
        COMMETHOD([], HRESULT, 'SetPropertyValue'),
        COMMETHOD([], HRESULT, 'SetDefaultEndpoint',
                  (['in'], ctypes.c_wchar_p, 'wszDeviceId'),
                  (['in'], ctypes.c_uint32, 'eRole')),
        COMMETHOD([], HRESULT, 'SetEndpointVisibility'),
    ]


def get_policy_config():
    try:
        return comtypes.client.CreateObject(
            GUID('{870af99c-171d-4f9e-af0d-e63df40c2bc9}'),
            interface=IPolicyConfig
        )
    except Exception:
        return None


def set_default_audio_device(device_id: str) -> bool:
    policy = get_policy_config()
    if not policy:
        return False
    try:
        policy.SetDefaultEndpoint(device_id, 0)  # eConsole
        policy.SetDefaultEndpoint(device_id, 1)  # eMultimedia
        policy.SetDefaultEndpoint(device_id, 2)  # eCommunications
        return True
    except Exception:
        return False


def query_audio_state():
    """Enumerate active playback devices, default device ID, and master volume/mute safely."""
    devices_list = []
    default_id = ""
    vol_pct = -1
    is_muted = False

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        try:
            spk = AudioUtilities.GetSpeakers()
            if spk:
                default_id = getattr(spk, "id", "") or ""
                try:
                    ev = getattr(spk, "EndpointVolume", None)
                    if ev is not None:
                        vol_pct = int(round(ev.GetMasterVolumeLevelScalar() * 100))
                        is_muted = bool(ev.GetMute())
                except Exception:
                    pass
        except Exception:
            pass

        try:
            all_devs = AudioUtilities.GetAllDevices()
            for dev in all_devs:
                dev_id = getattr(dev, "id", "") or ""
                is_playback = dev_id.startswith("{0.0.0.00000000}")
                state = getattr(dev, "state", None)
                state_val = getattr(state, "value", state)
                is_active = (state_val == 1 or str(state) == "AudioDeviceState.Active")
                if is_playback and is_active:
                    name = getattr(dev, "FriendlyName", None) or "Unknown Device"
                    devices_list.append({"name": name, "id": dev_id})
        except Exception:
            pass

    return devices_list, default_id, vol_pct, is_muted


def set_master_volume(pct: int) -> bool:
    scalar = max(0.0, min(1.0, pct / 100.0))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        try:
            spk = AudioUtilities.GetSpeakers()
            ev = getattr(spk, "EndpointVolume", None) if spk else None
            if ev is not None:
                ev.SetMasterVolumeLevelScalar(scalar, None)
                return True
        except Exception:
            pass
    return False


def set_master_mute(muted: bool) -> bool:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        try:
            spk = AudioUtilities.GetSpeakers()
            ev = getattr(spk, "EndpointVolume", None) if spk else None
            if ev is not None:
                ev.SetMute(1 if muted else 0, None)
                return True
        except Exception:
            pass
    return False


def play_test_chime_async():
    try:
        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception:
        pass


def classify_device(name: str, mode: str = "dark"):
    is_light = str(mode).lower() == "light"
    lower = name.lower()
    if any(k in lower for k in ["hdmi", "display", "tv", "toshiba", "monitor", "screen", "amd"]):
        return ("🖥️", "صوت الشاشة / التلفزيون (HDMI Screen)", "#0369a1" if is_light else "#38bdf8")
    elif any(k in lower for k in ["headphone", "headset", "earphone", "buds"]):
        return ("🎧", "سماعة الرأس (Headset / Headphones)", "#be185d" if is_light else "#f472b6")
    elif "fxsound" in lower:
        return ("⚡", "مضخم الصوت (FxSound Enhancer)", "#b45309" if is_light else "#fbbf24")
    elif any(k in lower for k in ["speaker", "realtek", "high definition audio"]):
        return ("🔊", "سماعات الكمبيوتر (Speakers - Realtek)", "#15803d" if is_light else "#4ade80")
    else:
        return ("🎵", "مخرج صوت (Audio Output)", "#4338ca" if is_light else "#a5b4fc")


class DeviceScanWorker(QThread):
    """Background COM audio enumeration thread so the Qt UI never stutters."""
    scanned = pyqtSignal(list, str, int, bool)

    def run(self):
        co_inited = False
        try:
            comtypes.CoInitialize()
            co_inited = True
        except Exception:
            pass
        try:
            devs, default_id, vol_pct, is_muted = query_audio_state()
            self.scanned.emit(devs, default_id, vol_pct, is_muted)
        finally:
            if co_inited:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass


class SwitchWorker(QThread):
    """Background COM endpoint switching thread."""
    finished_switch = pyqtSignal(bool, str)

    def __init__(self, dev_id: str, dev_name: str):
        super().__init__()
        self.dev_id = dev_id
        self.dev_name = dev_name

    def run(self):
        co_inited = False
        try:
            comtypes.CoInitialize()
            co_inited = True
        except Exception:
            pass
        try:
            ok = set_default_audio_device(self.dev_id)
            self.finished_switch.emit(ok, self.dev_name)
        finally:
            if co_inited:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass


def _build_stylesheet(mode: str) -> str:
    is_light = str(mode).lower() == "light"
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=APP_ACCENT, accent_hover=APP_HOVER, accent_lip=APP_LIP
    )
    if is_light:
        active_card_bg = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f0fdf4, stop:1 #dcfce7)"
        active_card_border = "#16a34a"
        active_card_lip = "#166534"
        active_btn_bg = "#16a34a"
        active_btn_fg = "#ffffff"
        active_btn_lip = "#166534"
        status_bg = "#eae5dc"
        status_border = "#cfc8bc"
        status_fg = "#1c1b19"
    else:
        active_card_bg = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #152b1f, stop:1 #102117)"
        active_card_border = "#22c55e"
        active_card_lip = "#166534"
        active_btn_bg = "#15803d"
        active_btn_fg = "#dcfce7"
        active_btn_lip = "#052e16"
        status_bg = "#1a1a1f"
        status_border = "#2c2c34"
        status_fg = "#d4d4d8"

    extra = f"""
QFrame#DeviceCardActive {{
    background: {active_card_bg};
    border-top: 1px solid {active_card_border};
    border-left: 2px solid {active_card_border};
    border-right: 2px solid {active_card_border};
    border-bottom: 3px solid {active_card_lip};
    border-radius: 13px;
}}
QPushButton#ActiveBadgeBtn {{
    background: {active_btn_bg};
    color: {active_btn_fg};
    border: 1px solid {active_card_border};
    border-bottom: 2px solid {active_btn_lip};
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 800;
}}
QLabel#StatusBar {{
    background-color: {status_bg};
    border: 1px solid {status_border};
    border-radius: 9px;
    color: {status_fg};
    font-size: 12px;
    font-weight: 600;
    padding: 8px 12px;
}}
"""
    return base + extra


class DeviceCard(QFrame):
    def __init__(self, dev_info, is_default, on_select, on_test, theme_mode: str = "dark"):
        super().__init__()
        self.dev_info = dev_info
        self.on_select = on_select
        self.on_test = on_test
        self.is_default = is_default
        self._theme_mode = theme_mode

        self.setObjectName("DeviceCardActive" if is_default else "Card")
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)

        icon_txt, cat_name, color = classify_device(self.dev_info["name"], self._theme_mode)

        icon_lbl = QLabel(icon_txt)
        icon_lbl.setFont(QFont("Segoe UI Emoji", 23))
        icon_lbl.setFixedWidth(40)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(3)

        self.title_lbl = QLabel(cat_name)
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 800; color: {color};")

        self.name_lbl = QLabel(self.dev_info["name"])
        self.name_lbl.setObjectName("Subtitle")
        self.name_lbl.setWordWrap(True)

        info_layout.addWidget(self.title_lbl)
        info_layout.addWidget(self.name_lbl)
        layout.addLayout(info_layout, 1)

        btn_box = QVBoxLayout()
        btn_box.setSpacing(6)

        if self.is_default:
            btn = QPushButton("✓ النشط حالياً")
            btn.setObjectName("ActiveBadgeBtn")
            btn.setEnabled(False)
        else:
            btn = QPushButton("تحويل الصوت هنا 🔊")
            btn.setObjectName("AccentBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda: self.on_select(self.dev_info["id"], self.dev_info["name"]))

        btn.setMinimumHeight(34)
        btn_box.addWidget(btn)

        test_btn = QPushButton("🎵 تجربة")
        test_btn.setMinimumHeight(30)
        test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        test_btn.clicked.connect(lambda: self.on_test(self.is_default, self.dev_info["name"]))
        btn_box.addWidget(test_btn)

        layout.addLayout(btn_box)

    def apply_theme(self, mode: str):
        self._theme_mode = mode
        _, _, color = classify_device(self.dev_info["name"], mode)
        self.title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 800; color: {color};")


class QuickAudioApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — محول مخارج الصوت وتشخيص صوت الشاشة")
        self.resize(690, 740)
        self.setMinimumSize(460, 480)

        self._theme_mode = ui_theme.get_saved_theme()
        self._is_hidden_to_tray = False

        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self._scan_worker = None
        self._switch_worker = None
        self._last_snapshot = None
        self._is_muted = False
        self._updating_vol_ui = False
        self._device_cards: list[DeviceCard] = []

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(16, 14, 16, 14)
        main_layout.setSpacing(10)

        # Header Card
        header = QFrame()
        header.setObjectName("Card")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(16, 12, 16, 12)
        header_layout.setSpacing(6)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        h_title = QLabel(f"🎧 {APP_BRAND}")
        h_title.setObjectName("AccentTitle")

        self.count_badge = QLabel("جاري الفحص...")
        self.count_badge.setObjectName("Badge")

        theme_widget, self._sync_theme_btns = ui_theme.make_theme_switcher(
            on_change=self._apply_theme,
            initial_mode=self._theme_mode,
        )
        self.hide_btn, self._tray_icon = ui_theme.attach_tray_minimize(
            self,
            APP_BRAND,
            str(ICON_PATH),
            on_hide=self._on_tray_hide,
            on_show=self._on_tray_show,
        )

        title_row.addWidget(h_title)
        title_row.addWidget(self.count_badge)
        title_row.addStretch()
        title_row.addWidget(theme_widget)
        title_row.addWidget(self.hide_btn)
        header_layout.addLayout(title_row)

        sub_row = QHBoxLayout()
        sub_row.setSpacing(8)
        h_sub = QLabel("تبديل فوري بين الشاشة (HDMI) • سماعات الكمبيوتر • السماعة • FxSound")
        h_sub.setObjectName("Subtitle")
        h_sub.setWordWrap(True)

        self.refresh_btn = QPushButton("🔄 تحديث")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(lambda: self.trigger_scan(force_rebuild=True))

        sub_row.addWidget(h_sub, 1)
        sub_row.addWidget(self.refresh_btn)
        header_layout.addLayout(sub_row)
        main_layout.addWidget(header)

        # Quick Master Volume & Mute Bar
        vol_card = QFrame()
        vol_card.setObjectName("Card")
        vol_layout = QHBoxLayout(vol_card)
        vol_layout.setContentsMargins(14, 10, 14, 10)
        vol_layout.setSpacing(10)

        self.mute_btn = QPushButton("🔊 الصوت")
        self.mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute_btn.clicked.connect(self.toggle_mute)
        vol_layout.addWidget(self.mute_btn)

        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(50)
        self.vol_slider.valueChanged.connect(self.on_volume_slider_changed)
        vol_layout.addWidget(self.vol_slider, 1)

        self.vol_pct_lbl = QLabel("--%")
        self.vol_pct_lbl.setFixedWidth(44)
        self.vol_pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        vol_layout.addWidget(self.vol_pct_lbl)
        main_layout.addWidget(vol_card)

        # Quick Troubleshooting Actions Bar (grid so narrow widths never clip)
        actions_grid = QGridLayout()
        actions_grid.setSpacing(8)

        fix_hdmi_btn = QPushButton("🛠 إصلاح صوت الشاشة (HDMI)")
        fix_hdmi_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fix_hdmi_btn.clicked.connect(self.show_hdmi_fix_guide)
        actions_grid.addWidget(fix_hdmi_btn, 0, 0)

        open_cpl_btn = QPushButton("🎛 لوحة الصوت (mmsys.cpl)")
        open_cpl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_cpl_btn.clicked.connect(self.open_sound_control_panel)
        actions_grid.addWidget(open_cpl_btn, 0, 1)

        eartrumpet_btn = QPushButton("❓ الأيقونتين وميكسر FxSound")
        eartrumpet_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        eartrumpet_btn.clicked.connect(self.explain_dual_icons)
        actions_grid.addWidget(eartrumpet_btn, 0, 2)

        main_layout.addLayout(actions_grid)

        # Scroll Area for devices
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.scroll_content = QWidget()
        self.cards_layout = QVBoxLayout(self.scroll_content)
        self.cards_layout.setSpacing(10)
        self.cards_layout.setContentsMargins(0, 0, 4, 0)
        scroll.setWidget(self.scroll_content)
        main_layout.addWidget(scroll, 1)

        # Status Label
        self.status_lbl = QLabel("⏳ جاري فحص مخارج الصوت المتاحة...")
        self.status_lbl.setObjectName("StatusBar")
        self.status_lbl.setWordWrap(True)
        main_layout.addWidget(self.status_lbl)

        # Keyboard shortcut F5 to refresh
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.trigger_scan(force_rebuild=True))

        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.trigger_scan(force_rebuild=False))
        self.timer.start(3000)

        self._apply_theme(self._theme_mode)

        self._force_rebuild_next = True
        self.trigger_scan(force_rebuild=True)

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        self._sync_theme_btns(self._theme_mode)
        pct_color = "#15803d" if self._theme_mode == "light" else APP_HOVER
        self.vol_pct_lbl.setStyleSheet(f"color: {pct_color}; font-weight: 800; font-size: 13px;")
        for card in self._device_cards:
            card.apply_theme(self._theme_mode)
        if hasattr(self, "empty_lbl") and self.empty_lbl is not None:
            self.empty_lbl.setObjectName("Subtitle")
            ui_theme._repolish(self.empty_lbl)

    def _on_tray_hide(self):
        self._is_hidden_to_tray = True
        self.timer.stop()

    def _on_tray_show(self):
        self._is_hidden_to_tray = False
        if not self.timer.isActive():
            self.timer.start(3000)
        self.trigger_scan(force_rebuild=False)

    def trigger_scan(self, force_rebuild: bool = False):
        if force_rebuild:
            self._force_rebuild_next = True
        if self._scan_worker is not None and self._scan_worker.isRunning():
            return
        if force_rebuild:
            self.refresh_btn.setEnabled(False)
            self.refresh_btn.setText("⏳ ...")
        worker = DeviceScanWorker()
        worker.scanned.connect(self.on_devices_scanned)
        worker.finished.connect(self._on_scan_finished)
        self._scan_worker = worker
        worker.start()

    def _on_scan_finished(self):
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("🔄 تحديث")

    def on_devices_scanned(self, devices: list, current_def: str, vol_pct: int, is_muted: bool):
        if vol_pct >= 0:
            self._updating_vol_ui = True
            self.vol_slider.setValue(vol_pct)
            self.vol_pct_lbl.setText(f"{vol_pct}%")
            self._is_muted = is_muted
            self._refresh_mute_button_style()
            self._updating_vol_ui = False

        snapshot = (current_def, tuple((d["id"], d["name"]) for d in devices))
        if not self._force_rebuild_next and snapshot == self._last_snapshot:
            return

        self._force_rebuild_next = False
        self._last_snapshot = snapshot
        self.count_badge.setText(f"{len(devices)} مخرج نشط")

        self._device_cards.clear()
        self.empty_lbl = None
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        if not devices:
            lbl = QLabel("لم يتم العثور على أجهزة صوتية نشطة.\nتأكد من توصيل السماعات أو استخدم أداة إصلاح صوت الشاشة بالأعلى.")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setObjectName("Subtitle")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 14px; padding: 36px;")
            self.empty_lbl = lbl
            self.cards_layout.addWidget(lbl)
            self.status_lbl.setText("⚠ لا توجد مخارج صوت نشطة حالياً.")
            return

        devices.sort(key=lambda d: (0 if d["id"] == current_def else 1, d["name"].lower()))

        active_name = ""
        for dev in devices:
            is_def = (dev["id"] == current_def)
            if is_def:
                active_name = dev["name"]
            card = DeviceCard(dev, is_def, self.on_switch_device, self.on_test_sound, self._theme_mode)
            self._device_cards.append(card)
            self.cards_layout.addWidget(card)

        self.cards_layout.addStretch()
        if active_name:
            self.status_lbl.setText(f"✓ المخرج النشط حالياً: {active_name}")

    def _refresh_mute_button_style(self):
        if self._is_muted:
            self.mute_btn.setText("🔇 مكتوم")
            self.mute_btn.setObjectName("DangerBtn")
        else:
            self.mute_btn.setText("🔊 الصوت")
            self.mute_btn.setObjectName("")
        ui_theme._repolish(self.mute_btn)

    def on_volume_slider_changed(self, value: int):
        self.vol_pct_lbl.setText(f"{value}%")
        if self._updating_vol_ui:
            return
        if set_master_volume(value) and self._is_muted and value > 0:
            if set_master_mute(False):
                self._is_muted = False
                self._refresh_mute_button_style()

    def toggle_mute(self):
        new_state = not self._is_muted
        if set_master_mute(new_state):
            self._is_muted = new_state
            self._refresh_mute_button_style()
            self.status_lbl.setText("🔇 تم كتم الصوت." if new_state else "🔊 تم إلغاء كتم الصوت.")

    def on_test_sound(self, is_active: bool, dev_name: str):
        play_test_chime_async()
        if is_active:
            self.status_lbl.setText(f"🎵 تم تشغيل نغمة التجربة على: {dev_name}")
        else:
            self.status_lbl.setText("🎵 تم تشغيل نغمة التجربة على المخرج النشط حالياً — اضغط «تحويل الصوت هنا» للتبديل أولاً.")

    def on_switch_device(self, dev_id: str, name: str):
        if self._switch_worker is not None and self._switch_worker.isRunning():
            return
        self.status_lbl.setText(f"⏳ جاري تحويل الصوت إلى: {name}...")
        worker = SwitchWorker(dev_id, name)
        worker.finished_switch.connect(self._on_switch_done)
        self._switch_worker = worker
        worker.start()

    def _on_switch_done(self, success: bool, name: str):
        if success:
            self.status_lbl.setText(f"✓ تم تحويل الصوت بنجاح إلى: {name}")
            play_test_chime_async()
            self.trigger_scan(force_rebuild=True)
        else:
            self.status_lbl.setText(f"❌ تعذر تحويل الصوت إلى: {name}")
            QMessageBox.critical(self, "خطأ", f"تعذر تبديل الصوت إلى الجهاز:\n{name}")

    def open_sound_control_panel(self):
        try:
            subprocess.Popen(["control", "mmsys.cpl,,playback"], creationflags=NO_WINDOW_FLAGS)
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح لوحة الصوت:\n{e}")

    def open_device_manager(self):
        try:
            os.startfile("devmgmt.msc")
        except Exception:
            try:
                subprocess.Popen(["mmc.exe", "devmgmt.msc"], creationflags=NO_WINDOW_FLAGS)
            except Exception as e:
                QMessageBox.critical(self, "خطأ", f"تعذر فتح إدارة الأجهزة:\n{e}")

    def show_hdmi_fix_guide(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{APP_BRAND} — دليل تشغيل وإصلاح صوت الشاشة (Toshiba TV / HDMI)")
        dlg.resize(620, 490)
        dlg.setStyleSheet(_build_stylesheet(self._theme_mode))

        is_light = self._theme_mode == "light"
        title_col = "#0369a1" if is_light else "#38bdf8"

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("🖥 حل مشكلة اختفاء صوت الشاشة في كروت AMD Radeon:")
        title.setWordWrap(True)
        title.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {title_col};")
        layout.addWidget(title)

        info = QTextEdit()
        info.setReadOnly(True)
        info.setStyleSheet("font-size: 13px; padding: 10px;")
        info.setHtml("""
        <p dir="rtl" style="line-height: 1.7;">
        <b>السبب:</b> شاشتك موصولة بكابل HDMI بكارت الشاشة AMD Radeon RX 580، لكن تعريف صوت AMD الرسمي (AMD High Definition Audio Device) يحتوي على خلل شائع يجعله يعتبر الشاشة غير موصولة (Not Plugged In).<br><br>
        <b>خطوات الإصلاح الفورية (مضمونة 100%):</b><br>
        1. اضغط على الزر أدناه <b>(فتح إدارة الأجهزة Device Manager)</b>.<br>
        2. انزل إلى قسم <b>Sound, video and game controllers</b>.<br>
        3. اضغط كليك يمين على: <b>AMD High Definition Audio Device</b> واختر <b>Update driver</b>.<br>
        4. اختر: <b>Browse my computer for drivers</b>.<br>
        5. اختر: <b>Let me pick from a list of available drivers on my computer</b>.<br>
        6. اختر التعريف الافتراضي القياسي من ميكروسوفت باسم: <b>High Definition Audio Device</b> واضغط Next.<br>
        7. وافق على الرسالة وأعد تشغيل لوحة الصوت، وسيظهر لك خيار صوت التلفزيون/الشاشة <b>(Toshiba TV)</b> فوراً!
        </p>
        """)
        layout.addWidget(info)

        btn_row = QHBoxLayout()
        open_dev = QPushButton("🔧 فتح إدارة الأجهزة (Device Manager)")
        open_dev.setObjectName("AccentBtn")
        open_dev.setCursor(Qt.CursorShape.PointingHandCursor)
        open_dev.clicked.connect(self.open_device_manager)
        btn_row.addWidget(open_dev)

        open_cpl = QPushButton("🎛 فتح لوحة الصوت (mmsys.cpl)")
        open_cpl.setCursor(Qt.CursorShape.PointingHandCursor)
        open_cpl.clicked.connect(self.open_sound_control_panel)
        btn_row.addWidget(open_cpl)

        layout.addLayout(btn_row)
        dlg.exec()

    def explain_dual_icons(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{APP_BRAND} — تفسير أيقونة الصوت المزدوجة وميكسر FxSound")
        dlg.resize(590, 430)
        dlg.setStyleSheet(_build_stylesheet(self._theme_mode))

        is_light = self._theme_mode == "light"
        title_col = "#b45309" if is_light else "#fbbf24"

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("🔍 لماذا تظهر أيقونتان للصوت؟ ولماذا يظهر FxSound دائماً؟")
        title.setWordWrap(True)
        title.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {title_col};")
        layout.addWidget(title)

        info = QTextEdit()
        info.setReadOnly(True)
        info.setStyleSheet("font-size: 13px; padding: 10px;")
        info.setHtml("""
        <p dir="rtl" style="line-height: 1.7;">
        <b>1. سر الأيقونتين (علامتي الصوت في شريط المهام):</b><br>
        جهازك مثبت عليه برنامج اسمه <b>EarTrumpet</b> (وهو البرنامج الذي فتح لك القائمة الرأسية الأنيقة).<br>
        برنامج EarTrumpet يضع أيقونة سماعة خاصة به في شريط المهام بجانب أيقونة ويندوز الأصلية! ولذلك ترى أيقونتين لنفس الوظيفة.<br>
        <i>الحل:</i> يمكنك إخفاء أيقونة ويندوز الأصلية من إعدادات شريط المهام (Settings → Taskbar → Turn system icons on or off → Volume: Off) والاكتفاء بأيقونة EarTrumpet.<br><br>
        <b>2. لماذا يظهر FxSound Speakers في الميكسر حتى عند إغلاقه؟</b><br>
        برنامج <b>FxSound</b> يثبت كارت صوت افتراضي (Virtual Audio Driver). كارت الصوت هذا يظل مسجلاً في نواة النظام طوال الوقت لكي تتمكن البرامج من إرسال الصوت إليه ليقوم بتضخيمه. وبما أن برنامج EarTrumpet يعرض جميع مخارج الصوت المتاحة معاً، فهو يظهر دائماً.
        </p>
        """)
        layout.addWidget(info)

        close_btn = QPushButton("فهمت، إغلاق")
        close_btn.setObjectName("AccentBtn")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(dlg.accept)
        layout.addWidget(close_btn)
        dlg.exec()

    def closeEvent(self, event):
        self.timer.stop()
        if getattr(self, "_tray_icon", None) is not None:
            try:
                self._tray_icon.hide()
            except Exception:
                pass
        for w in (self._scan_worker, self._switch_worker):
            if w is not None and w.isRunning():
                w.wait(1500)
        event.accept()


def main():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SoundDeck.Studio.App")
        except Exception:
            pass
    app = QApplication(sys.argv)
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    window = QuickAudioApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
