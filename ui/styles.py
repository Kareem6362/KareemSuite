# PulseNet Studio Suite Stylesheet
# - DARK_THEME: Obsidian Charcoal (#141416) with 3D Tactile Raised Cards & Emerald Accent
# - LIGHT_THEME: Warm Ivory Off-White (#F2EFE9) with Soft 3D Raised Cards & Emerald Accent
# - RGB_THEME: Cyberpunk Neon RGB Edition with Transparent Labels & 3D Tactile Buttons
# Zero extra RAM/CPU overhead: pure QSS gradients and beveled borders.

DARK_THEME = """
/* Obsidian Charcoal Canvas */
QMainWindow, QDialog {
    background-color: #141416;
    color: #F2F2F5;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', sans-serif;
    font-size: 13px;
}
QWidget {
    background-color: #141416;
    color: #F2F2F5;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', sans-serif;
    font-size: 13px;
}

/* CRITICAL FIX: Transparent backgrounds so NO black boxes ever appear inside cards */
QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
    border: none;
    color: #F2F2F5;
}

/* Header Bar (3D Raised Obsidian Surface) */
QFrame#header_bar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #222228, stop:1 #1A1A1F);
    border-top: 1px solid #3C3C46;
    border-left: 1px solid #2C2C34;
    border-right: 1px solid #2C2C34;
    border-bottom: 3px solid #09090B;
    border-radius: 14px;
    padding: 8px 14px;
}

/* 3D Tactile Raised Cards */
QFrame.stat-card, QFrame.fx-card, QFrame#Card {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #24242A, stop:1 #1B1B20);
    border-top: 1px solid #3E3E48;
    border-left: 1px solid #2C2C34;
    border-right: 1px solid #2C2C34;
    border-bottom: 3px solid #09090B;
    border-radius: 14px;
    padding: 10px 12px;
}
QFrame.stat-card:hover, QFrame.fx-card:hover {
    border-top: 1px solid #10b981;
    border-left: 1px solid #2F3E38;
    border-right: 1px solid #2F3E38;
    border-bottom: 3px solid #065f46;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #27272E, stop:1 #1D1E23);
}

/* Theme Segmented Switch Container */
QFrame#ThemeSegment {
    background-color: #101013;
    border: 1px solid #2E2E36;
    border-radius: 10px;
    padding: 2px;
}

/* Card Typography (always transparent) */
QLabel.card-title {
    color: #A1A1AA;
    font-size: 12px;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel.card-value {
    color: #F4F4F6;
    font-size: 22px;
    font-weight: 800;
    background-color: transparent;
    border: none;
}
QLabel.download-accent {
    color: #34d399;
    background-color: transparent;
    border: none;
}
QLabel.upload-accent {
    color: #38bdf8;
    background-color: transparent;
    border: none;
}
QLabel.total-accent {
    color: #a78bfa;
    background-color: transparent;
    border: none;
}
QLabel.card-subtext {
    color: #A1A1AA;
    font-size: 11px;
    background-color: transparent;
    border: none;
}
QLabel.section-accent {
    color: #34d399;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel.license-sub {
    color: #34d399;
    font-size: 11px;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel#ping_badge {
    background-color: #111114;
    color: #34d399;
    border: 1px solid #10b981;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
}
QLabel.vip-badge {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #065f46, stop:0.5 #059669, stop:1 #10b981);
    color: #FFFFFF;
    font-weight: 800;
    font-size: 10px;
    padding: 2px 8px;
    border-radius: 7px;
    border: 1px solid #34d399;
}
QLabel.status-pill {
    background-color: #064e3b;
    color: #34d399;
    border: 1px solid #10b981;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 8px;
}

/* Tabs with 3D Lift */
QTabWidget::pane {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1E1E24, stop:1 #17171C);
    border-top: 1px solid #3E3E48;
    border-left: 1px solid #2C2C34;
    border-right: 1px solid #2C2C34;
    border-bottom: 3px solid #09090B;
    border-radius: 12px;
    top: -1px;
}
QTabBar::tab {
    background-color: #1C1C21;
    color: #A1A1AA;
    padding: 9px 16px;
    margin-right: 4px;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    font-weight: 700;
    font-size: 12px;
    border: 1px solid #2C2C34;
    border-bottom: none;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2B2B33, stop:1 #1E1E24);
    color: #34d399;
    border-top: 2px solid #10b981;
    border-left: 1px solid #3E3E48;
    border-right: 1px solid #3E3E48;
}
QTabBar::tab:hover:!selected {
    background-color: #25252C;
    color: #F2F2F5;
}

/* Sliders */
QSlider::groove:horizontal {
    border: 1px solid #282830;
    height: 7px;
    background: #111114;
    border-radius: 4px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:1 #34d399);
    border-radius: 4px;
}
QSlider::handle:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #34d399);
    border: 2px solid #065f46;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}

/* Sunken 3D Progress Bar */
QProgressBar {
    background-color: #111114;
    color: #F2F2F5;
    border-top: 2px solid #09090B;
    border-left: 1px solid #282830;
    border-right: 1px solid #282830;
    border-bottom: 1px solid #3E3E48;
    border-radius: 8px;
    text-align: center;
    font-weight: 700;
    height: 16px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #34d399);
    border-radius: 6px;
}

/* 3D Extruded Tactile Buttons (physically depress on :pressed) */
QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #10b981);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #10b981;
    border-right: 1px solid #10b981;
    border-bottom: 3px solid #065f46;
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 700;
    font-size: 12px;
}
QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6ee7b7, stop:1 #34d399);
    color: #09090B;
}
QPushButton:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #065f46;
}

QPushButton#AccentBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #059669);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #10b981;
    border-right: 1px solid #10b981;
    border-bottom: 3px solid #064e3b;
}
QPushButton#AccentBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6ee7b7, stop:1 #10b981);
    color: #09090B;
}
QPushButton#AccentBtn:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #064e3b;
}

QPushButton.btn-secondary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34343D, stop:1 #25252C);
    color: #F2F2F5;
    border-top: 1px solid #4E4E5A;
    border-left: 1px solid #35353F;
    border-right: 1px solid #35353F;
    border-bottom: 3px solid #0B0B0F;
    border-radius: 9px;
    padding: 6px 12px;
}
QPushButton.btn-secondary:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #42424E, stop:1 #2F2F38);
    border-top: 1px solid #10b981;
    border-left: 1px solid #10b981;
    border-right: 1px solid #10b981;
    border-bottom: 3px solid #065f46;
    color: #FFFFFF;
}
QPushButton.btn-secondary:pressed {
    padding-top: 8px;
    padding-bottom: 4px;
    border-bottom: 1px solid #0B0B0F;
}

QPushButton.btn-danger {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EF4444, stop:1 #B91C1C);
    color: #FFFFFF;
    border-top: 1px solid #FCA5A5;
    border-left: 1px solid #B91C1C;
    border-right: 1px solid #B91C1C;
    border-bottom: 3px solid #6B1111;
}
QPushButton.btn-danger:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #F87171, stop:1 #DC2626);
    color: #FFFFFF;
}
QPushButton.btn-danger:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #6B1111;
}

QPushButton.btn-saver-active {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #10b981, stop:1 #065f46);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #059669;
    border-right: 1px solid #059669;
    border-bottom: 3px solid #064e3b;
    font-weight: 800;
}

/* Explicit 3D Theme Segment Buttons */
QPushButton#ThemeBtnIdle {
    background: transparent;
    color: #A1A1AA;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton#ThemeBtnIdle:hover {
    color: #F2F2F5;
    background-color: #202026;
}
QPushButton#ThemeBtnActive {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #10b981);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #10b981;
    border-right: 1px solid #10b981;
    border-bottom: 2px solid #065f46;
    border-radius: 7px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 800;
}

/* Filter Pills */
QPushButton.filter-pill {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2A2A32, stop:1 #1F1F26);
    color: #A1A1AA;
    border-top: 1px solid #3E3E48;
    border-left: 1px solid #2C2C34;
    border-right: 1px solid #2C2C34;
    border-bottom: 2px solid #0B0B0F;
    border-radius: 12px;
    padding: 5px 12px;
    font-weight: 700;
    font-size: 11px;
}
QPushButton.filter-pill:hover {
    border-color: #10b981;
    color: #F2F2F5;
}
QPushButton.filter-pill:checked, QPushButton.filter-pill-active {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #059669);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #10b981;
    border-right: 1px solid #10b981;
    border-bottom: 2px solid #064e3b;
}

/* Sunken 3D Inputs */
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {
    background-color: #101013;
    color: #F2F2F5;
    border-top: 2px solid #09090B;
    border-left: 1px solid #363640;
    border-right: 1px solid #363640;
    border-bottom: 1px solid #3E3E48;
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: #10b981;
    selection-color: #FFFFFF;
}
QComboBox:hover, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #10b981;
    border-top: 2px solid #10b981;
}
QLineEdit#search_proc {
    padding-left: 12px;
    font-size: 12px;
    border-radius: 9px;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border: none;
}
QComboBox QAbstractItemView {
    background-color: #24242A;
    border: 1px solid #10b981;
    selection-background-color: #10b981;
    selection-color: #FFFFFF;
    color: #F2F2F5;
    border-radius: 6px;
    padding: 4px;
}

/* Console Output */
QTextEdit#scan_console {
    background-color: #101013;
    border: 1px solid #2C2C34;
    border-top: 2px solid #09090B;
    border-radius: 10px;
    padding: 12px;
    color: #34d399;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 11px;
}

/* Tables */
QTableWidget {
    background-color: #16161A;
    alternate-background-color: #1C1C22;
    border: 1px solid #282830;
    border-radius: 10px;
    gridline-color: #272730;
    color: #F2F2F5;
    selection-background-color: #065f46;
    selection-color: #FFFFFF;
}
QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2B2B33, stop:1 #202026);
    color: #F2F2F5;
    padding: 8px;
    border: none;
    border-right: 1px solid #272730;
    border-bottom: 2px solid #09090B;
    font-weight: 700;
    font-size: 12px;
}
QTableWidget::item {
    padding: 6px;
}

/* Checkboxes */
QCheckBox {
    spacing: 7px;
    color: #F2F2F5;
    font-size: 12px;
    background-color: transparent;
    border: none;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #3E3E48;
    background-color: #101013;
}
QCheckBox::indicator:checked {
    background-color: #10b981;
    border: 2px solid #065f46;
}

/* Smooth Scrollbars */
QScrollBar:vertical {
    border: none;
    background-color: #141417;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background-color: #3B3B46;
    min-height: 26px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background-color: #10b981;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    border: none;
    background-color: #141417;
    height: 10px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background-color: #3B3B46;
    min-width: 26px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background-color: #10b981;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
QMenu {
    background-color: #24242A;
    color: #F2F2F5;
    border: 1px solid #3E3E48;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item:selected {
    background-color: #10b981;
    color: #FFFFFF;
    border-radius: 5px;
}
QToolTip {
    background-color: #24242A;
    color: #F2F2F5;
    border: 1px solid #10b981;
    border-radius: 6px;
    padding: 4px 8px;
}
"""

