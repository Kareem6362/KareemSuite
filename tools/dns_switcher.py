"""
PingRoute - مبدل خوادم DNS للألعاب وتسريع البنج
يتيح التبديل السريع بين أقوى وأسرع خوادم الـ DNS المخصصة للألعاب والتحميل
مع ميزة التفريغ الفوري للكاش (Flush DNS) واختبار البنج التلقائي.
"""

import sys
import os
import re
import json
import ctypes
import tempfile
import ipaddress
import subprocess
import psutil

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QMessageBox, QComboBox, QScrollArea, QLineEdit,
    QGridLayout
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QIcon

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
import ui_theme

APP_BRAND = "PingRoute"
ACCENT = "#14b8a6"
ACCENT_HOVER = "#2dd4bf"
ACCENT_LIP = "#115e59"

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CONFIG_PATH = os.path.join(_TOOLS_DIR, "dns_switcher_config.json")
ICON_PATH = os.path.join(_TOOLS_DIR, "icons", "pingroute.ico")

DNS_PRESETS = [
    {
        "name": "⚡ Cloudflare Gaming (الأسرع للألعاب)",
        "primary": "1.1.1.1",
        "secondary": "1.0.0.1",
        "desc": "أقل معدل تأخير (Ping/Jitter) ومثالي لألعاب الشوتر والأونلاين",
        "color": "#f97316",
    },
    {
        "name": "🚀 Google Public DNS (الأكثر استقراراً)",
        "primary": "8.8.8.8",
        "secondary": "8.8.4.4",
        "desc": "سيرفرات فائقة السرعة لتحميل الألعاب واستقرار الاتصال",
        "color": "#3b82f6",
    },
    {
        "name": "🛡️ Quad9 Secure (أمان وحماية ضد الهاك)",
        "primary": "9.9.9.9",
        "secondary": "149.112.112.112",
        "desc": "حظر الهجمات والمواقع الخبيثة وحماية حسابات الألعاب",
        "color": "#8b5cf6",
    },
    {
        "name": "🎮 Electro TM (فك الحظر وتخفيض البنج)",
        "primary": "78.157.42.101",
        "secondary": "78.157.42.100",
        "desc": "تخطي قيود السيرفرات الإقليمية وفتح الألعاب المحجوبة",
        "color": "#10b981",
    },
    {
        "name": "🔄 استعادة DNS الراوتر التلقائي (DHCP)",
        "primary": "DHCP",
        "secondary": "",
        "desc": "العودة للوضع الافتراضي لراوتر منزلك تلقائياً",
        "color": "#64748b",
    },
]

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


def get_active_adapters() -> list[str]:
    try:
        stats = psutil.net_if_stats()
    except Exception:
        return ["Ethernet"]
    active = []
    all_real = []
    for iface, stat in stats.items():
        low = iface.lower()
        if any(tok in low for tok in _IGNORED_IFACES):
            continue
        all_real.append(iface)
        if stat.isup:
            active.append(iface)
    if active:
        return active
    return all_real if all_real else ["Ethernet"]


def load_config() -> dict:
    defaults = {"adapter": "", "custom_primary": "", "custom_secondary": ""}
    if not os.path.exists(CONFIG_PATH):
        return defaults
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return defaults
        return {
            "adapter": str(data.get("adapter", "")),
            "custom_primary": str(data.get("custom_primary", "")),
            "custom_secondary": str(data.get("custom_secondary", "")),
        }
    except Exception:
        return defaults


def save_config(cfg: dict) -> None:
    try:
        folder = os.path.dirname(CONFIG_PATH)
        fd, tmp_path = tempfile.mkstemp(prefix=".dns_cfg_", suffix=".tmp", dir=folder)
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


class PingWorker(QThread):
    ping_result = pyqtSignal(str, str, int)  # ip, ping_text, ms (-1 if N/A)

    def __init__(self, ip: str):
        super().__init__()
        self.ip = ip

    def run(self):
        if self.ip == "DHCP":
            self.ping_result.emit(self.ip, "DNS الراوتر", -1)
            return
        try:
            out = subprocess.run(
                ["ping", "-n", "2", "-w", "900", self.ip],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=NO_WINDOW,
            )
            stdout = out.stdout or ""
            match = (
                re.search(r"Average\s*=\s*(\d+)\s*ms", stdout, re.IGNORECASE)
                or re.search(r"المتوسط\s*=\s*(\d+)\s*ms", stdout)
                or re.search(r"time[=<]\s*(\d+)\s*ms", stdout, re.IGNORECASE)
            )
            if match:
                ms = int(match.group(1))
                self.ping_result.emit(self.ip, f"{ms} ms", ms)
            elif "TTL=" in stdout.upper():
                self.ping_result.emit(self.ip, "< 1 ms", 1)
            else:
                self.ping_result.emit(self.ip, "مهلة (Timeout)", -1)
        except subprocess.TimeoutExpired:
            self.ping_result.emit(self.ip, "مهلة (Timeout)", -1)
        except Exception:
            self.ping_result.emit(self.ip, "غير متاح", -1)


