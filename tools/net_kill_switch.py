"""
NetCut - قاطع الإنترنت الفوري وحماية الطوارئ
يتيح قطع الاتصال بالإنترنت فورياً بنقرة واحدة وإعادة تفعيله عند الحاجة.
"""

import sys
import os
import json
import ctypes
import tempfile
import subprocess
import psutil

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QMessageBox, QScrollArea
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QKeySequence, QShortcut

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
import ui_theme

APP_BRAND = "NetCut"
ACCENT = "#ef4444"
ACCENT_HOVER = "#f87171"
ACCENT_LIP = "#991b1b"

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STATE_PATH = os.path.join(_TOOLS_DIR, "net_kill_state.json")
ICON_PATH = os.path.join(_TOOLS_DIR, "icons", "netcut.ico")

_IGNORED_IFACES = (
    "loopback",
    "teredo",
    "isatap",
    "6to4",
    "pseudo-interface",
)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _is_real_interface(name: str) -> bool:
    low = name.lower()
    return not any(tok in low for tok in _IGNORED_IFACES)


def get_active_interfaces() -> list[str]:
    try:
        stats = psutil.net_if_stats()
    except Exception:
        return []
    active = []
    for iface, stat in stats.items():
        if _is_real_interface(iface) and stat.isup:
            active.append(iface)
    return active


def get_all_known_interfaces() -> list[str]:
    """Discover all real network adapters via psutil + netsh (including currently disabled ones)."""
    found = []
    try:
        for iface in psutil.net_if_stats().keys():
            if _is_real_interface(iface) and iface not in found:
                found.append(iface)
    except Exception:
        pass

    try:
        res = subprocess.run(
            ["netsh", "interface", "show", "interface"],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=NO_WINDOW,
        )
        for line in (res.stdout or "").splitlines():
            parts = line.strip().split()
            # Format: AdminState  State  Type  Interface Name (may contain spaces)
            if len(parts) >= 4 and parts[0].lower() in ("enabled", "disabled"):
                iface_name = " ".join(parts[3:]).strip()
                if iface_name and _is_real_interface(iface_name) and iface_name not in found:
                    found.append(iface_name)
    except Exception:
        pass

    return found


def load_killed_adapters() -> list[str]:
    if not os.path.exists(STATE_PATH):
        return []
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("killed_adapters"), list):
            return [str(x) for x in data["killed_adapters"] if isinstance(x, str) and x.strip()]
    except Exception:
        pass
    return []


def save_killed_adapters(adapters: list[str]) -> None:
    try:
        folder = os.path.dirname(STATE_PATH)
        fd, tmp_path = tempfile.mkstemp(prefix=".nks_state_", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"killed_adapters": adapters}, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, STATE_PATH)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    except Exception:
        pass


