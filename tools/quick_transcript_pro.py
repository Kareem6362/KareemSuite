import os
import sys
import re
import json
import html
import threading
import urllib.parse
import urllib.request
from pathlib import Path
import customtkinter as ctk
from tkinter import filedialog, messagebox
from youtube_transcript_api import YouTubeTranscriptApi
import yt_dlp

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    import ui_theme
except Exception:
    ui_theme = None

APP_NAME = "ScriptPull"
APP_ACCENT = "#65a30d"
APP_ACCENT_HOVER = "#84cc16"
APP_ICON = BASE_DIR / "icons" / "scriptpull.ico"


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
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ScriptPull.Studio.Desktop")
    except Exception:
        pass


ctk.set_appearance_mode(_get_palette(_get_saved_mode())["ctk_appearance"])
ctk.set_default_color_theme("blue")

_VID_ID_RE = re.compile(r"^[0-9A-Za-z_-]{11}$")


def extract_video_id(url: str) -> str | None:
    """استخراج معرف فيديو يوتيوب بدقة من جميع صيغ الروابط أو المعرف المباشر"""
    raw = (url or "").strip()
    if not raw:
        return None
    if _VID_ID_RE.match(raw):
        return raw

    try:
        parsed = urllib.parse.urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.netloc or "").lower()
        path_parts = [p for p in parsed.path.split("/") if p]

        if "youtu.be" in host and path_parts and _VID_ID_RE.match(path_parts[0]):
            return path_parts[0]

        if "youtube.com" in host or "youtube-nocookie.com" in host:
            qs = urllib.parse.parse_qs(parsed.query)
            if "v" in qs and _VID_ID_RE.match(qs["v"][0]):
                return qs["v"][0]
            if len(path_parts) >= 2 and path_parts[0] in ("shorts", "embed", "live", "v"):
                if _VID_ID_RE.match(path_parts[1]):
                    return path_parts[1]
    except Exception:
        pass

    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([0-9A-Za-z_-]{11})", raw)
    return match.group(1) if match else None


def _normalize_transcript_items(fetched) -> list[dict]:
    """تحويل مخرجات youtube-transcript-api (v0.x و v1.x) إلى قائمة موحدة"""
    if hasattr(fetched, "to_raw_data"):
        raw = fetched.to_raw_data()
    else:
        raw = fetched

    items = []
    for entry in raw:
        if isinstance(entry, dict):
            text = str(entry.get("text", "")).strip()
            start = float(entry.get("start", 0.0))
            duration = float(entry.get("duration", 0.0))
        else:
            text = str(getattr(entry, "text", "")).strip()
            start = float(getattr(entry, "start", 0.0))
            duration = float(getattr(entry, "duration", 0.0))
        text = html.unescape(text).replace("\n", " ").strip()
        if text:
            items.append({"text": text, "start": start, "duration": duration})
    return items


def _parse_json3_subtitles(raw_text: str) -> list[dict]:
    data = json.loads(raw_text)
    items = []
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if text:
            start = ev.get("tStartMs", 0) / 1000.0
            duration = ev.get("dDurationMs", 0) / 1000.0
            items.append({"text": html.unescape(text), "start": start, "duration": duration})
    return items


def _parse_vtt_timestamp(ts: str) -> float:
    parts = ts.strip().replace(",", ".").split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
    except ValueError:
        pass
    return 0.0


def _parse_vtt_subtitles(raw_text: str) -> list[dict]:
    items = []
    lines = raw_text.splitlines()
    i = 0
    tag_re = re.compile(r"<[^>]+>")
    while i < len(lines):
        line = lines[i].strip()
        if "-->" in line:
            start_str = line.split("-->")[0].strip().split(" ")[0]
            start = _parse_vtt_timestamp(start_str)
            i += 1
            chunk = []
            while i < len(lines) and lines[i].strip():
                cleaned = html.unescape(tag_re.sub("", lines[i].strip()))
                if cleaned:
                    chunk.append(cleaned)
                i += 1
            text = " ".join(chunk).strip()
            if text and (not items or items[-1]["text"] != text):
                items.append({"text": text, "start": start, "duration": 2.0})
        else:
            i += 1
    return items


