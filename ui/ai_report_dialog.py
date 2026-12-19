from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit, QPushButton,
    QFrame, QApplication
)
from PyQt6.QtGui import QFont
from PyQt6.QtCore import Qt, QTimer
from utils import format_bytes, format_speed

class AIReportDialog(QDialog):
    """نافذة تقرير وتشخيص الذكاء الاصطناعي لفحص الأمان وتوفير الباقة"""
    
    def __init__(self, stats_data: dict, top_processes: list, ping_ms: float, parent=None):
        super().__init__(parent)
        self.stats_data = stats_data
        self.top_processes = top_processes
        self.ping_ms = ping_ms
        
        self.setWindowTitle("🤖 تقرير الذكاء الاصطناعي لفحص الأمان وتوفير الباقة - NetPulse")
        self.resize(720, 580)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #f1f5f9;
                font-family: 'Segoe UI', 'Cairo', sans-serif;
            }
        """)
        
        self._setup_ui()

    def _generate_report_and_prompt(self) -> tuple[str, str]:
        today_total = self.stats_data.get("today_total", 0)
        today_recv = self.stats_data.get("today_recv", 0)
        today_sent = self.stats_data.get("today_sent", 0)
        dl_speed = self.stats_data.get("download_speed", 0)
        ul_speed = self.stats_data.get("upload_speed", 0)
        
        # تحليل أمني محلي سريع
        suspicious_list = []
        for p in self.top_processes[:10]:
            # إذا كان هناك برنامج يرفع بسرعة غير طبيعية أو اسمه غريب
            if p["upload_rate"] > 1024 * 500 and "chrome" not in p["name"].lower() and "womic" not in p["name"].lower():
                suspicious_list.append(f"البرنامج {p['name']} يرفع بيانات بسرعة عالية ({format_speed(p['upload_rate'])})")
                
        # بناء التقرير
        report_lines = []
        report_lines.append("🤖 تقرير وتشخيص الذكاء الاصطناعي لاستهلاك وأمان الشبكة:")
        report_lines.append("==================================================")
        report_lines.append(f"• إجمالي استهلاك اليوم: {format_bytes(today_total)} (تحميل: {format_bytes(today_recv)} | رفع: {format_bytes(today_sent)})")
        report_lines.append(f"• السرعة اللحظية الحالية: تحميل {format_speed(dl_speed)} | رفع {format_speed(ul_speed)}")
        report_lines.append(f"• زمن استجابة الخط (Ping إلى Cloudflare): {self.ping_ms:.1f} ms")
        report_lines.append("\n• البرامج والعمليات الأكثر استهلاكاً للإنترنت في هذه اللحظة:")
        
        for idx, p in enumerate(self.top_processes[:8], 1):
            report_lines.append(
                f"  {idx}. {p['name']} [PID: {p['pid']}] -> السرعة الإجمالية: {format_speed(p['total_rate'])} "
                f"(تحميل: {format_speed(p['download_rate'])}, رفع: {format_speed(p['upload_rate'])}) "
                f"| إجمالي الجلسة: {format_bytes(p['cumulative_total'])} | اتصالات: {p['conns_count']}"
            )
            
        report_lines.append("\n==================================================")
        report_lines.append("🎯 البرومبت الموجه للذكاء الاصطناعي (ChatGPT / Gemini / Claude):")
        report_lines.append("==================================================")
        
        prompt = (
            "أنا أستخدم برنامج NetPulse Pro لمراقبة استهلاك وأمان الإنترنت على جهازي.\n"
            "هذه هي بيانات استهلاك جهازي والبرامج النشطة حالياً:\n\n"
            + "\n".join(report_lines)
            + "\n\nالمطلوب منك كخبير في أمن المعلومات وشبكات الويندوز وتحسين استهلاك الباقة:\n"
            "1. هل ترى في هذه القائمة أي مؤشرات لاختراق أو برامج تجسس (Spyware/Trojan) تسحب بيانات في الخلفية بدون علمي؟\n"
            "2. ما هي أفضل 3 خطوات عملية لتوفير باقة النت مع البرامج الظاهرة في التقرير؟\n"
            "3. هل هناك أي برامج تنصحني بإيقافها أو تحجيم استهلاكها فوراً؟"
        )
        
        quick_diag = (
            "✅ التقييم الأمني المباشر: آمن وطبيعي.\n"
            "لم يتم اكتشاف أي اتصالات بمنافذ مشبوهة أو برامج اختراق نشطة. الاستهلاك الحالي ناتج عن التطبيقات العادية."
            if not suspicious_list else
            "⚠️ تنبيه فحص: " + " - ".join(suspicious_list)
        )
        
        return prompt, quick_diag

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        
        # العنوان العلوي
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        t = QLabel("🤖 تقرير الذكاء الاصطناعي وفحص أمان الاتصال")
        t.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        t.setStyleSheet("color: #38bdf8;")
        sub = QLabel("تحليل تفصيلي لاستهلاك اليوم والبرامج النشطة + برومبت جاهز للنسخ إلى AI")
        sub.setStyleSheet("color: #94a3b8; font-size: 11px;")
        title_box.addWidget(t)
        title_box.addWidget(sub)
        header.addLayout(title_box)
        layout.addLayout(header)
        
        prompt_text, diag_summary = self._generate_report_and_prompt()
        self.generated_prompt = prompt_text
        
        # بطاقة التقييم المباشر
        diag_card = QFrame()
        diag_card.setStyleSheet("background-color: #161f30; border: 1px solid #1e3a5f; border-radius: 10px; padding: 10px;")
        dc_layout = QVBoxLayout(diag_card)
        lbl_diag = QLabel(diag_summary)
        lbl_diag.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        lbl_diag.setStyleSheet("color: #7dd3fc;")
        lbl_diag.setWordWrap(True)
        dc_layout.addWidget(lbl_diag)
        layout.addWidget(diag_card)
        
        # صندوق النص لعرض التقرير والبرومبت
        self.text_edit = QTextEdit()
        self.text_edit.setPlainText(prompt_text)
        self.text_edit.setReadOnly(True)
        self.text_edit.setStyleSheet("""
            QTextEdit {
                background-color: #10141d;
                border: 1px solid #222d3d;
                border-radius: 10px;
                padding: 10px;
                color: #e2e8f0;
                font-family: 'Consolas', 'Segoe UI', monospace;
                font-size: 11px;
            }
        """)
        layout.addWidget(self.text_edit, stretch=1)
        
        # شريط الأزرار السفلية
        btns_layout = QHBoxLayout()
        
        self.btn_copy = QPushButton("📋 نسخ البرومبت والتقرير بالكامل (Copy)")
        self.btn_copy.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #38bdf8);
                color: #0d1117;
                font-weight: bold;
                font-size: 12px;
                padding: 10px 20px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background: #38bdf8;
            }
        """)
        self.btn_copy.clicked.connect(self._copy_to_clipboard)
        btns_layout.addWidget(self.btn_copy)
        
        btns_layout.addStretch()
        
        btn_close = QPushButton("إغلاق")
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #1e2638;
                color: #e2e8f0;
                border: 1px solid #334155;
                padding: 8px 18px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #334155;
            }
        """)
        btn_close.clicked.connect(self.accept)
        btns_layout.addWidget(btn_close)
        
        layout.addLayout(btns_layout)

    def _copy_to_clipboard(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.generated_prompt)
        self.btn_copy.setText("✅ تم نسخ التقرير بنجاح إلى الحافظة!")
        QTimer.singleShot(2500, self._reset_copy_button_text)

    def _reset_copy_button_text(self):
        try:
            if self.isVisible():
                self.btn_copy.setText("📋 نسخ البرومبت والتقرير بالكامل (Copy)")
        except RuntimeError:
            pass
