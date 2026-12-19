"""
JellyCube — Interactive 3D Soft-Body Desktop Launcher
مشغل بيئة الجيلي التفاعلية ثلاثية الأبعاد بملء الشاشة وبدون أي أشرطة متصفح.
"""

import os
import sys
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
APP_NAME = "JellyCube"
APP_ICON = BASE_DIR / "icons" / "jellycube.ico"


def _enable_windows_appid():
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JellyCube.Studio.Desktop")
    except Exception:
        pass

BROWSER_APP_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    os.path.expanduser(r"~\AppData\Local\BraveSoftware\Brave-Browser\Application\brave.exe"),
]


def _show_error(title: str, message: str):
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
            return
        except Exception:
            pass
    try:
        sys.stderr.write(f"{title}: {message}\n")
    except Exception:
        pass


def find_app_browser() -> str | None:
    for path in BROWSER_APP_PATHS:
        if os.path.isfile(path):
            return path
    return None


def launch():
    _enable_windows_appid()
    html_file = (BASE_DIR / "jelly_3d" / "index.html").resolve()

    if not html_file.is_file():
        _show_error(APP_NAME, f"HTML scene file not found:\n{html_file}")
        return

    file_url = html_file.as_uri()
    browser_exe = find_app_browser()

    if browser_exe:
        cmd = [
            browser_exe,
            f"--app={file_url}",
            "--start-maximized",
            "--disable-infobars",
            "--autoplay-policy=no-user-gesture-required",
        ]
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            subprocess.Popen(cmd, cwd=str(BASE_DIR), creationflags=creation_flags)
            return
        except Exception:
            pass

    try:
        os.startfile(str(html_file))
    except Exception as e:
        _show_error(APP_NAME, f"Failed to open JellyCube scene:\n{e}")


if __name__ == "__main__":
    launch()
