"""
SleepTimer - مؤقت إغلاق الكمبيوتر الذكي
يتيح إغلاق أو إعادة تشغيل الجهاز بعد وقت محدد، أو وضعه في وضع السكون، أو الانتظار الذكي حتى انتهاء التحميل.
"""

import sys
import os
import json
import time
import math
import ctypes
import tempfile
import subprocess
from datetime import datetime, timedelta
import psutil

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QRadioButton, QSpinBox, QMessageBox,
    QButtonGroup, QProgressBar, QCheckBox, QScrollArea, QGridLayout
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QIcon

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
import ui_theme

APP_BRAND = "SleepTimer"
ACCENT = "#8b5cf6"
ACCENT_HOVER = "#a78bfa"
ACCENT_LIP = "#5b21b6"

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CONFIG_PATH = os.path.join(_TOOLS_DIR, "auto_shutdown_config.json")
ICON_PATH = os.path.join(_TOOLS_DIR, "icons", "sleeptimer.ico")


def format_hms(total_seconds: int) -> str:
    sec = max(0, int(total_seconds))
    hrs = sec // 3600
    mins = (sec % 3600) // 60
    rem = sec % 60
    return f"{hrs:02d}:{mins:02d}:{rem:02d}"


def load_config() -> dict:
    defaults = {"minutes": 30, "action_id": 1, "smart_idle": False}
    if not os.path.exists(CONFIG_PATH):
        return defaults
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return defaults
        return {
            "minutes": max(1, min(1440, int(data.get("minutes", 30)))),
            "action_id": data.get("action_id", 1) if data.get("action_id") in (1, 2, 3) else 1,
            "smart_idle": bool(data.get("smart_idle", False)),
        }
    except Exception:
        return defaults


def save_config(cfg: dict) -> None:
    try:
        folder = os.path.dirname(CONFIG_PATH)
        fd, tmp_path = tempfile.mkstemp(prefix=".as_cfg_", suffix=".tmp", dir=folder)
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


