from PyQt6.QtWidgets import QWidget, QLabel, QHBoxLayout, QVBoxLayout, QMenu
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QFont, QCursor
from utils import format_speed, format_bytes


class FloatingWidget(QWidget):
    """ودجت عائم خفيف وأنيق جداً على سطح المكتب، يمكن سحبه بحرية لمتابعة السرعة لحظياً"""

    open_main_requested = pyqtSignal()
    reset_session_requested = pyqtSignal()
    position_changed = pyqtSignal(int, int)

    def __init__(self, parent=None, theme_mode: str = "dark"):
        super().__init__(parent)
        self._drag_pos = None
        self._theme_mode = theme_mode

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(QCursor(Qt.CursorShape.SizeAllCursor))
        self.setToolTip("PulseNet — اسحب لتحريك | نقر مزدوج لفتح النافذة")

        self._setup_ui()
        self.apply_theme(theme_mode)

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self.container = QWidget(self)
        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(3)

        speed_layout = QHBoxLayout()
        speed_layout.setSpacing(10)

        self.dl_label = QLabel("↓ 0 B/s")
        self.dl_label.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))

        self.ul_label = QLabel("↑ 0 B/s")
        self.ul_label.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))

        speed_layout.addWidget(self.dl_label)
        speed_layout.addWidget(self.ul_label)

        self.today_label = QLabel("اليوم: 0 MB")
        self.today_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.today_label.setFont(QFont("Segoe UI", 8, QFont.Weight.Medium))

        layout.addLayout(speed_layout)
        layout.addWidget(self.today_label)

        main_layout.addWidget(self.container)

    def apply_theme(self, mode: str):
        self._theme_mode = mode
        if mode == "light":
            self.container.setStyleSheet("""
                QWidget {
                    background-color: rgba(250, 248, 244, 240);
                    border-top: 1px solid #FFFFFF;
                    border-left: 1px solid #D1CBC0;
                    border-right: 1px solid #D1CBC0;
                    border-bottom: 3px solid #BDB6A8;
                    border-radius: 12px;
                }
            """)
            self.dl_label.setStyleSheet("color: #059669; border: none; background: transparent;")
            self.ul_label.setStyleSheet("color: #0284c7; border: none; background: transparent;")
            self.today_label.setStyleSheet("color: #5C574F; border: none; background: transparent;")
        elif mode == "rgb":
            self.container.setStyleSheet("""
                QWidget {
                    background-color: rgba(12, 12, 20, 240);
                    border-top: 1px solid #00f0ff;
                    border-left: 1px solid #ff007f;
                    border-right: 1px solid #a855f7;
                    border-bottom: 3px solid #4c1d95;
                    border-radius: 12px;
                }
            """)
            self.dl_label.setStyleSheet("color: #00f0ff; border: none; background: transparent;")
            self.ul_label.setStyleSheet("color: #ff007f; border: none; background: transparent;")
            self.today_label.setStyleSheet("color: #cbd5e1; border: none; background: transparent;")
        else:
            # Obsidian Charcoal
            self.container.setStyleSheet("""
                QWidget {
                    background-color: rgba(26, 26, 32, 240);
                    border-top: 1px solid #3E3E48;
                    border-left: 1px solid #2C2C34;
                    border-right: 1px solid #2C2C34;
                    border-bottom: 3px solid #09090B;
                    border-radius: 12px;
                }
            """)
            self.dl_label.setStyleSheet("color: #34d399; border: none; background: transparent;")
            self.ul_label.setStyleSheet("color: #38bdf8; border: none; background: transparent;")
            self.today_label.setStyleSheet("color: #A1A1AA; border: none; background: transparent;")

    def update_stats(self, dl_speed: float, ul_speed: float, today_bytes: int):
        self.dl_label.setText(f"↓ {format_speed(dl_speed)}")
        self.ul_label.setText(f"↑ {format_speed(ul_speed)}")
        self.today_label.setText(f"اليوم: {format_bytes(today_bytes)}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            new_pos = event.globalPosition().toPoint() - self._drag_pos
            self.move(new_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self._drag_pos = None
            pos = self.pos()
            self.position_changed.emit(pos.x(), pos.y())
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_main_requested.emit()
            event.accept()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        if self._theme_mode == "light":
            menu.setStyleSheet("""
                QMenu {
                    background-color: #FCFBF8;
                    border: 1px solid #D1CBC0;
                    color: #1C1B19;
                    border-radius: 8px;
                    padding: 5px;
                }
                QMenu::item {
                    padding: 6px 20px;
                    border-radius: 4px;
                }
                QMenu::item:selected {
                    background-color: #059669;
                    color: #FFFFFF;
                }
            """)
        else:
            menu.setStyleSheet("""
                QMenu {
                    background-color: #24242A;
                    border: 1px solid #3E3E48;
                    color: #F2F2F5;
                    border-radius: 8px;
                    padding: 5px;
                }
                QMenu::item {
                    padding: 6px 20px;
                    border-radius: 4px;
                }
                QMenu::item:selected {
                    background-color: #10b981;
                    color: #FFFFFF;
                }
            """)

        open_action = QAction("🖥️ فتح PulseNet", self)
        open_action.triggered.connect(self.open_main_requested.emit)

        reset_action = QAction("🔄 تصفير الجلسة الحالية", self)
        reset_action.triggered.connect(self.reset_session_requested.emit)

        hide_action = QAction("👁️ إخفاء الودجت", self)
        hide_action.triggered.connect(self.hide)

        menu.addAction(open_action)
        menu.addAction(reset_action)
        menu.addSeparator()
        menu.addAction(hide_action)

        menu.exec(event.globalPos())
