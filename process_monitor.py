import time
import threading
import psutil
from PyQt6.QtCore import QThread, pyqtSignal


class ProcessNetworkMonitor(QThread):
    """خيط عمل منفصل لرصد التطبيقات والبرامج المستهلكة للإنترنت وترتيبها من الأكبر للأصغر"""

    processes_updated = pyqtSignal(list)

    def __init__(self, db=None, parent=None, update_interval: float = 2.0):
        super().__init__(parent)
        self.db = db
        self.update_interval = update_interval
        self.running = True
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

        # {pid: (read_bytes, write_bytes, timestamp)}
        self.prev_io = {}
        self.name_cache = {}
        # {pid: {"name": str, "sent": int, "recv": int}}
        self.cumulative = {}

    def reset_cumulative(self):
        """إعادة تصفير الإحصائيات التراكمية للتطبيقات"""
        with self._lock:
            self.cumulative.clear()

    def run(self):
        while self.running and not self._stop_event.is_set():
            try:
                t_now = time.monotonic()

                try:
                    conns = psutil.net_connections(kind="inet")
                except Exception:
                    conns = []

                proc_conns = {}
                for c in conns:
                    if c.pid:
                        proc_conns.setdefault(c.pid, []).append(c)

                current_active_pids = set(proc_conns.keys())
                proc_list = []
                db_batch = []

                for pid, c_list in proc_conns.items():
                    if self._stop_event.is_set():
                        break
                    try:
                        p = psutil.Process(pid)
                        if pid not in self.name_cache:
                            self.name_cache[pid] = p.name()
                        name = self.name_cache[pid]
                        io = p.io_counters()

                        read_rate = 0.0
                        write_rate = 0.0

                        if pid in self.prev_io:
                            prev_r, prev_w, prev_t = self.prev_io[pid]
                            dt = max(0.5, t_now - prev_t)
                            dr = max(0, io.read_bytes - prev_r)
                            dw = max(0, io.write_bytes - prev_w)

                            if dr < 100 * (1024 ** 3):
                                read_rate = dr / dt
                            else:
                                dr = 0
                            if dw < 100 * (1024 ** 3):
                                write_rate = dw / dt
                            else:
                                dw = 0

                            if self.db and (dr > 0 or dw > 0):
                                db_batch.append((name, int(dw), int(dr)))

                            with self._lock:
                                entry = self.cumulative.setdefault(pid, {"name": name, "recv": 0, "sent": 0})
                                entry["name"] = name
                                entry["recv"] += dr
                                entry["sent"] += dw
                                cum_recv = entry["recv"]
                                cum_sent = entry["sent"]
                        else:
                            with self._lock:
                                entry = self.cumulative.setdefault(pid, {"name": name, "recv": 0, "sent": 0})
                                cum_recv = entry["recv"]
                                cum_sent = entry["sent"]

                        self.prev_io[pid] = (io.read_bytes, io.write_bytes, t_now)

                        established = sum(1 for c in c_list if c.status == "ESTABLISHED")
                        listening = sum(1 for c in c_list if c.status == "LISTEN")

                        proc_list.append({
                            "pid": pid,
                            "name": name,
                            "download_rate": read_rate,
                            "upload_rate": write_rate,
                            "total_rate": read_rate + write_rate,
                            "conns_count": len(c_list),
                            "established_count": established,
                            "listening_count": listening,
                            "cumulative_recv": cum_recv,
                            "cumulative_sent": cum_sent,
                            "cumulative_total": cum_recv + cum_sent,
                        })

                    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                        pass
                    except Exception:
                        pass

                # حفظ الدفعة في معاملة واحدة
                if self.db and db_batch:
                    try:
                        self.db.add_process_usage_batch(db_batch)
                    except Exception:
                        pass

                # تنظيف الـ PIDs التي أغلقت لمنع تسريب الذاكرة وتفادي إعادة استخدام أرقام PID
                dead_pids = set(self.prev_io.keys()) - current_active_pids
                for d_pid in dead_pids:
                    self.prev_io.pop(d_pid, None)
                    self.name_cache.pop(d_pid, None)

                proc_list.sort(key=lambda x: (x["total_rate"], x["conns_count"], x["cumulative_total"]), reverse=True)
                self.processes_updated.emit(proc_list)
            except Exception:
                pass

            self._stop_event.wait(self.update_interval)

    def stop(self):
        self.running = False
        self._stop_event.set()
        self.wait(1500)