LIGHT_THEME = """
/* Warm Ivory Off-White Canvas (easy on eyes, NOT harsh pure white) */
QMainWindow, QDialog {
    background-color: #F2EFE9;
    color: #1C1B19;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', sans-serif;
    font-size: 13px;
}
QWidget {
    background-color: #F2EFE9;
    color: #1C1B19;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', sans-serif;
    font-size: 13px;
}

/* CRITICAL FIX: Transparent backgrounds so NO boxes ever appear inside cards */
QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
    border: none;
    color: #1C1B19;
}

/* Header Bar (Soft 3D Warm Ivory Surface) */
QFrame#header_bar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FCFBF8, stop:1 #F2EDE4);
    border-top: 1px solid #FFFFFF;
    border-left: 1px solid #DCD6CB;
    border-right: 1px solid #DCD6CB;
    border-bottom: 3px solid #C4BDB0;
    border-radius: 14px;
    padding: 8px 14px;
}

/* 3D Raised Warm Ivory Cards */
QFrame.stat-card, QFrame.fx-card, QFrame#Card {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FCFBF8, stop:1 #F2EDE4);
    border-top: 1px solid #FFFFFF;
    border-left: 1px solid #DCD6CB;
    border-right: 1px solid #DCD6CB;
    border-bottom: 3px solid #C4BDB0;
    border-radius: 14px;
    padding: 10px 12px;
}
QFrame.stat-card:hover, QFrame.fx-card:hover {
    border-top: 1px solid #10b981;
    border-left: 1px solid #A7F3D0;
    border-right: 1px solid #A7F3D0;
    border-bottom: 3px solid #059669;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #F4F0E8);
}

QFrame#ThemeSegment {
    background-color: #E4DFD5;
    border: 1px solid #CCC5B8;
    border-radius: 10px;
    padding: 2px;
}

QLabel.card-title {
    color: #5C574F;
    font-size: 12px;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel.card-value {
    color: #1C1B19;
    font-size: 22px;
    font-weight: 800;
    background-color: transparent;
    border: none;
}
QLabel.download-accent {
    color: #059669;
    background-color: transparent;
    border: none;
}
QLabel.upload-accent {
    color: #0284c7;
    background-color: transparent;
    border: none;
}
QLabel.total-accent {
    color: #7c3aed;
    background-color: transparent;
    border: none;
}
QLabel.card-subtext {
    color: #5C574F;
    font-size: 11px;
    background-color: transparent;
    border: none;
}
QLabel.section-accent {
    color: #059669;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel.license-sub {
    color: #059669;
    font-size: 11px;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel#ping_badge {
    background-color: #EAE5DC;
    color: #059669;
    border: 1px solid #059669;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
}
QLabel.vip-badge {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #10b981);
    color: #FFFFFF;
    font-weight: 800;
    font-size: 10px;
    padding: 2px 8px;
    border-radius: 7px;
    border: 1px solid #047857;
}
QLabel.status-pill {
    background-color: #dcfce7;
    color: #166534;
    border: 1px solid #10b981;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 8px;
}

/* Tabs */
QTabWidget::pane {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FCFBF8, stop:1 #F2EDE4);
    border-top: 1px solid #FFFFFF;
    border-left: 1px solid #DCD6CB;
    border-right: 1px solid #DCD6CB;
    border-bottom: 3px solid #C4BDB0;
    border-radius: 12px;
    top: -1px;
}
QTabBar::tab {
    background-color: #E7E2D9;
    color: #5C574F;
    padding: 9px 16px;
    margin-right: 4px;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    font-weight: 700;
    font-size: 12px;
    border: 1px solid #DCD6CB;
    border-bottom: none;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FCFBF8, stop:1 #F2EDE4);
    color: #059669;
    border-top: 2px solid #059669;
    border-left: 1px solid #FFFFFF;
    border-right: 1px solid #FFFFFF;
}
QTabBar::tab:hover:!selected {
    background-color: #EFEAE1;
    color: #1C1B19;
}

/* Sliders */
QSlider::groove:horizontal {
    border: 1px solid #CFC8BC;
    height: 7px;
    background: #EAE5DC;
    border-radius: 4px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #10b981);
    border-radius: 4px;
}
QSlider::handle:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #34d399);
    border: 2px solid #065f46;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}

/* Progress Bar */
QProgressBar {
    background-color: #EAE5DC;
    color: #1C1B19;
    border-top: 2px solid #C4BDB0;
    border-bottom: 1px solid #FFFFFF;
    border-radius: 8px;
    text-align: center;
    font-weight: 700;
    height: 16px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #34d399);
    border-radius: 6px;
}

/* 3D Depressed Tactile Buttons */
QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #059669);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #059669;
    border-right: 1px solid #059669;
    border-bottom: 3px solid #064e3b;
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 700;
    font-size: 12px;
}
QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #10b981);
}
QPushButton:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #064e3b;
}

QPushButton#AccentBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #059669);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #059669;
    border-right: 1px solid #059669;
    border-bottom: 3px solid #064e3b;
}
QPushButton#AccentBtn:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #064e3b;
}

QPushButton.btn-secondary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #E7E1D7);
    color: #1C1B19;
    border-top: 1px solid #FFFFFF;
    border-left: 1px solid #D1C9BC;
    border-right: 1px solid #D1C9BC;
    border-bottom: 3px solid #B5ACA0;
    border-radius: 9px;
    padding: 6px 12px;
}
QPushButton.btn-secondary:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #EFEAE1);
    border-top: 1px solid #059669;
    border-left: 1px solid #059669;
    border-right: 1px solid #059669;
    border-bottom: 3px solid #065f46;
    color: #059669;
}
QPushButton.btn-secondary:pressed {
    padding-top: 8px;
    padding-bottom: 4px;
    border-bottom: 1px solid #B5ACA0;
}

QPushButton.btn-danger {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EF4444, stop:1 #DC2626);
    color: #FFFFFF;
    border-top: 1px solid #FCA5A5;
    border-left: 1px solid #DC2626;
    border-right: 1px solid #DC2626;
    border-bottom: 3px solid #991B1B;
}
QPushButton.btn-danger:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #991B1B;
}

QPushButton.btn-saver-active {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #10b981, stop:1 #059669);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #059669;
    border-right: 1px solid #059669;
    border-bottom: 3px solid #064e3b;
    font-weight: 800;
}

QPushButton#ThemeBtnIdle {
    background: transparent;
    color: #5C574F;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton#ThemeBtnIdle:hover {
    color: #1C1B19;
    background-color: #DCD6CB;
}
QPushButton#ThemeBtnActive {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #059669);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #059669;
    border-right: 1px solid #059669;
    border-bottom: 2px solid #064e3b;
    border-radius: 7px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 800;
}

QPushButton.filter-pill {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #EAE5DC);
    color: #5C574F;
    border-top: 1px solid #FFFFFF;
    border-left: 1px solid #D1C9BC;
    border-right: 1px solid #D1C9BC;
    border-bottom: 2px solid #B5ACA0;
    border-radius: 12px;
    padding: 5px 12px;
    font-weight: 700;
    font-size: 11px;
}
QPushButton.filter-pill:hover {
    border-color: #059669;
    color: #059669;
}
QPushButton.filter-pill:checked, QPushButton.filter-pill-active {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34d399, stop:1 #059669);
    color: #FFFFFF;
    border-top: 1px solid #6ee7b7;
    border-left: 1px solid #059669;
    border-right: 1px solid #059669;
    border-bottom: 2px solid #064e3b;
}

/* Sunken Warm Ivory Inputs */
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {
    background-color: #FFFFFF;
    color: #1C1B19;
    border-top: 2px solid #C4BDB0;
    border-left: 1px solid #CBC4B8;
    border-right: 1px solid #CBC4B8;
    border-bottom: 1px solid #FFFFFF;
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: #059669;
    selection-color: #FFFFFF;
}
QComboBox:hover, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #059669;
    border-top: 2px solid #059669;
}
QLineEdit#search_proc {
    padding-left: 12px;
    font-size: 12px;
    border-radius: 9px;
}
QComboBox QAbstractItemView {
    background-color: #FCFBF8;
    border: 1px solid #059669;
    selection-background-color: #059669;
    selection-color: #FFFFFF;
    color: #1C1B19;
}

/* Console Output */
QTextEdit#scan_console {
    background-color: #FAF8F4;
    border: 1px solid #CBC4B8;
    border-top: 2px solid #C4BDB0;
    border-radius: 10px;
    padding: 12px;
    color: #065f46;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 11px;
}

/* Tables */
QTableWidget {
    background-color: #FAF8F4;
    alternate-background-color: #F0ECE3;
    border: 1px solid #CFC8BC;
    border-radius: 10px;
    gridline-color: #DFD9CE;
    color: #1C1B19;
    selection-background-color: #059669;
    selection-color: #FFFFFF;
}
QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EFEAE1, stop:1 #E2DCD1);
    color: #1C1B19;
    padding: 8px;
    border: none;
    border-right: 1px solid #DFD9CE;
    border-bottom: 2px solid #C4BDB0;
    font-weight: 700;
    font-size: 12px;
}
QTableWidget::item {
    padding: 6px;
}

/* Checkboxes */
QCheckBox {
    spacing: 7px;
    color: #1C1B19;
    font-size: 12px;
    background-color: transparent;
    border: none;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #B5ACA0;
    background-color: #FFFFFF;
}
QCheckBox::indicator:checked {
    background-color: #059669;
    border: 2px solid #064e3b;
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background-color: #EAE5DC;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background-color: #C4BDB0;
    min-height: 26px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background-color: #059669;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    border: none;
    background-color: #EAE5DC;
    height: 10px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background-color: #C4BDB0;
    min-width: 26px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background-color: #059669;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
QMenu {
    background-color: #FCFBF8;
    color: #1C1B19;
    border: 1px solid #DCD6CB;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item:selected {
    background-color: #059669;
    color: #FFFFFF;
    border-radius: 5px;
}
QToolTip {
    background-color: #FCFBF8;
    color: #1C1B19;
    border: 1px solid #059669;
    border-radius: 6px;
    padding: 4px 8px;
}
"""

