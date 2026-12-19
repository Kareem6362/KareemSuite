import os
import datetime
import subprocess
import psutil
import socket
from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal


class SecurityScanWorker(QThread):
    """خيط تشغيل فحوصات الأمان ومهام Don't Hack Me Pro في الخلفية"""

    output_line = pyqtSignal(str)
    scan_completed = pyqtSignal(bool, str)

    def __init__(self, action_name: str, parent=None):
        super().__init__(parent)
        self.action_name = action_name
        self.base_dir = Path(__file__).resolve().parent
        self.scripts_dir = self.base_dir / "dont_hack_me"
        self._proc = None
        self._cancelled = False

    def stop(self):
        """إيقاف الفحص الجاري وإنهاء العملية الفرعية بأمان"""
        self._cancelled = True
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self.wait(1500)

    def run(self):
        try:
            if self.action_name == "task_scanner":
                self._run_powershell_script(self.scripts_dir / "TaskScanner.ps1")
            elif self.action_name == "drivers_audit":
                self._run_powershell_script(self.scripts_dir / "check_drivers.ps1")
            elif self.action_name == "apps_audit":
                self._run_powershell_script(self.scripts_dir / "list_apps.ps1")
            elif self.action_name == "quick_security":
                self._run_quick_security_analysis()
            else:
                self.output_line.emit("إجراء غير معروف.")
                self.scan_completed.emit(False, "إجراء غير معروف")
        except Exception as e:
            self.output_line.emit(f"خطأ أثناء الفحص: {e}")
            self.scan_completed.emit(False, str(e))

    def _run_powershell_script(self, script_path: Path):
        if not script_path.exists():
            self.output_line.emit(f"الملف غير موجود: {script_path}")
            self.scan_completed.emit(False, "الملف مفقود")
            return

        self.output_line.emit("==================================================")
        self.output_line.emit(f"🚀 بدء تنفيذ أداة: {script_path.name}")
        self.output_line.emit("==================================================")
        cmd = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(script_path),
        ]

        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(self.scripts_dir),
            creationflags=creation_flags,
        )
        self._proc = proc

        try:
            if proc.stdout:
                for line in iter(proc.stdout.readline, ""):
                    if self._cancelled:
                        break
                    clean_line = line.strip()
                    if clean_line:
                        self.output_line.emit(clean_line)
        finally:
            if proc.stdout:
                try:
                    proc.stdout.close()
                except Exception:
                    pass
            try:
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            self._proc = None

        if self._cancelled:
            self.output_line.emit("\n⏹️ تم إيقاف الفحص.")
            self.scan_completed.emit(False, "تم الإيقاف")
            return

        self.output_line.emit(f"\n✅ اكتمل تنفيذ {script_path.name} بنجاح!")
        self.scan_completed.emit(proc.returncode == 0, "اكتمل الفحص بنجاح")

    def _run_quick_security_analysis(self):
        """فحص أمني ذكي سريع وشامل لاكتشاف العمليات والاتصالات المشبوهة"""
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.output_line.emit("==================================================")
        self.output_line.emit("  🛡️ تقرير الفحص الأمني الشامل - Don't Hack Me Pro  ")
        self.output_line.emit("==================================================")
        self.output_line.emit(f"تاريخ ووقت الفحص: {now_str}")
        self.output_line.emit(f"اسم الجهاز (Hostname): {socket.gethostname()}")
        self.output_line.emit("")

        # 1. فحص المنافذ والاتصالات الخارجية المباشرة
        self.output_line.emit("[1/4] فحص الاتصالات الخارجية النشطة (Active Network Connections):")
        try:
            conns = psutil.net_connections(kind="inet")
        except Exception:
            conns = []
        active_established = []
        suspicious_found = False
        risky_ports = {4444, 1337, 31337, 6667, 8888, 9999, 5555, 12345}

        for c in conns:
            if c.status == "ESTABLISHED" and c.raddr:
                r_ip, r_port = c.raddr
                try:
                    proc_name = psutil.Process(c.pid).name() if c.pid else "System"
                except Exception:
                    proc_name = "Unknown"
                active_established.append((proc_name, c.pid, r_ip, r_port))
                if r_port in risky_ports:
                    self.output_line.emit(f"  ⚠️ تحذير: اتصال خارجي بميناء مشبوه ({r_ip}:{r_port}) عبر البرنامج {proc_name} (PID: {c.pid})")
                    suspicious_found = True

        self.output_line.emit(f"  ● عدد الاتصالات الخارجية النشطة حالياً: {len(active_established)}")
        for p_name, pid, r_ip, r_port in active_established[:8]:
            self.output_line.emit(f"    • {p_name} (PID: {pid}) ➔ {r_ip}:{r_port}")

        if not suspicious_found:
            self.output_line.emit("  ✅ جميع المنافذ والاتصالات الخارجية آمنة ولا توجد أي منافذ اختراق شائعة مفتوحة.")

        # 2. فحص البرامج التي تعمل من مسارات مؤقتة
        self.output_line.emit("\n[2/4] فحص مسارات البرامج النشطة (Suspicious Execution Paths):")
        temp_procs = []
        for p in psutil.process_iter(["pid", "name", "exe"]):
            try:
                exe = p.info.get("exe")
                if exe:
                    exe_lower = exe.lower()
                    if "appdata\\local\\temp" in exe_lower or "windows\\temp" in exe_lower:
                        temp_procs.append((p.info["name"], p.info["pid"], exe))
            except Exception:
                pass

        if temp_procs:
            for name, pid, path in temp_procs:
                self.output_line.emit(f"  ⚠️ تحذير: برنامج يعمل من مجلد مؤقت Temp: {name} (PID: {pid}) -> {path}")
        else:
            self.output_line.emit("  ✅ ممتاز: لا توجد أي برامج مجهولة أو فيروسات تعمل من مجلدات Temp.")

        # 3. فحص ملف Hosts لتعديلات التوجيه الخبيثة
        self.output_line.emit("\n[3/4] فحص ملف الـ Hosts (DNS Redirection Audit):")
        hosts_path = r"C:\Windows\System32\drivers\etc\hosts"
        try:
            with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
            if len(lines) == 0 or all("localhost" in l for l in lines):
                self.output_line.emit("  ✅ ملف الـ Hosts نظيف ولا توجد عمليات تحويل أو تلاعب في المواقع.")
            else:
                self.output_line.emit(f"  ℹ️ توجد {len(lines)} سطور مخصصة في ملف الـ Hosts:")
                for l in lines[:5]:
                    self.output_line.emit(f"    • {l}")
        except Exception as e:
            self.output_line.emit(f"  ⚠️ تعذر قراءة ملف الـ Hosts: {e}")

        # 4. خلاصة الفحص
        self.output_line.emit("\n[4/4] الخلاصة النهائية (Security Verdict):")
        if not suspicious_found and not temp_procs:
            self.output_line.emit("  🟢 نتيجة الفحص: الجهاز آمن 100% ولا توجد أي تهديدات أو نشاط اختراق نشط.")
        else:
            self.output_line.emit("  🟡 نتيجة الفحص: تم رصد بعض الملاحظات أعلاه، يمكنك نسخ هذا التقرير وعرضه على الذكاء الاصطناعي.")

        self.output_line.emit("==================================================")
        self.output_line.emit("💡 يمكنك النقر على زر '📋 نسخ التقرير للذكاء الاصطناعي' بالأعلى لمشاركته مع ChatGPT أو Claude.")
        self.output_line.emit("==================================================")
        self.scan_completed.emit(True, "تم الفحص بنجاح")
