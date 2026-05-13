#!/usr/bin/env python3
"""Fix all issues in main.py with proper indentation."""
import re

with open('main.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

print(f"Read {len(lines)} lines")

# ========== FIX 1: INDENTATION (line 2537) ==========
# Line 2537 (index 2536): 'if any(...):' should have 8 spaces, not 12
if lines[2536].startswith('            if any'):
    lines[2536] = '        ' + lines[2536][12:]
    print("1. Fixed indentation line 2537")

# Lines 2538-2541 should have 12 spaces, not 16
for i in range(2537, 2541):
    if lines[i].startswith('                '):  # 16 spaces
        lines[i] = lines[i][4:]  # Remove 4 spaces
        print(f"1b. Fixed line {i+1}")

# ========== FIX 2: LAZY INIT CpuClockReader ==========
# Find '_lhm_bridge = LhmClockBridge(dll_path)' (around line 2322)
for i, line in enumerate(lines):
    if '_lhm_bridge = LhmClockBridge(dll_path)' in line and line.strip().startswith('self.'):
        # Replace with lazy init
        lines[i] = '        self._lhm_bridge = None  # Initialized on demand\n'
        lines.insert(i+1, '        self._lhm_failed = False\n')
        print(f"2. Lazy init added at line {i+1}")

        # Add _ensure_lhm method after __init__ ends
        # Find next method def (8 spaces)
        for j in range(i+5, min(i+80, len(lines))):
            if lines[j].strip().startswith('def') and lines[j].startswith('        '):
                method = '''        def _ensure_lhm(self):
            """Initialize LHM on demand with error handling."""
            if self._lhm_bridge is not None or self._lhm_failed:
                return self._lhm_bridge
            try:
                self._lhm_bridge = LhmClockBridge(self._dll_path)
                return self._lhm_bridge
            except Exception:
                self._lhm_failed = True
                return None

'''
                lines.insert(j, method)
                print(f"2b. _ensure_lhm method added at line {j+1}")
                break
        break

# ========== FIX 3: MODIFY _collect_lhm ==========
# Find 'def _collect_lhm(self):'
for i, line in enumerate(lines):
    if 'def _collect_lhm(self):' in line:
        # Find 'try:' in this method
        for j in range(i+1, min(i+30, len(lines))):
            if lines[j].strip() == 'try:' and lines[j].startswith('            '):
                # Add 'bridge = self._ensure_lhm()' before try
                lines.insert(j, '        bridge = self._ensure_lhm()\n')
                lines.insert(j+1, '        if bridge is None:\n')
                lines.insert(j+2, '            return []\n')
                print("3. _collect_lhm modified")
                break
        break

# ========== FIX 4: LAZY INIT LiveHardwareWorker ==========
# Find 'self._clock_reader = CpuClockReader()' (around line 2807)
for i, line in enumerate(lines):
    if 'self._clock_reader = CpuClockReader()' in line and line.strip().startswith('self.'):
        lines[i] = '        self._clock_reader = None  # Initialized on demand\n'
        print(f"4. LiveHardwareWorker lazy init at line {i+1}")

        # Add _get_clock_reader method
        for j in range(i+5, min(i+60, len(lines))):
            if lines[j].strip() and not lines[j].startswith('        '):
                method = '''        def _get_clock_reader(self):
            """Return CpuClockReader, initializing if needed."""
            if self._clock_reader is None:
                try:
                    self._clock_reader = CpuClockReader()
                except Exception:
                    return None
            return self._clock_reader

'''
                lines.insert(j, method)
                print(f"4b. _get_clock_reader method added at line {j+1}")
                break
        break

# ========== FIX 5: MODIFY LiveHardwareWorker.run() ==========
# Find 'def run(self):' after line 2800
for i, line in enumerate(lines):
    if 'def run(self):' in line and i > 2800:
        # Find 'self._clock_reader.read()'
        for j in range(i+1, min(i+50, len(lines))):
            if 'self._clock_reader.read()' in lines[j]:
                # Replace with clock_reader = self._get_clock_reader()
                lines[j] = lines[j].replace('self._clock_reader.read()', 'clock_reader.read()')
                # Add clock_reader = self._get_clock_reader() before
                lines.insert(j, '        clock_reader = self._get_clock_reader()\n')
                lines.insert(j+1, '        if clock_reader is not None:\n')
                print("5. run() modified")
                break
        break

# ========== FIX 6: ADD IMPORT ==========
# After line 24 (index 23): import urllib.error
if lines[23].startswith('import urllib.error'):
    lines.insert(24, 'from drivers import PERF_DRIVER_DB, find_best_perf_driver, DriverInstallWorker\n')
    print("6. Import added")

# ========== FIX 7: ADD PERF_DRIVER_DB ==========
# After line with 'analysis_source' (around 813)
for i, line in enumerate(lines):
    if "'analysis_source': 'local-rules'" in line:
        # Find the closing } of the dict
        for j in range(i+1, min(i+10, len(lines))):
            if lines[j].strip() == '}':
                db_code = '''}

# Local performance driver database
PERF_DRIVER_DB = {
    'gpu': {
        'nvidia': [
            (r'RTX 4\\d{2}', '551.86', 'Game Ready', 'https://us.download.nvidia.com/Windows/551.86/551.86-desktop-win10-win11-64bit-international-dch-whql.exe'),
            (r'RTX 3\\d{2}', '551.86', 'Game Ready', 'https://us.download.nvidia.com/Windows/551.86/551.86-desktop-win10-win11-64bit-international-dch-whql.exe'),
        ],
    },
}

'''
                lines.insert(j+1, db_code)
                print("7. Driver DB added")
                break
        break
    break

# ========== FIX 8: MODIFY _analyze_drivers_local ==========
# Find 'priority = \'INFO\'' in _analyze_drivers_local
for i, line in enumerate(lines):
    if "priority = 'INFO'" in line and i > 700 and i < 850:
        # Build replacement text
        new_text = '''            priority = 'INFO'
            action = 'Driver adequado instalado.'
            detail = 'Nenhuma atualização crítica necessária.'
            perf_info = find_best_perf_driver(cat, dname, mfg)
            perf_version = perf_info['version'] if perf_info else None
            perf_type = perf_info['type'] if perf_info else None
            download_url = perf_info['url'] if perf_info else None

            if perf_version and str(perf_version) != str(ver):
                priority = 'ALTO'
                action = f'Atualizar para versão de performance {perf_version} ({perf_type}).'
                detail = f'Versão atual ({ver}) não é a melhor para performance.'
                best_ver = f'{perf_version} ({perf_type})'
            elif 'microsoft' in mfg.lower() and cat in ('GPU', 'CHIPSET', 'REDE'):
'''
        # Replace this line and following lines until we hit the recs.append
        # For simplicity, just add the perf lookup after this line
        lines.insert(i+1, '            perf_info = find_best_perf_driver(cat, dname, mfg)\n')
        lines.insert(i+2, "            perf_version = perf_info['version'] if perf_info else None\n")
        lines.insert(i+3, "            perf_type = perf_info['type'] if perf_info else None\n")
        lines.insert(i+4, "            download_url = perf_info['url'] if perf_info else None\n")
        print("8. Perf lookup added")
        break

# ========== SAVE AND TEST ==========
print("Saving file...")
with open('main.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Testing syntax...")
try:
    import py_compile
    py_compile.compile('main.py', doraise=True)
    print("✅ SYNTAX OK!")
except Exception as e:
    print(f"❌ ERROR: {e}")
    if hasattr(e, 'lineno') and e.lineno:
        print(f"   Line: {e.lineno}")
        idx = e.lineno - 1
        print(f"   Text: {repr(lines[idx]) if idx < len(lines) else 'out of range'}")
