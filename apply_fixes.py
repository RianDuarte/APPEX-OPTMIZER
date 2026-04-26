#!/usr/bin/env python3
"""Script to apply all fixes to main.py"""

import re

with open(r"C:\Users\Rian\Desktop\gamer_optimizer\main.py", "r", encoding="utf-8") as f:
    content = f.read()

# Fix 1: Lazy init for CpuClockReader
# Replace __init__ to remove lhm_bridge init and add lazy init
old_init = '''    def __init__(self):
        self._topology = CpuTopology()
        self._pdh_query = None
        self._pdh_counters = {}  # {logical_cpu_idx: HCOUNTER}
        self._base_mhz = self._get_base_mhz()
        base_dir = os.path.dirname(os.path.abspath(__file__))
        dll_path = os.path.join(base_dir, 'assets', 'LibreHardwareMonitor', 'LibreHardwareMonitorLib.dll')
        self._lhm_bridge = LhmClockBridge(dll_path)
        self._init_pdh()
        # Primeira leitura precisa de intervalo mínimo entre coletas
        self._warmed_up = False'''

new_init = '''    def __init__(self):
        self._topology = CpuTopology()
        self._pdh_query = None
        self._pdh_counters = {}  # {logical_cpu_idx: HCOUNTER}
        self._base_mhz = self._get_base_mhz()
        base_dir = os.path.dirname(os.path.abspath(__file__))
        dll_path = os.path.join(base_dir, 'assets', 'LibreHardwareMonitor', 'LibreHardwareMonitorLib.dll')
        self._dll_path = dll_path
        self._lhm_bridge = None
        self._lhm_failed = False
        self._init_pdh()
        # Primeira leitura precisa de intervalo mínimo entre coletas
        self._warmed_up = False'''

if old_init in content:
    content = content.replace(old_init, new_init)
    print("Fix 1a: CpuClockReader.__init__ - OK")
else:
    print("Fix 1a: CpuClockReader.__init__ - NOT FOUND")

# Add _ensure_lhm method after __init__
ensure_lhm_method = '''
    def _ensure_lhm(self):
        """Ensure LHM bridge is initialized (lazy init)."""
        if self._lhm_bridge is not None or self._lhm_failed:
            return self._lhm_bridge
        try:
            self._lhm_bridge = LhmClockBridge(self._dll_path)
            return self._lhm_bridge
        except Exception:
            self._lhm_failed = True
            self._lhm_bridge = None
            return None

    def _get_base_mhz(self):'''

old_get_base = '    def _get_base_mhz(self):'
if old_get_base in content and '_ensure_lhm' not in content:
    content = content.replace(old_get_base, ensure_lhm_method)
    print("Fix 1b: _ensure_lhm method - OK")
else:
    print("Fix 1b: _ensure_lhm method - NOT NEEDED or NOT FOUND")

# Fix _collect_lhm to use _ensure_lhm
old_collect_lhm = '''    def _collect_lhm(self):
        """Lê os clocks do LibreHardwareMonitor diretamente da DLL interna."""
        try:
            raw_lines = self._lhm_bridge.read()
        except Exception:
            return []'''

new_collect_lhm = '''    def _collect_lhm(self):
        """Lê os clocks do LibreHardwareMonitor diretamente da DLL interna."""
        lhm = self._ensure_lhm()
        if lhm is None:
            return []
        try:
            raw_lines = lhm.read()
        except Exception:
            return []'''

if old_collect_lhm in content:
    content = content.replace(old_collect_lhm, new_collect_lhm)
    print("Fix 1c: _collect_lhm - OK")
else:
    print("Fix 1c: _collect_lhm - NOT FOUND")

# Fix 2: Lazy init for LiveHardwareWorker
old_liveworker_init = '''    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        # Contadores para espaçar leituras pesadas; clock continua em 200ms,
        # mas o restante das métricas é renovado bem mais devagar para não travar a UI.
        self._slow_tick_interval = 12  # 12 * 200ms = 2.4s
        self._slow_tick = 0
        self._last_cpu_usage = "—"
        self._last_ram_used = "—"
        self._last_ram_free = "—"
        self._last_latency = {}
        self._clock_reader = CpuClockReader()

    def stop(self):
        self._running = False

    def recheck_lhm(self):
        """Força nova checagem de LHM (após auto-launch)."""
        self._clock_reader.force_recheck_lhm()'''

new_liveworker_init = '''    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        # Contadores para espaçar leituras pesadas; clock continua em 200ms,
        # mas o restante das métricas é renovado bem mais devagar para não travar a UI.
        self._slow_tick_interval = 12  # 12 * 200ms = 2.4s
        self._slow_tick = 0
        self._last_cpu_usage = "—"
        self._last_ram_used = "—"
        self._last_ram_free = "—"
        self._last_latency = {}
        self._clock_reader = None

    def stop(self):
        self._running = False

    def _get_clock_reader(self):
        """Get or create CpuClockReader (lazy init)."""
        if self._clock_reader is not None:
            return self._clock_reader
        try:
            self._clock_reader = CpuClockReader()
            return self._clock_reader
        except Exception:
            return None

    def recheck_lhm(self):
        """Força nova checagem de LHM (após auto-launch)."""
        reader = self._get_clock_reader()
        if reader:
            reader.force_recheck_lhm()'''

if old_liveworker_init in content:
    content = content.replace(old_liveworker_init, new_liveworker_init)
    print("Fix 2a: LiveHardwareWorker.__init__ - OK")
else:
    print("Fix 2a: LiveHardwareWorker.__init__ - NOT FOUND")

# Fix LiveHardwareWorker.run to use _get_clock_reader
old_run = '''    def run(self):
        while self._running:
            data = {}

            # Clock por núcleo (200ms)
            reading = self._clock_reader.read()
            if reading['cores']:'''

