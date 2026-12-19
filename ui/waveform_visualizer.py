import math
import random
from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QLinearGradient, QFont
from PyQt6.QtCore import Qt, QTimer, QRectF

class NetworkWaveformVisualizer(QWidget):
    """عنصر مرئي تفاعلي مستوحى من FxSound يحاكي موجات ونبضات الشبكة الحية بـ RGB والأزرق النيون"""
    
    def __init__(self, parent=None, num_bars: int = 54):
        super().__init__(parent)
        self.num_bars = num_bars
        self.setMinimumHeight(120)
        self.setMaximumHeight(160)
        
        # قيم الارتفاع اللحظية لكل شريط
        self.bar_heights = [0.15] * num_bars
        self.target_heights = [0.15] * num_bars
        
        # متغيرات الحركة والطور
        self.phase = 0.0
        self.activity_level = 0.1 # من 0.05 إلى 1.0 بناءً على سرعة النت الحالية
        self.current_dl_speed = 0.0
        self.current_ul_speed = 0.0
        
        # مؤقت الحركة السلسة 30 إطار في الثانية
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._animate_step)
        self.anim_timer.start(33) # ~30 FPS

    def update_activity(self, dl_speed: float, ul_speed: float):
        """تحديث مستوى النبض والتفاعل بناءً على سرعة النت الحقيقية"""
        self.current_dl_speed = dl_speed
        self.current_ul_speed = ul_speed
        
        # حساب مستوى النشاط من 0.15 حتى 1.0
        total_speed_kb = (dl_speed + ul_speed) / 1024.0
        if total_speed_kb <= 5:
            self.activity_level = 0.15 # نبض هادئ
        elif total_speed_kb < 100:
            self.activity_level = 0.35
        elif total_speed_kb < 1000:
            self.activity_level = 0.65
        else:
            self.activity_level = 1.0 # نشاط عالي وسريع

    def _animate_step(self):
        self.phase += 0.12 * (1.0 + self.activity_level * 1.5)
        if self.phase > math.pi * 200:
            self.phase = 0.0
            
        # تحديث ارتفاع الأشرطة بنعومة (Spring interpolation)
        center = self.num_bars / 2.0
        for i in range(self.num_bars):
            dist_from_center = abs(i - center) / center
            # شكل التوزيع الغاوسي (أعلى في المنتصف)
            envelope = math.exp(-2.2 * (dist_from_center ** 2))
            
            # موجات متداخلة
            wave1 = math.sin(self.phase + i * 0.35)
            wave2 = math.cos(self.phase * 0.7 + i * 0.2)
            noise = (random.random() - 0.5) * 0.15 * self.activity_level
            
            val = (0.3 + 0.7 * abs(wave1 * 0.6 + wave2 * 0.4)) * envelope * self.activity_level
            target = max(0.08, min(0.95, val + 0.08 + noise))
            
            # حركة انسيابية نحو الهدف
            self.bar_heights[i] += (target - self.bar_heights[i]) * 0.25
            
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        w = self.width()
        h = self.height()
        
        # خلفية أنيقة داكنة مثل FxSound
        bg_rect = QRectF(0, 0, w, h)
        painter.setBrush(QBrush(QColor(18, 21, 28)))
        painter.setPen(QPen(QColor(30, 41, 59), 1))
        painter.drawRoundedRect(bg_rect, 12, 12)
        
        # رسم الأشرطة العمودية (FxSound Waveform Bars)
        bar_spacing = 3.0
        total_spacing = bar_spacing * (self.num_bars - 1)
        bar_w = max(2.5, (w - 40 - total_spacing) / self.num_bars)
        
        start_x = (w - (self.num_bars * bar_w + total_spacing)) / 2.0
        center_y = h / 2.0
        max_half_h = (h - 26) / 2.0
        
        for i, norm_h in enumerate(self.bar_heights):
            x = start_x + i * (bar_w + bar_spacing)
            bar_half_len = norm_h * max_half_h
            
            # تدرج لوني أزرق نيون وسماوي متألق (Electric Blue & Cyan RGB)
            grad = QLinearGradient(x, center_y - bar_half_len, x, center_y + bar_half_len)
            
            # تأثير RGB لطيف للأشرطة
            ratio = i / float(self.num_bars)
            if ratio < 0.5:
                # من أزرق كهربائي إلى سماوي نيون
                c_top = QColor(14, 165, 233) # #0ea5e9
                c_mid = QColor(56, 189, 248) # #38bdf8
            else:
                # من سماوي إلى أزرق ملكي متألق
                c_top = QColor(56, 189, 248)
                c_mid = QColor(99, 102, 241) # #6366f1
                
            grad.setColorAt(0.0, c_top)
            grad.setColorAt(0.5, c_mid)
            grad.setColorAt(1.0, c_top)
            
            painter.setBrush(QBrush(grad))
            painter.setPen(Qt.PenStyle.NoPen)
            
            rect = QRectF(x, center_y - bar_half_len, bar_w, bar_half_len * 2)
            painter.drawRoundedRect(rect, bar_w / 2.0, bar_w / 2.0)
            
        # خط أفقي وسطي دقيق في المنتصف
        painter.setPen(QPen(QColor(56, 189, 248, 60), 1, Qt.PenStyle.DotLine))
        painter.drawLine(int(start_x), int(center_y), int(w - start_x), int(center_y))
        
        painter.end()
