import time
import socket
import threading
import psutil
from PyQt6.QtCore import QThread, pyqtSignal


class SystemNetworkMonitor(QThread):
    """خيط عمل لمراقبة زمن الاستجابة (Ping)، واستهلاك المعالج والرام لتقديم لوحة أداء متكاملة"""

    vitals_updated = pyqtSignal(dict)

    def __init__(self, parent=None, update_interval: float = 2.5):
        super().__init__(parent)
        self.update_interval = update_interval
        self.running = True
        self._stop_event = threading.Event()

    def _measure_ping(self, host: str = "1.1.1.1", port: int = 53) -> float:
        """قياس سرعة استجابة البنج اللحظية بدقة بالميلي ثانية"""
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=1.0):
                t1 = time.perf_counter()
                return round((t1 - t0) * 1000, 1)
        except Exception:
            return -1.0

    def run(self):
        # تهيئة قراءة المعالج الأولى لتفادي إرجاع 0.0 غير دقيقة
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            pass

        while self.running and not self._stop_event.is_set():
            ping_ms = self._measure_ping()
            if self._stop_event.is_set():
                break

            try:
                cpu_pct = psutil.cpu_percent(interval=None)
                ram_pct = psutil.virtual_memory().percent
            except Exception:
                cpu_pct = 0.0
                ram_pct = 0.0

            payload = {
                "ping_ms": ping_ms,
                "cpu_pct": cpu_pct,
                "ram_pct": ram_pct,
            }
            self.vitals_updated.emit(payload)
            self._stop_event.wait(self.update_interval)

    def stop(self):
        self.running = False
        self._stop_event.set()
        self.wait(1500)
