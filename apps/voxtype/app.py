import os
import sys
import io
import time
import threading
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
import speech_recognition as sr
import pyperclip
import pyautogui

BASE_DIR = Path(__file__).resolve().parent
_SUITE_TOOLS_DIR = str(Path(__file__).resolve().parents[2] / "tools")
if _SUITE_TOOLS_DIR not in sys.path:
    sys.path.insert(0, _SUITE_TOOLS_DIR)

try:
    import ui_theme
except Exception:
    ui_theme = None

try:
    import pystray
    _HAS_PYSTRAY = True
except Exception:
    pystray = None
    _HAS_PYSTRAY = False

APP_NAME = "VoxType"
APP_ACCENT = "#10b981"
APP_ACCENT_HOVER = "#34d399"
APP_ICON = BASE_DIR / "voxtype.ico"


def _get_saved_mode() -> str:
    if ui_theme is not None:
        return ui_theme.get_saved_theme()
    return "dark"


def _set_saved_mode(mode: str) -> str:
    if ui_theme is not None:
        return ui_theme.set_saved_theme(mode)
    return "light" if str(mode).lower() == "light" else "dark"


def _get_palette(mode: str) -> dict:
    if ui_theme is not None:
        return ui_theme.get_ctk_palette(mode, accent=APP_ACCENT, accent_hover=APP_ACCENT_HOVER)
    if str(mode).lower() == "light":
        return {
            "mode": "light", "ctk_appearance": "Light", "bg": "#F2EFE9",
            "surface": "#FAF8F4", "surface_alt": "#EAE5DC", "surface_sunk": "#E4DFD5",
            "border": "#D1CBC0", "border_top": "#FFFFFF", "border_lip": "#BDB6A8",
            "text": "#1C1B19", "text_muted": "#5C574F", "btn_bg": "#FAF8F4",
            "btn_hover": "#EDE8DF", "btn_border": "#C5BEB2", "btn_text": "#1C1B19",
            "entry_bg": "#FFFFFF", "entry_border": "#C5BEB2",
            "accent": APP_ACCENT, "accent_hover": APP_ACCENT_HOVER, "accent_text": "#FFFFFF",
            "danger": "#DC2626", "danger_hover": "#B91C1C", "success": "#059669", "warning": "#D97706",
            "theme_dark_fg": "#E6E0D6", "theme_dark_text": "#4A463F",
            "theme_light_fg": APP_ACCENT, "theme_light_text": "#FFFFFF",
        }
    return {
        "mode": "dark", "ctk_appearance": "Dark", "bg": "#141416",
        "surface": "#1F1F24", "surface_alt": "#26262C", "surface_sunk": "#111114",
        "border": "#32323B", "border_top": "#474752", "border_lip": "#09090B",
        "text": "#F2F2F5", "text_muted": "#A1A1AA", "btn_bg": "#2B2B33",
        "btn_hover": "#393944", "btn_border": "#464652", "btn_text": "#F4F4F6",
        "entry_bg": "#121215", "entry_border": "#3A3A44",
        "accent": APP_ACCENT, "accent_hover": APP_ACCENT_HOVER, "accent_text": "#FFFFFF",
        "danger": "#DC2626", "danger_hover": "#EF4444", "success": "#10B981", "warning": "#F59E0B",
        "theme_dark_fg": APP_ACCENT, "theme_dark_text": "#FFFFFF",
        "theme_light_fg": "#2A2A32", "theme_light_text": "#A1A1AA",
    }


def _enable_windows_dpi():
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VoxType.Studio.Desktop")
    except Exception:
        pass


# Set UI Appearance
ctk.set_appearance_mode(_get_palette(_get_saved_mode())["ctk_appearance"])
ctk.set_default_color_theme("blue")


class VoiceTyperApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.theme_mode = _get_saved_mode()
        self.palette = _get_palette(self.theme_mode)
        ctk.set_appearance_mode(self.palette["ctk_appearance"])

        # Window Configuration
        self.title("VoxType 🎙️ — محول الصوت إلى نص والصب المباشر")
        self.geometry("620x780")
        self.minsize(490, 580)
        self.resizable(True, True)
        self.configure(fg_color=self.palette["bg"])

        if APP_ICON.is_file():
            try:
                self.iconbitmap(str(APP_ICON))
            except Exception:
                pass

        # Runtime State (Thread-safe mirrored flags)
        self._closing = False
        self._is_hidden = False
        self._mini_pill = None
        self._tray_icon = None
        self._stop_event = threading.Event()
        self._mic_lock = threading.Lock()
        self._whisper_lock = threading.Lock()
        self.is_recording = False
        self._pouring = False
        self._engine_is_online = True
        self._lang_is_arabic = True
        self._card_lips = []
        self._cards = []

        self.recognizer = sr.Recognizer()
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.8

        # Audio & Model State
        self.whisper_model = None
        self.listen_thread = None

        self.setup_ui()
        self.apply_theme(self.theme_mode)
        self.bind("<F9>", lambda e: self.toggle_recording())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.update_status("🟢 جاهز للعمل - اختر الإعدادات واضغط على المايك (أو F9) للتحدث", self.palette["success"])

    def _safe_after(self, delay_ms: int, callback):
        if self._closing:
            return
        try:
            self.after(delay_ms, callback)
        except Exception:
            pass

    def _make_3d_card(self, parent, padx=16, pady=6, fill="x", expand=False):
        p = self.palette
        lip = ctk.CTkFrame(parent, corner_radius=15, fg_color=p["border_lip"], border_width=0)
        lip.pack(fill=fill, expand=expand, padx=padx, pady=pady)
        card = ctk.CTkFrame(
            lip,
            corner_radius=14,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["border_top"] if p["mode"] == "dark" else p["border"],
        )
        card.pack(fill="both" if expand else "x", expand=expand, pady=(0, 3))
        self._card_lips.append(lip)
        self._cards.append(card)
        return card

    def setup_ui(self):
        p = self.palette

        # Header Card (Sticky Top with Brand + Theme Switcher + Hide-to-Background)
        header_lip = ctk.CTkFrame(self, corner_radius=16, fg_color=p["border_lip"], border_width=0)
        header_lip.pack(fill="x", padx=16, pady=(14, 6))
        self.header_frame = ctk.CTkFrame(
            header_lip,
            corner_radius=15,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["accent"],
        )
        self.header_frame.pack(fill="x", pady=(0, 3))
        self._card_lips.append(header_lip)

        header_top = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        header_top.pack(fill="x", padx=14, pady=(10, 4))

        self.app_title = ctk.CTkLabel(
            header_top,
            text="VoxType 🎙️",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=p["accent"],
        )
        self.app_title.pack(side="left")

        # 3D 2-button theme switcher
        self.theme_seg = ctk.CTkFrame(
            header_top,
            corner_radius=11,
            fg_color=p["surface_sunk"],
            border_width=2,
            border_color=p["border"],
        )
        self.theme_seg.pack(side="right")

        self.btn_theme_dark = ctk.CTkButton(
            self.theme_seg,
            text="🌙 داكن",
            width=72,
            height=26,
            corner_radius=8,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=lambda: self.switch_theme("dark"),
        )
        self.btn_theme_dark.pack(side="left", padx=(3, 2), pady=2)

        self.btn_theme_light = ctk.CTkButton(
            self.theme_seg,
            text="☀️ أوف وايت",
            width=84,
            height=26,
            corner_radius=8,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=lambda: self.switch_theme("light"),
        )
        self.btn_theme_light.pack(side="left", padx=(2, 3), pady=2)

        header_sub_row = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        header_sub_row.pack(fill="x", padx=14, pady=(0, 10))

        self.app_subtitle = ctk.CTkLabel(
            header_sub_row,
            text="تحويل الصوت إلى نص والصب المباشر في أي مكان",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=p["text_muted"],
            anchor="w",
        )
        self.app_subtitle.pack(side="left", fill="x", expand=True)

        self.hide_btn = ctk.CTkButton(
            header_sub_row,
            text="🫥 إخفاء في الخلفية",
            height=28,
            width=128,
            corner_radius=9,
            border_width=2,
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self.hide_to_background,
        )
        self.hide_btn.pack(side="right", padx=(8, 0))

        # Settings Card (Engine & Language)
        self.settings_frame = self._make_3d_card(self, padx=16, pady=5)

        # Mode row
        self.mode_label = ctk.CTkLabel(
            self.settings_frame,
            text="وضع التعرف:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["text"],
        )
        self.mode_label.grid(row=0, column=0, padx=12, pady=10, sticky="w")

        self.engine_selector = ctk.CTkSegmentedButton(
            self.settings_frame,
            values=["🌐 أونلاين (جوجل - سريع ودقيق)", "🔒 أوفلاين (Whisper - بدون نت)"],
            command=self.on_engine_change,
            selected_color=p["accent"],
            selected_hover_color=p["accent_hover"],
            unselected_color=p["btn_bg"],
            unselected_hover_color=p["btn_hover"],
            fg_color=p["surface_sunk"],
            text_color=p["text"],
            corner_radius=10,
        )
        self.engine_selector.set("🌐 أونلاين (جوجل - سريع ودقيق)")
        self.engine_selector.grid(row=0, column=1, padx=12, pady=10, sticky="ew")

        # Language row
        self.lang_label = ctk.CTkLabel(
            self.settings_frame,
            text="لغة التحدث:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["text"],
        )
        self.lang_label.grid(row=1, column=0, padx=12, pady=10, sticky="w")

        self.lang_selector = ctk.CTkSegmentedButton(
            self.settings_frame,
            values=["🇪🇬 العربية (مصر)", "🇺🇸 English (US)"],
            command=self.on_lang_change,
            selected_color=p["accent"],
            selected_hover_color=p["accent_hover"],
            unselected_color=p["btn_bg"],
            unselected_hover_color=p["btn_hover"],
            fg_color=p["surface_sunk"],
            text_color=p["text"],
            corner_radius=10,
        )
        self.lang_selector.set("🇪🇬 العربية (مصر)")
        self.lang_selector.grid(row=1, column=1, padx=12, pady=10, sticky="ew")

        self.settings_frame.columnconfigure(1, weight=1)

        # Toggles Row (Always on top & Auto-Pour)
        self.toggles_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.toggles_frame.pack(fill="x", padx=16, pady=4)

        self.ontop_switch = ctk.CTkSwitch(
            self.toggles_frame,
            text="📌 تثبيت النافذة في المقدمة (Always on Top)",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=p["text"],
            progress_color=p["accent"],
            command=self.toggle_always_on_top,
        )
        self.ontop_switch.pack(side="left", padx=4)

        self.autopour_switch = ctk.CTkSwitch(
            self.toggles_frame,
            text="⚡ صب فوري تلقائي أثناء الكلام",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=p["text"],
            progress_color=p["warning"],
        )
        self.autopour_switch.pack(side="right", padx=4)

        # Mic Recording Button
        self.mic_btn = ctk.CTkButton(
            self,
            text="🎙️ ابدأ التحدث (اضغط للتسجيل أو F9)",
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_width=2,
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            height=54,
            corner_radius=14,
            command=self.toggle_recording,
        )
        self.mic_btn.pack(fill="x", padx=16, pady=8)

        # Status Badge
        self.status_label = ctk.CTkLabel(
            self,
            text="🟢 جاهز للعمل",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["success"],
            wraplength=560,
        )
        self.status_label.pack(pady=(0, 6))

        # Text Display Area
        self.text_frame = self._make_3d_card(self, padx=16, pady=4, fill="both", expand=True)

        self.text_header = ctk.CTkFrame(self.text_frame, fg_color="transparent")
        self.text_header.pack(fill="x", padx=12, pady=(8, 4))

        self.text_title = ctk.CTkLabel(
            self.text_header,
            text="📝 النص المحول من الصوت:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["text"],
        )
        self.text_title.pack(side="right")

        self.counter_label = ctk.CTkLabel(
            self.text_header,
            text="0 كلمة | 0 حرف",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=p["text_muted"],
        )
        self.counter_label.pack(side="left")

        self.textbox = ctk.CTkTextbox(
            self.text_frame,
            font=ctk.CTkFont(family="Segoe UI", size=15),
            fg_color=p["entry_bg"],
            border_width=2,
            border_color=p["entry_border"],
            text_color=p["text"],
            wrap="word",
            corner_radius=10,
        )
        self.textbox.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.textbox.bind("<KeyRelease>", self.update_counters)

        # Action Buttons (صب الكلام ونسخ ومسح)
        self.actions_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.actions_frame.pack(fill="x", padx=16, pady=(6, 14))

        # Pour Button (صب الكلام)
        self.pour_btn = ctk.CTkButton(
            self.actions_frame,
            text="🎯 صب الكلام في أي مكان (3 ثوانٍ)",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_width=2,
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            height=42,
            corner_radius=10,
            command=self.start_pour_countdown,
        )
        self.pour_btn.grid(row=0, column=0, columnspan=2, sticky="ew", padx=3, pady=(0, 6))

        # Copy Button
        self.copy_btn = ctk.CTkButton(
            self.actions_frame,
            text="📋 نسخ النص",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_width=2,
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            height=38,
            corner_radius=10,
            command=self.copy_to_clipboard,
        )
        self.copy_btn.grid(row=1, column=0, sticky="ew", padx=3, pady=2)

        # Clear Button
        self.clear_btn = ctk.CTkButton(
            self.actions_frame,
            text="🗑️ مسح النص",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=p["danger"],
            hover_color=p["danger_hover"],
            border_width=2,
            border_color="#f87171",
            text_color="#FFFFFF",
            height=38,
            corner_radius=10,
            command=self.clear_text,
        )
        self.clear_btn.grid(row=1, column=1, sticky="ew", padx=3, pady=2)

        self.actions_frame.columnconfigure(0, weight=1)
        self.actions_frame.columnconfigure(1, weight=1)

    def switch_theme(self, mode: str):
        saved = _set_saved_mode(mode)
        self.apply_theme(saved)

    def apply_theme(self, mode: str):
        self.theme_mode = "light" if str(mode).lower() == "light" else "dark"
        p = _get_palette(self.theme_mode)
        self.palette = p
        ctk.set_appearance_mode(p["ctk_appearance"])

        card_border = p["border_top"] if p["mode"] == "dark" else p["border"]
        self.configure(fg_color=p["bg"])
        for lip in self._card_lips:
            lip.configure(fg_color=p["border_lip"])
        for card in self._cards:
            card.configure(fg_color=p["surface"], border_color=card_border)

        self.header_frame.configure(fg_color=p["surface"], border_color=p["accent"])
        self.app_title.configure(text_color=p["accent"])
        self.app_subtitle.configure(text_color=p["text_muted"])

        self.theme_seg.configure(fg_color=p["surface_sunk"], border_color=p["border"])
        is_dark = p["mode"] == "dark"
        self.btn_theme_dark.configure(
            fg_color=p["theme_dark_fg"],
            text_color=p["theme_dark_text"],
            hover_color=p["accent_hover"] if is_dark else p["btn_hover"],
            border_color=p["accent_hover"] if is_dark else p["border"],
        )
        self.btn_theme_light.configure(
            fg_color=p["theme_light_fg"],
            text_color=p["theme_light_text"],
            hover_color=p["accent_hover"] if not is_dark else p["btn_hover"],
            border_color=p["accent_hover"] if not is_dark else p["border"],
        )

        self.hide_btn.configure(
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
        )
        self.mode_label.configure(text_color=p["text"])
        self.lang_label.configure(text_color=p["text"])
        self.text_title.configure(text_color=p["text"])
        self.counter_label.configure(text_color=p["text_muted"])

        for seg in (self.engine_selector, self.lang_selector):
            seg.configure(
                selected_color=p["accent"],
                selected_hover_color=p["accent_hover"],
                unselected_color=p["btn_bg"],
                unselected_hover_color=p["btn_hover"],
                fg_color=p["surface_sunk"],
                text_color=p["text"],
            )

        self.ontop_switch.configure(text_color=p["text"], progress_color=p["accent"])
        self.autopour_switch.configure(text_color=p["text"], progress_color=p["warning"])

        if not self.is_recording:
            self.mic_btn.configure(
                fg_color=p["accent"],
                hover_color=p["accent_hover"],
                border_color=p["accent_hover"],
                text_color=p["accent_text"],
            )
        self.textbox.configure(fg_color=p["entry_bg"], border_color=p["entry_border"], text_color=p["text"])
        if not self._pouring:
            self.pour_btn.configure(
                fg_color=p["accent"],
                hover_color=p["accent_hover"],
                border_color=p["accent_hover"],
                text_color=p["accent_text"],
            )
        self.copy_btn.configure(
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
        )
        self.clear_btn.configure(fg_color=p["danger"], hover_color=p["danger_hover"])

        if self._mini_pill is not None:
            try:
                if self._mini_pill.winfo_exists():
                    self._mini_pill.configure(fg_color=p["surface"])
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Low-RAM Background Mode (pystray if installed, else floating pill)
    # ------------------------------------------------------------------
    def hide_to_background(self):
        if self._is_hidden or self._closing:
            return
        self._is_hidden = True
        self.withdraw()
        self.update_status("🫥 يعمل في الخلفية (وضع توفير الرام)", self.palette["text_muted"])

        if _HAS_PYSTRAY and self._tray_icon is None:
            try:
                from PIL import Image
                ico_img = Image.open(str(APP_ICON)) if APP_ICON.is_file() else Image.new("RGBA", (32, 32), (16, 185, 129, 255))
                menu = pystray.Menu(
                    pystray.MenuItem("إظهار VoxType", lambda _i, _it: self._safe_after(0, self.restore_from_background), default=True),
                    pystray.MenuItem("تسجيل / إيقاف (F9)", lambda _i, _it: self._safe_after(0, self.toggle_recording)),
                    pystray.MenuItem("إغلاق نهائي", lambda _i, _it: self._safe_after(0, self.on_close)),
                )
                self._tray_icon = pystray.Icon("VoxType", ico_img, "VoxType (يعمل في الخلفية)", menu)
                threading.Thread(target=self._tray_icon.run, daemon=True).start()
                return
            except Exception:
                self._tray_icon = None

        self._show_mini_pill()

    def _show_mini_pill(self):
        p = self.palette
        if self._mini_pill is not None:
            try:
                if self._mini_pill.winfo_exists():
                    self._mini_pill.deiconify()
                    self._mini_pill.lift()
                    return
            except Exception:
                pass

        pill = ctk.CTkToplevel(self)
        pill.overrideredirect(True)
        pill.attributes("-topmost", True)
        pill.configure(fg_color=p["surface"])

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        pw, ph = 200, 44
        pill.geometry(f"{pw}x{ph}+{sw - pw - 24}+{sh - ph - 64}")

        frame = ctk.CTkFrame(
            pill,
            corner_radius=22,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["accent"],
        )
        frame.pack(fill="both", expand=True)

        drag_state = {"x": 0, "y": 0}

        def _start_drag(event):
            drag_state["x"] = event.x
            drag_state["y"] = event.y

        def _do_drag(event):
            nx = pill.winfo_x() + (event.x - drag_state["x"])
            ny = pill.winfo_y() + (event.y - drag_state["y"])
            pill.geometry(f"+{nx}+{ny}")

        restore_btn = ctk.CTkButton(
            frame,
            text="🎙️ إظهار VoxType",
            height=30,
            width=126,
            corner_radius=15,
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            text_color=p["accent_text"],
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self.restore_from_background,
        )
        restore_btn.pack(side="left", padx=(6, 4), pady=6)

        rec_dot = ctk.CTkButton(
            frame,
            text="●",
            height=30,
            width=30,
            corner_radius=15,
            fg_color=p["danger"] if self.is_recording else p["btn_bg"],
            hover_color=p["btn_hover"],
            border_width=1,
            border_color=p["btn_border"],
            text_color="#FFFFFF" if self.is_recording else p["accent"],
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self.toggle_recording,
        )
        rec_dot.pack(side="left", padx=(0, 4), pady=6)

        pill.bind("<F9>", lambda e: self.toggle_recording())
        frame.bind("<Button-1>", _start_drag)
        frame.bind("<B1-Motion>", _do_drag)
        self._mini_pill = pill
        self._pill_rec_btn = rec_dot

    def restore_from_background(self):
        if self._closing:
            return
        self._is_hidden = False
        if self._mini_pill is not None:
            try:
                if self._mini_pill.winfo_exists():
                    self._mini_pill.destroy()
            except Exception:
                pass
            self._mini_pill = None
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None
        self.deiconify()
        self.lift()
        self.focus_force()
        self.update_counters()
        self.update_status(
            "🔴 جاري الاستماع..." if self.is_recording else "🟢 جاهز للعمل - اضغط على المايك (أو F9) للتحدث",
            self.palette["danger"] if self.is_recording else self.palette["success"],
        )

    def on_engine_change(self, value: str):
        self._engine_is_online = "أونلاين" in value
        if not self._engine_is_online:
            self.update_status("🔒 وضع أوفلاين (Whisper) - جاري تجهيز المحرك المحلي...", "#38bdf8")
            threading.Thread(target=self.ensure_whisper_loaded, daemon=True).start()
        else:
            self.update_status("🌐 وضع أونلاين (جوجل) - دقة وسرعة فائقة", "#10b981")

    def on_lang_change(self, value: str):
        self._lang_is_arabic = "العربية" in value

    def ensure_whisper_loaded(self):
        with self._whisper_lock:
            if self.whisper_model is None:
                try:
                    from faster_whisper import WhisperModel
                    self.whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
                    self._safe_after(0, lambda: self.update_status("🔒 محرك Whisper الأوفلاين جاهز تماماً!", "#10b981"))
                except Exception as e:
                    err = str(e)
                    self._safe_after(0, lambda: self.update_status(f"⚠️ تعذر تحميل Whisper: {err}", "#ef4444"))
            else:
                self._safe_after(0, lambda: self.update_status("🔒 محرك Whisper الأوفلاين جاهز تماماً!", "#10b981"))

    def toggle_always_on_top(self):
        self.attributes("-topmost", bool(self.ontop_switch.get()))

    def update_status(self, text: str, color: str = "#e2e8f0"):
        if self._closing:
            return
        try:
            self.status_label.configure(text=text, text_color=color)
        except Exception:
            pass

    def update_counters(self, event=None):
        if self._is_hidden:
            return
        content = self.textbox.get("1.0", "end-1c").strip()
        words = len(content.split()) if content else 0
        chars = len(content)
        self.counter_label.configure(text=f"{words} كلمة | {chars} حرف")

    def _sync_pill_rec(self):
        if self._mini_pill is not None and hasattr(self, "_pill_rec_btn"):
            try:
                if self._mini_pill.winfo_exists():
                    p = self.palette
                    self._pill_rec_btn.configure(
                        fg_color=p["danger"] if self.is_recording else p["btn_bg"],
                        text_color="#FFFFFF" if self.is_recording else p["accent"],
                    )
            except Exception:
                pass

    def _reset_mic_button_ui(self, status_msg: str | None = None, color: str | None = None):
        if self._closing:
            return
        p = self.palette
        self.is_recording = False
        self.mic_btn.configure(
            text="🎙️ ابدأ التحدث (اضغط للتسجيل أو F9)",
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
        )
        self._sync_pill_rec()
        if status_msg:
            self.update_status(status_msg, color or p["success"])

    def toggle_recording(self):
        p = self.palette
        if not self.is_recording:
            self.is_recording = True
            self._stop_event.clear()
            self.mic_btn.configure(
                text="🔴 جاري الاستماع... اضغط للإيقاف (F9)",
                fg_color=p["danger"],
                hover_color=p["danger_hover"],
                border_color="#f87171",
                text_color="#FFFFFF",
            )
            self._sync_pill_rec()
            self.update_status("🔴 جاري تهيئة المايكروفون... تحدث بحرية الآن", p["danger"])
            self.listen_thread = threading.Thread(target=self.listen_loop, daemon=True)
            self.listen_thread.start()
        else:
            self.is_recording = False
            self._stop_event.set()
            self._reset_mic_button_ui("🟢 تم إيقاف التسجيل - جاهز للعمل", p["success"])

    def listen_loop(self):
        # Serialize microphone access so rapid stop/start never opens two audio streams simultaneously
        with self._mic_lock:
            if not self.is_recording or self._stop_event.is_set() or self._closing:
                return
            try:
                with sr.Microphone() as source:
                    self.recognizer.adjust_for_ambient_noise(source, duration=0.35)
                    while self.is_recording and not self._stop_event.is_set() and not self._closing:
                        try:
                            self._safe_after(0, lambda: self.update_status("🎧 أستمع لصوتك الآن...", "#38bdf8"))
                            audio = self.recognizer.listen(source, timeout=1.5, phrase_time_limit=15)
                            if not self.is_recording or self._stop_event.is_set() or self._closing:
                                break
                            self._safe_after(0, lambda: self.update_status("⏳ جاري تحويل الصوت إلى نص...", "#f59e0b"))
                            self.process_audio(audio)
                        except sr.WaitTimeoutError:
                            continue
                        except OSError as e:
                            err = str(e)
                            self._safe_after(0, lambda: self._reset_mic_button_ui(f"⚠️ خطأ في المايكروفون: {err}", "#ef4444"))
                            break
                        except Exception as e:
                            if self.is_recording and not self._closing:
                                err = str(e)
                                self._safe_after(0, lambda: self.update_status(f"⚠️ خطأ بالاستماع: {err}", "#f59e0b"))
                            continue
            except Exception as e:
                err = str(e)
                self._safe_after(
                    0,
                    lambda: self._reset_mic_button_ui(f"⚠️ تعذر فتح المايكروفون (تأكد من توصيله): {err}", "#ef4444"),
                )

    def process_audio(self, audio):
        # Read thread-safe mirrored state (never call Tk widget .get() from worker thread!)
        is_online = self._engine_is_online
        is_arabic = self._lang_is_arabic

        text = ""
        try:
            if is_online:
                lang_code = "ar-EG" if is_arabic else "en-US"
                text = self.recognizer.recognize_google(audio, language=lang_code)
            else:
                with self._whisper_lock:
                    if self.whisper_model is None:
                        from faster_whisper import WhisperModel
                        self.whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
                    model = self.whisper_model

                lang_code = "ar" if is_arabic else "en"
                wav_data = io.BytesIO(audio.get_wav_data())
                segments, _ = model.transcribe(wav_data, language=lang_code)
                text = " ".join(seg.text for seg in segments).strip()

            if text and not self._closing:
                self._safe_after(0, lambda t=text: self.append_recognized_text(t))
        except sr.UnknownValueError:
            self._safe_after(0, lambda: self.update_status("⚠️ لم يتم تمييز الكلام بوضوح، تحدث مجدداً", "#f59e0b"))
        except sr.RequestError:
            self._safe_after(
                0,
                lambda: self.update_status("⚠️ خطأ في الاتصال بجوجل، تحقق من النت أو استخدم وضع أوفلاين", "#ef4444"),
            )
        except Exception as e:
            err = str(e)
            self._safe_after(0, lambda: self.update_status(f"⚠️ خطأ: {err}", "#ef4444"))

    def append_recognized_text(self, new_text: str):
        if self._closing:
            return
        new_text = new_text.strip()
        if not new_text:
            return

        current = self.textbox.get("1.0", "end-1c").strip()
        if current:
            self.textbox.insert("end", f" {new_text}")
        else:
            self.textbox.insert("end", new_text)

        self.update_counters()
        preview = new_text[:30] + ("..." if len(new_text) > 30 else "")
        self.update_status(f'✅ تم التعرف بنجاح: "{preview}"', "#10b981")

        # If Auto-Pour switch is ON: paste directly into active window
        if self.autopour_switch.get():
            self.pour_text_directly(new_text)

    def pour_text_directly(self, text_to_pour: str):
        def _pour():
            try:
                time.sleep(0.1)
                pyperclip.copy(f" {text_to_pour}")
                pyautogui.hotkey("ctrl", "v")
            except Exception as e:
                err = str(e)
                self._safe_after(0, lambda: self.update_status(f"⚠️ تعذر الصب التلقائي: {err}", "#ef4444"))

        threading.Thread(target=_pour, daemon=True).start()

    def start_pour_countdown(self):
        if self._pouring:
            return
        text_content = self.textbox.get("1.0", "end-1c").strip()
        if not text_content:
            messagebox.showinfo("تنبيه", "لا يوجد نص لصبّه! تحدث بالمايك أولاً.")
            return

        self._pouring = True
        self._pour_orig_text = self.pour_btn.cget("text")
        self._pour_orig_color = self.pour_btn.cget("fg_color")

        try:
            pyperclip.copy(text_content)
        except Exception as e:
            self._pouring = False
            self.update_status(f"⚠️ تعذر نسخ النص للصب: {e}", "#ef4444")
            return

        # 100% main-thread Tk countdown (no cross-thread UI mutation!)
        self._pour_tick(3)

    def _pour_tick(self, remaining: int):
        if self._closing:
            return
        if remaining > 0:
            self.pour_btn.configure(
                text=f"⏳ اضغط بالفأرة في المكان المستهدف ({remaining} ثوانٍ)...",
                fg_color="#f59e0b",
            )
            self.update_status(f"🎯 ضع مؤشر الفأرة في المكان المطلوب لصب الكلام خلال {remaining} ثوانٍ...", "#f59e0b")
            self._safe_after(1000, lambda: self._pour_tick(remaining - 1))
        else:
            self.pour_btn.configure(text="🚀 جاري الصب الآن!", fg_color="#10b981")
            self.update_status("🚀 تم صب الكلام بنجاح!", "#10b981")
            self._safe_after(100, self._execute_pour_paste)

    def _execute_pour_paste(self):
        if self._closing:
            return
        try:
            pyautogui.hotkey("ctrl", "v")
        except Exception as e:
            self.update_status(f"⚠️ خطأ أثناء الصب: {e}", "#ef4444")
        self._safe_after(1000, self._finish_pour)

    def _finish_pour(self):
        self._pouring = False
        if self._closing:
            return
        self.pour_btn.configure(text=self._pour_orig_text, fg_color=self._pour_orig_color)
        self.update_status("🟢 تم الصب بنجاح - جاهز للعملية التالية", "#10b981")

    def copy_to_clipboard(self):
        text_content = self.textbox.get("1.0", "end-1c").strip()
        if text_content:
            try:
                pyperclip.copy(text_content)
                self.update_status("📋 تم نسخ النص بالكامل إلى الحافظة!", "#10b981")
                self.copy_btn.configure(text="✅ تم النسخ!")
                self._safe_after(1500, lambda: self.copy_btn.configure(text="📋 نسخ النص"))
            except Exception as e:
                self.update_status(f"⚠️ تعذر النسخ: {e}", "#ef4444")
        else:
            messagebox.showinfo("تنبيه", "مربع النص فارغ!")

    def clear_text(self):
        self.textbox.delete("1.0", "end")
        self.update_counters()
        self.update_status("🗑️ تم مسح النص بالكامل", "#64748b")

    def on_close(self):
        self._closing = True
        self.is_recording = False
        self._stop_event.set()
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None
        if self._mini_pill is not None:
            try:
                if self._mini_pill.winfo_exists():
                    self._mini_pill.destroy()
            except Exception:
                pass
            self._mini_pill = None
        self.destroy()


def main():
    _enable_windows_dpi()
    app = VoiceTyperApp()
    app.mainloop()


if __name__ == "__main__":
    main()
