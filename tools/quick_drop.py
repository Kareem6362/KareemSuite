"""
AirBridge — نقل الملفات المحلي فائق السرعة (PC <-> Mobile)
يعمل بين الكمبيوتر (سلك Ethernet) والموبايل (Wi-Fi) عبر نفس الراوتر المنزلي
بدون استهلاك باقة الإنترنت (0 MB) وبسرعة الشبكة المحلية الكاملة (100 - 1000 Mbps).
"""

import sys
import os
import io
import re
import html
import shutil
import socket
import ctypes
import threading
import urllib.parse
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QBoxLayout, QLabel, QPushButton, QFrame, QFileDialog, QListWidget,
    QListWidgetItem, QMessageBox, QScrollArea, QSystemTrayIcon
)
from PyQt6.QtCore import Qt, pyqtSignal, QObject
from PyQt6.QtGui import QPixmap, QImage, QIcon
import qrcode

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import ui_theme

APP_BRAND = "AirBridge"
APP_ACCENT = "#0ea5e9"
APP_HOVER = "#38bdf8"
APP_LIP = "#075985"
ICON_PATH = TOOLS_DIR / "icons" / "airbridge.ico"

UPLOAD_DIR = Path.home() / "Downloads" / "QuickDrop"
SHARED_DIR = UPLOAD_DIR / "SharedFromPC"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
SHARED_DIR.mkdir(parents=True, exist_ok=True)

_INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(raw_name: str) -> str:
    """تنظيف اسم الملف من أي رموز غير صالحة أو محاولات اختراق مسار (Path Traversal)"""
    name = os.path.basename(raw_name.replace("\\", "/")).strip()
    name = _INVALID_FILENAME_RE.sub("_", name).strip(". ")
    if not name or name in (".", ".."):
        return ""
    return name


def unique_dest_path(directory: Path, filename: str) -> Path:
    """تجنب استبدال الملفات المتطابقة في الاسم تلقائياً بإضافة رقم تسلسلي"""
    candidate = directory / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    idx = 1
    while True:
        alt = directory / f"{stem} ({idx}){suffix}"
        if not alt.exists():
            return alt
        idx += 1