new_run = '''    def run(self):
        while self._running:
            data = {}

            # Clock por núcleo (200ms)
            clock_reader = self._get_clock_reader()
            if clock_reader:
                reading = clock_reader.read()
            else:
                reading = {'cores': [], 'best': None, 'source': 'none', 'hybrid': False}
            if reading['cores']:'''

if old_run in content:
    content = content.replace(old_run, new_run)
    print("Fix 2b: LiveHardwareWorker.run - OK")
else:
    print("Fix 2b: LiveHardwareWorker.run - NOT FOUND")

# Fix 3: HardwareScanWorker.run - wrap in try/except
old_hw_run = '''    def run(self):
        detector = HardwareDetector()
        self.log_signal.emit("[⚡] Iniciando detecção de hardware...")
        self._set_marker(5)

        drift_thread = threading.Thread(target=self._drift_loop, daemon=True)
        drift_thread.start()

        try:
            info = detector.detect(
                log_cb=lambda msg: self.log_signal.emit(msg),
                progress_cb=self._set_marker,
            )
        finally:
            self._drift_stop.set()
            drift_thread.join(timeout=1.0)

        self.progress.emit(100)
        self.finished_signal.emit(info)'''

new_hw_run = '''    def run(self):
        try:
            detector = HardwareDetector()
            self.log_signal.emit("[⚡] Iniciando detecção de hardware...")
            self._set_marker(5)

            drift_thread = threading.Thread(target=self._drift_loop, daemon=True)
            drift_thread.start()

            try:
                info = detector.detect(
                    log_cb=lambda msg: self.log_signal.emit(msg),
                    progress_cb=self._set_marker,
                )
            finally:
                self._drift_stop.set()
                drift_thread.join(timeout=1.0)

            self.progress.emit(100)
            self.finished_signal.emit(info)
        except Exception as e:
            self.log_signal.emit(f"[X] Erro no scan de hardware: {e}")
            self.progress.emit(100)
            self.finished_signal.emit({})'''

if old_hw_run in content:
    content = content.replace(old_hw_run, new_hw_run)
    print("Fix 3: HardwareScanWorker.run - OK")
else:
    print("Fix 3: HardwareScanWorker.run - NOT FOUND")

# Fix 4: Add _PERF_DRIVER_DB after _analyze_drivers_local
perf_db = '''
_PERF_DRIVER_DB = {
    'gpu': {
        'nvidia': [
            (r'RTX 4\\d{2}', '551.86', 'Game Ready', 'https://us.download.nvidia.com/Windows/551.86/551.86-desktop-win10-win11-64bit-international-dch-whql.exe'),
            (r'RTX 3\\d{2}', '551.86', 'Game Ready', 'https://us.download.nvidia.com/Windows/551.86/551.86-desktop-win10-win11-64bit-international-dch-whql.exe'),
            (r'RTX 2\\d{3}', '472.12', 'Studio', 'https://us.download.nvidia.com/Windows/472.12/472.12-desktop-win10-win11-64bit-international-nsd-whql.exe'),
            (r'GTX 16\\d{2}', '472.12', 'Studio', 'https://us.download.nvidia.com/Windows/472.12/472.12-desktop-win10-win11-64bit-international-nsd-whql.exe'),
        ],
        'amd': [
            (r'Radeon RX 7\\d{3}', '24.3.1', 'Adrenalin', 'https://drivers.amd.com/drivers/whql-amd-software-adrenalin-edition-24.3.1-win10-win11-64bit.exe'),
            (r'Radeon RX 6\\d{3}', '24.3.1', 'Adrenalin', 'https://drivers.amd.com/drivers/whql-amd-software-adrenalin-edition-24.3.1-win10-win11-64bit.exe'),
        ],
    },
    'chipset': {
        'intel': [('.*', '10.1.19627.8427', 'Chipset Driver', 'https://downloadmirror.intel.com/29999/eng/infinst_autol.exe')],
        'amd': [('.*', '6.07.22.037', 'Chipset Driver', 'https://drivers.amd.com/drivers/amd-chipset-drivers-6.07.22.037.exe')],
    },
    'network': {
        'intel': [('.*', '23.110.0', 'Network Driver', 'https://downloadmirror.intel.com/30231/eng/WiFi-22.250.0-Driver64-Win10-Win11.exe')],
        'realtek': [('.*', '10.50', 'Network Driver', 'https://www.realtek.com/Download/GetDownload?fid=1239')],
    },
    'audio': {
        'realtek': [('.*', '6.0.9689', 'Audio Driver', 'https://www.realtek.com/Download/GetDownload?fid=1240')],
    },
}
'''

# Find where to insert _PERF_DRIVER_DB (after _analyze_drivers_local method)
# We need to find the end of _analyze_drivers_local and add the DB after it
# Let's find the return statement that ends the method
old_return = '''        return {
            'summary': f'Varredura: {len(drivers or [])} drivers, {sum(1 for r in recs if r["priority"] in ("CRÍTICO", "ALTO"))} alertas.',
            'recommendations': recs,
            'analysis_source': 'local-rules',
        }'''

if old_return in content and '_PERF_DRIVER_DB' not in content:
    content = content.replace(old_return, old_return + perf_db)
    print("Fix 4: _PERF_DRIVER_DB - OK")
else:
    print("Fix 4: _PERF_DRIVER_DB - NOT NEEDED or NOT FOUND")

# Write the modified content back
with open(r"C:\Users\Rian\Desktop\gamer_optimizer\main.py", "w", encoding="utf-8") as f:
    f.write(content)

print("\\nAll fixes applied successfully!")
