"""
SnapLens — أداة التقاط وقص لقطات الشاشة الذكية
التقاط فوري وقص ذكي للشاشة بدقة HiDPI مع دعم تعدد الشاشات والحفظ التلقائي والنسخ الفوري للحافظة.
"""

import sys
import os
import json
import ctypes
import tempfile
import subprocess
import winsound
from pathlib import Path
from datetime import datetime

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QFileDialog, QMessageBox,
    QCheckBox, QComboBox, QScrollArea
)
from PyQt6.QtCore import Qt, QTimer, QRect, pyqtSignal
from PyQt6.QtGui import (
    QGuiApplication, QPixmap, QPainter, QPen, QColor,
    QFont, QIcon, QKeySequence, QShortcut
)

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import ui_theme

APP_BRAND = "SnapLens"
APP_ACCENT = "#06b6d4"
APP_HOVER = "#22d3ee"
APP_LIP = "#155e75"
ICON_PATH = TOOLS_DIR / "icons" / "snaplens.ico"

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quick_shot_config.json")
DEFAULT_PICTURES = os.path.join(os.path.expanduser("~"), "Pictures", "QuickShot")


def load_config():
    defaults = {
        "save_dir": DEFAULT_PICTURES,
        "auto_copy": True,
        "play_sound": True,
        "hide_before_capture": True,
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                defaults.update(data)
        except Exception:
            pass
    if not defaults.get("save_dir"):
        defaults["save_dir"] = DEFAULT_PICTURES
    return defaults


def save_config(cfg):
    try:
        cfg_dir = os.path.dirname(CONFIG_PATH) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".qshot_cfg_", suffix=".tmp", dir=cfg_dir)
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


def play_shutter_sound():
    try:
        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception:
        pass


def capture_virtual_desktop():
    """Capture all connected screens onto a single HiDPI-accurate QPixmap and return (pixmap, virtual_rect)."""
    screens = QGuiApplication.screens()
    if not screens:
        return QPixmap(), QRect()

    if len(screens) == 1:
        scr = screens[0]
        pix = scr.grabWindow(0)
        return pix, scr.geometry()

    virtual_rect = QRect()
    max_dpr = 1.0
    for scr in screens:
        virtual_rect = virtual_rect.united(scr.geometry())
        max_dpr = max(max_dpr, float(scr.devicePixelRatio() or 1.0))

    canvas_w = max(1, int(round(virtual_rect.width() * max_dpr)))
    canvas_h = max(1, int(round(virtual_rect.height() * max_dpr)))
    combined = QPixmap(canvas_w, canvas_h)
    combined.fill(QColor(0, 0, 0))
    combined.setDevicePixelRatio(max_dpr)

    painter = QPainter(combined)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for scr in screens:
        geo = scr.geometry()
        scr_pix = scr.grabWindow(0)
        target_rect = QRect(
            geo.x() - virtual_rect.x(),
            geo.y() - virtual_rect.y(),
            geo.width(),
            geo.height(),
        )
        painter.drawPixmap(target_rect, scr_pix)
    painter.end()
    return combined, virtual_rect


