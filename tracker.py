import time
import datetime
import threading
import psutil
from PyQt6.QtCore import QThread, pyqtSignal
from database import Database


def get_network_interfaces() -> list[dict]:
    """إرجاع قائمة بكروت الشبكة المتاحة مع حالتها ومعدل نقلها"""
    try:
        stats = psutil.net_if_stats()
        counters = psutil.net_io_counters(pernic=True)
    except Exception:
        stats = {}
        counters = {}

    interfaces = [
        {
            "id": "ALL",
            "name": "جميع الكروت النشطة (All Active)",
            "is_up": True,
        }
    ]

    for iface_name, iface_stat in stats.items():
        name_lower = iface_name.lower()
        if "loopback" in name_lower or "teredo" in name_lower or "isatap" in name_lower:
            continue

        io = counters.get(iface_name)
        interfaces.append({
            "id": iface_name,
            "name": iface_name,
            "is_up": iface_stat.isup,
            "speed_mbps": iface_stat.speed,
            "has_traffic": (io.bytes_sent + io.bytes_recv) > 0 if io else False,
        })

    return interfaces


class NetworkTrackerWorker(QThread):
    """خيط عمل خلفي مستقل لحساب السرعة اللحظية واستهلاك الإنترنت بدقة 100% بدون تأخير واجهة المستخدم"""

    stats_updated = pyqtSignal(dict)
    quota_exceeded = pyqtSignal(float, float)  # (used_mb, quota_mb)

    def __init__(self, db: Database, parent=None):
        super().__init__(parent)
        self.db = db
        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self.running = True
        self.selected_adapter = "ALL"
        self.daily_quota_mb = 0.0
        self._quota_alerted_date = None

        # إحصائيات الجلسة الحالية
        self.session_sent = 0
        self.session_recv = 0

        self.prev_sent = None
        self.prev_recv = None
        self.last_timestamp = None

    def set_adapter(self, adapter_id: str):
        """تغيير كارت الشبكة المراد متابعته"""
        with self._state_lock:
            self.selected_adapter = adapter_id
            # إعادة تهيئة القراءات السابقة لتفادي قفزات السرعة
            self.prev_sent = None
            self.prev_recv = None
            self.last_timestamp = None

    def set_daily_quota(self, quota_mb: float):
        """تحديث الحد اليومي للاستهلاك"""
        with self._state_lock:
            self.daily_quota_mb = float(quota_mb)
            self._quota_alerted_date = None

    def reset_session(self):
        """تصفير عداد الجلسة الحالية فقط"""
        with self._state_lock:
            self.session_sent = 0
            self.session_recv = 0

    def _get_raw_counters(self, selected_adapter: str) -> tuple[int, int]:
        """قراءة العدادات الخام لكارت الشبكة المحدد أو الكروت النشطة"""
        counters = psutil.net_io_counters(pernic=True)

        if selected_adapter != "ALL" and selected_adapter in counters:
            c = counters[selected_adapter]
            return c.bytes_sent, c.bytes_recv

        total_sent = 0
        total_recv = 0
        stats = psutil.net_if_stats()

        for iface, c in counters.items():
            name_lower = iface.lower()
            if "loopback" in name_lower or "teredo" in name_lower or "isatap" in name_lower:
                continue
            st = stats.get(iface)
            if st and not st.isup and (c.bytes_sent + c.bytes_recv) == 0:
                continue
            total_sent += c.bytes_sent
            total_recv += c.bytes_recv

        return total_sent, total_recv

    def run(self):
        """دورة التحديث الدورية كل ثانية"""
        while self.running and not self._stop_event.is_set():
            try:
                now = time.monotonic()
                with self._state_lock:
                    adapter = self.selected_adapter
                    prev_sent = self.prev_sent
                    prev_recv = self.prev_recv
                    last_ts = self.last_timestamp

                curr_sent, curr_recv = self._get_raw_counters(adapter)

                if prev_sent is not None and last_ts is not None:
                    elapsed = max(0.2, now - last_ts)

                    delta_sent = curr_sent - prev_sent
                    delta_recv = curr_recv - prev_recv

                    if delta_sent < 0 or delta_sent > 100 * (1024 ** 3):
                        delta_sent = 0
                    if delta_recv < 0 or delta_recv > 100 * (1024 ** 3):
                        delta_recv = 0

                    upload_speed = delta_sent / elapsed
                    download_speed = delta_recv / elapsed

                    with self._state_lock:
                        self.session_sent += delta_sent
                        self.session_recv += delta_recv
                        sess_sent = self.session_sent
                        sess_recv = self.session_recv
                        quota_mb = self.daily_quota_mb

                    if delta_sent > 0 or delta_recv > 0:
                        self.db.add_usage(delta_sent, delta_recv)

                    today_sent, today_recv, today_total = self.db.get_today_usage()

                    today_date = datetime.date.today()
                    today_total_mb = today_total / (1024 * 1024)
                    if quota_mb > 0 and today_total_mb >= quota_mb:
                        if self._quota_alerted_date != today_date:
                            self.quota_exceeded.emit(today_total_mb, quota_mb)
                            self._quota_alerted_date = today_date
                    else:
                        self._quota_alerted_date = None

                    payload = {
                        "download_speed": download_speed,
                        "upload_speed": upload_speed,
                        "delta_sent": delta_sent,
                        "delta_recv": delta_recv,
                        "today_sent": today_sent,
                        "today_recv": today_recv,
                        "today_total": today_total,
                        "session_sent": sess_sent,
                        "session_recv": sess_recv,
                        "session_total": sess_sent + sess_recv,
                        "daily_quota_mb": quota_mb,
                        "today_total_mb": today_total_mb,
                        "adapter": adapter,
                    }
                    self.stats_updated.emit(payload)

                with self._state_lock:
                    if self.selected_adapter == adapter:
                        self.prev_sent = curr_sent
                        self.prev_recv = curr_recv
                        self.last_timestamp = now
            except Exception:
                pass

            self._stop_event.wait(1.0)

    def stop(self):
        self.running = False
        self._stop_event.set()
        self.wait(1500)
