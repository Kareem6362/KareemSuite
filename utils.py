import os
from pathlib import Path
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QBrush, QPen
from PyQt6.QtCore import Qt, QRectF

BASE_DIR = Path(__file__).resolve().parent


def format_bytes(num_bytes: float, precision: int = 2) -> str:
    """تحويل عدد البايتات إلى صيغة سهلة القراءة (B, KB, MB, GB, TB)"""
    if num_bytes < 0:
        num_bytes = 0
    if num_bytes < 1024:
        return f"{num_bytes:.0f} B"
    elif num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.{precision}f} KB"
    elif num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.{precision}f} MB"
    elif num_bytes < 1024 ** 4:
        return f"{num_bytes / (1024 ** 3):.{precision}f} GB"
    else:
        return f"{num_bytes / (1024 ** 4):.{precision}f} TB"


def format_speed(bytes_per_sec: float) -> str:
    """تنسيق السرعة اللحظية لكل ثانية"""
    return f"{format_bytes(bytes_per_sec)}/s"


def bytes_to_mb(num_bytes: float) -> float:
    """تحويل البايتات إلى ميجابايت بدقة رقمية"""
    return round(num_bytes / (1024 * 1024), 2)


def mb_to_bytes(mb: float) -> int:
    """تحويل الميجابايت إلى بايتات"""
    return int(mb * 1024 * 1024)


def generate_app_icon(size: int = 128) -> QIcon:
    """توليد أو جلب أيقونة برمجية عصرية وجذابة للتطبيق"""
    for icon_name in ("icon.ico", "icon.png"):
        icon_path = BASE_DIR / icon_name
        if icon_path.exists():
            return QIcon(str(icon_path))

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    margin = size * 0.08
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    painter.setBrush(QBrush(QColor(15, 23, 42)))
    painter.setPen(QPen(QColor(56, 189, 248), size * 0.04))
    painter.drawRoundedRect(rect, size * 0.25, size * 0.25)

    pen = QPen(QColor(16, 185, 129), size * 0.06)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    w = size
    h = size
    points = [
        (w * 0.22, h * 0.52),
        (w * 0.38, h * 0.52),
        (w * 0.45, h * 0.30),
        (w * 0.55, h * 0.74),
        (w * 0.63, h * 0.42),
        (w * 0.70, h * 0.52),
        (w * 0.78, h * 0.52),
    ]
    for i in range(len(points) - 1):
        painter.drawLine(int(points[i][0]), int(points[i][1]), int(points[i + 1][0]), int(points[i + 1][1]))

    arrow_pen_dl = QPen(QColor(16, 185, 129), size * 0.05)
    painter.setPen(arrow_pen_dl)
    painter.drawLine(int(w * 0.32), int(h * 0.72), int(w * 0.32), int(h * 0.82))

    arrow_pen_ul = QPen(QColor(6, 182, 212), size * 0.05)
    painter.setPen(arrow_pen_ul)
    painter.drawLine(int(w * 0.68), int(h * 0.28), int(w * 0.68), int(h * 0.18))

    painter.end()
    return QIcon(pixmap)


def set_windows_autostart(app_name: str, app_command: str, enable: bool = True) -> bool:
    """تفعيل أو تعطيل التشغيل التلقائي مع إقلاع نظام ويندوز عبر Registry"""
    try:
        import winreg
        key = winreg.HKEY_CURRENT_USER
        sub_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(key, sub_key, 0, winreg.KEY_ALL_ACCESS) as reg_key:
            if enable:
                cmd = app_command.strip()
                if not (cmd.startswith('"') or " " in cmd and '"' in cmd):
                    cmd = f'"{cmd}"'
                winreg.SetValueEx(reg_key, app_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(reg_key, app_name)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def check_windows_autostart(app_name: str) -> bool:
    """التحقق من حالة التشغيل التلقائي مع ويندوز"""
    try:
        import winreg
        key = winreg.HKEY_CURRENT_USER
        sub_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(key, sub_key, 0, winreg.KEY_READ) as reg_key:
            try:
                winreg.QueryValueEx(reg_key, app_name)
                return True
            except FileNotFoundError:
                return False
    except Exception:
        return False
