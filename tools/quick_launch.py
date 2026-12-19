"""
LaunchDock - مشغل بيئة العمل الفوري بنقرة واحدة
يتيح فتح برامجك المفضلة بضغطة زر واحدة:
- WO Mic
- Google Chrome
- Google Antigravity
- FxSound
"""

import sys
import os
import json
import ctypes
import tempfile
import psutil

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QCheckBox, QScrollArea, QMessageBox, QFileDialog
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QIcon

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
import ui_theme

APP_BRAND = "LaunchDock"
ACCENT = "#eab308"
ACCENT_HOVER = "#facc15"
ACCENT_LIP = "#854d0e"

CONFIG_PATH = os.path.join(_TOOLS_DIR, "quick_launch_config.json")
ICON_PATH = os.path.join(_TOOLS_DIR, "icons", "launchdock.ico")

DEFAULT_APPS = [
    {
        "id": "womic",
        "name": "🎙️ WO Mic Client",
        "desc": "توصيل واستخدام ميكروفون الموبايل على الكمبيوتر",
        "path": r"C:\Program Files (x86)\WOMic\womicclient.exe",
        "proc_name": "womicclient.exe",
        "color": "#0ea5e9",
        "is_default": True,
    },
    {
        "id": "chrome",
        "name": "🌐 Google Chrome",
        "desc": "متصفح الويب الأساسي والبحث والتصفح",
        "path": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "proc_name": "chrome.exe",
        "color": "#f59e0b",
        "is_default": True,
    },
    {
        "id": "antigravity",
        "name": "⚡ Google Antigravity",
        "desc": "بيئة التطوير والذكاء الاصطناعي الفائقة",
        "path": os.path.expanduser(r"~\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Antigravity.lnk"),
        "proc_name": "antigravity",
        "color": "#8b5cf6",
        "is_default": True,
    },
    {
        "id": "fxsound",
        "name": "🎧 FxSound Enhancer",
        "desc": "مضخم ومحسن الصوتيات والبيز في ويندوز",
        "path": r"C:\Program Files\FxSound LLC\FxSound\FxSound.exe",
        "proc_name": "FxSound.exe",
        "color": "#10b981",
        "is_default": True,
    },
]


def _derive_proc_name(file_path: str) -> str:
    base = os.path.basename(file_path)
    stem, ext = os.path.splitext(base)
    if ext.lower() == ".exe":
        return base
    # For .lnk / .bat / .cmd, match by stem so psutil process detection works
    return stem or base


def load_config() -> tuple[list[dict], dict[str, bool], bool]:
    """Load default + persisted custom apps, include checkboxes, and skip-running flag."""
    defaults = [dict(a) for a in DEFAULT_APPS]
    checked_map = {a["id"]: True for a in defaults}
    skip_running = True

    if not os.path.exists(CONFIG_PATH):
        return defaults, checked_map, skip_running

    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return defaults, checked_map, skip_running

        skip_running = bool(data.get("skip_running", True))

        saved_checked = data.get("checked", {})
        if isinstance(saved_checked, dict):
            for k, v in saved_checked.items():
                checked_map[str(k)] = bool(v)

        # Allow persisted path overrides for default apps
        path_overrides = data.get("path_overrides", {})
        if isinstance(path_overrides, dict):
            for app in defaults:
                override = path_overrides.get(app["id"])
                if isinstance(override, str) and override.strip():
                    app["path"] = override.strip()

        # Restore custom apps
        custom_apps = data.get("custom_apps", [])
        seen_ids = {a["id"] for a in defaults}
        if isinstance(custom_apps, list):
            for item in custom_apps:
                if not isinstance(item, dict):
                    continue
                path = str(item.get("path", "")).strip()
                name = str(item.get("name", "")).strip()
                app_id = str(item.get("id", "")).strip()
                if not path or not name or not app_id or app_id in seen_ids:
                    continue
                seen_ids.add(app_id)
                defaults.append({
                    "id": app_id,
                    "name": name,
                    "desc": str(item.get("desc", path)),
                    "path": path,
                    "proc_name": str(item.get("proc_name") or _derive_proc_name(path)),
                    "color": str(item.get("color", "#38bdf8")),
                    "is_default": False,
                })
                checked_map.setdefault(app_id, True)
    except Exception:
        pass

    return defaults, checked_map, skip_running


