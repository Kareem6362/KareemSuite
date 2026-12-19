import os
import sys
import re
import json
import math
import html
import shutil
import tempfile
import threading
import subprocess
import ctypes
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import ui_theme

APP_BRAND = "MorphOrb"
APP_ACCENT = "#a855f7"
APP_HOVER = "#c084fc"
APP_LIP = "#6b21a8"
ICON_PATH = TOOLS_DIR / "icons" / "morphorb.ico"

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quick_convert_config.json")
NO_WINDOW_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return cleaned or "output"


def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_config(cfg):
    try:
        cfg_dir = os.path.dirname(CONFIG_PATH) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".qconv_cfg_", suffix=".tmp", dir=cfg_dir)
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


def find_libreoffice():
    which_lo = shutil.which("soffice") or shutil.which("libreoffice")
    if which_lo and os.path.exists(which_lo):
        return which_lo
    if sys.platform == "win32":
        for path in (
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ):
            if os.path.exists(path):
                return path
    return None


def find_unicode_font_path():
    if sys.platform == "win32":
        fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        for fname in ("arial.ttf", "tahoma.ttf", "segoeui.ttf", "calibri.ttf"):
            p = os.path.join(fonts_dir, fname)
            if os.path.exists(p):
                return p
    return None


def parse_page_ranges(range_str: str, total_pages: int):
    """Parse strings like '1-5, 7, 10-8' (supporting Arabic digits) into sorted 0-based page indices."""
    normalized = (range_str or "").strip().translate(ARABIC_DIGITS)
    if not normalized:
        raise ValueError("لم يتم إدخال أرقام صفحات.")
    pages = set()
    for part in normalized.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = [b.strip() for b in part.split("-", 1)]
            if len(bounds) != 2 or not bounds[0].isdigit() or not bounds[1].isdigit():
                raise ValueError(f"نطاق صفحات غير صالح: {part}")
            s, e = int(bounds[0]), int(bounds[1])
            if s > e:
                s, e = e, s
            for num in range(s, e + 1):
                if 1 <= num <= total_pages:
                    pages.add(num - 1)
        else:
            if not part.isdigit():
                raise ValueError(f"رقم صفحة غير صالح: {part}")
            num = int(part)
            if 1 <= num <= total_pages:
                pages.add(num - 1)
    return sorted(pages)


def open_folder_safe(path: str):
    if not path:
        return
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if folder and os.path.isdir(folder):
        try:
            if sys.platform == "win32":
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            pass


def _convert_docx_to_pdf_com(src_path: str, out_path: str):
    """Convert DOCX to PDF using Microsoft Word COM automation cleanly (no orphaned WINWORD)."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word = None
    doc = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(os.path.abspath(src_path), ReadOnly=True)
        # 17 = wdFormatPDF
        doc.SaveAs(os.path.abspath(out_path), FileFormat=17)
        return os.path.exists(out_path) and os.path.getsize(out_path) > 0
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _convert_office_via_libreoffice(src_path: str, out_dir: str, target_ext: str = "pdf"):
    soffice = find_libreoffice()
    if not soffice:
        return None
    cmd = [soffice, "--headless", "--convert-to", target_ext, "--outdir", out_dir, src_path]
    res = subprocess.run(cmd, capture_output=True, timeout=90, creationflags=NO_WINDOW_FLAGS)
    expected = os.path.join(out_dir, os.path.splitext(os.path.basename(src_path))[0] + f".{target_ext}")
    if res.returncode == 0 and os.path.exists(expected):
        return expected
    return None


def _convert_docx_to_pdf_fallback(src_path: str, out_path: str):
    """Multi-page Unicode/Arabic-safe DOCX -> PDF fallback using python-docx + PyMuPDF."""
    import docx
    import fitz

    document = docx.Document(src_path)
    blocks = []
    for p in document.paragraphs:
        txt = p.text.strip()
        if txt:
            safe = html.escape(txt)
            blocks.append(f"<p dir='auto' style='margin:0 0 8px 0; line-height:1.5;'>{safe}</p>")
    for tbl in document.tables:
        rows_html = []
        for row in tbl.rows:
            cells = "".join(
                f"<td style='border:1px solid #cbd5e1; padding:4px 6px;'>{html.escape(c.text.strip())}</td>"
                for c in row.cells
            )
            rows_html.append(f"<tr>{cells}</tr>")
        if rows_html:
            blocks.append(
                "<table style='border-collapse:collapse; width:100%; margin:8px 0; font-size:10pt;'>"
                + "".join(rows_html)
                + "</table>"
            )

    if not blocks:
        blocks = ["<p>(مستند فارغ)</p>"]

    font_path = find_unicode_font_path()
    archive = None
    if font_path:
        archive = fitz.Archive(os.path.dirname(font_path))
        fname = os.path.basename(font_path)
        css_font = (
            f"@font-face {{ font-family: 'SysUni'; src: url('{fname}'); }} "
            "body { font-family: 'SysUni', sans-serif; font-size: 11pt; color: #0f172a; }"
        )
    else:
        css_font = "body { font-family: sans-serif; font-size: 11pt; color: #0f172a; }"

    html_body = "<html><body>" + "\n".join(blocks) + "</body></html>"
    story = fitz.Story(html=html_body, user_css=css_font, archive=archive)
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (42, 42, -42, -42)

    writer = fitz.DocumentWriter(out_path)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()


def _convert_pptx_via_com(src_path: str, out_folder: str, base_name: str):
    """Export PPTX to both PDF and slide PNGs using Microsoft PowerPoint COM automation."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    ppt = None
    pres = None
    try:
        ppt = win32com.client.DispatchEx("PowerPoint.Application")
        pres = ppt.Presentations.Open(os.path.abspath(src_path), WithWindow=False)
        pdf_out = os.path.join(out_folder, f"{base_name}_عرض.pdf")
        # 32 = ppSaveAsPDF
        pres.SaveAs(os.path.abspath(pdf_out), 32)
        slides_dir = os.path.join(out_folder, f"{base_name}_slides_png")
        os.makedirs(slides_dir, exist_ok=True)
        pres.Export(os.path.abspath(slides_dir), "PNG")
        return pdf_out, slides_dir
    finally:
        if pres is not None:
            try:
                pres.Close()
            except Exception:
                pass
        if ppt is not None:
            try:
                ppt.Quit()
            except Exception:
                pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


