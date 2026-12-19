import os
import sys
import json
import glob
import re
import shutil
import tempfile
import threading
import subprocess
import customtkinter as ctk
from tkinter import filedialog, messagebox
import yt_dlp

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

try:
    import ui_theme
except Exception:
    ui_theme = None

APP_NAME = "SonicRip"
APP_ACCENT = "#f43f5e"
APP_ACCENT_HOVER = "#fb7185"
APP_ICON = os.path.join(_TOOLS_DIR, "icons", "sonicrip.ico")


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
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SonicRip.Studio.Desktop")
    except Exception:
        pass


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


ctk.set_appearance_mode(_get_palette(_get_saved_mode())["ctk_appearance"])
ctk.set_default_color_theme("blue")

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "youtube_to_mp3_config.json")
NO_WINDOW_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

_ACTIVE_PROCS_LOCK = threading.Lock()
_ACTIVE_PROCS = set()
_YTDLP_PATCHED = False


def _patch_ytdlp_popen():
    """Ensure yt-dlp subprocesses (ffmpeg/ffprobe) never flash CMD windows under pythonw.exe
    and can be terminated cleanly on cancel/close."""
    global _YTDLP_PATCHED
    if _YTDLP_PATCHED:
        return
    try:
        from yt_dlp.utils import _utils as ytdlp_utils
        orig_popen = ytdlp_utils.Popen

        class SilentTrackedPopen(orig_popen):
            def __init__(self, args, *remaining, **kwargs):
                if sys.platform == "win32" and not kwargs.get("shell", False):
                    flags = kwargs.get("creationflags", 0)
                    kwargs["creationflags"] = flags | subprocess.CREATE_NO_WINDOW
                super().__init__(args, *remaining, **kwargs)
                with _ACTIVE_PROCS_LOCK:
                    _ACTIVE_PROCS.add(self)

            def wait(self, *args, **kwargs):
                try:
                    return super().wait(*args, **kwargs)
                finally:
                    with _ACTIVE_PROCS_LOCK:
                        _ACTIVE_PROCS.discard(self)

            def communicate(self, *args, **kwargs):
                try:
                    return super().communicate(*args, **kwargs)
                finally:
                    with _ACTIVE_PROCS_LOCK:
                        _ACTIVE_PROCS.discard(self)

        ytdlp_utils.Popen = SilentTrackedPopen
        if hasattr(yt_dlp.utils, "Popen"):
            yt_dlp.utils.Popen = SilentTrackedPopen
        _YTDLP_PATCHED = True
    except Exception:
        pass


def terminate_active_subprocesses():
    """Cleanly terminate any child ffmpeg/ffprobe subprocesses spawned by yt-dlp."""
    with _ACTIVE_PROCS_LOCK:
        procs = list(_ACTIVE_PROCS)
    for proc in procs:
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
        except Exception:
            pass
        finally:
            with _ACTIVE_PROCS_LOCK:
                _ACTIVE_PROCS.discard(proc)


def find_ffmpeg_location():
    """Locate ffmpeg executable or directory across PATH, WinGet Gyan.FFmpeg, and imageio_ffmpeg."""
    which_ff = shutil.which("ffmpeg")
    if which_ff and os.path.exists(which_ff):
        return os.path.dirname(which_ff)

    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates = []
        if local_app:
            links_ff = os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffmpeg.exe")
            if os.path.exists(links_ff):
                return os.path.dirname(links_ff)
            winget_pkgs = os.path.join(local_app, "Microsoft", "WinGet", "Packages")
            if os.path.isdir(winget_pkgs):
                candidates.extend(
                    glob.glob(os.path.join(winget_pkgs, "*FFmpeg*", "**", "ffmpeg.exe"), recursive=True)
                )
        for common in (r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"):
            if os.path.exists(common):
                candidates.append(common)
        for path in candidates:
            if os.path.exists(path):
                return os.path.dirname(path)

    try:
        import imageio_ffmpeg
        ff_exe = imageio_ffmpeg.get_ffmpeg_exe()
        if ff_exe and os.path.exists(ff_exe):
            return ff_exe
    except Exception:
        pass

    return None


def load_config():
    user_music = os.path.join(os.path.expanduser("~"), "Music")
    user_downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    default_dir = user_music if os.path.exists(user_music) else user_downloads
    defaults = {
        "save_directory": default_dir,
        "quality": "320",
        "embed_cover": True,
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                defaults.update(data)
        except Exception:
            pass
    if not defaults["save_directory"] or not os.path.isdir(defaults["save_directory"]):
        defaults["save_directory"] = default_dir
    return defaults


def save_config(cfg):
    try:
        cfg_dir = os.path.dirname(CONFIG_PATH) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".yt_mp3_cfg_", suffix=".tmp", dir=cfg_dir)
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


def format_bytes(num_bytes):
    if not num_bytes or num_bytes <= 0:
        return "0 MB"
    if num_bytes >= 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 ** 3):.2f} GB"
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.0f} KB"
    return f"{int(num_bytes)} B"