def save_config(apps: list[dict], checked_map: dict[str, bool], skip_running: bool) -> None:
    """Atomic JSON persistence."""
    try:
        default_paths = {a["id"]: a["path"] for a in DEFAULT_APPS}
        path_overrides = {}
        custom_apps = []
        for a in apps:
            if a.get("is_default"):
                if a["path"] != default_paths.get(a["id"]):
                    path_overrides[a["id"]] = a["path"]
            else:
                custom_apps.append({
                    "id": a["id"],
                    "name": a["name"],
                    "desc": a["desc"],
                    "path": a["path"],
                    "proc_name": a["proc_name"],
                    "color": a.get("color", "#38bdf8"),
                })

        payload = {
            "skip_running": bool(skip_running),
            "checked": checked_map,
            "path_overrides": path_overrides,
            "custom_apps": custom_apps,
        }
        folder = os.path.dirname(CONFIG_PATH)
        fd, tmp_path = tempfile.mkstemp(prefix=".ql_cfg_", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, CONFIG_PATH)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    except Exception:
        pass


def is_process_running(proc_name: str, running_names: set[str] | None = None) -> bool:
    lower = (proc_name or "").lower().strip()
    if not lower:
        return False
    if running_names is not None:
        return any(lower in name for name in running_names)
    for p in psutil.process_iter(["name"]):
        try:
            pname = (p.info.get("name") or "").lower()
            if lower in pname:
                return True
        except Exception:
            pass
    return False


def launch_app(path: str) -> tuple[bool, str]:
    if not path or not os.path.exists(path):
        return False, f"الملف غير موجود:\n{path}"
    try:
        os.startfile(path)
        return True, ""
    except Exception as e:
        return False, str(e)


class ProcessScanWorker(QThread):
    """Single-pass background process scanner so GUI never freezes."""
    scan_ready = pyqtSignal(set)

    def run(self):
        names = set()
        try:
            for p in psutil.process_iter(["name"]):
                try:
                    n = p.info.get("name")
                    if n:
                        names.add(n.lower())
                except Exception:
                    pass
        except Exception:
            pass
        self.scan_ready.emit(names)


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
            "text": "#1C1B19",
            "sub": "#5C574F",
            "accent_txt": "#854D0E",
            "green_txt": "#047857",
            "green_bg": "rgba(5, 150, 105, 0.14)",
            "green_border": "rgba(5, 150, 105, 0.45)",
            "amber_txt": "#92400E",
            "amber_bg": "rgba(217, 119, 6, 0.14)",
            "amber_border": "rgba(217, 119, 6, 0.45)",
            "red_txt": "#B91C1C",
            "red_bg": "rgba(220, 38, 38, 0.12)",
            "red_border": "rgba(220, 38, 38, 0.4)",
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
        "text": "#F2F2F5",
        "sub": "#A1A1AA",
        "accent_txt": "#FACC15",
        "green_txt": "#34D399",
        "green_bg": "rgba(16, 185, 129, 0.16)",
        "green_border": "rgba(16, 185, 129, 0.45)",
        "amber_txt": "#FBBF24",
        "amber_bg": "rgba(245, 158, 11, 0.16)",
        "amber_border": "rgba(245, 158, 11, 0.45)",
        "red_txt": "#F87171",
        "red_bg": "rgba(239, 68, 68, 0.16)",
        "red_border": "rgba(239, 68, 68, 0.45)",
    }


