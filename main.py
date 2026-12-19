import sys
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon

from database import Database
from tracker import NetworkTrackerWorker
from tools import ui_theme
from ui.main_window import MainWindow
from ui.styles import DARK_THEME, LIGHT_THEME


def _enable_windows_integration():
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KareemStudio.PulseNet.Desktop")
    except Exception:
        pass


def main():
    os.chdir(str(BASE_DIR))
    _enable_windows_integration()

    app = QApplication(sys.argv)
    app.setApplicationName("PulseNet")
    app.setOrganizationName("PulseNet")
    app.setQuitOnLastWindowClosed(False)

    icon_path = BASE_DIR / "tools" / "icons" / "pulsenet.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    initial_mode = ui_theme.get_saved_theme()
    app.setStyleSheet(LIGHT_THEME if initial_mode == "light" else DARK_THEME)

    db = Database(str(BASE_DIR / "netpulse_data.db"))
    tracker = NetworkTrackerWorker(db)
    tracker.start()

    window = MainWindow(db, tracker)
    window.show()

    def cleanup():
        if hasattr(window, "history_auto_timer"):
            window.history_auto_timer.stop()
        if tracker.isRunning():
            tracker.stop()
        if hasattr(window, "proc_monitor") and window.proc_monitor.isRunning():
            window.proc_monitor.stop()
        if hasattr(window, "sys_monitor") and window.sys_monitor.isRunning():
            window.sys_monitor.stop()
        if getattr(window, "active_scan_worker", None) and window.active_scan_worker.isRunning():
            window.active_scan_worker.stop()
        db.close()

    app.aboutToQuit.connect(cleanup)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
