import os
import sys
import csv
import datetime
import subprocess
from pathlib import Path
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTabWidget, QFrame, QGridLayout, QComboBox, QProgressBar, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog, QSpinBox,
    QCheckBox, QSlider, QSpacerItem, QSizePolicy, QMenu, QApplication, QLineEdit,
    QTextEdit, QSystemTrayIcon
)
from PyQt6.QtCore import Qt, pyqtSlot, QTimer, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QFont, QIcon, QColor, QAction, QPixmap

from utils import (
    format_bytes, format_speed, bytes_to_mb, mb_to_bytes,
    generate_app_icon, set_windows_autostart, check_windows_autostart
)
from database import Database
from tracker import NetworkTrackerWorker, get_network_interfaces
from process_monitor import ProcessNetworkMonitor
from system_monitor import SystemNetworkMonitor
from dont_hack_me_runner import SecurityScanWorker
from tools import ui_theme
from ui.styles import DARK_THEME, LIGHT_THEME, RGB_THEME
from ui.chart_widget import RealtimeSpeedChart
from ui.floating_widget import FloatingWidget
from ui.tray_icon import SystemTrayManager
from ui.ai_report_dialog import AIReportDialog

class MainWindow(QMainWindow):
    """النافذة الرئيسية لتطبيق PulseNet & Don't Hack Me Pro"""
    
    APP_NAME = "PulseNet"
    BASE_DIR = Path(__file__).resolve().parent.parent

    def __init__(self, db: Database, tracker: NetworkTrackerWorker):
        super().__init__()
        self.db = db
        self.tracker = tracker
        self._force_quit = False
        self._ui_paused = False
        self._data_saver_alerted_pids = set()

        db_theme = self.db.get_setting("app_theme", "")
        if db_theme == "rgb":
            self.current_theme = "rgb"
        else:
            self.current_theme = ui_theme.get_saved_theme()
        
        self.setWindowTitle("PulseNet — مراقب سرعة واستهلاك الإنترنت [Kareem Khaled]")
        self.resize(1100, 740)
        self.setMinimumSize(920, 620)
        
        # تعيين أيقونة PulseNet
        pulsenet_ico = self.BASE_DIR / "tools" / "icons" / "pulsenet.ico"
        icon_ico = self.BASE_DIR / "icon.ico"
        if pulsenet_ico.exists():
            self._app_icon = QIcon(str(pulsenet_ico))
        elif icon_ico.exists():
            self._app_icon = QIcon(str(icon_ico))
        else:
            self._app_icon = generate_app_icon(128)
        self.setWindowIcon(self._app_icon)
            
        # أنيميشن البداية والدخول (Smooth Fade-In Entrance Animation)
        self.setWindowOpacity(0.0)
        self._fade_animation = QPropertyAnimation(self, b"windowOpacity")
        self._fade_animation.setDuration(420)
        self._fade_animation.setStartValue(0.0)
        self._fade_animation.setEndValue(1.0)
        self._fade_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_animation.start()
        
        # تحميل الإعدادات
        self.minimize_to_tray_on_close = self.db.get_setting("minimize_on_close", "1") == "1"
        self.daily_quota_mb = float(self.db.get_setting("daily_quota_mb", "5000"))
        self.quota_alerts_enabled = self.db.get_setting("quota_alerts_enabled", "1") == "1"
        self.data_saver_mode = self.db.get_setting("data_saver_mode", "0") == "1"
        
        # إنشاء الودجت العائم وأيقونة شريط المهام
        self.floating_widget = FloatingWidget(theme_mode=self.current_theme)
        self.tray_manager = SystemTrayManager(self)
        self.tray_manager.setIcon(self._app_icon)
        self.tray_manager.setToolTip("PulseNet — مراقب سرعة واستهلاك الإنترنت")
        self.tray_manager.show()
        
        # ضبط إعدادات الودجت العائم
        self._init_floating_widget_settings()
        
        # محركات الرصد الخلفية (مع تمرير قاعدة البيانات لحفظ استهلاك كل تطبيق يومياً)
        self.proc_monitor = ProcessNetworkMonitor(db=self.db, parent=self, update_interval=2.0)
        self.sys_monitor = SystemNetworkMonitor(parent=self, update_interval=2.5)
        self.raw_proc_list = []
        self.last_stats_data = {}
        self.last_vitals_data = {}
        self.current_ping_ms = 45.0
        
        # عامل فحص الأمان
        self.active_scan_worker = None
        
        # إعداد الواجهة
        self._setup_ui()
        self._connect_signals()
        
        # تطبيق الثيم المحفوظ
        self._apply_theme(self.current_theme, save=False)
        
        if self.quota_alerts_enabled:
            self.tracker.set_daily_quota(self.daily_quota_mb)
        else:
            self.tracker.set_daily_quota(0)
            
        self.refresh_adapters()
        self.load_history_table()
        
        # مؤقت التحديث التلقائي الدوري لسجل الاستهلاك (كل دقيقتين)
        self.history_auto_timer = QTimer(self)
        self.history_auto_timer.timeout.connect(self.load_history_table)
        self.history_auto_timer.start(120000)
        
        self.proc_monitor.start()
        self.sys_monitor.start()

    def _compute_default_floating_pos(self):
        screen = QApplication.primaryScreen()
        fw_w = max(self.floating_widget.sizeHint().width(), 190)
        fw_h = max(self.floating_widget.sizeHint().height(), 64)
        if screen:
            avail = screen.availableGeometry()
            pos_x = avail.right() - fw_w - 22
            pos_y = avail.bottom() - fw_h - 22
            return pos_x, pos_y
        return 1000, 620

    def _init_floating_widget_settings(self):
        show_floating = self.db.get_setting("show_floating", "1") == "1"
        raw_x = self.db.get_setting("floating_x", "")
        raw_y = self.db.get_setting("floating_y", "")
        use_default = (not raw_x or not raw_y)
        pos_x, pos_y = self._compute_default_floating_pos()
        if not use_default:
            try:
                sx, sy = int(raw_x), int(raw_y)
                # Replace old top-left hardcoded default (120, 120) so it never covers tabs
                if not (sx == 120 and sy == 120):
                    pos_x, pos_y = sx, sy
            except ValueError:
                pass
        screen = QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            fw_w = max(self.floating_widget.sizeHint().width(), 190)
            fw_h = max(self.floating_widget.sizeHint().height(), 64)
            pos_x = max(avail.left() + 8, min(pos_x, avail.right() - fw_w - 8))
            pos_y = max(avail.top() + 8, min(pos_y, avail.bottom() - fw_h - 8))
        self.floating_widget.move(pos_x, pos_y)
        if show_floating:
            self.floating_widget.show()
        else:
            self.floating_widget.hide()

    def _setup_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        
        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(18, 14, 18, 14)
        root_layout.setSpacing(12)
        
        # 1. شريط الرأس الفاخر (Clean 2-row responsive Studio Header)
        header_frame = QFrame()
        header_frame.setObjectName("header_bar")
        header_frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        header_vbox = QVBoxLayout(header_frame)
        header_vbox.setContentsMargins(10, 6, 10, 6)
        header_vbox.setSpacing(8)

        # Row 1: Brand + 3D Theme Switch + Hide to Tray
        row_top = QHBoxLayout()
        row_top.setSpacing(10)

        logo_label = QLabel()
        logo_label.setFixedSize(38, 38)
        logo_label.setStyleSheet("background: transparent; border: none;")
        pulsenet_logo = self.BASE_DIR / "logos" / "PulseNet.png"
        icon_png = self.BASE_DIR / "icon.png"
        logo_png = self.BASE_DIR / "logo.png"
        chosen_logo = pulsenet_logo if pulsenet_logo.exists() else (icon_png if icon_png.exists() else logo_png)
        if chosen_logo.exists():
            pix = QPixmap(str(chosen_logo))
            logo_label.setPixmap(pix.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            logo_label.setText("⚡")
            logo_label.setFont(QFont("Segoe UI", 18))
        row_top.addWidget(logo_label)

        brand_box = QVBoxLayout()
        brand_box.setSpacing(1)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        app_title = QLabel("PulseNet")
        app_title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        app_title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

        edition_badge = QLabel("PRO VIP")
        edition_badge.setProperty("class", "vip-badge")
        edition_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        title_row.addWidget(app_title)
        title_row.addWidget(edition_badge)
        title_row.addStretch()

        license_sub = QLabel("👑 Kareem Khaled • Lifetime VIP")
        license_sub.setProperty("class", "license-sub")
        license_sub.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

        brand_box.addLayout(title_row)
        brand_box.addWidget(license_sub)
        row_top.addLayout(brand_box, stretch=1)

        # Explicit 3D segmented theme switch: [🌙 داكن] [☀️ أوف وايت] [🌈 نيون]
        theme_seg = QFrame()
        theme_seg.setObjectName("ThemeSegment")
        t_lay = QHBoxLayout(theme_seg)
        t_lay.setContentsMargins(2, 2, 2, 2)
        t_lay.setSpacing(3)

        self.btn_theme_dark = QPushButton("🌙 داكن")
        self.btn_theme_dark.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme_dark.setToolTip("الوضع الليلي (Obsidian Charcoal)")
        self.btn_theme_dark.clicked.connect(lambda: self._apply_theme("dark", save=True))

        self.btn_theme_light = QPushButton("☀️ أوف وايت")
        self.btn_theme_light.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme_light.setToolTip("الوضع الفاتح المريح (Warm Ivory Off-White)")
        self.btn_theme_light.clicked.connect(lambda: self._apply_theme("light", save=True))

        self.btn_theme_rgb = QPushButton("🌈 نيون")
        self.btn_theme_rgb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme_rgb.setToolTip("نمط الجيمينج النيون (Cyberpunk RGB)")
        self.btn_theme_rgb.clicked.connect(lambda: self._apply_theme("rgb", save=True))

        t_lay.addWidget(self.btn_theme_dark)
        t_lay.addWidget(self.btn_theme_light)
        t_lay.addWidget(self.btn_theme_rgb)
        row_top.addWidget(theme_seg)

        self.btn_hide_tray = QPushButton("🫥 إخفاء")
        self.btn_hide_tray.setProperty("class", "btn-secondary")
        self.btn_hide_tray.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hide_tray.setToolTip("إخفاء الواجهة وإيقاف رسم المخطط مؤقتاً لتوفير الرام مع استمرار المراقبة")
        self.btn_hide_tray.clicked.connect(self.hide_to_tray)
        row_top.addWidget(self.btn_hide_tray)

        header_vbox.addLayout(row_top)

        # Row 2: Ping Badge + Adapter Picker + AI Report + Floating Widget
        row_bot = QHBoxLayout()
        row_bot.setSpacing(8)

        self.ping_badge = QLabel("📶 Ping: 45 ms • 1.1.1.1")
        self.ping_badge.setObjectName("ping_badge")
        self.ping_badge.setToolTip("يتم قياس زمن الاستجابة إلى أقرب خوادم Cloudflare العالمية (1.1.1.1)")
        self.ping_badge.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        row_bot.addWidget(self.ping_badge)

        self.adapter_combo = QComboBox()
        self.adapter_combo.setMinimumWidth(160)
        self.adapter_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.adapter_combo.setMaximumWidth(290)
        self.adapter_combo.currentIndexChanged.connect(self._on_adapter_changed)
        row_bot.addWidget(self.adapter_combo)

        row_bot.addStretch(1)

        btn_ai_report = QPushButton("🤖 تقرير الذكاء الاصطناعي")
        btn_ai_report.setObjectName("AccentBtn")
        btn_ai_report.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ai_report.clicked.connect(self.open_ai_report)
        row_bot.addWidget(btn_ai_report)

        self.toggle_float_btn = QPushButton("🪟 الودجت العائم")
        self.toggle_float_btn.setProperty("class", "btn-secondary")
        self.toggle_float_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_float_btn.clicked.connect(self.toggle_floating_widget)
        row_bot.addWidget(self.toggle_float_btn)

        header_vbox.addLayout(row_bot)
        root_layout.addWidget(header_frame)
        
        # 2. ألسنة التبويب الرئيسية (Tabs)
        self.tabs = QTabWidget()
        
        self.tab_dashboard = QWidget()
        self.tab_processes = QWidget()
        self.tab_dont_hack_me = QWidget()
        self.tab_history = QWidget()
        self.tab_settings = QWidget()
        
        self._build_dashboard_tab()
        self._build_processes_tab()
        self._build_dont_hack_me_tab()
        self._build_history_tab()
        self._build_settings_tab()
        
        self.tabs.addTab(self.tab_dashboard, "📊 لوحة التحكم")
        self.tabs.setTabToolTip(0, "لوحة التحكم ومخطط السرعة المباشر (بورصة النت)")
        self.tabs.addTab(self.tab_processes, "🌐 استهلاك البرامج")
        self.tabs.setTabToolTip(1, "استهلاك البرامج والعمليات النشطة (Processes)")
        self.tabs.addTab(self.tab_dont_hack_me, "🛡️ درع الحماية")
        self.tabs.setTabToolTip(2, "درع الحماية المتكامل (Don't Hack Me Pro)")
        self.tabs.addTab(self.tab_history, "📅 السجل اليومي")
        self.tabs.setTabToolTip(3, "سجل الاستهلاك اليومي والشهري وتفاصيل البرامج")
        self.tabs.addTab(self.tab_settings, "⚙️ الإعدادات")
        self.tabs.setTabToolTip(4, "الإعدادات والتخصيص والحد اليومي")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        
        root_layout.addWidget(self.tabs, stretch=1)

    def _on_tab_changed(self, index: int):
        widget = self.tabs.widget(index)
        if widget is self.tab_processes:
            self.filter_and_render_processes()
        elif widget is self.tab_dashboard:
            self.chart.update()

    # ------------------ تبويب لوحة التحكم ومخطط السرعة المفضل ------------------
    def _build_dashboard_tab(self):
        layout = QVBoxLayout(self.tab_dashboard)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)
        
        # 1. شبكة البطاقات الإحصائية الأربع
        cards_grid = QGridLayout()
        cards_grid.setSpacing(12)
        cards_grid.setColumnStretch(0, 1)
        cards_grid.setColumnStretch(1, 1)
        
        self.card_dl = self._create_stat_card("⬇️ سرعة التحميل اللحظية", "0.0 KB/s", "download-accent")
        self.card_ul = self._create_stat_card("⬆️ سرعة الرفع اللحظية", "0.0 KB/s", "upload-accent")
        self.card_today = self._create_stat_card("📆 استهلاك اليوم الإجمالي", "0.0 MB", "total-accent")
        self.card_session = self._create_stat_card("⏱️ استهلاك الجلسة الحالية", "0.0 MB", "")
        
        cards_grid.addWidget(self.card_dl, 0, 0)
        cards_grid.addWidget(self.card_ul, 0, 1)
        cards_grid.addWidget(self.card_today, 1, 0)
        cards_grid.addWidget(self.card_session, 1, 1)
        layout.addLayout(cards_grid)
        
        # 2. شريط استهلاك الحد اليومي + وضع توفير الباقة
        quota_row = QHBoxLayout()
        quota_box = QVBoxLayout()
        quota_header = QHBoxLayout()
        self.quota_label = QLabel(f"مؤشر استهلاك الحد اليومي ({self.daily_quota_mb:.0f} MB)")
        self.quota_label.setProperty("class", "card-subtext")
        self.quota_percent_label = QLabel("0%")
        self.quota_percent_label.setProperty("class", "section-accent")
        self.quota_percent_label.setStyleSheet("font-size: 11px; font-weight: bold; background: transparent; border: none;")
        quota_header.addWidget(self.quota_label)
        quota_header.addStretch()
        quota_header.addWidget(self.quota_percent_label)
        
        self.quota_progress = QProgressBar()
        self.quota_progress.setRange(0, 100)
        self.quota_progress.setValue(0)
        self.quota_progress.setTextVisible(False)
        quota_box.addLayout(quota_header)
        quota_box.addWidget(self.quota_progress)
        quota_row.addLayout(quota_box, stretch=3)
        
        # زر وضع توفير الباقة الواضح
        self.btn_toggle_saver = QPushButton("🛡️ وضع التوفير: معطل")
        self.btn_toggle_saver.setToolTip("وضع التوفير يراقب التحميلات المفاجئة في الخلفية ويحذرك فوراً عند سحب أكثر من 50 ميجابايت")
        self.btn_toggle_saver.setProperty("class", "btn-secondary")
        self.btn_toggle_saver.clicked.connect(self.toggle_data_saver)
        self._update_saver_button_ui()
        quota_row.addWidget(self.btn_toggle_saver, stretch=1)
        
        layout.addLayout(quota_row)
        
        # 3. مخطط السرعة الحي المفضل (بورصة النت - Realtime Speed Chart)
        chart_header = QHBoxLayout()
        chart_title = QLabel("📈 مخطط نشاط وتدفق السرعة المباشر (آخر 60 ثانية)")
        chart_title.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        chart_title.setProperty("class", "section-accent")
        chart_header.addWidget(chart_title)
        chart_header.addStretch()
        layout.addLayout(chart_header)
        
        self.chart = RealtimeSpeedChart(max_points=60)
        layout.addWidget(self.chart, stretch=1)
        
        # 4. شريط استهلاك موارد الجهاز السريع (CPU & RAM)
        vitals_bar = QHBoxLayout()
        vitals_bar.setSpacing(15)
        
        self.lbl_cpu_vital = QLabel("💻 استهلاك المعالج CPU: 0%")
        self.lbl_cpu_vital.setProperty("class", "card-subtext")
        
        self.lbl_ram_vital = QLabel("🧠 استهلاك الذاكرة RAM: 0%")
        self.lbl_ram_vital.setProperty("class", "card-subtext")
        
        vitals_bar.addWidget(self.lbl_cpu_vital)
        vitals_bar.addWidget(self.lbl_ram_vital)
        vitals_bar.addStretch()
        
        btn_reset_sess = QPushButton("🔄 تصفير عداد الجلسة")
        btn_reset_sess.setProperty("class", "btn-secondary")
        btn_reset_sess.clicked.connect(self.reset_session)
        vitals_bar.addWidget(btn_reset_sess)
        
        layout.addLayout(vitals_bar)

    def _create_stat_card(self, title: str, default_val: str, accent_class: str) -> QFrame:
        card = QFrame()
        card.setProperty("class", "stat-card")
        card.setMinimumHeight(104)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        
        l = QVBoxLayout(card)
        l.setContentsMargins(14, 10, 14, 10)
        l.setSpacing(3)
        
        t = QLabel(title)
        t.setProperty("class", "card-title")
        
        v = QLabel(default_val)
        v.setProperty("class", f"card-value {accent_class}".strip())
        v.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        v.setStyleSheet("direction: ltr; background: transparent; border: none;")
        v.setAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)
        
        s = QLabel("أعلى سرعة: 0.0 KB/s")
        s.setProperty("class", "card-subtext")
        
        l.addWidget(t)
        l.addWidget(v)
        l.addWidget(s)
        
        card.val_label = v
        card.sub_label = s
        return card

    # ------------------ تبويب استهلاك البرامج (Processes) ------------------
    def _build_processes_tab(self):
        layout = QVBoxLayout(self.tab_processes)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        
        # شريط توضيحي وتنبيه ذكي
        info_frame = QFrame()
        info_frame.setProperty("class", "fx-card")
        info_layout = QHBoxLayout(info_frame)
        info_layout.setContentsMargins(8, 4, 8, 4)
        
        self.proc_count_label = QLabel("جاري فحص التطبيقات النشطة...")
        self.proc_count_label.setProperty("class", "section-accent")
        
        proc_hint = QLabel("💡 PID = رقم العملية | اختر 'الأكثر تحميلاً' لعرض البرامج التي تنزل ملفات")
        proc_hint.setProperty("class", "card-subtext")
        
        info_layout.addWidget(self.proc_count_label)
        info_layout.addStretch()
        info_layout.addWidget(proc_hint)
        layout.addWidget(info_frame)
        
        # شريط أدوات الفرز والبحث (صفين لمنع التزاحم والقص)
        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        
        self.search_proc_input = QLineEdit()
        self.search_proc_input.setObjectName("search_proc")
        self.search_proc_input.setPlaceholderText("🔍 ابحث باسم البرنامج (مثل chrome, discord, telegram, womic)...")
        self.search_proc_input.textChanged.connect(self.filter_and_render_processes)
        search_row.addWidget(self.search_proc_input, stretch=1)
        
        btn_kill = QPushButton("⛔ إنهاء البرنامج")
        btn_kill.setProperty("class", "btn-danger")
        btn_kill.clicked.connect(self.kill_selected_process)
        search_row.addWidget(btn_kill)
        layout.addLayout(search_row)
        
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(6)
        
        self.current_sort_mode = "total_rate"
        
        self.btn_sort_total = QPushButton("⚡ الأعلى إجمالياً")
        self.btn_sort_total.setProperty("class", "filter-pill filter-pill-active")
        self.btn_sort_total.clicked.connect(lambda: self._set_sort_mode("total_rate", self.btn_sort_total))
        filter_bar.addWidget(self.btn_sort_total)
        
        self.btn_sort_dl = QPushButton("⬇️ الأكثر تحميلاً")
        self.btn_sort_dl.setProperty("class", "filter-pill")
        self.btn_sort_dl.clicked.connect(lambda: self._set_sort_mode("download_rate", self.btn_sort_dl))
        filter_bar.addWidget(self.btn_sort_dl)
        
        self.btn_sort_ul = QPushButton("⬆️ الأكثر رفعاً")
        self.btn_sort_ul.setProperty("class", "filter-pill")
        self.btn_sort_ul.clicked.connect(lambda: self._set_sort_mode("upload_rate", self.btn_sort_ul))
        filter_bar.addWidget(self.btn_sort_ul)
        
        self.btn_sort_cum = QPushButton("📦 الأكثر استهلاكاً بالجلسة")
        self.btn_sort_cum.setProperty("class", "filter-pill")
        self.btn_sort_cum.clicked.connect(lambda: self._set_sort_mode("cumulative_total", self.btn_sort_cum))
        filter_bar.addWidget(self.btn_sort_cum)
        
        filter_bar.addStretch()
        
        self.chk_hide_idle = QCheckBox("⚡ المستهلكة الآن فقط")
        self.chk_hide_idle.setToolTip("إخفاء البرامج المفتوحة التي لا تسحب أي سرعة في هذه اللحظة (0 B/s)")
        self.chk_hide_idle.setChecked(False)
        self.chk_hide_idle.toggled.connect(self.filter_and_render_processes)
        filter_bar.addWidget(self.chk_hide_idle)
        
        layout.addLayout(filter_bar)
        
        # جدول البرامج
        self.proc_table = QTableWidget()
        self.proc_table.setColumnCount(7)
        self.proc_table.setHorizontalHeaderLabels([
            "اسم البرنامج 📱",
            "معرف العملية (PID) 🔢",
            "سرعة التحميل ⬇️",
            "سرعة الرفع ⬆️",
            "السرعة الإجمالية ⚡",
            "استهلاك الجلسة 📦",
            "الاتصالات المفتوحة 🌐"
        ])
        header = self.proc_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 7):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
            
        self.proc_table.verticalHeader().setVisible(False)
        self.proc_table.setAlternatingRowColors(True)
        self.proc_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.proc_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.proc_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.proc_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.proc_table.customContextMenuRequested.connect(self._show_proc_context_menu)
        
        layout.addWidget(self.proc_table)

    def _set_sort_mode(self, mode: str, btn: QPushButton):
        self.current_sort_mode = mode
        for b in [self.btn_sort_total, self.btn_sort_dl, self.btn_sort_ul, self.btn_sort_cum]:
            b.setProperty("class", "filter-pill")
            b.style().unpolish(b)
            b.style().polish(b)
            
        btn.setProperty("class", "filter-pill filter-pill-active")
        btn.style().unpolish(btn)
        btn.style().polish(btn)
        self.filter_and_render_processes()

    # ------------------ تبويب درع الحماية (Don't Hack Me Pro) ------------------
    def _build_dont_hack_me_tab(self):
        layout = QVBoxLayout(self.tab_dont_hack_me)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)
        
        # بانر العنوان
        banner = QFrame()
        banner.setProperty("class", "stat-card")
        b_layout = QHBoxLayout(banner)
        
        b_info = QVBoxLayout()
        t = QLabel("🛡️ درع الحماية المتكامل - Don't Hack Me Pro")
        t.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        t.setProperty("class", "section-accent")
        sub = QLabel("فحص العمليات الخفية، تدقيق برامج وتحديثات النظام، واكتشاف محاولات الاختراق والمنافذ المريبة")
        sub.setProperty("class", "card-subtext")
        b_info.addWidget(t)
        b_info.addWidget(sub)
        b_layout.addLayout(b_info)
        b_layout.addStretch()
        
        self.lbl_scan_status = QLabel("● النظام جاهز للفحص")
        self.lbl_scan_status.setProperty("class", "status-pill")
        b_layout.addWidget(self.lbl_scan_status)
        layout.addWidget(banner)
        
        # أزرار إجراءات الفحص المدمجة (شبكة 2x2 لمنع القص)
        actions_frame = QFrame()
        actions_frame.setProperty("class", "stat-card")
        af_layout = QGridLayout(actions_frame)
        af_layout.setSpacing(10)
        
        btn_quick_sec = QPushButton("⚡ فحص أمان الاتصال السريع")
        btn_quick_sec.setObjectName("AccentBtn")
        btn_quick_sec.clicked.connect(lambda: self._start_security_scan("quick_security"))
        af_layout.addWidget(btn_quick_sec, 0, 0)
        
        btn_task_scan = QPushButton("🔍 فحص العمليات الخفية (TaskScanner)")
        btn_task_scan.setProperty("class", "btn-secondary")
        btn_task_scan.clicked.connect(lambda: self._start_security_scan("task_scanner"))
        af_layout.addWidget(btn_task_scan, 0, 1)
        
        btn_drivers = QPushButton("⚙️ تدقيق تعريفات الهاردوير (Drivers)")
        btn_drivers.setProperty("class", "btn-secondary")
        btn_drivers.clicked.connect(lambda: self._start_security_scan("drivers_audit"))
        af_layout.addWidget(btn_drivers, 1, 0)
        
        btn_apps = QPushButton("📦 فحص برامج التنظيف والتحديثات")
        btn_apps.setProperty("class", "btn-secondary")
        btn_apps.clicked.connect(lambda: self._start_security_scan("apps_audit"))
        af_layout.addWidget(btn_apps, 1, 1)
        
        layout.addWidget(actions_frame)
        
        # شاشة عرض النتائج والمخرجات الحية
        self.scan_console = QTextEdit()
        self.scan_console.setObjectName("scan_console")
        self.scan_console.setReadOnly(True)
        self.scan_console.setPlaceholderText("اختر أحد الفحوصات بالأعلى لبدء الفحص وعرض التقرير الأمني المباشر هنا...")
        layout.addWidget(self.scan_console, stretch=1)
        
        # أزرار التفاعل مع تقرير الفحص والذكاء الاصطناعي
        console_actions = QHBoxLayout()
        
        btn_copy_ai = QPushButton("📋 نسخ التقرير للذكاء الاصطناعي (Copy for AI)")
        btn_copy_ai.setObjectName("AccentBtn")
        btn_copy_ai.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy_ai.clicked.connect(self.copy_scan_report_for_ai)
        console_actions.addWidget(btn_copy_ai)
        
        btn_open_file = QPushButton("📂 فتح ملف الفحص الكامل (.txt)")
        btn_open_file.setProperty("class", "btn-secondary")
        btn_open_file.clicked.connect(self.open_scan_file)
        console_actions.addWidget(btn_open_file)
        
        console_actions.addStretch()
        
        btn_clear_log = QPushButton("🧹 مسح الشاشة")
        btn_clear_log.setProperty("class", "btn-secondary")
        btn_clear_log.clicked.connect(self.scan_console.clear)
        console_actions.addWidget(btn_clear_log)
        
        layout.addLayout(console_actions)

    def _start_security_scan(self, action_name: str):
        if self.active_scan_worker and self.active_scan_worker.isRunning():
            QMessageBox.information(self, "تنبيه", "هناك فحص قيد التشغيل بالفعل، يرجى الانتظار لحين اكتماله.")
            return
            
        self.scan_console.clear()
        self.lbl_scan_status.setText("⏳ جاري الفحص...")
        self.lbl_scan_status.setStyleSheet("background-color: #854d0e; color: #fef08a; padding: 4px 10px; border-radius: 8px;")
        
        self.active_scan_worker = SecurityScanWorker(action_name, parent=self)
        self.active_scan_worker.output_line.connect(self._on_scan_output)
        self.active_scan_worker.scan_completed.connect(self._on_scan_completed)
        self.active_scan_worker.start()

    def _on_scan_output(self, line: str):
        self.scan_console.append(line)

    def _on_scan_completed(self, success: bool, msg: str):
        self.lbl_scan_status.setText("✅ اكتمل الفحص" if success else "❌ حدث خطأ")
        self.lbl_scan_status.setStyleSheet(
            "background-color: #064e3b; color: #34d399; padding: 4px 10px; border-radius: 8px;"
            if success else
            "background-color: #7f1d1d; color: #fecaca; padding: 4px 10px; border-radius: 8px;"
        )

    def copy_scan_report_for_ai(self):
        text = self.scan_console.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "تنبيه", "يرجى تشغيل أحد الفحوصات أولاً لعرض التقرير ثم نسخه.")
            return
            
        ai_prompt = (
            "مرحباً، لقد قمت بفحص أمان جهازي عبر أداة Don't Hack Me Pro، وهذا هو تقرير الفحص التفصيلي للعمليات والاتصالات النشطة:\n\n"
            "```\n"
            f"{text}\n"
            "```\n\n"
            "المطلوب من الذكاء الاصطناعي:\n"
            "1. هل يوجد أي برنامج تجسس أو اتصال خارجي مشبوه؟\n"
            "2. هل توجد أي عمليات غريبة تستهلك الرام أو المعالج؟\n"
            "3. ما هي نصائحك لتأمين وتحسين أداء الجهاز؟"
        )
        QApplication.clipboard().setText(ai_prompt)
        QMessageBox.information(
            self,
            "تم نسخ التقرير بنجاح! 📋",
            "تم نسخ تقرير الفحص الأمني بالكامل إلى الحافظة مصحوباً ببرومبت فحص مخصص للذكاء الاصطناعي.\n\n"
            "يمكنك الآن فتح ChatGPT أو Claude ولصق التقرير (Ctrl + V) لتحليله فوراً!"
        )

    def open_scan_file(self):
        txt_path = self.BASE_DIR / "dont_hack_me" / "All_Processes_Scan.txt"
        if txt_path.exists():
            os.startfile(str(txt_path))
        else:
            QMessageBox.information(
                self,
                "تنبيه",
                "لم يتم العثور على ملف التقرير بعد.\nيرجى تشغيل '🔍 فحص العمليات الخفية (TaskScanner)' بالأعلى لإنشاء الملف."
            )

    # ------------------ تبويب سجل الاستهلاك ------------------
    def _build_history_tab(self):
        layout = QVBoxLayout(self.tab_history)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        
        summary_layout = QHBoxLayout()
        summary_layout.setSpacing(10)
        
        self.box_total_all = self._create_summary_box("الإجمالي التراكمي", "0.0 GB")
        self.box_total_month = self._create_summary_box("آخر 30 يوماً", "0.0 GB")
        self.box_total_week = self._create_summary_box("آخر 7 أيام", "0.0 GB")
        self.box_total_days_count = self._create_summary_box("عدد أيام التسجيل", "0 يوم")
        
        summary_layout.addWidget(self.box_total_all)
        summary_layout.addWidget(self.box_total_month)
        summary_layout.addWidget(self.box_total_week)
        summary_layout.addWidget(self.box_total_days_count)
        layout.addLayout(summary_layout)
        
        # جدول الأيام + جدول البرامج المستهلكة في اليوم المحدد
        tables_row = QHBoxLayout()
        tables_row.setSpacing(12)
        
        # جدول الأيام
        days_box = QVBoxLayout()
        days_title = QLabel("📆 قائمة الأيام المسجلة (اضغط على أي يوم لرؤية برامجه)")
        days_title.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        days_title.setProperty("class", "section-accent")
        days_box.addWidget(days_title)
        
        self.history_table = QTableWidget()
        self.history_table.setColumnCount(4)
        self.history_table.setHorizontalHeaderLabels([
            "التاريخ 📅", "التحميل ⬇️", "الرفع ⬆️", "الإجمالي 📊"
        ])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.history_table.itemSelectionChanged.connect(self._on_history_day_selected)
        days_box.addWidget(self.history_table)
        tables_row.addLayout(days_box, stretch=3)
        
        # جدول البرامج لليوم المحدد أو الشهري
        procs_box = QVBoxLayout()
        
        procs_hdr = QHBoxLayout()
        self.day_procs_title = QLabel("📱 تفصيل استهلاك البرامج:")
        self.day_procs_title.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.day_procs_title.setProperty("class", "section-accent")
        
        self.history_procs_mode = "day" # "day" أو "month"
        self.btn_hist_day = QPushButton("📅 اليوم المختار")
        self.btn_hist_day.setProperty("class", "filter-pill filter-pill-active")
        self.btn_hist_day.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hist_day.clicked.connect(self._show_day_procs)
        
        self.btn_hist_month = QPushButton("🌟 أكثر البرامج في آخر 30 يوماً")
        self.btn_hist_month.setProperty("class", "filter-pill")
        self.btn_hist_month.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hist_month.clicked.connect(self._show_month_procs)
        
        procs_hdr.addWidget(self.day_procs_title)
        procs_hdr.addStretch()
        procs_hdr.addWidget(self.btn_hist_day)
        procs_hdr.addWidget(self.btn_hist_month)
        procs_box.addLayout(procs_hdr)
        
        self.day_procs_table = QTableWidget()
        self.day_procs_table.setColumnCount(4)
        self.day_procs_table.setHorizontalHeaderLabels([
            "اسم البرنامج 📱", "التحميل ⬇️", "الرفع ⬆️", "الإجمالي 📊"
        ])
        self.day_procs_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 4):
            self.day_procs_table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.day_procs_table.verticalHeader().setVisible(False)
        self.day_procs_table.setAlternatingRowColors(True)
        self.day_procs_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.day_procs_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        procs_box.addWidget(self.day_procs_table)
        tables_row.addLayout(procs_box, stretch=4)
        
        layout.addLayout(tables_row)
        
        actions_layout = QHBoxLayout()
        btn_refresh = QPushButton("🔄 تحديث السجل")
        btn_refresh.setProperty("class", "btn-secondary")
        btn_refresh.clicked.connect(self.load_history_table)
        
        btn_export = QPushButton("📥 تصدير إلى ملف CSV")
        btn_export.clicked.connect(self.export_history_csv)
        
        actions_layout.addWidget(btn_refresh)
        actions_layout.addWidget(btn_export)
        actions_layout.addStretch()
        
        btn_clear = QPushButton("🗑️ خيارات تصفير السجل")
        btn_clear.setProperty("class", "btn-danger")
        btn_clear.clicked.connect(self.clear_all_history)
        actions_layout.addWidget(btn_clear)
        
        layout.addLayout(actions_layout)

    def _show_day_procs(self):
        self.history_procs_mode = "day"
        self.btn_hist_day.setProperty("class", "filter-pill filter-pill-active")
        self.btn_hist_month.setProperty("class", "filter-pill")
        for b in (self.btn_hist_day, self.btn_hist_month):
            b.setStyleSheet("")
            b.style().unpolish(b)
            b.style().polish(b)
        self._on_history_day_selected()

    def _show_month_procs(self):
        self.history_procs_mode = "month"
        self.btn_hist_month.setProperty("class", "filter-pill filter-pill-active")
        self.btn_hist_day.setProperty("class", "filter-pill")
        for b in (self.btn_hist_day, self.btn_hist_month):
            b.setStyleSheet("")
            b.style().unpolish(b)
            b.style().polish(b)
        
        self.day_procs_title.setText("🌟 أكثر البرامج استهلاكاً للنت في آخر 30 يوماً:")
        monthly_procs = self.db.get_monthly_processes(30)
        self.day_procs_table.setRowCount(len(monthly_procs))
        
        if not monthly_procs:
            self.day_procs_table.setRowCount(1)
            empty_item = QTableWidgetItem("لا توجد بيانات استهلاك محفوظة للشهر بعد")
            empty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.day_procs_table.setItem(0, 0, empty_item)
            for c in range(1, 4):
                self.day_procs_table.setItem(0, c, QTableWidgetItem("-"))
            return
            
        for idx, p in enumerate(monthly_procs):
            it_name = QTableWidgetItem(f"  {p['name']}")
            it_recv = QTableWidgetItem(format_bytes(p["bytes_recv"]))
            it_sent = QTableWidgetItem(format_bytes(p["bytes_sent"]))
            it_tot = QTableWidgetItem(format_bytes(p["total_bytes"]))
            
            it_recv.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_sent.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_tot.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            
            it_tot.setForeground(QColor("#0284c7"))
            it_tot.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            
            self.day_procs_table.setItem(idx, 0, it_name)
            self.day_procs_table.setItem(idx, 1, it_recv)
            self.day_procs_table.setItem(idx, 2, it_sent)
            self.day_procs_table.setItem(idx, 3, it_tot)

    def _on_history_day_selected(self):
        if hasattr(self, 'history_procs_mode') and self.history_procs_mode == "month":
            self._show_month_procs()
            return
            
        row = self.history_table.currentRow()
        if row < 0:
            return
        date_item = self.history_table.item(row, 0)
        if not date_item:
            return
        date_raw = date_item.text().split(" ")[0].strip()
        self.day_procs_title.setText(f"📱 تفصيل استهلاك البرامج ليوم [{date_raw}]:")
        
        procs = self.db.get_daily_processes(date_raw)
        self.day_procs_table.setRowCount(len(procs))
        
        if not procs:
            self.day_procs_table.setRowCount(1)
            empty_item = QTableWidgetItem("لا توجد تفاصيل برامج مسجلة لهذا التاريخ بعد")
            empty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.day_procs_table.setItem(0, 0, empty_item)
            for c in range(1, 4):
                self.day_procs_table.setItem(0, c, QTableWidgetItem("-"))
            return
            
        for idx, p in enumerate(procs):
            it_name = QTableWidgetItem(f"  {p['name']}")
            it_recv = QTableWidgetItem(format_bytes(p["bytes_recv"]))
            it_sent = QTableWidgetItem(format_bytes(p["bytes_sent"]))
            it_tot = QTableWidgetItem(format_bytes(p["total_bytes"]))
            
            it_recv.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_sent.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_tot.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            
            it_tot.setForeground(QColor("#0284c7"))
            it_tot.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            
            self.day_procs_table.setItem(idx, 0, it_name)
            self.day_procs_table.setItem(idx, 1, it_recv)
            self.day_procs_table.setItem(idx, 2, it_sent)
            self.day_procs_table.setItem(idx, 3, it_tot)

    def _apply_theme(self, mode: str, save: bool = True):
        mode = mode if mode in ("dark", "light", "rgb") else "dark"
        self.current_theme = mode
        app = QApplication.instance()
        if app is not None:
            if mode == "light":
                app.setStyleSheet(LIGHT_THEME)
            elif mode == "rgb":
                app.setStyleSheet(RGB_THEME)
            else:
                app.setStyleSheet(DARK_THEME)
        if save:
            self.db.set_setting("app_theme", mode)
            if mode in ("dark", "light"):
                ui_theme.set_saved_theme(mode)
        self._sync_theme_buttons()
        if hasattr(self, "floating_widget"):
            self.floating_widget.apply_theme(mode)

    def _sync_theme_buttons(self):
        mapping = {
            "dark": getattr(self, "btn_theme_dark", None),
            "light": getattr(self, "btn_theme_light", None),
            "rgb": getattr(self, "btn_theme_rgb", None),
        }
        for key, btn in mapping.items():
            if btn is None:
                continue
            btn.setObjectName("ThemeBtnActive" if key == self.current_theme else "ThemeBtnIdle")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()

    def cycle_theme(self):
        order = {"dark": "light", "light": "rgb", "rgb": "dark"}
        self._apply_theme(order.get(self.current_theme, "dark"), save=True)

    def _update_theme_btn_text(self):
        self._sync_theme_buttons()

    def _create_summary_box(self, title: str, default_val: str) -> QFrame:
        frame = QFrame()
        frame.setProperty("class", "stat-card")
        l = QVBoxLayout(frame)
        l.setContentsMargins(10, 8, 10, 8)
        lbl_title = QLabel(title)
        lbl_title.setProperty("class", "card-subtext")
        lbl_val = QLabel(default_val)
        lbl_val.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        lbl_val.setProperty("class", "section-accent")
        l.addWidget(lbl_title)
        l.addWidget(lbl_val)
        frame.val_label = lbl_val
        return frame

    # ------------------ تبويب الإعدادات ------------------
    def _build_settings_tab(self):
        layout = QVBoxLayout(self.tab_settings)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)
        
        quota_group = QFrame()
        quota_group.setProperty("class", "stat-card")
        qg_layout = QVBoxLayout(quota_group)
        
        qg_title = QLabel("🎯 ضبط الحد اليومي للاستهلاك والتنبيهات")
        qg_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        qg_title.setProperty("class", "section-accent")
        qg_layout.addWidget(qg_title)
        
        self.chk_quota = QCheckBox("تفعيل التنبيه عند تجاوز حد استهلاك يومي معين")
        self.chk_quota.setChecked(self.quota_alerts_enabled)
        qg_layout.addWidget(self.chk_quota)
        
        quota_input_row = QHBoxLayout()
        quota_input_label = QLabel("الحد اليومي المسموح به:")
        self.spin_quota = QSpinBox()
        self.spin_quota.setRange(100, 500000)
        self.spin_quota.setSingleStep(500)
        self.spin_quota.setValue(int(self.daily_quota_mb))
        self.spin_quota.setSuffix(" MB")
        self.spin_quota.setFixedWidth(140)
        
        self.quota_hint = QLabel(f"(= {self.daily_quota_mb / 1024:.2f} GB تقريباً)")
        self.quota_hint.setProperty("class", "card-subtext")
        self.spin_quota.valueChanged.connect(
            lambda v: self.quota_hint.setText(f"(= {v / 1024:.2f} GB تقريباً)")
        )
        
        quota_input_row.addWidget(quota_input_label)
        quota_input_row.addWidget(self.spin_quota)
        quota_input_row.addWidget(self.quota_hint)
        quota_input_row.addStretch()
        qg_layout.addLayout(quota_input_row)
        layout.addWidget(quota_group)
        
        widget_group = QFrame()
        widget_group.setProperty("class", "stat-card")
        wg_layout = QVBoxLayout(widget_group)
        
        wg_title = QLabel("🪟 الودجت العائم على سطح المكتب (Floating Widget)")
        wg_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        wg_title.setProperty("class", "section-accent")
        wg_layout.addWidget(wg_title)
        
        self.chk_show_widget = QCheckBox("إظهار الودجت العائم تلقائياً عند فتح البرنامج")
        self.chk_show_widget.setChecked(self.floating_widget.isVisible())
        self.chk_show_widget.toggled.connect(
            lambda checked: self.floating_widget.show() if checked else self.floating_widget.hide()
        )
        wg_layout.addWidget(self.chk_show_widget)
        
        reset_widget_pos_btn = QPushButton("📍 إعادة تعيين موقع الودجت إلى الزاوية الافتراضية")
        reset_widget_pos_btn.setFixedWidth(300)
        reset_widget_pos_btn.setProperty("class", "btn-secondary")
        reset_widget_pos_btn.clicked.connect(self._reset_floating_widget_pos)
        wg_layout.addWidget(reset_widget_pos_btn)
        layout.addWidget(widget_group)
        
        sys_group = QFrame()
        sys_group.setProperty("class", "stat-card")
        sg_layout = QVBoxLayout(sys_group)
        
        sg_title = QLabel("💻 إعدادات النظام والإقلاع")
        sg_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        sg_title.setProperty("class", "section-accent")
        sg_layout.addWidget(sg_title)
        
        self.chk_autostart = QCheckBox("التشغيل التلقائي مع بدء إقلاع ويندوز (Windows Startup)")
        self.chk_autostart.setChecked(check_windows_autostart(self.APP_NAME))
        sg_layout.addWidget(self.chk_autostart)
        
        self.chk_minimize_close = QCheckBox("التصغير لشريط المهام بجانب الساعة عند الضغط على زر الإغلاق [X]")
        self.chk_minimize_close.setChecked(self.minimize_to_tray_on_close)
        sg_layout.addWidget(self.chk_minimize_close)
        layout.addWidget(sys_group)
        
        save_btn_layout = QHBoxLayout()
        save_btn_layout.addStretch()
        btn_save = QPushButton("💾 حفظ وتطبيق كافة الإعدادات")
        btn_save.setMinimumWidth(220)
        btn_save.clicked.connect(self.save_settings)
        save_btn_layout.addWidget(btn_save)
        layout.addLayout(save_btn_layout)
        layout.addStretch()

    # ------------------ الاتصال بالإشارات ------------------
    def _connect_signals(self):
        self.tracker.stats_updated.connect(self.on_stats_updated)
        self.tracker.quota_exceeded.connect(self.on_quota_exceeded)
        self.proc_monitor.processes_updated.connect(self.on_processes_updated)
        self.sys_monitor.vitals_updated.connect(self.on_vitals_updated)
        
        self.floating_widget.open_main_requested.connect(self.show_and_activate)
        self.floating_widget.reset_session_requested.connect(self.reset_session)
        self.floating_widget.position_changed.connect(self._on_floating_moved)
        
        self.tray_manager.toggle_window_requested.connect(self.toggle_window_visibility)
        self.tray_manager.toggle_floating_requested.connect(self.toggle_floating_widget)
        self.tray_manager.reset_session_requested.connect(self.reset_session)
        self.tray_manager.exit_requested.connect(self.exit_app)

    # ------------------ المنطق الوظيفي والتحديثات ------------------
    @pyqtSlot(dict)
    def on_stats_updated(self, data: dict):
        self.last_stats_data = data
        dl_speed = data["download_speed"]
        ul_speed = data["upload_speed"]
        today_total = data["today_total"]

        # Always keep floating widget & tray tooltip live even when main window is hidden
        if self.floating_widget.isVisible():
            self.floating_widget.update_stats(dl_speed, ul_speed, today_total)
        self.tray_manager.setToolTip(
            f"PulseNet\n↓ {format_speed(dl_speed)} | ↑ {format_speed(ul_speed)}\nاليوم: {format_bytes(today_total)}"
        )

        # Always record points in chart deque without repainting when hidden to tray
        self.chart.add_data(dl_speed, ul_speed)

        if self._ui_paused or not self.isVisible():
            return

        self._render_stats_to_ui(data)

    def _render_stats_to_ui(self, data: dict):
        if not data:
            return
        dl_speed = data["download_speed"]
        ul_speed = data["upload_speed"]
        today_total = data["today_total"]
        today_sent = data["today_sent"]
        today_recv = data["today_recv"]
        session_sent = data["session_sent"]
        session_recv = data["session_recv"]
        session_total = data["session_total"]
        
        self.card_dl.val_label.setText(format_speed(dl_speed))
        self.card_dl.sub_label.setText(f"أعلى سرعة: {format_speed(self.chart.peak_download)}")
        
        self.card_ul.val_label.setText(format_speed(ul_speed))
        self.card_ul.sub_label.setText(f"أعلى سرعة: {format_speed(self.chart.peak_upload)}")
        
        self.card_today.val_label.setText(format_bytes(today_total))
        self.card_today.sub_label.setText(f"تحميل: {format_bytes(today_recv)} | رفع: {format_bytes(today_sent)}")
        
        self.card_session.val_label.setText(format_bytes(session_total))
        self.card_session.sub_label.setText(f"تحميل: {format_bytes(session_recv)} | رفع: {format_bytes(session_sent)}")
        
        # تحديث شريط تقدم الحد اليومي
        if self.daily_quota_mb > 0:
            today_mb = today_total / (1024 * 1024)
            pct = min(100, int((today_mb / self.daily_quota_mb) * 100))
            self.quota_progress.setValue(pct)
            self.quota_percent_label.setText(f"{pct}% ({today_mb:.1f} / {self.daily_quota_mb:.0f} MB)")

    @pyqtSlot(dict)
    def on_vitals_updated(self, vitals: dict):
        self.last_vitals_data = vitals
        self.current_ping_ms = vitals.get("ping_ms", -1)
        if self._ui_paused or not self.isVisible():
            return
        self._render_vitals_to_ui(vitals)

    def _render_vitals_to_ui(self, vitals: dict):
        if not vitals:
            return
        ping_ms = vitals.get("ping_ms", -1)
        cpu_pct = vitals.get("cpu_pct", 0)
        ram_pct = vitals.get("ram_pct", 0)
        if ping_ms > 0:
            status_icon = "🟢" if ping_ms < 60 else ("🟡" if ping_ms < 120 else "🔴")
            self.ping_badge.setText(f"📶 Ping: {ping_ms:.0f} ms • 1.1.1.1 {status_icon}")
        else:
            self.ping_badge.setText("📶 Ping: غير متاح")
        self.lbl_cpu_vital.setText(f"💻 استهلاك المعالج CPU: {cpu_pct:.1f}%")
        self.lbl_ram_vital.setText(f"🧠 استهلاك الذاكرة RAM: {ram_pct:.1f}%")

    @pyqtSlot(list)
    def on_processes_updated(self, procs: list):
        self.raw_proc_list = procs
        # مراقبة وضع توفير الباقة: تنبيه فوري إذا سحب أي برنامج أكثر من 50 ميجابايت في الجلسة
        if self.data_saver_mode:
            threshold = 50 * 1024 * 1024
            for p in procs:
                pid = p["pid"]
                if p["cumulative_recv"] >= threshold and pid not in self._data_saver_alerted_pids:
                    self._data_saver_alerted_pids.add(pid)
                    self.tray_manager.showMessage(
                        "🛡️ تنبيه وضع توفير الباقة",
                        f"البرنامج {p['name']} قام بتحميل {format_bytes(p['cumulative_recv'])} في هذه الجلسة!",
                        QSystemTrayIcon.MessageIcon.Warning,
                        5000
                    )
        # تحديث الجدول فقط عندما تكون النافذة وتبويب البرامج ظاهرين لتقليل استهلاك المعالج
        if self.isVisible() and self.tabs.currentWidget() is self.tab_processes:
            self.filter_and_render_processes()

    def filter_and_render_processes(self):
        if not hasattr(self, "raw_proc_list") or not self.raw_proc_list:
            return
            
        selected_pid = None
        curr_row = self.proc_table.currentRow()
        if curr_row >= 0:
            curr_item = self.proc_table.item(curr_row, 0)
            if curr_item:
                selected_pid = curr_item.data(Qt.ItemDataRole.UserRole)

        search_query = self.search_proc_input.text().strip().lower()
        hide_idle = self.chk_hide_idle.isChecked()
        sort_key = self.current_sort_mode
        
        filtered = []
        active_count = 0
        
        for p in self.raw_proc_list:
            if p["total_rate"] > 0:
                active_count += 1
            if search_query and search_query not in p["name"].lower():
                continue
            if hide_idle and p["total_rate"] <= 0:
                continue
            filtered.append(p)
            
        filtered.sort(key=lambda x: (x.get(sort_key, 0), x.get("total_rate", 0)), reverse=True)
        
        self.proc_count_label.setText(
            f"تم رصد {len(self.raw_proc_list)} برنامج متصل بالإنترنت ({active_count} يستهلك سرعة الآن)"
        )
        
        self.proc_table.setUpdatesEnabled(False)
        self.proc_table.setRowCount(len(filtered))
        restore_row = -1
        
        for row_idx, p in enumerate(filtered):
            if selected_pid is not None and p["pid"] == selected_pid:
                restore_row = row_idx
            name_item = QTableWidgetItem(f"  {p['name']}")
            name_item.setData(Qt.ItemDataRole.UserRole, p["pid"])
            name_item.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            
            pid_item = QTableWidgetItem(str(p["pid"]))
            pid_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            pid_item.setToolTip(f"Process ID: {p['pid']}")
            pid_item.setForeground(QColor("#94a3b8"))
            
            dl_rate = p["download_rate"]
            dl_item = QTableWidgetItem(format_speed(dl_rate))
            dl_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if dl_rate > 0:
                dl_item.setForeground(QColor("#38bdf8"))
                dl_item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            else:
                dl_item.setForeground(QColor("#64748b"))
                
            ul_rate = p["upload_rate"]
            ul_item = QTableWidgetItem(format_speed(ul_rate))
            ul_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if ul_rate > 0:
                ul_item.setForeground(QColor("#818cf8"))
                ul_item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            else:
                ul_item.setForeground(QColor("#64748b"))
                
            total_rate = p["total_rate"]
            tot_item = QTableWidgetItem(format_speed(total_rate))
            tot_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if total_rate > 1024 * 100:
                tot_item.setForeground(QColor("#38bdf8"))
                tot_item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            elif total_rate > 0:
                tot_item.setForeground(QColor("#06b6d4"))
            else:
                tot_item.setForeground(QColor("#64748b"))
                
            cum_item = QTableWidgetItem(format_bytes(p["cumulative_total"]))
            cum_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            
            conn_str = f"{p['conns_count']} (نشط: {p['established_count']})"
            conn_item = QTableWidgetItem(conn_str)
            conn_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            
            self.proc_table.setItem(row_idx, 0, name_item)
            self.proc_table.setItem(row_idx, 1, pid_item)
            self.proc_table.setItem(row_idx, 2, dl_item)
            self.proc_table.setItem(row_idx, 3, ul_item)
            self.proc_table.setItem(row_idx, 4, tot_item)
            self.proc_table.setItem(row_idx, 5, cum_item)
            self.proc_table.setItem(row_idx, 6, conn_item)

        if restore_row >= 0:
            self.proc_table.selectRow(restore_row)
        self.proc_table.setUpdatesEnabled(True)

    def _show_proc_context_menu(self, pos):
        item = self.proc_table.itemAt(pos)
        if not item:
            return
        row = item.row()
        pid_item = self.proc_table.item(row, 1)
        name_item = self.proc_table.item(row, 0)
        if not pid_item or not name_item:
            return
        pid = int(pid_item.text())
        name = name_item.text().strip()
        
        menu = QMenu(self)
        copy_action = QAction(f"📋 نسخ اسم البرنامج ({name})", self)
        copy_action.triggered.connect(lambda: QApplication.clipboard().setText(name))
        
        open_loc_action = QAction("📂 فتح موقع ملف البرنامج", self)
        def open_location():
            try:
                import psutil
                p = psutil.Process(pid)
                exe_path = p.exe()
                if os.path.exists(exe_path):
                    subprocess.Popen(
                        ["explorer", f"/select,{exe_path}"],
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                    )
            except Exception as e:
                QMessageBox.warning(self, "تنبيه", f"تعذر فتح المسار: {e}")
        open_loc_action.triggered.connect(open_location)
        
        kill_action = QAction("⛔ إنهاء العملية فوراً (Kill Process)", self)
        kill_action.triggered.connect(self.kill_selected_process)
        
        menu.addAction(copy_action)
        menu.addAction(open_loc_action)
        menu.addSeparator()
        menu.addAction(kill_action)
        menu.exec(self.proc_table.viewport().mapToGlobal(pos))

    def kill_selected_process(self):
        row = self.proc_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى تحديد البرنامج المراد إنهاؤه من الجدول أولاً.")
            return
            
        pid_item = self.proc_table.item(row, 1)
        name_item = self.proc_table.item(row, 0)
        if not pid_item or not name_item:
            return
            
        pid = int(pid_item.text())
        name = name_item.text().strip()
        
        reply = QMessageBox.question(
            self,
            "تأكيد إنهاء البرنامج",
            f"هل أنت متأكد من رغبتك في إغلاق وإنهاء البرنامج:\n{name} (PID: {pid})؟",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                import psutil
                proc = psutil.Process(pid)
                proc.terminate()
                QMessageBox.information(self, "تم بنجاح", f"تم إرسال أمر إنهاء البرنامج {name} بنجاح.")
            except Exception as e:
                QMessageBox.critical(self, "خطأ", f"تعذر إنهاء البرنامج: {e}\n(قد يتطلب صلاحيات مسؤول)")

    def open_ai_report(self):
        """فتح نافذة تقرير وتشخيص الذكاء الاصطناعي الشامل"""
        dlg = AIReportDialog(
            stats_data=self.last_stats_data,
            top_processes=self.raw_proc_list,
            ping_ms=self.current_ping_ms,
            parent=self
        )
        dlg.exec()

    def toggle_data_saver(self):
        self.data_saver_mode = not self.data_saver_mode
        self.db.set_setting("data_saver_mode", "1" if self.data_saver_mode else "0")
        self._update_saver_button_ui()
        
        desc = (
            "تم تفعيل وضع توفير الباقة 🟢!\n\n"
            "البرنامج الآن سيقوم بمراقبة استهلاك التطبيقات في الخلفية وتنبيهك فوراً "
            "إذا قام أي برنامج بتنزيل ملفات ضخمة تتجاوز 50 ميجابايت."
            if self.data_saver_mode else
            "تم تعطيل وضع توفير الباقة ⚪."
        )
        QMessageBox.information(self, "وضع توفير باقة النت", desc)

    def _update_saver_button_ui(self):
        if self.data_saver_mode:
            self.btn_toggle_saver.setText("🛡️ وضع التوفير: مفعل 🟢")
            self.btn_toggle_saver.setProperty("class", "btn-saver-active")
        else:
            self.btn_toggle_saver.setText("🛡️ وضع التوفير: معطل ⚪")
            self.btn_toggle_saver.setProperty("class", "btn-secondary")
        self.btn_toggle_saver.setStyleSheet("")
        self.btn_toggle_saver.style().unpolish(self.btn_toggle_saver)
        self.btn_toggle_saver.style().polish(self.btn_toggle_saver)

    @pyqtSlot(float, float)
    def on_quota_exceeded(self, used_mb: float, quota_mb: float):
        if self.quota_alerts_enabled:
            self.tray_manager.show_quota_alert(used_mb, quota_mb)

    def refresh_adapters(self):
        self.adapter_combo.blockSignals(True)
        self.adapter_combo.clear()
        adapters = get_network_interfaces()
        saved_adapter = self.db.get_setting("selected_adapter", "ALL")
        
        selected_index = 0
        for i, iface in enumerate(adapters):
            name = iface["name"]
            if iface["id"] != "ALL" and iface.get("is_up"):
                name += " (متصل ✅)"
            self.adapter_combo.addItem(name, iface["id"])
            if iface["id"] == saved_adapter:
                selected_index = i
                
        self.adapter_combo.setCurrentIndex(selected_index)
        self.adapter_combo.blockSignals(False)
        self._on_adapter_changed(selected_index)

    def _on_adapter_changed(self, index: int):
        adapter_id = self.adapter_combo.currentData()
        if adapter_id:
            self.tracker.set_adapter(adapter_id)
            self.db.set_setting("selected_adapter", adapter_id)
            self.chart.reset_peaks()

    def reset_session(self):
        self.tracker.reset_session()
        self.chart.reset_peaks()
        self._data_saver_alerted_pids.clear()
        if hasattr(self, "proc_monitor"):
            self.proc_monitor.reset_cumulative()

    def toggle_floating_widget(self):
        self.chk_show_widget.blockSignals(True)
        if self.floating_widget.isVisible():
            self.floating_widget.hide()
            self.db.set_setting("show_floating", "0")
            self.chk_show_widget.setChecked(False)
        else:
            self.floating_widget.show()
            self.db.set_setting("show_floating", "1")
            self.chk_show_widget.setChecked(True)
        self.chk_show_widget.blockSignals(False)

    def _reset_floating_widget_pos(self):
        x, y = self._compute_default_floating_pos()
        self.floating_widget.move(x, y)
        self._on_floating_moved(x, y)

    def _on_floating_moved(self, x: int, y: int):
        self.db.set_setting("floating_x", str(x))
        self.db.set_setting("floating_y", str(y))

    def load_history_table(self):
        records = self.db.get_history(limit=60)
        self.history_table.setRowCount(len(records))
        
        today_str = datetime.date.today().isoformat()
        yesterday_str = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        
        week_ago = datetime.date.today() - datetime.timedelta(days=7)
        month_ago = datetime.date.today() - datetime.timedelta(days=30)
        
        sum_week = 0
        sum_month = 0
        
        for row_idx, rec in enumerate(records):
            rec_date_str = rec["date"]
            total = rec["total_bytes"]
            sent = rec["bytes_sent"]
            recv = rec["bytes_recv"]
            
            try:
                rec_d = datetime.date.fromisoformat(rec_date_str)
                if rec_d >= week_ago:
                    sum_week += total
                if rec_d >= month_ago:
                    sum_month += total
            except ValueError:
                pass
                
            date_display = rec_date_str
            if rec_date_str == today_str:
                date_display += " (اليوم 🟢)"
            elif rec_date_str == yesterday_str:
                date_display += " (أمس)"
                
            item_date = QTableWidgetItem(date_display)
            item_recv = QTableWidgetItem(format_bytes(recv))
            item_sent = QTableWidgetItem(format_bytes(sent))
            item_total = QTableWidgetItem(format_bytes(total))
            
            item_date.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_recv.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_sent.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_total.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            
            self.history_table.setItem(row_idx, 0, item_date)
            self.history_table.setItem(row_idx, 1, item_recv)
            self.history_table.setItem(row_idx, 2, item_sent)
            self.history_table.setItem(row_idx, 3, item_total)
            
        stats = self.db.get_all_time_stats()
        self.box_total_all.val_label.setText(format_bytes(stats["total_bytes"]))
        self.box_total_month.val_label.setText(format_bytes(sum_month))
        self.box_total_week.val_label.setText(format_bytes(sum_week))
        self.box_total_days_count.val_label.setText(f"{stats['total_days']} يوم")
        
        if len(records) > 0:
            self.history_table.selectRow(0)
            self._on_history_day_selected()

    def export_history_csv(self):
        records = self.db.get_history(limit=500)
        if not records:
            QMessageBox.information(self, "تنبيه", "لا توجد سجلات لتصديرها حالياً.")
            return
            
        file_path, _ = QFileDialog.getSaveFileName(
            self, "حفظ السجل كملف CSV", "PulseNet_Data_Usage.csv", "CSV Files (*.csv)"
        )
        if file_path:
            try:
                with open(file_path, mode="w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    writer.writerow(["Date", "Downloaded (MB)", "Uploaded (MB)", "Total (MB)", "Last Updated"])
                    for r in records:
                        writer.writerow([
                            r["date"],
                            bytes_to_mb(r["bytes_recv"]),
                            bytes_to_mb(r["bytes_sent"]),
                            bytes_to_mb(r["total_bytes"]),
                            r["last_updated"]
                        ])
                QMessageBox.information(self, "نجاح التصدير", f"تم حفظ ملف السجل بنجاح في:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "خطأ", f"تعذر حفظ الملف: {e}")

    def clear_all_history(self):
        msg = QMessageBox(self)
        msg.setWindowTitle("خيارات تصفير السجل")
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setText("اختر نوع التصفير المطلوب:\n\n"
                    "1. تصفير عداد اليوم الحالي فقط:\n"
                    "   (يصفر استهلاك اليوم، مع بقاء كل الأيام السابقة وسجل آخر 30 يوماً محفوظاً بأمان).\n\n"
                    "2. تصفير كل الأرشيف بالكامل:\n"
                    "   (يحذف جميع الأيام السابقة من قاعدة البيانات نهائياً).")
        
        btn_today = msg.addButton("🔄 تصفير اليوم فقط (الآمن)", QMessageBox.ButtonRole.ActionRole)
        btn_all = msg.addButton("🗑️ تصفير كل الأرشيف بالكامل", QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = msg.addButton("إلغاء", QMessageBox.ButtonRole.RejectRole)
        
        msg.exec()
        clicked = msg.clickedButton()
        
        if clicked == btn_today:
            self.db.reset_today_only()
            self.reset_session()
            self.load_history_table()
            QMessageBox.information(
                self, "تم التصفير الآمن",
                "تم تصفير عداد اليوم الحالي بنجاح!\nسجل الأيام السابقة وإجمالي آخر 30 يوماً ما زال محفوظاً بالكامل."
            )
        elif clicked == btn_all:
            confirm = QMessageBox.question(
                self, "تأكيد مسح الأرشيف الكامل",
                "هل أنت متأكد تماماً من رغبتك في مسح كل الأرشيف التاريخي لكل الأيام نهائياً؟\n(لا يمكن التراجع عن هذه الخطوة)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if confirm == QMessageBox.StandardButton.Yes:
                self.db.clear_history()
                self.reset_session()
                self.load_history_table()
                QMessageBox.information(self, "تم المسح الكامل", "تم مسح كافة السجلات التاريخية بنجاح.")

    def save_settings(self):
        self.quota_alerts_enabled = self.chk_quota.isChecked()
        self.daily_quota_mb = float(self.spin_quota.value())
        self.minimize_to_tray_on_close = self.chk_minimize_close.isChecked()
        
        self.db.set_setting("quota_alerts_enabled", "1" if self.quota_alerts_enabled else "0")
        self.db.set_setting("daily_quota_mb", str(self.daily_quota_mb))
        self.db.set_setting("minimize_on_close", "1" if self.minimize_to_tray_on_close else "0")
        self.quota_label.setText(f"مؤشر استهلاك الحد اليومي ({self.daily_quota_mb:.0f} MB)")
        
        if self.quota_alerts_enabled:
            self.tracker.set_daily_quota(self.daily_quota_mb)
        else:
            self.tracker.set_daily_quota(0)
            
        autostart_enabled = self.chk_autostart.isChecked()
        py_exe = Path(sys.executable)
        pyw_exe = py_exe.with_name("pythonw.exe")
        runner = str(pyw_exe if pyw_exe.exists() else py_exe)
        main_script = str(self.BASE_DIR / "main.py")
        app_cmd = f'"{runner}" "{main_script}"'
        set_windows_autostart(self.APP_NAME, app_cmd, autostart_enabled)
        
        QMessageBox.information(self, "تم الحفظ", "تم حفظ كافة الإعدادات وتطبيقها بنجاح! 🚀")

    def hide_to_tray(self, notify: bool = True):
        """إخفاء الواجهة وإيقاف رسم المخطط مؤقتاً لتوفير الرام مع استمرار المراقبة في الخلفية"""
        self._ui_paused = True
        if hasattr(self, "chart"):
            self.chart.setUpdatesEnabled(False)
        if hasattr(self, "history_auto_timer"):
            self.history_auto_timer.stop()
        self.hide()
        if notify:
            try:
                self.tray_manager.showMessage(
                    "PulseNet ما زال يعمل",
                    "الواجهة مخفية لتوفير الرام مع استمرار مراقبة الإنترنت في الخلفية.",
                    QSystemTrayIcon.MessageIcon.Information,
                    2500,
                )
            except Exception:
                pass

    def show_and_activate(self):
        self._ui_paused = False
        self.showNormal()
        self.activateWindow()
        self.raise_()
        if hasattr(self, "chart"):
            self.chart.setUpdatesEnabled(True)
            self.chart.update()
        if hasattr(self, "history_auto_timer") and not self.history_auto_timer.isActive():
            self.history_auto_timer.start(120000)
        if self.last_stats_data:
            self._render_stats_to_ui(self.last_stats_data)
        if self.last_vitals_data:
            self._render_vitals_to_ui(self.last_vitals_data)
        if self.tabs.currentWidget() is self.tab_processes:
            self.filter_and_render_processes()

    def toggle_window_visibility(self):
        if self.isVisible() and not self.isMinimized():
            self.hide_to_tray(notify=False)
        else:
            self.show_and_activate()

    def closeEvent(self, event):
        if not self._force_quit and self.minimize_to_tray_on_close:
            event.ignore()
            self.hide_to_tray(notify=True)
        else:
            event.accept()
            if not self._force_quit:
                self.exit_app()

    def exit_app(self):
        if self._force_quit:
            return
        self._force_quit = True
        if hasattr(self, "history_auto_timer"):
            self.history_auto_timer.stop()
        if hasattr(self, "proc_monitor") and self.proc_monitor.isRunning():
            self.proc_monitor.stop()
        if hasattr(self, "sys_monitor") and self.sys_monitor.isRunning():
            self.sys_monitor.stop()
        if self.active_scan_worker and self.active_scan_worker.isRunning():
            self.active_scan_worker.stop()
        if self.tracker.isRunning():
            self.tracker.stop()
        self.floating_widget.close()
        self.tray_manager.hide()
        self.db.close()
        self.close()
        QApplication.quit()