def set_adapter_state(adapter_name: str, enable: bool) -> tuple[bool, str]:
    state_str = "ENABLED" if enable else "DISABLED"
    try:
        result = subprocess.run(
            ["netsh", "interface", "set", "interface", f"name={adapter_name}", f"admin={state_str}"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=NO_WINDOW,
        )
        if result.returncode == 0:
            return True, ""
        err = (result.stderr or result.stdout or f"Exit code {result.returncode}").strip()
        return False, err
    except Exception as e:
        return False, str(e)


class ToggleNetworkWorker(QThread):
    """Performs adapter disable/enable off the GUI thread."""
    finished_toggle = pyqtSignal(bool, list, list)  # enable_target, succeeded, errors

    def __init__(self, enable: bool, adapters: list[str]):
        super().__init__()
        self.enable = enable
        self.adapters = list(adapters)

    def run(self):
        targets = list(self.adapters)
        if self.enable:
            # Restore saved killed adapters first, plus any disabled interfaces visible to netsh
            saved = load_killed_adapters()
            for ad in saved:
                if ad not in targets:
                    targets.append(ad)
            if not targets:
                targets = get_all_known_interfaces()
        else:
            if not targets:
                targets = get_active_interfaces() or get_all_known_interfaces()

        # Fallback if system reports nothing at all
        if not targets:
            targets = ["Ethernet", "Wi-Fi"]

        succeeded = []
        errors = []
        for ad in targets:
            ok, err = set_adapter_state(ad, self.enable)
            if ok:
                succeeded.append(ad)
            else:
                errors.append(f"{ad}: {err}")

        if not self.enable and succeeded:
            save_killed_adapters(succeeded)
        elif self.enable and succeeded:
            save_killed_adapters([])

        self.finished_toggle.emit(self.enable, succeeded, errors)


def _theme_tokens(mode: str) -> dict:
    if str(mode).lower() == "light":
        return {
            "hdr_top": "#FCFBF8",
            "hdr_bot": "#EFEAE1",
            "hdr_border_top": "#FFFFFF",
            "hdr_border_side": "#DCD6CB",
            "hdr_border_bot": "#C4BDB0",
            "text": "#1C1B19",
            "sub": "#5C574F",
            "online_bg_top": "#F4FBF8",
            "online_bg_bot": "#E6F6EE",
            "online_border": "#059669",
            "online_txt": "#047857",
            "cut_bg_top": "#FEF5F5",
            "cut_bg_bot": "#FBE5E5",
            "cut_border": "#DC2626",
            "cut_txt": "#B91C1C",
            "busy_bg_top": "#FEFBF2",
            "busy_bg_bot": "#F9EFD6",
            "busy_border": "#D97706",
            "busy_txt": "#92400E",
            "amber_bg": "rgba(217, 119, 6, 0.14)",
            "amber_border": "#D97706",
            "amber_txt": "#92400E",
            "green_top": "#10B981",
            "green_bot": "#059669",
            "green_lip": "#065F46",
        }
    return {
        "hdr_top": "#27272F",
        "hdr_bot": "#1C1C22",
        "hdr_border_top": "#444450",
        "hdr_border_side": "#30303A",
        "hdr_border_bot": "#09090B",
        "text": "#F2F2F5",
        "sub": "#A1A1AA",
        "online_bg_top": "#1A2421",
        "online_bg_bot": "#141B19",
        "online_border": "#10B981",
        "online_txt": "#34D399",
        "cut_bg_top": "#26181A",
        "cut_bg_bot": "#1B1214",
        "cut_border": "#EF4444",
        "cut_txt": "#F87171",
        "busy_bg_top": "#262116",
        "busy_bg_bot": "#1C1810",
        "busy_border": "#F59E0B",
        "busy_txt": "#FBBF24",
        "amber_bg": "rgba(245, 158, 11, 0.14)",
        "amber_border": "#F59E0B",
        "amber_txt": "#FBBF24",
        "green_top": "#10B981",
        "green_bot": "#059669",
        "green_lip": "#065F46",
    }


def _build_stylesheet(mode: str) -> str:
    t = _theme_tokens(mode)
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=ACCENT, accent_hover=ACCENT_HOVER, accent_lip=ACCENT_LIP
    )
    extra = f"""
QFrame#HeaderCard {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['hdr_top']}, stop:1 {t['hdr_bot']});
    border-top: 1px solid {t['hdr_border_top']};
    border-left: 4px solid {ACCENT};
    border-right: 1px solid {t['hdr_border_side']};
    border-bottom: 3px solid {t['hdr_border_bot']};
    border-radius: 14px;
}}
QLabel#TitleLbl {{
    color: {t['text']};
    font-size: 20px;
    font-weight: 900;
}}
QLabel#SubtitleLbl {{
    color: {t['sub']};
    font-size: 12px;
}}
QFrame#StatusFrameOnline {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['online_bg_top']}, stop:1 {t['online_bg_bot']});
    border: 2px solid {t['online_border']};
    border-bottom: 4px solid {t['online_border']};
    border-radius: 16px;
}}
QFrame#StatusFrameCut {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['cut_bg_top']}, stop:1 {t['cut_bg_bot']});
    border: 2px solid {t['cut_border']};
    border-bottom: 4px solid {t['cut_border']};
    border-radius: 16px;
}}
QFrame#StatusFrameBusy {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['busy_bg_top']}, stop:1 {t['busy_bg_bot']});
    border: 2px solid {t['busy_border']};
    border-bottom: 4px solid {t['busy_border']};
    border-radius: 16px;
}}
QLabel#StateDescLbl {{
    color: {t['sub']};
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#KillBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f87171, stop:1 #dc2626);
    color: #FFFFFF;
    border-top: 1px solid #fca5a5;
    border-left: 1px solid #dc2626;
    border-right: 1px solid #dc2626;
    border-bottom: 4px solid #991b1b;
    border-radius: 12px;
    font-size: 16px;
    font-weight: 900;
    padding: 14px;
}}
QPushButton#KillBtn:pressed {{
    padding-top: 16px;
    padding-bottom: 12px;
    border-bottom: 1px solid #991b1b;
}}
QPushButton#RestoreBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 {t['green_bot']});
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid {t['green_bot']};
    border-right: 1px solid {t['green_bot']};
    border-bottom: 4px solid {t['green_lip']};
    border-radius: 12px;
    font-size: 16px;
    font-weight: 900;
    padding: 14px;
}}
QPushButton#RestoreBtn:pressed {{
    padding-top: 16px;
    padding-bottom: 12px;
    border-bottom: 1px solid {t['green_lip']};
}}
QFrame#AdminBanner {{
    background-color: {t['amber_bg']};
    border: 1px solid {t['amber_border']};
    border-bottom: 3px solid {t['amber_border']};
    border-radius: 10px;
}}
QLabel#AdminNote {{
    color: {t['amber_txt']};
    font-size: 12px;
    font-weight: 700;
}}
QLabel#OkBadge {{
    color: {t['sub']};
    font-size: 11px;
    font-weight: 700;
}}
QPushButton#ElevateBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fbbf24, stop:1 #f59e0b);
    color: #1C1B19;
    border-top: 1px solid #fde68a;
    border-left: 1px solid #f59e0b;
    border-right: 1px solid #f59e0b;
    border-bottom: 3px solid #92400e;
    border-radius: 8px;
    padding: 6px 12px;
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


class NetKillApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — قاطع الإنترنت الفوري")
        self.resize(540, 520)
        self.setMinimumSize(390, 390)

        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        self._theme_mode = ui_theme.get_saved_theme()
        self._state_tone = "online"
        self.is_cut = False
        self._busy = False
        self._active_workers = set()

        self._init_ui()
        self._apply_theme(self._theme_mode)

        # Quick keyboard shortcut Ctrl+K
        self._shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self._shortcut.activated.connect(self.toggle_kill)

        self.check_status()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_status)
        self.timer.start(3000)

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)

        # Header
        header = QFrame()
        header.setObjectName("HeaderCard")
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(14, 11, 14, 11)
        h_layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        t_lbl = QLabel(f"🛑 {APP_BRAND}")
        t_lbl.setObjectName("TitleLbl")

        self._theme_widget, self._sync_theme_btns = ui_theme.make_theme_switcher(
            on_change=self._apply_theme, initial_mode=self._theme_mode
        )
        top_row.addWidget(t_lbl)
        top_row.addStretch()
        top_row.addWidget(self._theme_widget)
        h_layout.addLayout(top_row)

        sub_row = QHBoxLayout()
        sub_lbl = QLabel("قطع اتصال الشبكة فورياً بنقرة واحدة (أو Ctrl+K) لحماية الخصوصية والأمان")
        sub_lbl.setObjectName("SubtitleLbl")
        sub_lbl.setWordWrap(True)
        refresh_btn = QPushButton("🔄 فحص الحالة")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(self.check_status)
        sub_row.addWidget(sub_lbl, 1)
        sub_row.addWidget(refresh_btn)
        h_layout.addLayout(sub_row)
        outer.addWidget(header)

        # Scrollable main body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(0, 2, 4, 2)
        layout.setSpacing(12)

        # Status Card
        self.status_frame = QFrame()
        self.status_frame.setObjectName("StatusFrameOnline")
        sf_layout = QVBoxLayout(self.status_frame)
        sf_layout.setContentsMargins(18, 22, 18, 22)
        sf_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sf_layout.setSpacing(10)

        self.icon_lbl = QLabel("🌐")
        self.icon_lbl.setFont(QFont("Segoe UI Emoji", 46))
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sf_layout.addWidget(self.icon_lbl)

        self.state_title = QLabel("الإنترنت متصل حالياً")
        self.state_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_title.setWordWrap(True)
        sf_layout.addWidget(self.state_title)

        self.state_desc = QLabel("الشبكة تعمل بشكل طبيعي وبكامل السرعة")
        self.state_desc.setObjectName("StateDescLbl")
        self.state_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_desc.setWordWrap(True)
        sf_layout.addWidget(self.state_desc)

        layout.addWidget(self.status_frame, 1)

        # Big Action Button
        self.action_btn = QPushButton("🚨 قطع الإنترنت فوراً (Kill Internet)")
        self.action_btn.setObjectName("KillBtn")
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.clicked.connect(self.toggle_kill)
        layout.addWidget(self.action_btn)

        # Admin Banner
        if not is_admin():
            admin_bar = QFrame()
            admin_bar.setObjectName("AdminBanner")
            ab_l = QHBoxLayout(admin_bar)
            ab_l.setContentsMargins(10, 7, 10, 7)
            admin_note = QLabel("⚠️ يتطلب التبديل تشغيل البرنامج كمسؤول (Administrator)")
            admin_note.setObjectName("AdminNote")
            admin_note.setWordWrap(True)
            elev_btn = QPushButton("🛡️ تشغيل كمسؤول")
            elev_btn.setObjectName("ElevateBtn")
            elev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            elev_btn.clicked.connect(self.request_elevation)
            ab_l.addWidget(admin_note, 1)
            ab_l.addWidget(elev_btn)
            layout.addWidget(admin_bar)
        else:
            ok_badge = QLabel("🛡️ وضع المسؤول مفعل • جاهز للقطع والاستعادة الفورية")
            ok_badge.setObjectName("OkBadge")
            ok_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ok_badge.setWordWrap(True)
            layout.addWidget(ok_badge)

        scroll.setWidget(scroll_content)
        outer.addWidget(scroll, 1)

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        if hasattr(self, "_sync_theme_btns"):
            self._sync_theme_btns(self._theme_mode)
        self._refresh_state_title_color()
        _repolish(self.status_frame)
        _repolish(self.action_btn)

    def _refresh_state_title_color(self):
        t = _theme_tokens(self._theme_mode)
        color_map = {
            "online": t["online_txt"],
            "cut": t["cut_txt"],
            "busy": t["busy_txt"],
        }
        col = color_map.get(self._state_tone, t["online_txt"])
        self.state_title.setStyleSheet(f"font-size: 19px; font-weight: 900; color: {col};")

    def check_status(self):
        if self._busy:
            return
        active = get_active_interfaces()
        if not active:
            self.is_cut = True
            self._state_tone = "cut"
            self.icon_lbl.setText("⛔")
            self.state_title.setText("الإنترنت مقطوع تماماً")
            self._refresh_state_title_color()
            saved = load_killed_adapters()
            if saved:
                self.state_desc.setText(f"تم تعطيل الكروت: {', '.join(saved)}\nالجهاز معزول تماماً عن الإنترنت.")
            else:
                self.state_desc.setText("لا توجد كروت شبكة نشطة حالياً. الجهاز معزول عن الإنترنت.")
            self.status_frame.setObjectName("StatusFrameCut")
            _repolish(self.status_frame)
            self.action_btn.setText("✅ إعادة توصيل الإنترنت (Restore)")
            self.action_btn.setObjectName("RestoreBtn")
            _repolish(self.action_btn)
        else:
            self.is_cut = False
            self._state_tone = "online"
            self.icon_lbl.setText("🌐")
            self.state_title.setText("الإنترنت متصل حالياً")
            self._refresh_state_title_color()
            self.state_desc.setText(f"الكروت النشطة: {', '.join(active)}")
            self.status_frame.setObjectName("StatusFrameOnline")
            _repolish(self.status_frame)
            self.action_btn.setText("🚨 قطع الإنترنت فوراً (Kill Internet)")
            self.action_btn.setObjectName("KillBtn")
            _repolish(self.action_btn)

    def request_elevation(self) -> bool:
        params = f'"{os.path.abspath(__file__)}"'
        try:
            ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر طلب صلاحيات المسؤول:\n{e}")
            return False
        if ret > 32:
            QApplication.quit()
            return True
        self.state_desc.setText("⚠️ تم إلغاء طلب صلاحيات المسؤول (UAC).")
        return False

    def toggle_kill(self):
        if self._busy:
            return
        if not is_admin():
            self.request_elevation()
            return

        target_enable = self.is_cut  # True -> restore, False -> kill
        adapters = load_killed_adapters() if target_enable else get_active_interfaces()

        self._busy = True
        self._state_tone = "busy"
        self.action_btn.setEnabled(False)
        self.status_frame.setObjectName("StatusFrameBusy")
        _repolish(self.status_frame)
        self.icon_lbl.setText("⏳")
        if target_enable:
            self.state_title.setText("جاري إعادة توصيل الإنترنت...")
            self.state_desc.setText("يتم الآن تفعيل كروت الشبكة...")
        else:
            self.state_title.setText("جاري قطع الإنترنت فوراً...")
            self.state_desc.setText("يتم الآن تعطيل جميع كروت الشبكة النشطة...")
        self._refresh_state_title_color()

        worker = ToggleNetworkWorker(target_enable, adapters)
        self._active_workers.add(worker)
        worker.finished_toggle.connect(self._on_toggle_finished)
        worker.finished.connect(lambda w=worker: self._active_workers.discard(w))
        worker.start()

    def _on_toggle_finished(self, enable_target: bool, succeeded: list, errors: list):
        self._busy = False
        self.action_btn.setEnabled(True)
        # Wait briefly for Windows network stack to update interface states
        QTimer.singleShot(450, self.check_status)
        if not succeeded and errors:
            action_ar = "إعادة توصيل" if enable_target else "قطع"
            QMessageBox.warning(
                self,
                "تنبيه",
                f"تعذر {action_ar} بعض كروت الشبكة:\n" + "\n".join(errors[:5]),
            )

    def closeEvent(self, event):
        self.timer.stop()
        for w in list(self._active_workers):
            w.wait(1500)
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemKhaled.NetCut.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    window = NetKillApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
