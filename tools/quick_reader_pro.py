import os
import sys
import time
import re
import asyncio
import threading
import tempfile
import pyperclip
import customtkinter as ctk
from tkinter import filedialog, messagebox
import edge_tts
import pygame

# Initialize appearance
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Initialize pygame audio mixer
try:
    pygame.mixer.init()
except Exception as e:
    print("Error initializing pygame mixer:", e)

VOICES = {
    "🇪🇬 مصري (شاكر - صوت رجالي طبيعي)": "ar-EG-ShakirNeural",
    "🇪🇬 مصري (سلمى - صوت نسائي طبيعي)": "ar-EG-SalmaNeural",
    "🇸🇦 سعودي / خليجي (حامد)": "ar-SA-HamedNeural",
    "🇸🇦 سعودي / خليجي (زارية)": "ar-SA-ZariyahNeural",
    "🇺🇸 إنجليزي أمريكي (Jenny - صوت طبيعي ممتاز)": "en-US-JennyNeural",
    "🇺🇸 إنجليزي أمريكي (Guy - رجالي)": "en-US-GuyNeural",
    "🇬🇧 إنجليزي بريطاني (Sonia)": "en-GB-SoniaNeural",
    "🇬🇧 إنجليزي بريطاني (Ryan)": "en-GB-RyanNeural",
}

def is_arabic_text(text):
    arabic_pattern = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
    return bool(arabic_pattern.search(text))

class QuickReaderProApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("QuickReader Pro - القارئ الصوتي الذكي فائق الواقعية")
        self.geometry("740x740")
        self.minsize(680, 680)

        # Set luxury icon
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons", "quick_reader.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        self.is_playing = False
        self.is_paused = False
        self.last_clipboard = ""
        self.current_audio_file = None
        self.temp_dir = tempfile.gettempdir()

        self.build_ui()

        # Start background clipboard monitor thread
        self.clipboard_monitor_running = True
        self.clip_thread = threading.Thread(target=self.clipboard_listener, daemon=True)
        self.clip_thread.start()

    def build_ui(self):
        # 1. Header Card
        header = ctk.CTkFrame(self, corner_radius=14, fg_color=("#431407", "#2e1065"))
        header.pack(fill="x", padx=20, pady=(16, 10))

        title_lbl = ctk.CTkLabel(
            header,
            text="🔊 QuickReader Pro",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color="#c084fc"
        )
        title_lbl.pack(pady=(12, 4))

        sub_lbl = ctk.CTkLabel(
            header,
            text="قراءة النصوص بصوت بشري فائق الواقعية (Microsoft Neural Voices) مع القراءة الفورية عند عمل Copy وسرعة حتى 5x",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#e9d5ff"
        )
        sub_lbl.pack(pady=(0, 12))

        # 2. Automation & Clipboard Toggle Frame
        auto_frame = ctk.CTkFrame(self, corner_radius=12, fg_color=("#1e1b4b", "#17143a"))
        auto_frame.pack(fill="x", padx=20, pady=6)

        auto_row = ctk.CTkFrame(auto_frame, fg_color="transparent")
        auto_row.pack(fill="x", padx=16, pady=10)

        self.auto_read_var = ctk.BooleanVar(value=True)
        self.auto_switch = ctk.CTkSwitch(
            auto_row,
            text="⚡ القراءة التلقائية الفورية بمجرد عمل Copy لأي نص (في الشات، المتصفح، أو أي برنامج)",
            variable=self.auto_read_var,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            progress_color="#8b5cf6"
        )
        self.auto_switch.pack(side="left", fill="x", expand=True)

        # 3. Voice & Language Controls
        settings_frame = ctk.CTkFrame(self, corner_radius=12)
        settings_frame.pack(fill="x", padx=20, pady=8)

        # Voice Selection Row
        voice_row = ctk.CTkFrame(settings_frame, fg_color="transparent")
        voice_row.pack(fill="x", padx=15, pady=(12, 6))

        voice_lbl = ctk.CTkLabel(voice_row, text="🎙️ اختيار الصوت:", font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"))
        voice_lbl.pack(side="left", padx=(0, 10))

        self.voice_menu = ctk.CTkComboBox(
            voice_row,
            values=list(VOICES.keys()),
            width=360,
            font=ctk.CTkFont(family="Segoe UI", size=12)
        )
        self.voice_menu.set("🇪🇬 مصري (شاكر - صوت رجالي طبيعي)")
        self.voice_menu.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.auto_lang_var = ctk.BooleanVar(value=True)
        auto_lang_cb = ctk.CTkCheckBox(
            voice_row,
            text="التعرف الذكي على لغة النص (عربي / إنجليزي)",
            variable=self.auto_lang_var,
            font=ctk.CTkFont(family="Segoe UI", size=12)
        )
        auto_lang_cb.pack(side="left")

        # Sliders Row (Speed 5x & Pitch/Sharpness)
        sliders_row = ctk.CTkFrame(settings_frame, fg_color="transparent")
        sliders_row.pack(fill="x", padx=15, pady=(8, 14))

        # Speed Slider (0.5x to 5.0x)
        speed_box = ctk.CTkFrame(sliders_row, fg_color="transparent")
        speed_box.pack(side="left", fill="x", expand=True, padx=(0, 15))

        self.speed_lbl = ctk.CTkLabel(speed_box, text="⚡ السرعة: 1.0x (حتى 5x)", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"))
        self.speed_lbl.pack(anchor="w")

        self.speed_slider = ctk.CTkSlider(
            speed_box,
            from_=0.5,
            to=5.0,
            number_of_steps=45,
            command=self.on_speed_change
        )
        self.speed_slider.set(1.0)
        self.speed_slider.pack(fill="x", pady=(4, 0))

        # Pitch / Sharpness Slider (-50Hz to +50Hz)
        pitch_box = ctk.CTkFrame(sliders_row, fg_color="transparent")
        pitch_box.pack(side="left", fill="x", expand=True, padx=(15, 0))

        self.pitch_lbl = ctk.CTkLabel(pitch_box, text="🎵 النبرة والحدة (Sharpness): 0 Hz", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"))
        self.pitch_lbl.pack(anchor="w")

        self.pitch_slider = ctk.CTkSlider(
            pitch_box,
            from_=-50,
            to=50,
            number_of_steps=50,
            command=self.on_pitch_change
        )
        self.pitch_slider.set(0)
        self.pitch_slider.pack(fill="x", pady=(4, 0))

        # 4. Text Input Box
        text_frame = ctk.CTkFrame(self, corner_radius=12)
        text_frame.pack(fill="both", expand=True, padx=20, pady=8)

        text_header_row = ctk.CTkFrame(text_frame, fg_color="transparent")
        text_header_row.pack(fill="x", padx=12, pady=(10, 4))

        text_title = ctk.CTkLabel(text_header_row, text="📝 النص المراد قراءته (أو الصق هنا مباشرة):", font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"))
        text_title.pack(side="left")

        clear_btn = ctk.CTkButton(
            text_header_row,
            text="✖ مسح النص",
            width=75,
            height=28,
            fg_color="#334155",
            hover_color="#475569",
            command=self.clear_text,
            font=ctk.CTkFont(family="Segoe UI", size=11)
        )
        clear_btn.pack(side="right")

        self.text_area = ctk.CTkTextbox(
            text_frame,
            font=ctk.CTkFont(family="Segoe UI", size=14),
            wrap="word",
            activate_scrollbars=True
        )
        self.text_area.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        # 5. Playback Controls & Status
        bot_box = ctk.CTkFrame(self, corner_radius=12)
        bot_box.pack(fill="x", padx=20, pady=(6, 16))

        self.status_lbl = ctk.CTkLabel(
            bot_box,
            text="🟢 جاهز للقراءة - حدد أي نص واعمل له Copy وسيبدأ فوراً بالصوت البشري الطبيعي",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#c084fc"
        )
        self.status_lbl.pack(pady=(10, 6))

        btn_row = ctk.CTkFrame(bot_box, fg_color="transparent")
        btn_row.pack(fill="x", padx=15, pady=(0, 12))

        self.play_btn = ctk.CTkButton(
            btn_row,
            text="🔊 قراءة النص الآن",
            height=42,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            command=self.trigger_read_current_text
        )
        self.play_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.pause_btn = ctk.CTkButton(
            btn_row,
            text="⏸ إيقاف مؤقت",
            height=42,
            width=110,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color="#334155",
            hover_color="#475569",
            command=self.toggle_pause
        )
        self.pause_btn.pack(side="left", padx=(0, 6))

        self.stop_btn = ctk.CTkButton(
            btn_row,
            text="⏹ إيقاف",
            height=42,
            width=90,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color="#dc2626",
            hover_color="#b91c1c",
            command=self.stop_speech
        )
        self.stop_btn.pack(side="left", padx=(0, 6))

        export_btn = ctk.CTkButton(
            btn_row,
            text="💾 حفظ كـ MP3",
            height=42,
            width=110,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color="#059669",
            hover_color="#047857",
            command=self.export_mp3
        )
        export_btn.pack(side="left")

    def on_speed_change(self, val):
        self.speed_lbl.configure(text=f"⚡ السرعة: {val:.1f}x (حتى 5x)")

    def on_pitch_change(self, val):
        sign = "+" if val > 0 else ""
        self.pitch_lbl.configure(text=f"🎵 النبرة والحدة (Sharpness): {sign}{int(val)} Hz")

    def clear_text(self):
        self.text_area.delete("1.0", "end")
        self.stop_speech()
        self.status_lbl.configure(text="تم مسح النص. جاهز للقراءة.", text_color="#c084fc")

    def clipboard_listener(self):
        """مراقبة الحافظة وقراءة أي نص جديد فور نسخه إذا كان الخيار مفعلاً"""
        while self.clipboard_monitor_running:
            try:
                if self.auto_read_var.get():
                    clip_text = pyperclip.paste()
                    if clip_text and clip_text.strip() and clip_text != self.last_clipboard:
                        self.last_clipboard = clip_text
                        clean = clip_text.strip()
                        if len(clean) > 1:
                            self.after(0, lambda t=clean: self.on_clipboard_text_detected(t))
            except Exception:
                pass
            time.sleep(0.4)

    def on_clipboard_text_detected(self, text):
        self.text_area.delete("1.0", "end")
        self.text_area.insert("1.0", text)
        self.speak_text(text)

    def trigger_read_current_text(self):
        text = self.text_area.get("1.0", "end-1c").strip()
        if not text:
            try:
                clip = pyperclip.paste().strip()
                if clip:
                    text = clip
                    self.text_area.insert("1.0", text)
            except Exception:
                pass

        if not text:
            messagebox.showwarning("تنبيه", "يرجى كتابة أو نسخ النص أولاً لقراءته!")
            return

        self.speak_text(text)

    def speak_text(self, text):
        # Stop any active playback
        self.stop_speech()

        speed_val = self.speed_slider.get()
        pitch_val = int(self.pitch_slider.get())

        # Determine voice
        chosen_voice = VOICES[self.voice_menu.get()]
        if self.auto_lang_var.get():
            if is_arabic_text(text):
                # Prefer Egyptian Shakir if currently on English voice
                if "en-" in chosen_voice:
                    chosen_voice = "ar-EG-ShakirNeural"
            else:
                # English text detected
                if "ar-" in chosen_voice:
                    chosen_voice = "en-US-JennyNeural"

        # Format rate string (+0%, +50%, +100%, +400%)
        rate_pct = int((speed_val - 1.0) * 100)
        rate_str = f"+{rate_pct}%" if rate_pct >= 0 else f"{rate_pct}%"

        pitch_str = f"+{pitch_val}Hz" if pitch_val >= 0 else f"{pitch_val}Hz"

        self.status_lbl.configure(text="⏳ جاري توليد الصوت البشري فائق الواقعية...", text_color="#38bdf8")

        thread = threading.Thread(target=self.synthesize_and_play, args=(text, chosen_voice, rate_str, pitch_str), daemon=True)
        thread.start()

    def synthesize_and_play(self, text, voice, rate_str, pitch_str):
        temp_file = os.path.join(self.temp_dir, f"tts_{int(time.time()*1000)}.mp3")
        try:
            async def run_tts():
                comm = edge_tts.Communicate(text, voice, rate=rate_str, pitch=pitch_str)
                await comm.save(temp_file)

            asyncio.run(run_tts())

            if os.path.exists(temp_file) and os.path.getsize(temp_file) > 100:
                self.current_audio_file = temp_file
                self.after(0, lambda: self.start_playback(temp_file))
            else:
                self.after(0, lambda: self.status_lbl.configure(text="❌ تعذر إنشاء ملف الصوت", text_color="#ef4444"))
        except Exception as e:
            err = str(e)
            self.after(0, lambda: self.status_lbl.configure(text=f"❌ خطأ: {err[:80]}", text_color="#ef4444"))

    def start_playback(self, audio_file):
        try:
            pygame.mixer.music.load(audio_file)
            pygame.mixer.music.play()
            self.is_playing = True
            self.is_paused = False
            self.pause_btn.configure(text="⏸ إيقاف مؤقت")
            self.status_lbl.configure(text="▶ جاري النطق الآن بصوت واقعي...", text_color="#10b981")
        except Exception as e:
            self.status_lbl.configure(text=f"❌ تعذر تشغيل الصوت: {e}", text_color="#ef4444")

    def toggle_pause(self):
        if not self.is_playing:
            return

        if self.is_paused:
            pygame.mixer.music.unpause()
            self.is_paused = False
            self.pause_btn.configure(text="⏸ إيقاف مؤقت")
            self.status_lbl.configure(text="▶ تم استئناف النطق...", text_color="#10b981")
        else:
            pygame.mixer.music.pause()
            self.is_paused = True
            self.pause_btn.configure(text="▶ استئناف")
            self.status_lbl.configure(text="⏸ النطق متوقف مؤقتاً", text_color="#f59e0b")

    def stop_speech(self):
        try:
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:
            pass
        self.is_playing = False
        self.is_paused = False
        self.pause_btn.configure(text="⏸ إيقاف مؤقت")
        self.status_lbl.configure(text="⏹ تم الإيقاف. جاهز لقراءة نص جديد.", text_color="#94a3b8")

    def export_mp3(self):
        text = self.text_area.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("تنبيه", "لا يوجد نص لتصديره.")
            return

        save_path = filedialog.asksaveasfilename(
            title="حفظ الصوت كملف MP3",
            defaultextension=".mp3",
            filetypes=[("MP3 Audio", "*.mp3")],
            initialfile="تسجيل_صوتي_واقعي.mp3"
        )
        if not save_path:
            return

        speed_val = self.speed_slider.get()
        pitch_val = int(self.pitch_slider.get())
        chosen_voice = VOICES[self.voice_menu.get()]
        if self.auto_lang_var.get():
            chosen_voice = "ar-EG-ShakirNeural" if is_arabic_text(text) else "en-US-JennyNeural"

        rate_pct = int((speed_val - 1.0) * 100)
        rate_str = f"+{rate_pct}%" if rate_pct >= 0 else f"{rate_pct}%"
        pitch_str = f"+{pitch_val}Hz" if pitch_val >= 0 else f"{pitch_val}Hz"

        async def save_async():
            comm = edge_tts.Communicate(text, chosen_voice, rate=rate_str, pitch=pitch_str)
            await comm.save(save_path)

        try:
            asyncio.run(save_async())
            messagebox.showinfo("تم الحفظ بنجاح", f"تم تصدير وحفظ الملف الصوتي بنجاح في:\n{save_path}")
            if sys.platform == "win32":
                os.startfile(os.path.dirname(save_path))
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر حفظ الملف الصوتي: {e}")

if __name__ == "__main__":
    app = QuickReaderProApp()
    app.mainloop()
