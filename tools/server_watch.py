import ctypes
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import psutil
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import ui_theme

ICON_PATH = SCRIPT_DIR / "icons" / "portsentinel.ico"
if not ICON_PATH.exists():
    ICON_PATH = SCRIPT_DIR / "icons" / "server_watch.ico"
LOGO_PATH = SCRIPT_DIR.parent / "logos" / "PortSentinel.png"

ACCENT = "#f59e0b"
ACCENT_HOVER = "#fbbf24"
ACCENT_LIP = "#92400e"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Critical Windows processes that must NEVER be killed from this tool
PROTECTED_SYSTEM_PROCS = {
    "system",
    "system idle process",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "winlogon.exe",
    "dwm.exe",
    "explorer.exe",
    "msmpeng.exe",
    "securityhealthservice.exe",
    "spoolsv.exe",
    "fontdrvhost.exe",
    "memory compression",
}

DEV_SERVER_KEYWORDS = (
    "node",
    "vite",
    "python",
    "uvicorn",
    "gunicorn",
    "flask",
    "django",
    "fastapi",
    "httpd",
    "apache",
    "nginx",
    "mysqld",
    "mariadb",
    "postgres",
    "mongod",
    "redis",
    "sqlservr",
    "php",
    "java",
    "dotnet",
    "ruby",
    "go",
    "caddy",
    "xampp",
    "live-server",
    "next",
    "nuxt",
    "webpack",
    "esbuild",
    "bun",
    "deno",
    "ollama",
    "docker",
)

SRV_COL_WIDTHS = [76, 118, 145, 64, 82, 96, 74]  # col 7 (Command) stretches min 220
WR_COL_WIDTHS = [160, 64, 115, 96, 82, 74]  # col 6 (Path) stretches min 220
LAST_COL_MIN_WIDTH = 220


def _classify_process(name: str, cmdline: str, exe: str) -> str:
    low_name = (name or "").lower()
    low_cmd = (cmdline or "").lower()
    low_exe = (exe or "").lower()
    if low_name in PROTECTED_SYSTEM_PROCS or low_exe.startswith("c:\\windows\\"):
        return "system"
    for kw in DEV_SERVER_KEYWORDS:
        if kw in low_name or kw in low_cmd:
            return "dev_server"
    return "app"


def _format_mb(num_bytes: float) -> str:
    mb = num_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.1f} MB"


def _format_ram_mb(ram_mb: float) -> str:
    if ram_mb >= 1024:
        return f"{ram_mb / 1024:.2f} GB"
    return f"{ram_mb:.0f} MB"


def _format_write_rate(kbs: float) -> str:
    if kbs >= 1024.0:
        return f"{kbs / 1024.0:.2f} MB/s"
    return f"{kbs:.1f} KB/s"


