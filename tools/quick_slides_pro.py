import os
import sys
import io
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image, ImageTk
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    import ui_theme
except Exception:
    ui_theme = None

APP_NAME = "DeckView"
APP_ACCENT = "#ea580c"
APP_ACCENT_HOVER = "#f97316"
APP_ICON = BASE_DIR / "icons" / "deckview.ico"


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
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DeckView.Studio.Desktop")
    except Exception:
        pass


ctk.set_appearance_mode(_get_palette(_get_saved_mode())["ctk_appearance"])
ctk.set_default_color_theme("blue")


class QuickSlidesProApp(ctk.CTk):
    def __init__(self, initial_file: str | None = None):
        super().__init__()

        self.theme_mode = _get_saved_mode()
        self.palette = _get_palette(self.theme_mode)
        ctk.set_appearance_mode(self.palette["ctk_appearance"])

        self.title("DeckView — عارض عروض الباوربوينت التقديمية")
        self.geometry("1080x760")
        self.minsize(740, 520)
        self.resizable(True, True)
        self.configure(fg_color=self.palette["bg"])

        if APP_ICON.is_file():
            try:
                self.iconbitmap(str(APP_ICON))
            except Exception:
                pass

        self.current_presentation = None
        self.slides_data = []
        self.sidebar_buttons = []
        self.current_slide_idx = 0
        self.is_fullscreen = False
        self.show_notes = False
        self._resize_job = None
        self._current_pil_imgs = []

        self.build_ui()
        self.apply_theme(self.theme_mode)
        self.bind_keys()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        if initial_file and os.path.isfile(initial_file):
            self.after(100, lambda: self.load_pptx(initial_file))

    def build_ui(self):
        p = self.palette

        # Top 3D Control Bar
        self.top_lip = ctk.CTkFrame(self, corner_radius=0, fg_color=p["border_lip"], border_width=0)
        self.top_lip.pack(fill="x", side="top")

        self.top_bar = ctk.CTkFrame(
            self.top_lip,
            corner_radius=12,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["border_top"] if p["mode"] == "dark" else p["border"],
        )
        self.top_bar.pack(fill="x", padx=8, pady=(6, 3))

        # Left side: Brand + Open + Filename
        left_grp = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        left_grp.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=7)

        self.brand_lbl = ctk.CTkLabel(
            left_grp,
            text="📊 DeckView",
            font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
            text_color=p["accent"],
        )
        self.brand_lbl.pack(side="left", padx=(2, 10))

        self.open_btn = ctk.CTkButton(
            left_grp,
            text="📂 فتح PPTX",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_width=2,
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            corner_radius=10,
            command=self.open_file,
            height=34,
            width=112,
        )
        self.open_btn.pack(side="left", padx=(0, 8))

        self.file_name_lbl = ctk.CTkLabel(
            left_grp,
            text="لم يتم فتح أي ملف بعد",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["text_muted"],
            anchor="w",
        )
        self.file_name_lbl.pack(side="left", padx=4, fill="x", expand=True)

        # Right side: Theme Switcher + Fullscreen + Notes + Nav
        right_grp = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        right_grp.pack(side="right", padx=(4, 10), pady=7)

        self.theme_seg = ctk.CTkFrame(
            right_grp,
            corner_radius=10,
            fg_color=p["surface_sunk"],
            border_width=2,
            border_color=p["border"],
        )
        self.theme_seg.pack(side="right", padx=(8, 0))

        self.btn_theme_dark = ctk.CTkButton(
            self.theme_seg,
            text="🌙 داكن",
            width=68,
            height=26,
            corner_radius=7,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=lambda: self.switch_theme("dark"),
        )
        self.btn_theme_dark.pack(side="left", padx=(2, 1), pady=2)

        self.btn_theme_light = ctk.CTkButton(
            self.theme_seg,
            text="☀️ أوف وايت",
            width=82,
            height=26,
            corner_radius=7,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=lambda: self.switch_theme("light"),
        )
        self.btn_theme_light.pack(side="left", padx=(1, 2), pady=2)

        self.fs_btn = ctk.CTkButton(
            right_grp,
            text="🖥 العرض (F5)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            text_color=p["btn_text"],
            border_width=2,
            border_color=p["btn_border"],
            corner_radius=10,
            command=self.toggle_fullscreen,
            height=34,
            width=102,
        )
        self.fs_btn.pack(side="right", padx=3)

        self.notes_btn = ctk.CTkButton(
            right_grp,
            text="📝 ملاحظات",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            text_color=p["btn_text"],
            border_width=2,
            border_color=p["btn_border"],
            corner_radius=10,
            width=90,
            height=34,
            command=self.toggle_notes,
        )
        self.notes_btn.pack(side="right", padx=3)

        self.slide_counter_lbl = ctk.CTkLabel(
            right_grp,
            text="0 / 0",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["accent"],
            width=54,
        )
        self.slide_counter_lbl.pack(side="right", padx=4)

        self.next_btn = ctk.CTkButton(
            right_grp,
            text="التالي ◀",
            width=72,
            height=34,
            corner_radius=10,
            border_width=2,
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self.next_slide,
        )
        self.next_btn.pack(side="right", padx=2)

        self.prev_btn = ctk.CTkButton(
            right_grp,
            text="▶ السابق",
            width=72,
            height=34,
            corner_radius=10,
            border_width=2,
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self.prev_slide,
        )
        self.prev_btn.pack(side="right", padx=2)

        # Main Body: Split into Sidebar (Thumbnails) & Center (Slide Canvas)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=8, pady=8)

        # Sidebar 3D wrapper
        self.sidebar_lip = ctk.CTkFrame(self.body, corner_radius=15, fg_color=p["border_lip"], border_width=0)
        self.sidebar_lip.pack(side="left", fill="y", padx=(0, 8), pady=0)

        self.sidebar = ctk.CTkScrollableFrame(
            self.sidebar_lip,
            width=210,
            corner_radius=14,
            border_width=2,
            border_color=p["border_top"] if p["mode"] == "dark" else p["border"],
            fg_color=p["surface"],
            label_text="الشرائح",
            label_font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            label_fg_color=p["surface_alt"],
            label_text_color=p["accent"],
        )
        self.sidebar.pack(fill="both", expand=True, pady=(0, 3))

        # Right area (Slide Canvas + optional Speaker Notes bar)
        self.right_container = ctk.CTkFrame(self.body, fg_color="transparent")
        self.right_container.pack(side="right", fill="both", expand=True)

        self.center_lip = ctk.CTkFrame(self.right_container, corner_radius=15, fg_color=p["border_lip"], border_width=0)
        self.center_lip.pack(fill="both", expand=True)

        self.center_frame = ctk.CTkFrame(
            self.center_lip,
            corner_radius=14,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["border_top"] if p["mode"] == "dark" else p["border"],
        )
        self.center_frame.pack(fill="both", expand=True, pady=(0, 3))

        self.slide_canvas = tk.Canvas(self.center_frame, bg=p["surface_sunk"], highlightthickness=0)
        self.slide_canvas.pack(fill="both", expand=True, padx=10, pady=10)
        self.slide_canvas.bind("<Configure>", self._on_canvas_configure)
        self.slide_canvas.bind("<MouseWheel>", self._on_mouse_wheel)

        # Speaker notes frame (hidden by default)
        self.notes_lip = ctk.CTkFrame(self.right_container, corner_radius=13, fg_color=p["border_lip"], border_width=0)
        self.notes_frame = ctk.CTkFrame(
            self.notes_lip,
            height=115,
            corner_radius=12,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["border_top"] if p["mode"] == "dark" else p["border"],
        )
        self.notes_frame.pack(fill="both", expand=True, pady=(0, 3))
        self.notes_box = ctk.CTkTextbox(
            self.notes_frame,
            height=95,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=p["entry_bg"],
            border_width=2,
            border_color=p["entry_border"],
            text_color=p["text"],
            wrap="word",
        )
        self.notes_box.pack(fill="both", expand=True, padx=8, pady=8)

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
        self.top_lip.configure(fg_color=p["border_lip"])
        self.top_bar.configure(fg_color=p["surface"], border_color=card_border)
        self.brand_lbl.configure(text_color=p["accent"])
        self.file_name_lbl.configure(text_color=p["text"] if self.slides_data else p["text_muted"])
        self.slide_counter_lbl.configure(text_color=p["accent"])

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

        for btn in (self.open_btn, self.next_btn, self.prev_btn):
            btn.configure(
                fg_color=p["accent"],
                hover_color=p["accent_hover"],
                border_color=p["accent_hover"],
                text_color=p["accent_text"],
            )

        if self.is_fullscreen:
            self.fs_btn.configure(fg_color=p["danger"], hover_color=p["danger_hover"], border_color="#f87171", text_color="#FFFFFF")
        else:
            self.fs_btn.configure(fg_color=p["btn_bg"], hover_color=p["btn_hover"], border_color=p["btn_border"], text_color=p["btn_text"])

        if self.show_notes:
            self.notes_btn.configure(fg_color=p["accent"], hover_color=p["accent_hover"], border_color=p["accent_hover"], text_color=p["accent_text"])
        else:
            self.notes_btn.configure(fg_color=p["btn_bg"], hover_color=p["btn_hover"], border_color=p["btn_border"], text_color=p["btn_text"])

        self.sidebar_lip.configure(fg_color=p["border_lip"])
        self.sidebar.configure(
            fg_color=p["surface"],
            border_color=card_border,
            label_fg_color=p["surface_alt"],
            label_text_color=p["accent"],
        )
        self.center_lip.configure(fg_color=p["border_lip"])
        self.center_frame.configure(fg_color=p["surface"], border_color=card_border)
        self.slide_canvas.configure(bg=p["surface_sunk"])

        self.notes_lip.configure(fg_color=p["border_lip"])
        self.notes_frame.configure(fg_color=p["surface"], border_color=card_border)
        self.notes_box.configure(fg_color=p["entry_bg"], border_color=p["entry_border"], text_color=p["text"])

        self._highlight_active_sidebar_btn()
        self.render_current_slide()

    def _on_canvas_configure(self, event=None):
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.after(25, self.render_current_slide)

    def _on_mouse_wheel(self, event):
        if not self.slides_data:
            return
        if event.delta < 0:
            self.next_slide()
        elif event.delta > 0:
            self.prev_slide()

    def bind_keys(self):
        self.bind("<Right>", lambda e: self.next_slide())
        self.bind("<Down>", lambda e: self.next_slide())
        self.bind("<Next>", lambda e: self.next_slide())
        self.bind("<space>", lambda e: self.next_slide())
        self.bind("<Left>", lambda e: self.prev_slide())
        self.bind("<Up>", lambda e: self.prev_slide())
        self.bind("<Prior>", lambda e: self.prev_slide())
        self.bind("<Home>", lambda e: self.goto_slide(0))
        self.bind("<End>", lambda e: self.goto_slide(len(self.slides_data) - 1))
        self.bind("<F5>", lambda e: self.toggle_fullscreen())
        self.bind("<Escape>", lambda e: self.exit_fullscreen())

    def toggle_notes(self):
        p = self.palette
        self.show_notes = not self.show_notes
        if self.show_notes:
            self.notes_lip.pack(fill="x", pady=(8, 0))
            self.notes_btn.configure(fg_color=p["accent"], hover_color=p["accent_hover"], border_color=p["accent_hover"], text_color=p["accent_text"])
            self._update_notes_display()
        else:
            self.notes_lip.pack_forget()
            self.notes_btn.configure(fg_color=p["btn_bg"], hover_color=p["btn_hover"], border_color=p["btn_border"], text_color=p["btn_text"])
        self._on_canvas_configure()

    def _update_notes_display(self):
        if not self.show_notes:
            return
        self.notes_box.configure(state="normal")
        self.notes_box.delete("1.0", "end")
        if self.slides_data and 0 <= self.current_slide_idx < len(self.slides_data):
            notes = self.slides_data[self.current_slide_idx].get("notes", "").strip()
            self.notes_box.insert("1.0", notes if notes else "لا توجد ملاحظات متحدث لهذه الشريحة.")
        else:
            self.notes_box.insert("1.0", "لا توجد شريحة مفتوحة.")
        self.notes_box.configure(state="disabled")

    def toggle_fullscreen(self):
        p = self.palette
        self.is_fullscreen = not self.is_fullscreen
        self.attributes("-fullscreen", self.is_fullscreen)
        if self.is_fullscreen:
            self.sidebar_lip.pack_forget()
            self.fs_btn.configure(text="✕ إنهاء (Esc)", fg_color=p["danger"], hover_color=p["danger_hover"], border_color="#f87171", text_color="#FFFFFF")
        else:
            self.sidebar_lip.pack(side="left", fill="y", padx=(0, 8), pady=0, before=self.right_container)
            self.fs_btn.configure(text="🖥 العرض (F5)", fg_color=p["btn_bg"], hover_color=p["btn_hover"], border_color=p["btn_border"], text_color=p["btn_text"])
        self._on_canvas_configure()

    def exit_fullscreen(self):
        if self.is_fullscreen:
            self.toggle_fullscreen()

    def open_file(self):
        f = filedialog.askopenfilename(
            title="اختر ملف عرض تقديمي",
            filetypes=[("PowerPoint Presentation", "*.pptx"), ("All Files", "*.*")],
        )
        if f:
            self.load_pptx(f)

    def _extract_shapes(self, shapes, texts: list[str], images: list[Image.Image]):
        for shape in shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                try:
                    self._extract_shapes(shape.shapes, texts, images)
                except Exception:
                    pass
                continue

            if getattr(shape, "has_text_frame", False):
                for p in shape.text_frame.paragraphs:
                    t = p.text.strip()
                    if t:
                        texts.append(t)

            if getattr(shape, "has_table", False):
                try:
                    for row in shape.table.rows:
                        cells = [c.text.strip() for c in row.cells if c.text.strip()]
                        if cells:
                            texts.append(" | ".join(cells))
                except Exception:
                    pass

            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    im_blob = shape.image.blob
                    with Image.open(io.BytesIO(im_blob)) as opened:
                        pil_im = opened.convert("RGBA")
                    images.append(pil_im)
                except Exception:
                    pass

    def _clear_slides_memory(self):
        for s in self.slides_data:
            for im in s.get("images", []):
                try:
                    im.close()
                except Exception:
                    pass
        self.slides_data.clear()
        self._current_pil_imgs.clear()

    def load_pptx(self, file_path: str):
        try:
            prs = Presentation(file_path)
            self._clear_slides_memory()
            self.current_presentation = prs

            for s_idx, slide in enumerate(prs.slides):
                texts = []
                images = []
                self._extract_shapes(slide.shapes, texts, images)

                notes = ""
                try:
                    if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                        notes = slide.notes_slide.notes_text_frame.text.strip()
                except Exception:
                    pass

                self.slides_data.append({
                    "texts": texts,
                    "images": images,
                    "notes": notes,
                    "title": texts[0] if texts else f"شريحة {s_idx + 1}",
                })

            self.file_name_lbl.configure(
                text=f"📊 {os.path.basename(file_path)} ({len(self.slides_data)} شريحة)",
                text_color=self.palette["text"],
            )
            self.current_slide_idx = 0
            self.populate_sidebar()
            self.render_current_slide()

        except Exception as e:
            messagebox.showerror("خطأ في فتح الملف", f"تعذر قراءة ملف العرض التقديمي:\n{e}")

    def populate_sidebar(self):
        p = self.palette
        for widget in self.sidebar.winfo_children():
            widget.destroy()
        self.sidebar_buttons.clear()

        for idx, slide in enumerate(self.slides_data):
            raw_title = slide["title"].replace("\n", " ")
            title = (raw_title[:22] + "…") if len(raw_title) > 22 else raw_title
            btn = ctk.CTkButton(
                self.sidebar,
                text=f"{idx + 1}. {title}",
                anchor="w",
                height=38,
                corner_radius=10,
                border_width=2,
                fg_color=p["btn_bg"],
                hover_color=p["btn_hover"],
                border_color=p["btn_border"],
                text_color=p["btn_text"],
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                command=lambda i=idx: self.goto_slide(i),
            )
            btn.pack(fill="x", pady=3, padx=4)
            self.sidebar_buttons.append(btn)

        self._highlight_active_sidebar_btn()

    def _highlight_active_sidebar_btn(self):
        p = self.palette
        for idx, btn in enumerate(self.sidebar_buttons):
            if idx == self.current_slide_idx:
                btn.configure(
                    fg_color=p["accent"],
                    hover_color=p["accent_hover"],
                    border_color=p["accent_hover"],
                    text_color=p["accent_text"],
                )
            else:
                btn.configure(
                    fg_color=p["btn_bg"],
                    hover_color=p["btn_hover"],
                    border_color=p["btn_border"],
                    text_color=p["btn_text"],
                )

    def goto_slide(self, idx: int):
        if 0 <= idx < len(self.slides_data):
            self.current_slide_idx = idx
            self._highlight_active_sidebar_btn()
            self.render_current_slide()

    def next_slide(self):
        if self.current_slide_idx < len(self.slides_data) - 1:
            self.current_slide_idx += 1
            self._highlight_active_sidebar_btn()
            self.render_current_slide()

    def prev_slide(self):
        if self.current_slide_idx > 0:
            self.current_slide_idx -= 1
            self._highlight_active_sidebar_btn()
            self.render_current_slide()

    def render_current_slide(self):
        self._resize_job = None
        self.slide_canvas.delete("all")
        self._current_pil_imgs.clear()

        cw = max(self.slide_canvas.winfo_width(), 400)
        ch = max(self.slide_canvas.winfo_height(), 300)

        if not self.slides_data:
            p = self.palette
            self.slide_counter_lbl.configure(text="0 / 0")
            self.slide_canvas.create_text(
                cw // 2,
                ch // 2 - 14,
                text="📊 DeckView",
                font=("Segoe UI", 24, "bold"),
                fill=p["accent"],
            )
            self.slide_canvas.create_text(
                cw // 2,
                ch // 2 + 24,
                text="اضغط على '📂 فتح PPTX' لعرض الشرائح هنا",
                font=("Segoe UI", 14),
                fill=p["text_muted"],
            )
            self._update_notes_display()
            return

        total = len(self.slides_data)
        self.slide_counter_lbl.configure(text=f"{self.current_slide_idx + 1} / {total}")
        self._update_notes_display()

        slide = self.slides_data[self.current_slide_idx]

        # Maintain 16:9 slide aspect ratio with padding
        pad = 14
        avail_w = max(200, cw - pad * 2)
        avail_h = max(150, ch - pad * 2)
        aspect = 16 / 9
        if avail_w / avail_h > aspect:
            sw = int(avail_h * aspect)
            sh = avail_h
        else:
            sw = avail_w
            sh = int(avail_w / aspect)

        ox = (cw - sw) // 2
        oy = (ch - sh) // 2

        # Subtle drop shadow matching theme
        shadow_color = "#C4BDB0" if self.palette["mode"] == "light" else "#09090B"
        self.slide_canvas.create_rectangle(
            ox + 6, oy + 6, ox + sw + 6, oy + sh + 6,
            fill=shadow_color, outline="", width=0,
        )
        # Slide background
        self.slide_canvas.create_rectangle(
            ox, oy, ox + sw, oy + sh,
            fill="#ffffff", outline="#f97316", width=2,
        )
        # Top accent bar
        self.slide_canvas.create_rectangle(
            ox, oy, ox + sw, oy + max(6, int(sh * 0.035)),
            fill="#ea580c", width=0,
        )
        # Slide number footer
        self.slide_canvas.create_text(
            ox + sw - 26,
            oy + sh - 20,
            text=f"{self.current_slide_idx + 1} / {total}",
            font=("Segoe UI", max(9, int(sh * 0.022)), "bold"),
            fill="#64748b",
            anchor="e",
        )

        texts = slide["texts"]
        images = slide["images"]
        has_img = len(images) > 0

        cur_y = oy + int(sh * 0.10)
        bottom_limit = oy + sh - int(sh * 0.08)

        if texts:
            title_font_sz = max(13, min(34, int(min(sw, sh) * 0.046)))
            title_id = self.slide_canvas.create_text(
                ox + sw // 2,
                cur_y,
                text=texts[0],
                font=("Segoe UI", title_font_sz, "bold"),
                fill="#0f172a",
                width=int(sw * 0.86),
                justify="center",
                anchor="n",
            )
            bbox = self.slide_canvas.bbox(title_id)
            cur_y = (bbox[3] if bbox else cur_y + int(sh * 0.10)) + int(sh * 0.045)

            # Divider under title
            self.slide_canvas.create_line(
                ox + int(sw * 0.08), cur_y - int(sh * 0.022),
                ox + int(sw * 0.92), cur_y - int(sh * 0.022),
                fill="#e2e8f0", width=1,
            )

            bullet_font_sz = max(10, min(22, int(min(sw, sh) * 0.030)))
            bullet_max_w = int(sw * (0.50 if has_img else 0.84))
            bullet_x = ox + int(sw * 0.07)

            for line in texts[1:]:
                if cur_y >= bottom_limit - 18:
                    self.slide_canvas.create_text(
                        bullet_x,
                        bottom_limit - 14,
                        text="… (المزيد من النص في الشريحة)",
                        font=("Segoe UI", max(9, bullet_font_sz - 2), "italic"),
                        fill="#94a3b8",
                        anchor="nw",
                    )
                    break
                b_id = self.slide_canvas.create_text(
                    bullet_x,
                    cur_y,
                    text=f"•  {line}",
                    font=("Segoe UI", bullet_font_sz),
                    fill="#334155",
                    anchor="nw",
                    width=bullet_max_w,
                )
                b_bbox = self.slide_canvas.bbox(b_id)
                cur_y = (b_bbox[3] if b_bbox else cur_y + 24) + max(8, int(sh * 0.022))

        # Render embedded image(s) non-destructively (copy before thumbnail!)
        if has_img:
            try:
                im_copy = images[0].copy()
                max_im_w = max(80, int(sw * (0.36 if texts else 0.78)))
                max_im_h = max(80, int(sh * (0.56 if texts else 0.74)))
                im_copy.thumbnail((max_im_w, max_im_h), Image.Resampling.LANCZOS)
                tk_img = ImageTk.PhotoImage(im_copy)
                self._current_pil_imgs.append(tk_img)
                img_x = ox + int(sw * (0.78 if texts else 0.50))
                img_y = oy + int(sh * (0.58 if texts else 0.52))
                self.slide_canvas.create_image(img_x, img_y, image=tk_img)
            except Exception:
                pass

    def on_close(self):
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except Exception:
                pass
        self._clear_slides_memory()
        self.destroy()


def main():
    _enable_windows_dpi()
    initial = sys.argv[1] if len(sys.argv) > 1 else None
    app = QuickSlidesProApp(initial_file=initial)
    app.mainloop()


if __name__ == "__main__":
    main()
