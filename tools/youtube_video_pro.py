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

APP_NAME = "StreamVault"
APP_ACCENT = "#dc2626"
APP_ACCENT_HOVER = "#ef4444"
APP_ICON = os.path.join(_TOOLS_DIR, "icons", "streamvault.ico")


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
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("StreamVault.Studio.Desktop")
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

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "youtube_video_pro_config.json")
NO_WINDOW_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

_ACTIVE_PROCS_LOCK = threading.Lock()
_ACTIVE_PROCS = set()
_YTDLP_PATCHED = False

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _patch_ytdlp_popen():
    """Ensure yt-dlp subprocesses never flash CMD windows under pythonw.exe and can be terminated cleanly."""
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


def find_ffmpeg_exe():
    """Return full path to ffmpeg executable across PATH, WinGet Gyan.FFmpeg, and imageio_ffmpeg."""
    which_ff = shutil.which("ffmpeg")
    if which_ff and os.path.exists(which_ff):
        return which_ff

    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates = []
        if local_app:
            links_ff = os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffmpeg.exe")
            if os.path.exists(links_ff):
                return links_ff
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
                return path

    try:
        import imageio_ffmpeg
        ff_exe = imageio_ffmpeg.get_ffmpeg_exe()
        if ff_exe and os.path.exists(ff_exe):
            return ff_exe
    except Exception:
        pass

    return None


