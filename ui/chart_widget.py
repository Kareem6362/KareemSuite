from collections import deque
from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QLinearGradient, QFont, QPainterPath
from PyQt6.QtCore import Qt, QRectF, QPointF
from utils import format_speed

class RealtimeSpeedChart(QWidget):
    """عنصر رسم بياني فائق السرعة والانسيابية لعرض حركة التحميل والرفع لحظياً"""
    
    def __init__(self, max_points: int = 60, parent=None):
        super().__init__(parent)
        self.max_points = max_points
        self.download_history = deque([0.0] * max_points, maxlen=max_points)
        self.upload_history = deque([0.0] * max_points, maxlen=max_points)
        
        self.peak_download = 0.0
        self.peak_upload = 0.0
        
        self.setMinimumHeight(180)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

    def add_data(self, download_speed: float, upload_speed: float):
        """إضافة نقطة جديدة وتحديث الرسم فقط إذا كان العنصر ظاهراً لتقليل استهلاك المعالج"""
        self.download_history.append(download_speed)
        self.upload_history.append(upload_speed)
        
        if download_speed > self.peak_download:
            self.peak_download = download_speed
        if upload_speed > self.peak_upload:
            self.peak_upload = upload_speed
            
        if self.isVisible():
            self.update()

    def reset_peaks(self):
        self.peak_download = max(self.download_history) if self.download_history else 0.0
        self.peak_upload = max(self.upload_history) if self.upload_history else 0.0
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        w = self.width()
        h = self.height()
        
        # خلفية الرسم البياني
        bg_rect = QRectF(0, 0, w, h)
        painter.setBrush(QBrush(QColor(15, 23, 42))) # #0f172a
        painter.setPen(QPen(QColor(30, 41, 59), 1))
        painter.drawRoundedRect(bg_rect, 12, 12)
        
        # هوامش داخلية للرسم
        margin_top = 35
        margin_bottom = 25
        margin_left = 65
        margin_right = 20
        
        plot_w = w - margin_left - margin_right
        plot_h = h - margin_top - margin_bottom
        
        if plot_w <= 0 or plot_h <= 0:
            painter.end()
            return
            
        # حساب أقصى سرعة لتحديد مقياس المحور الرأسي
        max_val = max(max(self.download_history), max(self.upload_history), 1024 * 10) # 10 KB/s كحد أدنى
        # تقريب القيمة لأقرب مضاعف جميل
        scale_max = max_val * 1.2
        
        # رسم خطوط الشبكة الأفقية والمقاييس (3 خطوط)
        grid_pen = QPen(QColor(30, 41, 59), 1, Qt.PenStyle.DashLine)
        text_pen = QPen(QColor(100, 116, 139))
        font = QFont("Segoe UI", 8)
        painter.setFont(font)
        
        for i in range(4):
            y_ratio = i / 3.0
            y = margin_top + plot_h * (1.0 - y_ratio)
            val = scale_max * y_ratio
            
            painter.setPen(grid_pen)
            painter.drawLine(int(margin_left), int(y), int(margin_left + plot_w), int(y))
            
            painter.setPen(text_pen)
            label = format_speed(val)
            painter.drawText(QRectF(5, y - 9, margin_left - 10, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)
            
        # دالة مساعدة لحساب إحداثيات النقاط
        step_x = plot_w / (self.max_points - 1)
        
        def build_path(data_series):
            path = QPainterPath()
            polygon_path = QPainterPath()
            
            first = True
            for idx, val in enumerate(data_series):
                x = margin_left + idx * step_x
                clamped_val = min(val, scale_max)
                y = margin_top + plot_h * (1.0 - (clamped_val / scale_max))
                
                if first:
                    path.moveTo(x, y)
                    polygon_path.moveTo(x, margin_top + plot_h)
                    polygon_path.lineTo(x, y)
                    first = False
                else:
                    path.lineTo(x, y)
                    polygon_path.lineTo(x, y)
                    
            if not first:
                last_x = margin_left + (len(data_series) - 1) * step_x
                polygon_path.lineTo(last_x, margin_top + plot_h)
                polygon_path.closeSubpath()
                
            return path, polygon_path

        # 1. رسم منحنى التحميل (Download - أخضر زمردي)
        dl_path, dl_poly = build_path(self.download_history)
        
        dl_gradient = QLinearGradient(0, margin_top, 0, margin_top + plot_h)
        dl_gradient.setColorAt(0, QColor(16, 185, 129, 90))
        dl_gradient.setColorAt(1, QColor(16, 185, 129, 5))
        painter.fillPath(dl_poly, QBrush(dl_gradient))
        
        painter.setPen(QPen(QColor(16, 185, 129), 2))
        painter.drawPath(dl_path)
        
        # 2. رسم منحنى الرفع (Upload - أزرق نيون)
        ul_path, ul_poly = build_path(self.upload_history)
        
        ul_gradient = QLinearGradient(0, margin_top, 0, margin_top + plot_h)
        ul_gradient.setColorAt(0, QColor(56, 189, 248, 80))
        ul_gradient.setColorAt(1, QColor(56, 189, 248, 5))
        painter.fillPath(ul_poly, QBrush(ul_gradient))
        
        painter.setPen(QPen(QColor(56, 189, 248), 2))
        painter.drawPath(ul_path)
        
        # رسم العنوان ودليل الألوان (Legend) بالأعلى
        legend_font = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        painter.setFont(legend_font)
        
        # علامة التحميل
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(16, 185, 129)))
        painter.drawRoundedRect(QRectF(margin_left, 12, 10, 10), 3, 3)
        painter.setPen(QPen(QColor(226, 232, 240)))
        painter.drawText(margin_left + 16, 21, f"التحميل (Peak: {format_speed(self.peak_download)})")
        
        # علامة الرفع
        offset_ul = margin_left + 220
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(56, 189, 248)))
        painter.drawRoundedRect(QRectF(offset_ul, 12, 10, 10), 3, 3)
        painter.setPen(QPen(QColor(226, 232, 240)))
        painter.drawText(offset_ul + 16, 21, f"الرفع (Peak: {format_speed(self.peak_upload)})")
        
        # إشارة لآخر 60 ثانية بالأسفل
        bottom_font = QFont("Segoe UI", 8)
        painter.setFont(bottom_font)
        painter.setPen(QPen(QColor(100, 116, 139)))
        painter.drawText(QRectF(margin_left, h - 20, plot_w, 15), Qt.AlignmentFlag.AlignHCenter, "← آخر 60 ثانية (معدل التحديث: 1 ثانية) →")
        
        painter.end()