class ScanWorker(QThread):
    scan_done = pyqtSignal(dict)

    def __init__(self, prev_writes: dict, prev_ts: float):
        super().__init__()
        self._prev_writes = dict(prev_writes)
        self._prev_ts = prev_ts

    def run(self):
        now = time.monotonic()
        dt = max(now - self._prev_ts, 0.2)

        # 1. C: disk usage
        try:
            c_usage = psutil.disk_usage("C:\\")
            c_info = {
                "total_gb": c_usage.total / (1024**3),
                "free_gb": c_usage.free / (1024**3),
                "used_gb": c_usage.used / (1024**3),
                "percent": c_usage.percent,
            }
        except Exception:
            c_info = {"total_gb": 0.0, "free_gb": 0.0, "used_gb": 0.0, "percent": 0.0}

        # 2. Process snapshot
        proc_map = {}
        new_writes = {}
        disk_writers = []
        total_write_kbs = 0.0

        for p in psutil.process_iter(
            ["pid", "name", "exe", "cmdline", "memory_info", "io_counters", "cwd"]
        ):
            try:
                info = p.info
                pid = info["pid"]
                name = info.get("name") or f"PID-{pid}"
                exe = info.get("exe") or ""
                cmdline_list = info.get("cmdline") or []
                cmdline = " ".join(cmdline_list) if cmdline_list else exe
                cwd = info.get("cwd") or ""
                mem_mb = (info["memory_info"].rss / (1024 * 1024)) if info.get("memory_info") else 0.0
                io = info.get("io_counters")
                write_bytes = io.write_bytes if io else 0
                new_writes[pid] = write_bytes
                prev_b = self._prev_writes.get(pid, write_bytes)
                delta_b = max(0, write_bytes - prev_b)
                write_kbs = (delta_b / 1024.0) / dt
                total_write_kbs += write_kbs

                category = _classify_process(name, cmdline, exe)
                on_c = exe.lower().startswith("c:\\") or cwd.lower().startswith("c:\\")

                entry = {
                    "pid": pid,
                    "name": name,
                    "exe": exe,
                    "cmdline": cmdline,
                    "cwd": cwd,
                    "ram_mb": mem_mb,
                    "write_bytes": write_bytes,
                    "write_kbs": write_kbs,
                    "category": category,
                    "on_c": on_c,
                }
                proc_map[pid] = entry

                if write_bytes >= 1024 * 1024 or write_kbs >= 10.0:
                    disk_writers.append(entry)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        # 3. Open listening TCP/UDP servers
        servers = []
        seen_keys = set()
        server_ram_pids = set()
        total_server_ram_mb = 0.0
        try:
            conns = psutil.net_connections(kind="inet")
        except Exception:
            conns = []

        for c in conns:
            if c.status != psutil.CONN_LISTEN:
                continue
            if not c.laddr:
                continue
            port = c.laddr.port
            addr = c.laddr.ip
            pid = c.pid or 0
            key = (pid, port)
            if key in seen_keys:
                continue
            seen_keys.add(key)

            pinfo = proc_map.get(
                pid,
                {
                    "pid": pid,
                    "name": "System" if pid in (0, 4) else f"PID {pid}",
                    "exe": "",
                    "cmdline": "",
                    "cwd": "",
                    "ram_mb": 0.0,
                    "write_bytes": 0,
                    "write_kbs": 0.0,
                    "category": "system",
                    "on_c": True,
                },
            )
            if pinfo["category"] in ("dev_server", "app") and pid not in server_ram_pids:
                server_ram_pids.add(pid)
                total_server_ram_mb += pinfo["ram_mb"]

            servers.append(
                {
                    "port": port,
                    "addr": addr,
                    **pinfo,
                }
            )

        # Sort servers: dev_server first, then app, then system; then by port
        order = {"dev_server": 0, "app": 1, "system": 2}
        servers.sort(key=lambda s: (order.get(s["category"], 9), s["port"]))

        # Sort disk writers by active write speed first, then total write bytes
        disk_writers.sort(
            key=lambda w: (w["write_kbs"] > 5.0, w["write_kbs"], w["write_bytes"]),
            reverse=True,
        )

        self.scan_done.emit(
            {
                "c_info": c_info,
                "servers": servers,
                "disk_writers": disk_writers[:40],
                "writes": new_writes,
                "total_write_kbs": total_write_kbs,
                "total_server_ram_mb": total_server_ram_mb,
                "ts": now,
            }
        )


class ServerWatchApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PortSentinel — مراقب السيرفرات والمنافذ وقرص C:")
        self.resize(1120, 700)
        self.setMinimumSize(780, 520)
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self._theme_mode = ui_theme.get_saved_theme()
        self._in_tray = False
        self._force_quit_from_tray = False

        self._prev_writes = {}
        self._prev_ts = time.monotonic()
        self._baseline_c_free_gb = None
        self._worker = None
        self._last_servers = []
        self._last_writers = []
        self._last_total_write_kbs = 0.0
        self._last_server_ram_mb = 0.0
        self._last_delta_mb = 0.0

        self._build_ui()
        self._apply_theme(self._theme_mode)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_now)
        self._timer.start(3000)

        self.refresh_now()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Header
        header = QFrame()
        header.setObjectName("Card")
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(14, 10, 14, 10)
        h_lay.setSpacing(10)

        logo_lbl = QLabel()
        logo_lbl.setFixedSize(36, 36)
        if LOGO_PATH.exists():
            pix = QPixmap(str(LOGO_PATH))
            logo_lbl.setPixmap(
                pix.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            logo_lbl.setText("🛡️")
            logo_lbl.setFont(QFont("Segoe UI", 18))
        h_lay.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        lbl_title = QLabel("PortSentinel")
        lbl_title.setObjectName("AccentTitle")
        lbl_sub = QLabel(
            "مراقب السيرفرات المفتوحة (Node / Vite / Python / XAMPP / SQL) والكتابة الحية على القرص C:"
        )
        lbl_sub.setObjectName("Subtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        h_lay.addLayout(title_col, 1)

        self.theme_switcher, self._sync_theme_ui = ui_theme.make_theme_switcher(
            on_change=self._apply_theme,
            initial_mode=self._theme_mode,
        )
        h_lay.addWidget(self.theme_switcher)

        self.btn_hide, self._tray = ui_theme.attach_tray_minimize(
            self,
            app_name="PortSentinel",
            icon_path=str(ICON_PATH) if ICON_PATH.exists() else None,
            on_hide=self._on_tray_hide,
            on_show=self._on_tray_show,
            on_quit=self._force_quit,
        )
        h_lay.addWidget(self.btn_hide)

        self.btn_refresh = QPushButton("🔄 تحديث الآن")
        self.btn_refresh.setObjectName("AccentBtn")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh_now)
        h_lay.addWidget(self.btn_refresh)
        layout.addWidget(header)

        # Top 3D KPI Bar (C: Space + Total Live Write + Total Server RAM + Dev/Total Counts)
        stats_card = QFrame()
        stats_card.setObjectName("Card")
        s_lay = QHBoxLayout(stats_card)
        s_lay.setContentsMargins(14, 10, 14, 10)
        s_lay.setSpacing(14)

        # C: disk bar
        c_col = QVBoxLayout()
        c_col.setSpacing(4)
        self.lbl_c_space = QLabel("مساحة C: الفارغة: — GB")
        self.lbl_c_space.setObjectName("StatValue")
        self.lbl_c_space.setStyleSheet("font-size: 14px; font-weight: 800; background: transparent; border: none;")
        self.c_bar = QProgressBar()
        self.c_bar.setRange(0, 100)
        self.lbl_c_delta = QLabel("التغيّر منذ فتح الأداة: 0.0 MB")
        self.lbl_c_delta.setObjectName("StatLabel")
        c_col.addWidget(self.lbl_c_space)
        c_col.addWidget(self.c_bar)
        c_col.addWidget(self.lbl_c_delta)
        s_lay.addLayout(c_col, 2)

        def _make_kpi(val_text: str, label_text: str, color: str):
            col = QVBoxLayout()
            col.setSpacing(2)
            v = QLabel(val_text)
            v.setObjectName("StatValue")
            v.setStyleSheet(f"color: {color}; font-size: 19px; font-weight: 800; background: transparent; border: none;")
            v.setAlignment(Qt.AlignmentFlag.AlignCenter)
            t = QLabel(label_text)
            t.setObjectName("StatLabel")
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(v)
            col.addWidget(t)
            return col, v

        # Total Live Disk Write KPI
        wr_col, self.lbl_total_write = _make_kpi("0.0 KB/s", "إجمالي الكتابة الآن", "#10b981")
        s_lay.addLayout(wr_col, 1)

        # Total Server RAM KPI
        ram_col, self.lbl_server_ram = _make_kpi("0 MB", "إجمالي رام السيرفرات", "#8b5cf6")
        s_lay.addLayout(ram_col, 1)

        # Dev servers count
        dev_col, self.lbl_dev_count = _make_kpi("0", "سيرفرات تطوير", "#f59e0b")
        s_lay.addLayout(dev_col, 1)

        # Total listening
        tot_col, self.lbl_tot_count = _make_kpi("0", "منافذ مفتوحة", "#38bdf8")
        s_lay.addLayout(tot_col, 1)

        layout.addWidget(stats_card)

        # Filter & Controls Bar
        ctrl = QHBoxLayout()
        ctrl.setSpacing(10)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 ابحث باسم البرنامج أو رقم البورت أو المسار...")
        self.search_input.textChanged.connect(self._apply_filters)
        ctrl.addWidget(self.search_input, 1)

        self.chk_hide_sys = QCheckBox("إخفاء خدمات ويندوز الأساسية")
        self.chk_hide_sys.setChecked(True)
        self.chk_hide_sys.toggled.connect(self._apply_filters)
        ctrl.addWidget(self.chk_hide_sys)

        self.chk_auto = QCheckBox("تحديث تلقائي (3ث)")
        self.chk_auto.setChecked(True)
        self.chk_auto.toggled.connect(self._toggle_auto)
        ctrl.addWidget(self.chk_auto)
        layout.addLayout(ctrl)

        # Tabs
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # Tab 1: Open Servers
        srv_tab = QWidget()
        srv_lay = QVBoxLayout(srv_tab)
        srv_lay.setContentsMargins(8, 8, 8, 8)
        self.srv_table = QTableWidget(0, 8)
        self.srv_table.setHorizontalHeaderLabels(
            ["البورت", "النوع", "البرنامج", "PID", "الرام", "كتابة/ث", "على C:؟", "الأمر / المشروع"]
        )
        self._configure_table(self.srv_table, SRV_COL_WIDTHS)
        self.srv_table.itemSelectionChanged.connect(self._update_buttons)
        srv_lay.addWidget(self.srv_table)
        self.tabs.addTab(srv_tab, "🌐 السيرفرات والمنافذ المفتوحة")

        # Tab 2: Heavy Disk Writers
        wr_tab = QWidget()
        wr_lay = QVBoxLayout(wr_tab)
        wr_lay.setContentsMargins(8, 8, 8, 8)
        self.wr_table = QTableWidget(0, 7)
        self.wr_table.setHorizontalHeaderLabels(
            ["البرنامج", "PID", "كتابة حالية (KB/s)", "إجمالي الكتابة", "الرام", "على C:؟", "المسار"]
        )
        self._configure_table(self.wr_table, WR_COL_WIDTHS)
        self.wr_table.itemSelectionChanged.connect(self._update_buttons)
        wr_lay.addWidget(self.wr_table)
        self.tabs.addTab(wr_tab, "💾 أكثر البرامج كتابة على الهارد (تأكل مساحة C:)")

        self.tabs.currentChanged.connect(self._on_tab_changed)

        # Action Buttons Footer
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.btn_stop = QPushButton("🛑 إيقاف السيرفر المحدد")
        self.btn_stop.setObjectName("DangerBtn")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_selected)

        self.btn_open_browser = QPushButton("🌐 فتح في المتصفح")
        self.btn_open_browser.setEnabled(False)
        self.btn_open_browser.clicked.connect(self.open_in_browser)

        self.btn_open_dir = QPushButton("📂 فتح مجلد البرنامج")
        self.btn_open_dir.setEnabled(False)
        self.btn_open_dir.clicked.connect(self.open_folder)

        self.lbl_status = QLabel("جاهز")
        self.lbl_status.setObjectName("Subtitle")

        foot.addWidget(self.btn_stop)
        foot.addWidget(self.btn_open_browser)
        foot.addWidget(self.btn_open_dir)
        foot.addStretch(1)
        foot.addWidget(self.lbl_status)
        layout.addLayout(foot)

    def _configure_table(self, table: QTableWidget, initial_widths: list[int]):
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.verticalHeader().setVisible(False)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setWordWrap(False)

        hdr = table.horizontalHeader()
        hdr.setMinimumSectionSize(56)
        hdr.setStretchLastSection(False)
        for col in range(table.columnCount()):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        for col, w in enumerate(initial_widths):
            table.setColumnWidth(col, w)
        table.setColumnWidth(len(initial_widths), LAST_COL_MIN_WIDTH)

    def _fit_last_column(self, table: QTableWidget):
        last_col = table.columnCount() - 1
        if last_col < 0:
            return
        vp_w = table.viewport().width()
        if vp_w <= 0:
            return
        other_sum = sum(table.columnWidth(c) for c in range(last_col))
        target = max(LAST_COL_MIN_WIDTH, vp_w - other_sum - 2)
        if table.columnWidth(last_col) != target:
            table.setColumnWidth(last_col, target)

    def _on_tab_changed(self, _index: int):
        self._fit_last_column(self.srv_table)
        self._fit_last_column(self.wr_table)
        self._update_buttons()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "srv_table"):
            self._fit_last_column(self.srv_table)
        if hasattr(self, "wr_table"):
            self._fit_last_column(self.wr_table)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, lambda: (self._fit_last_column(self.srv_table), self._fit_last_column(self.wr_table)))

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(
            ui_theme.get_pyqt_stylesheet(
                self._theme_mode,
                accent=ACCENT,
                accent_hover=ACCENT_HOVER,
                accent_lip=ACCENT_LIP,
            )
        )
        if hasattr(self, "_sync_theme_ui"):
            self._sync_theme_ui(self._theme_mode)
        self._update_kpi_colors()
        if self._last_servers or self._last_writers:
            self._apply_filters()

    def _update_kpi_colors(self):
        is_light = self._theme_mode == "light"
        kbs = self._last_total_write_kbs
        if kbs > 25 * 1024:
            wr_color = "#dc2626" if is_light else "#ef4444"
        elif kbs > 5 * 1024:
            wr_color = "#d97706" if is_light else "#f59e0b"
        else:
            wr_color = "#059669" if is_light else "#10b981"

        ram_color = "#7c3aed" if is_light else "#a78bfa"
        dev_color = "#d97706" if is_light else "#f59e0b"
        tot_color = "#0284c7" if is_light else "#38bdf8"

        self.lbl_total_write.setStyleSheet(
            f"color: {wr_color}; font-size: 19px; font-weight: 800; background: transparent; border: none;"
        )
        self.lbl_server_ram.setStyleSheet(
            f"color: {ram_color}; font-size: 19px; font-weight: 800; background: transparent; border: none;"
        )
        self.lbl_dev_count.setStyleSheet(
            f"color: {dev_color}; font-size: 19px; font-weight: 800; background: transparent; border: none;"
        )
        self.lbl_tot_count.setStyleSheet(
            f"color: {tot_color}; font-size: 19px; font-weight: 800; background: transparent; border: none;"
        )

        if self._last_delta_mb < -50:
            dc = "#dc2626" if is_light else "#f87171"
            self.lbl_c_delta.setStyleSheet(
                f"color: {dc}; font-weight: 700; font-size: 11px; background: transparent; border: none;"
            )
        else:
            dc = "#5C574F" if is_light else "#A1A1AA"
            self.lbl_c_delta.setStyleSheet(
                f"color: {dc}; font-size: 11px; background: transparent; border: none;"
            )

    def _on_tray_hide(self):
        self._in_tray = True
        self._timer.stop()

    def _on_tray_show(self):
        self._in_tray = False
        if self.chk_auto.isChecked():
            self._timer.start(3000)
        self.refresh_now()

    def _force_quit(self):
        self._force_quit_from_tray = True
        self._timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(1500)
        self.close()
        QApplication.quit()

    def _toggle_auto(self, checked: bool):
        if checked and not self._in_tray:
            self._timer.start(3000)
        else:
            self._timer.stop()

    def refresh_now(self):
        if self._worker is not None and self._worker.isRunning():
            return
        self._worker = ScanWorker(self._prev_writes, self._prev_ts)
        self._worker.scan_done.connect(self._on_scan_done)
        self._worker.start()

    def _on_scan_done(self, data: dict):
        self._prev_writes = data["writes"]
        self._prev_ts = data["ts"]
        self._last_servers = data["servers"]
        self._last_writers = data["disk_writers"]
        self._last_total_write_kbs = float(data.get("total_write_kbs", 0.0))
        self._last_server_ram_mb = float(data.get("total_server_ram_mb", 0.0))

        c = data["c_info"]
        if self._baseline_c_free_gb is None:
            self._baseline_c_free_gb = c["free_gb"]
        delta_mb = (c["free_gb"] - self._baseline_c_free_gb) * 1024.0
        self._last_delta_mb = delta_mb

        self.lbl_c_space.setText(
            f"قرص C: الفارغ {c['free_gb']:.2f} GB من {c['total_gb']:.1f} GB"
        )
        self.c_bar.setValue(int(c["percent"]))
        if c["free_gb"] < 10:
            self.c_bar.setStyleSheet("QProgressBar::chunk { background-color: #ef4444; border-radius: 6px; }")
        elif c["free_gb"] < 20:
            self.c_bar.setStyleSheet("QProgressBar::chunk { background-color: #f59e0b; border-radius: 6px; }")
        else:
            self.c_bar.setStyleSheet("QProgressBar::chunk { background-color: #10b981; border-radius: 6px; }")

        sign = "+" if delta_mb >= 0 else ""
        self.lbl_c_delta.setText(f"التغيّر منذ فتح الأداة: {sign}{delta_mb:.1f} MB")

        self.lbl_total_write.setText(_format_write_rate(self._last_total_write_kbs))
        self.lbl_server_ram.setText(_format_ram_mb(self._last_server_ram_mb))
        dev_cnt = sum(1 for s in self._last_servers if s["category"] == "dev_server")
        self.lbl_dev_count.setText(str(dev_cnt))
        self.lbl_tot_count.setText(str(len(self._last_servers)))
        self._update_kpi_colors()

        if not self._in_tray:
            self._apply_filters()
            self.lbl_status.setText(f"آخر تحديث: {time.strftime('%H:%M:%S')}")

    def _apply_filters(self):
        q = self.search_input.text().strip().lower()
        hide_sys = self.chk_hide_sys.isChecked()
        is_light = self._theme_mode == "light"

        port_fg = QColor("#0284c7" if is_light else "#38bdf8")
        dev_fg = QColor("#b45309" if is_light else "#fbbf24")
        warn_fg = QColor("#dc2626" if is_light else "#f87171")

        # Preserve selection PID
        sel_srv_pid, sel_srv_port = self._get_selected_server_key()

        # Populate servers table
        filtered_srv = []
        for s in self._last_servers:
            if hide_sys and s["category"] == "system":
                continue
            hay = f"{s['port']} {s['name']} {s['cmdline']} {s['exe']}".lower()
            if q and q not in hay:
                continue
            filtered_srv.append(s)

        self.srv_table.setUpdatesEnabled(False)
        self.srv_table.setRowCount(len(filtered_srv))
        reselect_row = -1
        for row, s in enumerate(filtered_srv):
            if (s["pid"], s["port"]) == (sel_srv_pid, sel_srv_port):
                reselect_row = row

            cat_label = {
                "dev_server": "⚡ سيرفر تطوير",
                "app": "🧩 برنامج",
                "system": "🪟 نظام",
            }.get(s["category"], "—")

            vals = [
                f":{s['port']}",
                cat_label,
                s["name"],
                str(s["pid"]),
                f"{s['ram_mb']:.1f} MB",
                _format_write_rate(s["write_kbs"]),
                "نعم (C:)" if s["on_c"] else "لا",
                s["cmdline"] or s["exe"] or "—",
            ]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, s)
                    item.setForeground(port_fg)
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                elif col == 1 and s["category"] == "dev_server":
                    item.setForeground(dev_fg)
                elif col == 6 and s["on_c"]:
                    item.setForeground(warn_fg)
                elif col == 7:
                    item.setToolTip(text)
                self.srv_table.setItem(row, col, item)

        if reselect_row >= 0:
            self.srv_table.selectRow(reselect_row)
        self.srv_table.setUpdatesEnabled(True)

        # Populate disk writers table
        filtered_wr = []
        for w in self._last_writers:
            if hide_sys and w["category"] == "system":
                continue
            hay = f"{w['name']} {w['exe']} {w['cmdline']}".lower()
            if q and q not in hay:
                continue
            filtered_wr.append(w)

        self.wr_table.setUpdatesEnabled(False)
        self.wr_table.setRowCount(len(filtered_wr))
        for row, w in enumerate(filtered_wr):
            vals = [
                w["name"],
                str(w["pid"]),
                _format_write_rate(w["write_kbs"]),
                _format_mb(w["write_bytes"]),
                f"{w['ram_mb']:.1f} MB",
                "نعم (C:)" if w["on_c"] else "لا",
                w["exe"] or w["cmdline"] or "—",
            ]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, w)
                elif col == 2 and w["write_kbs"] > 100:
                    item.setForeground(warn_fg)
                elif col == 6:
                    item.setToolTip(text)
                self.wr_table.setItem(row, col, item)
        self.wr_table.setUpdatesEnabled(True)

        self._update_buttons()

    def _get_selected_server_key(self):
        row = self.srv_table.currentRow()
        if row < 0:
            return (None, None)
        it = self.srv_table.item(row, 0)
        if not it:
            return (None, None)
        d = it.data(Qt.ItemDataRole.UserRole)
        return (d["pid"], d["port"]) if d else (None, None)

    def _get_active_selected(self):
        if self.tabs.currentIndex() == 0:
            row = self.srv_table.currentRow()
            if row >= 0 and self.srv_table.item(row, 0):
                return self.srv_table.item(row, 0).data(Qt.ItemDataRole.UserRole), True
        else:
            row = self.wr_table.currentRow()
            if row >= 0 and self.wr_table.item(row, 0):
                return self.wr_table.item(row, 0).data(Qt.ItemDataRole.UserRole), False
        return None, False

    def _update_buttons(self):
        data, is_srv = self._get_active_selected()
        if not data:
            self.btn_stop.setEnabled(False)
            self.btn_open_browser.setEnabled(False)
            self.btn_open_dir.setEnabled(False)
            return
        is_protected = (data["name"] or "").lower() in PROTECTED_SYSTEM_PROCS or data["pid"] in (0, 4)
        self.btn_stop.setEnabled(not is_protected)
        self.btn_open_browser.setEnabled(is_srv and bool(data.get("port")))
        self.btn_open_dir.setEnabled(bool(data.get("exe") or data.get("cwd")))

    def stop_selected(self):
        data, _ = self._get_active_selected()
        if not data:
            return
        pid = data["pid"]
        name = data["name"]
        if (name or "").lower() in PROTECTED_SYSTEM_PROCS or pid in (0, 4):
            QMessageBox.warning(self, "محمي", "لا يمكن إيقاف عمليات نظام ويندوز الأساسية.")
            return

        ans = QMessageBox.question(
            self,
            "تأكيد إيقاف السيرفر",
            f"هل تريد إيقاف العملية التالية؟\n\nالبرنامج: {name}\nPID: {pid}\n{data.get('cmdline', '')[:160]}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        try:
            proc = psutil.Process(pid)
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except psutil.TimeoutExpired:
                proc.kill()
            self.lbl_status.setText(f"تم إيقاف {name} (PID {pid}) بنجاح")
            QTimer.singleShot(400, self.refresh_now)
        except psutil.NoSuchProcess:
            self.lbl_status.setText("العملية متوقفة بالفعل")
            self.refresh_now()
        except psutil.AccessDenied:
            QMessageBox.warning(
                self,
                "صلاحيات مطلوبة",
                f"لم نتمكن من إيقاف {name} لأنه يعمل بصلاحيات مسؤول (Administrator).",
            )
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذّر إيقاف العملية:\n{e}")

    def open_in_browser(self):
        data, is_srv = self._get_active_selected()
        if data and is_srv and data.get("port"):
            webbrowser.open(f"http://127.0.0.1:{data['port']}")

    def open_folder(self):
        data, _ = self._get_active_selected()
        if not data:
            return
        target = data.get("cwd") or (str(Path(data["exe"]).parent) if data.get("exe") else "")
        if target and os.path.isdir(target):
            subprocess.Popen(["explorer", target], creationflags=CREATE_NO_WINDOW)
        else:
            QMessageBox.information(self, "غير متاح", "المجلد غير متاح لهذه العملية.")

    def closeEvent(self, event):
        self._timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(1500)
        if getattr(self, "_tray", None) is not None:
            self._tray.hide()
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemStudio.PortSentinel.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("PortSentinel")
    app.setOrganizationName("PortSentinel")
    win = ServerWatchApp()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