def get_local_ip() -> str:
    """الحصول على عنوان الآي بي المحلي للكمبيوتر على الشبكة الداخلية"""
    for target in (("192.168.1.1", 80), ("10.0.0.1", 80), ("8.8.8.8", 80)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(0.5)
                s.connect(target)
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except Exception:
            continue
    try:
        return socket.gethostbyname(socket.gethostname())
    except Exception:
        return "127.0.0.1"


class BufferedByteStream:
    """قارئ متدفق مع دعم إعادة البيانات الزائدة للمخزن المؤقت لضمان نجاح رفع عدة ملفات دفعة واحدة"""

    def __init__(self, rfile, total_bytes: int):
        self.rfile = rfile
        self.remaining = total_bytes
        self.buf = b""

    def pushback(self, data: bytes):
        if data:
            self.buf = data + self.buf

    def read_chunk(self, max_size: int = 65536) -> bytes:
        if self.buf:
            out = self.buf[:max_size]
            self.buf = self.buf[max_size:]
            return out
        if self.remaining <= 0:
            return b""
        to_read = min(max_size, self.remaining)
        data = self.rfile.read(to_read)
        if not data:
            self.remaining = 0
            return b""
        self.remaining -= len(data)
        return data

    def readline(self, max_len: int = 65536) -> bytes:
        while True:
            nl = self.buf.find(b"\n")
            if nl != -1:
                line = self.buf[: nl + 1]
                self.buf = self.buf[nl + 1 :]
                return line
            if len(self.buf) >= max_len or self.remaining <= 0:
                line = self.buf
                self.buf = b""
                return line
            chunk = self.rfile.read(min(4096, self.remaining))
            if not chunk:
                self.remaining = 0
                line = self.buf
                self.buf = b""
                return line
            self.remaining -= len(chunk)
            self.buf += chunk


class ServerSignals(QObject):
    file_received = pyqtSignal(str, float)  # filename, size_mb
    file_downloaded = pyqtSignal(str)
    copy_finished = pyqtSignal(int, str)    # count, error_msg


signals = ServerSignals()


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class QuickDropHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        return

    def _safe_write(self, data: bytes) -> bool:
        try:
            self.wfile.write(data)
            return True
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return False

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)

        if path.startswith("/download/"):
            raw_fname = path[len("/download/"):]
            safe_name = sanitize_filename(raw_fname)
            if not safe_name:
                self.send_error(400, "Invalid Filename")
                return

            shared_root = SHARED_DIR.resolve()
            fpath = (shared_root / safe_name).resolve()
            # منع أي اختراق للمسارات (Path Traversal Guard)
            if fpath.parent != shared_root or not fpath.is_file():
                self.send_error(404, "File Not Found")
                return

            signals.file_downloaded.emit(safe_name)
            ascii_fallback = safe_name.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "download.bin"
            utf8_quoted = urllib.parse.quote(safe_name)

            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_quoted}',
            )
            self.send_header("Content-Length", str(fpath.stat().st_size))
            self.send_header("Connection", "close")
            self.end_headers()

            try:
                with open(fpath, "rb") as f:
                    while chunk := f.read(131072):
                        if not self._safe_write(chunk):
                            break
            except OSError:
                pass
            return

        # قائمة الملفات المشتركة
        try:
            shared_files = sorted(
                [p for p in SHARED_DIR.iterdir() if p.is_file()],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            shared_files = []

        files_html = ""
        if shared_files:
            for sf in shared_files:
                sz = sf.stat().st_size / (1024 * 1024)
                escaped_name = html.escape(sf.name)
                url_name = urllib.parse.quote(sf.name)
                files_html += f"""
                <li class="file-item">
                    <span class="file-name">📄 {escaped_name} <small>({sz:.1f} MB)</small></span>
                    <a href="/download/{url_name}" class="btn-dl">تحميل ⬇️</a>
                </li>
                """
        else:
            files_html = "<li class='empty-item'>لا توجد ملفات جاهزة للتحميل حالياً.</li>"

        page_html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AirBridge — نقل الملفات المحلي</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #141416;
            color: #f2f2f5;
            margin: 0;
            padding: 16px;
        }}
        .card {{
            background: #1f1f24;
            border: 1px solid #32323b;
            border-bottom: 3px solid #09090b;
            border-radius: 18px;
            padding: 22px;
            box-shadow: 0 12px 32px rgba(0,0,0,0.4);
            max-width: 520px;
            margin: 0 auto 20px auto;
        }}
        h2 {{ color: #38bdf8; margin-top: 0; font-size: 22px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
        .badge {{ background: rgba(14, 165, 233, 0.16); color: #38bdf8; border: 1px solid rgba(14, 165, 233, 0.45); padding: 4px 10px; border-radius: 20px; font-weight: 800; font-size: 12px; }}
        .drop-zone {{
            border: 2px dashed #0ea5e9;
            border-radius: 16px;
            padding: 28px 18px;
            text-align: center;
            background: rgba(14, 165, 233, 0.08);
            cursor: pointer;
            display: block;
            transition: all 0.2s;
        }}
        .drop-zone:active {{ background: rgba(14, 165, 233, 0.18); transform: scale(0.99); }}
        input[type="file"] {{ display: none; }}
        #progressContainer {{
            display: none;
            margin-top: 16px;
            background: #111114;
            border-radius: 12px;
            overflow: hidden;
            height: 26px;
            position: relative;
        }}
        #progressBar {{
            height: 100%;
            width: 0%;
            background: linear-gradient(90deg, #0ea5e9, #38bdf8);
            transition: width 0.1s;
        }}
        #progressText {{
            position: absolute;
            top: 4px;
            left: 0;
            right: 0;
            text-align: center;
            font-size: 12px;
            font-weight: 800;
            color: #ffffff;
        }}
        .status-msg {{
            margin-top: 12px;
            font-weight: bold;
            font-size: 14px;
            text-align: center;
        }}
        .file-list {{ list-style: none; padding: 0; margin: 14px 0 0 0; }}
        .file-item {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
            padding: 12px;
            border-bottom: 1px solid #2c2c34;
        }}
        .file-name {{ word-break: break-all; font-size: 14px; }}
        .file-name small {{ color: #a1a1aa; }}
        .btn-dl {{
            background: linear-gradient(135deg, #0ea5e9, #0284c7);
            color: white;
            padding: 8px 16px;
            border-radius: 10px;
            text-decoration: none;
            font-size: 13px;
            font-weight: bold;
            white-space: nowrap;
        }}
        .empty-item {{ color: #a1a1aa; text-align: center; padding: 16px; }}
    </style>
</head>
<body>
    <div class="card">
        <h2>🌉 AirBridge <span class="badge">0MB باقة إنترنت</span></h2>
        <p style="color: #a1a1aa; font-size: 13px; line-height: 1.5;">
            نقل محلي فائق السرعة عبر راوتر البيت مباشرة بين الكمبيوتر والموبايل.
        </p>

        <h3 style="color: #f2f2f5; margin-top: 20px;">📤 إرسال ملفات / صور / فيديوهات للكمبيوتر:</h3>

        <label class="drop-zone">
            <div style="font-size: 38px;">📱 ➔ 💻</div>
            <strong style="color: #f2f2f5; font-size: 15px;">اضغط هنا لاختيار الملفات من الموبايل</strong>
            <p style="margin: 6px 0 0 0; color: #a1a1aa; font-size: 12px;">يدعم الفيديوهات والصور الضخمة بسرعة الشبكة المحلية</p>
            <input type="file" id="fileInput" multiple onchange="uploadFiles(this.files)">
        </label>

        <div id="progressContainer">
            <div id="progressBar"></div>
            <div id="progressText">0%</div>
        </div>
        <div id="statusMsg" class="status-msg"></div>

        <h3 style="color: #f8fafc; margin-top: 28px;">📥 ملفات متاحة للتحميل على الموبايل:</h3>
        <ul class="file-list">
            {files_html}
        </ul>
    </div>

    <script>
    function uploadFiles(files) {{
        if (!files || files.length === 0) return;

        const pContainer = document.getElementById('progressContainer');
        const pBar = document.getElementById('progressBar');
        const pText = document.getElementById('progressText');
        const statusMsg = document.getElementById('statusMsg');

        pContainer.style.display = 'block';
        pBar.style.width = '0%';
        pText.innerText = 'بدء الإرسال...';
        statusMsg.style.color = '#38bdf8';
        statusMsg.innerText = 'جاري النقل عبر الشبكة المحلية...';

        let formData = new FormData();
        for (let i = 0; i < files.length; i++) {{
            formData.append('files', files[i]);
        }}

        let xhr = new XMLHttpRequest();
        xhr.open('POST', '/upload', true);

        xhr.upload.onprogress = function(e) {{
            if (e.lengthComputable) {{
                let pct = Math.round((e.loaded / e.total) * 100);
                pBar.style.width = pct + '%';
                let loadedMB = (e.loaded / (1024*1024)).toFixed(1);
                let totalMB = (e.total / (1024*1024)).toFixed(1);
                pText.innerText = pct + '% (' + loadedMB + ' / ' + totalMB + ' MB)';
            }}
        }};

        xhr.onload = function() {{
            if (xhr.status === 200) {{
                pBar.style.width = '100%';
                pText.innerText = '100% اكتمل!';
                statusMsg.style.color = '#34d399';
                statusMsg.innerText = '✅ تم استلام جميع الملفات بنجاح في مجلد Downloads/QuickDrop!';
                document.getElementById('fileInput').value = '';
            }} else {{
                statusMsg.style.color = '#f87171';
                statusMsg.innerText = '❌ حدث خطأ أثناء الرفع، حاول مرة أخرى.';
            }}
        }};

        xhr.onerror = function() {{
            statusMsg.style.color = '#f87171';
            statusMsg.innerText = '❌ انقطع الاتصال بالكمبيوتر. تأكد أن الجهازين على نفس شبكة الواي فاي.';
        }};

        xhr.send(formData);
    }}
    </script>
</body>
</html>"""
        body = page_html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self._safe_write(body)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/upload":
            self.send_error(400, "Bad Request")
            return

        content_type = self.headers.get("content-type", "")
        if "multipart/form-data" not in content_type or "boundary=" not in content_type:
            self.send_error(400, "Invalid Content-Type")
            return

        try:
            raw_boundary = content_type.split("boundary=", 1)[1].split(";", 1)[0].strip().strip('"')
            if not raw_boundary:
                self.send_error(400, "Missing boundary")
                return
            boundary_marker = b"--" + raw_boundary.encode("utf-8")
            length = int(self.headers.get("content-length", 0))
            if length <= 0:
                self.send_error(400, "Empty upload")
                return

            stream = BufferedByteStream(self.rfile, length)
            first_line = stream.readline()
            if boundary_marker not in first_line:
                self.send_error(400, "Malformed multipart body")
                return

            while True:
                if first_line.strip().endswith(b"--"):
                    break

                # قراءة ترويسات الجزء
                headers = {}
                while True:
                    h_line = stream.readline()
                    if h_line in (b"\r\n", b"\n", b""):
                        break
                    h_str = h_line.decode("utf-8", errors="replace")
                    if ":" in h_str:
                        k, v = h_str.split(":", 1)
                        headers[k.strip().lower()] = v.strip()

                if not headers:
                    break

                cd = headers.get("content-disposition", "")
                filename = ""
                if "filename=" in cd:
                    raw_name = cd.split("filename=", 1)[1].split(";", 1)[0].strip().strip("\"'")
                    filename = sanitize_filename(raw_name)

                if filename:
                    out_path = unique_dest_path(UPLOAD_DIR, filename)
                    file_size = 0
                    found_boundary = False
                    with open(out_path, "wb") as out_f:
                        prev_chunk = b""
                        while True:
                            chunk = stream.read_chunk(65536)
                            if not chunk:
                                if prev_chunk:
                                    out_f.write(prev_chunk)
                                    file_size += len(prev_chunk)
                                break

                            data = prev_chunk + chunk
                            b_pos = data.find(boundary_marker)
                            if b_pos != -1:
                                file_data = data[:b_pos]
                                if file_data.endswith(b"\r\n"):
                                    file_data = file_data[:-2]
                                elif file_data.endswith(b"\n"):
                                    file_data = file_data[:-1]
                                out_f.write(file_data)
                                file_size += len(file_data)

                                # إعادة ما بعد الباوندري إلى المخزن المؤقت لقراءة الملف التالي بدقة!
                                remainder = data[b_pos:]
                                nl_pos = remainder.find(b"\n")
                                if nl_pos != -1:
                                    first_line = remainder[: nl_pos + 1]
                                    stream.pushback(remainder[nl_pos + 1 :])
                                else:
                                    first_line = remainder + stream.readline()
                                found_boundary = True
                                break
                            else:
                                safe_len = max(0, len(data) - len(boundary_marker) - 4)
                                if safe_len > 0:
                                    out_f.write(data[:safe_len])
                                    file_size += safe_len
                                    prev_chunk = data[safe_len:]
                                else:
                                    prev_chunk = data

                    signals.file_received.emit(out_path.name, file_size / (1024 * 1024))
                    if not found_boundary:
                        break
                else:
                    # تخطي الحقول غير الملفية حتى الباوندري التالي
                    found_next = False
                    while True:
                        line = stream.readline()
                        if not line:
                            break
                        if boundary_marker in line:
                            first_line = line
                            found_next = True
                            break
                    if not found_next:
                        break

            resp = b'{"status":"success"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.send_header("Connection", "close")
            self.end_headers()
            self._safe_write(resp)
        except Exception as e:
            try:
                self.send_error(500, f"Upload error: {e}")
            except Exception:
                pass


def _build_stylesheet(mode: str) -> str:
    is_light = str(mode).lower() == "light"
    base = ui_theme.get_pyqt_stylesheet(
        mode, accent=APP_ACCENT, accent_hover=APP_HOVER, accent_lip=APP_LIP
    )
    if is_light:
        status_bg = "#EAE5DC"
        status_border = "#CFC8BC"
        qr_border = "#0284C7"
    else:
        status_bg = "#1A1A1F"
        status_border = "#2C2C34"
        qr_border = "#38BDF8"

    extra = f"""
QLabel#QrBox {{
    background-color: #FFFFFF;
    padding: 6px;
    border: 2px solid {qr_border};
    border-radius: 12px;
}}
QLabel#StatusBar {{
    background-color: {status_bg};
    border: 1px solid {status_border};
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    padding: 8px 12px;
}}
QListWidget {{
    padding: 5px;
    font-size: 13px;
}}
QListWidget::item {{
    padding: 7px 8px;
    border-radius: 6px;
}}
"""
    return base + extra


class QuickDropApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_BRAND} — نقل الملفات المحلي فائق السرعة")
        # 100% freely resizable (no setFixedSize!)
        self.resize(540, 660)
        self.setMinimumSize(380, 480)
        self.setAcceptDrops(True)

        self._theme_mode = ui_theme.get_saved_theme()
        self._ui_hidden = False
        self._status_kind = "ok"

        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self.server = None
        self.srv_thread = None
        self.port = 8899
        self.url = ""
        self.init_ui()
        self.start_server()

    def _tone(self, kind: str) -> str:
        is_light = self._theme_mode == "light"
        palette = {
            "muted": "#5C574F" if is_light else "#A1A1AA",
            "ok": "#15803D" if is_light else "#4ADE80",
            "warn": "#B45309" if is_light else "#FBBF24",
            "err": "#B91C1C" if is_light else "#F87171",
            "accent": "#0369A1" if is_light else "#38BDF8",
        }
        return palette.get(kind, palette["accent"])

    def _set_status(self, text: str, kind: str = "accent"):
        self._status_kind = kind
        self.status_lbl.setText(text)
        self.status_lbl.setStyleSheet(f"color: {self._tone(kind)};")

    def _apply_theme(self, mode: str):
        self._theme_mode = "light" if str(mode).lower() == "light" else "dark"
        self.setStyleSheet(_build_stylesheet(self._theme_mode))
        self._sync_theme_btns(self._theme_mode)
        self.ip_link_lbl.setStyleSheet(
            f"font-size: 14px; font-weight: 800; color: {self._tone('accent')};"
        )
        self.status_lbl.setStyleSheet(f"color: {self._tone(self._status_kind)};")

    def _on_tray_hide(self):
        self._ui_hidden = True

    def _on_tray_show(self):
        self._ui_hidden = False
        self.refresh_shared_list()

    def _update_qr_layout(self):
        if not hasattr(self, "qr_layout"):
            return
        if self.width() < 510:
            self.qr_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self.qr_layout.setAlignment(self.qr_label, Qt.AlignmentFlag.AlignHCenter)
        else:
            self.qr_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self.qr_layout.setAlignment(self.qr_label, Qt.AlignmentFlag.AlignVCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_qr_layout()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer_layout = QVBoxLayout(central)
        outer_layout.setContentsMargins(14, 14, 14, 14)
        outer_layout.setSpacing(10)

        # Header Card
        header = QFrame()
        header.setObjectName("Card")
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(14, 12, 14, 12)
        h_layout.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        h_title = QLabel(f"🌉 {APP_BRAND}")
        h_title.setObjectName("AccentTitle")
        badge = QLabel("0 MB")
        badge.setObjectName("Badge")

        theme_widget, self._sync_theme_btns = ui_theme.make_theme_switcher(
            on_change=self._apply_theme,
            initial_mode=self._theme_mode,
        )
        self.hide_btn, self._tray_icon = ui_theme.attach_tray_minimize(
            self,
            APP_BRAND,
            str(ICON_PATH),
            on_hide=self._on_tray_hide,
            on_show=self._on_tray_show,
        )

        top_row.addWidget(h_title)
        top_row.addWidget(badge)
        top_row.addStretch()
        top_row.addWidget(theme_widget)
        top_row.addWidget(self.hide_btn)
        h_layout.addLayout(top_row)

        h_desc = QLabel("نقل محلي فائق السرعة بين الكمبيوتر والموبايل عبر الراوتر بدون إنترنت")
        h_desc.setObjectName("Subtitle")
        h_desc.setWordWrap(True)
        h_layout.addWidget(h_desc)
        outer_layout.addWidget(header)

        # Scrollable body so 380x480 minimum size never clips anything
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(10)
        scroll.setWidget(body)
        outer_layout.addWidget(scroll, 1)

        # IP & QR Code Card (responsive direction)
        qr_card = QFrame()
        qr_card.setObjectName("Card")
        self.qr_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, qr_card)
        self.qr_layout.setContentsMargins(14, 14, 14, 14)
        self.qr_layout.setSpacing(14)

        self.qr_label = QLabel()
        self.qr_label.setObjectName("QrBox")
        self.qr_label.setMinimumSize(136, 136)
        self.qr_label.setMaximumSize(156, 156)
        self.qr_label.setScaledContents(True)
        self.qr_layout.addWidget(self.qr_label, 0, Qt.AlignmentFlag.AlignCenter)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(7)

        info_title = QLabel("📱 امسح الكود بكاميرا الموبايل:")
        info_title.setWordWrap(True)
        info_title.setStyleSheet("font-weight: 800; font-size: 14px;")
        info_layout.addWidget(info_title)

        link_row = QHBoxLayout()
        link_row.setSpacing(6)
        self.ip_link_lbl = QLabel("جاري توليد الرابط...")
        self.ip_link_lbl.setWordWrap(True)
        self.ip_link_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        link_row.addWidget(self.ip_link_lbl, 1)

        copy_btn = QPushButton("📋 نسخ")
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.clicked.connect(self.copy_url)
        link_row.addWidget(copy_btn)
        info_layout.addLayout(link_row)

        step_desc = QLabel(
            "• نفس شبكة الواي فاي المنزلية.\n"
            "• اسحب الملفات وأفلتها هنا لمشاركتها فوراً!"
        )
        step_desc.setObjectName("Subtitle")
        step_desc.setWordWrap(True)
        info_layout.addWidget(step_desc)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        open_folder_btn = QPushButton("📂 المستلمة")
        open_folder_btn.setObjectName("AccentBtn")
        open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_folder_btn.clicked.connect(self.open_received_folder)
        btn_row.addWidget(open_folder_btn, 1)

        restart_btn = QPushButton("🔄 تحديث")
        restart_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        restart_btn.clicked.connect(self.restart_server)
        btn_row.addWidget(restart_btn)

        info_layout.addLayout(btn_row)
        self.qr_layout.addLayout(info_layout, 1)
        layout.addWidget(qr_card)

        # Shared Files Area (responsive scrollable list)
        share_card = QFrame()
        share_card.setObjectName("Card")
        sc_layout = QVBoxLayout(share_card)
        sc_layout.setContentsMargins(14, 12, 14, 12)
        sc_layout.setSpacing(8)

        sc_lbl = QLabel("💻 ملفات متاحة للتحميل على الموبايل:")
        sc_lbl.setWordWrap(True)
        sc_lbl.setStyleSheet("font-weight: 800; font-size: 13px;")
        sc_layout.addWidget(sc_lbl)

        sc_btns = QHBoxLayout()
        sc_btns.setSpacing(8)
        add_file_btn = QPushButton("➕ مشاركة ملف")
        add_file_btn.setObjectName("AccentBtn")
        add_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_file_btn.clicked.connect(self.add_shared_file)

        remove_file_btn = QPushButton("🗑️ حذف المحدد")
        remove_file_btn.setObjectName("DangerBtn")
        remove_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_file_btn.clicked.connect(self.remove_selected_shared_file)

        sc_btns.addWidget(add_file_btn, 1)
        sc_btns.addWidget(remove_file_btn)
        sc_layout.addLayout(sc_btns)

        self.shared_list = QListWidget()
        self.shared_list.setMinimumHeight(130)
        sc_layout.addWidget(self.shared_list, 1)
        layout.addWidget(share_card, 1)

        # Status Bar
        self.status_lbl = QLabel("الخادم المحلي فائق السرعة يعمل وجاهز للنقل.")
        self.status_lbl.setObjectName("StatusBar")
        self.status_lbl.setWordWrap(True)
        outer_layout.addWidget(self.status_lbl)

        signals.file_received.connect(self.on_file_received)
        signals.file_downloaded.connect(self.on_file_downloaded)
        signals.copy_finished.connect(self.on_copy_finished)

        self._apply_theme(self._theme_mode)
        self._update_qr_layout()
        self.refresh_shared_list()

    def stop_server(self):
        srv = self.server
        self.server = None
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass

    def start_server(self):
        self.stop_server()
        self.local_ip = get_local_ip()

        bound_server = None
        last_err = None
        for candidate_port in range(8899, 8915):
            try:
                bound_server = ReusableThreadingHTTPServer(("0.0.0.0", candidate_port), QuickDropHandler)
                self.port = candidate_port
                break
            except OSError as e:
                last_err = e
                continue

        if bound_server is None:
            self.ip_link_lbl.setText("تعذر تشغيل الخادم")
            self._set_status(f"❌ تعذر فتح منفذ الشبكة: {last_err}", "err")
            return

        self.server = bound_server
        self.url = f"http://{self.local_ip}:{self.port}"
        self.ip_link_lbl.setText(self.url)
        self.generate_qr(self.url)
        self._set_status(f"✅ الخادم المحلي يعمل على المنفذ {self.port} وجاهز للنقل.", "ok")

        def run_srv(srv):
            try:
                srv.serve_forever(poll_interval=0.4)
            except Exception:
                pass

        self.srv_thread = threading.Thread(target=run_srv, args=(self.server,), daemon=True)
        self.srv_thread.start()

    def restart_server(self):
        self.start_server()
        if self.server:
            self._set_status(f"✓ تم إعادة تشغيل الخادم وتحديث الرابط ({self.url}).", "ok")
            QMessageBox.information(self, "تم التحديث", f"تم إعادة تشغيل خادم {APP_BRAND} بنجاح!\n\n{self.url}")

    def copy_url(self):
        if self.url:
            QApplication.clipboard().setText(self.url)
            self._set_status(f"📋 تم نسخ الرابط: {self.url}", "accent")

    def generate_qr(self, text: str):
        qr = qrcode.QRCode(box_size=6, border=1)
        qr.add_data(text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        qimg = QImage.fromData(buffer.getvalue())
        pixmap = QPixmap.fromImage(qimg)
        self.qr_label.setPixmap(pixmap)

    def open_received_folder(self):
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(UPLOAD_DIR))

    def _copy_files_async(self, files: list[str]):
        self._set_status(f"⏳ جاري تجهيز {len(files)} ملف للمشاركة...", "warn")

        def worker():
            copied = 0
            err = ""
            for f in files:
                try:
                    src = Path(f).resolve()
                    if not src.is_file():
                        continue
                    dest = (SHARED_DIR / src.name).resolve()
                    if src == dest:
                        copied += 1
                        continue
                    shutil.copy2(str(src), str(dest))
                    copied += 1
                except Exception as e:
                    err = str(e)
            signals.copy_finished.emit(copied, err)

        threading.Thread(target=worker, daemon=True).start()

    def on_copy_finished(self, count: int, err: str):
        self.refresh_shared_list()
        if err:
            self._set_status(f"⚠️ تم مشاركة {count} ملف (ملاحظة: {err})", "warn")
        else:
            self._set_status(f"✓ تم إضافة {count} ملف لمشاركتها مع الموبايل.", "ok")

    def add_shared_file(self):
        files, _ = QFileDialog.getOpenFileNames(self, "اختر ملفات لمشاركتها مع الموبايل")
        if files:
            self._copy_files_async(files)

    def remove_selected_shared_file(self):
        item = self.shared_list.currentItem()
        if not item:
            return
        fname = item.data(Qt.ItemDataRole.UserRole)
        if not fname:
            return
        fpath = SHARED_DIR / fname
        try:
            if fpath.is_file():
                fpath.unlink()
            self.refresh_shared_list()
            self.status_lbl.setText(f"🗑️ تم إزالة {fname} من قائمة المشاركة.")
        except Exception as e:
            QMessageBox.warning(self, "تنبيه", f"تعذر حذف الملف: {e}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self._copy_files_async(paths)

    def refresh_shared_list(self):
        self.shared_list.clear()
        try:
            files = sorted([p for p in SHARED_DIR.iterdir() if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            files = []
        for fpath in files:
            sz = fpath.stat().st_size / (1024 * 1024)
            item = QListWidgetItem(f"📄 {fpath.name} ({sz:.2f} MB)")
            item.setData(Qt.ItemDataRole.UserRole, fpath.name)
            self.shared_list.addItem(item)

    def on_file_received(self, filename: str, size_mb: float):
        self._set_status(f"📥 تم استلام: {filename} ({size_mb:.1f} MB)", "ok")
        if self._ui_hidden and getattr(self, "_tray_icon", None) is not None:
            try:
                self._tray_icon.showMessage(
                    f"{APP_BRAND} — ملف مستلم",
                    f"{filename} ({size_mb:.1f} MB)",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
            except Exception:
                pass
        else:
            QMessageBox.information(
                self,
                "ملف جديد مستلم! 📥",
                f"تم استلام ملف جديد من الموبايل بنجاح:\n\n📄 {filename}\nالحجم: {size_mb:.1f} MB\n\nتم الحفظ في: Downloads/QuickDrop",
            )

    def on_file_downloaded(self, filename: str):
        self._set_status(f"📤 قام الموبايل بتحميل: {filename}", "accent")

    def closeEvent(self, event):
        self.stop_server()
        if getattr(self, "_tray_icon", None) is not None:
            try:
                self._tray_icon.hide()
            except Exception:
                pass
        event.accept()


def main():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AirBridge.Studio.App")
        except Exception:
            pass
    app = QApplication(sys.argv)
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    window = QuickDropApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