class SnippingOverlay(QWidget):
    """نافذة ملء الشاشة (تدعم تعدد الشاشات و HiDPI) لاختيار منطقة القص بالسحب والإفلات"""
    snippet_captured = pyqtSignal(QPixmap)
    cancelled = pyqtSignal()

    def __init__(self, full_pixmap: QPixmap, virtual_rect: QRect):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

        self.full_pixmap = full_pixmap
        self.virtual_rect = virtual_rect
        self.start_pos = None
        self.current_pos = None
        self.is_drawing = False
        self._did_emit = False

        self.setGeometry(virtual_rect)

    def _finish_cancel(self):
        if not self._did_emit:
            self._did_emit = True
            self.close()
            self.cancelled.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_pos = event.position().toPoint()
            self.current_pos = self.start_pos
            self.is_drawing = True
            self.update()
        elif event.button() == Qt.MouseButton.RightButton:
            self._finish_cancel()

    def mouseMoveEvent(self, event):
        if self.is_drawing:
            self.current_pos = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.is_drawing:
            self.is_drawing = False
            rect = QRect(self.start_pos, self.current_pos).normalized()
            if rect.width() > 8 and rect.height() > 8 and self.width() > 0 and self.height() > 0:
                # Map logical overlay coordinates to exact physical pixmap pixels (HiDPI-safe!)
                scale_x = self.full_pixmap.width() / float(self.width())
                scale_y = self.full_pixmap.height() / float(self.height())
                phys_rect = QRect(
                    int(round(rect.x() * scale_x)),
                    int(round(rect.y() * scale_y)),
                    int(round(rect.width() * scale_x)),
                    int(round(rect.height() * scale_y)),
                ).intersected(self.full_pixmap.rect())

                if phys_rect.width() > 4 and phys_rect.height() > 4:
                    cropped = self.full_pixmap.copy(phys_rect)
                    cropped.setDevicePixelRatio(1.0)
                    self._did_emit = True
                    self.close()
                    self.snippet_captured.emit(cropped)
                    return

            self._finish_cancel()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._finish_cancel()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw frozen desktop capture across the exact widget rect (no HiDPI offset!)
        painter.drawPixmap(self.rect(), self.full_pixmap)

        dim_color = QColor(2, 6, 23, 135)

        if self.start_pos and self.current_pos:
            rect = QRect(self.start_pos, self.current_pos).normalized().intersected(self.rect())

            # Dim only the 4 regions outside the selection so selected region remains crystal clear & opaque
            w, h = self.width(), self.height()
            painter.fillRect(0, 0, w, rect.top(), dim_color)
            painter.fillRect(0, rect.bottom() + 1, w, h - rect.bottom() - 1, dim_color)
            painter.fillRect(0, rect.top(), rect.left(), rect.height(), dim_color)
            painter.fillRect(rect.right() + 1, rect.top(), w - rect.right() - 1, rect.height(), dim_color)

            # Crisp neon cyan selection border
            pen = QPen(QColor(56, 189, 248), 2, Qt.PenStyle.SolidLine)
            painter.setPen(pen)
            painter.drawRect(rect)

            # Physical pixel dimensions badge
            scale_x = self.full_pixmap.width() / float(max(1, self.width()))
            scale_y = self.full_pixmap.height() / float(max(1, self.height()))
            pw = int(round(rect.width() * scale_x))
            ph = int(round(rect.height() * scale_y))
            info_text = f" {pw} × {ph} px "

            font = QFont("Segoe UI", 10, QFont.Weight.Bold)
            painter.setFont(font)
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(info_text) + 14
            th = 24
            text_x = min(rect.x(), max(0, self.width() - tw - 6))
            text_y = rect.y() - th - 6 if rect.y() >= th + 8 else rect.y() + 8
            bg_rect = QRect(text_x, text_y, tw, th)
            painter.setBrush(QColor(15, 23, 42, 230))
            painter.setPen(QPen(QColor(56, 189, 248), 1))
            painter.drawRoundedRect(bg_rect, 6, 6)
            painter.setPen(QColor(248, 250, 252))
            painter.drawText(bg_rect, Qt.AlignmentFlag.AlignCenter, info_text)
        else:
            painter.fillRect(self.rect(), dim_color)
            hint = "اسحب بالماوس لتحديد منطقة القص  •  Esc أو كليك يمين للإلغاء"
            font = QFont("Segoe UI", 12, QFont.Weight.Bold)
            painter.setFont(font)
            fm = painter.fontMetrics()
            hw = fm.horizontalAdvance(hint) + 32
            hh = 38
            hx = (self.width() - hw) // 2
            hy = 28
            hint_rect = QRect(hx, hy, hw, hh)
            painter.setBrush(QColor(15, 23, 42, 225))
            painter.setPen(QPen(QColor(56, 189, 248), 1))
            painter.drawRoundedRect(hint_rect, 10, 10)
            painter.setPen(QColor(248, 250, 252))
            painter.drawText(hint_rect, Qt.AlignmentFlag.AlignCenter, hint)