RGB_THEME = """
/* Cyberpunk Neon RGB Edition with Transparent Labels & 3D Tactile Buttons */
QMainWindow, QDialog {
    background-color: #09090D;
    color: #F8FAFC;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', sans-serif;
    font-size: 13px;
}
QWidget {
    background-color: #09090D;
    color: #F8FAFC;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', sans-serif;
    font-size: 13px;
}

/* CRITICAL FIX: Transparent backgrounds so NO black boxes ever appear inside cards */
QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
    border: none;
    color: #F8FAFC;
}

QFrame#header_bar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #111118, stop:0.5 #171226, stop:1 #111118);
    border-top: 1px solid #00f0ff;
    border-left: 1px solid #00f0ff;
    border-right: 1px solid #ff007f;
    border-bottom: 3px solid #4c1d95;
    border-radius: 14px;
    padding: 8px 14px;
}

QFrame.stat-card, QFrame.fx-card, QFrame#Card {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #181822, stop:1 #101018);
    border-top: 1px solid #2D2D44;
    border-left: 1px solid #232338;
    border-right: 1px solid #232338;
    border-bottom: 3px solid #050508;
    border-radius: 14px;
    padding: 10px 12px;
}
QFrame.stat-card:hover, QFrame.fx-card:hover {
    border-top: 1px solid #00f0ff;
    border-left: 1px solid #ff007f;
    border-right: 1px solid #a855f7;
    border-bottom: 3px solid #7e22ce;
}

QFrame#ThemeSegment {
    background-color: #0D0D14;
    border: 1px solid #3B2F63;
    border-radius: 10px;
    padding: 2px;
}

QLabel.card-title {
    color: #cbd5e1;
    font-size: 12px;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel.card-value {
    color: #FFFFFF;
    font-size: 22px;
    font-weight: 800;
    background-color: transparent;
    border: none;
}
QLabel.download-accent {
    color: #00f0ff;
    background-color: transparent;
    border: none;
}
QLabel.upload-accent {
    color: #ff007f;
    background-color: transparent;
    border: none;
}
QLabel.total-accent {
    color: #c084fc;
    background-color: transparent;
    border: none;
}
QLabel.card-subtext {
    color: #94a3b8;
    font-size: 11px;
    background-color: transparent;
    border: none;
}
QLabel.section-accent {
    color: #00f0ff;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel.license-sub {
    color: #00f0ff;
    font-size: 11px;
    font-weight: 700;
    background-color: transparent;
    border: none;
}
QLabel#ping_badge {
    background-color: #101018;
    color: #00f0ff;
    border: 1px solid #00f0ff;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
}
QLabel.vip-badge {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00f0ff, stop:0.5 #8b5cf6, stop:1 #ff007f);
    color: #FFFFFF;
    font-weight: 800;
    font-size: 10px;
    padding: 2px 8px;
    border-radius: 7px;
    border: 1px solid #FFFFFF;
}
QLabel.status-pill {
    background-color: #1e1b4b;
    color: #00f0ff;
    border: 1px solid #00f0ff;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 8px;
}

QTabWidget::pane {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #14141E, stop:1 #0E0E15);
    border-top: 1px solid #2D2D44;
    border-left: 1px solid #232338;
    border-right: 1px solid #232338;
    border-bottom: 3px solid #050508;
    border-radius: 12px;
    top: -1px;
}
QTabBar::tab {
    background-color: #14141E;
    color: #94a3b8;
    padding: 9px 16px;
    margin-right: 4px;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    font-weight: 700;
    font-size: 12px;
    border: 1px solid #232338;
    border-bottom: none;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1E1A30, stop:1 #14141E);
    color: #00f0ff;
    border-top: 2px solid #00f0ff;
    border-left: 1px solid #ff007f;
    border-right: 1px solid #a855f7;
}
QTabBar::tab:hover:!selected {
    background-color: #1C1C2A;
    color: #ff007f;
}

/* 3D Neon Buttons */
QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4d4, stop:0.5 #6366f1, stop:1 #d946ef);
    color: #FFFFFF;
    border-top: 1px solid #67e8f9;
    border-left: 1px solid #38bdf8;
    border-right: 1px solid #e879f9;
    border-bottom: 3px solid #4c1d95;
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 700;
    font-size: 12px;
}
QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ff007f, stop:0.5 #a855f7, stop:1 #00f0ff);
    color: #FFFFFF;
}
QPushButton:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #4c1d95;
}

QPushButton#AccentBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4d4, stop:0.5 #7c3aed, stop:1 #ff007f);
    color: #FFFFFF;
    border-top: 1px solid #67e8f9;
    border-left: 1px solid #00f0ff;
    border-right: 1px solid #ff007f;
    border-bottom: 3px solid #4c1d95;
}
QPushButton#AccentBtn:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #4c1d95;
}

QPushButton.btn-secondary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #232338, stop:1 #161624);
    color: #00f0ff;
    border-top: 1px solid #3B3B5C;
    border-left: 1px solid #2A2A44;
    border-right: 1px solid #2A2A44;
    border-bottom: 3px solid #07070D;
    border-radius: 9px;
    padding: 6px 12px;
}
QPushButton.btn-secondary:hover {
    border-top: 1px solid #00f0ff;
    border-bottom: 3px solid #ff007f;
    color: #FFFFFF;
}
QPushButton.btn-secondary:pressed {
    padding-top: 8px;
    padding-bottom: 4px;
    border-bottom: 1px solid #07070D;
}

QPushButton.btn-danger {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EF4444, stop:1 #B91C1C);
    color: #FFFFFF;
    border-top: 1px solid #FCA5A5;
    border-left: 1px solid #B91C1C;
    border-right: 1px solid #B91C1C;
    border-bottom: 3px solid #6B1111;
}
QPushButton.btn-danger:pressed {
    padding-top: 9px;
    padding-bottom: 5px;
    border-bottom: 1px solid #6B1111;
}

QPushButton.btn-saver-active {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00f0ff, stop:1 #10b981);
    color: #09090D;
    border-top: 1px solid #FFFFFF;
    border-bottom: 3px solid #065f46;
    font-weight: 800;
}

QPushButton#ThemeBtnIdle {
    background: transparent;
    color: #94a3b8;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton#ThemeBtnIdle:hover {
    color: #00f0ff;
    background-color: #1A1A28;
}
QPushButton#ThemeBtnActive {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4d4, stop:0.5 #8b5cf6, stop:1 #ff007f);
    color: #FFFFFF;
    border-top: 1px solid #67e8f9;
    border-bottom: 2px solid #4c1d95;
    border-radius: 7px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 800;
}

QPushButton.filter-pill {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1D1D2C, stop:1 #13131E);
    color: #94a3b8;
    border-top: 1px solid #2D2D44;
    border-bottom: 2px solid #07070D;
    border-radius: 12px;
    padding: 5px 12px;
    font-weight: 700;
    font-size: 11px;
}
QPushButton.filter-pill:hover {
    border-color: #00f0ff;
    color: #00f0ff;
}
QPushButton.filter-pill:checked, QPushButton.filter-pill-active {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4d4, stop:1 #a855f7);
    color: #FFFFFF;
    border-top: 1px solid #ff007f;
    border-bottom: 2px solid #4c1d95;
}

QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {
    background-color: #101018;
    color: #00f0ff;
    border-top: 2px solid #050508;
    border-left: 1px solid #2D2D44;
    border-right: 1px solid #2D2D44;
    border-bottom: 1px solid #3B3B5C;
    border-radius: 8px;
    padding: 6px 10px;
    font-weight: 600;
}
QComboBox:hover, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #ff007f;
    border-top: 2px solid #ff007f;
}
QLineEdit#search_proc {
    padding-left: 12px;
    font-size: 12px;
    border-radius: 9px;
}
QComboBox QAbstractItemView {
    background-color: #181822;
    border: 1px solid #00f0ff;
    selection-background-color: #8b5cf6;
    selection-color: #FFFFFF;
    color: #F8FAFC;
}

QTextEdit#scan_console {
    background-color: #0A0A10;
    border: 1px solid #2D2D44;
    border-top: 2px solid #050508;
    border-radius: 10px;
    padding: 12px;
    color: #00f0ff;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 11px;
}

QTableWidget {
    background-color: #0D0D14;
    alternate-background-color: #13131E;
    border: 1px solid #232338;
    border-radius: 10px;
    gridline-color: #1D1D2E;
    color: #F8FAFC;
    selection-background-color: #312e81;
    selection-color: #00f0ff;
}
QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1F1F30, stop:1 #141422);
    color: #00f0ff;
    padding: 8px;
    border: none;
    border-right: 1px solid #1D1D2E;
    border-bottom: 2px solid #4c1d95;
    font-weight: 800;
    font-size: 12px;
}
QTableWidget::item {
    padding: 6px;
}

QProgressBar {
    background-color: #0D0D14;
    color: #FFFFFF;
    border-top: 2px solid #050508;
    border-bottom: 1px solid #2D2D44;
    border-radius: 8px;
    text-align: center;
    font-weight: 800;
    height: 16px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00f0ff, stop:0.5 #8b5cf6, stop:1 #ff007f);
    border-radius: 6px;
}

QCheckBox {
    spacing: 7px;
    color: #F8FAFC;
    font-size: 12px;
    background-color: transparent;
    border: none;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #3B3B5C;
    background-color: #101018;
}
QCheckBox::indicator:checked {
    background-color: #00f0ff;
    border: 2px solid #ff007f;
}

QScrollBar:vertical {
    border: none;
    background-color: #0D0D14;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background-color: #2D2D44;
    min-height: 26px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background-color: #ff007f;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    border: none;
    background-color: #0D0D14;
    height: 10px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background-color: #2D2D44;
    min-width: 26px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background-color: #00f0ff;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
QMenu {
    background-color: #181822;
    color: #F8FAFC;
    border: 1px solid #00f0ff;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item:selected {
    background-color: #8b5cf6;
    color: #FFFFFF;
    border-radius: 5px;
}
QToolTip {
    background-color: #181822;
    color: #00f0ff;
    border: 1px solid #ff007f;
    border-radius: 6px;
    padding: 4px 8px;
}
"""