def format_eta(seconds):
    if seconds is None or seconds < 0:
        return ""
    s = int(seconds)
    m, sec = divmod(s, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"


class DownloadCancelledError(Exception):
    pass


QUALITY_LABELS = {
    "320": "320 kbps (الأعلى)",
    "256": "256 kbps (ممتازة)",
    "192": "192 kbps (جيدة)",
    "128": "128 kbps (صغيرة)",
}


class YouTubeToMP3App(ctk.CTk):
    def __init__(self):
        super().__init__()
        _patch_ytdlp_popen()

        self.theme_mode = _get_saved_mode()
        self.palette = _get_palette(self.theme_mode)
        ctk.set_appearance_mode(self.palette["ctk_appearance"])

        self.title("SonicRip — محمل واستوديو الصوت MP3")
        self.geometry("780x760")
        self.minsize(580, 520)
        self.resizable(True, True)
        self.configure(fg_color=self.palette["bg"])

        if os.path.exists(APP_ICON):
            try:
                self.iconbitmap(APP_ICON)
            except Exception:
                pass

        self.cfg = load_config()
        self.save_directory = self.cfg["save_directory"]
        self.ffmpeg_location = find_ffmpeg_location()

        self.last_downloaded_file = None
        self.is_downloading = False
        self._is_closing = False
        self._progress_state = "idle"
        self.cancel_event = threading.Event()

        self._card_lips = []
        self._cards = []
        self._title_labels = []
        self._muted_labels = []
        self._entries = []
        self._secondary_btns = []

        self.build_ui()
        self.apply_theme(self.theme_mode)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _safe_after(self, callback, *args):
        if self._is_closing:
            return
        try:
            if self.winfo_exists():
                self.after(0, lambda: self._run_if_alive(callback, *args))
        except Exception:
            pass

    def _run_if_alive(self, callback, *args):
        if not self._is_closing:
            try:
                if self.winfo_exists():
                    callback(*args)
            except Exception:
                pass

    def _make_3d_card(self, parent, padx=16, pady=6):
        p = self.palette
        lip = ctk.CTkFrame(parent, corner_radius=15, fg_color=p["border_lip"], border_width=0)
        lip.pack(fill="x", padx=padx, pady=pady)
        card = ctk.CTkFrame(
            lip,
            corner_radius=14,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["border_top"] if p["mode"] == "dark" else p["border"],
        )
        card.pack(fill="x", padx=(0, 0), pady=(0, 3))
        self._card_lips.append(lip)
        self._cards.append(card)
        return card

    def build_ui(self):
        p = self.palette

        # Header (Sticky Top)
        header_lip = ctk.CTkFrame(self, corner_radius=16, fg_color=p["border_lip"], border_width=0)
        header_lip.pack(fill="x", padx=18, pady=(14, 6))
        header_frame = ctk.CTkFrame(
            header_lip,
            corner_radius=15,
            fg_color=p["surface"],
            border_width=2,
            border_color=p["accent"],
        )
        header_frame.pack(fill="x", pady=(0, 3))
        self._card_lips.append(header_lip)
        self.header_frame = header_frame

        header_top = ctk.CTkFrame(header_frame, fg_color="transparent")
        header_top.pack(fill="x", padx=16, pady=(12, 4))

        self.title_lbl = ctk.CTkLabel(
            header_top,
            text="🎵 SonicRip",
            font=ctk.CTkFont(family="Segoe UI", size=23, weight="bold"),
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
        self.theme_seg.pack(side="right", padx=(8, 0))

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

        ff_ok = self.ffmpeg_location is not None
        self.ff_badge = ctk.CTkLabel(
            header_top,
            text="✓ FFmpeg جاهز" if ff_ok else "⚠ FFmpeg غير موجود",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color="#064e3b" if ff_ok else "#7f1d1d",
            text_color="#34d399" if ff_ok else "#fca5a5",
            corner_radius=8,
            padx=10,
            pady=3,
        )
        self.ff_badge.pack(side="right", padx=6)

        self.sub_lbl = ctk.CTkLabel(
            header_frame,
            text="تحميل وتحويل فيديوهات يوتيوب إلى صوت MP3 نقي (320 kbps) بنقرة واحدة مع غلاف الألبوم",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=p["text_muted"],
            wraplength=680,
            justify="left",
        )
        self.sub_lbl.pack(anchor="w", padx=16, pady=(0, 12))
        self._muted_labels.append(self.sub_lbl)

        # Scrollable body so resizing to any height never clips controls
        self.body_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=p["bg"],
            corner_radius=0,
        )
        self.body_scroll.pack(fill="both", expand=True, padx=2, pady=(0, 6))

        # URL Frame
        url_frame = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        url_title = ctk.CTkLabel(
            url_frame,
            text="🔗 رابط فيديو يوتيوب (URL):",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=p["text"],
        )
        url_title.pack(anchor="w", padx=16, pady=(12, 6))
        self._title_labels.append(url_title)

        input_row = ctk.CTkFrame(url_frame, fg_color="transparent")
        input_row.pack(fill="x", padx=16, pady=(0, 14))

        self.url_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="https://www.youtube.com/watch?v=...",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            height=42,
            corner_radius=10,
            border_width=2,
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            text_color=p["text"],
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.url_entry.bind("<Return>", lambda _e: self.start_download_thread())
        self._entries.append(self.url_entry)

        self.paste_btn = ctk.CTkButton(
            input_row,
            text="📋 لصق الرابط",
            width=108,
            height=42,
            command=self.paste_url,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            text_color=p["accent_text"],
            border_width=2,
            border_color=p["accent_hover"],
            corner_radius=10,
        )
        self.paste_btn.pack(side="left", padx=(0, 6))

        self.clear_btn = ctk.CTkButton(
            input_row,
            text="✖ مسح",
            width=74,
            height=42,
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            text_color=p["btn_text"],
            border_width=2,
            border_color=p["btn_border"],
            command=self.clear_url,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            corner_radius=10,
        )
        self.clear_btn.pack(side="left")
        self._secondary_btns.append(self.clear_btn)

        # Options Frame
        opts_frame = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        dir_lbl = ctk.CTkLabel(
            opts_frame,
            text="📁 مكان حفظ الأغاني:",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=p["text"],
        )
        dir_lbl.pack(anchor="w", padx=16, pady=(12, 4))
        self._title_labels.append(dir_lbl)

        dir_row = ctk.CTkFrame(opts_frame, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(0, 10))

        self.dir_display = ctk.CTkEntry(
            dir_row,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            height=38,
            corner_radius=10,
            border_width=2,
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            text_color=p["text_muted"],
        )
        self.dir_display.insert(0, self.save_directory)
        self.dir_display.configure(state="readonly")
        self.dir_display.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.change_dir_btn = ctk.CTkButton(
            dir_row,
            text="📂 تغيير المجلد...",
            width=128,
            height=38,
            command=self.choose_directory,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            text_color=p["btn_text"],
            border_width=2,
            border_color=p["btn_border"],
            corner_radius=10,
        )
        self.change_dir_btn.pack(side="left")
        self._secondary_btns.append(self.change_dir_btn)

        # Quality Row
        quality_row = ctk.CTkFrame(opts_frame, fg_color="transparent")
        quality_row.pack(fill="x", padx=16, pady=(6, 10))

        quality_lbl = ctk.CTkLabel(
            quality_row,
            text="🎧 جودة الصوت:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["text"],
        )
        quality_lbl.pack(side="left", padx=(0, 14))
        self._title_labels.append(quality_lbl)

        saved_q = str(self.cfg.get("quality", "320"))
        if saved_q not in QUALITY_LABELS:
            saved_q = "320"
        self.quality_var = ctk.StringVar(value=saved_q)
        self.quality_menu = ctk.CTkSegmentedButton(
            quality_row,
            values=list(QUALITY_LABELS.values()),
            command=self.set_quality,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            selected_color=p["accent"],
            selected_hover_color=p["accent_hover"],
            unselected_color=p["btn_bg"],
            unselected_hover_color=p["btn_hover"],
            fg_color=p["surface_sunk"],
            text_color=p["text"],
            corner_radius=10,
        )
        self.quality_menu.set(QUALITY_LABELS[saved_q])
        self.quality_menu.pack(side="left", fill="x", expand=True)

        self.embed_cover_var = ctk.BooleanVar(value=bool(self.cfg.get("embed_cover", True)))
        self.cover_cb = ctk.CTkCheckBox(
            opts_frame,
            text="دمج غلاف الألبوم وبيانات الفنان تلقائياً داخل ملف الـ MP3 (ID3 Metadata & Artwork)",
            variable=self.embed_cover_var,
            command=self._persist_config,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["btn_border"],
            text_color=p["text"],
        )
        self.cover_cb.pack(anchor="w", padx=16, pady=(2, 14))

        # Status Frame
        self.status_frame = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        self.video_title_lbl = ctk.CTkLabel(
            self.status_frame,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=p["accent_hover"],
            wraplength=670,
            justify="center",
        )
        self.video_title_lbl.pack(pady=(12, 4), padx=16)

        self.status_lbl = ctk.CTkLabel(
            self.status_frame,
            text="جاهز للتحميل، الصق الرابط واضغط على زر التحميل أدناه",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color=p["text_muted"],
        )
        self.status_lbl.pack(pady=(0, 8), padx=16)

        self.progress_bar = ctk.CTkProgressBar(
            self.status_frame,
            height=14,
            corner_radius=7,
            fg_color=p["surface_sunk"],
            progress_color=p["accent"],
        )
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=20, pady=(0, 8))

        self.progress_detail_lbl = ctk.CTkLabel(
            self.status_frame,
            text="0%",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["text_muted"],
        )
        self.progress_detail_lbl.pack(pady=(0, 12))

        # Actions Frame
        action_frame = ctk.CTkFrame(self.body_scroll, fg_color="transparent")
        action_frame.pack(fill="x", padx=16, pady=(8, 16))

        primary_row = ctk.CTkFrame(action_frame, fg_color="transparent")
        primary_row.pack(fill="x", pady=(0, 10))

        self.download_btn = ctk.CTkButton(
            primary_row,
            text="📥 بدء التحميل والتحويل إلى MP3",
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            height=52,
            corner_radius=12,
            border_width=2,
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            command=self.start_download_thread,
        )
        self.download_btn.pack(side="left", fill="x", expand=True)

        self.cancel_btn = ctk.CTkButton(
            primary_row,
            text="⏹ إلغاء",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            width=114,
            height=52,
            corner_radius=12,
            border_width=2,
            fg_color=p["danger"],
            hover_color=p["danger_hover"],
            border_color="#f87171",
            text_color="#FFFFFF",
            state="disabled",
            command=self.cancel_download,
        )
        self.cancel_btn.pack(side="left", padx=(8, 0))

        sec_row = ctk.CTkFrame(action_frame, fg_color="transparent")
        sec_row.pack(fill="x")

        self.open_folder_btn = ctk.CTkButton(
            sec_row,
            text="📂 فتح مجلد الحفظ",
            height=40,
            corner_radius=10,
            border_width=2,
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            command=self.open_saved_folder,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.open_folder_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._secondary_btns.append(self.open_folder_btn)

        self.play_file_btn = ctk.CTkButton(
            sec_row,
            text="▶ تشغيل الأغنية الآن",
            state="disabled",
            height=40,
            corner_radius=10,
            border_width=2,
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            command=self.play_downloaded_audio,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.play_file_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self._secondary_btns.append(self.play_file_btn)

    def switch_theme(self, mode: str):
        saved = _set_saved_mode(mode)
        self.apply_theme(saved)

    def apply_theme(self, mode: str):
        self.theme_mode = "light" if str(mode).lower() == "light" else "dark"
        p = _get_palette(self.theme_mode)
        self.palette = p
        ctk.set_appearance_mode(p["ctk_appearance"])

        self.configure(fg_color=p["bg"])
        self.body_scroll.configure(fg_color=p["bg"])

        card_border = p["border_top"] if p["mode"] == "dark" else p["border"]
        for lip in self._card_lips:
            lip.configure(fg_color=p["border_lip"])
        for card in self._cards:
            card.configure(fg_color=p["surface"], border_color=card_border)

        self.header_frame.configure(fg_color=p["surface"], border_color=p["accent"])
        self.title_lbl.configure(text_color=p["accent"])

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

        ff_ok = self.ffmpeg_location is not None
        if p["mode"] == "light":
            self.ff_badge.configure(
                fg_color="#D1FAE5" if ff_ok else "#FEE2E2",
                text_color="#065F46" if ff_ok else "#991B1B",
            )
        else:
            self.ff_badge.configure(
                fg_color="#064E3B" if ff_ok else "#7F1D1D",
                text_color="#34D399" if ff_ok else "#FCA5A5",
            )

        for lbl in self._title_labels:
            lbl.configure(text_color=p["text"])
        for lbl in self._muted_labels:
            lbl.configure(text_color=p["text_muted"])

        for ent in self._entries:
            ent.configure(fg_color=p["entry_bg"], border_color=p["entry_border"], text_color=p["text"])
        self.dir_display.configure(fg_color=p["entry_bg"], border_color=p["entry_border"], text_color=p["text_muted"])

        for btn in self._secondary_btns:
            btn.configure(
                fg_color=p["btn_bg"],
                hover_color=p["btn_hover"],
                border_color=p["btn_border"],
                text_color=p["btn_text"],
            )

        self.paste_btn.configure(
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
        )
        self.download_btn.configure(
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
        )
        self.cancel_btn.configure(fg_color=p["danger"], hover_color=p["danger_hover"])

        self.quality_menu.configure(
            selected_color=p["accent"],
            selected_hover_color=p["accent_hover"],
            unselected_color=p["btn_bg"],
            unselected_hover_color=p["btn_hover"],
            fg_color=p["surface_sunk"],
            text_color=p["text"],
        )
        self.cover_cb.configure(
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["btn_border"],
            text_color=p["text"],
        )
        self.video_title_lbl.configure(text_color=p["accent"])
        self.progress_bar.configure(fg_color=p["surface_sunk"])
        if self._progress_state == "idle":
            self.progress_bar.configure(progress_color=p["accent"])
            self.status_lbl.configure(text_color=p["text_muted"])
            self.progress_detail_lbl.configure(text_color=p["text_muted"])
        elif self._progress_state == "working":
            self.progress_bar.configure(progress_color=p["accent"])
            self.status_lbl.configure(text_color=p["accent"])
            self.progress_detail_lbl.configure(text_color=p["text_muted"])
        elif self._progress_state == "success":
            self.progress_bar.configure(progress_color=p["success"])
            self.status_lbl.configure(text_color=p["success"])
            self.progress_detail_lbl.configure(text_color=p["success"])
        elif self._progress_state == "cancelled":
            self.progress_bar.configure(progress_color=p["warning"])
            self.status_lbl.configure(text_color=p["warning"])
            self.progress_detail_lbl.configure(text_color=p["text_muted"])
        elif self._progress_state == "failed":
            self.progress_bar.configure(progress_color=p["danger"])
            self.status_lbl.configure(text_color=p["danger"])
            self.progress_detail_lbl.configure(text_color=p["danger"])

    def _persist_config(self):
        self.cfg["save_directory"] = self.save_directory
        self.cfg["quality"] = self.quality_var.get()
        self.cfg["embed_cover"] = bool(self.embed_cover_var.get())
        save_config(self.cfg)

    def paste_url(self):
        try:
            clipboard_text = self.clipboard_get().strip()
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, clipboard_text)
        except Exception:
            pass

    def clear_url(self):
        if self.is_downloading:
            return
        self._progress_state = "idle"
        self.url_entry.delete(0, "end")
        self.video_title_lbl.configure(text="")
        self.status_lbl.configure(text="جاهز للتحميل، الصق الرابط واضغط على الزر أدناه", text_color=self.palette["text_muted"])
        self.progress_bar.configure(progress_color=self.palette["accent"])
        self.progress_bar.set(0)
        self.progress_detail_lbl.configure(text="0%", text_color=self.palette["text_muted"])

    def choose_directory(self):
        chosen_dir = filedialog.askdirectory(initialdir=self.save_directory, title="اختر مجلد حفظ الأغاني")
        if chosen_dir:
            self.save_directory = chosen_dir
            self.dir_display.configure(state="normal")
            self.dir_display.delete(0, "end")
            self.dir_display.insert(0, self.save_directory)
            self.dir_display.configure(state="readonly")
            self._persist_config()

    def set_quality(self, choice):
        match = re.search(r"\d+", choice)
        if match:
            self.quality_var.set(match.group(0))
            self._persist_config()

    def open_saved_folder(self):
        try:
            os.makedirs(self.save_directory, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(self.save_directory)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.save_directory])
            else:
                subprocess.Popen(["xdg-open", self.save_directory])
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المجلد:\n{e}")

    def play_downloaded_audio(self):
        if self.last_downloaded_file and os.path.exists(self.last_downloaded_file):
            try:
                if sys.platform == "win32":
                    os.startfile(self.last_downloaded_file)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", self.last_downloaded_file])
                else:
                    subprocess.Popen(["xdg-open", self.last_downloaded_file])
            except Exception as e:
                messagebox.showerror("خطأ", f"تعذر تشغيل الملف:\n{e}")
        else:
            messagebox.showinfo("تنبيه", "الملف غير موجود أو لم ينتهِ التحميل بعد.")

    def cancel_download(self):
        if not self.is_downloading:
            return
        self.cancel_event.set()
        self._progress_state = "cancelled"
        self.cancel_btn.configure(state="disabled", text="جاري الإلغاء...")
        self.status_lbl.configure(text="⏹ جاري إلغاء التحميل وإغلاق العمليات...", text_color=self.palette["warning"])
        threading.Thread(target=terminate_active_subprocesses, daemon=True).start()

    def start_download_thread(self):
        if self.is_downloading:
            return

        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("تنبيه", "يرجى لصق أو كتابة رابط فيديو يوتيوب أولاً!")
            return
        if not re.match(r"^https?://", url, re.IGNORECASE):
            messagebox.showwarning("رابط غير صالح", "يرجى إدخال رابط يبدأ بـ https:// أو http://")
            return

        # Re-check ffmpeg in case user installed it while app was open
        if not self.ffmpeg_location:
            self.ffmpeg_location = find_ffmpeg_location()
        if not self.ffmpeg_location:
            messagebox.showerror(
                "FFmpeg غير موجود",
                "لم يتم العثور على أداة FFmpeg اللازمة لتحويل الصوت إلى MP3.\nيرجى التأكد من تثبيت FFmpeg (Gyan.FFmpeg) ثم المحاولة مجدداً."
            )
            return

        # Snapshot all UI/Tkinter values on the MAIN thread (thread-safe)
        quality = self.quality_var.get()
        embed_cover = bool(self.embed_cover_var.get())
        save_dir = self.save_directory
        ffmpeg_loc = self.ffmpeg_location

        try:
            os.makedirs(save_dir, exist_ok=True)
        except Exception as e:
            messagebox.showerror("خطأ في المجلد", f"تعذر إنشاء مجلد الحفظ:\n{e}")
            return

        self.cancel_event.clear()
        self.is_downloading = True
        self._progress_state = "working"
        self.download_btn.configure(state="disabled", text="⏳ جاري المعالجة والتحميل...")
        self.cancel_btn.configure(state="normal", text="⏹ إلغاء")
        self.play_file_btn.configure(state="disabled")
        self.progress_bar.configure(progress_color=self.palette["accent"])
        self.progress_bar.set(0)
        self.video_title_lbl.configure(text="")
        self.status_lbl.configure(text="جاري الاتصال بيوتيوب واستخراج معلومات الفيديو...", text_color=self.palette["accent"])
        self.progress_detail_lbl.configure(text="يرجى الانتظار بضع ثوانٍ...", text_color=self.palette["text_muted"])

        thread = threading.Thread(
            target=self.download_worker,
            args=(url, quality, embed_cover, save_dir, ffmpeg_loc),
            daemon=True,
        )
        thread.start()

    def download_worker(self, url, quality, embed_cover, save_dir, ffmpeg_loc):
        out_template = os.path.join(save_dir, "%(title).180s.%(ext)s")

        postprocessors = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": quality,
            },
            {
                "key": "FFmpegMetadata",
                "add_metadata": True,
            },
        ]

        if embed_cover:
            postprocessors.insert(1, {
                "key": "FFmpegThumbnailsConvertor",
                "format": "jpg",
            })
            postprocessors.insert(2, {
                "key": "EmbedThumbnail",
            })

        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": out_template,
            "windowsfilenames": True,
            "postprocessors": postprocessors,
            "progress_hooks": [self.progress_hook],
            "postprocessor_hooks": [self.postprocessor_hook],
            "quiet": True,
            "no_warnings": True,
            "writethumbnail": embed_cover,
            "noplaylist": True,
            "nocolor": True,
            "retries": 5,
            "fragment_retries": 5,
        }
        if ffmpeg_loc:
            ydl_opts["ffmpeg_location"] = ffmpeg_loc

        start_ts = os.path.getmtime(save_dir) if os.path.exists(save_dir) else 0
        final_file = None

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                if self.cancel_event.is_set():
                    raise DownloadCancelledError()

                info = ydl.extract_info(url, download=False)
                if self.cancel_event.is_set():
                    raise DownloadCancelledError()

                video_title = info.get("title", "ملف صوتي")
                duration = info.get("duration") or 0
                uploader = info.get("uploader") or ""
                dur_str = format_eta(duration) if duration else ""
                header_line = f"📌 {video_title}"
                meta_bits = [b for b in (uploader, dur_str) if b]
                if meta_bits:
                    header_line += f"  ({ ' • '.join(meta_bits) })"

                self._safe_after(self._set_title_label, header_line)

                ydl.download([url])

                if self.cancel_event.is_set():
                    raise DownloadCancelledError()

                expected_filename = ydl.prepare_filename(info)
                mp3_filename = os.path.splitext(expected_filename)[0] + ".mp3"

                if os.path.exists(mp3_filename):
                    final_file = mp3_filename
                else:
                    mp3_files = glob.glob(os.path.join(save_dir, "*.mp3"))
                    if mp3_files:
                        newest = max(mp3_files, key=os.path.getmtime)
                        if os.path.getmtime(newest) >= start_ts - 5:
                            final_file = newest

            self._safe_after(self.download_success, final_file)

        except DownloadCancelledError:
            terminate_active_subprocesses()
            self._safe_after(self.download_cancelled)
        except Exception as e:
            if self.cancel_event.is_set():
                terminate_active_subprocesses()
                self._safe_after(self.download_cancelled)
            else:
                self._safe_after(self.download_failed, str(e))

    def progress_hook(self, d):
        if self.cancel_event.is_set():
            raise DownloadCancelledError()

        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            speed = d.get("speed") or 0
            eta = d.get("eta")

            speed_str = ""
            if speed > 1024 * 1024:
                speed_str = f"{speed / (1024 * 1024):.1f} MB/s"
            elif speed > 1024:
                speed_str = f"{speed / 1024:.0f} KB/s"

            eta_str = format_eta(eta) if eta is not None else ""

            if total > 0:
                fraction = min(max(downloaded / total, 0.0), 1.0)
                percent = int(fraction * 100)
                parts = [f"{percent}%", f"{format_bytes(downloaded)} / {format_bytes(total)}"]
                if speed_str:
                    parts.append(f"⚡ {speed_str}")
                if eta_str:
                    parts.append(f"⏱ متبقي {eta_str}")
                detail = "  |  ".join(parts)
                self._safe_after(self.update_progress, fraction, "⬇ جاري تنزيل الملف الصوتي...", detail)
            else:
                parts = [f"تم تحميل {format_bytes(downloaded)}"]
                if speed_str:
                    parts.append(f"⚡ {speed_str}")
                self._safe_after(self.update_progress, 0.45, "⬇ جاري التحميل...", "  |  ".join(parts))

        elif status == "finished":
            self._safe_after(
                self.update_progress,
                0.96,
                "⚙ جاري استخراج الصوت وتحويله إلى MP3 بواسطة FFmpeg...",
                "اكتمل التنزيل — جاري التحويل ودمج الغلاف والبيانات...",
            )

    def postprocessor_hook(self, d):
        if self.cancel_event.is_set():
            raise DownloadCancelledError()
        pp = d.get("postprocessor", "")
        status = d.get("status")
        if status == "started":
            if "ExtractAudio" in pp:
                msg = "⚙ جاري تحويل الصوت إلى MP3 بأعلى نقاء (FFmpeg)..."
            elif "Thumbnail" in pp:
                msg = "🖼 جاري تجهيز ودمج غلاف الألبوم داخل الملف..."
            elif "Metadata" in pp:
                msg = "🏷 جاري كتابة بيانات الفنان والعنوان (ID3 Tags)..."
            else:
                msg = "⚙ جاري المعالجة النهائية..."
            self._safe_after(self.update_progress, 0.98, msg, "لحظات قليلة ويكون الملف جاهزاً...")

    def _set_title_label(self, text):
        self.video_title_lbl.configure(text=text)

    def update_progress(self, fraction, status_text, detail_text):
        self._progress_state = "working"
        self.progress_bar.set(fraction)
        self.status_lbl.configure(text=status_text, text_color=self.palette["accent"])
        self.progress_detail_lbl.configure(text=detail_text, text_color=self.palette["text_muted"])

    def download_success(self, final_file):
        self.is_downloading = False
        self._progress_state = "success"
        self.last_downloaded_file = final_file
        self.progress_bar.configure(progress_color=self.palette["success"])
        self.progress_bar.set(1.0)
        self.status_lbl.configure(text="🎉 تم التحميل والتحويل إلى MP3 بنجاح!", text_color=self.palette["success"])

        if final_file and os.path.exists(final_file):
            sz = format_bytes(os.path.getsize(final_file))
            self.progress_detail_lbl.configure(
                text=f"✓ {os.path.basename(final_file)}  ({sz})",
                text_color=self.palette["success"],
            )
            self.play_file_btn.configure(state="normal")
        else:
            self.progress_detail_lbl.configure(
                text="الملف جاهز الآن في مجلد الحفظ",
                text_color=self.palette["success"],
            )
            self.play_file_btn.configure(state="disabled")

        self.download_btn.configure(state="normal", text="📥 بدء التحميل والتحويل إلى MP3")
        self.cancel_btn.configure(state="disabled", text="⏹ إلغاء")

    def download_cancelled(self):
        self.is_downloading = False
        self._progress_state = "cancelled"
        self.progress_bar.configure(progress_color=self.palette["warning"])
        self.progress_bar.set(0)
        self.status_lbl.configure(text="⏹ تم إلغاء التحميل.", text_color=self.palette["warning"])
        self.progress_detail_lbl.configure(text="يمكنك المحاولة مرة أخرى في أي وقت", text_color=self.palette["text_muted"])
        self.download_btn.configure(state="normal", text="📥 بدء التحميل والتحويل إلى MP3")
        self.cancel_btn.configure(state="disabled", text="⏹ إلغاء")

    def download_failed(self, error_message):
        self.is_downloading = False
        self._progress_state = "failed"
        self.progress_bar.configure(progress_color=self.palette["danger"])
        self.status_lbl.configure(text="❌ فشل التحميل — يمكنك تعديل الرابط أو إعادة المحاولة", text_color=self.palette["danger"])
        short_err = re.sub(r"\x1b\[[0-9;]*m", "", error_message).strip()
        self.progress_detail_lbl.configure(text=short_err[:120], text_color=self.palette["danger"])
        self.download_btn.configure(state="normal", text="🔄 إعادة المحاولة / بدء التحميل")
        self.cancel_btn.configure(state="disabled", text="⏹ إلغاء")
        messagebox.showerror("خطأ في التحميل", f"تعذر التحميل:\n{short_err[:320]}")

    def on_close(self):
        if self.is_downloading:
            if not messagebox.askyesno("تأكيد الإغلاق", "هناك تحميل جارٍ حالياً. هل تريد إلغاءه وإغلاق البرنامج؟"):
                return
            self.cancel_event.set()
            terminate_active_subprocesses()
        self._is_closing = True
        self.destroy()


if __name__ == "__main__":
    _enable_windows_dpi()
    app = YouTubeToMP3App()
    app.mainloop()