def _format_srt_time(seconds: float) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    total_s = max(0, int(seconds))
    m, s = divmod(total_s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


class QuickTranscriptProApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.theme_mode = _get_saved_mode()
        self.palette = _get_palette(self.theme_mode)
        ctk.set_appearance_mode(self.palette["ctk_appearance"])

        self.title("ScriptPull — مفرغ نصوص وترانزكريبت يوتيوب")
        self.geometry("840x730")
        self.minsize(600, 500)
        self.resizable(True, True)
        self.configure(fg_color=self.palette["bg"])

        if APP_ICON.is_file():
            try:
                self.iconbitmap(str(APP_ICON))
            except Exception:
                pass

        self.current_transcript_data = []
        self.video_title = ""
        self.detected_lang = ""
        self.is_fetching = False
        self._closing = False

        self._card_lips = []
        self._cards = []

        self.build_ui()
        self.apply_theme(self.theme_mode)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_ui(self):
        p = self.palette
        card_border = p["border_top"] if p["mode"] == "dark" else p["border"]

        # Header
        header_lip = ctk.CTkFrame(self, corner_radius=16, fg_color=p["border_lip"], border_width=0)
        header_lip.pack(fill="x", padx=18, pady=(14, 8))
        self.header = ctk.CTkFrame(
            header_lip,
            corner_radius=15,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["accent"],
        )
        self.header.pack(fill="x", pady=(0, 3))
        self._card_lips.append(header_lip)

        header_top = ctk.CTkFrame(self.header, fg_color="transparent")
        header_top.pack(fill="x", padx=16, pady=(12, 3))

        self.title_lbl = ctk.CTkLabel(
            header_top,
            text="📜 ScriptPull",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=p["accent"],
        )
        self.title_lbl.pack(side="left")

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
            width=76,
            height=28,
            corner_radius=8,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=lambda: self.switch_theme("dark"),
        )
        self.btn_theme_dark.pack(side="left", padx=(3, 2), pady=3)

        self.btn_theme_light = ctk.CTkButton(
            self.theme_seg,
            text="☀️ أوف وايت",
            width=88,
            height=28,
            corner_radius=8,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=lambda: self.switch_theme("light"),
        )
        self.btn_theme_light.pack(side="left", padx=(2, 3), pady=3)

        self.sub_lbl = ctk.CTkLabel(
            self.header,
            text="التقاط وتفريغ النصوص والترانزكريبت لأي فيديو يوتيوب بدقة عالية مع خيارات التوقيت والنسخ والحفظ",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=p["text_muted"],
            wraplength=760,
            justify="left",
        )
        self.sub_lbl.pack(anchor="w", padx=16, pady=(0, 12))

        # URL Input Card
        url_lip = ctk.CTkFrame(self, corner_radius=15, fg_color=p["border_lip"], border_width=0)
        url_lip.pack(fill="x", padx=18, pady=6)
        url_frame = ctk.CTkFrame(url_lip, corner_radius=14, fg_color=p["surface"], border_width=2, border_color=card_border)
        url_frame.pack(fill="x", pady=(0, 3))
        self._card_lips.append(url_lip)
        self._cards.append(url_frame)

        input_row = ctk.CTkFrame(url_frame, fg_color="transparent")
        input_row.pack(fill="x", padx=14, pady=12)

        self.url_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="ضع رابط فيديو يوتيوب هنا ثم اضغط Enter...",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            height=42,
            corner_radius=10,
            border_width=2,
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            text_color=p["text"],
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.url_entry.bind("<Return>", lambda e: self.start_fetch())

        self.paste_btn = ctk.CTkButton(
            input_row,
            text="📋 لصق",
            width=82,
            height=42,
            corner_radius=10,
            border_width=2,
            command=self.paste_url,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
        )
        self.paste_btn.pack(side="left", padx=(0, 6))

        self.fetch_btn = ctk.CTkButton(
            input_row,
            text="⚡ جلب الترانزكريبت",
            width=150,
            height=42,
            corner_radius=10,
            border_width=2,
            command=self.start_fetch,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
        )
        self.fetch_btn.pack(side="left")

        # Toolbar Frame (Options & Search)
        tool_frame = ctk.CTkFrame(self, corner_radius=10, fg_color="transparent")
        tool_frame.pack(fill="x", padx=18, pady=(4, 6))
        tool_frame.columnconfigure(1, weight=1)

        self.timestamp_var = ctk.BooleanVar(value=True)
        self.ts_cb = ctk.CTkCheckBox(
            tool_frame,
            text="إظهار التوقيت [00:01:23]",
            variable=self.timestamp_var,
            command=self.render_transcript,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["btn_border"],
            text_color=p["text"],
        )
        self.ts_cb.grid(row=0, column=0, padx=(0, 10), sticky="w")

        self.search_entry = ctk.CTkEntry(
            tool_frame,
            placeholder_text="🔍 بحث داخل النص...",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            height=34,
            corner_radius=10,
            border_width=2,
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            text_color=p["text"],
        )
        self.search_entry.grid(row=0, column=1, padx=(0, 10), sticky="ew")
        self.search_entry.bind("<KeyRelease>", lambda e: self.render_transcript())

        self.stats_lbl = ctk.CTkLabel(
            tool_frame,
            text="الكلمات: 0",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["text_muted"],
        )
        self.stats_lbl.grid(row=0, column=2, sticky="e")

        # Main Transcript Display Textbox Card
        text_lip = ctk.CTkFrame(self, corner_radius=15, fg_color=p["border_lip"], border_width=0)
        text_lip.pack(fill="both", expand=True, padx=18, pady=6)
        text_frame = ctk.CTkFrame(text_lip, corner_radius=14, fg_color=p["surface"], border_width=2, border_color=card_border)
        text_frame.pack(fill="both", expand=True, pady=(0, 3))
        self._card_lips.append(text_lip)
        self._cards.append(text_frame)

        self.text_area = ctk.CTkTextbox(
            text_frame,
            font=ctk.CTkFont(family="Segoe UI", size=14),
            fg_color=p["entry_bg"],
            border_width=2,
            border_color=p["entry_border"],
            text_color=p["text"],
            wrap="word",
            corner_radius=10,
            activate_scrollbars=True,
        )
        self.text_area.pack(fill="both", expand=True, padx=10, pady=10)

        # Bottom Action Buttons
        bot_frame = ctk.CTkFrame(self, fg_color="transparent")
        bot_frame.pack(fill="x", padx=18, pady=(6, 14))

        self.copy_btn = ctk.CTkButton(
            bot_frame,
            text="📋 نسخ النص كاملاً",
            height=42,
            corner_radius=10,
            border_width=2,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            command=self.copy_all,
        )
        self.copy_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.save_btn = ctk.CTkButton(
            bot_frame,
            text="💾 حفظ كملف نصي (.txt / .srt)",
            height=42,
            corner_radius=10,
            border_width=2,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            command=self.save_txt,
        )
        self.save_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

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

        self.header.configure(fg_color=p["surface"], border_color=p["accent"])
        self.title_lbl.configure(text_color=p["accent"])
        self.sub_lbl.configure(text_color=p["text_muted"])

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

        for ent in (self.url_entry, self.search_entry):
            ent.configure(fg_color=p["entry_bg"], border_color=p["entry_border"], text_color=p["text"])
        self.text_area.configure(fg_color=p["entry_bg"], border_color=p["entry_border"], text_color=p["text"])
        self.ts_cb.configure(
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["btn_border"],
            text_color=p["text"],
        )
        self.stats_lbl.configure(text_color=p["text_muted"])

        for btn in (self.paste_btn, self.copy_btn):
            btn.configure(
                fg_color=p["btn_bg"],
                hover_color=p["btn_hover"],
                border_color=p["btn_border"],
                text_color=p["btn_text"],
            )
        for btn in (self.fetch_btn, self.save_btn):
            btn.configure(
                fg_color=p["accent"],
                hover_color=p["accent_hover"],
                border_color=p["accent_hover"],
                text_color=p["accent_text"],
            )

    def paste_url(self):
        try:
            clip = self.clipboard_get().strip()
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, clip)
        except Exception:
            pass

    def start_fetch(self):
        if self.is_fetching:
            return

        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("تنبيه", "يرجى وضع رابط فيديو يوتيوب أولاً!")
            return

        vid_id = extract_video_id(url)
        if not vid_id:
            messagebox.showerror("خطأ", "تعذر استخراج معرف الفيديو من الرابط. تأكد من صحة الرابط.")
            return

        self.is_fetching = True
        self.fetch_btn.configure(state="disabled", text="⏳ جاري الجلب...")
        self.text_area.delete("1.0", "end")
        self.text_area.insert("1.0", "⏳ جاري استخراج الترانزكريبت والنصوص التلقائية من يوتيوب، يرجى الانتظار ثوانٍ معدودة...")

        threading.Thread(target=self.fetch_worker, args=(vid_id, url), daemon=True).start()

    def _fetch_via_transcript_api(self, vid_id: str) -> tuple[list[dict], str]:
        # Support both youtube-transcript-api v1.x (instance .list) and v0.x (static .list_transcripts)
        if hasattr(YouTubeTranscriptApi, "list_transcripts"):
            tx_list = YouTubeTranscriptApi.list_transcripts(vid_id)
        else:
            tx_list = YouTubeTranscriptApi().list(vid_id)

        tx = None
        preferred_langs = ["ar", "ar-EG", "ar-SA", "en", "en-US", "en-GB"]
        for finder in (
            lambda: tx_list.find_manually_created_transcript(preferred_langs),
            lambda: tx_list.find_transcript(preferred_langs),
            lambda: tx_list.find_generated_transcript(preferred_langs),
            lambda: next(iter(tx_list)),
        ):
            try:
                tx = finder()
                if tx is not None:
                    break
            except Exception:
                continue

        if tx is None:
            return [], ""

        lang_label = getattr(tx, "language", "") or getattr(tx, "language_code", "")
        fetched = tx.fetch()
        return _normalize_transcript_items(fetched), lang_label

    def _fetch_via_yt_dlp(self, url: str) -> tuple[list[dict], str, str]:
        ydl_opts = {
            "skip_download": True,
            "writeautomaticsub": True,
            "writesubtitles": True,
            "subtitleslangs": ["ar", "en"],
            "quiet": True,
            "no_warnings": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False) or {}

        title = info.get("title", "") or ""
        sub_sources = [info.get("subtitles") or {}, info.get("automatic_captions") or {}]
        lang_order = ["ar", "ar-EG", "en", "en-US", "en-orig"]

        chosen_formats = None
        chosen_lang = ""
        for src in sub_sources:
            for code in lang_order:
                if code in src and src[code]:
                    chosen_formats = src[code]
                    chosen_lang = code
                    break
            if chosen_formats:
                break
            if src:
                chosen_lang = next(iter(src))
                chosen_formats = src[chosen_lang]
                break

        if not chosen_formats:
            return [], title, ""

        # Prefer json3 then vtt
        for ext_pref in ("json3", "vtt"):
            for fmt in chosen_formats:
                if fmt.get("ext") == ext_pref and fmt.get("url"):
                    req = urllib.request.Request(fmt["url"], headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=12) as resp:
                        raw_text = resp.read().decode("utf-8", errors="replace")
                    items = _parse_json3_subtitles(raw_text) if ext_pref == "json3" else _parse_vtt_subtitles(raw_text)
                    if items:
                        return items, title, chosen_lang

        return [], title, chosen_lang

    def fetch_worker(self, vid_id: str, url: str):
        transcript_data = []
        video_title = ""
        lang_label = ""
        err_detail = ""

        # 1. Try youtube_transcript_api
        try:
            transcript_data, lang_label = self._fetch_via_transcript_api(vid_id)
        except Exception as e:
            err_detail = str(e)

        # 2. Fallback to yt-dlp subtitle extraction
        if not transcript_data:
            try:
                transcript_data, video_title, lang_label = self._fetch_via_yt_dlp(url)
            except Exception as e:
                if not err_detail:
                    err_detail = str(e)

        if not self._closing:
            try:
                self.after(0, lambda: self.on_fetch_complete(transcript_data, video_title, lang_label, err_detail))
            except Exception:
                pass

    def on_fetch_complete(self, transcript_data: list[dict], video_title: str, lang_label: str, err_detail: str):
        if self._closing:
            return
        self.is_fetching = False
        self.fetch_btn.configure(state="normal", text="⚡ جلب الترانزكريبت")
        self.current_transcript_data = transcript_data
        self.video_title = video_title
        self.detected_lang = lang_label

        if not self.current_transcript_data:
            self.text_area.delete("1.0", "end")
            msg = "❌ تعذر العثور على ترانزكريبت أو نصوص متاحة لهذا الفيديو (قد لا يحتوي على كابشن أو ترجمة تلقائية مفعلة)."
            if err_detail:
                msg += f"\n\nتفاصيل: {err_detail}"
            self.text_area.insert("1.0", msg)
            self.stats_lbl.configure(text="الكلمات: 0")
            return

        self.render_transcript()

    def render_transcript(self):
        if not self.current_transcript_data:
            return

        show_timestamps = self.timestamp_var.get()
        query = self.search_entry.get().strip().lower()

        lines = []
        total_words = 0

        for item in self.current_transcript_data:
            text = item.get("text", "").strip()
            start = item.get("start", 0.0)

            if query and query not in text.lower():
                continue

            total_words += len(text.split())

            if show_timestamps:
                m, s = divmod(int(start), 60)
                h, m = divmod(m, 60)
                time_str = f"[{h:02d}:{m:02d}:{s:02d}]" if h > 0 else f"[{m:02d}:{s:02d}]"
                lines.append(f"{time_str} {text}")
            else:
                lines.append(text)

        output_text = "\n".join(lines) if show_timestamps else " ".join(lines)
        self.text_area.delete("1.0", "end")
        self.text_area.insert("1.0", output_text)
        lang_suffix = f" | اللغة: {self.detected_lang}" if self.detected_lang else ""
        self.stats_lbl.configure(text=f"الكلمات: {total_words} كلمة{lang_suffix}")

    def copy_all(self):
        text = self.text_area.get("1.0", "end-1c").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
            messagebox.showinfo("تم النسخ", "تم نسخ النص كاملاً إلى الحافظة!")

    def save_txt(self):
        text = self.text_area.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("تنبيه", "لا يوجد نص لحفظه.")
            return

        safe_title = re.sub(r'[<>:"/\\|?*]', "_", self.video_title).strip()[:60] or "ترانزكريبت_يوتيوب"
        save_path = filedialog.asksaveasfilename(
            title="حفظ الترانزكريبت",
            defaultextension=".txt",
            filetypes=[("Text File", "*.txt"), ("SubRip Subtitles", "*.srt")],
            initialfile=f"{safe_title}.txt",
        )
        if save_path:
            try:
                if save_path.lower().endswith(".srt") and self.current_transcript_data:
                    srt_blocks = []
                    for idx, item in enumerate(self.current_transcript_data, 1):
                        start = float(item.get("start", 0.0))
                        dur = max(0.5, float(item.get("duration", 2.0)))
                        srt_blocks.append(
                            f"{idx}\n{_format_srt_time(start)} --> {_format_srt_time(start + dur)}\n{item['text']}\n"
                        )
                    content = "\n".join(srt_blocks)
                else:
                    content = text

                with open(save_path, "w", encoding="utf-8") as f:
                    f.write(content)
                messagebox.showinfo("تم الحفظ", f"تم حفظ النص بنجاح في:\n{save_path}")
            except Exception as e:
                messagebox.showerror("خطأ", f"تعذر حفظ الملف:\n{e}")

    def on_close(self):
        self._closing = True
        self.destroy()


def main():
    _enable_windows_dpi()
    app = QuickTranscriptProApp()
    app.mainloop()


if __name__ == "__main__":
    main()
