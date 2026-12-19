import sqlite3
import os
import datetime
import threading
from pathlib import Path


class Database:
    """إدارة قاعدة البيانات المحلية SQLite لحفظ استهلاك الإنترنت والإعدادات"""

    def __init__(self, db_path: str = "netpulse_data.db"):
        self.db_path = str(Path(db_path).resolve())
        self._lock = threading.RLock()
        self._conn = None
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """إرجاع اتصال SQLite دائم ومحمي بقفل لتفادي تسريب الاتصالات وتقليل الحمل على القرص"""
        if self._conn is None:
            conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA temp_store=MEMORY;")
            self._conn = conn
        return self._conn

    def close(self):
        """إغلاق اتصال قاعدة البيانات بأمان عند الخروج"""
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.commit()
                except Exception:
                    pass
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None

    def _init_db(self):
        with self._lock:
            conn = self._get_connection()
            # جدول الاستهلاك اليومي
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_usage (
                    date TEXT PRIMARY KEY,
                    bytes_sent INTEGER DEFAULT 0,
                    bytes_recv INTEGER DEFAULT 0,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            # جدول الاستهلاك بالساعة لتفاصيل أدق
            conn.execute("""
                CREATE TABLE IF NOT EXISTS hourly_usage (
                    date_hour TEXT PRIMARY KEY,
                    bytes_sent INTEGER DEFAULT 0,
                    bytes_recv INTEGER DEFAULT 0
                );
            """)
            # جدول الإعدادات
            conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
            """)
            # جدول استهلاك كل تطبيق باليوم
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_process_usage (
                    date TEXT,
                    process_name TEXT,
                    bytes_sent INTEGER DEFAULT 0,
                    bytes_recv INTEGER DEFAULT 0,
                    PRIMARY KEY (date, process_name)
                );
            """)
            conn.commit()

    def add_usage(self, bytes_sent: int, bytes_recv: int):
        """إضافة استهلاك جديد وتحديث استهلاك اليوم الحالي والساعة الحالية"""
        if bytes_sent <= 0 and bytes_recv <= 0:
            return

        today = datetime.date.today().isoformat()
        current_hour = datetime.datetime.now().strftime("%Y-%m-%d %H:00")

        with self._lock:
            conn = self._get_connection()
            conn.execute("""
                INSERT INTO daily_usage (date, bytes_sent, bytes_recv, last_updated)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(date) DO UPDATE SET
                    bytes_sent = bytes_sent + excluded.bytes_sent,
                    bytes_recv = bytes_recv + excluded.bytes_recv,
                    last_updated = CURRENT_TIMESTAMP;
            """, (today, int(bytes_sent), int(bytes_recv)))

            conn.execute("""
                INSERT INTO hourly_usage (date_hour, bytes_sent, bytes_recv)
                VALUES (?, ?, ?)
                ON CONFLICT(date_hour) DO UPDATE SET
                    bytes_sent = bytes_sent + excluded.bytes_sent,
                    bytes_recv = bytes_recv + excluded.bytes_recv;
            """, (current_hour, int(bytes_sent), int(bytes_recv)))

            conn.commit()

    def get_today_usage(self) -> tuple[int, int, int]:
        """إرجاع استهلاك اليوم الحالي: (bytes_sent, bytes_recv, total_bytes)"""
        today = datetime.date.today().isoformat()
        with self._lock:
            conn = self._get_connection()
            row = conn.execute(
                "SELECT bytes_sent, bytes_recv FROM daily_usage WHERE date = ?", (today,)
            ).fetchone()
            if row:
                sent = row["bytes_sent"]
                recv = row["bytes_recv"]
                return sent, recv, sent + recv
            return 0, 0, 0

    def get_history(self, limit: int = 30) -> list[dict]:
        """إرجاع سجل الاستهلاك اليومي مرتباً من الأحدث للأقدم"""
        with self._lock:
            conn = self._get_connection()
            cursor = conn.execute("""
                SELECT date, bytes_sent, bytes_recv, (bytes_sent + bytes_recv) as total_bytes, last_updated
                FROM daily_usage
                ORDER BY date DESC
                LIMIT ?
            """, (limit,))
            return [
                {
                    "date": row["date"],
                    "bytes_sent": row["bytes_sent"],
                    "bytes_recv": row["bytes_recv"],
                    "total_bytes": row["total_bytes"],
                    "last_updated": row["last_updated"],
                }
                for row in cursor.fetchall()
            ]

    def get_all_time_stats(self) -> dict:
        """إحصائيات الاستهلاك الكلي عبر كل الأيام"""
        with self._lock:
            conn = self._get_connection()
            row = conn.execute("""
                SELECT
                    COALESCE(SUM(bytes_sent), 0) as total_sent,
                    COALESCE(SUM(bytes_recv), 0) as total_recv,
                    COUNT(date) as total_days
                FROM daily_usage
            """).fetchone()
            total_sent = row["total_sent"]
            total_recv = row["total_recv"]
            return {
                "total_sent": total_sent,
                "total_recv": total_recv,
                "total_bytes": total_sent + total_recv,
                "total_days": row["total_days"],
            }

    def clear_history(self):
        """مسح سجل الاستهلاك بالكامل"""
        with self._lock:
            conn = self._get_connection()
            conn.execute("DELETE FROM daily_usage;")
            conn.execute("DELETE FROM hourly_usage;")
            conn.execute("DELETE FROM daily_process_usage;")
            conn.commit()

    def add_process_usage(self, process_name: str, bytes_sent: int, bytes_recv: int):
        """تسجيل استهلاك برنامج محدد لليوم الحالي بشكل تراكمي"""
        if bytes_sent <= 0 and bytes_recv <= 0:
            return
        self.add_process_usage_batch([(process_name, int(bytes_sent), int(bytes_recv))])

    def add_process_usage_batch(self, records: list[tuple[str, int, int]]):
        """تسجيل دفعة من استهلاك البرامج في معاملة واحدة لتحسين الأداء وتقليل الكتابة على القرص"""
        valid = [(name, int(sent), int(recv)) for name, sent, recv in records if sent > 0 or recv > 0]
        if not valid:
            return
        today = datetime.date.today().isoformat()
        with self._lock:
            conn = self._get_connection()
            conn.executemany("""
                INSERT INTO daily_process_usage (date, process_name, bytes_sent, bytes_recv)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(date, process_name) DO UPDATE SET
                    bytes_sent = bytes_sent + excluded.bytes_sent,
                    bytes_recv = bytes_recv + excluded.bytes_recv;
            """, [(today, name, sent, recv) for name, sent, recv in valid])
            conn.commit()

    def get_daily_processes(self, date_str: str = None) -> list[dict]:
        """إرجاع قائمة البرامج واستهلاك كل منها ليوم محدد مرتبة من الأكثر استهلاكاً للأقل"""
        if not date_str:
            date_str = datetime.date.today().isoformat()
        with self._lock:
            conn = self._get_connection()
            cursor = conn.execute("""
                SELECT process_name, bytes_sent, bytes_recv, (bytes_sent + bytes_recv) as total_bytes
                FROM daily_process_usage
                WHERE date = ?
                ORDER BY total_bytes DESC
            """, (date_str,))
            return [
                {
                    "name": r["process_name"],
                    "bytes_sent": r["bytes_sent"],
                    "bytes_recv": r["bytes_recv"],
                    "total_bytes": r["total_bytes"],
                }
                for r in cursor.fetchall()
            ]

    def get_monthly_processes(self, days: int = 30) -> list[dict]:
        """إرجاع قائمة بأكثر البرامج استهلاكاً للنت خلال آخر 30 يوماً مرتبة تنازلياً"""
        cutoff_date = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
        with self._lock:
            conn = self._get_connection()
            cursor = conn.execute("""
                SELECT process_name,
                       COALESCE(SUM(bytes_sent), 0) as total_sent,
                       COALESCE(SUM(bytes_recv), 0) as total_recv,
                       COALESCE(SUM(bytes_sent + bytes_recv), 0) as total_bytes
                FROM daily_process_usage
                WHERE date >= ?
                GROUP BY process_name
                ORDER BY total_bytes DESC
            """, (cutoff_date,))
            return [
                {
                    "name": r["process_name"],
                    "bytes_sent": r["total_sent"],
                    "bytes_recv": r["total_recv"],
                    "total_bytes": r["total_bytes"],
                }
                for r in cursor.fetchall()
            ]

    def reset_today_only(self):
        """تصفير عداد اليوم الحالي فقط مع الاحتفاظ بالأيام السابقة وآخر 30 يوماً محفوظة للأبد"""
        today = datetime.date.today().isoformat()
        with self._lock:
            conn = self._get_connection()
            conn.execute("DELETE FROM daily_usage WHERE date = ?", (today,))
            conn.execute("DELETE FROM daily_process_usage WHERE date = ?", (today,))
            conn.commit()

    def get_setting(self, key: str, default: str = "") -> str:
        """قراءة إعداد من قاعدة البيانات"""
        with self._lock:
            conn = self._get_connection()
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            if row:
                return row["value"]
            return default

    def set_setting(self, key: str, value: str):
        """حفظ إعداد في قاعدة البيانات"""
        with self._lock:
            conn = self._get_connection()
            conn.execute("""
                INSERT INTO settings (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value;
            """, (key, str(value)))
            conn.commit()