class PowerCommandWorker(QThread):
    """Runs Windows power/shutdown commands off the GUI thread with CREATE_NO_WINDOW."""
    done = pyqtSignal(str, bool, str)  # op_name, ok, detail

    def __init__(self, op_name: str, seconds: int = 0):
        super().__init__()
        self.op_name = op_name
        self.seconds = max(0, int(seconds))

    def run(self):
        try:
            if self.op_name in ("shutdown", "restart"):
                # Clear any pre-existing scheduled shutdown so error 1190 never blocks scheduling
                subprocess.run(
                    ["shutdown", "/a"],
                    capture_output=True,
                    text=True,
                    timeout=6,
                    creationflags=NO_WINDOW,
                )
                flag = "/s" if self.op_name == "shutdown" else "/r"
                res = subprocess.run(
                    ["shutdown", flag, "/t", str(self.seconds)],
                    capture_output=True,
                    text=True,
                    timeout=8,
                    creationflags=NO_WINDOW,
                )
                if res.returncode == 0:
                    self.done.emit(self.op_name, True, "")
                else:
                    err = (res.stderr or res.stdout or f"Exit code {res.returncode}").strip()
                    self.done.emit(self.op_name, False, err)

            elif self.op_name == "cancel":
                res = subprocess.run(
                    ["shutdown", "/a"],
                    capture_output=True,
                    text=True,
                    timeout=6,
                    creationflags=NO_WINDOW,
                )
                # Exit code 1116 means "no shutdown in progress" — still a clean cancel for Sleep/Smart mode
                ok = res.returncode in (0, 1116)
                err = "" if ok else (res.stderr or res.stdout or f"Exit code {res.returncode}").strip()
                self.done.emit(self.op_name, ok, err)

            elif self.op_name == "sleep":
                # Native Win32 SetSuspendState(Hibernate=False, Force=False, DisableWakeEvent=False)
                # Avoids accidentally triggering Hibernate like rundll32 sometimes does.
                try:
                    ok = bool(ctypes.windll.powrprof.SetSuspendState(False, False, False))
                    if ok:
                        self.done.emit("sleep", True, "")
                        return
                except Exception:
                    pass
                res = subprocess.run(
                    ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    creationflags=NO_WINDOW,
                )
                self.done.emit("sleep", res.returncode == 0, (res.stderr or "").strip())
        except Exception as e:
            self.done.emit(self.op_name, False, str(e))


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
            "accent_txt": "#6D28D9",
            "amber_txt": "#B45309",
            "red_txt": "#B91C1C",
            "green_txt": "#047857",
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
        "accent_txt": "#A78BFA",
        "amber_txt": "#FBBF24",
        "red_txt": "#F87171",
        "green_txt": "#34D399",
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
    border-radius: 15px;
}}
QLabel#FieldLabel {{
    color: {t['text']};
    font-size: 13px;
    font-weight: 700;
}}
QLabel#NetSpeedLbl {{
    font-family: Consolas;
    font-size: 12px;
    font-weight: 800;
    color: {t['accent_txt']};
}}
QRadioButton {{
    font-size: 13px;
    font-weight: 700;
    spacing: 6px;
}}
QPushButton#PresetBtn {{
    padding: 7px 8px;
    font-weight: 700;
    font-size: 12px;
}}
QPushButton#StartBtn {{
    padding: 13px 18px;
    font-size: 15px;
    font-weight: 900;
    border-radius: 11px;
}}
QPushButton#DangerBtn {{
    padding: 13px 18px;
    font-size: 15px;
    font-weight: 900;
    border-radius: 11px;
}}
"""
    return base + "\n" + extra


class AutoShutdownApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — مؤقت إغلاق الكمبيوتر الذكي")
        self.resize(590, 670)
        self.setMinimumSize(420, 440)

        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        self._cfg = load_config()
        self._theme_mode = ui_theme.get_saved_theme()
        self._is_hidden_to_tray = False
        self._status_tone = "muted"
        self._count_tone = "accent"
        self.total_seconds = self._cfg["minutes"] * 60
        self.remaining_seconds = self.total_seconds
        self.is_running = False
        self._end_monotonic = None
        self._os_scheduled = False
        self._waiting_for_download = False
        self._idle_streak_secs = 0
        self._last_net_bytes = None
        self._last_net_ts = None
        self._active_workers = set()
        self._preset_buttons = []

        self.init_ui()
        self._apply_theme(self._theme_mode)
        self._apply_loaded_config()

        self.net_timer = QTimer(self)
        self.net_timer.setInterval(1000)
        self.net_timer.timeout.connect(self._poll_network)
        self.net_timer.start()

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
        ht = QLabel(f"🌙 {APP_BRAND}")
        ht.setObjectName("HeaderTitle")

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
        top_row.addStretch()
        top_row.addWidget(self._hide_btn)
        top_row.addWidget(self._theme_widget)
        hl.addLayout(top_row)

        hd = QLabel("مؤقت ذكي لإغلاق الكمبيوتر أو إعادة التشغيل أو وضع السكون عند النوم أو انتهاء التحميل")
        hd.setObjectName("HeaderDesc")
        hd.setWordWrap(True)
        hl.addWidget(hd)
        outer.addWidget(header)

        # Scrollable content area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(0, 2, 4, 4)
        layout.setSpacing(12)

        # Action Type Card
        act_card = QFrame()
        act_card.setObjectName("Card")
        al = QVBoxLayout(act_card)
        al.setContentsMargins(14, 12, 14, 12)
        al.setSpacing(8)

        act_grid = QGridLayout()
        act_grid.setSpacing(10)
        self.act_group = QButtonGroup(self)
        self.rb_shutdown = QRadioButton("إيقاف التشغيل (Shutdown)")
        self.rb_restart = QRadioButton("إعادة التشغيل (Restart)")
        self.rb_sleep = QRadioButton("وضع السكون (Sleep)")
        self.rb_shutdown.setChecked(True)

        self.act_group.addButton(self.rb_shutdown, 1)
        self.act_group.addButton(self.rb_restart, 2)
        self.act_group.addButton(self.rb_sleep, 3)
        self.act_group.idToggled.connect(self._on_settings_changed)

        act_grid.addWidget(self.rb_shutdown, 0, 0)
        act_grid.addWidget(self.rb_restart, 0, 1)
        act_grid.addWidget(self.rb_sleep, 1, 0, 1, 2)
        al.addLayout(act_grid)
        layout.addWidget(act_card)

        # Timer & Presets Card
        t_card = QFrame()
        t_card.setObjectName("Card")
        tl = QVBoxLayout(t_card)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(10)

        t_lbl = QLabel("اختر المدة المحددة:")
        t_lbl.setObjectName("FieldLabel")
        tl.addWidget(t_lbl)

        presets_grid = QGridLayout()
        presets_grid.setSpacing(7)
        for idx, m in enumerate([15, 30, 45, 60, 90, 120]):
            btn = QPushButton(f"{m} دقيقة")
            btn.setObjectName("PresetBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, mins=m: self.spin.setValue(mins))
            presets_grid.addWidget(btn, idx // 3, idx % 3)
            self._preset_buttons.append(btn)
        tl.addLayout(presets_grid)

        custom_row = QHBoxLayout()
        c_lbl = QLabel("أو حدد بالدقائق:")
        c_lbl.setObjectName("FieldLabel")
        self.spin = QSpinBox()
        self.spin.setRange(1, 1440)
        self.spin.setValue(30)
        self.spin.setSuffix(" دقيقة")
        self.spin.valueChanged.connect(self._on_minutes_changed)
        custom_row.addWidget(c_lbl)
        custom_row.addWidget(self.spin, 1)
        tl.addLayout(custom_row)

        # Optional Smart Download-Finish Guard
        smart_row = QHBoxLayout()
        smart_row.setSpacing(8)
        self.smart_chk = QCheckBox("🌐 انتظر انتهاء التحميل قبل التنفيذ (سرعة الشبكة > 50 KB/s)")
        self.smart_chk.setToolTip("عند انتهاء المؤقت، ينتظر حتى تستقر سرعة التنزيل أقل من 50 KB/s لمدة 30 ثانية")
        self.smart_chk.toggled.connect(self._on_settings_changed)
        self.net_speed_lbl = QLabel("↓ 0 KB/s")
        self.net_speed_lbl.setObjectName("NetSpeedLbl")
        smart_row.addWidget(self.smart_chk, 1)
        smart_row.addWidget(self.net_speed_lbl)
        tl.addLayout(smart_row)

        layout.addWidget(t_card)

        # Countdown Display Card
        disp_card = QFrame()
        disp_card.setObjectName("DisplayCard")
        dl = QVBoxLayout(disp_card)
        dl.setContentsMargins(16, 16, 16, 16)
        dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dl.setSpacing(10)

        self.count_lbl = QLabel("00:30:00")
        self.count_lbl.setFont(QFont("Consolas", 40, QFont.Weight.Bold))
        self.count_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dl.addWidget(self.count_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        dl.addWidget(self.progress_bar)

        self.status_lbl = QLabel("جاهز للبدء • اختر الإجراء والمدة ثم اضغط بدء المؤقت")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setWordWrap(True)
        dl.addWidget(self.status_lbl)
        layout.addWidget(disp_card)

        # Control Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.start_btn = QPushButton("▶ بدء المؤقت")
        self.start_btn.setObjectName("StartBtn")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.start_timer)

        self.cancel_btn = QPushButton("⏹ إلغاء الإغلاق")
        self.cancel_btn.setObjectName("DangerBtn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_timer)
        self.cancel_btn.setEnabled(False)

        btn_row.addWidget(self.start_btn, 1)
        btn_row.addWidget(self.cancel_btn, 1)
        layout.addLayout(btn_row)

        layout.addStretch()
        scroll.setWidget(scroll_content)
        outer.addWidget(scroll, 1)

        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.tick)

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        if hasattr(self, "_sync_theme_btns"):
            self._sync_theme_btns(self._theme_mode)
        self._refresh_dynamic_colors()

    def _refresh_dynamic_colors(self):
        t = _theme_tokens(self._theme_mode)
        tone_map = {
            "accent": t["accent_txt"],
            "amber": t["amber_txt"],
            "red": t["red_txt"],
            "green": t["green_txt"],
            "muted": t["sub"],
        }
        self.count_lbl.setStyleSheet(f"color: {tone_map.get(self._count_tone, t['accent_txt'])};")
        self.status_lbl.setStyleSheet(
            f"color: {tone_map.get(self._status_tone, t['sub'])}; font-size: 12px; font-weight: 700;"
        )

    def _set_count_tone(self, tone: str):
        self._count_tone = tone
        self._refresh_dynamic_colors()

    def _set_status(self, text: str, tone: str = "muted"):
        self._status_tone = tone
        self.status_lbl.setText(text)
        self._refresh_dynamic_colors()

    def _on_tray_hide(self):
        self._is_hidden_to_tray = True
        if not (self.is_running and self.smart_chk.isChecked()):
            self.net_timer.stop()

    def _on_tray_show(self):
        self._is_hidden_to_tray = False
        if not self.net_timer.isActive():
            self.net_timer.start()
        self.update_display()
        if self.total_seconds > 0 and self.is_running:
            elapsed_frac = min(1.0, max(0.0, 1.0 - (self.remaining_seconds / self.total_seconds)))
            self.progress_bar.setValue(int(elapsed_frac * 1000))
        self._refresh_dynamic_colors()

    def _force_quit(self):
        self._force_quit_from_tray = True
        self.close()
        QApplication.quit()

    def _apply_loaded_config(self):
        self.spin.blockSignals(True)
        self.smart_chk.blockSignals(True)
        self.spin.setValue(self._cfg["minutes"])
        btn = self.act_group.button(self._cfg["action_id"])
        if btn is not None:
            btn.setChecked(True)
        self.smart_chk.setChecked(self._cfg["smart_idle"])
        self.spin.blockSignals(False)
        self.smart_chk.blockSignals(False)

        self.total_seconds = self.spin.value() * 60
        self.remaining_seconds = self.total_seconds
        self.update_display()

    def _persist_settings(self):
        save_config({
            "minutes": self.spin.value(),
            "action_id": self.act_group.checkedId(),
            "smart_idle": self.smart_chk.isChecked(),
        })

    def _on_settings_changed(self, *_args):
        self._persist_settings()

    def _on_minutes_changed(self, mins: int):
        if not self.is_running:
            self.total_seconds = mins * 60
            self.remaining_seconds = self.total_seconds
            self.update_display()
            target_str = (datetime.now() + timedelta(minutes=mins)).strftime("%I:%M %p")
            self._set_status(f"الوقت المحدد: {mins} دقيقة (التنفيذ المتوقع: {target_str})", "muted")
        self._persist_settings()

    def _set_controls_locked(self, locked: bool):
        self.start_btn.setEnabled(not locked)
        self.cancel_btn.setEnabled(locked)
        self.spin.setEnabled(not locked)
        self.rb_shutdown.setEnabled(not locked)
        self.rb_restart.setEnabled(not locked)
        self.rb_sleep.setEnabled(not locked)
        self.smart_chk.setEnabled(not locked)
        for btn in self._preset_buttons:
            btn.setEnabled(not locked)

    def _run_power_worker(self, op_name: str, seconds: int = 0):
        worker = PowerCommandWorker(op_name, seconds)
        self._active_workers.add(worker)
        worker.done.connect(self._on_power_command_done)
        worker.finished.connect(lambda w=worker: self._active_workers.discard(w))
        worker.start()

    def _on_power_command_done(self, op_name: str, ok: bool, detail: str):
        if op_name in ("shutdown", "restart") and not ok:
            self._set_status(f"⚠️ تعذر جدولة أمر ويندوز: {detail}", "red")
        elif op_name == "sleep" and not ok:
            self._set_status(f"⚠️ تعذر الدخول في وضع السكون: {detail}", "red")
            self._reset_ui_idle()
        elif op_name == "cancel":
            if ok:
                self._set_status("✓ تم إلغاء مؤقت الإغلاق بنجاح.", "green")
                QMessageBox.information(self, "تم الإلغاء", "تم إلغاء مؤقت الإغلاق بنجاح!")
            else:
                QMessageBox.warning(self, "تنبيه", f"تم إيقاف المؤقت داخل التطبيق، لكن ويندوز أرجع:\n{detail}")

    def _action_label(self) -> str:
        if self.rb_shutdown.isChecked():
            return "إيقاف التشغيل"
        if self.rb_restart.isChecked():
            return "إعادة التشغيل"
        return "وضع السكون"

    def start_timer(self):
        mins = self.spin.value()
        self.total_seconds = mins * 60
        self.remaining_seconds = self.total_seconds
        self._end_monotonic = time.monotonic() + self.total_seconds
        self.is_running = True
        self._waiting_for_download = False
        self._idle_streak_secs = 0
        self._os_scheduled = False

        self._set_controls_locked(True)
        self.progress_bar.setValue(0)
        self._set_count_tone("amber")
        target_str = (datetime.now() + timedelta(seconds=self.total_seconds)).strftime("%I:%M:%S %p")
        self._set_status(f"⏳ جاري العد لـ {self._action_label()} الساعة {target_str}", "amber")

        self.update_display()
        self.timer.start()

        # Schedule native Windows shutdown immediately ONLY when smart-idle guard is NOT enabled
        # (ensuring execution even if window is closed accidentally).
        if not self.smart_chk.isChecked():
            if self.rb_shutdown.isChecked():
                self._os_scheduled = True
                self._run_power_worker("shutdown", self.remaining_seconds)
            elif self.rb_restart.isChecked():
                self._os_scheduled = True
                self._run_power_worker("restart", self.remaining_seconds)

    def _poll_network(self):
        try:
            io = psutil.net_io_counters()
            now = time.monotonic()
            if io is None:
                return
            if self._last_net_bytes is not None and self._last_net_ts is not None:
                dt = max(0.2, now - self._last_net_ts)
                kbps = max(0.0, (io.bytes_recv - self._last_net_bytes) / 1024.0 / dt)
                if not self._is_hidden_to_tray:
                    if kbps >= 1024:
                        self.net_speed_lbl.setText(f"↓ {kbps / 1024.0:.2f} MB/s")
                    else:
                        self.net_speed_lbl.setText(f"↓ {kbps:.0f} KB/s")

                if self.is_running and self._waiting_for_download:
                    if kbps < 50.0:
                        self._idle_streak_secs += 1
                        rem_wait = max(0, 30 - self._idle_streak_secs)
                        if not self._is_hidden_to_tray:
                            self.status_lbl.setText(
                                f"🌐 انتهى التحميل تقريباً — جاري التأكد ({rem_wait} ثانية متبقية)..."
                            )
                        if self._idle_streak_secs >= 30:
                            self._waiting_for_download = False
                            self.timer.stop()
                            self.execute_action()
                    else:
                        self._idle_streak_secs = 0
                        if not self._is_hidden_to_tray:
                            self.status_lbl.setText(
                                f"⬇️ انتهى المؤقت — بانتظار انتهاء التحميل ({kbps:.0f} KB/s)..."
                            )
            self._last_net_bytes = io.bytes_recv
            self._last_net_ts = now
        except Exception:
            pass

    def tick(self):
        if not self.is_running or self._end_monotonic is None:
            return
        if self._waiting_for_download:
            return

        rem = max(0, math.ceil(self._end_monotonic - time.monotonic()))
        if rem != self.remaining_seconds:
            self.remaining_seconds = rem
            if not self._is_hidden_to_tray:
                self.update_display()

        if self.total_seconds > 0 and not self._is_hidden_to_tray:
            elapsed_frac = min(1.0, max(0.0, 1.0 - (self.remaining_seconds / self.total_seconds)))
            self.progress_bar.setValue(int(elapsed_frac * 1000))

        if self.remaining_seconds <= 0:
            if self.smart_chk.isChecked():
                self._waiting_for_download = True
                self._idle_streak_secs = 0
                self.count_lbl.setText("00:00:00")
                self._set_count_tone("accent")
                self._set_status("⬇️ انتهى المؤقت — جاري مراقبة سرعة التحميل قبل التنفيذ...", "accent")
            else:
                self.timer.stop()
                self.execute_action()

    def update_display(self):
        self.count_lbl.setText(format_hms(self.remaining_seconds))

    def _reset_ui_idle(self):
        self.timer.stop()
        self.is_running = False
        self._waiting_for_download = False
        self._end_monotonic = None
        self._os_scheduled = False
        self._set_controls_locked(False)
        self.total_seconds = self.spin.value() * 60
        self.remaining_seconds = self.total_seconds
        self.progress_bar.setValue(0)
        self._set_count_tone("accent")
        self.update_display()

    def cancel_timer(self):
        self._reset_ui_idle()
        self._run_power_worker("cancel")

    def execute_action(self):
        self.is_running = False
        if self.rb_sleep.isChecked():
            self.status_lbl.setText("💤 جاري وضع الجهاز في وضع السكون...")
            self._run_power_worker("sleep")
            self._reset_ui_idle()
        elif not self._os_scheduled:
            # Smart-idle mode finished — execute OS shutdown/restart immediately (5s grace)
            op = "shutdown" if self.rb_shutdown.isChecked() else "restart"
            self.status_lbl.setText(f"⚡ جاري تنفيذ {self._action_label()} خلال 5 ثوانٍ...")
            self._run_power_worker(op, 5)
            self._set_controls_locked(False)

    def closeEvent(self, event):
        force = getattr(self, "_force_quit_from_tray", False)
        if not force and self.is_running and (self.rb_sleep.isChecked() or self.smart_chk.isChecked()):
            reply = QMessageBox.question(
                self,
                "مؤقت نشط",
                "المؤقت لا زال يعمل (وضع السكون أو مراقبة التحميل يتطلب بقاء النافذة مفتوحة).\nهل تريد الإغلاق وإلغاء المؤقت؟",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.timer.stop()
        self.net_timer.stop()
        for w in list(self._active_workers):
            w.wait(1000)
        tray = getattr(self, "_studio_tray_icon", None)
        if tray is not None:
            tray.hide()
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemKhaled.SleepTimer.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    window = AutoShutdownApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