class CurrentDNSWorker(QThread):
    """Reads currently configured IPv4 DNS servers on the selected adapter asynchronously."""
    result_ready = pyqtSignal(str, str)  # adapter, summary_text

    def __init__(self, adapter: str):
        super().__init__()
        self.adapter = adapter

    def run(self):
        try:
            res = subprocess.run(
                ["netsh", "interface", "ip", "show", "dns", f"name={self.adapter}"],
                capture_output=True,
                text=True,
                timeout=6,
                creationflags=NO_WINDOW,
            )
            text = res.stdout or ""
            ips = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)
            # Deduplicate preserving order
            unique_ips = list(dict.fromkeys(ips))
            is_dhcp = ("dhcp" in text.lower())
            if unique_ips:
                mode_tag = "DHCP" if is_dhcp else "ثابت (Static)"
                self.result_ready.emit(self.adapter, f"{', '.join(unique_ips[:2])} [{mode_tag}]")
            elif is_dhcp:
                self.result_ready.emit(self.adapter, "تلقائي (DHCP)")
            else:
                self.result_ready.emit(self.adapter, "غير محدد")
        except Exception:
            self.result_ready.emit(self.adapter, "تعذر القراءة")


class FlushDNSWorker(QThread):
    done = pyqtSignal(bool, str)

    def run(self):
        try:
            res = subprocess.run(
                ["ipconfig", "/flushdns"],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=NO_WINDOW,
            )
            if res.returncode == 0:
                self.done.emit(True, "تم تفريغ كاش الـ DNS وحذف العناوين القديمة بنجاح!")
            else:
                err = (res.stderr or res.stdout or f"Exit code {res.returncode}").strip()
                self.done.emit(False, err)
        except Exception as e:
            self.done.emit(False, str(e))


