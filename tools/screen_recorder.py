"""
FrameCast — مسجل الشاشة وضغط الفيديو الاحترافي
تسجيل الشاشة بأي دقة وبأي بيت ريت مع التحكم في صوت المايك وضغط الفيديو بدون فقدان الجودة.
"""

import sys
import os
import re
import glob
import json
import time
import shutil
import ctypes
import tempfile
import threading
import subprocess
from pathlib import Path
from collections import deque

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QComboBox, QSlider, QScrollArea,
    QCheckBox, QFileDialog, QMessageBox, QTabWidget, QProgressBar
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt6.QtGui import QFont, QIcon, QGuiApplication

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import ui_theme

APP_BRAND = "FrameCast"
APP_ACCENT = "#e11d48"
APP_HOVER = "#f43f5e"
APP_LIP = "#881337"
ICON_PATH = TOOLS_DIR / "icons" / "framecast.ico"

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screen_recorder_config.json")
REC_OUTPUT_DIR = os.path.join(os.path.expanduser("~"), "Videos", "QuickRecorder")
os.makedirs(REC_OUTPUT_DIR, exist_ok=True)

NO_WINDOW_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
REC_CREATE_FLAGS = (
    (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    if sys.platform == "win32" else 0
)


def find_ffmpeg_exe():
    which_ff = shutil.which("ffmpeg")
    if which_ff and os.path.exists(which_ff):
        return which_ff

    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates = []
        if local_app:
            links_ff = os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffmpeg.exe")
            if os.path.exists(links_ff):
                return links_ff
            winget_pkgs = os.path.join(local_app, "Microsoft", "WinGet", "Packages")
            if os.path.isdir(winget_pkgs):
                candidates.extend(
                    glob.glob(os.path.join(winget_pkgs, "*FFmpeg*", "**", "ffmpeg.exe"), recursive=True)
                )
        for common in (r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"):
            if os.path.exists(common):
                candidates.append(common)
        for path in candidates:
            if os.path.exists(path):
                return path

    try:
        import imageio_ffmpeg
        ff_exe = imageio_ffmpeg.get_ffmpeg_exe()
        if ff_exe and os.path.exists(ff_exe):
            return ff_exe
    except Exception:
        pass
    return None


def find_ffprobe_exe(ffmpeg_exe=None):
    which_fp = shutil.which("ffprobe")
    if which_fp and os.path.exists(which_fp):
        return which_fp
    if ffmpeg_exe:
        sibling = os.path.join(os.path.dirname(ffmpeg_exe), "ffprobe.exe" if sys.platform == "win32" else "ffprobe")
        if os.path.exists(sibling):
            return sibling
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            links_fp = os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffprobe.exe")
            if os.path.exists(links_fp):
                return links_fp
            winget_pkgs = os.path.join(local_app, "Microsoft", "WinGet", "Packages")
            if os.path.isdir(winget_pkgs):
                found = glob.glob(os.path.join(winget_pkgs, "*FFmpeg*", "**", "ffprobe.exe"), recursive=True)
                if found:
                    return found[0]
    return None


def load_config():
    defaults = {
        "output_dir": REC_OUTPUT_DIR,
        "res_idx": 0,
        "fps_idx": 0,
        "bitrate_idx": 1,
        "use_mic": True,
        "mic_gain": 100,
        "crf_idx": 1,
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                defaults.update(data)
        except Exception:
            pass
    if not defaults["output_dir"] or not os.path.isdir(defaults["output_dir"]):
        defaults["output_dir"] = REC_OUTPUT_DIR
    return defaults


def save_config(cfg):
    try:
        cfg_dir = os.path.dirname(CONFIG_PATH) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".rec_cfg_", suffix=".tmp", dir=cfg_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, CONFIG_PATH)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
    except Exception:
        pass


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return cleaned or "video"


def format_size(num_bytes: int) -> str:
    if num_bytes >= 1024 ** 3:
        return f"{num_bytes / (1024 ** 3):.2f} GB"
    return f"{num_bytes / (1024 ** 2):.1f} MB"


def get_audio_input_devices(ffmpeg_exe):
    """الحصول على أجهزة المايكروفون عبر ffmpeg dshow بدون إظهار نافذة سوداء"""
    devs = []
    if not ffmpeg_exe:
        return devs
    try:
        cmd = [ffmpeg_exe, "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=6,
            creationflags=NO_WINDOW_FLAGS,
        )
        for line in res.stderr.splitlines():
            if "(audio)" in line:
                parts = line.split('"')
                if len(parts) >= 2:
                    name = parts[1].strip()
                    if name and name not in devs and "dummy" not in name.lower():
                        devs.append(name)
    except Exception:
        pass
    return devs


def probe_video_duration(file_path, ffmpeg_exe, ffprobe_exe):
    if ffprobe_exe:
        try:
            res = subprocess.run(
                [
                    ffprobe_exe, "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    file_path,
                ],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=NO_WINDOW_FLAGS,
            )
            val = res.stdout.strip()
            if val:
                return float(val)
        except Exception:
            pass
    if ffmpeg_exe:
        try:
            res = subprocess.run(
                [ffmpeg_exe, "-i", file_path],
                capture_output=True,
                text=True,
                errors="ignore",
                timeout=8,
                creationflags=NO_WINDOW_FLAGS,
            )
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr)
            if m:
                return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        except Exception:
            pass
    return 0.0


class RecorderSignals(QObject):
    mics_loaded = pyqtSignal(list)
    rec_stopped = pyqtSignal(str, bool, str)  # output_path, ok, error_msg
    rec_crashed = pyqtSignal(str)
    compress_progress = pyqtSignal(int, str)
    compress_done = pyqtSignal(str, float, float, float)  # out_file, orig_mb, new_mb, pct
    compress_failed = pyqtSignal(str)
    compress_cancelled = pyqtSignal()


def _build_stylesheet(mode: str) -> str:
    is_light = str(mode).lower() == "light"
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=APP_ACCENT, accent_hover=APP_HOVER, accent_lip=APP_LIP
    )
    if is_light:
        sunk_bg = "#EAE5DC"
        sunk_border = "#CFC8BC"
        stop_top = "#10B981"
        stop_bot = "#059669"
        stop_lip = "#065F46"
        missing_bg = "#FEE2E2"
        missing_fg = "#991B1B"
        missing_border = "#EF4444"
        ok_bg = "#DCFCE7"
        ok_fg = "#166534"
        ok_border = "#16A34A"
    else:
        sunk_bg = "#111114"
        sunk_border = "#2E2E36"
        stop_top = "#34D399"
        stop_bot = "#059669"
        stop_lip = "#064E3B"
        missing_bg = "#3B1219"
        missing_fg = "#FCA5A5"
        missing_border = "#EF4444"
        ok_bg = "#0E2A1D"
        ok_fg = "#4ADE80"
        ok_border = "#22C55E"

    extra = f"""
QPushButton#StopBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {stop_top}, stop:1 {stop_bot});
    color: #FFFFFF;
    border-top: 1px solid #6EE7B7;
    border-left: 1px solid {stop_bot};
    border-right: 1px solid {stop_bot};
    border-bottom: 3px solid {stop_lip};
    padding: 12px;
    font-size: 15px;
    font-weight: 800;
}}
QPushButton#RecBtn {{
    padding: 12px;
    font-size: 15px;
    font-weight: 800;
}}
QLabel#PathBox {{
    background-color: {sunk_bg};
    border: 1px solid {sunk_border};
    border-radius: 9px;
    padding: 8px 12px;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#FfBadgeOk {{
    background-color: {ok_bg};
    color: {ok_fg};
    border: 1px solid {ok_border};
    border-radius: 9px;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 10px;
}}
QLabel#FfBadgeMissing {{
    background-color: {missing_bg};
    color: {missing_fg};
    border: 1px solid {missing_border};
    border-radius: 9px;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 10px;
}}
"""
    return base + extra


class QuickRecorderApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — مسجل الشاشة وضغط الفيديو")
        self.resize(690, 740)
        self.setMinimumSize(460, 500)

        self._theme_mode = ui_theme.get_saved_theme()
        self._ui_hidden = False
        self._rec_status_kind = "muted"
        self._compress_status_kind = "muted"

        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self.cfg = load_config()
        self.output_dir = self.cfg["output_dir"]
        os.makedirs(self.output_dir, exist_ok=True)

        self.ffmpeg_exe = find_ffmpeg_exe()
        self.ffprobe_exe = find_ffprobe_exe(self.ffmpeg_exe)

        self.is_recording = False
        self.is_stopping = False
        self.rec_process = None
        self.rec_seconds = 0
        self.current_output = ""
        self._rec_stderr_tail = deque(maxlen=25)

        self.selected_compress_file = None
        self.last_compressed_file = None
        self.is_compressing = False
        self.compress_process = None
        self.compress_cancel_event = threading.Event()

        self.signals = RecorderSignals()
        self.signals.mics_loaded.connect(self._on_mics_loaded)
        self.signals.rec_stopped.connect(self._on_recording_stopped)
        self.signals.rec_crashed.connect(self._on_recording_crashed)
        self.signals.compress_progress.connect(self._on_compress_progress)
        self.signals.compress_done.connect(self._on_compress_done)
        self.signals.compress_failed.connect(self._on_compress_failed)
        self.signals.compress_cancelled.connect(self._on_compress_cancelled)

        self.init_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_timer_tick)

        # Load microphones asynchronously so UI opens instantly
        self.refresh_microphones_async()

    def _tone(self, kind: str) -> str:
        is_light = self._theme_mode == "light"
        palette = {
            "muted": "#5C574F" if is_light else "#A1A1AA",
            "ok": "#15803D" if is_light else "#4ADE80",
            "warn": "#B45309" if is_light else "#FBBF24",
            "err": "#B91C1C" if is_light else "#F87171",
            "accent": "#BE123C" if is_light else "#FB7185",
            "text": "#1C1B19" if is_light else "#F2F2F5",
        }
        return palette.get(kind, palette["text"])

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        self._sync_theme_btns(self._theme_mode)
        self.time_lbl.setStyleSheet(f"color: {self._tone('accent')};")
        self.rec_status_lbl.setStyleSheet(
            f"color: {self._tone(self._rec_status_kind)}; font-weight: 700; font-size: 14px;"
        )
        self.compress_status.setStyleSheet(
            f"color: {self._tone(self._compress_status_kind)}; font-weight: 600; font-size: 12px;"
        )
        if hasattr(self, "compress_title_lbl"):
            self.compress_title_lbl.setStyleSheet(
                f"font-weight: 800; font-size: 15px; color: {self._tone('accent')};"
            )

    def _on_tray_hide(self):
        self._ui_hidden = True

    def _on_tray_show(self):
        self._ui_hidden = False
        self._refresh_recording_readout()

    def _quit_from_tray(self):
        if self.is_recording or self.is_compressing:
            self._on_tray_show()
            self.showNormal()
            self.raise_()
            self.activateWindow()
        self.close()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(16, 14, 16, 14)
        main_layout.setSpacing(10)

        # Header
        header = QFrame()
        header.setObjectName("Card")
        hl = QVBoxLayout(header)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        ht = QLabel(f"🎥 {APP_BRAND}")
        ht.setObjectName("AccentTitle")

        ff_badge = QLabel("✓ FFmpeg جاهز" if self.ffmpeg_exe else "⚠ FFmpeg غير موجود")
        ff_badge.setObjectName("FfBadgeOk" if self.ffmpeg_exe else "FfBadgeMissing")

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
            on_quit=self._quit_from_tray,
        )

        top_row.addWidget(ht)
        top_row.addWidget(ff_badge)
        top_row.addStretch()
        top_row.addWidget(theme_widget)
        top_row.addWidget(self.hide_btn)
        hl.addLayout(top_row)

        hd = QLabel("تسجيل شاشة احترافي بأي دقة وبأي معدل بت مع ضغط الفيديو الذكي H.264")
        hd.setObjectName("Subtitle")
        hd.setWordWrap(True)
        hl.addWidget(hd)
        main_layout.addWidget(header)

        # Scrollable Tabs
        tabs = QTabWidget()

        rec_scroll = QScrollArea()
        rec_scroll.setWidgetResizable(True)
        tab_rec = QWidget()
        self.build_recorder_tab(tab_rec)
        rec_scroll.setWidget(tab_rec)

        comp_scroll = QScrollArea()
        comp_scroll.setWidgetResizable(True)
        tab_compress = QWidget()
        self.build_compress_tab(tab_compress)
        comp_scroll.setWidget(tab_compress)

        tabs.addTab(rec_scroll, "🔴 تسجيل الشاشة والصوت")
        tabs.addTab(comp_scroll, "📦 ضغط الفيديو الذكي")
        main_layout.addWidget(tabs, 1)

        self._apply_theme(self._theme_mode)

    def _populate_screens(self):
        self._screen_choices = [("سطح المكتب الكامل (All Monitors)", None)]
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        for idx, scr in enumerate(screens, 1):
            g = scr.geometry()
            dpr = scr.devicePixelRatio()
            pw = int(round(g.width() * dpr))
            ph = int(round(g.height() * dpr))
            tag = " [الأساسية]" if scr == primary else ""
            label = f"شاشة {idx}: {scr.name()} ({pw}×{ph}){tag}"
            self._screen_choices.append((label, scr))

    def build_recorder_tab(self, tab):
        l = QVBoxLayout(tab)
        l.setContentsMargins(14, 14, 14, 14)
        l.setSpacing(10)

        # Video settings card
        v_card = QFrame()
        v_card.setObjectName("Card")
        vl = QVBoxLayout(v_card)
        vl.setContentsMargins(14, 12, 14, 12)
        vl.setSpacing(9)

        v_title = QLabel("⚙️ إعدادات الشاشة والدقة ومعدل البث (Video Settings):")
        v_title.setStyleSheet("font-weight: 800; font-size: 14px;")
        vl.addWidget(v_title)

        # Monitor Row (supports multi-monitor & HiDPI accurately)
        self._populate_screens()
        scr_row = QHBoxLayout()
        scr_lbl = QLabel("الشاشة المستهدفة:")
        scr_lbl.setObjectName("Subtitle")
        self.combo_screen = QComboBox()
        for label, _ in self._screen_choices:
            self.combo_screen.addItem(label)
        if len(self._screen_choices) > 1:
            for i, (_, scr) in enumerate(self._screen_choices):
                if scr == QGuiApplication.primaryScreen():
                    self.combo_screen.setCurrentIndex(i)
                    break
        scr_row.addWidget(scr_lbl)
        scr_row.addWidget(self.combo_screen, 1)
        vl.addLayout(scr_row)

        r1 = QHBoxLayout()
        r1_lbl = QLabel("الدقة:")
        r1_lbl.setObjectName("Subtitle")
        self.combo_res = QComboBox()
        self.combo_res.addItems([
            "الأصلية للشاشة (Native)",
            "1920x1080 (Full HD 1080p)",
            "1280x720 (HD 720p)",
            "2560x1440 (2K)",
        ])
        self.combo_res.setCurrentIndex(min(self.cfg.get("res_idx", 0), 3))
        self.combo_res.currentIndexChanged.connect(self._persist_config)
        r1.addWidget(r1_lbl)
        r1.addWidget(self.combo_res, 1)

        fps_lbl = QLabel("الإطارات:")
        fps_lbl.setObjectName("Subtitle")
        self.combo_fps = QComboBox()
        self.combo_fps.addItems(["30 FPS", "60 FPS (سلس جداً للألعاب)"])
        self.combo_fps.setCurrentIndex(min(self.cfg.get("fps_idx", 0), 1))
        self.combo_fps.currentIndexChanged.connect(self._persist_config)
        r1.addWidget(fps_lbl)
        r1.addWidget(self.combo_fps)
        vl.addLayout(r1)

        r2 = QHBoxLayout()
        br_lbl = QLabel("معدل البت:")
        br_lbl.setObjectName("Subtitle")
        self.combo_bitrate = QComboBox()
        self.combo_bitrate.addItems([
            "2500 kbps (حجم صغير واقتصادي)",
            "5000 kbps (متوازن عالي الجودة - موصى به)",
            "8000 kbps (جودة ستوديو فائقة)",
            "12000 kbps (معيار يوتيوب 60fps عالي النقاء)",
            "20000 kbps (20 Mbps - دقة خارقة للألعاب السريعة)",
            "30000 kbps (30 Mbps - نقاء سينمائي فائق)",
            "50000 kbps (50 Mbps - أقصى دقة بدون أي ضغط)",
        ])
        self.combo_bitrate.setCurrentIndex(min(self.cfg.get("bitrate_idx", 1), 6))
        self.combo_bitrate.currentIndexChanged.connect(self._persist_config)
        r2.addWidget(br_lbl)
        r2.addWidget(self.combo_bitrate, 1)
        vl.addLayout(r2)
        l.addWidget(v_card)

        # Audio settings card
        a_card = QFrame()
        a_card.setObjectName("Card")
        al = QVBoxLayout(a_card)
        al.setContentsMargins(14, 12, 14, 12)
        al.setSpacing(9)

        a_title = QLabel("🎙️ إعدادات المايكروفون والصوت (Audio Settings):")
        a_title.setStyleSheet("font-weight: 800; font-size: 14px;")
        al.addWidget(a_title)

        self.chk_mic = QCheckBox("تسجيل صوت المايكروفون (ألغِ التحديد لتسجيل الشاشة وحدها)")
        self.chk_mic.setChecked(bool(self.cfg.get("use_mic", True)))
        self.chk_mic.toggled.connect(self.toggle_mic_controls)
        al.addWidget(self.chk_mic)

        mic_row = QHBoxLayout()
        mic_lbl = QLabel("اختر المايك:")
        mic_lbl.setObjectName("Subtitle")
        self.combo_mic = QComboBox()
        self.combo_mic.addItem("⏳ جاري البحث عن أجهزة المايك...")
        self.btn_refresh_mic = QPushButton("🔄")
        self.btn_refresh_mic.setFixedWidth(40)
        self.btn_refresh_mic.setToolTip("تحديث قائمة المايكروفونات")
        self.btn_refresh_mic.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh_mic.clicked.connect(self.refresh_microphones_async)
        mic_row.addWidget(mic_lbl)
        mic_row.addWidget(self.combo_mic, 1)
        mic_row.addWidget(self.btn_refresh_mic)
        al.addLayout(mic_row)

        vol_row = QHBoxLayout()
        init_gain = int(self.cfg.get("mic_gain", 100))
        self.vol_lbl = QLabel(f"مستوى صوت المايك (Gain): {init_gain}%")
        self.vol_lbl.setObjectName("Subtitle")
        self.slider_vol = QSlider(Qt.Orientation.Horizontal)
        self.slider_vol.setRange(0, 200)
        self.slider_vol.setValue(init_gain)
        self.slider_vol.valueChanged.connect(self._on_gain_changed)
        vol_row.addWidget(self.vol_lbl)
        vol_row.addWidget(self.slider_vol, 1)
        al.addLayout(vol_row)

        self.toggle_mic_controls(self.chk_mic.isChecked())
        l.addWidget(a_card)

        # Status & timer card
        status_card = QFrame()
        status_card.setObjectName("Card")
        sl = QHBoxLayout(status_card)
        sl.setContentsMargins(16, 12, 16, 12)

        status_left = QVBoxLayout()
        self.rec_status_lbl = QLabel("● التسجيل جاهز")
        self.rec_size_lbl = QLabel(f"مجلد الحفظ: {self.output_dir}")
        self.rec_size_lbl.setObjectName("Subtitle")
        self.rec_size_lbl.setWordWrap(True)
        status_left.addWidget(self.rec_status_lbl)
        status_left.addWidget(self.rec_size_lbl)

        self.time_lbl = QLabel("00:00:00")
        self.time_lbl.setFont(QFont("Consolas", 22, QFont.Weight.Bold))

        sl.addLayout(status_left, 1)
        sl.addWidget(self.time_lbl)
        l.addWidget(status_card)

        # Main Record button
        self.btn_rec = QPushButton("🔴 بدء تسجيل الشاشة فوراً")
        self.btn_rec.setObjectName("RecBtn")
        self.btn_rec.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_rec.clicked.connect(self.toggle_recording)
        l.addWidget(self.btn_rec)

        folder_row = QHBoxLayout()
        open_rec_folder = QPushButton("📂 فتح مجلد الفيديوهات المسجلة")
        open_rec_folder.setObjectName("AccentBtn")
        open_rec_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        open_rec_folder.clicked.connect(self.open_output_folder)
        folder_row.addWidget(open_rec_folder, 1)

        change_rec_folder = QPushButton("تغيير المجلد...")
        change_rec_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        change_rec_folder.clicked.connect(self.change_output_folder)
        folder_row.addWidget(change_rec_folder)
        l.addLayout(folder_row)
        l.addStretch()

    def build_compress_tab(self, tab):
        l = QVBoxLayout(tab)
        l.setContentsMargins(16, 16, 16, 16)
        l.setSpacing(12)

        info_card = QFrame()
        info_card.setObjectName("Card")
        il = QVBoxLayout(info_card)
        il.setContentsMargins(14, 12, 14, 12)
        self.compress_title_lbl = QLabel("📦 محرك ضغط الفيديو فائق الذكاء (H.264 Smart CRF)")
        d = QLabel("يقوم بتقليص حجم الفيديو بنسبة 70% إلى 85% مع الحفاظ على وضوح الخطوط ودقة الصورة دون أي تشويش.")
        d.setWordWrap(True)
        d.setObjectName("Subtitle")
        il.addWidget(self.compress_title_lbl)
        il.addWidget(d)
        l.addWidget(info_card)

        file_row = QHBoxLayout()
        self.compress_file_path = QLabel("لم يتم اختيار فيديو بعد...")
        self.compress_file_path.setObjectName("PathBox")
        self.compress_file_path.setWordWrap(True)

        pick_btn = QPushButton("📁 اختيار فيديو")
        pick_btn.setObjectName("AccentBtn")
        pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pick_btn.clicked.connect(self.pick_video_to_compress)
        file_row.addWidget(self.compress_file_path, 1)
        file_row.addWidget(pick_btn)
        l.addLayout(file_row)

        c_level_card = QFrame()
        c_level_card.setObjectName("Card")
        cl = QVBoxLayout(c_level_card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(8)

        cl_t = QLabel("مستوى الضغط المستهدف:")
        cl_t.setStyleSheet("font-weight: 700; font-size: 13px;")
        cl.addWidget(cl_t)

        self.combo_crf = QComboBox()
        self.combo_crf.addItems([
            "ضغط فائق (حجم صغير جداً للواتساب والتليجرام - CRF 28)",
            "ضغط متوازن (يوصى به - جودة عالية وحجم صغير - CRF 24)",
            "ضغط خفيف (أعلى جودة ممكنة - CRF 20)",
        ])
        self.combo_crf.setCurrentIndex(min(self.cfg.get("crf_idx", 1), 2))
        self.combo_crf.currentIndexChanged.connect(self._persist_config)
        cl.addWidget(self.combo_crf)
        l.addWidget(c_level_card)

        btn_row = QHBoxLayout()
        self.compress_btn = QPushButton("⚡ بدء ضغط الفيديو الآن")
        self.compress_btn.setObjectName("AccentBtn")
        self.compress_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.compress_btn.clicked.connect(self.start_compression)
        btn_row.addWidget(self.compress_btn, 1)

        self.cancel_compress_btn = QPushButton("⏹ إلغاء")
        self.cancel_compress_btn.setObjectName("DangerBtn")
        self.cancel_compress_btn.setEnabled(False)
        self.cancel_compress_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_compress_btn.clicked.connect(self.cancel_compression)
        btn_row.addWidget(self.cancel_compress_btn)
        l.addLayout(btn_row)

        self.compress_progress = QProgressBar()
        self.compress_progress.setRange(0, 100)
        self.compress_progress.setValue(0)
        l.addWidget(self.compress_progress)

        self.compress_status = QLabel("جاهز للضغط.")
        self.compress_status.setWordWrap(True)
        l.addWidget(self.compress_status)

        self.open_compressed_folder_btn = QPushButton("📂 فتح مجلد الفيديو المضغوط")
        self.open_compressed_folder_btn.setEnabled(False)
        self.open_compressed_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_compressed_folder_btn.clicked.connect(self.open_compressed_folder)
        l.addWidget(self.open_compressed_folder_btn)
        l.addStretch()

    def _persist_config(self):
        self.cfg["output_dir"] = self.output_dir
        self.cfg["res_idx"] = self.combo_res.currentIndex()
        self.cfg["fps_idx"] = self.combo_fps.currentIndex()
        self.cfg["bitrate_idx"] = self.combo_bitrate.currentIndex()
        self.cfg["use_mic"] = self.chk_mic.isChecked()
        self.cfg["mic_gain"] = self.slider_vol.value()
        if hasattr(self, "combo_crf"):
            self.cfg["crf_idx"] = self.combo_crf.currentIndex()
        save_config(self.cfg)

    def _on_gain_changed(self, val):
        self.vol_lbl.setText(f"مستوى صوت المايك (Gain): {val}%")
        self._persist_config()

    def refresh_microphones_async(self):
        self.btn_refresh_mic.setEnabled(False)
        ff = self.ffmpeg_exe

        def _worker():
            devs = get_audio_input_devices(ff)
            self.signals.mics_loaded.emit(devs)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_mics_loaded(self, devs):
        self.btn_refresh_mic.setEnabled(True)
        prev = self.combo_mic.currentText()
        self.combo_mic.clear()
        if devs:
            for d in devs:
                self.combo_mic.addItem(d)
            idx = self.combo_mic.findText(prev)
            if idx >= 0:
                self.combo_mic.setCurrentIndex(idx)
        else:
            self.combo_mic.addItem("لا يوجد مايكروفون متصل")
            if self.chk_mic.isChecked():
                self.chk_mic.setChecked(False)

    def toggle_mic_controls(self, checked):
        self.combo_mic.setEnabled(checked)
        self.slider_vol.setEnabled(checked)
        self.btn_refresh_mic.setEnabled(checked)
        self._persist_config()

    def open_output_folder(self):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            os.startfile(self.output_dir)
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح المجلد:\n{e}")

    def change_output_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "اختر مجلد حفظ التسجيلات", self.output_dir)
        if folder:
            self.output_dir = folder
            self.rec_size_lbl.setText(f"مجلد الحفظ: {self.output_dir}")
            self._persist_config()

    def _restyle_rec_button(self, obj_name: str, text: str):
        self.btn_rec.setText(text)
        self.btn_rec.setObjectName(obj_name)
        self.btn_rec.style().unpolish(self.btn_rec)
        self.btn_rec.style().polish(self.btn_rec)

    def toggle_recording(self):
        if self.is_stopping:
            return
        if not self.is_recording:
            self.start_recording()
        else:
            self.stop_recording()

    def _set_rec_controls_enabled(self, enabled: bool):
        self.combo_screen.setEnabled(enabled)
        self.combo_res.setEnabled(enabled)
        self.combo_fps.setEnabled(enabled)
        self.combo_bitrate.setEnabled(enabled)
        self.chk_mic.setEnabled(enabled)
        self.combo_mic.setEnabled(enabled and self.chk_mic.isChecked())
        self.slider_vol.setEnabled(enabled and self.chk_mic.isChecked())
        self.btn_refresh_mic.setEnabled(enabled and self.chk_mic.isChecked())

    def start_recording(self):
        if not self.ffmpeg_exe:
            self.ffmpeg_exe = find_ffmpeg_exe()
        if not self.ffmpeg_exe:
            QMessageBox.critical(
                self,
                "FFmpeg غير موجود",
                "لم يتم العثور على FFmpeg اللازم للتسجيل.\nيرجى التأكد من تثبيت Gyan.FFmpeg ثم إعادة المحاولة.",
            )
            return

        os.makedirs(self.output_dir, exist_ok=True)
        timestamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        self.current_output = os.path.join(self.output_dir, f"Recording_{timestamp}.mp4")

        fps = "30" if "30" in self.combo_fps.currentText() else "60"
        m_br = re.search(r"(\d+)\s*kbps", self.combo_bitrate.currentText())
        bitrate = f"{m_br.group(1)}k" if m_br else "5000k"

        res_opt = self.combo_res.currentText()
        scale_filter = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        if "1920x1080" in res_opt:
            scale_filter = "scale=1920:1080:flags=lanczos"
        elif "1280x720" in res_opt:
            scale_filter = "scale=1280:720:flags=lanczos"
        elif "2560x1440" in res_opt:
            scale_filter = "scale=2560:1440:flags=lanczos"

        # بناء أمر ffmpeg مع دعم الشاشات المتعددة و HiDPI
        cmd = [self.ffmpeg_exe, "-y", "-f", "gdigrab", "-framerate", fps]

        scr_idx = self.combo_screen.currentIndex()
        if 0 <= scr_idx < len(self._screen_choices):
            _, target_scr = self._screen_choices[scr_idx]
            if target_scr is not None:
                geo = target_scr.geometry()
                dpr = target_scr.devicePixelRatio()
                ox = int(round(geo.x() * dpr))
                oy = int(round(geo.y() * dpr))
                pw = int(round(geo.width() * dpr))
                ph = int(round(geo.height() * dpr))
                # Ensure even dimensions for gdigrab/x264
                pw -= pw % 2
                ph -= ph % 2
                if pw > 0 and ph > 0:
                    cmd.extend(["-offset_x", str(ox), "-offset_y", str(oy), "-video_size", f"{pw}x{ph}"])

        cmd.extend(["-i", "desktop"])

        use_mic = self.chk_mic.isChecked()
        mic_dev = self.combo_mic.currentText()
        if use_mic and (not mic_dev or mic_dev.startswith("⏳") or mic_dev.startswith("لا يوجد")):
            use_mic = False

        if use_mic:
            cmd.extend(["-f", "dshow", "-i", f"audio={mic_dev}"])

        cmd.extend(["-vf", f"{scale_filter},format=yuv420p"])
        cmd.extend(["-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-b:v", bitrate, "-pix_fmt", "yuv420p"])

        if use_mic:
            vol_val = self.slider_vol.value() / 100.0
            cmd.extend(["-af", f"volume={vol_val:.2f}", "-c:a", "aac", "-b:a", "160k"])

        cmd.extend(["-movflags", "+faststart", self.current_output])

        self._rec_stderr_tail.clear()
        try:
            self.rec_process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                creationflags=REC_CREATE_FLAGS,
            )
            # Drain stderr on background thread so ffmpeg pipe never deadlocks and errors are captured
            proc_ref = self.rec_process

            def _drain_stderr():
                try:
                    if proc_ref.stderr:
                        for raw in proc_ref.stderr:
                            txt = raw.decode("utf-8", errors="ignore").strip()
                            if txt:
                                self._rec_stderr_tail.append(txt)
                except Exception:
                    pass

            threading.Thread(target=_drain_stderr, daemon=True).start()

            self.is_recording = True
            self.rec_seconds = 0
            self.time_lbl.setText("00:00:00")
            self.timer.start(1000)

            self._set_rec_controls_enabled(False)
            self._restyle_rec_button("StopBtn", "⏹️ إيقاف وحفظ التسجيل (Stop)")
            self._set_rec_status("🔴 جاري تسجيل الشاشة الآن...", "err")
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر بدء التسجيل:\n{e}")

    def _set_rec_status(self, text: str, kind: str = "muted"):
        self._rec_status_kind = kind
        self.rec_status_lbl.setText(text)
        self.rec_status_lbl.setStyleSheet(
            f"color: {self._tone(kind)}; font-weight: 700; font-size: 14px;"
        )

    def _set_compress_status(self, text: str, kind: str = "muted"):
        self._compress_status_kind = kind
        self.compress_status.setText(text)
        self.compress_status.setStyleSheet(
            f"color: {self._tone(kind)}; font-weight: 600; font-size: 12px;"
        )

    def _refresh_recording_readout(self):
        h = self.rec_seconds // 3600
        m = (self.rec_seconds % 3600) // 60
        s = self.rec_seconds % 60
        self.time_lbl.setText(f"{h:02d}:{m:02d}:{s:02d}")
        if self.current_output and os.path.exists(self.current_output):
            try:
                sz = os.path.getsize(self.current_output)
                self.rec_size_lbl.setText(
                    f"حجم التسجيل الحالي: {format_size(sz)} • {os.path.basename(self.current_output)}"
                )
            except OSError:
                pass

    def on_timer_tick(self):
        if self.rec_process and self.rec_process.poll() is not None:
            # FFmpeg exited unexpectedly!
            self.timer.stop()
            err_lines = "\n".join(list(self._rec_stderr_tail)[-6:])
            self.rec_process = None
            self.is_recording = False
            self.signals.rec_crashed.emit(err_lines or "توقف محرك التسجيل FFmpeg بشكل غير متوقع.")
            return

        self.rec_seconds += 1
        # Skip UI repaints while hidden in System Tray to save RAM/CPU
        if not self._ui_hidden:
            self._refresh_recording_readout()

    def _on_recording_crashed(self, err_msg: str):
        self._set_rec_controls_enabled(True)
        self._restyle_rec_button("RecBtn", "🔴 بدء تسجيل الشاشة فوراً")
        self._set_rec_status("❌ توقف التسجيل بسبب خطأ", "err")
        QMessageBox.critical(
            self,
            "خطأ أثناء التسجيل",
            f"توقف FFmpeg أثناء التسجيل (تأكد من اختيار مايكروفون شغال أو ألغِ خيار المايك):\n\n{err_msg[:360]}",
        )

    def stop_recording(self, silent=False):
        self.timer.stop()
        if not self.rec_process:
            self.is_recording = False
            return

        self.is_stopping = True
        self.btn_rec.setEnabled(False)
        self.btn_rec.setText("⏳ جاري إنهاء وحفظ الفيديو بأمان...")
        self._set_rec_status("⏳ جاري إغلاق ملف MP4 وحفظه...", "warn")

        proc = self.rec_process
        out_path = self.current_output
        self.rec_process = None

        def _finalize():
            ok = False
            err = ""
            try:
                if proc.poll() is None:
                    try:
                        proc.communicate(input=b"q\n", timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                        try:
                            proc.wait(timeout=4)
                        except Exception:
                            proc.kill()
                            proc.wait(timeout=2)
                ok = os.path.exists(out_path) and os.path.getsize(out_path) > 0
                if not ok:
                    err = "\n".join(list(self._rec_stderr_tail)[-5:])
            except Exception as e:
                err = str(e)
            if not silent:
                self.signals.rec_stopped.emit(out_path, ok, err)

        if silent:
            _finalize()
        else:
            threading.Thread(target=_finalize, daemon=True).start()

    def _on_recording_stopped(self, out_path: str, ok: bool, err: str):
        self.is_recording = False
        self.is_stopping = False
        self.btn_rec.setEnabled(True)
        self._set_rec_controls_enabled(True)
        self._restyle_rec_button("RecBtn", "🔴 بدء تسجيل الشاشة فوراً")

        if ok:
            sz = format_size(os.path.getsize(out_path))
            self._set_rec_status(f"✅ تم حفظ التسجيل بنجاح! ({sz})", "ok")
            self.rec_size_lbl.setText(f"آخر ملف: {os.path.basename(out_path)} ({sz})")

            reply = QMessageBox.question(
                self,
                "تم حفظ الفيديو بنجاح! 🎥",
                f"تم حفظ التسجيل ({sz}) في:\n{out_path}\n\nهل تريد فتح مجلد الفيديوهات الآن؟",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.open_output_folder()
        else:
            self._set_rec_status("❌ تعذر حفظ ملف التسجيل", "err")
            QMessageBox.warning(self, "تنبيه", f"لم يتم إنشاء ملف فيديو صالح.\n{err[:260]}")

    def pick_video_to_compress(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "اختر فيديو للضغط",
            self.output_dir,
            "Video Files (*.mp4 *.mkv *.avi *.mov *.flv *.webm)",
        )
        if file_path:
            self.selected_compress_file = file_path
            self.compress_file_path.setText(os.path.basename(file_path))
            self.compress_file_path.setToolTip(file_path)
            sz = os.path.getsize(file_path) / (1024 * 1024)
            self.compress_progress.setValue(0)
            self._set_compress_status(f"الحجم الأصلي: {sz:.1f} MB — جاهز للضغط", "muted")

    def open_compressed_folder(self):
        target = self.last_compressed_file or self.selected_compress_file
        if target:
            folder = os.path.dirname(target)
            if os.path.isdir(folder):
                try:
                    os.startfile(folder)
                except Exception:
                    pass

    def cancel_compression(self):
        if not self.is_compressing:
            return
        self.compress_cancel_event.set()
        self.cancel_compress_btn.setEnabled(False)
        self.compress_status.setText("⏹ جاري إلغاء الضغط...")
        proc = self.compress_process
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    def start_compression(self):
        if self.is_compressing:
            return
        if not self.selected_compress_file or not os.path.exists(self.selected_compress_file):
            QMessageBox.warning(self, "تنبيه", "يرجى اختيار ملف فيديو أولاً.")
            return

        if not self.ffmpeg_exe:
            self.ffmpeg_exe = find_ffmpeg_exe()
            self.ffprobe_exe = find_ffprobe_exe(self.ffmpeg_exe)
        if not self.ffmpeg_exe:
            QMessageBox.critical(self, "FFmpeg غير موجود", "لم يتم العثور على أداة FFmpeg اللازمة للضغط.")
            return

        crf_val = "24"
        if "CRF 28" in self.combo_crf.currentText():
            crf_val = "28"
        elif "CRF 20" in self.combo_crf.currentText():
            crf_val = "20"

        src_file = self.selected_compress_file
        orig_dir = os.path.dirname(src_file)
        orig_name = sanitize_filename(os.path.splitext(os.path.basename(src_file))[0])
        out_file = os.path.join(orig_dir, f"{orig_name}_Compressed_CRF{crf_val}.mp4")

        self.is_compressing = True
        self.compress_cancel_event.clear()
        self.compress_progress.setValue(0)
        self._set_compress_status("⏳ جاري تحليل الفيديو وبدء الضغط الذكي...", "accent")
        self.compress_btn.setEnabled(False)
        self.cancel_compress_btn.setEnabled(True)

        ffmpeg_exe = self.ffmpeg_exe
        ffprobe_exe = self.ffprobe_exe

        def run_c():
            duration = probe_video_duration(src_file, ffmpeg_exe, ffprobe_exe)
            cmd = [
                ffmpeg_exe, "-y",
                "-i", src_file,
                "-vcodec", "libx264",
                "-crf", crf_val,
                "-preset", "faster",
                "-pix_fmt", "yuv420p",
                "-acodec", "aac",
                "-b:a", "128k",
                "-movflags", "+faststart",
                "-progress", "pipe:1",
                "-nostats",
                out_file,
            ]
            stderr_tail = deque(maxlen=15)
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=NO_WINDOW_FLAGS,
                )
                self.compress_process = proc

                def _drain_err():
                    try:
                        if proc.stderr:
                            for ln in proc.stderr:
                                s = ln.strip()
                                if s:
                                    stderr_tail.append(s)
                    except Exception:
                        pass

                threading.Thread(target=_drain_err, daemon=True).start()

                speed_txt = ""
                if proc.stdout:
                    for raw in proc.stdout:
                        if self.compress_cancel_event.is_set():
                            break
                        line = raw.strip()
                        if line.startswith("speed="):
                            speed_txt = line.split("=", 1)[1].strip()
                        elif line.startswith("out_time_us="):
                            val = line.split("=", 1)[1].strip()
                            if val.isdigit() and duration > 0:
                                cur = int(val) / 1_000_000.0
                                pct = min(99, max(0, int((cur / duration) * 100)))
                                msg = f"⚡ جاري الضغط: {pct}%"
                                if speed_txt and speed_txt != "N/A":
                                    msg += f"  |  السرعة: {speed_txt}"
                                self.signals.compress_progress.emit(pct, msg)

                if self.compress_cancel_event.is_set():
                    try:
                        if proc.poll() is None:
                            proc.terminate()
                            proc.wait(timeout=3)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                    if os.path.exists(out_file):
                        try:
                            os.remove(out_file)
                        except OSError:
                            pass
                    self.signals.compress_cancelled.emit()
                    return

                rc = proc.wait()
                if rc == 0 and os.path.exists(out_file) and os.path.getsize(out_file) > 0:
                    orig_sz = os.path.getsize(src_file) / (1024 * 1024)
                    new_sz = os.path.getsize(out_file) / (1024 * 1024)
                    pct = ((orig_sz - new_sz) / orig_sz * 100.0) if orig_sz > 0 else 0.0
                    self.signals.compress_done.emit(out_file, orig_sz, new_sz, pct)
                else:
                    if os.path.exists(out_file):
                        try:
                            os.remove(out_file)
                        except OSError:
                            pass
                    err_txt = "\n".join(list(stderr_tail)[-5:]) or "فشل FFmpeg أثناء ضغط الفيديو."
                    self.signals.compress_failed.emit(err_txt)
            except Exception as e:
                self.signals.compress_failed.emit(str(e))
            finally:
                self.compress_process = None

        threading.Thread(target=run_c, daemon=True).start()

    def _on_compress_progress(self, pct: int, msg: str):
        self.compress_progress.setValue(pct)
        self.compress_status.setText(msg)

    def _on_compress_done(self, out_file: str, orig_sz: float, new_sz: float, pct: float):
        self.is_compressing = False
        self.last_compressed_file = out_file
        self.compress_btn.setEnabled(True)
        self.cancel_compress_btn.setEnabled(False)
        self.open_compressed_folder_btn.setEnabled(True)
        self.compress_progress.setValue(100)
        self._set_compress_status(
            f"✅ تم الضغط بنجاح! نزل الحجم من {orig_sz:.1f} MB إلى {new_sz:.1f} MB (توفير {pct:.1f}%)",
            "ok",
        )
        QMessageBox.information(
            self,
            "اكتمل الضغط!",
            f"تم تقليص حجم الفيديو بنجاح:\n\n"
            f"قبل الضغط: {orig_sz:.1f} MB\n"
            f"بعد الضغط: {new_sz:.1f} MB\n"
            f"نسبة التوفير: {pct:.1f}%\n\n"
            f"الملف الجديد: {os.path.basename(out_file)}",
        )

    def _on_compress_cancelled(self):
        self.is_compressing = False
        self.compress_btn.setEnabled(True)
        self.cancel_compress_btn.setEnabled(False)
        self.compress_progress.setValue(0)
        self._set_compress_status("⏹ تم إلغاء ضغط الفيديو.", "warn")

    def _on_compress_failed(self, err: str):
        self.is_compressing = False
        self.compress_btn.setEnabled(True)
        self.cancel_compress_btn.setEnabled(False)
        self._set_compress_status("❌ فشل ضغط الفيديو.", "err")
        QMessageBox.critical(self, "خطأ في الضغط", f"تعذر ضغط الفيديو:\n{err[:300]}")

    def closeEvent(self, event):
        if self.is_recording or self.is_compressing:
            msg = "هناك عملية تسجيل أو ضغط جارية حالياً.\nهل تريد إنهائها وحفظ التسجيل قبل الإغلاق؟"
            reply = QMessageBox.question(
                self,
                "تأكيد الإغلاق",
                msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        if self.is_recording:
            self.stop_recording(silent=True)
        if self.is_compressing:
            self.compress_cancel_event.set()
            if self.compress_process and self.compress_process.poll() is None:
                try:
                    self.compress_process.terminate()
                    self.compress_process.wait(timeout=2)
                except Exception:
                    try:
                        self.compress_process.kill()
                    except Exception:
                        pass
        self.timer.stop()
        if getattr(self, "_tray_icon", None) is not None:
            try:
                self._tray_icon.hide()
            except Exception:
                pass
        event.accept()


def main():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FrameCast.Studio.App")
        except Exception:
            pass
    app = QApplication(sys.argv)
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    window = QuickRecorderApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