def _build_stylesheet(mode: str) -> str:
    is_light = str(mode).lower() == "light"
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=APP_ACCENT, accent_hover=APP_HOVER, accent_lip=APP_LIP
    )
    if is_light:
        preview_bg = "#EAE5DC"
        preview_border = "#C4BDB0"
        path_bg = "#EAE5DC"
        path_border = "#CFC8BC"
        path_fg = "#0E7490"
    else:
        preview_bg = "#111114"
        preview_border = "#363640"
        path_bg = "#111114"
        path_border = "#2E2E36"
        path_fg = "#22D3EE"

    extra = f"""
QFrame#PreviewBox {{
    background-color: {preview_bg};
    border: 2px dashed {preview_border};
    border-radius: 12px;
}}
QLabel#PathBox {{
    background-color: {path_bg};
    color: {path_fg};
    padding: 8px 12px;
    border-radius: 9px;
    font-weight: 700;
    font-size: 12px;
    border: 1px solid {path_border};
}}
QPushButton#BigActionBtn {{
    padding: 12px 18px;
    font-size: 14px;
    font-weight: 800;
}}
"""
    return base + extra


class QuickShotApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — التقاط وقص لقطات الشاشة الذكية")
        self.resize(700, 740)
        self.setMinimumSize(460, 500)

        self._theme_mode = ui_theme.get_saved_theme()
        self._ui_hidden = False
        self._meta_kind = "muted"

        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self.cfg = load_config()
        os.makedirs(self.cfg["save_dir"], exist_ok=True)

        self.last_pixmap = None
        self.last_saved_path = None
        self.snipping_window = None

        self.countdown_timer = QTimer(self)
        self.countdown_timer.setInterval(1000)
        self.countdown_timer.timeout.connect(self.on_countdown_tick)
        self.countdown_left = 0
        self.pending_capture_mode = "full"

        self.init_ui()

        # Quick keyboard shortcuts when focused
        QShortcut(QKeySequence("Ctrl+Shift+F"), self, activated=self.trigger_fullscreen_capture)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self, activated=self.trigger_snipping)

    def _tone(self, kind: str) -> str:
        is_light = self._theme_mode == "light"
        palette = {
            "muted": "#5C574F" if is_light else "#A1A1AA",
            "ok": "#15803D" if is_light else "#4ADE80",
            "warn": "#B45309" if is_light else "#FBBF24",
            "err": "#B91C1C" if is_light else "#F87171",
            "accent": "#0E7490" if is_light else "#22D3EE",
        }
        return palette.get(kind, palette["muted"])

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        self._sync_theme_btns(self._theme_mode)
        self.timer_status_lbl.setStyleSheet(
            f"font-weight: 800; color: {self._tone('warn')}; font-size: 13px;"
        )
        self.meta_lbl.setStyleSheet(
            f"color: {self._tone(self._meta_kind)}; font-size: 12px; font-weight: 700;"
        )
        if not self.last_pixmap:
            self.preview_img_lbl.setStyleSheet(
                f"color: {self._tone('muted')}; font-weight: bold; padding: 28px;"
            )

    def _on_tray_hide(self):
        self._ui_hidden = True

    def _on_tray_show(self):
        self._ui_hidden = False
        if self.last_pixmap and not self.last_pixmap.isNull():
            self._render_preview()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer_layout = QVBoxLayout(central)
        outer_layout.setContentsMargins(16, 14, 16, 14)
        outer_layout.setSpacing(10)

        # 1. Header
        header = QFrame()
        header.setObjectName("Card")
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(16, 12, 16, 12)
        h_layout.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        title = QLabel(f"📸 {APP_BRAND}")
        title.setObjectName("AccentTitle")
        badge = QLabel("HiDPI")
        badge.setObjectName("Badge")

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
        )

        top_row.addWidget(title)
        top_row.addWidget(badge)
        top_row.addStretch()
        top_row.addWidget(theme_widget)
        top_row.addWidget(self.hide_btn)
        h_layout.addLayout(top_row)

        desc = QLabel("التقاط وقص لقطات الشاشة بدقة HiDPI كاملة مع دعم تعدد الشاشات والحفظ والنسخ الفوري")
        desc.setObjectName("Subtitle")
        desc.setWordWrap(True)
        h_layout.addWidget(desc)
        outer_layout.addWidget(header)

        # Scrollable main body so narrow/short sizes never clip
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        main_layout = QVBoxLayout(body)
        main_layout.setContentsMargins(0, 0, 4, 0)
        main_layout.setSpacing(10)
        scroll.setWidget(body)
        outer_layout.addWidget(scroll, 1)

        # 2. Main Capture Card
        cap_card = QFrame()
        cap_card.setObjectName("Card")
        c_layout = QVBoxLayout(cap_card)
        c_layout.setContentsMargins(16, 14, 16, 14)
        c_layout.setSpacing(10)

        cap_top = QHBoxLayout()
        card_title = QLabel("⚡ أدوات الالتقاط الفورية:")
        card_title.setStyleSheet("font-weight: 800; font-size: 14px;")
        cap_top.addWidget(card_title)
        cap_top.addStretch()

        self.screen_combo = QComboBox()
        self._populate_screen_selector()
        cap_top.addWidget(self.screen_combo)
        c_layout.addLayout(cap_top)

        btns_row = QHBoxLayout()
        btns_row.setSpacing(10)

        self.btn_fullscreen = QPushButton("🖥️ تصوير الشاشة كاملة")
        self.btn_fullscreen.setObjectName("AccentBtn")
        self.btn_fullscreen.setMinimumHeight(44)
        self.btn_fullscreen.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fullscreen.clicked.connect(self.trigger_fullscreen_capture)

        self.btn_snip = QPushButton("✂️ قص وتحديد منطقة")
        self.btn_snip.setObjectName("BigActionBtn")
        self.btn_snip.setMinimumHeight(44)
        self.btn_snip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_snip.clicked.connect(self.trigger_snipping)

        btns_row.addWidget(self.btn_fullscreen, 1)
        btns_row.addWidget(self.btn_snip, 1)
        c_layout.addLayout(btns_row)

        # Timer Row
        timer_row = QHBoxLayout()
        timer_row.setSpacing(6)

        timer_lbl = QLabel("⏱️ مؤقت:")
        timer_lbl.setObjectName("Subtitle")
        timer_row.addWidget(timer_lbl)

        self.delay_btns = []
        for sec in [3, 5, 10]:
            btn = QPushButton(f"{sec}ث")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked, s=sec: self.start_delayed_capture(s))
            timer_row.addWidget(btn)
            self.delay_btns.append(btn)

        self.btn_cancel_timer = QPushButton("✖ إلغاء")
        self.btn_cancel_timer.setObjectName("DangerBtn")
        self.btn_cancel_timer.setVisible(False)
        self.btn_cancel_timer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel_timer.clicked.connect(self.cancel_delayed_capture)
        timer_row.addWidget(self.btn_cancel_timer)

        timer_row.addStretch()
        self.timer_status_lbl = QLabel("")
        timer_row.addWidget(self.timer_status_lbl)
        c_layout.addLayout(timer_row)

        main_layout.addWidget(cap_card)

        # 3. Save Location & Settings Card
        settings_card = QFrame()
        settings_card.setObjectName("Card")
        s_layout = QVBoxLayout(settings_card)
        s_layout.setContentsMargins(16, 14, 16, 14)
        s_layout.setSpacing(10)

        path_header = QHBoxLayout()
        loc_title = QLabel("📁 مجلد حفظ الصور:")
        loc_title.setStyleSheet("font-weight: 800; font-size: 13px;")
        path_header.addWidget(loc_title)
        path_header.addStretch()

        self.change_folder_btn = QPushButton("تغيير...")
        self.change_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.change_folder_btn.clicked.connect(self.choose_save_folder)
        path_header.addWidget(self.change_folder_btn)

        self.open_folder_btn = QPushButton("📂 فتح")
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.clicked.connect(self.open_save_folder)
        path_header.addWidget(self.open_folder_btn)
        s_layout.addLayout(path_header)

        self.path_display = QLabel(self.cfg["save_dir"])
        self.path_display.setObjectName("PathBox")
        self.path_display.setWordWrap(True)
        s_layout.addWidget(self.path_display)

        # Checkboxes
        opts_row = QHBoxLayout()
        opts_row.setSpacing(10)
        self.cb_auto_copy = QCheckBox("📋 نسخ للحافظة")
        self.cb_auto_copy.setChecked(bool(self.cfg.get("auto_copy", True)))
        self.cb_auto_copy.toggled.connect(self.update_options)

        self.cb_hide_window = QCheckBox("👁️ إخفاء عند التصوير")
        self.cb_hide_window.setChecked(bool(self.cfg.get("hide_before_capture", True)))
        self.cb_hide_window.toggled.connect(self.update_options)

        self.cb_play_sound = QCheckBox("🔊 صوت")
        self.cb_play_sound.setChecked(bool(self.cfg.get("play_sound", True)))
        self.cb_play_sound.toggled.connect(self.update_options)

        opts_row.addWidget(self.cb_auto_copy)
        opts_row.addWidget(self.cb_hide_window)
        opts_row.addWidget(self.cb_play_sound)
        opts_row.addStretch()
        s_layout.addLayout(opts_row)

        main_layout.addWidget(settings_card)

        # 4. Preview & Actions Card
        preview_card = QFrame()
        preview_card.setObjectName("Card")
        p_layout = QVBoxLayout(preview_card)
        p_layout.setContentsMargins(16, 14, 16, 14)
        p_layout.setSpacing(10)

        p_header = QHBoxLayout()
        p_title = QLabel("🖼️ آخر لقطة شاشة:")
        p_title.setStyleSheet("font-weight: 800; font-size: 13px;")
        p_header.addWidget(p_title)

        self.meta_lbl = QLabel("لم يتم التقاط أي لقطة بعد")
        p_header.addStretch()
        p_header.addWidget(self.meta_lbl)
        p_layout.addLayout(p_header)

        # Image preview box
        self.preview_frame = QFrame()
        self.preview_frame.setObjectName("PreviewBox")
        pf_layout = QVBoxLayout(self.preview_frame)
        pf_layout.setContentsMargins(6, 6, 6, 6)

        self.preview_img_lbl = QLabel("انقر على أحد أزرار الالتقاط بالأعلى لبدء التصوير")
        self.preview_img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_img_lbl.setWordWrap(True)
        self.preview_img_lbl.setMinimumHeight(150)
        pf_layout.addWidget(self.preview_img_lbl)
        p_layout.addWidget(self.preview_frame, 1)

        # Action Buttons on captured image
        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.btn_copy_again = QPushButton("📋 نسخ")
        self.btn_copy_again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_again.clicked.connect(self.copy_current_to_clipboard)
        self.btn_copy_again.setEnabled(False)

        self.btn_open_paint = QPushButton("🎨 الرسام")
        self.btn_open_paint.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_paint.clicked.connect(self.edit_in_paint)
        self.btn_open_paint.setEnabled(False)

        self.btn_open_viewer = QPushButton("👁️ عرض")
        self.btn_open_viewer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_viewer.clicked.connect(self.view_image)
        self.btn_open_viewer.setEnabled(False)

        self.btn_delete = QPushButton("🗑️ حذف")
        self.btn_delete.setObjectName("DangerBtn")
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.clicked.connect(self.delete_image)
        self.btn_delete.setEnabled(False)

        action_row.addWidget(self.btn_copy_again)
        action_row.addWidget(self.btn_open_paint)
        action_row.addWidget(self.btn_open_viewer)
        action_row.addWidget(self.btn_delete)
        p_layout.addLayout(action_row)

        main_layout.addWidget(preview_card, 1)

        self._apply_theme(self._theme_mode)

    def _populate_screen_selector(self):
        self.screen_combo.clear()
        self.screen_combo.addItem("الشاشة الأساسية", "primary")
        screens = QGuiApplication.screens()
        if len(screens) > 1:
            self.screen_combo.addItem(f"كل الشاشات ({len(screens)})", "all")
            for idx, scr in enumerate(screens, 1):
                g = scr.geometry()
                dpr = scr.devicePixelRatio()
                pw = int(round(g.width() * dpr))
                ph = int(round(g.height() * dpr))
                self.screen_combo.addItem(f"شاشة {idx} ({pw}×{ph})", idx - 1)

    def update_options(self):
        self.cfg["auto_copy"] = self.cb_auto_copy.isChecked()
        self.cfg["hide_before_capture"] = self.cb_hide_window.isChecked()
        self.cfg["play_sound"] = self.cb_play_sound.isChecked()
        save_config(self.cfg)

    def choose_save_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "اختر مجلد حفظ لقطات الشاشة", self.cfg["save_dir"])
        if folder:
            self.cfg["save_dir"] = folder
            save_config(self.cfg)
            self.path_display.setText(folder)

    def open_save_folder(self):
        os.makedirs(self.cfg["save_dir"], exist_ok=True)
        try:
            os.startfile(self.cfg["save_dir"])
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح المجلد:\n{e}")

    def _restore_main_window(self):
        self._ui_hidden = False
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def trigger_fullscreen_capture(self):
        if self.cb_hide_window.isChecked():
            self.hide()
            QTimer.singleShot(280, self._do_fullscreen_capture)
        else:
            self._do_fullscreen_capture()

    def _do_fullscreen_capture(self):
        mode = self.screen_combo.currentData()
        pixmap = QPixmap()
        if mode == "all":
            pixmap, _ = capture_virtual_desktop()
            if not pixmap.isNull():
                pixmap.setDevicePixelRatio(1.0)
        elif isinstance(mode, int):
            screens = QGuiApplication.screens()
            if 0 <= mode < len(screens):
                pixmap = screens[mode].grabWindow(0)
                pixmap.setDevicePixelRatio(1.0)
        if pixmap.isNull():
            screen = QGuiApplication.primaryScreen()
            if screen:
                pixmap = screen.grabWindow(0)
                pixmap.setDevicePixelRatio(1.0)

        self._restore_main_window()
        if not pixmap.isNull():
            self.process_captured_pixmap(pixmap)

    def trigger_snipping(self):
        if self.cb_hide_window.isChecked():
            self.hide()
            QTimer.singleShot(280, self._launch_snipping_overlay)
        else:
            self._launch_snipping_overlay()

    def _launch_snipping_overlay(self):
        full_pixmap, virtual_rect = capture_virtual_desktop()
        if full_pixmap.isNull() or virtual_rect.isEmpty():
            self._restore_main_window()
            return
        self.snipping_window = SnippingOverlay(full_pixmap, virtual_rect)
        self.snipping_window.snippet_captured.connect(self.on_snippet_received)
        self.snipping_window.cancelled.connect(self.on_snippet_cancelled)
        self.snipping_window.show()
        self.snipping_window.raise_()
        self.snipping_window.activateWindow()

    def on_snippet_received(self, pixmap):
        self.snipping_window = None
        self._restore_main_window()
        self.process_captured_pixmap(pixmap)

    def on_snippet_cancelled(self):
        self.snipping_window = None
        self._restore_main_window()

    def start_delayed_capture(self, seconds):
        self.countdown_left = seconds
        self.pending_capture_mode = "full"
        self.timer_status_lbl.setText(f"⏳ الالتقاط خلال {self.countdown_left} ثوانٍ...")
        self.btn_fullscreen.setEnabled(False)
        self.btn_snip.setEnabled(False)
        for b in self.delay_btns:
            b.setEnabled(False)
        self.btn_cancel_timer.setVisible(True)
        self.countdown_timer.start()

    def cancel_delayed_capture(self):
        self.countdown_timer.stop()
        self.timer_status_lbl.setText("تم إلغاء المؤقت")
        self.btn_cancel_timer.setVisible(False)
        self.btn_fullscreen.setEnabled(True)
        self.btn_snip.setEnabled(True)
        for b in self.delay_btns:
            b.setEnabled(True)

    def on_countdown_tick(self):
        self.countdown_left -= 1
        if self.countdown_left > 0:
            self.timer_status_lbl.setText(f"⏳ الالتقاط خلال {self.countdown_left} ثوانٍ...")
        else:
            self.countdown_timer.stop()
            self.timer_status_lbl.setText("")
            self.btn_cancel_timer.setVisible(False)
            self.btn_fullscreen.setEnabled(True)
            self.btn_snip.setEnabled(True)
            for b in self.delay_btns:
                b.setEnabled(True)
            self.trigger_fullscreen_capture()

    def _unique_save_path(self):
        os.makedirs(self.cfg["save_dir"], exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        base = os.path.join(self.cfg["save_dir"], f"SnapLens_{timestamp}")
        filepath = f"{base}.png"
        counter = 1
        while os.path.exists(filepath):
            filepath = f"{base}_{counter:02d}.png"
            counter += 1
        return filepath

    def _render_preview(self):
        if not self.last_pixmap or self.last_pixmap.isNull():
            return
        max_w = max(460, self.preview_frame.width() - 20)
        max_h = max(180, self.preview_frame.height() - 16)
        scaled = self.last_pixmap.scaled(
            max_w, max_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_img_lbl.setPixmap(scaled)
        self.preview_img_lbl.setStyleSheet("padding: 4px; border: none;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._ui_hidden and self.last_pixmap and not self.last_pixmap.isNull():
            self._render_preview()

    def process_captured_pixmap(self, pixmap):
        if not pixmap or pixmap.isNull():
            return
        self.last_pixmap = pixmap

        # 1. الحفظ التلقائي في المجلد مع منع تضارب الأسماء
        filepath = self._unique_save_path()
        saved_ok = pixmap.save(filepath, "PNG")
        if not saved_ok:
            QMessageBox.critical(self, "خطأ في الحفظ", f"تعذر حفظ اللقطة في:\n{filepath}")
            return
        self.last_saved_path = filepath

        # 2. النسخ التلقائي للحافظة
        copied_txt = ""
        if self.cfg.get("auto_copy", True):
            clipboard = QGuiApplication.clipboard()
            clipboard.setPixmap(pixmap)
            copied_txt = " | تم النسخ للحافظة"

        if self.cfg.get("play_sound", True):
            play_shutter_sound()

        # 3. تحديث واجهة المعاينة
        self._render_preview()

        kb_size = os.path.getsize(filepath) / 1024.0
        size_str = f"{kb_size / 1024:.2f} MB" if kb_size >= 1024 else f"{kb_size:.1f} KB"
        self._set_meta(f"✅ {pixmap.width()}×{pixmap.height()} px | {size_str}{copied_txt}", "ok")

        # تفعيل أزرار العمليات
        self.btn_copy_again.setEnabled(True)
        self.btn_open_paint.setEnabled(True)
        self.btn_open_viewer.setEnabled(True)
        self.btn_delete.setEnabled(True)

    def _set_meta(self, text: str, kind: str = "muted"):
        self._meta_kind = kind
        self.meta_lbl.setText(text)
        self.meta_lbl.setStyleSheet(
            f"color: {self._tone(kind)}; font-size: 12px; font-weight: 700;"
        )

    def copy_current_to_clipboard(self):
        if self.last_pixmap:
            clipboard = QGuiApplication.clipboard()
            clipboard.setPixmap(self.last_pixmap)
            self._set_meta(
                f"📋 تم نسخ الصورة للحافظة ({self.last_pixmap.width()}×{self.last_pixmap.height()} px) — الصق بـ Ctrl+V",
                "accent",
            )

    def edit_in_paint(self):
        if self.last_saved_path and os.path.exists(self.last_saved_path):
            try:
                subprocess.Popen(["mspaint.exe", self.last_saved_path])
            except Exception as e:
                QMessageBox.critical(self, "خطأ", f"تعذر تشغيل الرسام:\n{e}")

    def view_image(self):
        if self.last_saved_path and os.path.exists(self.last_saved_path):
            try:
                os.startfile(self.last_saved_path)
            except Exception as e:
                QMessageBox.critical(self, "خطأ", f"تعذر فتح عارض الصور:\n{e}")

    def delete_image(self):
        if self.last_saved_path and os.path.exists(self.last_saved_path):
            confirm = QMessageBox.question(
                self, "تأكيد الحذف",
                "هل أنت متأكد من حذف هذه اللقطة نهائياً؟",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirm == QMessageBox.StandardButton.Yes:
                try:
                    os.remove(self.last_saved_path)
                    self.last_pixmap = None
                    self.last_saved_path = None
                    self.preview_img_lbl.clear()
                    self.preview_img_lbl.setText("تم حذف اللقطة.")
                    self.preview_img_lbl.setStyleSheet(
                        f"color: {self._tone('muted')}; font-weight: bold; padding: 28px;"
                    )
                    self._set_meta("محذوفة", "err")
                    self.btn_copy_again.setEnabled(False)
                    self.btn_open_paint.setEnabled(False)
                    self.btn_open_viewer.setEnabled(False)
                    self.btn_delete.setEnabled(False)
                except Exception as e:
                    QMessageBox.critical(self, "خطأ", f"تعذر الحذف:\n{e}")

    def closeEvent(self, event):
        self.countdown_timer.stop()
        if getattr(self, "_tray_icon", None) is not None:
            try:
                self._tray_icon.hide()
            except Exception:
                pass
        if self.snipping_window is not None:
            try:
                self.snipping_window.close()
            except Exception:
                pass
        event.accept()


if __name__ == "__main__":
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SnapLens.Studio.App")
        except Exception:
            pass
    app = QApplication(sys.argv)
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    window = QuickShotApp()
    window.show()
    sys.exit(app.exec())
