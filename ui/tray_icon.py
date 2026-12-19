from PyQt6.QtWidgets import QSystemTrayIcon, QMenu
from PyQt6.QtGui import QIcon, QAction
from PyQt6.QtCore import pyqtSignal
from utils import generate_app_icon, format_speed, format_bytes

class SystemTrayManager(QSystemTrayIcon):
    """إدارة أيقونة شريط المهام (System Tray) ليعمل البرنامج في الخلفية بخفة كاملة"""
    
    toggle_window_requested = pyqtSignal()
    toggle_floating_requested = pyqtSignal()
    reset_session_requested = pyqtSignal()
    exit_requested = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIcon(generate_app_icon(64))
        self.setToolTip("NetPulse Pro - مراقب سرعة واستهلاك الإنترنت")
        
        self._setup_menu()
        self.activated.connect(self._on_activated)

    def _setup_menu(self):
        menu = QMenu()
        menu.setStyleSheet("""
            QMenu {
                background-color: #1e293b;
                border: 1px solid #334155;
                color: #f1f5f9;
                border-radius: 8px;
                padding: 6px;
                font-family: 'Segoe UI', 'Cairo', sans-serif;
            }
            QMenu::item {
                padding: 6px 22px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #3b82f6;
            }
        """)
        
        self.show_action = QAction("📊 فتح لوحة التحكم", self)
        self.show_action.triggered.connect(self.toggle_window_requested.emit)
        
        self.floating_action = QAction("🪟 تبديل الودجت العائم", self)
        self.floating_action.triggered.connect(self.toggle_floating_requested.emit)
        
        self.reset_action = QAction("🔄 تصفير الجلسة الحالية", self)
        self.reset_action.triggered.connect(self.reset_session_requested.emit)
        
        self.exit_action = QAction("❌ خروج نهائي", self)
        self.exit_action.triggered.connect(self.exit_requested.emit)
        
        menu.addAction(self.show_action)
        menu.addAction(self.floating_action)
        menu.addAction(self.reset_action)
        menu.addSeparator()
        menu.addAction(self.exit_action)
        
        self.setContextMenu(menu)

    def _on_activated(self, reason):
        # النقر بالماوس يفتح أو يخفي النافذة
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.toggle_window_requested.emit()

    def update_tooltip(self, dl_speed: float, ul_speed: float, today_bytes: int):
        tooltip = f"NetPulse Pro\n↓ {format_speed(dl_speed)} | ↑ {format_speed(ul_speed)}\nاستهلاك اليوم: {format_bytes(today_bytes)}"
        self.setToolTip(tooltip)

    def show_quota_alert(self, used_mb: float, quota_mb: float):
        """عرض إشعار ويندوز منبثق عند تجاوز الحد اليومي المحدد"""
        self.showMessage(
            "⚠️ تنبيه استهلاك الباقة اليومية",
            f"لقد استهلكت اليوم {used_mb:.1f} ميجابايت وتجاوزت الحد المحدد ({quota_mb:.0f} ميجابايت)!",
            QSystemTrayIcon.MessageIcon.Warning,
            6000
        )