class QuickConvertOverlay:
    def __init__(self):
        if os.name == "nt":
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MorphOrb.Studio.App")
            except Exception:
                pass

        self.root = tk.Tk()
        self.root.title(APP_BRAND)

        if ICON_PATH.exists():
            try:
                self.root.iconbitmap(str(ICON_PATH))
            except Exception:
                pass

        # Frameless, always on top, chroma-key transparent background
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.transparent_key = "#000001"
        self.root.attributes("-transparentcolor", self.transparent_key)
        self.root.config(bg=self.transparent_key)

        self.screen_width = self.root.winfo_screenwidth()
        self.screen_height = self.root.winfo_screenheight()

        self.collapsed_size = 108
        self.expanded_size = 388
        self.is_expanded = False
        self.is_busy = False
        self.busy_text = ""
        self.hovered_tool_idx = None
        self.last_output_folder = None
        self._is_closing = False

        # Load position & unified studio theme
        self.cfg = load_config()
        self.theme_mode = ui_theme.get_saved_theme()
        default_cx = self.screen_width - self.collapsed_size // 2 - 42
        default_cy = self.screen_height // 2
        self.cx = int(self.cfg.get("cx", default_cx))
        self.cy = int(self.cfg.get("cy", default_cy))
        self._clamp_center(self.collapsed_size)

        self.canvas = tk.Canvas(
            self.root,
            width=self.collapsed_size,
            height=self.collapsed_size,
            bg=self.transparent_key,
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)

        # Drag state
        self._drag_origin_root_x = 0
        self._drag_origin_root_y = 0
        self._drag_origin_cx = self.cx
        self._drag_origin_cy = self.cy
        self.dragged = False

        # Define radial nodes (preserve all 6 tools!)
        self.tools = [
            {
                "id": "pdf_split",
                "icon": "✂",
                "short": "قص PDF",
                "label": "✂ قص وتجزئة PDF",
                "color": "#ef4444",
                "hover": "#f87171",
                "action": self.tool_split_pdf,
            },
            {
                "id": "pdf_merge",
                "icon": "📑",
                "short": "دمج PDF",
                "label": "📑 دمج ملفات PDF",
                "color": "#f59e0b",
                "hover": "#fbbf24",
                "action": self.tool_merge_pdfs,
            },
            {
                "id": "pdf_del",
                "icon": "🗑",
                "short": "حذف صفحات",
                "label": "🗑 حذف صفحات PDF",
                "color": "#dc2626",
                "hover": "#ef4444",
                "action": self.tool_delete_pdf_pages,
            },
            {
                "id": "docx_pdf",
                "icon": "📄",
                "short": "Word↔PDF",
                "label": "📄 Word <-> PDF",
                "color": "#2563eb",
                "hover": "#3b82f6",
                "action": self.tool_docx_pdf,
            },
            {
                "id": "xlsx_csv",
                "icon": "📊",
                "short": "Excel",
                "label": "📊 Excel -> PDF/CSV",
                "color": "#10b981",
                "hover": "#34d399",
                "action": self.tool_xlsx_convert,
            },
            {
                "id": "pptx_img",
                "icon": "📽",
                "short": "PPTX",
                "label": "📽 PPTX -> صور/PDF",
                "color": "#f97316",
                "hover": "#fb923c",
                "action": self.tool_pptx_convert,
            },
        ]

        self.draw_collapsed()

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Enter>", self.on_enter)
        self.canvas.bind("<Button-3>", self.show_context_menu)

    def _clamp_center(self, size):
        half = size // 2
        self.cx = max(half + 6, min(self.screen_width - half - 6, self.cx))
        self.cy = max(half + 6, min(self.screen_height - half - 6, self.cy))

    def _apply_geometry(self, size):
        self._clamp_center(size)
        wx = self.cx - size // 2
        wy = self.cy - size // 2
        self.canvas.config(width=size, height=size)
        self.root.geometry(f"{size}x{size}+{wx}+{wy}")

    def _safe_after(self, callback, *args):
        if self._is_closing:
            return
        try:
            self.root.after(0, lambda: callback(*args))
        except Exception:
            pass

    def _orb_palette(self) -> dict:
        if self.theme_mode == "light":
            return {
                "bg": "#F2EFE9",
                "shadow": "#BDB6A8",
                "outer_shell": "#FCFBF8",
                "inner_shell": "#EFEAE1",
                "bevel_top": "#FFFFFF",
                "bevel_mid": "#DCD6CB",
                "orbit": "#C4BDB0",
                "spoke": "#CFC8BC",
                "ring": APP_ACCENT,
                "ring_inner": "#9333EA",
                "ring_lip": "#C4BDB0",
                "busy_ring": "#D97706",
                "text": "#1C1B19",
                "brand_text": "#6B21A8",
                "pill_bg": "#FAF8F4",
                "pill_border": APP_ACCENT,
                "petal_outline": "#FFFFFF",
                "petal_shadow": "#B5ACA0",
                "menu_bg": "#FAF8F4",
                "menu_fg": "#1C1B19",
                "menu_active_bg": APP_ACCENT,
                "menu_active_fg": "#FFFFFF",
            }
        return {
            "bg": "#141416",
            "shadow": "#09090B",
            "outer_shell": "#24242A",
            "inner_shell": "#1B1B20",
            "bevel_top": "#3E3E48",
            "bevel_mid": "#2C2C34",
            "orbit": "#32323B",
            "spoke": "#2C2C34",
            "ring": APP_ACCENT,
            "ring_inner": APP_HOVER,
            "ring_lip": APP_LIP,
            "busy_ring": "#F59E0B",
            "text": "#F2F2F5",
            "brand_text": "#D8B4FE",
            "pill_bg": "#1F1F24",
            "pill_border": APP_ACCENT,
            "petal_outline": "#E4E4E7",
            "petal_shadow": "#09090B",
            "menu_bg": "#1F1F24",
            "menu_fg": "#F2F2F5",
            "menu_active_bg": APP_ACCENT,
            "menu_active_fg": "#FFFFFF",
        }

    def set_theme(self, mode: str):
        saved = ui_theme.set_saved_theme(mode)
        self.theme_mode = saved
        self._persist_state()
        if self.is_expanded:
            self.draw_expanded()
        else:
            self.draw_collapsed()

    def _persist_state(self):
        self.cfg["cx"] = self.cx
        self.cfg["cy"] = self.cy
        self.cfg["theme"] = self.theme_mode
        save_config(self.cfg)

    def draw_collapsed(self):
        self.canvas.delete("all")
        self._apply_geometry(self.collapsed_size)

        pal = self._orb_palette()
        c = self.collapsed_size // 2
        r = 44

        ring_color = pal["busy_ring"] if self.is_busy else pal["ring"]
        inner_ring = "#FBBF24" if self.is_busy else pal["ring_inner"]

        # Tactile 3D drop shadow / bottom lip
        self.canvas.create_oval(
            c - r, c - r + 4, c + r, c + r + 4,
            fill=pal["shadow"], outline="",
        )
        # Outer shell bevel ring
        self.canvas.create_oval(
            c - r, c - r, c + r, c + r,
            fill=pal["outer_shell"], outline=ring_color, width=3,
        )
        # Recessed groove ring
        self.canvas.create_oval(
            c - r + 5, c - r + 5, c + r - 5, c + r - 5,
            fill=pal["inner_shell"], outline=pal["bevel_top"], width=1,
        )
        # Inner glowing accent bevel
        self.canvas.create_oval(
            c - r + 9, c - r + 9, c + r - 9, c + r - 9,
            fill=pal["outer_shell"], outline=inner_ring, width=2,
        )
        if self.is_busy:
            self.canvas.create_text(c, c - 7, text="⏳", font=("Segoe UI Emoji", 19), fill="#F59E0B")
            self.canvas.create_text(c, c + 17, text="جاري...", font=("Segoe UI", 8, "bold"), fill=pal["text"])
        else:
            self.canvas.create_text(c, c - 8, text="✦", font=("Segoe UI Symbol", 21, "bold"), fill=pal["ring_inner"])
            self.canvas.create_text(c, c + 16, text=APP_BRAND, font=("Segoe UI", 8, "bold"), fill=pal["brand_text"])

    def draw_expanded(self):
        self.canvas.delete("all")
        self._apply_geometry(self.expanded_size)

        pal = self._orb_palette()
        c = self.expanded_size // 2
        bg_r = 180
        center_r = 45
        outer_r = 123

        # 3D Bottom lip shadow under radial disc
        self.canvas.create_oval(
            c - bg_r, c - bg_r + 5, c + bg_r, c + bg_r + 5,
            fill=pal["shadow"], outline="",
        )
        # Main Obsidian Dark / Warm Ivory backdrop disc
        self.canvas.create_oval(
            c - bg_r, c - bg_r, c + bg_r, c + bg_r,
            fill=pal["bg"], outline=pal["ring"], width=3, tags="bg_ring",
        )
        # Inner subtle bevel ring
        self.canvas.create_oval(
            c - bg_r + 5, c - bg_r + 5, c + bg_r - 5, c + bg_r - 5,
            fill="", outline=pal["bevel_top"], width=1,
        )
        # Dashed orbit ring
        self.canvas.create_oval(
            c - outer_r, c - outer_r, c + outer_r, c + outer_r,
            fill="", outline=pal["orbit"], width=1, dash=(4, 4),
        )

        num_tools = len(self.tools)
        for i, tool in enumerate(self.tools):
            angle = i * (360.0 / num_tools) - 90.0
            rad = math.radians(angle)
            nx = c + int(outer_r * math.cos(rad))
            ny = c + int(outer_r * math.sin(rad))

            is_hov = (self.hovered_tool_idx == i)
            line_col = tool["hover"] if is_hov else pal["spoke"]
            self.canvas.create_line(c, c, nx, ny, fill=line_col, width=3 if is_hov else 2)

            node_tag = f"node_{i}"
            nr = 41 if is_hov else 38
            fill_col = tool["hover"] if is_hov else tool["color"]
            out_col = "#FFFFFF" if is_hov else pal["petal_outline"]

            # 3D petal drop lip
            self.canvas.create_oval(
                nx - nr, ny - nr + 4, nx + nr, ny + nr + 4,
                fill=pal["petal_shadow"], outline="",
                tags=(node_tag, "clickable"),
            )
            # 3D petal body
            self.canvas.create_oval(
                nx - nr, ny - nr, nx + nr, ny + nr,
                fill=fill_col, outline=out_col, width=3 if is_hov else 2,
                tags=(node_tag, "clickable"),
            )
            # Subtle inner specular ring
            self.canvas.create_oval(
                nx - nr + 4, ny - nr + 4, nx + nr - 4, ny + nr - 4,
                fill="", outline="#FFFFFF" if is_hov else "", width=1,
                tags=(node_tag, "clickable"),
            )
            self.canvas.create_text(
                nx, ny - 10, text=tool["icon"],
                font=("Segoe UI Emoji", 14), fill="#FFFFFF",
                tags=(node_tag, "clickable"),
            )
            self.canvas.create_text(
                nx, ny + 12, text=tool["short"],
                font=("Segoe UI", 8, "bold"), fill="#FFFFFF",
                tags=(node_tag, "clickable"),
            )

            self.canvas.tag_bind(node_tag, "<ButtonRelease-1>", lambda e, act=tool["action"]: self._on_petal_release(act))
            self.canvas.tag_bind(node_tag, "<Enter>", lambda e, idx=i: self._set_hovered(idx))
            self.canvas.tag_bind(node_tag, "<Leave>", lambda e: self._set_hovered(None))

        # Status / hover label pill inside ring
        status_label = APP_BRAND
        if self.is_busy and self.busy_text:
            status_label = f"⏳ {self.busy_text}"
        elif self.hovered_tool_idx is not None:
            status_label = self.tools[self.hovered_tool_idx]["label"]
        self.canvas.create_rectangle(
            c - 88, c + 51, c + 88, c + 73,
            fill=pal["pill_bg"], outline=pal["pill_border"], width=1,
        )
        self.canvas.create_text(
            c, c + 62, text=status_label,
            font=("Segoe UI", 8, "bold"), fill=pal["text"],
        )

        # 3D Center Close Orb
        ring_col = pal["busy_ring"] if self.is_busy else pal["ring"]
        self.canvas.create_oval(
            c - center_r, c - center_r + 3, c + center_r, c + center_r + 3,
            fill=pal["shadow"], outline="", tags="center",
        )
        self.canvas.create_oval(
            c - center_r, c - center_r, c + center_r, c + center_r,
            fill=pal["outer_shell"], outline=ring_col, width=3, tags="center",
        )
        self.canvas.create_oval(
            c - center_r + 5, c - center_r + 5, c + center_r - 5, c + center_r - 5,
            fill=pal["inner_shell"], outline=pal["bevel_top"], width=1, tags="center",
        )
        self.canvas.create_text(
            c, c - 8, text="⏳" if self.is_busy else "✕",
            font=("Segoe UI", 16, "bold"), fill=pal["text"], tags="center",
        )
        self.canvas.create_text(
            c, c + 15, text="جاري..." if self.is_busy else "إغلاق",
            font=("Segoe UI", 8, "bold"), fill=pal["brand_text"], tags="center",
        )
        self.canvas.tag_bind("center", "<ButtonRelease-1>", self._on_center_release)

    def _set_hovered(self, idx):
        if self.hovered_tool_idx != idx:
            self.hovered_tool_idx = idx
            if self.is_expanded:
                self.draw_expanded()

    def _on_petal_release(self, action):
        if self.dragged:
            return
        if self.is_busy:
            messagebox.showinfo("عملية قيد التنفيذ", "يرجى الانتظار حتى تنتهي عملية التحويل الحالية.")
            return
        action()

    def _on_center_release(self, _event):
        if not self.dragged:
            self.collapse()

    def on_enter(self, _event):
        if not self.is_expanded and not self.dragged:
            self.expand()

    def expand(self):
        self.is_expanded = True
        self.hovered_tool_idx = None
        self.draw_expanded()

    def collapse(self):
        self.is_expanded = False
        self.hovered_tool_idx = None
        self.draw_collapsed()

    def on_press(self, event):
        self._drag_origin_root_x = event.x_root
        self._drag_origin_root_y = event.y_root
        self._drag_origin_cx = self.cx
        self._drag_origin_cy = self.cy
        self.dragged = False

    def on_drag(self, event):
        dx = event.x_root - self._drag_origin_root_x
        dy = event.y_root - self._drag_origin_root_y
        if abs(dx) > 5 or abs(dy) > 5:
            self.dragged = True
        if self.dragged:
            size = self.expanded_size if self.is_expanded else self.collapsed_size
            self.cx = self._drag_origin_cx + dx
            self.cy = self._drag_origin_cy + dy
            self._apply_geometry(size)

    def on_release(self, _event):
        if self.dragged:
            self._persist_state()

    def show_context_menu(self, event):
        pal = self._orb_palette()
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=pal["menu_bg"],
            fg=pal["menu_fg"],
            activebackground=pal["menu_active_bg"],
            activeforeground=pal["menu_active_fg"],
        )
        menu.add_command(
            label=f"🔄 تبديل {APP_BRAND} (فتح/إغلاق)",
            command=lambda: self.collapse() if self.is_expanded else self.expand(),
        )
        if self.last_output_folder and os.path.isdir(self.last_output_folder):
            menu.add_command(
                label="📂 فتح آخر مجلد ناتج",
                command=lambda: open_folder_safe(self.last_output_folder),
            )
        menu.add_separator()
        dark_mark = "✓ " if self.theme_mode == "dark" else "   "
        light_mark = "✓ " if self.theme_mode == "light" else "   "
        menu.add_command(
            label=f"{dark_mark}🌙 الوضع الليلي",
            command=lambda: self.set_theme("dark"),
        )
        menu.add_command(
            label=f"{light_mark}☀️ الوضع الأوف وايت",
            command=lambda: self.set_theme("light"),
        )
        menu.add_separator()
        menu.add_command(label=f"❌ إغلاق {APP_BRAND} بالكامل", command=self.quit_app)
        menu.post(event.x_root, event.y_root)

    def quit_app(self):
        self._is_closing = True
        self._persist_state()
        self.root.destroy()

    def _set_busy(self, busy: bool, text: str = ""):
        self.is_busy = busy
        self.busy_text = text
        if self.is_expanded:
            self.draw_expanded()
        else:
            self.draw_collapsed()

    def _run_background_job(self, busy_label: str, worker_fn):
        """Run heavy conversion off the Tkinter UI thread and report result safely on main thread."""
        self._set_busy(True, busy_label)

        def _runner():
            try:
                title, msg, open_path = worker_fn()
                self._safe_after(self._on_job_success, title, msg, open_path)
            except Exception as e:
                self._safe_after(self._on_job_error, str(e))

        threading.Thread(target=_runner, daemon=True).start()

    def _on_job_success(self, title: str, msg: str, open_path: str):
        self._set_busy(False, "")
        if open_path:
            folder = open_path if os.path.isdir(open_path) else os.path.dirname(open_path)
            if os.path.isdir(folder):
                self.last_output_folder = folder
        messagebox.showinfo(title, msg, parent=self.root)
        if open_path:
            open_folder_safe(open_path)

    def _on_job_error(self, err_msg: str):
        self._set_busy(False, "")
        messagebox.showerror("خطأ في التحويل", f"حدث خطأ أثناء تنفيذ العملية:\n{err_msg}", parent=self.root)

    # ================= TOOLS IMPLEMENTATION =================

    def tool_split_pdf(self):
        file_path = filedialog.askopenfilename(
            parent=self.root,
            title="اختر ملف PDF للقص أو التجزئة",
            filetypes=[("PDF Files", "*.pdf")],
        )
        if not file_path:
            return

        try:
            import pypdf
            reader = pypdf.PdfReader(file_path)
            total_pages = len(reader.pages)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر قراءة ملف PDF:\n{e}", parent=self.root)
            return

        range_str = simpledialog.askstring(
            "تحديد الصفحات للقص",
            f"ملف PDF يحتوي على {total_pages} صفحة.\nأدخل نطاق الصفحات المراد استخراجها (مثال: 1-5 أو 2,4,7):",
            parent=self.root,
        )
        if not range_str:
            return

        try:
            pages_to_extract = parse_page_ranges(range_str, total_pages)
            if not pages_to_extract:
                messagebox.showwarning("تنبيه", f"لم يتم العثور على صفحات صالحة ضمن النطاق (1 إلى {total_pages}).", parent=self.root)
                return
        except ValueError as ve:
            messagebox.showwarning("صيغة غير صالحة", str(ve), parent=self.root)
            return

        base = sanitize_filename(os.path.splitext(os.path.basename(file_path))[0])
        out_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="حفظ الملف المقصوص باسم",
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")],
            initialfile=f"{base}_قص.pdf",
        )
        if not out_path:
            return

        def _work():
            import pypdf
            r = pypdf.PdfReader(file_path)
            writer = pypdf.PdfWriter()
            for p_idx in pages_to_extract:
                writer.add_page(r.pages[p_idx])
            with open(out_path, "wb") as f:
                writer.write(f)
            return (
                "نجاح العملية",
                f"تم قص وحفظ {len(pages_to_extract)} صفحة بنجاح في:\n{out_path}",
                out_path,
            )

        self._run_background_job("جاري قص PDF...", _work)

    def tool_merge_pdfs(self):
        files = filedialog.askopenfilenames(
            parent=self.root,
            title="اختر ملفات PDF المراد دمجها",
            filetypes=[("PDF Files", "*.pdf")],
        )
        if not files or len(files) < 2:
            if files:
                messagebox.showwarning("تنبيه", "يرجى اختيار ملفين PDF على الأقل للدمج.", parent=self.root)
            return

        out_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="حفظ ملف PDF المدمج باسم",
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")],
            initialfile="ملف_مدمج_جديد.pdf",
        )
        if not out_path:
            return

        files_list = list(files)

        def _work():
            import pypdf
            # pypdf 5+/6+ removed PdfMerger; PdfWriter.append is the modern official API
            writer = pypdf.PdfWriter()
            try:
                for f in files_list:
                    writer.append(f)
                with open(out_path, "wb") as out_fp:
                    writer.write(out_fp)
            finally:
                writer.close()
            return (
                "نجاح العملية",
                f"تم دمج {len(files_list)} ملفات PDF بنجاح في:\n{out_path}",
                out_path,
            )

        self._run_background_job("جاري دمج PDF...", _work)

    def tool_delete_pdf_pages(self):
        file_path = filedialog.askopenfilename(
            parent=self.root,
            title="اختر ملف PDF لحذف صفحات منه",
            filetypes=[("PDF Files", "*.pdf")],
        )
        if not file_path:
            return

        try:
            import pypdf
            reader = pypdf.PdfReader(file_path)
            total_pages = len(reader.pages)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر قراءة ملف PDF:\n{e}", parent=self.root)
            return

        del_str = simpledialog.askstring(
            "حذف صفحات",
            f"الملف يحتوي على {total_pages} صفحة.\nأدخل أرقام الصفحات المراد حذفها (مثال: 1, 3 أو 2-4):",
            parent=self.root,
        )
        if not del_str:
            return

        try:
            pages_to_delete = set(parse_page_ranges(del_str, total_pages))
            if not pages_to_delete:
                messagebox.showwarning("تنبيه", f"لم يتم العثور على صفحات صالحة للحذف (1 إلى {total_pages}).", parent=self.root)
                return
            if len(pages_to_delete) >= total_pages:
                messagebox.showwarning("تنبيه", "لا يمكن حذف جميع صفحات الملف!", parent=self.root)
                return
        except ValueError as ve:
            messagebox.showwarning("صيغة غير صالحة", str(ve), parent=self.root)
            return

        base = sanitize_filename(os.path.splitext(os.path.basename(file_path))[0])
        out_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="حفظ الملف بعد الحذف باسم",
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")],
            initialfile=f"{base}_معدل.pdf",
        )
        if not out_path:
            return

        def _work():
            import pypdf
            r = pypdf.PdfReader(file_path)
            writer = pypdf.PdfWriter()
            kept = 0
            for idx in range(total_pages):
                if idx not in pages_to_delete:
                    writer.add_page(r.pages[idx])
                    kept += 1
            with open(out_path, "wb") as f:
                writer.write(f)
            return (
                "نجاح العملية",
                f"تم حذف {len(pages_to_delete)} صفحة (المتبقي {kept} صفحة) وحفظ الملف في:\n{out_path}",
                out_path,
            )

        self._run_background_job("جاري حذف الصفحات...", _work)

    def tool_docx_pdf(self):
        file_path = filedialog.askopenfilename(
            parent=self.root,
            title="اختر ملف Word (DOCX) أو PDF للتحويل",
            filetypes=[("Documents", "*.docx;*.pdf"), ("Word Documents", "*.docx"), ("PDF Files", "*.pdf")],
        )
        if not file_path:
            return

        ext = os.path.splitext(file_path)[1].lower()
        base = sanitize_filename(os.path.splitext(os.path.basename(file_path))[0])

        if ext == ".docx":
            out_path = filedialog.asksaveasfilename(
                parent=self.root,
                title="حفظ ملف PDF باسم",
                defaultextension=".pdf",
                filetypes=[("PDF Files", "*.pdf")],
                initialdir=os.path.dirname(file_path),
                initialfile=f"{base}.pdf",
            )
            if not out_path:
                return

            def _work_docx_to_pdf():
                # Tier 1: optional docx2pdf if installed
                try:
                    import docx2pdf  # optional dependency
                    docx2pdf.convert(file_path, out_path)
                    if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                        return ("تم بنجاح", f"تم تحويل Word إلى PDF بنجاح في:\n{out_path}", out_path)
                except Exception:
                    pass

                # Tier 2: Microsoft Word COM automation (100% fidelity + RTL/Arabic)
                try:
                    if _convert_docx_to_pdf_com(file_path, out_path):
                        return ("تم بنجاح", f"تم تحويل Word إلى PDF بدقة كاملة (Word COM) في:\n{out_path}", out_path)
                except Exception:
                    pass

                # Tier 3: LibreOffice headless if installed
                try:
                    lo_out = _convert_office_via_libreoffice(file_path, os.path.dirname(out_path), "pdf")
                    if lo_out and os.path.exists(lo_out):
                        if os.path.abspath(lo_out) != os.path.abspath(out_path):
                            shutil.move(lo_out, out_path)
                        return ("تم بنجاح", f"تم تحويل Word إلى PDF (LibreOffice) في:\n{out_path}", out_path)
                except Exception:
                    pass

                # Tier 4: Pure-Python multi-page Unicode/Arabic PyMuPDF fallback
                _convert_docx_to_pdf_fallback(file_path, out_path)
                return ("تم بنجاح", f"تم تحويل ملف Word إلى PDF بنجاح في:\n{out_path}", out_path)

            self._run_background_job("Word → PDF...", _work_docx_to_pdf)

        elif ext == ".pdf":
            out_path = filedialog.asksaveasfilename(
                parent=self.root,
                title="حفظ ملف Word (DOCX) باسم",
                defaultextension=".docx",
                filetypes=[("Word Documents", "*.docx")],
                initialdir=os.path.dirname(file_path),
                initialfile=f"{base}.docx",
            )
            if not out_path:
                return

            def _work_pdf_to_docx():
                import docx
                import fitz

                doc_pdf = fitz.open(file_path)
                try:
                    doc = docx.Document()
                    for idx, page in enumerate(doc_pdf):
                        text = page.get_text("text")
                        if text and text.strip():
                            for para in text.split("\n\n"):
                                cleaned = para.strip()
                                if cleaned:
                                    doc.add_paragraph(cleaned)
                        if idx < len(doc_pdf) - 1:
                            doc.add_page_break()
                    doc.save(out_path)
                finally:
                    doc_pdf.close()
                return ("تم بنجاح", f"تم تحويل PDF إلى Word بنجاح في:\n{out_path}", out_path)

            self._run_background_job("PDF → Word...", _work_pdf_to_docx)

    def tool_xlsx_convert(self):
        file_path = filedialog.askopenfilename(
            parent=self.root,
            title="اختر ملف Excel (XLSX / XLS)",
            filetypes=[("Excel Files", "*.xlsx;*.xls")],
        )
        if not file_path:
            return

        base = sanitize_filename(os.path.splitext(os.path.basename(file_path))[0])
        out_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="حفظ التحويل باسم",
            defaultextension=".pdf",
            filetypes=[("PDF Document", "*.pdf"), ("CSV File", "*.csv")],
            initialdir=os.path.dirname(file_path),
            initialfile=f"{base}.pdf",
        )
        if not out_path:
            return

        def _work():
            import pandas as pd

            df = pd.read_excel(file_path).fillna("")
            if out_path.lower().endswith(".csv"):
                df.to_csv(out_path, index=False, encoding="utf-8-sig")
                return ("تم بنجاح", f"تم تحويل Excel إلى CSV بنجاح ({len(df)} صف) في:\n{out_path}", out_path)

            final_pdf = out_path if out_path.lower().endswith(".pdf") else out_path + ".pdf"

            # Render clean Unicode/Arabic-ready multi-page PDF via PyMuPDF Story (auto-fits columns & RTL)
            import fitz

            max_rows = 500
            truncated = len(df) > max_rows
            view_df = df.head(max_rows)

            header_cells = "".join(
                f"<th style='background:#1e293b; color:#ffffff; padding:5px 6px; border:1px solid #334155;'>{html.escape(str(c))}</th>"
                for c in view_df.columns
            )
            body_rows = []
            for r_idx, row in enumerate(view_df.itertuples(index=False)):
                bg = "#f8fafc" if r_idx % 2 == 0 else "#ffffff"
                tds = "".join(
                    f"<td style='background:{bg}; padding:4px 6px; border:1px solid #cbd5e1; word-break:break-word;'>{html.escape(str(v))}</td>"
                    for v in row
                )
                body_rows.append(f"<tr>{tds}</tr>")

            note = f"<p style='font-size:9pt; color:#64748b;'>تم عرض أول {max_rows} صف من إجمالي {len(df)} صف.</p>" if truncated else ""
            font_path = find_unicode_font_path()
            archive = None
            if font_path:
                archive = fitz.Archive(os.path.dirname(font_path))
                fname = os.path.basename(font_path)
                css = f"@font-face {{ font-family: 'SysUni'; src: url('{fname}'); }} body {{ font-family: 'SysUni', sans-serif; font-size: 9pt; }}"
            else:
                css = "body { font-family: sans-serif; font-size: 9pt; }"

            html_doc = (
                f"<html><body><h3 dir='auto' style='margin:0 0 8px 0;'>{html.escape(os.path.basename(file_path))}</h3>"
                f"{note}<table style='border-collapse:collapse; width:100%; font-size:8.5pt;'>"
                f"<thead><tr>{header_cells}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></body></html>"
            )

            story = fitz.Story(html=html_doc, user_css=css, archive=archive)
            mediabox = fitz.paper_rect("a4-l")  # Landscape A4 for tables
            where = mediabox + (28, 28, -28, -28)
            writer = fitz.DocumentWriter(final_pdf)
            more = True
            while more:
                dev = writer.begin_page(mediabox)
                more, _ = story.place(where)
                story.draw(dev)
                writer.end_page()
            writer.close()

            return ("تم بنجاح", f"تم تحويل جدول Excel إلى PDF بنجاح في:\n{final_pdf}", final_pdf)

        self._run_background_job("تحويل Excel...", _work)

    def tool_pptx_convert(self):
        file_path = filedialog.askopenfilename(
            parent=self.root,
            title="اختر ملف عرض تقديمي (PPTX)",
            filetypes=[("PowerPoint", "*.pptx")],
        )
        if not file_path:
            return

        out_folder = filedialog.askdirectory(
            parent=self.root,
            title="اختر مجلد حفظ الصور وملف الـ PDF المستخرج من العرض",
            initialdir=os.path.dirname(file_path),
        )
        if not out_folder:
            return

        base = sanitize_filename(os.path.splitext(os.path.basename(file_path))[0])

        def _work():
            # Tier 1: PowerPoint COM -> exports full-fidelity PDF + PNG image per slide
            try:
                pdf_out, slides_dir = _convert_pptx_via_com(file_path, out_folder, base)
                if os.path.exists(pdf_out):
                    return (
                        "تم بنجاح",
                        f"تم تحويل العرض إلى PDF وصور شرائح PNG بدقة كاملة:\nPDF: {pdf_out}\nالصور: {slides_dir}",
                        out_folder,
                    )
            except Exception:
                pass

            # Tier 2: LibreOffice headless -> PDF, then render each slide page to PNG via PyMuPDF
            import fitz

            pdf_out = os.path.join(out_folder, f"{base}_عرض.pdf")
            slides_dir = os.path.join(out_folder, f"{base}_slides_png")
            os.makedirs(slides_dir, exist_ok=True)

            lo_pdf = None
            try:
                lo_pdf = _convert_office_via_libreoffice(file_path, out_folder, "pdf")
            except Exception:
                lo_pdf = None

            if lo_pdf and os.path.exists(lo_pdf):
                if os.path.abspath(lo_pdf) != os.path.abspath(pdf_out):
                    shutil.move(lo_pdf, pdf_out)
            else:
                # Tier 3: python-pptx + Unicode PyMuPDF Story per slide
                from pptx import Presentation

                prs = Presentation(file_path)
                font_path = find_unicode_font_path()
                archive = None
                if font_path:
                    archive = fitz.Archive(os.path.dirname(font_path))
                    fname = os.path.basename(font_path)
                    css = f"@font-face {{ font-family: 'SysUni'; src: url('{fname}'); }} body {{ font-family: 'SysUni', sans-serif; font-size: 13pt; color: #0f172a; }}"
                else:
                    css = "body { font-family: sans-serif; font-size: 13pt; color: #0f172a; }"

                doc_pdf = fitz.open()
                for idx, slide in enumerate(prs.slides, 1):
                    page = doc_pdf.new_page(width=720, height=540)
                    parts = [f"<h2 dir='auto' style='color:#0284c7; margin:0 0 12px 0;'>الشريحة {idx}</h2>"]
                    for shape in slide.shapes:
                        if shape.has_text_frame:
                            txt = shape.text_frame.text.strip()
                            if txt:
                                parts.append(f"<p dir='auto' style='margin:0 0 8px 0; line-height:1.5;'>{html.escape(txt)}</p>")
                    slide_html = "<html><body>" + "".join(parts) + "</body></html>"
                    page.insert_htmlbox(fitz.Rect(36, 36, 684, 504), slide_html, css=css, archive=archive)
                doc_pdf.save(pdf_out)
                doc_pdf.close()

            # Render crisp PNG image for every slide page from the generated PDF
            pdf_doc = fitz.open(pdf_out)
            try:
                for p_idx, page in enumerate(pdf_doc, 1):
                    pix = page.get_pixmap(dpi=150)
                    pix.save(os.path.join(slides_dir, f"Slide_{p_idx:02d}.png"))
                total_slides = len(pdf_doc)
            finally:
                pdf_doc.close()

            return (
                "تم بنجاح",
                f"تم تحويل {total_slides} شريحة إلى PDF وصور PNG بنجاح:\nPDF: {pdf_out}\nمجلد الصور: {slides_dir}",
                out_folder,
            )

        self._run_background_job("تحويل PPTX...", _work)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = QuickConvertOverlay()
    app.run()