class ApplyDNSWorker(QThread):
    done = pyqtSignal(bool, str, dict, str)  # ok, detail, preset, adapter

    def __init__(self, adapter: str, preset: dict):
        super().__init__()
        self.adapter = adapter
        self.preset = preset

    def run(self):
        try:
            if self.preset["primary"] == "DHCP":
                res = subprocess.run(
                    ["netsh", "interface", "ip", "set", "dns", f"name={self.adapter}", "source=dhcp"],
                    capture_output=True,
                    text=True,
                    timeout=12,
                    creationflags=NO_WINDOW,
                )
                if res.returncode != 0:
                    err = (res.stderr or res.stdout or f"Exit code {res.returncode}").strip()
                    self.done.emit(False, err, self.preset, self.adapter)
                    return
            else:
                res1 = subprocess.run(
                    [
                        "netsh", "interface", "ip", "set", "dns",
                        f"name={self.adapter}", "source=static",
                        f"address={self.preset['primary']}", "validate=no",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=12,
                    creationflags=NO_WINDOW,
                )
                if res1.returncode != 0:
                    err = (res1.stderr or res1.stdout or f"Exit code {res1.returncode}").strip()
                    self.done.emit(False, err, self.preset, self.adapter)
                    return

                sec = (self.preset.get("secondary") or "").strip()
                if sec:
                    res2 = subprocess.run(
                        [
                            "netsh", "interface", "ip", "add", "dns",
                            f"name={self.adapter}", f"address={sec}",
                            "index=2", "validate=no",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=12,
                        creationflags=NO_WINDOW,
                    )
                    if res2.returncode != 0:
                        err = (res2.stderr or res2.stdout or f"Secondary DNS error {res2.returncode}").strip()
                        self.done.emit(False, err, self.preset, self.adapter)
                        return

            # Automatically flush DNS cache after applying
            subprocess.run(
                ["ipconfig", "/flushdns"],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=NO_WINDOW,
            )
            self.done.emit(True, "", self.preset, self.adapter)
        except Exception as e:
            self.done.emit(False, str(e), self.preset, self.adapter)


def _theme_tokens(mode: str) -> dict:
    if str(mode).lower() == "light":
        return {
            "hdr_top": "#FCFBF8",
            "hdr_bot": "#EFEAE1",
            "hdr_border_top": "#FFFFFF",
            "hdr_border_side": "#DCD6CB",
            "hdr_border_bot": "#C4BDB0",
            "card_top": "#FCFBF8",
            "card_bot": "#F2EDE4",
            "sunk_bg": "#EAE5DC",
            "sunk_border": "#CFC8BC",
            "sunk_top": "#CFC8BC",
            "sunk_bot": "#FFFFFF",
            "text": "#1C1B19",
            "sub": "#5C574F",
            "accent_txt": "#0F766E",
            "amber_bg": "rgba(217, 119, 6, 0.14)",
            "amber_border": "#D97706",
            "amber_txt": "#92400E",
            "green_txt": "#047857",
            "red_txt": "#B91C1C",
            "warn_btn_bg": "#D97706",
            "warn_btn_lip": "#92400E",
        }
    return {
        "hdr_top": "#27272F",
        "hdr_bot": "#1C1C22",
        "hdr_border_top": "#444450",
        "hdr_border_side": "#30303A",
        "hdr_border_bot": "#09090B",
        "card_top": "#24242A",
        "card_bot": "#1B1B20",
        "sunk_bg": "#111114",
        "sunk_border": "#2A2A33",
        "sunk_top": "#09090B",
        "sunk_bot": "#2F2F38",
        "text": "#F2F2F5",
        "sub": "#A1A1AA",
        "accent_txt": "#2DD4BF",
        "amber_bg": "rgba(245, 158, 11, 0.14)",
        "amber_border": "#F59E0B",
        "amber_txt": "#FBBF24",
        "green_txt": "#34D399",
        "red_txt": "#F87171",
        "warn_btn_bg": "#F59E0B",
        "warn_btn_lip": "#B45309",
    }


def _preset_title_color(base_color: str, mode: str) -> str:
    if str(mode).lower() != "light":
        return base_color
    light_map = {
        "#f97316": "#C2410C",
        "#3b82f6": "#1D4ED8",
        "#8b5cf6": "#6D28D9",
        "#10b981": "#047857",
        "#64748b": "#475569",
    }
    return light_map.get(base_color.lower(), base_color)


def _preset_lip_color(base_color: str) -> str:
    lip_map = {
        "#f97316": "#9A3412",
        "#3b82f6": "#1E40AF",
        "#8b5cf6": "#5B21B6",
        "#10b981": "#065F46",
        "#64748b": "#334155",
    }
    return lip_map.get(base_color.lower(), "#0F766E")


def _build_stylesheet(mode: str) -> str:
    t = _theme_tokens(mode)
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=ACCENT, accent_hover=ACCENT_HOVER, accent_lip=ACCENT_LIP
    )
    extra = f"""
QFrame#HeaderFrame {{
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
QFrame#AdminWarnBar {{
    background-color: {t['amber_bg']};
    border: 1px solid {t['amber_border']};
    border-bottom: 3px solid {t['amber_border']};
    border-radius: 10px;
}}
QLabel#AdminWarnLbl {{
    color: {t['amber_txt']};
    font-size: 12px;
    font-weight: 700;
}}
QPushButton#ElevateBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fbbf24, stop:1 {t['warn_btn_bg']});
    color: #1C1B19;
    border-top: 1px solid #fde68a;
    border-left: 1px solid {t['warn_btn_bg']};
    border-right: 1px solid {t['warn_btn_bg']};
    border-bottom: 3px solid {t['warn_btn_lip']};
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 800;
    font-size: 12px;
}}
QLabel#FieldLabel {{
    color: {t['text']};
    font-weight: 700;
    font-size: 12px;
}}
QLabel#AccentLbl {{
    color: {t['accent_txt']};
    font-size: 12px;
    font-weight: 800;
}}
QLabel#StatusBar {{
    background-color: {t['sunk_bg']};
    color: {t['sub']};
    border-top: 2px solid {t['sunk_top']};
    border-left: 1px solid {t['sunk_border']};
    border-right: 1px solid {t['sunk_border']};
    border-bottom: 1px solid {t['sunk_bot']};
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    padding: 9px 12px;
}}
"""
    return base + "\n" + extra


class DNSCard(QFrame):
    def __init__(self, preset: dict, on_apply, on_test, mode: str = "dark"):
        super().__init__()
        self.preset = preset
        self.on_apply = on_apply
        self.on_test = on_test
        self._ping_tone = "accent"
        self.init_ui()
        self.apply_theme(mode)

    def init_ui(self):
        self.setObjectName("DNSCard")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(10)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(3)

        self.title_lbl = QLabel(self.preset["name"])
        info_layout.addWidget(self.title_lbl)

        ip_txt = (
            f"الأساسي: {self.preset['primary']}  |  الثانوي: {self.preset['secondary']}"
            if self.preset["primary"] != "DHCP"
            else "تلقائي من مزود الخدمة (Router DHCP)"
        )
        self.ip_lbl = QLabel(ip_txt)
        info_layout.addWidget(self.ip_lbl)

        self.desc_lbl = QLabel(self.preset["desc"])
        self.desc_lbl.setWordWrap(True)
        info_layout.addWidget(self.desc_lbl)

        layout.addLayout(info_layout, 1)

        # Ping readout
        self.ping_lbl = QLabel("---")
        self.ping_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.ping_lbl)

        self.test_btn = QPushButton("📶 قياس")
        self.test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_btn.clicked.connect(lambda: self.on_test(self.preset["primary"], self))
        layout.addWidget(self.test_btn)

        self.apply_btn = QPushButton("تطبيق فوري ⚡")
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(lambda: self.on_apply(self.preset))
        layout.addWidget(self.apply_btn)

    def set_ping_readout(self, text: str, tone: str, mode: str):
        self._ping_tone = tone
        self.ping_lbl.setText(text)
        self._style_ping_lbl(mode)

    def _style_ping_lbl(self, mode: str):
        t = _theme_tokens(mode)
        tone_map = {
            "green": t["green_txt"],
            "amber": t["amber_txt"],
            "red": t["red_txt"],
            "muted": t["sub"],
            "accent": t["accent_txt"],
        }
        color = tone_map.get(self._ping_tone, t["accent_txt"])
        self.ping_lbl.setStyleSheet(
            f"font-family: Consolas; font-size: 12px; font-weight: 800; color: {color}; "
            f"min-width: 76px; padding: 5px 8px; border-radius: 7px; "
            f"background-color: {t['sunk_bg']}; border: 1px solid {t['sunk_border']};"
        )

    def apply_theme(self, mode: str):
        t = _theme_tokens(mode)
        accent = self.preset["color"]
        title_col = _preset_title_color(accent, mode)
        lip_col = _preset_lip_color(accent)
        self.setStyleSheet(f"""
        QFrame#DNSCard {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['card_top']}, stop:1 {t['card_bot']});
            border-top: 1px solid {t['hdr_border_top']};
            border-left: 4px solid {accent};
            border-right: 1px solid {t['hdr_border_side']};
            border-bottom: 3px solid {t['hdr_border_bot']};
            border-radius: 12px;
        }}
        QFrame#DNSCard:hover {{
            border-top: 1px solid {accent};
            border-right: 1px solid {accent};
        }}
        """)
        self.title_lbl.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {title_col};")
        self.ip_lbl.setStyleSheet(f"font-family: Consolas, 'Segoe UI'; font-size: 12px; color: {t['text']}; font-weight: 700;")
        self.desc_lbl.setStyleSheet(f"font-size: 11px; color: {t['sub']};")
        self._style_ping_lbl(mode)
        self.apply_btn.setStyleSheet(f"""
        QPushButton {{
            background: {accent};
            color: #FFFFFF;
            border-top: 1px solid rgba(255, 255, 255, 0.35);
            border-left: 1px solid {accent};
            border-right: 1px solid {accent};
            border-bottom: 3px solid {lip_col};
            border-radius: 8px;
            padding: 8px 13px;
            font-weight: 800;
            font-size: 12px;
        }}
        QPushButton:hover {{
            border-top: 1px solid #FFFFFF;
        }}
        QPushButton:pressed {{
            padding-top: 10px;
            padding-bottom: 6px;
            border-bottom: 1px solid {lip_col};
        }}
        QPushButton:disabled {{
            background: {t['sunk_bg']};
            color: {t['sub']};
            border: 1px solid {t['sunk_border']};
        }}
        """)


class DNSApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — مبدل خوادم DNS للألعاب")
        self.resize(760, 700)
        self.setMinimumSize(500, 440)

        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        self._cfg = load_config()
        self._theme_mode = ui_theme.get_saved_theme()
        self._active_workers = set()
        self._cards: list[DNSCard] = []
        self._busy = False

        self.init_ui()
        self._apply_theme(self._theme_mode)
        self._refresh_current_dns()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(11)

        # Header
        header = QFrame()
        header.setObjectName("HeaderFrame")
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(14, 11, 14, 11)
        h_layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        t_lbl = QLabel(f"🎮 {APP_BRAND}")
        t_lbl.setObjectName("HeaderTitle")

        self._theme_widget, self._sync_theme_btns = ui_theme.make_theme_switcher(
            on_change=self._apply_theme, initial_mode=self._theme_mode
        )

        top_row.addWidget(t_lbl)
        top_row.addStretch()
        top_row.addWidget(self._theme_widget)
        h_layout.addLayout(top_row)

        hdr_actions = QHBoxLayout()
        hdr_actions.setSpacing(8)
        desc_lbl = QLabel("تحسين سرعة استجابة السيرفرات في ألعاب الأونلاين بنقرة واحدة بدون إعادة تشغيل الراوتر")
        desc_lbl.setObjectName("HeaderDesc")
        desc_lbl.setWordWrap(True)

        self.ping_all_btn = QPushButton("📶 قياس الكل")
        self.ping_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ping_all_btn.clicked.connect(self.ping_all_presets)

        self.flush_btn = QPushButton("🧹 تفريغ الكاش (Flush)")
        self.flush_btn.setObjectName("AccentBtn")
        self.flush_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.flush_btn.clicked.connect(self.flush_dns)

        hdr_actions.addWidget(desc_lbl, 1)
        hdr_actions.addWidget(self.ping_all_btn)
        hdr_actions.addWidget(self.flush_btn)
        h_layout.addLayout(hdr_actions)
        layout.addWidget(header)

        # Admin status bar (only when non-admin)
        if not is_admin():
            admin_bar = QFrame()
            admin_bar.setObjectName("AdminWarnBar")
            ab_l = QHBoxLayout(admin_bar)
            ab_l.setContentsMargins(10, 7, 10, 7)
            warn_lbl = QLabel("⚠️ يتطلب تطبيق الـ DNS صلاحيات المسؤول (Administrator)")
            warn_lbl.setObjectName("AdminWarnLbl")
            warn_lbl.setWordWrap(True)
            elev_btn = QPushButton("🛡️ تشغيل كمسؤول الآن")
            elev_btn.setObjectName("ElevateBtn")
            elev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            elev_btn.clicked.connect(self.request_elevation)
            ab_l.addWidget(warn_lbl, 1)
            ab_l.addWidget(elev_btn)
            layout.addWidget(admin_bar)

        # Adapter + Current DNS toolbar
        ad_card = QFrame()
        ad_card.setObjectName("Card")
        ad_v = QVBoxLayout(ad_card)
        ad_v.setContentsMargins(12, 10, 12, 10)
        ad_v.setSpacing(6)

        ad_row = QHBoxLayout()
        ad_lbl = QLabel("كارت الشبكة المستهدف:")
        ad_lbl.setObjectName("FieldLabel")

        self.adapter_combo = QComboBox()
        self._populate_adapters()
        self.adapter_combo.currentTextChanged.connect(self._on_adapter_changed)

        refresh_ad_btn = QPushButton("🔄 تحديث")
        refresh_ad_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_ad_btn.clicked.connect(self._refresh_adapters)

        ad_row.addWidget(ad_lbl)
        ad_row.addWidget(self.adapter_combo, 1)
        ad_row.addWidget(refresh_ad_btn)
        ad_v.addLayout(ad_row)

        self.current_dns_lbl = QLabel("الـ DNS الحالي على هذا الكارت: جاري الفحص...")
        self.current_dns_lbl.setObjectName("AccentLbl")
        self.current_dns_lbl.setWordWrap(True)
        ad_v.addWidget(self.current_dns_lbl)
        layout.addWidget(ad_card)

        # Scrollable Preset Cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)

        scroll_content = QWidget()
        cards_layout = QVBoxLayout(scroll_content)
        cards_layout.setSpacing(10)
        cards_layout.setContentsMargins(0, 2, 4, 2)

        for preset in DNS_PRESETS:
            card = DNSCard(preset, self.apply_dns, self.test_ping, mode=self._theme_mode)
            self._cards.append(card)
            cards_layout.addWidget(card)

        # Custom DNS Card (extra QoL)
        custom_card = QFrame()
        custom_card.setObjectName("Card")
        cc_g = QGridLayout(custom_card)
        cc_g.setContentsMargins(12, 10, 12, 10)
        cc_g.setSpacing(8)
        cc_lbl = QLabel("🛠️ DNS مخصص:")
        cc_lbl.setObjectName("AccentLbl")
        self.custom_pri = QLineEdit(self._cfg["custom_primary"])
        self.custom_pri.setPlaceholderText("الأساسي (مثال: 208.67.222.222)")
        self.custom_sec = QLineEdit(self._cfg["custom_secondary"])
        self.custom_sec.setPlaceholderText("الثانوي (اختياري)")
        custom_apply_btn = QPushButton("تطبيق مخصص")
        custom_apply_btn.setObjectName("AccentBtn")
        custom_apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        custom_apply_btn.clicked.connect(self.apply_custom_dns)
        cc_g.addWidget(cc_lbl, 0, 0)
        cc_g.addWidget(self.custom_pri, 0, 1)
        cc_g.addWidget(self.custom_sec, 0, 2)
        cc_g.addWidget(custom_apply_btn, 0, 3)
        cc_g.setColumnStretch(1, 1)
        cc_g.setColumnStretch(2, 1)
        cards_layout.addWidget(custom_card)

        cards_layout.addStretch()
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll, 1)

        # Status Bar
        admin_tag = "🛡️ وضع المسؤول مفعل" if is_admin() else "🔒 وضع القراءة (انقر تشغيل كمسؤول للتبديل)"
        self.status_lbl = QLabel(f"جاهز للتبديل الفوري • {admin_tag}")
        self.status_lbl.setObjectName("StatusBar")
        self.status_lbl.setWordWrap(True)
        layout.addWidget(self.status_lbl)

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        if hasattr(self, "_sync_theme_btns"):
            self._sync_theme_btns(self._theme_mode)
        for card in self._cards:
            card.apply_theme(self._theme_mode)

    def _populate_adapters(self):
        self.adapter_combo.blockSignals(True)
        self.adapter_combo.clear()
        adapters = get_active_adapters()
        for ad in adapters:
            self.adapter_combo.addItem(ad)
        saved = self._cfg.get("adapter", "")
        if saved and saved in adapters:
            self.adapter_combo.setCurrentText(saved)
        self.adapter_combo.blockSignals(False)

    def _refresh_adapters(self):
        current = self.adapter_combo.currentText()
        self._populate_adapters()
        if current and self.adapter_combo.findText(current) >= 0:
            self.adapter_combo.setCurrentText(current)
        self._refresh_current_dns()
        self.status_lbl.setText("✓ تم تحديث قائمة كروت الشبكة.")

    def _on_adapter_changed(self, adapter: str):
        if adapter:
            self._cfg["adapter"] = adapter
            save_config(self._cfg)
            self._refresh_current_dns()

    def _track_worker(self, worker: QThread):
        self._active_workers.add(worker)
        worker.finished.connect(lambda w=worker: self._active_workers.discard(w))
        worker.start()

    def _refresh_current_dns(self):
        adapter = self.adapter_combo.currentText()
        if not adapter:
            self.current_dns_lbl.setText("الـ DNS الحالي: لا يوجد كارت محدد")
            return
        self.current_dns_lbl.setText("الـ DNS الحالي على هذا الكارت: جاري الفحص...")
        worker = CurrentDNSWorker(adapter)
        worker.result_ready.connect(self._on_current_dns_ready)
        self._track_worker(worker)

    def _on_current_dns_ready(self, adapter: str, summary: str):
        if adapter == self.adapter_combo.currentText():
            self.current_dns_lbl.setText(f"الـ DNS الحالي على ({adapter}): {summary}")

    def test_ping(self, ip: str, card: DNSCard):
        card.set_ping_readout("جاري...", "muted", self._theme_mode)
        worker = PingWorker(ip)

        def on_done(_pip, res, ms):
            if ms > 0 and ms <= 60:
                tone = "green"
            elif ms > 60 and ms <= 120:
                tone = "amber"
            elif ms > 120:
                tone = "red"
            else:
                tone = "accent"
            card.set_ping_readout(res, tone, self._theme_mode)

        worker.ping_result.connect(on_done)
        self._track_worker(worker)

    def ping_all_presets(self):
        for card in self._cards:
            self.test_ping(card.preset["primary"], card)
        self.status_lbl.setText("📶 جاري قياس سرعة الاستجابة (Ping) لجميع السيرفرات...")

    def flush_dns(self):
        if self._busy:
            return
        self.flush_btn.setEnabled(False)
        self.status_lbl.setText("🧹 جاري تفريغ كاش الـ DNS...")
        worker = FlushDNSWorker()
        worker.done.connect(self._on_flush_done)
        self._track_worker(worker)

    def _on_flush_done(self, ok: bool, msg: str):
        self.flush_btn.setEnabled(True)
        if ok:
            self.status_lbl.setText("✓ تم تفريغ كاش الـ DNS بنجاح (DNS Cache Flushed)")
            QMessageBox.information(self, "تم بنجاح", msg)
        else:
            self.status_lbl.setText(f"⚠️ تعذر تفريغ الكاش: {msg}")
            QMessageBox.critical(self, "خطأ", f"تعذر تفريغ الكاش:\n{msg}")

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
        self.status_lbl.setText("⚠️ تم إلغاء طلب صلاحيات المسؤول (UAC). يمكنك المحاولة مجدداً في أي وقت.")
        return False

    def _set_apply_busy(self, busy: bool):
        self._busy = busy
        for c in self._cards:
            c.apply_btn.setEnabled(not busy)
        self.flush_btn.setEnabled(not busy)

    def apply_custom_dns(self):
        pri = self.custom_pri.text().strip()
        sec = self.custom_sec.text().strip()
        try:
            ipaddress.IPv4Address(pri)
        except ValueError:
            QMessageBox.warning(self, "عنوان غير صالح", "يرجى إدخال عنوان IPv4 أساسي صحيح (مثال: 208.67.222.222).")
            return
        if sec:
            try:
                ipaddress.IPv4Address(sec)
            except ValueError:
                QMessageBox.warning(self, "عنوان غير صالح", "يرجى إدخال عنوان IPv4 ثانوي صحيح أو تركه فارغاً.")
                return

        self._cfg["custom_primary"] = pri
        self._cfg["custom_secondary"] = sec
        save_config(self._cfg)

        preset = {
            "name": f"🛠️ DNS مخصص ({pri})",
            "primary": pri,
            "secondary": sec,
            "desc": "إعداد DNS مخصص",
            "color": "#38bdf8",
        }
        self.apply_dns(preset)

    def apply_dns(self, preset: dict):
        if self._busy:
            return
        if not is_admin():
            reply = QMessageBox.question(
                self,
                "مطلوب صلاحيات المسؤول",
                "تغيير إعدادات الـ DNS يتطلب تشغيل البرنامج كمسؤول (Administrator).\nهل تريد إعادة تشغيله الآن بصلاحيات المسؤول؟",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.request_elevation()
            return

        adapter = self.adapter_combo.currentText() or "Ethernet"
        self._set_apply_busy(True)
        self.status_lbl.setText(f"⏳ جاري تطبيق {preset['name']} على {adapter}...")

        worker = ApplyDNSWorker(adapter, preset)
        worker.done.connect(self._on_apply_done)
        self._track_worker(worker)

    def _on_apply_done(self, ok: bool, detail: str, preset: dict, adapter: str):
        self._set_apply_busy(False)
        self._refresh_current_dns()
        if ok:
            self.status_lbl.setText(f"✓ تم تفعيل {preset['name']} على كارت {adapter} بنجاح!")
            QMessageBox.information(
                self,
                "تم التفعيل!",
                f"تم تطبيق الـ DNS بنجاح:\n{preset['name']}\nالكارت: {adapter}\n"
                "تم تفريغ الكاش لتبدأ اللعبة على السيرفر الجديد مباشرة!",
            )
        else:
            self.status_lbl.setText(f"⚠️ فشل تطبيق الـ DNS: {detail}")
            QMessageBox.critical(
                self,
                "خطأ في التطبيق",
                f"تعذر تطبيق الـ DNS على الكارت ({adapter}):\n{detail}",
            )

    def closeEvent(self, event):
        for w in list(self._active_workers):
            w.wait(1200)
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemKhaled.PingRoute.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    window = DNSApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