def load_config():
    user_videos = os.path.join(os.path.expanduser("~"), "Videos")
    user_downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    default_dir = user_videos if os.path.exists(user_videos) else user_downloads
    defaults = {
        "save_directory": default_dir,
        "resolution": "أعلى دقة (Best)",
        "video_bitrate": "أعلى بت ريت أصلي (Max Original)",
        "audio_bitrate": "320k",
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
        fd, tmp_path = tempfile.mkstemp(prefix=".yt_vid_cfg_", suffix=".tmp", dir=cfg_dir)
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


def parse_time_to_seconds(t_str):
    t_str = (t_str or "").strip().translate(ARABIC_DIGITS)
    if not t_str:
        return None
    try:
        parts = [int(p.strip()) for p in t_str.split(":")]
        if any(p < 0 for p in parts):
            return None
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        if len(parts) == 1:
            return parts[0]
    except Exception:
        return None
    return None


def format_bytes(num_bytes):
    if not num_bytes or num_bytes <= 0:
        return "0 MB"
    if num_bytes >= 1024 ** 3:
        return f"{num_bytes / (1024 ** 3):.2f} GB"
    if num_bytes >= 1024 ** 2:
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


RES_OPTIONS = ["أعلى دقة (Best)", "1080p (FHD)", "720p (HD)", "480p", "360p"]
VIDEO_BITRATE_OPTIONS = [
    "أعلى بت ريت أصلي (Max Original)",
    "8000 kbps (فائق النقاء)",
    "4000 kbps (جودة ممتازة)",
    "2000 kbps (حجم موفر)",
]
AUDIO_BITRATE_OPTIONS = ["320k", "256k", "192k", "128k"]


class YouTubeVideoProApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        _patch_ytdlp_popen()

        self.theme_mode = _get_saved_mode()
        self.palette = _get_palette(self.theme_mode)
        ctk.set_appearance_mode(self.palette["ctk_appearance"])

        self.title("StreamVault — محمل واستوديو الفيديو الاحترافي")
        self.geometry("800x800")
        self.minsize(600, 520)
        self.resizable(True, True)
        self.configure(fg_color=self.palette["bg"])

        if os.path.exists(APP_ICON):
            try:
                self.iconbitmap(APP_ICON)
            except Exception:
                pass

        self.cfg = load_config()
        self.save_directory = self.cfg["save_directory"]
        self.ffmpeg_exe = find_ffmpeg_exe()

        self.last_downloaded_file = None
        self.is_downloading = False
        self._is_closing = False
        self._progress_state = "idle"
        self.cancel_event = threading.Event()
        self._encode_proc = None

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
        card.pack(fill="x", pady=(0, 3))
        self._card_lips.append(lip)
        self._cards.append(card)
        return card

    def build_ui(self):
        p = self.palette

        # Header (Sticky Top)
        header_lip = ctk.CTkFrame(self, corner_radius=16, fg_color=p["border_lip"], border_width=0)
        header_lip.pack(fill="x", padx=18, pady=(14, 6))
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
        header_top.pack(fill="x", padx=16, pady=(12, 4))

        self.title_lbl = ctk.CTkLabel(
            header_top,
            text="🎬 StreamVault",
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

        ff_ok = self.ffmpeg_exe is not None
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
            self.header,
            text="تحميل الفيديوهات بأي دقة (4K/1080p/720p) وبأي Bitrate مع إمكانية قص مقطع زمني محدد",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=p["text_muted"],
            wraplength=700,
            justify="left",
        )
        self.sub_lbl.pack(anchor="w", padx=16, pady=(0, 12))
        self._muted_labels.append(self.sub_lbl)

        # Scrollable body so shrinking never clips controls
        self.body_scroll = ctk.CTkScrollableFrame(self, fg_color=p["bg"], corner_radius=0)
        self.body_scroll.pack(fill="both", expand=True, padx=2, pady=(0, 6))

        # URL Input
        url_frame = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        url_title = ctk.CTkLabel(
            url_frame,
            text="🔗 رابط فيديو يوتيوب (URL):",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=p["text"],
        )
        url_title.pack(anchor="w", padx=16, pady=(10, 6))
        self._title_labels.append(url_title)

        input_row = ctk.CTkFrame(url_frame, fg_color="transparent")
        input_row.pack(fill="x", padx=16, pady=(0, 12))

        self.url_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="https://www.youtube.com/watch?v=...",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            height=40,
            corner_radius=10,
            border_width=2,
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            text_color=p["text"],
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.url_entry.bind("<Return>", lambda _e: self.start_download())
        self._entries.append(self.url_entry)

        self.paste_btn = ctk.CTkButton(
            input_row,
            text="📋 لصق",
            width=92,
            height=40,
            command=self.paste_url,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_width=2,
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            corner_radius=10,
        )
        self.paste_btn.pack(side="left", padx=(0, 6))

        self.clear_btn = ctk.CTkButton(
            input_row,
            text="✖ مسح",
            width=74,
            height=40,
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_width=2,
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            command=self.clear_url,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            corner_radius=10,
        )
        self.clear_btn.pack(side="left")
        self._secondary_btns.append(self.clear_btn)

        # Quality & Bitrate Settings Frame
        opts_frame = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        res_row = ctk.CTkFrame(opts_frame, fg_color="transparent")
        res_row.pack(fill="x", padx=16, pady=(12, 8))

        res_lbl = ctk.CTkLabel(
            res_row,
            text="📺 دقة الفيديو:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["text"],
        )
        res_lbl.pack(side="left", padx=(0, 14))
        self._title_labels.append(res_lbl)

        self.res_menu = ctk.CTkSegmentedButton(
            res_row,
            values=RES_OPTIONS,
            command=lambda _v: self._persist_config(),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            selected_color=p["accent"],
            selected_hover_color=p["accent_hover"],
            unselected_color=p["btn_bg"],
            unselected_hover_color=p["btn_hover"],
            fg_color=p["surface_sunk"],
            text_color=p["text"],
            corner_radius=10,
        )
        saved_res = self.cfg.get("resolution", RES_OPTIONS[0])
        self.res_menu.set(saved_res if saved_res in RES_OPTIONS else RES_OPTIONS[0])
        self.res_menu.pack(side="left", fill="x", expand=True)

        # Bitrate Selector Row
        bit_row = ctk.CTkFrame(opts_frame, fg_color="transparent")
        bit_row.pack(fill="x", padx=16, pady=(4, 12))

        bit_lbl = ctk.CTkLabel(
            bit_row,
            text="⚡ معدل البت (Bitrate):",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["text"],
        )
        bit_lbl.pack(side="left", padx=(0, 10))
        self._title_labels.append(bit_lbl)

        self.video_bitrate = ctk.CTkComboBox(
            bit_row,
            values=VIDEO_BITRATE_OPTIONS,
            width=230,
            state="readonly",
            command=lambda _v: self._persist_config(),
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            border_width=2,
            text_color=p["text"],
            dropdown_fg_color=p["surface"],
            dropdown_text_color=p["text"],
            dropdown_hover_color=p["btn_hover"],
            button_color=p["accent"],
            button_hover_color=p["accent_hover"],
            corner_radius=10,
        )
        saved_vbr = self.cfg.get("video_bitrate", VIDEO_BITRATE_OPTIONS[0])
        self.video_bitrate.set(saved_vbr if saved_vbr in VIDEO_BITRATE_OPTIONS else VIDEO_BITRATE_OPTIONS[0])
        self.video_bitrate.pack(side="left", fill="x", expand=True, padx=(0, 12))

        audio_bit_lbl = ctk.CTkLabel(
            bit_row,
            text="🎧 صوت:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["text"],
        )
        audio_bit_lbl.pack(side="left", padx=(0, 6))
        self._title_labels.append(audio_bit_lbl)

        self.audio_bitrate = ctk.CTkComboBox(
            bit_row,
            values=AUDIO_BITRATE_OPTIONS,
            width=92,
            state="readonly",
            command=lambda _v: self._persist_config(),
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            border_width=2,
            text_color=p["text"],
            dropdown_fg_color=p["surface"],
            dropdown_text_color=p["text"],
            dropdown_hover_color=p["btn_hover"],
            button_color=p["accent"],
            button_hover_color=p["accent_hover"],
            corner_radius=10,
        )
        saved_abr = self.cfg.get("audio_bitrate", AUDIO_BITRATE_OPTIONS[0])
        self.audio_bitrate.set(saved_abr if saved_abr in AUDIO_BITRATE_OPTIONS else AUDIO_BITRATE_OPTIONS[0])
        self.audio_bitrate.pack(side="left")

        # Time Trimming Frame
        trim_frame = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        self.trim_var = ctk.BooleanVar(value=False)
        self.trim_cb = ctk.CTkCheckBox(
            trim_frame,
            text="✂ قص مقطع زمني محدد من الفيديو (تحديد طول البداية والنهاية):",
            variable=self.trim_var,
            command=self.toggle_trim_inputs,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["accent"],
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["btn_border"],
        )
        self.trim_cb.pack(anchor="w", padx=16, pady=(10, 6))

        self.trim_inputs_frame = ctk.CTkFrame(trim_frame, fg_color="transparent")
        self.trim_inputs_frame.pack(fill="x", padx=16, pady=(0, 12))

        start_lbl = ctk.CTkLabel(
            self.trim_inputs_frame,
            text="من (البداية):",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["text_muted"],
        )
        start_lbl.pack(side="left", padx=(0, 6))
        self._muted_labels.append(start_lbl)

        self.start_entry = ctk.CTkEntry(
            self.trim_inputs_frame,
            placeholder_text="00:00:00",
            width=110,
            corner_radius=10,
            border_width=2,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            text_color=p["text"],
        )
        self.start_entry.insert(0, "00:00:00")
        self.start_entry.pack(side="left", padx=(0, 14))

        end_lbl = ctk.CTkLabel(
            self.trim_inputs_frame,
            text="إلى (النهاية):",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["text_muted"],
        )
        end_lbl.pack(side="left", padx=(0, 6))
        self._muted_labels.append(end_lbl)

        self.end_entry = ctk.CTkEntry(
            self.trim_inputs_frame,
            placeholder_text="00:02:30",
            width=110,
            corner_radius=10,
            border_width=2,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=p["entry_bg"],
            border_color=p["entry_border"],
            text_color=p["text"],
        )
        self.end_entry.pack(side="left", padx=(0, 12))

        format_hint = ctk.CTkLabel(
            self.trim_inputs_frame,
            text="(مثال: 01:30 — اترك النهاية فارغة لآخر الفيديو)",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=p["text_muted"],
        )
        format_hint.pack(side="left")
        self._muted_labels.append(format_hint)
        self.toggle_trim_inputs()

        # Save Directory Row
        dir_frame = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        dir_lbl = ctk.CTkLabel(
            dir_frame,
            text="📁 مجلد الحفظ:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["text"],
        )
        dir_lbl.pack(anchor="w", padx=16, pady=(10, 4))
        self._title_labels.append(dir_lbl)

        dir_row = ctk.CTkFrame(dir_frame, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(0, 12))

        self.dir_display = ctk.CTkEntry(
            dir_row,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            height=36,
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
            width=126,
            height=36,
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

        # Status & Progress Frame
        status_box = self._make_3d_card(self.body_scroll, padx=16, pady=6)

        self.title_display = ctk.CTkLabel(
            status_box,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=p["accent"],
            wraplength=690,
        )
        self.title_display.pack(pady=(10, 2), padx=16)

        self.status_lbl = ctk.CTkLabel(
            status_box,
            text="جاهز للتحميل",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color=p["text_muted"],
        )
        self.status_lbl.pack(pady=(0, 6), padx=16)

        self.progress_bar = ctk.CTkProgressBar(
            status_box,
            height=14,
            corner_radius=7,
            fg_color=p["surface_sunk"],
            progress_color=p["accent"],
        )
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=20, pady=(0, 6))

        self.progress_detail = ctk.CTkLabel(
            status_box,
            text="0%",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=p["text_muted"],
        )
        self.progress_detail.pack(pady=(0, 10))

        # Action Buttons
        act_frame = ctk.CTkFrame(self.body_scroll, fg_color="transparent")
        act_frame.pack(fill="x", padx=16, pady=(6, 16))

        primary_row = ctk.CTkFrame(act_frame, fg_color="transparent")
        primary_row.pack(fill="x", pady=(0, 8))

        self.download_btn = ctk.CTkButton(
            primary_row,
            text="📥 بدء تحميل الفيديو بالخيارات المحددة",
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            height=50,
            corner_radius=12,
            border_width=2,
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["accent_hover"],
            text_color=p["accent_text"],
            command=self.start_download,
        )
        self.download_btn.pack(side="left", fill="x", expand=True)

        self.cancel_btn = ctk.CTkButton(
            primary_row,
            text="⏹ إلغاء",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            width=112,
            height=50,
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

        sec_row = ctk.CTkFrame(act_frame, fg_color="transparent")
        sec_row.pack(fill="x")

        self.open_folder_btn = ctk.CTkButton(
            sec_row,
            text="📂 فتح مجلد الفيديو",
            height=38,
            corner_radius=10,
            border_width=2,
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            command=self.open_folder,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.open_folder_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._secondary_btns.append(self.open_folder_btn)

        self.play_btn = ctk.CTkButton(
            sec_row,
            text="▶ تشغيل الفيديو الآن",
            state="disabled",
            height=38,
            corner_radius=10,
            border_width=2,
            fg_color=p["btn_bg"],
            hover_color=p["btn_hover"],
            border_color=p["btn_border"],
            text_color=p["btn_text"],
            command=self.play_video,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.play_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self._secondary_btns.append(self.play_btn)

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

        self.header.configure(fg_color=p["surface"], border_color=p["accent"])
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

        ff_ok = self.ffmpeg_exe is not None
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
        self.start_entry.configure(fg_color=p["entry_bg"], border_color=p["entry_border"])
        self.end_entry.configure(fg_color=p["entry_bg"], border_color=p["entry_border"])
        self.toggle_trim_inputs()

        for cb in (self.video_bitrate, self.audio_bitrate):
            cb.configure(
                fg_color=p["entry_bg"],
                border_color=p["entry_border"],
                text_color=p["text"],
                dropdown_fg_color=p["surface"],
                dropdown_text_color=p["text"],
                dropdown_hover_color=p["btn_hover"],
                button_color=p["accent"],
                button_hover_color=p["accent_hover"],
            )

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

        self.res_menu.configure(
            selected_color=p["accent"],
            selected_hover_color=p["accent_hover"],
            unselected_color=p["btn_bg"],
            unselected_hover_color=p["btn_hover"],
            fg_color=p["surface_sunk"],
            text_color=p["text"],
        )
        self.trim_cb.configure(
            text_color=p["accent"],
            fg_color=p["accent"],
            hover_color=p["accent_hover"],
            border_color=p["btn_border"],
        )
        self.title_display.configure(text_color=p["accent"])
        self.progress_bar.configure(fg_color=p["surface_sunk"])
        if self._progress_state == "idle":
            self.progress_bar.configure(progress_color=p["accent"])
            self.status_lbl.configure(text_color=p["text_muted"])
            self.progress_detail.configure(text_color=p["text_muted"])
        elif self._progress_state == "working":
            self.progress_bar.configure(progress_color=p["accent"])
            self.status_lbl.configure(text_color=p["accent"])
            self.progress_detail.configure(text_color=p["text_muted"])
        elif self._progress_state == "success":
            self.progress_bar.configure(progress_color=p["success"])
            self.status_lbl.configure(text_color=p["success"])
            self.progress_detail.configure(text_color=p["success"])
        elif self._progress_state == "cancelled":
            self.progress_bar.configure(progress_color=p["warning"])
            self.status_lbl.configure(text_color=p["warning"])
            self.progress_detail.configure(text_color=p["text_muted"])
        elif self._progress_state == "failed":
            self.progress_bar.configure(progress_color=p["danger"])
            self.status_lbl.configure(text_color=p["danger"])
            self.progress_detail.configure(text_color=p["danger"])

    def _persist_config(self):
        self.cfg["save_directory"] = self.save_directory
        self.cfg["resolution"] = self.res_menu.get()
        self.cfg["video_bitrate"] = self.video_bitrate.get()
        self.cfg["audio_bitrate"] = self.audio_bitrate.get()
        save_config(self.cfg)

    def toggle_trim_inputs(self):
        enabled = bool(self.trim_var.get())
        state = "normal" if enabled else "disabled"
        text_color = self.palette["text"] if enabled else self.palette["text_muted"]
        self.start_entry.configure(state=state, text_color=text_color)
        self.end_entry.configure(state=state, text_color=text_color)

    def paste_url(self):
        try:
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, self.clipboard_get().strip())
        except Exception:
            pass

    def clear_url(self):
        if self.is_downloading:
            return
        self._progress_state = "idle"
        self.url_entry.delete(0, "end")
        self.title_display.configure(text="")
        self.status_lbl.configure(text="جاهز للتحميل", text_color=self.palette["text_muted"])
        self.progress_bar.configure(progress_color=self.palette["accent"])
        self.progress_bar.set(0)
        self.progress_detail.configure(text="0%", text_color=self.palette["text_muted"])

    def choose_directory(self):
        d = filedialog.askdirectory(initialdir=self.save_directory, title="اختر مجلد الحفظ")
        if d:
            self.save_directory = d
            self.dir_display.configure(state="normal")
            self.dir_display.delete(0, "end")
            self.dir_display.insert(0, self.save_directory)
            self.dir_display.configure(state="readonly")
            self._persist_config()

    def open_folder(self):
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

    def play_video(self):
        if self.last_downloaded_file and os.path.exists(self.last_downloaded_file):
            try:
                if sys.platform == "win32":
                    os.startfile(self.last_downloaded_file)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", self.last_downloaded_file])
                else:
                    subprocess.Popen(["xdg-open", self.last_downloaded_file])
            except Exception as e:
                messagebox.showerror("خطأ", f"تعذر تشغيل الفيديو:\n{e}")
        else:
            messagebox.showinfo("تنبيه", "الملف غير موجود أو لم ينتهِ التحميل بعد.")

    def _terminate_encode_proc(self):
        proc = self._encode_proc
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except Exception:
                        proc.kill()
            except Exception:
                pass

    def cancel_download(self):
        if not self.is_downloading:
            return
        self.cancel_event.set()
        self._progress_state = "cancelled"
        self.cancel_btn.configure(state="disabled", text="جاري الإلغاء...")
        self.status_lbl.configure(text="⏹ جاري إلغاء التحميل وإيقاف العمليات...", text_color=self.palette["warning"])

        def _kill_all():
            self._terminate_encode_proc()
            terminate_active_subprocesses()

        threading.Thread(target=_kill_all, daemon=True).start()

    def start_download(self):
        if self.is_downloading:
            return

        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("تنبيه", "يرجى إدخال رابط الفيديو أولاً!")
            return
        if not re.match(r"^https?://", url, re.IGNORECASE):
            messagebox.showwarning("رابط غير صالح", "يرجى إدخال رابط يبدأ بـ https:// أو http://")
            return

        # Re-check ffmpeg
        if not self.ffmpeg_exe:
            self.ffmpeg_exe = find_ffmpeg_exe()

        # Snapshot UI options on MAIN thread (thread-safe!)
        res_choice = self.res_menu.get()
        vbr_choice = self.video_bitrate.get()
        abr_choice = self.audio_bitrate.get()
        trim_enabled = bool(self.trim_var.get())
        start_raw = self.start_entry.get().strip()
        end_raw = self.end_entry.get().strip()
        save_dir = self.save_directory
        ffmpeg_exe = self.ffmpeg_exe

        # Validate trim inputs before starting
        trim_range = None
        if trim_enabled:
            start_sec = parse_time_to_seconds(start_raw) if start_raw else 0
            if start_sec is None:
                messagebox.showwarning("وقت غير صالح", "صيغة وقت البداية غير صحيحة.\nاستخدم مثل: 00:01:30 أو 01:30 أو 90")
                return
            if end_raw:
                end_sec = parse_time_to_seconds(end_raw)
                if end_sec is None:
                    messagebox.showwarning("وقت غير صالح", "صيغة وقت النهاية غير صحيحة.\nاستخدم مثل: 00:02:30 أو 02:30")
                    return
                if end_sec <= start_sec:
                    messagebox.showwarning("نطاق زمني غير صالح", "وقت النهاية يجب أن يكون أكبر من وقت البداية!")
                    return
                trim_range = (start_sec, end_sec)
            else:
                trim_range = (start_sec, float("inf"))

        # Extract target video bitrate if custom
        target_vbr_kbps = None
        if "Max Original" not in vbr_choice:
            m = re.search(r"(\d+)\s*kbps", vbr_choice, re.IGNORECASE)
            if m:
                target_vbr_kbps = int(m.group(1))

        if (target_vbr_kbps or trim_enabled or not ffmpeg_exe) and not ffmpeg_exe:
            messagebox.showerror(
                "FFmpeg غير موجود",
                "لم يتم العثور على أداة FFmpeg اللازمة لدمج/معالجة الفيديو.\nيرجى التأكد من تثبيت FFmpeg (Gyan.FFmpeg) ثم المحاولة مجدداً.",
            )
            return

        try:
            os.makedirs(save_dir, exist_ok=True)
        except Exception as e:
            messagebox.showerror("خطأ في المجلد", f"تعذر إنشاء مجلد الحفظ:\n{e}")
            return

        self.cancel_event.clear()
        self.is_downloading = True
        self._progress_state = "working"
        self.download_btn.configure(state="disabled", text="⏳ جاري التحميل والمعالجة...")
        self.cancel_btn.configure(state="normal", text="⏹ إلغاء")
        self.play_btn.configure(state="disabled")
        self.progress_bar.configure(progress_color=self.palette["accent"])
        self.progress_bar.set(0)
        self.title_display.configure(text="")
        self.status_lbl.configure(text="جاري الاتصال بيوتيوب واستخراج معلومات الدقة...", text_color=self.palette["accent"])
        self.progress_detail.configure(text="يرجى الانتظار بضع ثوانٍ...", text_color=self.palette["text_muted"])

        thread = threading.Thread(
            target=self.download_worker,
            args=(url, res_choice, target_vbr_kbps, abr_choice, trim_range, save_dir, ffmpeg_exe),
            daemon=True,
        )
        thread.start()

    def _reencode_with_bitrate(self, src_path, vbr_kbps, abr_str, duration_sec, ffmpeg_exe):
        """Apply custom video/audio bitrate cleanly via FFmpeg with live progress & cancel support."""
        base, _ = os.path.splitext(src_path)
        tmp_out = f"{base}.__reencode_tmp__.mp4"
        maxrate = f"{vbr_kbps}k"
        bufsize = f"{vbr_kbps * 2}k"

        cmd = [
            ffmpeg_exe, "-y",
            "-i", src_path,
            "-c:v", "libx264",
            "-preset", "fast",
            "-b:v", maxrate,
            "-maxrate", maxrate,
            "-bufsize", bufsize,
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", abr_str,
            "-movflags", "+faststart",
            "-progress", "pipe:1",
            "-nostats",
            tmp_out,
        ]

        self._safe_after(
            self.update_prog,
            0.0,
            f"🎛 جاري ضبط معدل البت ({vbr_kbps} kbps / صوت {abr_str}) بواسطة FFmpeg...",
            "جاري إعادة الترميز...",
        )

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW_FLAGS,
        )
        self._encode_proc = proc
        try:
            speed_txt = ""
            if proc.stdout:
                for raw_line in proc.stdout:
                    if self.cancel_event.is_set():
                        self._terminate_encode_proc()
                        raise DownloadCancelledError()
                    line = raw_line.strip()
                    if line.startswith("speed="):
                        speed_txt = line.split("=", 1)[1].strip()
                    elif line.startswith("out_time_us="):
                        val = line.split("=", 1)[1].strip()
                        if val.isdigit() and duration_sec and duration_sec > 0:
                            cur_s = int(val) / 1_000_000.0
                            frac = min(max(cur_s / duration_sec, 0.0), 0.99)
                            pct = int(frac * 100)
                            det = f"الترميز: {pct}%"
                            if speed_txt and speed_txt != "N/A":
                                det += f"  |  السرعة: {speed_txt}"
                            self._safe_after(
                                self.update_prog,
                                frac,
                                f"🎛 جاري ضبط معدل البت ({vbr_kbps} kbps / صوت {abr_str})...",
                                det,
                            )
            rc = proc.wait()
            if self.cancel_event.is_set():
                raise DownloadCancelledError()
            if rc != 0 or not os.path.exists(tmp_out) or os.path.getsize(tmp_out) == 0:
                raise RuntimeError("فشلت عملية إعادة الترميز بـ FFmpeg لضبط معدل البت.")
            os.replace(tmp_out, src_path)
        finally:
            self._encode_proc = None
            if os.path.exists(tmp_out):
                try:
                    os.remove(tmp_out)
                except OSError:
                    pass

    def download_worker(self, url, res_choice, target_vbr_kbps, abr_choice, trim_range, save_dir, ffmpeg_exe):
        format_filter = "bestvideo+bestaudio/best"
        if "1080p" in res_choice:
            format_filter = "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
        elif "720p" in res_choice:
            format_filter = "bestvideo[height<=720]+bestaudio/best[height<=720]"
        elif "480p" in res_choice:
            format_filter = "bestvideo[height<=480]+bestaudio/best[height<=480]"
        elif "360p" in res_choice:
            format_filter = "bestvideo[height<=360]+bestaudio/best[height<=360]"

        suffix = ""
        if trim_range:
            s_sec, e_sec = trim_range
            e_tag = str(int(e_sec)) if e_sec != float("inf") else "end"
            suffix = f"_trim_{int(s_sec)}-{e_tag}"

        out_template = os.path.join(save_dir, f"%(title).170s{suffix}.%(ext)s")

        ydl_opts = {
            "format": format_filter,
            "outtmpl": out_template,
            "windowsfilenames": True,
            "merge_output_format": "mp4",
            "progress_hooks": [self.progress_hook],
            "postprocessor_hooks": [self.postprocessor_hook],
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "nocolor": True,
            "retries": 5,
            "fragment_retries": 5,
        }
        if ffmpeg_exe:
            ydl_opts["ffmpeg_location"] = os.path.dirname(ffmpeg_exe) if os.path.basename(ffmpeg_exe).lower() == "ffmpeg.exe" else ffmpeg_exe

        if trim_range:
            s_sec, e_sec = trim_range
            ydl_opts["download_ranges"] = yt_dlp.utils.download_range_func(None, [(s_sec, e_sec)])
            ydl_opts["force_keyframes_at_cuts"] = True

        start_ts = os.path.getmtime(save_dir) if os.path.exists(save_dir) else 0
        final_file = None

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                if self.cancel_event.is_set():
                    raise DownloadCancelledError()

                info = ydl.extract_info(url, download=False)
                if self.cancel_event.is_set():
                    raise DownloadCancelledError()

                title = info.get("title", "فيديو يوتيوب")
                dur = info.get("duration") or 0
                dur_str = format_eta(dur) if dur else ""
                trim_tag = ""
                if trim_range:
                    s_sec, e_sec = trim_range
                    e_lbl = format_eta(e_sec) if e_sec != float("inf") else "النهاية"
                    trim_tag = f"  [✂ {format_eta(s_sec)} → {e_lbl}]"
                label_txt = f"🎬 {title}" + (f" ({dur_str})" if dur_str else "") + trim_tag
                self._safe_after(self._set_title, label_txt)

                ydl.download([url])
                if self.cancel_event.is_set():
                    raise DownloadCancelledError()

                expected = ydl.prepare_filename(info)
                mp4_file = os.path.splitext(expected)[0] + ".mp4"
                if os.path.exists(mp4_file):
                    final_file = mp4_file
                elif os.path.exists(expected):
                    final_file = expected
                else:
                    files = glob.glob(os.path.join(save_dir, "*.mp4"))
                    if files:
                        newest = max(files, key=os.path.getmtime)
                        if os.path.getmtime(newest) >= start_ts - 5:
                            final_file = newest

            # Apply custom video/audio bitrate if user selected a specific bitrate target
            if target_vbr_kbps and final_file and os.path.exists(final_file) and ffmpeg_exe:
                eff_dur = dur
                if trim_range:
                    s_sec, e_sec = trim_range
                    eff_dur = (e_sec - s_sec) if e_sec != float("inf") else max(1, dur - s_sec)
                self._reencode_with_bitrate(final_file, target_vbr_kbps, abr_choice, eff_dur, ffmpeg_exe)

            self._safe_after(self.on_success, final_file)

        except DownloadCancelledError:
            self._terminate_encode_proc()
            terminate_active_subprocesses()
            self._safe_after(self.on_cancelled)
        except Exception as e:
            if self.cancel_event.is_set():
                self._terminate_encode_proc()
                terminate_active_subprocesses()
                self._safe_after(self.on_cancelled)
            else:
                self._safe_after(self.on_failed, str(e))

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
                frac = min(max(downloaded / total, 0.0), 1.0)
                pct = int(frac * 100)
                parts = [f"{pct}%", f"{format_bytes(downloaded)} / {format_bytes(total)}"]
                if speed_str:
                    parts.append(f"⚡ {speed_str}")
                if eta_str:
                    parts.append(f"⏱ متبقي {eta_str}")
                self._safe_after(self.update_prog, frac, "⬇ جاري تحميل بيانات الفيديو والصوت...", "  |  ".join(parts))
            else:
                parts = [f"تم تحميل {format_bytes(downloaded)}"]
                if speed_str:
                    parts.append(f"⚡ {speed_str}")
                self._safe_after(self.update_prog, 0.5, "⬇ جاري استلام البيانات...", "  |  ".join(parts))

        elif status == "finished":
            self._safe_after(
                self.update_prog,
                0.96,
                "⚙ جاري دمج الفيديو والصوت بواسطة FFmpeg...",
                "لحظات قليلة وينتهي الدمج...",
            )

    def postprocessor_hook(self, d):
        if self.cancel_event.is_set():
            raise DownloadCancelledError()
        if d.get("status") == "started":
            self._safe_after(
                self.update_prog,
                0.98,
                "⚙ جاري دمج وتحسين حاوية MP4 (FFmpeg)...",
                "يرجى الانتظار...",
            )

    def _set_title(self, text):
        self.title_display.configure(text=text)

    def update_prog(self, frac, status, detail):
        self._progress_state = "working"
        self.progress_bar.set(frac)
        self.status_lbl.configure(text=status, text_color=self.palette["accent"])
        self.progress_detail.configure(text=detail, text_color=self.palette["text_muted"])

    def on_success(self, final_file):
        self.is_downloading = False
        self._progress_state = "success"
        self.last_downloaded_file = final_file
        self.progress_bar.configure(progress_color=self.palette["success"])
        self.progress_bar.set(1.0)
        self.status_lbl.configure(text="🎉 تم تحميل ومعالجة الفيديو بنجاح!", text_color=self.palette["success"])

        if final_file and os.path.exists(final_file):
            sz = format_bytes(os.path.getsize(final_file))
            self.progress_detail.configure(
                text=f"✓ {os.path.basename(final_file)}  ({sz})",
                text_color=self.palette["success"],
            )
            self.play_btn.configure(state="normal")
        else:
            self.progress_detail.configure(text="الفيديو جاهز الآن بالدقة المطلوبة", text_color=self.palette["success"])
            self.play_btn.configure(state="disabled")

        self.download_btn.configure(state="normal", text="📥 بدء تحميل الفيديو بالخيارات المحددة")
        self.cancel_btn.configure(state="disabled", text="⏹ إلغاء")

    def on_cancelled(self):
        self.is_downloading = False
        self._progress_state = "cancelled"
        self.progress_bar.configure(progress_color=self.palette["warning"])
        self.progress_bar.set(0)
        self.status_lbl.configure(text="⏹ تم إلغاء التحميل.", text_color=self.palette["warning"])
        self.progress_detail.configure(text="يمكنك تعديل الخيارات والمحاولة مجدداً", text_color=self.palette["text_muted"])
        self.download_btn.configure(state="normal", text="📥 بدء تحميل الفيديو بالخيارات المحددة")
        self.cancel_btn.configure(state="disabled", text="⏹ إلغاء")

    def on_failed(self, err):
        self.is_downloading = False
        self._progress_state = "failed"
        self.progress_bar.configure(progress_color=self.palette["danger"])
        self.status_lbl.configure(text="❌ فشل التحميل — يمكنك تعديل الرابط أو إعادة المحاولة", text_color=self.palette["danger"])
        short_err = re.sub(r"\x1b\[[0-9;]*m", "", err).strip()
        self.progress_detail.configure(text=short_err[:120], text_color=self.palette["danger"])
        self.download_btn.configure(state="normal", text="🔄 إعادة المحاولة / بدء التحميل")
        self.cancel_btn.configure(state="disabled", text="⏹ إلغاء")
        messagebox.showerror("خطأ", f"تعذر تحميل الفيديو:\n{short_err[:320]}")

    def on_close(self):
        if self.is_downloading:
            if not messagebox.askyesno("تأكيد الإغلاق", "هناك تحميل أو معالجة جارية. هل تريد الإلغاء والإغلاق؟"):
                return
            self.cancel_event.set()
            self._terminate_encode_proc()
            terminate_active_subprocesses()
        self._is_closing = True
        self.destroy()


if __name__ == "__main__":
    _enable_windows_dpi()
    app = YouTubeVideoProApp()
    app.mainloop()
