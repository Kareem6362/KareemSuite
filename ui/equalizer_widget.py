import math
from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QLinearGradient, QFont, QPainterPath
from PyQt6.QtCore import Qt, QRectF, QPointF
from utils import format_speed

class NetworkEqualizerWidget(QWidget):
    """عنصر تفاعلي يحاكي معادل الصوت في FxSound ولكن لسرعات ونبضات شبكة الإنترنت مع عقد دائرية ومقابض مضيئة"""
    
    def __init__(self, num_nodes: int = 8, parent=None):
        super().__init__(parent)
        self.num_nodes = num_nodes
        self.node_values = [0.0] * num_nodes # قيم السرعة اللحظية في العقد
        self.node_labels = ["60s", "50s", "40s", "30s", "20s", "15s", "5s", "الآن"]
        self.setMinimumHeight(150)
        self.hovered_node = -1
        self.setMouseTracking(True)

    def update_history(self, recent_speeds: list[float]):
        """تحديث نقاط المعادل بناءً على سجل السرعات الأخير"""
        if not recent_speeds:
            return
            
        step = max(1, len(recent_speeds) // self.num_nodes)
        new_vals = []
        for i in range(self.num_nodes):
            idx = min(len(recent_speeds) - 1, i * step)
            new_vals.append(recent_speeds[idx])
            
        self.node_values = new_vals
        self.update()

    def mouseMoveEvent(self, event):
        pos = event.position()
        w = self.width()
        margin = 40
        plot_w = w - 2 * margin
        step = plot_w / (self.num_nodes - 1)
        
        found = -1
        for i in range(self.num_nodes):
            x = margin + i * step
            if abs(pos.x() - x) < 20:
                found = i
                break
                
        if found != self.hovered_node:
            self.hovered_node = found
            self.update()

    def leaveEvent(self, event):
        self.hovered_node = -1
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        w = self.width()
        h = self.height()
        
        # خلفية أنيقة
        bg_rect = QRectF(0, 0, w, h)
        painter.setBrush(QBrush(QColor(18, 21, 28)))
        painter.setPen(QPen(QColor(30, 41, 59), 1))
        painter.drawRoundedRect(bg_rect, 12, 12)
        
        margin_x = 45
        margin_top = 35
        margin_bottom = 35
        plot_w = w - 2 * margin_x
        plot_h = h - margin_top - margin_bottom
        
        if plot_w <= 0 or plot_h <= 0:
            painter.end()
            return
            
        max_val = max(max(self.node_values), 1024 * 50) # 50 KB/s كحد أدنى للمقياس
        scale_max = max_val * 1.25
        step_x = plot_w / (self.num_nodes - 1)
        
        # 1. رسم الخطوط العمودية المنقطة (FxSound Dashed Vertical Stems)
        dot_pen = QPen(QColor(56, 189, 248, 40), 1, Qt.PenStyle.DashLine)
        painter.setPen(dot_pen)
        for i in range(self.num_nodes):
            x = margin_x + i * step_x
            painter.drawLine(int(x), int(margin_top), int(x), int(margin_top + plot_h))
            
        # 2. بناء مسار المنحنى المضيء والعقد
        path = QPainterPath()
        poly = QPainterPath()
        points = []
        
        for i, val in enumerate(self.node_values):
            x = margin_x + i * step_x
            clamped = min(val, scale_max)
            y = margin_top + plot_h * (1.0 - (clamped / scale_max))
            points.append(QPointF(x, y))
            
            if i == 0:
                path.moveTo(x, y)
                poly.moveTo(x, margin_top + plot_h)
                poly.lineTo(x, y)
            else:
                path.lineTo(x, y)
                poly.lineTo(x, y)
                
        poly.lineTo(margin_x + (self.num_nodes - 1) * step_x, margin_top + plot_h)
        poly.closeSubpath()
        
        # ملء تحت المنحنى بتدرج أزرق سماوي ناعم
        gradient = QLinearGradient(0, margin_top, 0, margin_top + plot_h)
        gradient.setColorAt(0.0, QColor(14, 165, 233, 60))
        gradient.setColorAt(1.0, QColor(14, 165, 233, 0))
        painter.fillPath(poly, QBrush(gradient))
        
        # رسم الخط الرابط النيون (Neon Cyan Line)
        line_pen = QPen(QColor(56, 189, 248), 2)
        painter.setPen(line_pen)
        painter.drawPath(path)
        
        # 3. رسم العقد الدائرية المضيئة (Interactive Glowing Nodes)
        font_val = QFont("Segoe UI", 8, QFont.Weight.Bold)
        font_lbl = QFont("Segoe UI", 8)
        
        for i, pt in enumerate(points):
            is_hover = (i == self.hovered_node)
            radius = 6 if not is_hover else 9
            
            # توهج خارجي للعقدة
            if is_hover:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(QColor(56, 189, 248, 80)))
                painter.drawEllipse(pt, radius + 4, radius + 4)
                
            # جسم العقدة
            painter.setPen(QPen(QColor(255, 255, 255) if is_hover else QColor(186, 230, 253), 2))
            painter.setBrush(QBrush(QColor(14, 165, 233) if not is_hover else QColor(56, 189, 248)))
            painter.drawEllipse(pt, radius, radius)
            
            # كتابة القيمة فوق العقدة
            painter.setFont(font_val)
            painter.setPen(QPen(QColor(241, 245, 249) if not is_hover else QColor(56, 189, 248)))
            val_text = format_speed(self.node_values[i])
            painter.drawText(QRectF(pt.x() - 40, pt.y() - 22, 80, 16), Qt.AlignmentFlag.AlignCenter, val_text)
            
            # تسمية الزمن تحت في الأسفل (مثل ترددات FxSound 62Hz, 101Hz)
            painter.setFont(font_lbl)
            painter.setPen(QPen(QColor(100, 116, 139)))
            painter.drawText(QRectF(pt.x() - 30, h - 22, 60, 16), Qt.AlignmentFlag.AlignCenter, self.node_labels[i])
            
        painter.end()