def _row_title_color(base_color: str, mode: str) -> str:
    if str(mode).lower() != "light":
        return base_color
    light_map = {
        "#0ea5e9": "#0369A1",
        "#f59e0b": "#B45309",
        "#8b5cf6": "#6D28D9",
        "#10b981": "#047857",
        "#38bdf8": "#0369A1",
    }
    return light_map.get(base_color.lower(), "#1C1B19")


def _build_stylesheet(mode: str) -> str:
    t = _theme_tokens(mode)
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=ACCENT, accent_hover=ACCENT_HOVER, accent_lip=ACCENT_LIP
    )
    # Dark text on yellow accent buttons gives crisp AAA contrast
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
    font-weight: 500;
}}
QLabel#SummaryBadge {{
    background-color: {t['sunk_bg']};
    color: {t['accent_txt']};
    border: 1px solid {ACCENT};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 800;
}}
QLabel#StatusLbl {{
    color: {t['sub']};
    font-size: 12px;
    font-weight: 700;
}}
QPushButton#ThemeBtnActive, QPushButton#AccentBtn {{
    color: #1C1B19;
}}
QPushButton#BigLaunchBtn {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #facc15, stop:1 #eab308);
    color: #1C1B19;
    border-top: 1px solid #fef08a;
    border-left: 1px solid #eab308;
    border-right: 1px solid #eab308;
    border-bottom: 4px solid #854d0e;
    border-radius: 12px;
    padding: 13px;
    font-size: 15px;
    font-weight: 900;
}}
QPushButton#BigLaunchBtn:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fde047, stop:1 #facc15);
}}
QPushButton#BigLaunchBtn:pressed {{
    padding-top: 15px;
    padding-bottom: 11px;
    border-bottom: 1px solid #854d0e;
}}
"""
    return base + "\n" + extra


class AppRow(QFrame):
    def __init__(
        self, app_info: dict, checked: bool, on_launch_single, on_edit_path,
        on_remove, on_check_changed, mode: str = "dark"
    ):
        super().__init__()
        self.app_info = app_info
        self.on_launch_single = on_launch_single
        self.on_edit_path = on_edit_path
        self.on_remove = on_remove
        self.on_check_changed = on_check_changed
        self.is_running_now = False
        self._mode = mode
        self._last_exists = os.path.exists(self.app_info["path"])
        self.del_btn = None
        self.init_ui(checked)
        self.apply_theme(mode)

    def init_ui(self, checked: bool):
        self.setObjectName("AppCard")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        self.chk_include = QCheckBox()
        self.chk_include.setChecked(checked)
        self.chk_include.setToolTip("تضمين في زر 'تشغيل الكل'")
        self.chk_include.toggled.connect(lambda _: self.on_check_changed())
        layout.addWidget(self.chk_include)

        info_box = QVBoxLayout()
        info_box.setSpacing(2)

        self.name_lbl = QLabel(self.app_info["name"])
        self.desc_lbl = QLabel(self.app_info["desc"])
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setToolTip(self.app_info["path"])

        info_box.addWidget(self.name_lbl)
        info_box.addWidget(self.desc_lbl)
        layout.addLayout(info_box, 1)

        self.status_badge = QLabel("⚪ مغلق")
        layout.addWidget(self.status_badge)

        self.edit_btn = QPushButton("📁")
        self.edit_btn.setToolTip("تعديل مسار البرنامج")
        self.edit_btn.setFixedWidth(36)
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(lambda: self.on_edit_path(self))
        layout.addWidget(self.edit_btn)

        if not self.app_info.get("is_default"):
            self.del_btn = QPushButton("✕")
            self.del_btn.setToolTip("إزالة من القائمة")
            self.del_btn.setFixedWidth(34)
            self.del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.del_btn.clicked.connect(lambda: self.on_remove(self))
            layout.addWidget(self.del_btn)

        self.launch_btn = QPushButton("تشغيل ▶")
        self.launch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_btn.clicked.connect(lambda: self.on_launch_single(self.app_info))
        layout.addWidget(self.launch_btn)

    def apply_theme(self, mode: str):
        self._mode = mode
        t = _theme_tokens(mode)
        accent = self.app_info.get("color", "#38bdf8")
        title_col = _row_title_color(accent, mode)
        self.setStyleSheet(f"""
        QFrame#AppCard {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['card_top']}, stop:1 {t['card_bot']});
            border-top: 1px solid {t['hdr_border_top']};
            border-left: 4px solid {accent};
            border-right: 1px solid {t['hdr_border_side']};
            border-bottom: 3px solid {t['hdr_border_bot']};
            border-radius: 12px;
        }}
        QFrame#AppCard:hover {{
            border-top: 1px solid {accent};
            border-right: 1px solid {accent};
        }}
        """)
        self.name_lbl.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {title_col};")
        self.desc_lbl.setStyleSheet(f"font-size: 11px; color: {t['sub']};")
        if self.del_btn is not None:
            self.del_btn.setStyleSheet(f"""
            QPushButton {{
                background: {t['red_bg']};
                color: {t['red_txt']};
                border: 1px solid {t['red_border']};
                border-bottom: 2px solid {t['red_border']};
                border-radius: 8px;
                padding: 6px;
                font-weight: 800;
            }}
            QPushButton:hover {{
                background: #ef4444;
                color: #FFFFFF;
            }}
            """)
        self._render_badge()

    def _render_badge(self):
        t = _theme_tokens(self._mode)
        if self.is_running_now:
            self.status_badge.setText("🟢 يعمل الآن")
            self.status_badge.setStyleSheet(
                f"font-size: 11px; font-weight: 800; color: {t['green_txt']}; "
                f"padding: 4px 9px; border-radius: 7px; background: {t['green_bg']}; "
                f"border: 1px solid {t['green_border']};"
            )
        elif not self._last_exists:
            self.status_badge.setText("⚠️ غير موجود")
            self.status_badge.setStyleSheet(
                f"font-size: 11px; font-weight: 800; color: {t['amber_txt']}; "
                f"padding: 4px 9px; border-radius: 7px; background: {t['amber_bg']}; "
                f"border: 1px solid {t['amber_border']};"
            )
        else:
            self.status_badge.setText("⚪ مغلق")
            self.status_badge.setStyleSheet(
                f"font-size: 11px; font-weight: 800; color: {t['sub']}; "
                f"padding: 4px 9px; border-radius: 7px; background: {t['sunk_bg']}; "
                f"border: 1px solid {t['sunk_border']};"
            )

    def update_status(self, running_names: set[str] | None = None):
        self.is_running_now = is_process_running(self.app_info["proc_name"], running_names)
        self._last_exists = os.path.exists(self.app_info["path"])
        self._render_badge()


class QuickLaunchApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — مشغل بيئة العمل الفوري")
        self.resize(690, 640)
        self.setMinimumSize(460, 420)

        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        self._theme_mode = ui_theme.get_saved_theme()
        self.apps, self._checked_map, self._skip_running = load_config()
        self.rows: list[AppRow] = []
        self._scan_worker: ProcessScanWorker | None = None

        self.init_ui()
        self._apply_theme(self._theme_mode)

        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.refresh_all_statuses)
        self.status_timer.start(3000)
        self.refresh_all_statuses()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # Header
        header = QFrame()
        header.setObjectName("HeaderFrame")
        hl = QVBoxLayout(header)
        hl.setContentsMargins(14, 11, 14, 11)
        hl.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        ht = QLabel(f"🚀 {APP_BRAND}")
        ht.setObjectName("HeaderTitle")
        self.summary_badge = QLabel("0 / 4 يعمل الآن")
        self.summary_badge.setObjectName("SummaryBadge")
        self._theme_widget, self._sync_theme_btns = ui_theme.make_theme_switcher(
            on_change=self._apply_theme, initial_mode=self._theme_mode
        )
        top_row.addWidget(ht)
        top_row.addWidget(self.summary_badge)
        top_row.addStretch()
        top_row.addWidget(self._theme_widget)
        hl.addLayout(top_row)

        hd = QLabel("تشغيل بيئة العمل وأدواتك المفضلة بنقرة زر واحدة مع متابعة الحالة اللحظية")
        hd.setObjectName("HeaderDesc")
        hd.setWordWrap(True)
        hl.addWidget(hd)
        layout.addWidget(header)

        # Big Launch All Button
        launch_all_btn = QPushButton("⚡ تشغيل بيئة العمل بالكامل بنقرة واحدة (Launch All)")
        launch_all_btn.setObjectName("BigLaunchBtn")
        launch_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        launch_all_btn.clicked.connect(self.launch_all_selected)
        layout.addWidget(launch_all_btn)

        # Options Strip
        opt_row = QHBoxLayout()
        self.skip_running_chk = QCheckBox("تخطي البرامج التي تعمل حالياً عند 'تشغيل الكل'")
        self.skip_running_chk.setChecked(self._skip_running)
        self.skip_running_chk.toggled.connect(self._persist)
        refresh_btn = QPushButton("🔄 تحديث الحالة")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(self.refresh_all_statuses)
        opt_row.addWidget(self.skip_running_chk, 1)
        opt_row.addWidget(refresh_btn)
        layout.addLayout(opt_row)

        # Scroll Area for App Cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)

        scroll_content = QWidget()
        self.cards_layout = QVBoxLayout(scroll_content)
        self.cards_layout.setSpacing(10)
        self.cards_layout.setContentsMargins(0, 2, 4, 2)

        for app_info in self.apps:
            checked = self._checked_map.get(app_info["id"], True)
            row = AppRow(
                app_info, checked,
                self.launch_single, self.edit_app_path,
                self.remove_custom_app, self._persist,
                mode=self._theme_mode,
            )
            self.rows.append(row)
            self.cards_layout.addWidget(row)

        self.cards_layout.addStretch()
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll, 1)

        # Bottom Bar
        bottom_bar = QHBoxLayout()
        self.status_lbl = QLabel("جاهز للتشغيل الفوري.")
        self.status_lbl.setObjectName("StatusLbl")
        self.status_lbl.setWordWrap(True)

        add_custom_btn = QPushButton("➕ إضافة برنامج آخر")
        add_custom_btn.setObjectName("AccentBtn")
        add_custom_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_custom_btn.clicked.connect(self.add_custom_app)

        bottom_bar.addWidget(self.status_lbl, 1)
        bottom_bar.addWidget(add_custom_btn)
        layout.addLayout(bottom_bar)

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        if hasattr(self, "_sync_theme_btns"):
            self._sync_theme_btns(self._theme_mode)
        for r in self.rows:
            r.apply_theme(self._theme_mode)

    def _persist(self, *_args):
        checked_map = {r.app_info["id"]: r.chk_include.isChecked() for r in self.rows}
        save_config(self.apps, checked_map, self.skip_running_chk.isChecked())

    def launch_single(self, app_info: dict):
        ok, err = launch_app(app_info["path"])
        if ok:
            self.status_lbl.setText(f"✓ تم تشغيل {app_info['name']} بنجاح.")
            QTimer.singleShot(1400, self.refresh_all_statuses)
        else:
            QMessageBox.warning(self, "تنبيه", f"تعذر تشغيل {app_info['name']}:\n{err}")

    def launch_all_selected(self):
        launched = 0
        skipped = 0
        failed = []
        skip_active = self.skip_running_chk.isChecked()

        for r in self.rows:
            if not r.chk_include.isChecked():
                continue
            if skip_active and r.is_running_now:
                skipped += 1
                continue
            ok, _err = launch_app(r.app_info["path"])
            if ok:
                launched += 1
            else:
                failed.append(r.app_info["name"])

        msg_parts = [f"تم تشغيل {launched} برنامج"]
        if skipped:
            msg_parts.append(f"تخطي {skipped} يعمل مسبقاً")
        if failed:
            msg_parts.append(f"فشل {len(failed)}")
        self.status_lbl.setText("✓ " + " • ".join(msg_parts))

        if failed:
            QMessageBox.warning(
                self,
                "بعض البرامج غير موجودة",
                "تعذر العثور على مسار البرامج التالية (يمكنك تعديل المسار بالضغط على 📁):\n- "
                + "\n- ".join(failed),
            )
        QTimer.singleShot(1800, self.refresh_all_statuses)

    def refresh_all_statuses(self):
        if self._scan_worker is not None and self._scan_worker.isRunning():
            return
        self._scan_worker = ProcessScanWorker()
        self._scan_worker.scan_ready.connect(self._apply_process_snapshot)
        self._scan_worker.start()

    def _apply_process_snapshot(self, running_names: set):
        running_count = 0
        for r in self.rows:
            r.update_status(running_names)
            if r.is_running_now:
                running_count += 1
        self.summary_badge.setText(f"{running_count} / {len(self.rows)} يعمل الآن")

    def edit_app_path(self, row: AppRow):
        start_dir = os.path.dirname(row.app_info["path"]) if os.path.exists(os.path.dirname(row.app_info["path"])) else "C:\\Program Files"
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            f"اختر المسار الصحيح لـ {row.app_info['name']}",
            start_dir,
            "Executables (*.exe *.lnk *.bat *.cmd);;All Files (*.*)",
        )
        if not file_path:
            return
        row.app_info["path"] = file_path
        row.app_info["proc_name"] = _derive_proc_name(file_path)
        row.desc_lbl.setToolTip(file_path)
        if not row.app_info.get("is_default"):
            row.app_info["desc"] = file_path
            row.desc_lbl.setText(file_path)
        self._persist()
        self.refresh_all_statuses()
        self.status_lbl.setText(f"✓ تم تحديث مسار {row.app_info['name']} وحفظه.")

    def remove_custom_app(self, row: AppRow):
        if row.app_info.get("is_default"):
            return
        self.apps = [a for a in self.apps if a["id"] != row.app_info["id"]]
        if row in self.rows:
            self.rows.remove(row)
        self.cards_layout.removeWidget(row)
        row.deleteLater()
        self._persist()
        self.status_lbl.setText(f"✓ تم حذف {row.app_info['name']} من القائمة.")
        self.refresh_all_statuses()

    def add_custom_app(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "اختر برنامج أو اختصار (.exe / .lnk)",
            "C:\\Program Files",
            "Executables (*.exe *.lnk *.bat *.cmd);;All Files (*.*)",
        )
        if not file_path:
            return
        name = os.path.splitext(os.path.basename(file_path))[0]
        base_id = f"custom_{name.lower()}"
        existing_ids = {a["id"] for a in self.apps}
        app_id = base_id
        suffix = 2
        while app_id in existing_ids:
            app_id = f"{base_id}_{suffix}"
            suffix += 1

        new_app = {
            "id": app_id,
            "name": f"✨ {name}",
            "desc": file_path,
            "path": file_path,
            "proc_name": _derive_proc_name(file_path),
            "color": "#38bdf8",
            "is_default": False,
        }
        self.apps.append(new_app)
        row = AppRow(
            new_app, True,
            self.launch_single, self.edit_app_path,
            self.remove_custom_app, self._persist,
            mode=self._theme_mode,
        )
        self.rows.append(row)
        insert_idx = max(0, self.cards_layout.count() - 1)
        self.cards_layout.insertWidget(insert_idx, row)
        self._persist()
        self.refresh_all_statuses()
        self.status_lbl.setText(f"✓ تم إضافة {name} وحفظه في القائمة.")

    def closeEvent(self, event):
        self.status_timer.stop()
        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.wait(1000)
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemKhaled.LaunchDock.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    window = QuickLaunchApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
