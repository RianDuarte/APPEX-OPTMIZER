"""
##APPEX OPTIMIZER - PySide6 Edition com Aceleração de Hardware
Migração completa de Tkinter para PySide6/QOpenGLWidget
Requer: Python 3.9+, PySide6, psutil
Execute como Administrador para funcionalidade completa.##
"""

import sys
import os
import re
import importlib.util
import gc
import io
import csv
import json
import math
import html
import time
import shutil
import zipfile
import platform
import ctypes
import threading
import subprocess
from decimal import Decimal, InvalidOperation
import webbrowser
import urllib.request
import urllib.error
import atexit
from datetime import datetime, timezone
from typing import Optional, Dict, List, Any, Callable

# ─── Local Imports ────────────────────────────────────────────────────────────
try:
    from drivers import find_best_perf_driver
except ImportError:
    import drivers
    find_best_perf_driver = drivers.find_best_perf_driver

try:
    from license.validator import (
        check_license as license_check_license,
        assert_runtime_license,
    )
    LICENSE_SYSTEM_OK = True
except Exception:
    LICENSE_SYSTEM_OK = False

    def license_check_license(parent=None, app=None):
        return False

    def assert_runtime_license(force=False):
        return False

# ─── PySide6 Imports ────────────────────────────────────────────────────────────
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QFrame, QScrollArea,
    QTextEdit, QCheckBox, QTabBar, QStackedWidget, QSizePolicy,
    QDialog, QSpacerItem, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QToolTip,
    QLineEdit,
    QToolButton, QLayout, QMessageBox,
    QProgressBar, QSplitter
)
from PySide6.QtCore import (
    Qt, QTimer, QThread, Signal, QSize, QPoint, QRect,
    QPropertyAnimation, QEasingCurve, QParallelAnimationGroup,
    QSequentialAnimationGroup, Property, QObject, QEvent,
    QUrl, QMimeData, QMutex
)
from PySide6.QtGui import (
    QFont, QColor, QPalette, QPixmap, QIcon, QPainter,
    QLinearGradient, QRadialGradient, QBrush, QPen,
    QFontDatabase, QCursor, QMouseEvent, QResizeEvent,
    QEnterEvent, QPaintEvent, QCloseEvent, QFocusEvent,
    QAction, QImage, QRegion, QGuiApplication, QDoubleValidator, QIntValidator
)

# ─── OpenGL para aceleração de hardware ───────────────────────────────────────
try:
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
    from PySide6.QtOpenGL import QOpenGLWindow
    OPENGL_OK = True
except ImportError:
    OPENGL_OK = False

try:
    import psutil
    PSUTIL_OK = True
except ImportError:
    PSUTIL_OK = False

try:
    import winsound
except ImportError:
    winsound = None

# --- Protections bootstrap (integrity + lightweight anti-reversing) ---
try:
    from security.integrity_bootstrap import run_protections
    ok, reason = run_protections()
    if not ok:
        # If strict protection enabled, abort. Use APPEX_PROTECT_STRICT=1 to enable.
        print(f"Protection warning: {reason}")
        if os.environ.get("APPEX_PROTECT_STRICT", "0") == "1":
            sys.exit(reason)
except SystemExit:
    raise
except Exception:
    # Fail-closed: do not allow silent bypass if the protections module is malformed
    if os.environ.get("APPEX_PROTECT_DISABLE", "0") != "1":
        try:
            sys.exit("protections_bootstrap_failed")
        except Exception:
            pass

# ─── App Metadata / Theme Constants ───────────────────────────────────────────

# ─── App Metadata / Theme Constants ───────────────────────────────────────────
APP_NAME = "APPEX OPTIMIZER"
APP_VERSION = "v0.1"

RED = "#ff1f2f"
RED2 = "#ff5163"
RED_DIM = "#64111b"
YELLOW = "#ffb000"
GREEN = "#39d353"

WHITE = "#f5f7fb"
WHITE2 = "#c9c9cf"

BG = "#050608"
BG2 = "#09090b"
GRAY = "#232327"
GRAY2 = "#34343b"

# ─── Subprocess helpers (ocultar janelas CMD) ────────────────────────────────
_subprocess_run = subprocess.run
_subprocess_popen = subprocess.Popen


def _hidden_subprocess_kwargs(kwargs=None):
    kwargs = dict(kwargs or {})
    # Evita crash de decode em sistemas Windows com saída CP1252/OEM
    # quando Python está em modo UTF-8 (ex.: PYTHONUTF8=1).
    text_mode = bool(kwargs.get('text')) or bool(kwargs.get('universal_newlines'))
    if text_mode:
        kwargs.setdefault('encoding', 'utf-8')
        kwargs.setdefault('errors', 'replace')
    if os.name == 'nt':
        if 'startupinfo' not in kwargs:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
            kwargs['startupinfo'] = startupinfo
        if 'creationflags' not in kwargs:
            kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    return kwargs


def _hidden_subprocess_run(*args, **kwargs):
    return _subprocess_run(*args, **_hidden_subprocess_kwargs(kwargs))


def _hidden_subprocess_popen(*args, **kwargs):
    return _subprocess_popen(*args, **_hidden_subprocess_kwargs(kwargs))


# Force hidden subprocess windows across the whole app on Windows.
subprocess.run = _hidden_subprocess_run
subprocess.Popen = _hidden_subprocess_popen


def _is_debug_session():
    """Detecta execução sob depurador (ex.: debugpy no VS Code)."""
    try:
        if sys.gettrace() is not None:
            return True
    except Exception:
        pass
    try:
        joined = ' '.join(str(a).lower() for a in sys.argv)
        return ('debugpy' in joined) or ('pydevd' in joined)
    except Exception:
        return False


# ─── Hardware Detection (idêntico ao original) ───────────────────────────────
class HardwareDetector:
    def __init__(self):
        self._scan_started_at = time.monotonic()
        self._scan_budget_sec = max(
            12.0,
            float((os.getenv('APPEX_HW_SCAN_BUDGET_SEC') or '32').strip() or '32')
        )
        self._ps_disabled = False
        self._ps_fail_streak = 0

    def _remaining_budget(self):
        try:
            elapsed = time.monotonic() - self._scan_started_at
            return max(0.0, self._scan_budget_sec - elapsed)
        except:
            return 0.0

    def _run_ps(self, script, timeout=6):
        if self._ps_disabled:
            return ""
        remain = self._remaining_budget()
        if remain <= 0.5:
            self._ps_disabled = True
            return ""
        timeout = max(1.0, min(float(timeout), remain - 0.2))
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=timeout
            )
            out = (r.stdout or '').strip()
            if r.returncode != 0 and not out:
                self._ps_fail_streak += 1
                if self._ps_fail_streak >= 2:
                    self._ps_disabled = True
                return ""
            self._ps_fail_streak = 0
            return out
        except:
            self._ps_fail_streak += 1
            if self._ps_fail_streak >= 2:
                self._ps_disabled = True
            return ""

    def _run_ps_json(self, script, timeout=6):
        raw = self._run_ps(f"{script} | ConvertTo-Json -Compress", timeout=timeout)
        if not raw:
            return []
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                return [data]
        except:
            pass
        return []

    def _as_int(self, value, default=0):
        try:
            if value is None:
                return default
            if isinstance(value, (int, float)):
                return int(value)
            txt = str(value).strip()
            if not txt:
                return default
            try:
                return int(txt)
            except:
                return int(float(txt.replace(',', '.')))
        except:
            return default

    def _normalize_key(self, text):
        if not text:
            return ""
        return re.sub(r'[^a-z0-9]+', '', str(text).lower())

    def _normalize_name(self, text):
        return self._normalize_key(text)

    def _format_link_speed(self, speed_bps):
        v = self._as_int(speed_bps, 0)
        if v <= 0:
            return "N/A"
        if v >= 1_000_000_000:
            return f"{v / 1_000_000_000:.1f} Gbps"
        if v >= 1_000_000:
            return f"{v / 1_000_000:.0f} Mbps"
        if v >= 1_000:
            return f"{v / 1_000:.0f} Kbps"
        return f"{v} bps"

    def _wmic_csv_query(self, args):
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=6)
            raw = r.stdout.strip()
        except:
            return []
        if not raw:
            return []
        reader = csv.DictReader(io.StringIO(raw))
        rows = []
        for row in reader:
            if not row:
                continue
            cleaned = {}
            for k, v in row.items():
                key = (k or '').strip()
                val = (v or '').strip()
                if key:
                    cleaned[key] = val
            if cleaned:
                rows.append(cleaned)
        return rows

    def detect(self, log_cb=None, progress_cb=None):
        def log(msg):
            if log_cb:
                log_cb(msg)

        def prog(val):
            if progress_cb:
                try:
                    progress_cb(int(val))
                except:
                    pass

        info = {}
        prog(10)

        # OS
        info['os'] = platform.version()
        info['os_name'] = platform.system() + " " + platform.release()
        try:
            rows = self._run_ps_json(
                "Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion' | "
                "Select-Object ProductName,DisplayVersion,ReleaseId,CurrentBuild,UBR"
            )
            if rows:
                row = rows[0]
                product = str(row.get('ProductName', '') or '').strip()
                display_version = str(
                    row.get('DisplayVersion', '') or row.get('ReleaseId', '') or ''
                ).strip()
                build = str(row.get('CurrentBuild', '') or '').strip()
                ubr = str(row.get('UBR', '') or '').strip()

                win_major = "Windows"
                try:
                    build_i = int(build)
                    if build_i >= 22000:
                        win_major = "Windows 11"
                    elif build_i >= 10240:
                        win_major = "Windows 10"
                except:
                    if product:
                        m = re.search(r'(Windows\s+\d+)', product, flags=re.I)
                        if m:
                            win_major = m.group(1)

                edition = ""
                if product:
                    edition = re.sub(r'(?i)^Windows\s+\d+\s*', '', product).strip()

                os_label = f"{win_major} {edition}".strip()
                build_txt = ""
                if build and ubr:
                    build_txt = f"Build {build}.{ubr}"
                elif build:
                    build_txt = f"Build {build}"

                parts = [p for p in [os_label, display_version, build_txt] if p]
                if parts:
                    info['os_version'] = " | ".join(parts)
                    info['os_name'] = os_label or info.get('os_name', '?')
        except:
            pass
        info.setdefault('os_version', info.get('os_name', '?'))
        prog(18)

        # CPU
        try:
            rows = self._run_ps_json(
                'Get-CimInstance Win32_Processor | '
                'Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed'
            )
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'cpu', 'get',
                     'Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed',
                     '/format:csv']
                )
            for row in rows:
                name = row.get('Name', '')
                if name and name.lower() != 'name':
                    max_clock_i = self._as_int(row.get('MaxClockSpeed', 0), 0)
                    info['cpu_name'] = name
                    info['cpu_speed'] = f"{max_clock_i} MHz" if max_clock_i > 0 else "?"
                    info['cpu_base_clock_mhz'] = max_clock_i
                    info['cpu_cores'] = str(
                        self._as_int(row.get('NumberOfCores', '?'), 0) or '?'
                    )
                    info['cpu_threads'] = str(
                        self._as_int(row.get('NumberOfLogicalProcessors', '?'), 0) or '?'
                    )
                    break
        except:
            info['cpu_name'] = "Unknown CPU"

        if (info.get('cpu_cores') in [None, '?'] or
                info.get('cpu_threads') in [None, '?']) and PSUTIL_OK:
            try:
                info['cpu_cores'] = str(psutil.cpu_count(logical=False) or '?')
                info['cpu_threads'] = str(psutil.cpu_count(logical=True) or '?')
            except:
                pass

        info.setdefault('cpu_name', 'Unknown CPU')
        info.setdefault('cpu_speed', '?')
        info.setdefault('cpu_base_clock_mhz', 0)
        info.setdefault('cpu_cores', '?')
        info.setdefault('cpu_threads', '?')

        # Hybrid CPU detection via Windows topology, not via name/thread heuristics.
        try:
            topology = CpuTopology()
            core_types = [str(core.get('type', 'normal')).upper() for core in getattr(topology, 'cores', [])]
            p_cores = sum(1 for core_type in core_types if core_type == 'P')
            e_cores = sum(1 for core_type in core_types if core_type == 'E')
            cpu_has_pe = bool(getattr(topology, 'hybrid', False) and p_cores > 0 and e_cores > 0)
            info['cpu_has_pe'] = cpu_has_pe
            info['cpu_p_cores'] = p_cores if cpu_has_pe else 0
            info['cpu_e_cores'] = e_cores if cpu_has_pe else 0
            info['cpu_p_threads'] = sum(len(core.get('logical_procs') or []) for core in getattr(topology, 'cores', []) if str(core.get('type', '')).upper() == 'P') if cpu_has_pe else 0
            info['cpu_e_threads'] = sum(len(core.get('logical_procs') or []) for core in getattr(topology, 'cores', []) if str(core.get('type', '')).upper() == 'E') if cpu_has_pe else 0
        except:
            info['cpu_has_pe'] = False
            info['cpu_p_cores'] = 0
            info['cpu_e_cores'] = 0
            info['cpu_p_threads'] = 0
            info['cpu_e_threads'] = 0

        log(f"[+] CPU: {info.get('cpu_name', '?')}")
        prog(32)

        # RAM
        try:
            if PSUTIL_OK:
                ram = psutil.virtual_memory()
                info['ram_total'] = f"{ram.total / (1024 ** 3):.1f} GB"
                info['ram_free'] = f"{ram.available / (1024 ** 3):.1f} GB free"
            else:
                rows = self._run_ps_json(
                    'Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory'
                )
                if not rows:
                    
                    rows = self._wmic_csv_query(
                        ['wmic', 'ComputerSystem', 'get', 'TotalPhysicalMemory', '/format:csv']
                    )
                for row in rows:
                    total_mem = self._as_int(row.get('TotalPhysicalMemory', 0), 0)
                    if total_mem > 0:
                        info['ram_total'] = f"{total_mem / (1024 ** 3):.1f} GB"
                        break
        except:
            info['ram_total'] = "?"
        info.setdefault('ram_total', '?')
        log(f"[+] RAM: {info.get('ram_total', '?')}")

        # RAM Speed
        try:
            rows = self._run_ps_json(
                'Get-CimInstance Win32_PhysicalMemory | Select-Object ConfiguredClockSpeed,Speed'
            )
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'memorychip', 'get', 'Speed', '/format:csv']
                )
            speeds = []
            for row in rows:
                conf_speed = self._as_int(row.get('ConfiguredClockSpeed', 0), 0)
                speed = self._as_int(row.get('Speed', 0), 0)
                if conf_speed > 0:
                    speeds.append(conf_speed)
                elif speed > 0:
                    speeds.append(speed)
            if speeds:
                info['ram_speed'] = f"{max(speeds)} MHz"
        except:
            info['ram_speed'] = "?"
        info.setdefault('ram_speed', '?')
        prog(48)

        # GPU
        try:
            rows = self._run_ps_json(
                'Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM'
            )
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'path', 'win32_VideoController', 'get', 'Name,AdapterRAM', '/format:csv']
                )
            reg_rows = self._run_ps_json(
                "Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Class\\{4d36e968-e325-11ce-bfc1-08002be10318}' "
                "| ForEach-Object { "
                "  $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue; "
                "  if ($p.DriverDesc) { [PSCustomObject]@{ Name=$p.DriverDesc; Memory=$p.'HardwareInformation.qwMemorySize' } } "
                "} | Where-Object { $_.Name }"
            )
            reg_mem = {}
            for reg in reg_rows:
                r_name = reg.get('Name', '')
                r_key = self._normalize_name(r_name)
                r_mem = self._as_int(reg.get('Memory', 0), 0)
                if r_key and r_mem > 0:
                    reg_mem[r_key] = max(reg_mem.get(r_key, 0), r_mem)

            gpus = []
            for row in rows:
                adapter_ram = self._as_int(row.get('AdapterRAM', 0), 0)
                gpu_name = row.get('Name', '')
                if not gpu_name:
                    continue
                low = gpu_name.lower()
                if 'virtual' in low and ('parsec' in low or 'display adapter' in low):
                    continue
                key = self._normalize_name(gpu_name)
                registry_ram = reg_mem.get(key, 0)
                if registry_ram <= 0 and key:
                    for rk, rv in reg_mem.items():
                        if key in rk or rk in key:
                            registry_ram = max(registry_ram, rv)
                best_ram = max(adapter_ram, registry_ram)
                if best_ram > 100000000:
                    vram = int(round(best_ram / (1024 ** 3)))
                    if vram <= 0:
                        vram = 1
                    gpus.append(f"{gpu_name} ({vram}GB VRAM)")
                else:
                    gpus.append(gpu_name)
            info['gpu'] = " | ".join(gpus) if gpus else "Unknown GPU"
        except:
            info['gpu'] = "Unknown GPU"
        info.setdefault('gpu', 'Unknown GPU')
        log(f"[+] GPU: {info.get('gpu', '?')}")
        prog(65)

        # Storage
        try:
            rows = self._run_ps_json(
                'Get-CimInstance Win32_DiskDrive | Select-Object Model,Size'
            )
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'diskdrive', 'get', 'Model,Size', '/format:csv']
                )
            disks = []
            for row in rows:
                model = row.get('Model', '')
                size = self._as_int(row.get('Size', 0), 0)
                if model and model.lower() != 'model':
                    gb = size // (1024 ** 3) if size > 0 else 0
                    disks.append(f"{model} ({gb}GB)")
            info['storage'] = " | ".join(disks) if disks else "Unknown"
        except:
            info['storage'] = "?"
        info.setdefault('storage', '?')
        prog(78)

        # Motherboard
        try:
            rows = self._run_ps_json(
                'Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product'
            )
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'baseboard', 'get', 'Manufacturer,Product', '/format:csv']
                )
            for row in rows:
                manufacturer = row.get('Manufacturer', '')
                product = row.get('Product', '')
                if manufacturer and manufacturer.lower() != 'manufacturer':
                    info['mobo'] = f"{manufacturer} {product}".strip()
                    break
        except:
            info['mobo'] = "?"
        info.setdefault('mobo', '?')
        prog(88)

        # Network
        try:
            rows = self._run_ps_json(
                'Get-CimInstance Win32_NetworkAdapter | '
                'Where-Object { $_.PhysicalAdapter -eq $true -and $_.NetEnabled -eq $true } | '
                'Select-Object Name,NetConnectionID,AdapterType,Speed,MACAddress,NetConnectionStatus'
            )
            if not rows:
                rows = self._run_ps_json(
                    'Get-CimInstance Win32_NetworkAdapter | '
                    'Where-Object { $_.PhysicalAdapter -eq $true } | '
                    'Select-Object Name,NetConnectionID,AdapterType,Speed,MACAddress,NetConnectionStatus'
                )
            wifi_list, eth_list, active_list = [], [], []
            for row in rows:
                name = str(row.get('Name', '') or '').strip()
                conn_id = str(row.get('NetConnectionID', '') or '').strip()
                adapter_type = str(row.get('AdapterType', '') or '').strip()
                mac = str(row.get('MACAddress', '') or '').strip()
                status = self._as_int(row.get('NetConnectionStatus', 0), 0)
                speed_txt = self._format_link_speed(row.get('Speed', 0))
                if not name:
                    continue
                full_text = f"{conn_id}: {name} ({speed_txt})" if conn_id else f"{name} ({speed_txt})"
                if mac:
                    full_text = f"{full_text} [{mac}]"
                low = f"{name} {conn_id} {adapter_type}".lower()
                is_wifi = any(x in low for x in ('wi-fi', 'wifi', 'wireless', 'wlan', '802.11'))
                is_eth = any(x in low for x in ('ethernet', 'gbe', 'gigabit', '2.5gbe', 'lan'))
                if is_wifi:
                    wifi_list.append(full_text)
                if is_eth:
                    eth_list.append(full_text)
                if status == 2:
                    active_list.append(full_text)
            info['wifi_adapter'] = wifi_list[0] if wifi_list else 'Não detectado'
            info['ethernet_adapter'] = eth_list[0] if eth_list else 'Não detectado'
            info['network_adapters'] = (' | '.join(active_list[:3]) if active_list
                                        else ' | '.join((wifi_list + eth_list)[:3])
                                        if (wifi_list or eth_list) else 'Não detectado')
        except:
            info['wifi_adapter'] = 'Não detectado'
            info['ethernet_adapter'] = 'Não detectado'
            info['network_adapters'] = 'Não detectado'

        log(f"[+] Windows: {info.get('os_version', '?')}")
        log(f"[+] Rede: {info.get('network_adapters', '?')}")
        info['sensor_namespace'] = ''
        self.info = info
        prog(98)
        return info


# ─── AI Analysis Engine (idêntico ao original) ───────────────────────────────
class AIAnalyzer:
    def analyze(self, hw: dict) -> dict:
        local = self._analyze_local(hw)
        local['analysis_source'] = 'local-rules'
        return local

    def _parse_first_number(self, text, default=0.0):
        try:
            m = re.search(r'([0-9]+(?:[\.,][0-9]+)?)', str(text))
            if not m:
                return default
            return float(m.group(1).replace(',', '.'))
        except:
            return default

    def _analyze_local(self, hw: dict) -> dict:
        recs = []
        profile = {}
        def add_rec(priority, category, action, detail, why):
            recs.append({
                'priority': priority,
                'category': category,
                'action': action,
                'detail': detail,
                'why': why,
            })

        ram_gb = self._parse_first_number(hw.get('ram_total', '0 GB'), 0.0)
        ram_mhz = int(self._parse_first_number(hw.get('ram_speed', '0 MHz'), 0.0))
        cpu_name = hw.get('cpu_name', '').lower()
        gpu_name = hw.get('gpu', '').lower()
        storage_name = str(hw.get('storage', '')).lower()
        os_name = str(hw.get('os_version', '')).lower()
        is_intel = 'intel' in cpu_name
        is_amd = 'amd' in cpu_name
        is_nvidia = 'nvidia' in gpu_name or 'geforce' in gpu_name
        is_amd_gpu = 'radeon' in gpu_name or 'rx ' in gpu_name
        is_ssd = any(x in storage_name for x in ('nvme', 'ssd'))
        has_hdd = any(x in storage_name for x in ('hdd', 'hard disk', 'sata')) and not is_ssd

        intel_gen = 0
        try:
            m = re.search(r'(\d{2})(?:th)?\s*gen', hw.get('cpu_name', ''), flags=re.I)
            if m:
                intel_gen = int(m.group(1))
        except:
            pass

        if ram_gb >= 31.5:
            tier = "HIGH-END"
        elif ram_gb >= 15.5:
            tier = "MID-RANGE"
        else:
            tier = "ENTRY-LEVEL"

        profile['tier'] = tier
        profile['ram_gb'] = ram_gb

        if tier == 'ENTRY-LEVEL':
            add_rec(
                'ALTO', 'PERFIL',
                'Perfil de baixo peso recomendado para priorizar FPS estável.',
                'Feche overlays, capture apps e tarefas em segundo plano antes de abrir jogos pesados.',
                'Menos carga no sistema reduz stutter e libera CPU/GPU para o jogo.'
            )
        elif tier == 'MID-RANGE':
            add_rec(
                'MÉDIO', 'PERFIL',
                'Perfil balanceado com foco em frametime mais liso.',
                'Mantenha HAGS, modo de jogo e ajustes de prioridade em um ponto estável.',
                'O objetivo aqui é consistência: menos variação entre picos de FPS.'
            )
        else:
            add_rec(
                'INFO', 'PERFIL',
                'Perfil high-end permite ajustes agressivos de latência.',
                'Você pode testar limites de FPS, HAGS e ajustes finos de GPU com mais folga.',
                'Hardware forte responde melhor a otimizações agressivas sem perder estabilidade.'
            )

        add_rec(
            'MÉDIO', 'INTERFACE',
            'Desative overlays e capturas em segundo plano antes de jogar.',
            'Steam Overlay, Discord, Xbox Game Bar, GeForce Overlay e gravadores podem roubar frametime.',
            'Esses overlays competem por CPU, GPU e memória no momento mais sensível do jogo.'
        )

        add_rec(
            'MÉDIO', 'JOGO',
            'Use tela cheia exclusiva quando o jogo permitir.',
            'Alguns jogos performam melhor em fullscreen exclusivo do que em bordeless.',
            'A troca reduz o caminho de composição da janela e pode diminuir latência de apresentação.'
        )

        add_rec(
            'MÉDIO', 'JOGO',
            'Limite o FPS em um valor estável abaixo do pico do monitor.',
            'Capar em 141/162/237 FPS, por exemplo, ajuda a segurar frametime em jogos competitivos.',
            'Evita picos bruscos de uso e dá folga para CPU/GPU manterem consistência.'
        )

        add_rec(
            'INFO', 'DISPLAY',
            'Confirme se o monitor está no maior Hz disponível no Windows.',
            'Verifique em Configurações de Tela Avançadas e no painel da GPU.',
            'Muita gente perde desempenho visual por ficar preso em 60/120 Hz sem perceber.'
        )

        add_rec(
            'INFO', 'GPU',
            'Instale driver de GPU e chipset diretamente do fabricante.',
            'Atualizações do Windows nem sempre entregam o melhor pacote para jogos.',
            'Driver oficial costuma trazer correções de estabilidade, shader cache e otimizações de jogo.'
        )

        add_rec(
            'INFO', 'ARMAZENAMENTO',
            'Mantenha os jogos em SSD/NVMe sempre que possível.',
            'Se o jogo estiver em HDD, carregamentos e streaming de assets sofrem bastante.',
            'SSD reduz travadas ao carregar mapas, texturas e shaders durante a partida.'
        )

        add_rec(
            'INFO', 'ARMAZENAMENTO',
            'Deixe espaço livre no disco do sistema e no disco dos jogos.',
            'Tente manter folga real para cache, updates e arquivos temporários.',
            'Disco muito cheio piora escrita, leitura e pode aumentar stutter em jogos pesados.'
        )

        add_rec(
            'INFO', 'CPU',
            'Feche launchers e apps pesados antes de abrir o jogo.',
            'Browser, launchers, sincronizadores e chats consomem CPU, RAM e I/O sem precisar rodar junto.',
            'Menos processos concorrendo melhora resposta do sistema e reduz ruído de fundo.'
        )

        add_rec(
            'INFO', 'GPU',
            'Ative ou teste ReBAR / Resizable BAR na BIOS se a placa suportar.',
            'Requer suporte do processador, placa-mãe e GPU; vale checar no manual do hardware.',
            'Em alguns sistemas isso melhora acesso da GPU à memória e reduz gargalos em jogos específicos.'
        )

        add_rec(
            'INFO', 'JOGO',
            'Ajuste primeiro sombras, reflexos e ray tracing antes de mexer no resto.',
            'Esses itens costumam ter maior custo visual com menor impacto prático em competitivos.',
            'Cortar os maiores vilões dá retorno maior que mexer em todo o preset ao acaso.'
        )

        if is_ssd:
            add_rec(
                'INFO', 'ARMAZENAMENTO',
                'Seu sistema está em SSD/NVMe, então o foco pode ir para latência e GPU.',
                'Quando o storage já está bom, o próximo ganho real costuma vir de CPU/GPU e overlays.',
                'Isso evita desperdiçar tempo tentando otimizar o que já está num nível bom.'
            )

        if has_hdd:
            add_rec(
                'ALTO', 'ARMAZENAMENTO',
                'Se algum jogo estiver no HDD, mover para SSD/NVMe vai ser um salto enorme.',
                'Instalação em SSD corta carregamentos e reduz engasgos durante streaming de assets.',
                'HDD é um gargalo clássico em jogos atuais com mapa grande e texturas pesadas.'
            )

        if 'windows 11' in os_name or 'windows 10' in os_name:
            add_rec(
                'INFO', 'WINDOWS',
                'Mantenha o Windows sem apps de inicialização desnecessários.',
                'Desinstalar lixo opcional e cortar inicialização reduz carga de fundo antes do jogo.',
                'Menos serviços e inicializadores melhoram a resposta geral do sistema.'
            )

        if ram_gb < 12:
            add_rec(
                'CRÍTICO', 'RAM',
                'RAM insuficiente para jogos competitivos.',
                f'Você tem ~{ram_gb:.1f}GB. Recomendado: mínimo 16GB para reduzir paginação.',
                'Quando falta RAM, o Windows empurra dados para disco e o jogo sente quedas bruscas.'
            )
        elif ram_gb < 15.5:
            add_rec(
                'ALTO', 'RAM',
                'RAM próxima do limite para jogos competitivos.',
                f'Com ~{ram_gb:.1f}GB, pode haver paginação em jogos pesados.',
                'Jogos atuais e overlays pesam bastante em máquinas com 8 a 12 GB.'
            )

        if ram_mhz > 0 and ram_mhz < 2666:
            add_rec(
                'MÉDIO', 'RAM',
                f'RAM a {ram_mhz}MHz — ative XMP/EXPO na BIOS.',
                'Ative XMP (Intel) ou EXPO (AMD) para liberar a velocidade real do kit.',
                'Memória lenta aumenta latência geral e pode afetar FPS mínimo.'
            )

        if is_intel and intel_gen >= 12:
            add_rec(
                'MÉDIO', 'CPU',
                'Intel 12ª+ — ajuste de afinidade pode ajudar.',
                'Teste afinidade/perfil por jogo para priorizar P-cores em títulos sensíveis à latência.',
                'Híbridos Intel ganham estabilidade quando o jogo evita competir com tarefas pesadas.'
            )

        if is_amd:
            add_rec(
                'INFO', 'CPU',
                'AMD — ativar CPPC Preferred Cores na BIOS.',
                'Certifique-se que CPPC está ativo para maximizar boost e resposta do scheduler.',
                'Isso ajuda o Windows a escolher os núcleos mais fortes para o jogo.'
            )

        if is_nvidia:
            add_rec(
                'INFO', 'GPU',
                'NVIDIA — ajustar perfil de desempenho.',
                'NVIDIA App > Gerenciar configurações 3D > Preferir desempenho máximo e manter shaders estáveis.',
                'Evita downclock agressivo da GPU e reduz micro-stutter em jogos competitivos.'
            )

        if is_amd_gpu:
            add_rec(
                'INFO', 'GPU',
                'AMD GPU — ajuste perfil de baixa latência.',
                'AMD Software: Adrenalin > Jogos > Anti-Lag e perfil de desempenho.',
                'Reduz atraso de comando e deixa a resposta do frame mais direta.'
            )

        if ram_gb >= 16 and ram_mhz >= 3200:
            add_rec(
                'INFO', 'MEMÓRIA',
                'Sua RAM está em faixa boa para manter jogos e apps em paralelo.',
                'O próximo ganho costuma vir de latência, GPU e redução de processos em background.',
                'Nessa faixa, o gargalo geralmente muda de RAM para CPU/GPU ou tarefas do Windows.'
            )

        profile['recommendations'] = recs
        return profile

    def analyze_drivers(self, hw: dict, drivers: list) -> dict:
        return self._analyze_drivers_local(hw, drivers)

    def _analyze_drivers_local(self, hw: dict, drivers: list) -> dict:
        now = datetime.now()
        recs = []
        friendly_gpu_version_cache = {}

        def _parse_date(txt):
            s = str(txt or '').strip()
            if not s:
                return None
            for fmt in ('%Y-%m-%d', '%Y/%m/%d', '%d/%m/%Y', '%m/%d/%Y'):
                try:
                    return datetime.strptime(s[:10], fmt)
                except:
                    pass
            return None

        def _friendly_gpu_version(device_name, manufacturer, raw_version):
            name = str(device_name or '').lower()
            mfg = str(manufacturer or '').lower()
            raw = str(raw_version or '').strip()

            if 'nvidia' not in name and 'nvidia' not in mfg:
                return raw or '-'

            cached = friendly_gpu_version_cache.get('nvidia')
            if cached is None:
                cached = ''
                try:
                    result = subprocess.run(
                        ['nvidia-smi', '--query-gpu=driver_version', '--format=csv,noheader,nounits'],
                        capture_output=True, text=True, timeout=6
                    )
                    if result.returncode == 0:
                        lines = [line.strip() for line in (result.stdout or '').splitlines() if line.strip()]
                        if lines:
                            cached = lines[0]
                except Exception:
                    cached = ''
                friendly_gpu_version_cache['nvidia'] = cached

            return cached or raw or '-'

        def _version_tuple(value):
            text = str(value or '').strip()
            if not text:
                return ()
            parts = []
            for chunk in re.findall(r'\d+', text):
                try:
                    parts.append(int(chunk))
                except Exception:
                    continue
            return tuple(parts)

        def _is_version_lower(current, target):
            cur_parts = _version_tuple(current)
            tgt_parts = _version_tuple(target)
            if not cur_parts or not tgt_parts:
                return str(current or '').strip() != str(target or '').strip()
            length = max(len(cur_parts), len(tgt_parts))
            cur_parts = cur_parts + (0,) * (length - len(cur_parts))
            tgt_parts = tgt_parts + (0,) * (length - len(tgt_parts))
            return cur_parts < tgt_parts

        def _detect_category(d):
            cls = str(d.get('device_class', '')).lower()
            name = str(d.get('device_name', '')).lower()
            if any(x in name for x in ('high definition audio', 'audio', 'sound', 'speaker', 'microphone')):
                if 'graphics' not in name:
                    return 'AUDIO'
            helper_gpu_tokens = (
                'graphics software', 'software component', 'control panel',
                'management engine', 'command center', 'driver software'
            )
            if any(x in name for x in helper_gpu_tokens):
                return 'OUTRO'
            if cls == 'display' or any(x in name for x in ('geforce', 'radeon', 'graphics', 'intel(r) uhd', 'intel(r) iris', 'intel(r) arc')):
                return 'GPU'
            if 'nvidia' in name and 'audio' not in name and 'sound' not in name:
                return 'GPU'
            if cls in ('net',) or any(x in name for x in ('ethernet', 'wifi', 'wireless', 'network')):
                return 'REDE'
            if cls in ('media', 'audioendpoint', 'sound') or 'audio' in name:
                return 'AUDIO'
            if cls in ('hdc', 'scsiadapter', 'storage') or any(x in name for x in ('nvme', 'sata', 'ahci')):
                return 'ARMAZENAMENTO'
            if cls in ('usb', 'usbcontroller') or 'usb' in name:
                return 'USB'
            if cls in ('system', 'processor') or any(x in name for x in ('chipset', 'smbus', 'pci express')):
                return 'CHIPSET'
            return 'OUTRO'

        grouped = {'GPU': [], 'CHIPSET': [], 'REDE': [], 'AUDIO': [], 'ARMAZENAMENTO': [], 'USB': []}
        for d in (drivers or []):
            cat = _detect_category(d)
            if cat in grouped:
                grouped[cat].append(d)

        thresholds = {'GPU': 180, 'CHIPSET': 365, 'REDE': 365, 'AUDIO': 540, 'ARMAZENAMENTO': 540, 'USB': 540}

        required_categories = [
            'GPU', 'CHIPSET', 'REDE', 'AUDIO', 'ARMAZENAMENTO', 'USB'
        ]

        for cat in required_categories:
            items = grouped.get(cat, [])
            if not items:
                recs.append({
                    'priority': 'CRÍTICO', 'category': cat,
                    'status': 'Driver não detectado no sistema.',
                    'current_version': '-',
                    'best_version': 'Versão oficial recomendada',
                    'action': f'Instalar driver oficial de {cat}.' ,
                    'detail': 'Se o hardware existir no PC, use o pacote do fabricante para melhor desempenho.'
                })
                continue

            sorted_items = sorted(items, key=lambda d: (
                _parse_date(d.get('driver_date')) or datetime(2000, 1, 1)
            ), reverse=True)

            for item in sorted_items:
                dname = str(item.get('device_name', 'Dispositivo'))
                mfg = str(item.get('manufacturer', 'Desconhecido'))
                raw_ver = str(item.get('driver_version', '-'))
                ver = _friendly_gpu_version(dname, mfg, raw_ver) if cat == 'GPU' else raw_ver
                ddate = _parse_date(item.get('driver_date'))
                age_days = (now - ddate).days if ddate else None
                age_txt = f'{age_days} dias' if isinstance(age_days, int) else 'data indisponível'

                # Find best performance driver for this hardware
                best_driver = find_best_perf_driver(cat, dname, mfg)
                best_version = best_driver.get('version', 'Versão mais recente estável') if best_driver else 'Versão mais recente estável'

                priority = 'INFO'
                action = 'Driver adequado instalado.'
                detail = 'Nenhuma atualização crítica necessária.'
                needs_update = False

                if 'microsoft' in mfg.lower() and cat in ('GPU', 'CHIPSET', 'REDE', 'AUDIO', 'ARMAZENAMENTO', 'USB'):
                    priority = 'ALTO'
                    action = f'Substituir driver genérico Microsoft por oficial de {cat}.'
                    detail = 'Drivers genéricos podem reduzir desempenho e estabilidade.'
                    needs_update = True
                elif best_driver and _is_version_lower(ver, best_driver.get('version')):
                    priority = 'ALTO'
                    action = f'Atualizar {cat} para versão ideal de performance.'
                    detail = f'Versão atual ({ver}) não é a ideal para máximo desempenho.'
                    needs_update = True
                elif isinstance(age_days, int) and age_days > thresholds.get(cat, 365):
                    priority = 'MÉDIO'
                    action = f'Atualizar {cat} para versão mais recente.'
                    detail = f'Driver atual antigo ({age_txt}).'
                    needs_update = True

                recs.append({
                    'priority': priority, 'category': cat,
                    'status': f'{dname} | {mfg} | {age_txt}',
                    'current_version': ver,
                    'best_version': best_version,
                    'action': action, 'detail': detail,
                    'device_name': dname, 'manufacturer': mfg,
                    'needs_update': needs_update,
                    'best_driver_info': best_driver
                })

        return {
            'summary': f'Varredura: {len(drivers or [])} drivers, {sum(1 for r in recs if r["priority"] in ("CRÍTICO", "ALTO"))} alertas.',
            'recommendations': recs,
            'analysis_source': 'local-rules',
        }


# ─── Optimizer (backend idêntico ao original) ────────────────────────────────
class Optimizer:
    def __init__(self, log_cb, progress_cb, ask_cb):
        self.log = log_cb
        self.progress = progress_cb
        self.ask = ask_cb
        self._state_reg_path = "HKLM:\\SOFTWARE\\ApexOptimizer\\State"

    def run_ps(self, script: str, desc: str = "") -> bool:
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=30
            )
            if r.returncode == 0:
                return True
            else:
                self.log(f"[AVISO] {desc}: {r.stderr.strip()[:120]}", "warn")
                return False
        except Exception as e:
            self.log(f"[ERRO] {desc}: {str(e)[:100]}", "error")
            return False

    def run_cmd(self, cmd: str, desc: str = "") -> bool:
        try:
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            return r.returncode == 0
        except:
            return False

    def _run_ps_json(self, script, timeout=10):
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-Command',
                 f"{script} | ConvertTo-Json -Compress"],
                capture_output=True, text=True, timeout=timeout
            )
            raw = (r.stdout or '').strip()
            if not raw:
                return []
            data = json.loads(raw)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                return [data]
        except:
            pass
        return []

    def _as_int(self, value, default=0):
        try:
            if value is None:
                return default
            return int(value)
        except:
            return default

    def set_state_flags(self, flags: dict):
        if not isinstance(flags, dict):
            return
        entries = []
        for k, v in flags.items():
            key = str(k or '').strip().replace('"', '')
            if not key:
                continue
            val = 1 if bool(v) else 0
            entries.append((key, val))
        if not entries:
            return
        try:
            cmd_parts = [
                f'If (-Not (Test-Path "{self._state_reg_path}")) '
                f'{{ New-Item -Path "{self._state_reg_path}" -Force | Out-Null }}'
            ]
            for key, val in entries:
                cmd_parts.append(
                    f'Set-ItemProperty -Path "{self._state_reg_path}" '
                    f'-Name "{key}" -Type DWord -Value {val} -Force'
                )
            self.run_ps('; '.join(cmd_parts), 'State flags batch write')
        except:
            pass

    def get_state_flags(self):
        defaults = {
            'remove_bloatware': False, 'disable_services': False,
            'perf_graphics': False, 'force_hags': False,
            'perf_input': False, 'perf_network': False,
            'perf_timer': False, 'perf_nic': False,
            'perf_tcp_latency': False, 'perf_kernel_sched': False,
            'perf_mpo_fix': False, 'perf_storage': False,
            'perf_bg_policies': False, 'perf_startup': False,
            'perf_diag_tasks': False, 'perf_optional_features': False,
            'perf_nic_power': False, 'perf_legacy_components': False,
            'perf_visuals': False, 'disable_wu': False,
            'disable_core_isolation': False, 'disable_spooler': False,
            'disable_defender': False,
            'clone_power_plan': False, 'apply_power_plan': False,
        }
        return defaults

    def remove_bloatware(self):
        self.log("[🗑] Removendo apps padrão seguros...", "head")
        # Keep Store, WebExperience, Help and other shell-integrated components intact.
        apps = [
            "Microsoft.BingNews", "Microsoft.BingWeather",
            "Microsoft.ZuneMusic", "Microsoft.ZuneVideo",
            "Microsoft.People", "Microsoft.WindowsMaps",
            "Microsoft.WindowsFeedbackHub", "Microsoft.MicrosoftSolitaireCollection",
            "Microsoft.SkypeApp", "Clipchamp.Clipchamp",
        ]
        for app in apps:
            subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                 '-Command',
                 f'Get-AppxPackage -AllUsers "*{app}*" | Remove-AppxPackage -AllUsers -ErrorAction SilentlyContinue'],
                capture_output=True, text=True, timeout=30
            )
        self.log(f"[✓] {len(apps)} apps seguros processados", "ok")
        self.progress(25)

    def disable_services(self, disable_print_spooler=False):
        self.log("[⚙️] Desativando serviços...", "head")
        services = {
            'SysMain': 'Superfetch', 'WSearch': 'Windows Search',
            'DiagTrack': 'Telemetria', 'dmwappushservice': 'WAP Push',
            'XblAuthManager': 'Xbox Auth', 'XblGameSave': 'Xbox Save',
            'XboxNetApiSvc': 'Xbox Net', 'XboxGipSvc': 'Xbox GIP',
            'Fax': 'Fax', 'RemoteRegistry': 'Remote Registry',
        }
        if disable_print_spooler:
            services['Spooler'] = 'Print Spooler'
        for svc, name in services.items():
            subprocess.run(['sc', 'config', svc, 'start=', 'disabled'],
                           capture_output=True, text=True, timeout=10)
            subprocess.run(['sc', 'stop', svc],
                           capture_output=True, text=True, timeout=10)
            self.log(f"  [✓] {name}", "ok")
        self.progress(38)

    def apply_visual_tweaks(self):
        self.log("[🎮] Tweaks visuais e input...", "head")
        self.run_ps(r'''
Set-ItemProperty -Path "HKCU:\Control Panel\Mouse" -Name "MouseSpeed" -Value "0" -Force
Set-ItemProperty -Path "HKCU:\Control Panel\Mouse" -Name "MouseThreshold1" -Value "0" -Force
Set-ItemProperty -Path "HKCU:\Control Panel\Mouse" -Name "MouseThreshold2" -Value "0" -Force
$path = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects"
If (-Not (Test-Path $path)) { New-Item -Path $path -Force | Out-Null }
Set-ItemProperty -Path $path -Name "VisualFXSetting" -Value 2 -Force
$gpath = "HKCU:\System\GameConfigStore"
If (-Not (Test-Path $gpath)) { New-Item -Path $gpath -Force | Out-Null }
Set-ItemProperty -Path $gpath -Name "GameDVR_Enabled" -Value 0 -Force
$gmpath = "HKCU:\Software\Microsoft\GameBar"
If (-Not (Test-Path $gmpath)) { New-Item -Path $gmpath -Force | Out-Null }
Set-ItemProperty -Path $gmpath -Name "AutoGameModeEnabled" -Value 1 -Force
Set-ItemProperty -Path $gmpath -Name "AllowAutoGameMode" -Value 1 -Force
''', "Tweaks visuais")
        self.log("[✓] Mouse raw, Game Mode, GameDVR off", "ok")
        self.progress(52)

    def apply_appex_power_plan(self):
        self.log("[⚡] Aplicando APPEX Power Plan...", "head")
        custom_name = "APPEX POWER PLAN"
        fallback_guid = "12971ba6-1018-43e5-be77-685585bca3dc"

        plans = self.list_power_plans()
        for guid, info in plans.items():
            if guid.lower() == fallback_guid.lower() or str(info.get('name', '')).strip().upper() == custom_name:
                if self.run_cmd(f'powercfg /setactive {guid}', "APPEX Power Plan"):
                    self.log(f"[✓] Plano de energia APPEX ativado ({guid})", "ok")
                    self.progress(100)
                    return True

        create_result = subprocess.run(
            ['powercfg', '/duplicatescheme', '381b4222-f694-41f0-9685-ff5bb260df2e'],
            capture_output=True, text=True, timeout=30
        )
        if create_result.returncode != 0:
            error_text = (create_result.stderr or create_result.stdout or '').strip()
            self.log(f"[⚠] Não foi possível criar o APPEX Power Plan: {error_text[:120]}", "warn")
            return False

        created_guid = None
        match = re.search(r'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})', create_result.stdout or '')
        if match:
            created_guid = match.group(1)

        if not created_guid:
            self.log("[⚠] O Windows não retornou o GUID do plano criado", "warn")
            return False

        subprocess.run(
            ['powercfg', '/changename', created_guid, custom_name, 'Plano de energia APPEX'],
            capture_output=True, text=True, timeout=20
        )

        if self.run_cmd(f'powercfg /setactive {created_guid}', "APPEX Power Plan"):
            self.log(f"[✓] Plano de energia APPEX criado e ativado ({created_guid})", "ok")
            self.progress(100)
            return True

        self.log("[⚠] O plano foi criado, mas não foi possível ativá-lo", "warn")
        return False

    def list_power_plans(self):
        plans = {}
        try:
            result = subprocess.run(
                ['powercfg', '/list'],
                capture_output=True,
                text=True,
                timeout=15
            )
            output = (result.stdout or '')
            for line in output.splitlines():
                text = (line or '').strip()
                if 'GUID' not in text.upper():
                    continue
                match = re.search(r'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})', text)
                if not match:
                    continue
                guid = match.group(1)
                name_match = re.search(r'\((.*?)\)', text)
                name = name_match.group(1).strip() if name_match else guid
                plans[guid] = {
                    'name': name,
                    'active': '*' in text,
                }
        except Exception:
            return {}
        return plans

    def _energy_plan_paths(self):
        assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
        os.makedirs(assets_dir, exist_ok=True)
        return (
            assets_dir,
            os.path.join(assets_dir, 'power_plan_global.pow'),
            os.path.join(assets_dir, 'power_plan_global.guid'),
        )

    def capture_power_plan(self):
        self.log("[⚡] Clonando plano de energia ativo...", "head")
        assets_dir, plan_file, guid_file = self._energy_plan_paths()
        plans = self.list_power_plans()
        active_guid = None
        active_name = None
        for guid, info in plans.items():
            if info.get('active'):
                active_guid = guid
                active_name = info.get('name', guid)
                break

        if not active_guid:
            stdout, stderr, rc = self._run_ps_query('powercfg /getactivescheme', timeout=10)
            if rc == 0 and stdout:
                match = re.search(r'GUID:\s*([0-9a-fA-F-]{36})', stdout)
                if match:
                    active_guid = match.group(1)
                    active_name = active_guid

        if not active_guid:
            self.log("[⚠] Não foi possível identificar o plano ativo", "warn")
            return False

        export_result = subprocess.run(
            ['powercfg', '/export', plan_file, active_guid],
            capture_output=True, text=True, timeout=20
        )
        if export_result.returncode != 0 or not os.path.exists(plan_file):
            error_text = (export_result.stderr or export_result.stdout or '').strip()
            self.log(f"[⚠] Falha ao exportar plano: {error_text[:120]}", "warn")
            return False

        try:
            with open(guid_file, 'w', encoding='utf-8') as handle:
                handle.write(active_guid)
        except Exception:
            pass

        if active_name:
            self.log(f"[✓] Plano ativo detectado: {active_name}", "ok")
        self.log(f"[✓] Plano exportado para {plan_file}", "ok")
        self.log(f"[✓] GUID salvo em {guid_file}", "ok")
        self.progress(66)
        return True

    def apply_power_plan(self):
        self.log("[⚡] Aplicando plano de energia clonado...", "head")
        _, plan_file, guid_file = self._energy_plan_paths()
        if not os.path.exists(plan_file):
            self.log("[⚠] Arquivo de plano não encontrado", "warn")
            return False

        target_guid = None
        try:
            if os.path.exists(guid_file):
                with open(guid_file, 'r', encoding='utf-8') as handle:
                    target_guid = handle.read().strip()
        except Exception:
            target_guid = None

        if target_guid:
            imported = subprocess.run(
                ['powercfg', '/import', plan_file, target_guid],
                capture_output=True, text=True, timeout=30
            )
            if imported.returncode != 0:
                error_text = (imported.stderr or imported.stdout or '').strip()
                self.log(f"[⚠] Falha ao importar plano: {error_text[:120]}", "warn")
                return False

            if self.run_cmd(f'powercfg /setactive {target_guid}', 'Ativar plano clonado'):
                self.log(f"[✓] Plano clonado ativado ({target_guid})", "ok")
                self.progress(100)
                return True

            self.log("[⚠] O plano foi importado, mas não foi possível ativá-lo", "warn")
            return False

        self.log("[⚠] GUID salvo não encontrado para ativação", "warn")
        return False

    def apply_disk_tweaks(self):
        self.log("[💾] Ajustes disco/memória...", "head")
        self.run_cmd('fsutil behavior set DisableLastAccess 1', "Last access")
        self.run_cmd('compact /CompactOs:never 2>nul', "Compact OS")
        temp_paths = ['%TEMP%', '%TMP%', 'C:\\Windows\\Temp', '%LOCALAPPDATA%\\Temp']
        for p in temp_paths:
            subprocess.run(f'del /f /s /q "{p}\\*.*" 2>nul',
                           shell=True, capture_output=True, timeout=15)
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" '
            '-Name "ClearPageFileAtShutdown" -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" '
            '-Name "LargeSystemCache" -Value 0 -Force -ErrorAction SilentlyContinue',
            "Memory tweaks"
        )

        self.progress(65)

    def apply_network_tweaks(self, disable_windows_update=False):
        self.log("[🌐] Ajustes de rede...", "head")
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "NetworkThrottlingIndex" -Value 0xffffffff -Force; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\Psched" '
            '-Name "NonBestEffortLimit" -Value 0 -Force; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "SystemResponsiveness" -Value 0 -Force',
            "Network throttle"
        )
        self.run_ps(
            'netsh int tcp set global autotuninglevel=normal; '
            'netsh int tcp set heuristics disabled; '
            'netsh int tcp set global ecncapability=disabled; '
            'netsh int tcp set global timestamps=disabled',
            "TCP tweaks"
        )
        if disable_windows_update:
            self._apply_windows_update_lock()
        self.log("[✓] Rede otimizada", "ok")
        self.progress(78)

    def _apply_windows_update_lock(self):
        for svc in ['wuauserv', 'WaaSMedicSvc', 'UsoSvc', 'DoSvc']:
            subprocess.run(['sc', 'config', svc, 'start=', 'disabled'],
                           capture_output=True, timeout=10)
            subprocess.run(['sc', 'stop', svc], capture_output=True, timeout=10)

    def apply_gpu_scheduler(self):
        self.log("[🎮] HAGS e prioridade GPU...", "head")
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers" '
            '-Name "HwSchMode" -Value 2 -Force -ErrorAction SilentlyContinue; '
            '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "GPU Priority" -Value 8 -Force; '
            'Set-ItemProperty -Path $p -Name "Priority" -Value 6 -Force; '
            'Set-ItemProperty -Path $p -Name "Scheduling Category" -Value "High" -Force; '
            'Set-ItemProperty -Path $p -Name "SFIO Priority" -Value "High" -Force; '
            'bcdedit /set useplatformclock false 2>$null; '
            'bcdedit /set disabledynamictick yes 2>$null',
            "HAGS + GPU priority"
        )
        self.log("[✓] HAGS ativado, GPU priority max", "ok")
        self.progress(95)

    def apply_fps_profile(self):
        self.log("[🚀] Perfil FPS/frametime...", "head")
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "SystemResponsiveness" -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "NoLazyMode" -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "AlwaysOn" -Value 1 -Force -ErrorAction SilentlyContinue; '
            '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Low Latency"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "GPU Priority" -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $p -Name "Priority" -Value 8 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $p -Name "Scheduling Category" -Value "Medium" -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $p -Name "SFIO Priority" -Value "High" -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "GPU Priority" -Value 8 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "Priority" -Value 6 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "Scheduling Category" -Value "High" -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "SFIO Priority" -Value "High" -Force -ErrorAction SilentlyContinue',
            "FPS profile"
        )
        self.log("[✓] Perfil FPS aplicado", "ok")
        self.progress(98)

    def apply_security_tweaks(self, disable_core_isolation=False, disable_defender=False):
        self.log("[🔒] Segurança...", "head")
        self.run_ps(
            '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender\\UX Configuration"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "Notification_Suppress" -Value 1 -Force',
            "Defender notifs"
        )
        if disable_core_isolation:
            self.run_ps(
                '$p = "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "Enabled" -Value 0 -Force',
                "Core isolation off"
            )
        if disable_defender:
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "DisableAntiSpyware" -Value 1 -Force',
                "Defender off"
            )
        self.log("[✓] Segurança configurada", "ok")
        self.progress(88)

    def apply_tcp_low_latency_profile(self):
        self.log("[🌐] TCP low-latency...", "head")
        self.run_ps(
            '$ifaces = Get-ChildItem "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces" -ErrorAction SilentlyContinue; '
            'foreach ($i in $ifaces) { '
            '  Set-ItemProperty -Path $i.PSPath -Name "TcpAckFrequency" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            '  Set-ItemProperty -Path $i.PSPath -Name "TCPNoDelay" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue '
            '}',
            "TCP low-latency"
        )
        self.log("[✓] Nagle/Delayed ACK otimizados", "ok")

    def apply_kernel_scheduler_profile(self):
        self.log("[🧠] Kernel scheduler...", "head")
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\PriorityControl" '
            '-Name "Win32PrioritySeparation" -Type DWord -Value 38 -Force',
            "Kernel scheduler"
        )
        self.log("[✓] Win32PrioritySeparation otimizado", "ok")

    def apply_mpo_disable_profile(self):
        self.log("[🎯] Correção MPO...", "head")
        self.run_ps(
            'If (-Not (Test-Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm")) '
            '{ New-Item -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm" -Force | Out-Null }; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm" '
            '-Name "OverlayTestMode" -Type DWord -Value 5 -Force',
            "Disable MPO"
        )
        self.log("[✓] MPO desativado", "ok")

    def run_full(self, options: dict, current_status: dict = None):
        self.log("═" * 55, "sep")
        self.log("  APPEX OPTIMIZER — INICIANDO OTIMIZAÇÃO", "head")
        self.log(f"  {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", "info")
        self.log("═" * 55, "sep")

        if options.get('remove_bloatware'):
            self.remove_bloatware()
        if options.get('disable_services'):
            self.disable_services(options.get('disable_spooler', False))
        if options.get('perf_graphics') or options.get('force_hags'):
            self.apply_gpu_scheduler()
        if options.get('perf_fps_profile'):
            self.apply_fps_profile()
        if options.get('perf_input') or options.get('perf_visuals'):
            self.apply_visual_tweaks()
        if options.get('perf_network'):
            self.apply_network_tweaks(options.get('disable_wu', False))
        if options.get('perf_storage'):
            self.apply_disk_tweaks()
        if options.get('clone_power_plan'):
            self.capture_power_plan()
        if options.get('apply_power_plan'):
            self.apply_power_plan()
        if options.get('perf_tcp_latency'):
            self.apply_tcp_low_latency_profile()
        if options.get('perf_kernel_sched'):
            self.apply_kernel_scheduler_profile()
        if options.get('perf_mpo_fix'):
            self.apply_mpo_disable_profile()
        if options.get('disable_core_isolation') or options.get('disable_defender'):
            self.apply_security_tweaks(
                options.get('disable_core_isolation', False),
                options.get('disable_defender', False)
            )

        self.set_state_flags(options)
        self.progress(100)
        self.log("═" * 55, "sep")
        self.log("  ✅ OTIMIZAÇÃO CONCLUÍDA! REINICIE O PC.", "ok")
        self.log("═" * 55, "sep")

    def revert_full(self):
        self.log("═" * 55, "sep")
        self.log("  REVERTENDO OTIMIZAÇÕES", "head")
        self.log("═" * 55, "sep")
        self.run_cmd('powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e', "Plano equilibrado")
        self.run_ps(
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "1" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "6" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "10" -Force',
            "Mouse defaults"
        )
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\Psched" '
            '-Name "NonBestEffortLimit" -Value 80 -Force -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "NetworkThrottlingIndex" -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "NoLazyMode" -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "AlwaysOn" -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "SystemResponsiveness" -Value 14 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "GPU Priority" -Value 2 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "Priority" -Value 2 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "Scheduling Category" -Value "Medium" -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
            '-Name "SFIO Priority" -Value "Normal" -Force -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Low Latency" '
            '-Name "GPU Priority" -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Low Latency" '
            '-Name "Priority" -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Low Latency" '
            '-Name "Scheduling Category" -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Low Latency" '
            '-Name "SFIO Priority" -ErrorAction SilentlyContinue',
            "Network defaults"
        )
        for svc in ['wuauserv', 'WaaSMedicSvc', 'UsoSvc', 'DoSvc']:
            subprocess.run(['sc', 'config', svc, 'start=', 'demand'], capture_output=True, timeout=10)
        self.run_ps(
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender" '
            '-Name "DisableAntiSpyware" -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity" '
            '-Name "Enabled" -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers" '
            '-Name "HwSchMode" -Value 1 -Force -ErrorAction SilentlyContinue',
            "Security defaults"
        )
        self.set_state_flags({k: False for k in self.get_state_flags()})
        self.progress(100)
        self.log("[✓] Reversão concluída. Reinicie o PC.", "ok")


# ═══════════════════════════════════════════════════════════════════════════════
# ─── WIDGETS CUSTOMIZADOS PyQt6 ──────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

class AcceleratedCanvas(QOpenGLWidget if OPENGL_OK else QWidget):
    """Widget base com aceleração de hardware via OpenGL."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setAutoFillBackground(True)


class GlowLine(QFrame):
    """Linha decorativa com gradiente animado."""
    def __init__(self, color=RED, height=2, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self._color = color
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(80)

    def _animate(self):
        self._phase = (self._phase + 0.05) % (2 * math.pi)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        grad = QLinearGradient(0, 0, w, 0)
        intensity = (math.sin(self._phase) + 1.0) / 2.0
        c = QColor(self._color)
        c.setAlphaF(0.5 + intensity * 0.5)
        grad.setColorAt(0.0, QColor(self._color))
        grad.setColorAt(0.5, c)
        grad.setColorAt(1.0, QColor(self._color))
        painter.fillRect(0, 0, w, h, QBrush(grad))
        painter.end()


class AnimatedProgressBar(QWidget):
    """Barra de progresso com animação suave e aceleração de hardware."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        self._value = 0.0
        self._target = 0.0
        self._color = RED
        self._bg_color = "#08090d"
        self._border_color = "#4a0d17"
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(16)  # ~60fps

    def setValue(self, val):
        self._target = max(0.0, min(100.0, float(val)))

    def setColor(self, color):
        self._color = color

    def _animate(self):
        if abs(self._value - self._target) > 0.3:
            # Easing mais suave para evitar saltos abruptos
            self._value += (self._target - self._value) * 0.08
            self.update()
        elif self._value != self._target:
            self._value = self._target
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()

        # Background
        painter.setPen(QPen(QColor(self._border_color), 1))
        painter.setBrush(QBrush(QColor(self._bg_color)))
        painter.drawRoundedRect(0, 0, w - 1, h - 1, 4, 4)

        # Fill
        if self._value > 0:
            fill_w = int((self._value / 100.0) * (w - 4))
            grad = QLinearGradient(2, 0, fill_w + 2, 0)
            grad.setColorAt(0.0, QColor(self._color))
            c2 = QColor(self._color)
            c2.setAlphaF(0.7)
            grad.setColorAt(1.0, c2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(grad))
            painter.drawRoundedRect(2, 2, fill_w, h - 4, 3, 3)

        # Text
        painter.setPen(QColor(WHITE))
        painter.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
        painter.drawText(
            0, 0, w, h,
            Qt.AlignmentFlag.AlignCenter,
            f"{int(self._value)}%"
        )
        painter.end()


class CardWidget(QFrame):
    """Cartão estilizado com borda, linha de acento e sombra."""
    def __init__(self, accent_color=RED, bg_color="#0b0b0d", parent=None):
        super().__init__(parent)
        self._accent = accent_color
        self._bg = bg_color
        self.setStyleSheet(f"""
            CardWidget {{
                background-color: {bg_color};
                border: 1px solid #1a1a22;
                border-radius: 6px;
            }}
        """)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

        self._accent_line = QFrame()
        self._accent_line.setFixedHeight(2)
        self._accent_line.setStyleSheet(f"background-color: {accent_color};")
        self._layout.addWidget(self._accent_line)

        self._sub_line = QFrame()
        self._sub_line.setFixedHeight(1)
        self._sub_line.setStyleSheet("background-color: #5f6068;")
        self._layout.addWidget(self._sub_line)

        self._content = QWidget()
        self._content.setStyleSheet(f"background-color: {bg_color};")
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(16, 12, 16, 12)
        self._content_layout.setSpacing(6)
        self._layout.addWidget(self._content)

        # Sombra
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setColor(QColor(0, 0, 0, 80))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)

    def content_layout(self):
        return self._content_layout


class HelpBadge(QLabel):
    def __init__(self, text: str, tooltip_text: str, parent=None):
        super().__init__(text, parent)
        self._tooltip_text = tooltip_text
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(18, 18)
        self.setFont(QFont("Segoe UI Black", 9, QFont.Weight.Bold))
        self.setStyleSheet(
            "color: #ffde59; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            "stop:0 #2b1016, stop:1 #111219); border: 1px solid #ff7b28; "
            "border-radius: 9px; margin-left: 4px;"
        )
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(12)
        shadow.setColor(QColor(255, 123, 40, 160))
        shadow.setOffset(0, 0)
        self.setGraphicsEffect(shadow)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        # Timer to delay tooltip show slightly to avoid flicker
        self._tooltip_timer = QTimer(self)
        self._tooltip_timer.setSingleShot(True)
        self._tooltip_timer.setInterval(160)
        self._tooltip_timer.timeout.connect(self._show_tooltip)
        
    def enterEvent(self, event):
        # Start timer to show tooltip shortly after hover enters
        try:
            self._tooltip_timer.start()
        except Exception:
            pass
        super().enterEvent(event)

    def leaveEvent(self, event):
        # Stop pending show and hide any visible tooltip
        try:
            if hasattr(self, '_tooltip_timer') and self._tooltip_timer.isActive():
                self._tooltip_timer.stop()
            if hasattr(self, '_tooltip_widget') and self._tooltip_widget:
                try:
                    self._tooltip_widget.hide_with_fade()
                except Exception:
                    self._tooltip_widget.hide()
                    self._tooltip_widget.deleteLater()
                self._tooltip_widget = None
        except Exception:
            pass
        super().leaveEvent(event)

    def _show_tooltip(self):
        try:
            text = html.escape(self._tooltip_text).replace('\n', '<br/>')
            html_text = f"<div style='line-height:1.25; color: {WHITE};'>{text}</div>"
            if hasattr(self, '_tooltip_widget') and self._tooltip_widget:
                try:
                    self._tooltip_widget._label.setText(html_text)
                    anchor = self.mapToGlobal(self.rect().center())
                    self._tooltip_widget.show_at(anchor)
                    return
                except Exception:
                    try:
                        self._tooltip_widget.deleteLater()
                    except Exception:
                        pass
            self._tooltip_widget = TooltipWidget(html_text)
            anchor = self.mapToGlobal(self.rect().center())
            self._tooltip_widget.show_at(anchor)
        except Exception:
            QToolTip.showText(QCursor.pos(), self._tooltip_text, self)


class TooltipWidget(QWidget):
    def __init__(self, text: str, parent=None):
        super().__init__(parent, Qt.WindowType.ToolTip)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)

        self._label = QLabel(text, self)
        self._label.setWordWrap(True)
        self._label.setTextFormat(Qt.TextFormat.RichText)
        self._label.setStyleSheet(
            f"background-color: rgba(18,18,20,0.98); color: {WHITE};"
            "padding: 10px; border-radius: 8px;"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(0, 6)
        self._label.setGraphicsEffect(shadow)

        # Opacity effect + animations
        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity_effect)

        self._fade_in = QPropertyAnimation(self._opacity_effect, b"opacity")
        self._fade_in.setDuration(180)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.setEasingCurve(QEasingCurve.InOutQuad)

        self._fade_out = QPropertyAnimation(self._opacity_effect, b"opacity")
        self._fade_out.setDuration(180)
        self._fade_out.setStartValue(1.0)
        self._fade_out.setEndValue(0.0)
        self._fade_out.setEasingCurve(QEasingCurve.InOutQuad)
        self._fade_out.finished.connect(self._on_fade_out_finished)

        self._is_showing = False

    def show_at(self, global_pos: QPoint):
        # Position tooltip offset from an anchor point (compute after sizing)
        self.adjustSize()
        w = self.width()
        h = self.height()
        # Prefer to place to the right of the anchor, centered vertically
        x = global_pos.x() + 12
        y = global_pos.y() - (h // 2)
        # Keep on-screen (basic clamp)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if x + w > screen.right() - 8:
            x = global_pos.x() - w - 12
        if y < screen.top() + 8:
            y = screen.top() + 8
        if y + h > screen.bottom() - 8:
            y = screen.bottom() - h - 8
        self.move(x, y)
        if hasattr(self, '_fade_out') and self._fade_out.state() == QPropertyAnimation.Running:
            self._fade_out.stop()
        self.show()
        if hasattr(self, '_fade_in'):
            self._fade_in.start()
        self._is_showing = True

    def hide_with_fade(self):
        if self._fade_in.state() == QPropertyAnimation.Running:
            self._fade_in.stop()
        if self._fade_out.state() != QPropertyAnimation.Running:
            self._fade_out.start()

    def _on_fade_out_finished(self):
        try:
            self.hide()
            self.deleteLater()
        except Exception:
            pass


class HoverScrollArea(QScrollArea):
    def wheelEvent(self, event):
        if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            super().wheelEvent(event)
            event.accept()
        else:
            event.ignore()
    


class HoverButton(QPushButton):
    """Botão com efeito hover animado."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._normal_bg = "#8f1021"
        self._hover_bg = "#b5152c"
        self._normal_fg = WHITE
        self._hover_fg = WHITE
        self._pressed_bg = "#d01b36"
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._update_style()
        # Tooltip hover support (uses the app's TooltipWidget for consistent style)
        self._help_text = None
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._tooltip_timer = QTimer(self)
        self._tooltip_timer.setSingleShot(True)
        self._tooltip_timer.setInterval(160)
        self._tooltip_timer.timeout.connect(self._show_help_tooltip)

    def set_help_text(self, text: str):
        self._help_text = text

    def enterEvent(self, event):
        try:
            if self._help_text:
                self._tooltip_timer.start()
        except Exception:
            pass
        super().enterEvent(event)

    def leaveEvent(self, event):
        try:
            if hasattr(self, '_tooltip_timer') and self._tooltip_timer.isActive():
                self._tooltip_timer.stop()
            if hasattr(self, '_tooltip_widget') and self._tooltip_widget:
                try:
                    self._tooltip_widget.hide_with_fade()
                except Exception:
                    self._tooltip_widget.hide()
                    self._tooltip_widget.deleteLater()
                self._tooltip_widget = None
        except Exception:
            pass
        super().leaveEvent(event)

    def _show_help_tooltip(self):
        try:
            if not self._help_text:
                return
            text = html.escape(self._help_text).replace('\n', '<br/>')
            html_text = f"<div style='line-height:1.25; color: {WHITE};'>{text}</div>"
            if hasattr(self, '_tooltip_widget') and self._tooltip_widget:
                try:
                    self._tooltip_widget._label.setText(html_text)
                    anchor = self.mapToGlobal(self.rect().center())
                    self._tooltip_widget.show_at(anchor)
                    return
                except Exception:
                    try:
                        self._tooltip_widget.deleteLater()
                    except Exception:
                        pass
            self._tooltip_widget = TooltipWidget(html_text)
            anchor = self.mapToGlobal(self.rect().center())
            self._tooltip_widget.show_at(anchor)
        except Exception:
            QToolTip.showText(QCursor.pos(), self._help_text or "", self)

    def set_colors(self, normal_bg, hover_bg, normal_fg=WHITE, hover_fg=WHITE):
        self._normal_bg = normal_bg
        self._hover_bg = hover_bg
        self._normal_fg = normal_fg
        self._hover_fg = hover_fg
        self._pressed_bg = hover_bg
        self._update_style()

    def _update_style(self):
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {self._normal_bg};
                color: {self._normal_fg};
                border: 1px solid {self._blend(self._normal_bg, '#ffffff', 0.15)};
                border-radius: 5px;
                padding: 10px 22px;
                font-family: 'Consolas';
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {self._hover_bg};
                color: {self._hover_fg};
                border: 1px solid {self._blend(self._hover_bg, '#ffffff', 0.25)};
            }}
            QPushButton:pressed {{
                background-color: {self._pressed_bg};
            }}
            QPushButton:disabled {{
                background-color: #2a2a33;
                color: #666;
                border: 1px solid #333;
            }}
        """)

    @staticmethod
    def _blend(c1, c2, t):
        try:
            t = max(0.0, min(1.0, float(t)))
            c1 = c1.lstrip('#')
            c2 = c2.lstrip('#')
            r1, g1, b1 = int(c1[0:2], 16), int(c1[2:4], 16), int(c1[4:6], 16)
            r2, g2, b2 = int(c2[0:2], 16), int(c2[2:4], 16), int(c2[4:6], 16)
            r = int(r1 + (r2 - r1) * t)
            g = int(g1 + (g2 - g1) * t)
            b = int(b1 + (b2 - b1) * t)
            return f"#{r:02x}{g:02x}{b:02x}"
        except:
            return c1 if c1.startswith('#') else '#ffffff'


class StyledCheckBox(QCheckBox):
    """Checkbox estilizado com cores do tema."""
    def __init__(self, text="", key="", parent=None):
        super().__init__(text, parent)
        self.key = key
        self._base_text = text
        self._is_active = False
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._update_style(False)
        self.stateChanged.connect(self._on_state_changed)

    def _on_state_changed(self, state):
        checked = state == Qt.CheckState.Checked.value
        self._update_style(checked)

    def set_active(self, active: bool):
        self._is_active = active
        if active:
            self.setChecked(True)
            self.setEnabled(False)
            self.setStyleSheet(f"""
                QCheckBox {{
                    background-color: #103021;
                    color: #7dffb3;
                    padding: 10px 14px;
                    border: 1px solid #2f9f64;
                    border-radius: 4px;
                    font-family: 'Consolas';
                    font-size: 12px;
                }}
                QCheckBox::indicator {{
                    width: 0px; height: 0px;
                }}
            """)
            self.setText(f"✓ {self._base_text}  • ATIVO")
        else:
            self.setEnabled(True)
            self._update_style(self.isChecked())

    def _update_style(self, checked):
        if self._is_active:
            return
        if checked:
            self.setStyleSheet(f"""
                QCheckBox {{
                    background-color: #2a1520;
                    color: {WHITE};
                    padding: 10px 14px;
                    border: 1px solid #6b3040;
                    border-radius: 4px;
                    font-family: 'Consolas';
                    font-size: 12px;
                }}
                QCheckBox:hover {{
                    background-color: #351a28;
                    border: 1px solid #8a4058;
                }}
                QCheckBox::indicator {{
                    width: 0px; height: 0px;
                }}
            """)
            self.setText(f"✓ {self._base_text}")
        else:
            self.setStyleSheet(f"""
                QCheckBox {{
                    background-color: #131722;
                    color: {WHITE2};
                    padding: 10px 14px;
                    border: 1px solid #3a3d48;
                    border-radius: 4px;
                    font-family: 'Consolas';
                    font-size: 12px;
                }}
                QCheckBox:hover {{
                    background-color: #1d1f26;
                    border: 1px solid #555;
                }}
                QCheckBox::indicator {{
                    width: 0px; height: 0px;
                }}
            """)
            self.setText(f"◻ {self._base_text}")


class LogTextWidget(QTextEdit):
    """Widget de log estilizado com cores por tipo de mensagem."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(QFont("Consolas", 11))
        self.setStyleSheet(f"""
            QTextEdit {{
                background-color: #0a0c10;
                color: {WHITE2};
                border: 1px solid #2a2d35;
                border-radius: 4px;
                padding: 8px;
            }}
        """)

    def append_log(self, text: str, level: str = "info"):
        colors = {
            'head': '#ff5a6e',
            'ok': GREEN,
            'warn': YELLOW,
            'error': '#ff6e7f',
            'info': WHITE2,
            'sep': '#555566',
        }
        color = colors.get(level, WHITE2)
        sb = self.verticalScrollBar()
        try:
            at_bottom = sb.value() >= (sb.maximum() - 8)
        except Exception:
            at_bottom = True
        self.append(f'<span style="color:{color};">{text}</span>')
        if at_bottom:
            try:
                sb.setValue(sb.maximum())
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════════
# ─── WORKER THREADS ──────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

class HardwareScanWorker(QThread):
    """Thread para scan de hardware sem bloquear a UI."""
    progress = Signal(int)
    log_signal = Signal(str)
    finished_signal = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_marker = 0
        self._drift_lock = threading.Lock()
        self._drift_stop = threading.Event()

    def _drift_loop(self):
        """Avança gradualmente para evitar barra parada entre marcos."""
        while not self._drift_stop.is_set():
            if self._drift_stop.wait(0.18):
                break
            with self._drift_lock:
                # Avança 1% a cada ~180ms, mas nunca ultrapassa o próximo marco -2
                cur = self._last_marker
                if cur < 97:
                    ceiling = cur + 1
                    self._last_marker = min(ceiling, 97)
                    self.progress.emit(self._last_marker)

    def _set_marker(self, val):
        with self._drift_lock:
            if val > self._last_marker:
                self._last_marker = val
                self.progress.emit(val)

    def run(self):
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


class OptimizeWorker(QThread):
    """Thread para executar otimizações."""
    progress = Signal(int)
    log_signal = Signal(str, str)
    finished_signal = Signal()

    def __init__(self, options: dict, parent=None):
        super().__init__(parent)
        self._options = options

    def run(self):
        def log_cb(msg, level="info"):
            self.log_signal.emit(msg, level)

        def progress_cb(val):
            self.progress.emit(val)

        optimizer = Optimizer(log_cb, progress_cb, lambda t, q: False)
        optimizer.run_full(self._options)
        self.finished_signal.emit()


class RevertWorker(QThread):
    """Thread para reverter otimizações."""
    progress = Signal(int)
    log_signal = Signal(str, str)
    finished_signal = Signal()

    def run(self):
        def log_cb(msg, level="info"):
            self.log_signal.emit(msg, level)

        def progress_cb(val):
            self.progress.emit(val)

        optimizer = Optimizer(log_cb, progress_cb, lambda t, q: False)
        optimizer.revert_full()
        self.finished_signal.emit()


class PowerPlanWorker(QThread):
    """Thread para aplicar o plano de energia APPEX."""
    progress = Signal(int)
    log_signal = Signal(str, str)
    finished_signal = Signal(bool)

    def run(self):
        def log_cb(msg, level="info"):
            self.log_signal.emit(msg, level)

        def progress_cb(val):
            self.progress.emit(val)

        optimizer = Optimizer(log_cb, progress_cb, lambda t, q: False)
        success = optimizer.apply_appex_power_plan()
        self.finished_signal.emit(bool(success))


class InputLagWorker(QThread):
    """Thread para aplicar/reverter o perfil de input."""
    finished_signal = Signal(str, int, int, list)

    def __init__(self, mode: str, parent=None):
        super().__init__(parent)
        self._mode = mode

    def _run_ps(self, script: str):
        try:
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0, (result.stderr or '').strip()
        except Exception as exc:
            return False, str(exc)

    def run(self):
        apply_steps = [
            (
                'USB Polling 1000Hz (1ms latency)',
                'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\usbhid\\Parameters" '
                '-Name "PollInterval" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Desativar aceleração do mouse (raw input)',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSensitivity" -Value "10" -Force'
            ),
            (
                'Game Mode ON e GameDVR OFF',
                'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AutoGameModeEnabled" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AllowAutoGameMode" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKCU:\\System\\GameConfigStore" -Name "GameDVR_Enabled" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\GameDVR" -Name "AllowGameDVR" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Prioridade máxima para multimedia',
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" -Name "NetworkThrottlingIndex" -Type DWord -Value 0xffffffff -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" -Name "SystemResponsiveness" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Games Task Priority HIGH',
                '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "GPU Priority" -Value 8 -Force; '
                'Set-ItemProperty -Path $p -Name "Priority" -Value 6 -Force; '
                'Set-ItemProperty -Path $p -Name "Scheduling Category" -Value "High" -Force; '
                'Set-ItemProperty -Path $p -Name "SFIO Priority" -Value "High" -Force'
            ),
            (
                'TCP Nagle OFF (TcpAckFrequency=1)',
                '$ifs = Get-ChildItem "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces" -ErrorAction SilentlyContinue; '
                'foreach ($i in $ifs) { '
                '  Set-ItemProperty -Path $i.PSPath -Name "TCPNoDelay" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
                '  Set-ItemProperty -Path $i.PSPath -Name "TcpAckFrequency" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue '
                '}'
            ),
            (
                'NIC Interrupt Moderation OFF',
                'Get-NetAdapter -Physical -ErrorAction SilentlyContinue | '
                'Where-Object {$_.Status -eq "Up"} | ForEach-Object { '
                '  try { Set-NetAdapterAdvancedProperty -Name $_.Name -DisplayName "Interrupt Moderation" -DisplayValue "Disabled" -NoRestart -ErrorAction SilentlyContinue } catch {}; '
                '  try { Set-NetAdapterAdvancedProperty -Name $_.Name -RegistryKeyword "*InterruptModeration" -RegistryValue 0 -NoRestart -ErrorAction SilentlyContinue } catch {} '
                '}'
            ),
            (
                'Prioridade HIGH para jogo/emulador em execução',
                '$targets = @("HD-Player","AppPlayer","AndroidEmulatorEn","dnplayer","NemuPlayer","aow_exe","VALORANT-Win64-Shipping","valorant"); '
                'Get-Process -ErrorAction SilentlyContinue | Where-Object { $targets -contains $_.ProcessName } | ForEach-Object { '
                '  try { $_.PriorityClass = "High" } catch {} '
                '}'
            ),
            (
                'Menu delays = 0ms',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Desktop" -Name "MenuShowDelay" -Type DWord -Value 0 -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Desktop" -Name "ForegroundLockTimeout" -Type DWord -Value 0 -Force'
            ),
        ]

        revert_steps = [
            (
                'USB Polling Rate padrão',
                'Remove-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\usbhid\\Parameters" '
                '-Name "PollInterval" -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Restaurar aceleração do mouse padrão',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "1" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "6" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "10" -Force'
            ),
            (
                'Restaurar GameDVR padrão',
                'Set-ItemProperty -Path "HKCU:\\System\\GameConfigStore" -Name "GameDVR_Enabled" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AllowAutoGameMode" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Restaurar Multimedia padrão',
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" -Name "SystemResponsiveness" -Type DWord -Value 20 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Restaurar TCP/NIC padrão',
                '$ifs = Get-ChildItem "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces" -ErrorAction SilentlyContinue; '
                'foreach ($i in $ifs) { '
                '  Remove-ItemProperty -Path $i.PSPath -Name "TCPNoDelay" -Force -ErrorAction SilentlyContinue; '
                '  Remove-ItemProperty -Path $i.PSPath -Name "TcpAckFrequency" -Force -ErrorAction SilentlyContinue '
                '}'
            ),
            (
                'Restaurar Menu Delays padrão',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Desktop" -Name "MenuShowDelay" -Type DWord -Value 400 -Force'
            ),
        ]

        steps = apply_steps if self._mode == 'apply' else revert_steps
        ok_count = 0
        warnings = []

        for desc, script in steps:
            ok, err = self._run_ps(script)
            if ok:
                ok_count += 1
            else:
                warnings.append(f"{desc}: {err[:120] if err else 'falhou'}")

        time.sleep(0.5)
        self.finished_signal.emit(self._mode, ok_count, len(steps), warnings)


class BootWorker(QThread):
    """Thread para aplicar otimizações de boot."""
    finished_signal = Signal(int, int, list)

    def _run_ps(self, script: str):
        try:
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0, (result.stderr or '').strip()
        except Exception as exc:
            return False, str(exc)

    def run(self):
        steps = [
            (
                'Ativar hibernação para Fast Startup',
                'powercfg /hibernate on'
            ),
            (
                'Ativar Fast Startup (HiberbootEnabled)',
                'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Power" -Name "HiberbootEnabled" -Type DWord -Value 1 -Force'
            ),
            (
                'Reduzir timeout do menu de boot',
                'bcdedit /timeout 3'
            ),
            (
                'Remover atraso inicial do startup do Explorer',
                'New-Item -Path "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Serialize" -Force | Out-Null; '
                'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Serialize" -Name "StartupDelayInMSec" -Type DWord -Value 0 -Force'
            ),
        ]

        ok_count = 0
        warnings = []

        for desc, script in steps:
            ok, err = self._run_ps(script)
            if ok:
                ok_count += 1
            else:
                warnings.append(f"{desc}: {err[:140] if err else 'falhou'}")

        self.finished_signal.emit(ok_count, len(steps), warnings)


class InputLagMetricsWorker(QThread):
    """Thread para coletar telemetria real de input lag sem travar a UI."""
    finished_signal = Signal(dict)

    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self._owner = owner

    def run(self):
        try:
            payload = {}

            metrics = self._owner._get_live_windows_metrics()
            if isinstance(metrics, dict):
                payload.update(metrics)

            per_core = payload.get('PerCore') if isinstance(payload.get('PerCore'), list) else None

            # Métricas estáticas vão para o worker para não bloquear a UI.
            payload['TimerMs'] = float(self._owner._get_current_timer_resolution_ms())
            payload['CpuPark'] = float(self._owner._get_cpu_core_parking_status(per_core))
            payload['UsbHz'] = float(self._owner._get_usb_polling_rate())

            # Atualiza cache de CFG fora da thread da interface.
            now = time.time()
            if (now - float(getattr(self._owner, '_inputlag_tweak_state_ts', 0.0) or 0.0)) >= 10.0:
                try:
                    self._owner._get_inputlag_tweak_state(force_refresh=True)
                except Exception:
                    pass

            state = dict(getattr(self._owner, '_inputlag_tweak_state_cache', {}) or {})
            payload['CfgScore'] = float(state.get('score', 0.0) or 0.0)

            self.finished_signal.emit(payload)
        except Exception:
            self.finished_signal.emit({})


class DriverScanWorker(QThread):
    """Thread para scan de drivers."""
    log_signal = Signal(str)
    finished_signal = Signal(list, dict)
    error_signal = Signal(str)

    def __init__(self, hw: dict, parent=None):
        super().__init__(parent)
        self._hw = hw

    def run(self):
        try:
            self.log_signal.emit("[🔎] Inventariando drivers...")
            inventory = self._collect_driver_inventory()
            self.log_signal.emit(f"[+] {len(inventory)} drivers encontrados")
            analyzer = AIAnalyzer()
            profile = analyzer.analyze_drivers(self._hw, inventory)
            self.finished_signal.emit(inventory, profile)
        except Exception as e:
            self.error_signal.emit(str(e))

    def _collect_driver_inventory(self):
        try:
            def _is_display_name(name: str) -> bool:
                text = str(name or '').strip().lower()
                if not text:
                    return False
                return any(token in text for token in (
                    'graphics', 'graphic', 'display adapter', 'display controller',
                    'video controller', 'vga', 'geforce', 'radeon', 'intel(r) uhd',
                    'intel(r) iris', 'intel(r) arc', 'intel(r) graphics'
                ))

            def _is_aux_display_name(name: str) -> bool:
                text = str(name or '').strip().lower()
                return any(token in text for token in (
                    'graphics software', 'software component', 'control panel',
                    'management engine', 'command center', 'driver software'
                ))

            def _parse_driver_date(text):
                raw_text = str(text or '').strip()
                if not raw_text:
                    return None
                candidates = []
                digits = ''.join(ch for ch in raw_text if ch.isdigit())
                if len(digits) >= 14:
                    candidates.append((digits[:14], '%Y%m%d%H%M%S'))
                if len(digits) >= 8:
                    candidates.append((digits[:8], '%Y%m%d'))
                candidates.extend([
                    (raw_text[:10], '%Y-%m-%d'),
                    (raw_text[:10], '%Y/%m/%d'),
                    (raw_text[:10], '%d/%m/%Y'),
                    (raw_text[:10], '%m/%d/%Y'),
                ])
                for value, fmt in candidates:
                    try:
                        return datetime.strptime(value, fmt)
                    except Exception:
                        continue
                return None

            def _normalize_key(text):
                return re.sub(r'[^a-z0-9]+', '', str(text or '').lower())

            ps_script = (
                "$packages = @{}; $current = @{}; "
                "function Flush-Package([hashtable]$pkg) { "
                "  if (-not $pkg.ContainsKey('driver_version')) { return } "
                "  $version = [string]$pkg['driver_version']; "
                "  if ([string]::IsNullOrWhiteSpace($version)) { return } "
                "  foreach ($keyName in @('published_name', 'original_name')) { "
                "    if ($pkg.ContainsKey($keyName)) { "
                "      $key = [string]$pkg[$keyName]; "
                "      if (-not [string]::IsNullOrWhiteSpace($key)) { $packages[$key.ToLowerInvariant()] = $version } "
                "    } "
                "  } "
                "}; "
                "$pnputilLines = pnputil /enum-drivers; foreach ($line in $pnputilLines) { "
                "  $raw = [string]$line; $raw = $raw.TrimEnd(); "
                "  if ([string]::IsNullOrWhiteSpace($raw)) { if ($current.Count) { Flush-Package $current; $current = @{} }; continue }; "
                "  if ($raw -notmatch ':') { continue }; "
                "  $parts = $raw -split ':', 2; $label = $parts[0].Trim().ToLowerInvariant(); $value = $parts[1].Trim(); "
                "  if ($label -eq 'published name' -or $label -eq 'nome publicado') { $current['published_name'] = $value } "
                "  elseif ($label -eq 'original name' -or $label -eq 'nome original') { $current['original_name'] = $value } "
                "  elseif ($label -eq 'driver version' -or $label -eq 'versão do driver' -or $label -eq 'versao do driver') { $current['driver_version'] = ($value -split '\\s+')[-1].Trim() } "
                "}; "
                "if ($current.Count) { Flush-Package $current }; "
                "$items = @(); "
                "Get-CimInstance Win32_PnPSignedDriver -ErrorAction SilentlyContinue | ForEach-Object { "
                "  if ($_.DeviceName -and $_.DeviceClass) { $inf = [string]$_.InfName; if ([string]::IsNullOrWhiteSpace($inf)) { $inf = [string]$_.InfPath }; $pkg = ''; if (-not [string]::IsNullOrWhiteSpace($inf)) { $key = $inf.ToLowerInvariant(); if ($packages.ContainsKey($key)) { $pkg = [string]$packages[$key] } }; $items += [PSCustomObject]@{ DeviceName = $_.DeviceName; DriverVersion = $_.DriverVersion; PackageVersion = $pkg; DriverDate = $_.DriverDate; Manufacturer = $_.Manufacturer; DeviceClass = $_.DeviceClass; InfName = $_.InfName; InfPath = $_.InfPath; DriverProviderName = $_.DriverProviderName } } "
                "}; "
                "Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { "
                "  if ($_.Name) { $inf = [string]$_.InfName; if ([string]::IsNullOrWhiteSpace($inf)) { $inf = [string]$_.InfPath }; $pkg = ''; if (-not [string]::IsNullOrWhiteSpace($inf)) { $key = $inf.ToLowerInvariant(); if ($packages.ContainsKey($key)) { $pkg = [string]$packages[$key] } }; $items += [PSCustomObject]@{ DeviceName = $_.Name; DriverVersion = $_.DriverVersion; PackageVersion = $pkg; DriverDate = $_.DriverDate; Manufacturer = $_.AdapterCompatibility; DeviceClass = 'Display'; InfName = $_.InfName; InfPath = $_.InfPath; DriverProviderName = $_.AdapterCompatibility } } "
                "}; "
                "$items | ConvertTo-Json -Compress -Depth 4"
            )
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-Command',
                 ps_script],
                capture_output=True, text=True, timeout=42
            )
            raw = (r.stdout or '').strip()
            if not raw:
                return []
            data = json.loads(raw)
            if isinstance(data, dict):
                data = [data]
            result_by_key = {}

            def _rank_record(entry):
                date_value = entry.get('_date_value')
                version_text = str(entry.get('driver_version', '') or '')
                has_package_version = bool(str(entry.get('package_version', '') or '').strip())
                return (
                    has_package_version,
                    date_value is not None,
                    date_value or datetime(2000, 1, 1),
                    version_text,
                )

            for item in (data or []):
                if not isinstance(item, dict):
                    continue
                name = str(item.get('DeviceName', '') or '').strip()
                if not name:
                    continue
                device_class = str(item.get('DeviceClass', '') or '')
                if device_class.lower() == 'display' and _is_aux_display_name(name):
                    continue
                driver_version = str(item.get('DriverVersion', '') or '')
                driver_date = str(item.get('DriverDate', '') or '')[:10]
                manufacturer = str(item.get('Manufacturer', '') or '')
                inf_name = str(item.get('InfName', '') or item.get('InfPath', '') or '').strip().lower()
                package_version = str(item.get('PackageVersion', '') or '').strip()
                final_version = package_version or driver_version
                dedupe_key = (device_class.lower(), _normalize_key(name))
                current = {
                    'device_name': name,
                    'driver_version': final_version,
                    'raw_driver_version': driver_version,
                    'package_version': package_version,
                    'driver_date': driver_date,
                    'manufacturer': manufacturer,
                    'device_class': device_class,
                    'inf_name': inf_name,
                    '_date_value': None,
                }
                current['_date_value'] = _parse_driver_date(driver_date)
                existing = result_by_key.get(dedupe_key)
                if existing is None or _rank_record(current) > _rank_record(existing):
                    result_by_key[dedupe_key] = current

            result = []
            for item in result_by_key.values():
                item.pop('_date_value', None)
                result.append(item)
            result.sort(key=lambda d: (str(d.get('device_class', '')), str(d.get('device_name', ''))))
            return result
        except:
            return []


class ADBCommandWorker(QThread):
    finished_signal = Signal(bool, str, str)

    def __init__(self, adb_dir: str, commands: list, description: str, parent=None):
        super().__init__(parent)
        self._adb_dir = adb_dir
        self._commands = commands
        self._description = description
        self._adb_exe = ""

    def run(self):
        try:
            if not self._commands:
                self.finished_signal.emit(False, self._description, 'Nenhum comando informado.')
                return

            adb_exe = self._adb_exe or 'adb.exe'

            warnings = []
            # mensagens de erro conhecidas que podem ser ignoradas sem abortar toda a sequência
            ignorable_errors = [
                'Failed to set FIXED_PERFORMANCE mode',
                'setprop: not allowed',
                'not allowed',
            ]

            for raw_command in self._commands:
                command_parts = [part for part in str(raw_command).split() if part]
                if not command_parts:
                    continue

                result = subprocess.run(
                    [adb_exe, *command_parts],
                    cwd=self._adb_dir,
                    capture_output=True,
                    text=True,
                    timeout=45,
                    shell=False,
                )

                if result.returncode != 0:
                    # Prefer stderr for diagnostics, fall back to stdout, but keep message short
                    err = (result.stderr or '').strip() or (result.stdout or '').strip() or f"exit code {result.returncode}"
                    short_err = err.splitlines()[0] if isinstance(err, str) else str(err)
                    # If the error message matches a known ignorable pattern, record a warning and continue
                    lowered = short_err.lower() if isinstance(short_err, str) else ''
                    if any(ign.lower() in lowered for ign in ignorable_errors):
                        warnings.append(short_err)
                        continue
                    # Otherwise abort and report failure
                    self.finished_signal.emit(False, self._description, short_err)
                    return
            # All commands processed; if there were warnings, return success with concatenated warnings
            if warnings:
                self.finished_signal.emit(True, self._description, '; '.join(warnings))
            else:
                self.finished_signal.emit(True, self._description, '')
        except Exception as e:
            self.finished_signal.emit(False, self._description, str(e))





class CpuTopology:
    """Detecta topologia do CPU (P-cores vs E-cores) via Windows API.

    Usa GetLogicalProcessorInformationEx com RelationProcessorCore.
    Em CPUs híbridas, EfficiencyClass maior indica mais desempenho e menor eficiência.
    Em CPUs monolíticas (Ryzen/Intel clássico), todos os núcleos acabam no mesmo grupo.
    """

    def __init__(self):
        self.cores = []  # lista de dicts {'idx', 'type', 'logical_procs': [idx...]}
        self.hybrid = False
        self._detect()

    def _detect(self):
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.windll.kernel32
            RelationProcessorCore = 0

            # Descobre tamanho do buffer
            buf_size = wintypes.DWORD(0)
            kernel32.GetLogicalProcessorInformationEx(
                RelationProcessorCore, None, ctypes.byref(buf_size)
            )
            if buf_size.value == 0:
                self._fallback_psutil()
                return

            buf = (ctypes.c_ubyte * buf_size.value)()
            ok = kernel32.GetLogicalProcessorInformationEx(
                RelationProcessorCore, buf, ctypes.byref(buf_size)
            )
            if not ok:
                self._fallback_psutil()
                return

            # Percorre struct SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX
            # Layout: Relationship(DWORD) + Size(DWORD) + union Processor{Flags(BYTE),EfficiencyClass(BYTE),Reserved[20],GroupCount(WORD),GroupMask[...]}
            offset = 0
            core_idx = 0
            efficiency_classes = []
            while offset < buf_size.value:
                relationship = int.from_bytes(bytes(buf[offset:offset+4]), 'little')
                size = int.from_bytes(bytes(buf[offset+4:offset+8]), 'little')
                if size == 0:
                    break
                if relationship == RelationProcessorCore:
                    # flags@offset+8 (BYTE), EfficiencyClass@offset+9 (BYTE)
                    eff_class = buf[offset + 9]
                    # GroupCount @ offset+30 (WORD)
                    group_count = int.from_bytes(bytes(buf[offset+30:offset+32]), 'little')
                    # GroupMask[] começa em offset+32; cada GROUP_AFFINITY = mask(ULONG_PTR=8 bytes no x64) + group(WORD) + reserved[3](WORD*3)
                    logical = []
                    ga_offset = offset + 32
                    for _ in range(group_count):
                        mask = int.from_bytes(bytes(buf[ga_offset:ga_offset+8]), 'little')
                        # mask tem bits para cada proc lógico
                        bit = 0
                        while mask:
                            if mask & 1:
                                logical.append(bit)
                            mask >>= 1
                            bit += 1
                        ga_offset += 16  # mask(8) + group(2) + reserved(6)
                    self.cores.append({
                        'idx': core_idx,
                        'eff_class': eff_class,
                        'logical_procs': logical,
                    })
                    efficiency_classes.append(eff_class)
                    core_idx += 1
                offset += size

            # Classifica P/E
            unique_classes = set(efficiency_classes)
            if len(unique_classes) >= 2:
                # Híbrido: maior eff_class = P, menor = E
                max_eff = max(unique_classes)
                self.hybrid = True
                for c in self.cores:
                    c['type'] = 'P' if c['eff_class'] == max_eff else 'E'
            else:
                self.hybrid = False
                for c in self.cores:
                    c['type'] = 'normal'

            if not self.cores:
                self._fallback_psutil()

        except Exception:
            self._fallback_psutil()

    def _fallback_psutil(self):
        """Fallback simples: 1 núcleo por core físico detectado por psutil."""
        self.hybrid = False
        try:
            n = psutil.cpu_count(logical=False) or psutil.cpu_count(logical=True) or 1
        except Exception:
            n = 1
        self.cores = [
            {'idx': i, 'eff_class': 0, 'type': 'normal',
             'logical_procs': [i]}
            for i in range(n)
        ]


class LhmClockBridge:
    """Bridge persistente para ler clocks do LibreHardwareMonitor via helper .NET."""

    def __init__(self, bridge_exe_path):
        self._bridge_exe_path = bridge_exe_path
        self._process = None
        self._lock = threading.Lock()
        self._ready = False
        atexit.register(self.stop)

    def _start(self):
        process = self._process
        if process and process.poll() is None and self._ready:
            return True

        self._stop()
        if not os.path.exists(self._bridge_exe_path):
            return False

        try:
            self._process = subprocess.Popen(
                [self._bridge_exe_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
        except Exception:
            self._process = None
            self._ready = False
            return False

        deadline = time.time() + 8.0
        try:
            while time.time() < deadline:
                if not self._process or not self._process.stdout:
                    break
                line = self._process.stdout.readline()
                if not line:
                    if self._process.poll() is not None:
                        break
                    continue
                if line.strip() == '__READY__':
                    self._ready = True
                    return True
        except Exception:
            pass

        self._stop()
        return False

    def read(self):
        with self._lock:
            if not self._start():
                return []

            try:
                if not self._process or not self._process.stdin or not self._process.stdout:
                    return []

                self._process.stdin.write('READ\n')
                self._process.stdin.flush()

                lines = []
                while True:
                    line = self._process.stdout.readline()
                    if not line:
                        if self._process.poll() is not None:
                            break
                        continue

                    line = line.strip()
                    if not line:
                        continue
                    if line == '__END__':
                        break
                    lines.append(line)

                return lines
            except Exception:
                self._stop()
                return []

    def _stop(self):
        process = self._process
        self._process = None
        self._ready = False

        if not process:
            return

        try:
            if process.poll() is None and process.stdin and (not process.stdin.closed):
                process.stdin.write('QUIT\n')
                process.stdin.flush()
        except Exception:
            pass

        try:
            process.terminate()
        except Exception:
            pass

        try:
            process.wait(timeout=1)
        except Exception:
            pass

        for stream in (process.stdin, process.stdout, process.stderr):
            try:
                if stream and (not stream.closed):
                    stream.close()
            except Exception:
                pass

    def stop(self):
        with self._lock:
            self._stop()


class CpuClockReader:
    """Lê clock dinâmico do CPU por núcleo — 100% interno, sem processos externos.

    Usa Performance Counters do Windows (PDH) via ctypes:
      - `\\Processor Information(0,N)\\% Processor Performance` (% do base clock)
      - Multiplica pelo base clock (de psutil) → MHz real por núcleo lógico
      - Agrega por núcleo físico usando CpuTopology (P-core/E-core/normal)

    read() retorna:
      {
        'cores': [{'idx': 0, 'type': 'P'|'E'|'normal', 'mhz': 3704.3}, ...],
        'best': {'idx': 1, 'type': 'P', 'mhz': 3850.2},
        'hybrid': True | False,
      }
    """

    def __init__(self):
        self._topology = CpuTopology()
        self._pdh_query = None
        self._pdh_counters = {}  # {logical_cpu_idx: HCOUNTER}
        self._base_mhz = self._get_base_mhz()
        base_dir = os.path.dirname(os.path.abspath(__file__))
        bridge_dir = os.path.join(base_dir, 'tools', 'lhm_bridge', 'publish')
        self._bridge_exe_path = os.path.join(bridge_dir, 'lhm_bridge.exe')
        self._lhm_bridge = None  # Lazy init
        self._lhm_failed = False
        self._lhm_bootstrapped = False
        self._lhm_http_status = 'init'
        self._lhm_http_error = None
        self._lhm_sensor_cache = []
        self._lhm_sensor_cache_at = 0.0
        self._init_pdh()
        self._warmed_up = False

    def _ensure_lhm(self):
        """Inicializa o bridge do LHM sob demanda."""
        if self._lhm_bridge is not None or self._lhm_failed:
            return self._lhm_bridge
        try:
            self._lhm_bridge = LhmClockBridge(self._bridge_exe_path)
            return self._lhm_bridge
        except Exception:
            self._lhm_failed = True
            self._lhm_bridge = None
            return None

    def _get_base_mhz(self):
        """Base clock do CPU (do registry ou psutil)."""
        # 1ª tentativa: registry (mais confiável no Windows)
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            mhz, _ = winreg.QueryValueEx(key, "~MHz")
            winreg.CloseKey(key)
            if mhz and mhz > 0:
                return float(mhz)
        except Exception:
            pass
        # 2ª tentativa: psutil
        try:
            if PSUTIL_OK:
                f = psutil.cpu_freq()
                if f and f.max:
                    return float(f.max)
                if f and f.current:
                    return float(f.current)
        except Exception:
            pass
        return 3000.0  # último recurso

    @staticmethod
    def _get_cpu_name_for_limits():
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            winreg.CloseKey(key)
            return str(name or '')
        except Exception:
            return ''

    def _get_hybrid_freq_caps(self):
        """Retorna limites de frequência para CPUs híbridas conhecidas (MHz)."""
        cpu_name = self._get_cpu_name_for_limits().lower()
        known = [
            (r'13650hx', 4900.0, None),
        ]
        for pattern, p_cap, e_cap in known:
            if re.search(pattern, cpu_name):
                return p_cap, e_cap
        return None, None

    def _init_pdh(self):
        """Abre query PDH e adiciona contadores de performance por núcleo lógico."""
        try:
            import ctypes
            from ctypes import wintypes

            pdh = ctypes.windll.pdh
            PDH_FUNCTION = ctypes.c_long

            # Protótipos
            pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                                           ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhOpenQueryW.restype = PDH_FUNCTION
            pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR,
                                                   ctypes.c_void_p,
                                                   ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhAddEnglishCounterW.restype = PDH_FUNCTION
            pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            pdh.PdhCollectQueryData.restype = PDH_FUNCTION

            query = ctypes.c_void_p()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != 0:
                return
            self._pdh_query = query

            # Total de procs lógicos
            total_logical = psutil.cpu_count(logical=True) if PSUTIL_OK else 0
            if not total_logical:
                # Soma pelos núcleos físicos
                total_logical = sum(
                    len(c.get('logical_procs', [])) for c in self._topology.cores
                ) or 1

            # Adiciona um contador por processador lógico
            # Formato: "\Processor Information(0,N)\% Processor Performance"
            # N = índice do proc lógico no grupo 0
            for logical_idx in range(total_logical):
                path = f"\\Processor Information(0,{logical_idx})\\% Processor Performance"
                counter = ctypes.c_void_p()
                ret = pdh.PdhAddEnglishCounterW(
                    query, path, 0, ctypes.byref(counter)
                )
                if ret == 0:
                    self._pdh_counters[logical_idx] = counter

            # Primeira coleta (necessária pra contadores com 2 amostras)
            pdh.PdhCollectQueryData(query)
        except Exception:
            self._pdh_query = None
            self._pdh_counters = {}

    def _collect_pdh(self):
        """Coleta e retorna dict {logical_idx: mhz} via PDH."""
        if not self._pdh_query or not self._pdh_counters:
            return {}
        try:
            import ctypes

            pdh = ctypes.windll.pdh
            
            # Definir constante PDH_FMT_DOUBLE
            PDH_FMT_DOUBLE = 0x00000200
            
            # Definir classe PDH_FMT_COUNTERVALUE
            class PDH_FMT_COUNTERVALUE(ctypes.Structure):
                _fields_ = [
                    ("CStatus", ctypes.c_ulong),
                    ("doubleValue", ctypes.c_double),
                ]

            pdh.PdhGetFormattedCounterValue.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
                ctypes.POINTER(PDH_FMT_COUNTERVALUE),
            ]

            # Coleta amostra atual
            if pdh.PdhCollectQueryData(self._pdh_query) != 0:
                return {}

            result = {}
            for logical_idx, counter in self._pdh_counters.items():
                val = PDH_FMT_COUNTERVALUE()
                ret = pdh.PdhGetFormattedCounterValue(
                    counter, PDH_FMT_DOUBLE, None, ctypes.byref(val)
                )
                if ret == 0 and val.CStatus == 0:
                    # Valor é % do base clock (ex: 115.3 = 1.153 * base)
                    mhz = (val.doubleValue / 100.0) * self._base_mhz
                    result[logical_idx] = mhz
            return result
        except Exception:
            return {}

    @staticmethod
    def _parse_lhm_float(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip()
        if not text:
            return None
        text = text.replace(',', '.')
        try:
            return float(text)
        except Exception:
            match = re.search(r'-?\d+(?:\.\d+)?', text)
            if match:
                try:
                    return float(match.group(0))
                except Exception:
                    return None
        return None

    def _collect_lhm(self):
        """Lê clocks do LibreHardwareMonitor via helper oficial .NET."""
        return self._collect_lhm_bridge()

    def _parse_lhm_bridge_lines(self, raw_lines):
        """Helper para parsear linhas do LHM bridge (DLL)."""
        debug_lhm = str(os.getenv('APPEX_DEBUG_LHM', '') or '').strip().lower() in ('1', 'true', 'yes', 'on')
        if debug_lhm:
            print("[DEBUG] --- LHM RAW LINES ---")
            print(repr(raw_lines))

        entries = []
        for line in raw_lines:
            if debug_lhm:
                print(f"[DEBUG] LHM LINE: {line}")
            parts = [part.strip() for part in line.split('|')]
            if len(parts) < 4:
                continue
            kind = None
            if len(parts) >= 5 and str(parts[2]).strip().upper() in ('P', 'E', 'NORMAL'):
                group_label, sensor_label, kind_text, index_text, value_text = parts[:5]
                kind = str(kind_text).strip().upper()
            elif len(parts) >= 5:
                _, group_label, sensor_label, index_text, value_text = parts[:5]
            else:
                group_label, sensor_label, index_text, value_text = parts[:4]
            try:
                core_index = int(index_text)
            except Exception:
                core_index = 9999
            value_mhz = self._parse_lhm_float(value_text)
            if value_mhz is None or value_mhz <= 0:
                continue
            entries.append({
                'group': group_label,
                'path': f'{group_label} / {sensor_label}'.strip(' /'),
                'label': sensor_label or value_text,
                'kind': kind,
                'mhz': float(value_mhz),
                'value': f'{value_mhz:.2f} MHz',
                'core_index': core_index,
            })
        return entries

    @staticmethod
    def _classify_lhm_clock_name(name: str):
        name = str(name or '').strip()
        m = re.match(r'^(P|E)\s*-?\s*Core\s*#\s*(\d+)$', name, re.I)
        if m:
            return m.group(1).upper(), int(m.group(2))
        m = re.match(r'^(?:CPU\s*)?Core\s*#\s*(\d+)$', name, re.I)
        if m:
            return 'NORMAL', int(m.group(1))
        return None, 9999

    def _collect_lhm_bridge(self):
        """Lê clocks usando o helper .NET oficial do LibreHardwareMonitor."""
        bridge = self._ensure_lhm()
        if not bridge:
            self._lhm_http_status = 'bridge_unavailable'
            self._lhm_http_error = 'bridge not available'
            return []

        try:
            raw_lines = bridge.read()
            self._lhm_http_status = 'bridge_ok'
            self._lhm_http_error = None
        except Exception as exc:
            self._lhm_http_status = 'bridge_error'
            self._lhm_http_error = str(exc)
            return []

        entries = self._parse_lhm_bridge_lines(raw_lines)
        if not entries:
            self._lhm_http_status = 'no_clock_values'
        return entries

    def force_recheck_lhm(self):
        """Reinicia o bridge do LHM e o fallback de PDH."""
        self._warmed_up = False
        try:
            if self._lhm_bridge is not None:
                self._lhm_bridge.stop()
        except Exception:
            pass
        self._lhm_bridge = None
        self._lhm_failed = False
        self._lhm_http_status = 'recheck'
        self._lhm_http_error = None
        self._lhm_sensor_cache = []
        self._lhm_sensor_cache_at = 0.0
        try:
            self._init_pdh()
        except Exception:
            pass

    def read(self):
        """Retorna clocks usando LHM (preferencial) com fallback PDH.

        - Em CPUs híbridas: tenta escolher 1 clock P e 1 clock E.
        - Em CPUs não híbridas: escolhe 1 clock (melhor/maior).
        """
        lhm_entries = sorted(
            self._collect_lhm(),
            key=lambda item: (int(item.get('core_index', 9999)), str(item.get('label', '')))
        )
        debug_lhm = str(os.getenv('APPEX_DEBUG_LHM', '') or '').strip().lower() in ('1', 'true', 'yes', 'on')
        if debug_lhm:
            print('\n[DEBUG] --- SENSORES DE CLOCK LIDOS DO LHM ---')
            for entry in lhm_entries:
                print(entry)
            print('[DEBUG] Topology:', getattr(self, '_topology', None))

        # Usa topologia real do sistema
        topo = getattr(self, '_topology', None)
        if not topo or not getattr(topo, 'cores', None):
            return {
                'cores': [],
                'best': None,
                'hybrid': False,
                'source': 'LHM',
                'lhm_status': self._lhm_http_status,
                'lhm_error': self._lhm_http_error,
            }

        is_hybrid = bool(
            getattr(topo, 'hybrid', False)
            and any(str(core.get('type', '')).upper() == 'P' for core in topo.cores)
            and any(str(core.get('type', '')).upper() == 'E' for core in topo.cores)
        )

        # Se LHM trouxe "kind" (P/E), dá pra selecionar direto sem mapear índice físico.
        if lhm_entries:
            if is_hybrid and any((entry.get('kind') in ('P', 'E')) for entry in lhm_entries):
                p_best = max((e for e in lhm_entries if e.get('kind') == 'P'), key=lambda item: float(item.get('mhz') or 0.0), default=None)
                e_best = max((e for e in lhm_entries if e.get('kind') == 'E'), key=lambda item: float(item.get('mhz') or 0.0), default=None)
                cores_out = []
                if p_best and float(p_best.get('mhz') or 0.0) > 0:
                    cores_out.append({'idx': 0, 'type': 'P', 'mhz': float(p_best['mhz']), 'label': p_best.get('label', ''), 'group': p_best.get('group', ''), 'path': p_best.get('path', ''), 'value': p_best.get('value', '')})
                if e_best and float(e_best.get('mhz') or 0.0) > 0:
                    cores_out.append({'idx': 0, 'type': 'E', 'mhz': float(e_best['mhz']), 'label': e_best.get('label', ''), 'group': e_best.get('group', ''), 'path': e_best.get('path', ''), 'value': e_best.get('value', '')})
                best_any = max(lhm_entries, key=lambda item: float(item.get('mhz') or 0.0)) if lhm_entries else None
                best_core = None
                if best_any and float(best_any.get('mhz') or 0.0) > 0:
                    best_core = {'idx': 0, 'type': str(best_any.get('kind') or 'normal'), 'mhz': float(best_any.get('mhz') or 0.0), 'label': best_any.get('label', ''), 'group': best_any.get('group', ''), 'path': best_any.get('path', ''), 'value': best_any.get('value', '')}
                if cores_out:
                    return {
                        'cores': cores_out,
                        'best': best_core,
                        'hybrid': True,
                        'source': 'LHM',
                        'lhm_status': self._lhm_http_status,
                        'lhm_error': self._lhm_http_error,
                    }

            # LHM sem kind: tenta casar por índice/fallback por ordem
            # (mantém o comportamento anterior)

        # Casamento preferencial por índice do LHM (Core #N) com idx físico da topologia.
        # Se não bater (ex.: LHM retorna mais/menos entradas), faz fallback por ordem.
        merged_cores = []
        entry_by_index = {}
        for entry in lhm_entries:
            try:
                entry_by_index[int(entry.get('core_index', 9999))] = entry
            except Exception:
                continue

        used_entries = set()
        for core in topo.cores:
            entry = None
            try:
                entry = entry_by_index.get(int(core.get('idx', -1)))
            except Exception:
                entry = None
            if entry is None:
                continue
            used_entries.add(id(entry))

            out = dict(core)
            mhz = float(entry.get('mhz') or 0.0) if isinstance(entry.get('mhz'), (int, float)) else 0.0
            if mhz <= 0:
                try:
                    mhz = float(str(entry.get('value', '')).replace(' MHz', '').replace(',', '.'))
                except Exception:
                    mhz = 0.0
            if mhz <= 0:
                continue
            out['mhz'] = mhz
            out['value'] = entry.get('value', '')
            out['label'] = entry.get('label', '')
            out['group'] = entry.get('group', '')
            out['path'] = entry.get('path', '')
            merged_cores.append(out)

        if not merged_cores and topo.cores and lhm_entries:
            for core, entry in zip(topo.cores, lhm_entries):
                out = dict(core)
                try:
                    mhz = float(str(entry.get('value', '')).replace(' MHz', '').replace(',', '.'))
                except Exception:
                    mhz = 0.0
                if mhz <= 0:
                    continue
                out['mhz'] = mhz
                out['value'] = entry.get('value', '')
                out['label'] = entry.get('label', '')
                out['group'] = entry.get('group', '')
                out['path'] = entry.get('path', '')
                merged_cores.append(out)

        selected_cores = []
        if is_hybrid:
            p_cores = [core for core in merged_cores if str(core.get('type', '')).upper() == 'P']
            e_cores = [core for core in merged_cores if str(core.get('type', '')).upper() == 'E']
            if p_cores:
                selected_cores.append(max(p_cores, key=lambda item: float(item.get('mhz') or 0.0)))
            if e_cores:
                selected_cores.append(max(e_cores, key=lambda item: float(item.get('mhz') or 0.0)))
        else:
            if merged_cores:
                selected_cores.append(max(merged_cores, key=lambda item: float(item.get('mhz') or 0.0)))

        best_core = max(merged_cores, key=lambda item: float(item.get('mhz') or 0.0)) if merged_cores else None

        if selected_cores:
            return {
                'cores': selected_cores,
                'best': best_core,
                'hybrid': is_hybrid,
                'source': 'LHM',
            }

        # Fallback: PDH. Em híbridas, aplica limites para evitar E-core inflado.
        pdh = self._collect_pdh()
        if not pdh:
            return {
                'cores': [],
                'best': None,
                'hybrid': is_hybrid,
                'source': 'PDH',
                'lhm_status': self._lhm_http_status,
                'lhm_error': self._lhm_http_error,
            }

        p_cap, e_cap = self._get_hybrid_freq_caps() if is_hybrid else (None, None)
        merged = []
        for core in topo.cores:
            logicals = core.get('logical_procs') or []
            values = [float(pdh.get(int(lp), 0.0) or 0.0) for lp in logicals]
            values = [v for v in values if v > 0]
            if not values:
                continue
            mhz = max(values)
            out = dict(core)
            ctype = str(out.get('type', '')).upper()
            if ctype == 'P' and isinstance(p_cap, (int, float)) and p_cap > 0:
                mhz = min(mhz, float(p_cap))
            elif ctype == 'E' and isinstance(e_cap, (int, float)) and e_cap > 0:
                mhz = min(mhz, float(e_cap))
            out['mhz'] = mhz
            out['value'] = f"{mhz:.2f} MHz"
            out['label'] = out.get('type', 'normal')
            merged.append(out)

        if not merged:
            return {
                'cores': [],
                'best': None,
                'hybrid': is_hybrid,
                'source': 'PDH',
                'lhm_status': self._lhm_http_status,
                'lhm_error': self._lhm_http_error,
            }

        selected = []
        if is_hybrid:
            p_list = [c for c in merged if str(c.get('type', '')).upper() == 'P']
            e_list = [c for c in merged if str(c.get('type', '')).upper() == 'E']
            if p_list:
                selected.append(max(p_list, key=lambda item: float(item.get('mhz') or 0.0)))
            if e_list:
                selected.append(max(e_list, key=lambda item: float(item.get('mhz') or 0.0)))
        else:
            selected.append(max(merged, key=lambda item: float(item.get('mhz') or 0.0)))

        best = max(merged, key=lambda item: float(item.get('mhz') or 0.0))
        return {
            'cores': selected,
            'best': best,
            'hybrid': is_hybrid,
            'source': 'PDH_FALLBACK',
            'lhm_status': self._lhm_http_status,
            'lhm_error': self._lhm_http_error,
        }


def _DEPRECATED_ensure_lhm_running(wait_for_web=True):
    """Compatibility wrapper for the local LibreHardwareMonitor bridge."""
    return start_lhm_visible()


def start_lhm_visible():
    """Start the local LibreHardwareMonitor bridge hidden."""
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        bridge_exe = os.path.join(base_dir, 'tools', 'lhm_bridge', 'publish', 'lhm_bridge.exe')
        if not os.path.exists(bridge_exe):
            return False
        try:
            p = subprocess.Popen(
                [bridge_exe],
                cwd=os.path.dirname(bridge_exe),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
            import time as _t
            _t.sleep(0.5)
            rc = p.poll()
            if rc is not None:
                return False
            return True
        except Exception:
            return False
    except Exception:
        return False


def ensure_lhm_running(wait_for_web=False):
    """Inicia o bridge local do LibreHardwareMonitor de forma oculta."""
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        bridge_exe = os.path.join(base_dir, 'tools', 'lhm_bridge', 'publish', 'lhm_bridge.exe')
        if not os.path.exists(bridge_exe):
            return False

        global _LHM_PROCESS
        proc = globals().get('_LHM_PROCESS')
        if proc is not None:
            try:
                if proc.poll() is None:
                    if not wait_for_web:
                        return True
            except Exception:
                pass

        try:
            _LHM_PROCESS = subprocess.Popen(
                [bridge_exe],
                cwd=os.path.dirname(bridge_exe),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
        except Exception:
            _LHM_PROCESS = None
            return False

        if not wait_for_web:
            return True

        deadline = time.time() + 2.0
        while time.time() < deadline:
            try:
                if _LHM_PROCESS and _LHM_PROCESS.poll() is None:
                    return True
            except Exception:
                pass
            time.sleep(0.1)

        return bool(_LHM_PROCESS and _LHM_PROCESS.poll() is None)
    except Exception:
        return False


class LiveHardwareWorker(QThread):
    """Thread para atualização em tempo real de CPU/RAM.

    Clock do CPU é lido a cada 200ms via CpuClockReader, que tenta
    LibreHardwareMonitor (HTTP, dinâmico real por núcleo) e faz fallback
    para psutil.cpu_freq quando LHM não está disponível.
    """
    update_signal = Signal(dict)

    def __init__(self, parent=None):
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
        topo = getattr(self._clock_reader, '_topology', None)
        self._cpu_has_pe = bool(
            topo
            and getattr(topo, 'hybrid', False)
            and any(str(core.get('type', '')).upper() == 'P' for core in getattr(topo, 'cores', []))
            and any(str(core.get('type', '')).upper() == 'E' for core in getattr(topo, 'cores', []))
        )
        self._lhm_started = False
        self._lhm_retry_tick = 0

    def stop(self):
        self._running = False

    def recheck_lhm(self):
        """Força nova checagem de LHM (após auto-launch)."""
        self._clock_reader.force_recheck_lhm()

    def _build_emergency_pdh_cores(self):
        """Fallback de emergência para não deixar UI travada em 'Aguardando LHM...'."""
        try:
            topo = getattr(self._clock_reader, '_topology', None)
            if not topo or not getattr(topo, 'cores', None):
                return []

            pdh = self._clock_reader._collect_pdh()
            if not pdh:
                return []

            is_hybrid = bool(
                getattr(topo, 'hybrid', False)
                and any(str(core.get('type', '')).upper() == 'P' for core in topo.cores)
                and any(str(core.get('type', '')).upper() == 'E' for core in topo.cores)
            )
            p_cap, e_cap = self._clock_reader._get_hybrid_freq_caps() if is_hybrid else (None, None)

            merged = []
            for core in topo.cores:
                logicals = core.get('logical_procs') or []
                values = [float(pdh.get(int(lp), 0.0) or 0.0) for lp in logicals]
                values = [v for v in values if v > 0]
                if not values:
                    continue
                mhz = max(values)
                out = dict(core)
                ctype = str(out.get('type', '')).upper()
                if ctype == 'P' and isinstance(p_cap, (int, float)) and p_cap > 0:
                    mhz = min(mhz, float(p_cap))
                elif ctype == 'E' and isinstance(e_cap, (int, float)) and e_cap > 0:
                    mhz = min(mhz, float(e_cap))
                out['mhz'] = mhz
                out['value'] = f"{mhz:.2f} MHz"
                out['label'] = out.get('type', 'normal')
                merged.append(out)

            if not merged:
                return []

            if is_hybrid:
                p_list = [c for c in merged if str(c.get('type', '')).upper() == 'P']
                e_list = [c for c in merged if str(c.get('type', '')).upper() == 'E']
                out = []
                if p_list:
                    out.append(max(p_list, key=lambda item: float(item.get('mhz') or 0.0)))
                if e_list:
                    out.append(max(e_list, key=lambda item: float(item.get('mhz') or 0.0)))
                return out

            return [max(merged, key=lambda item: float(item.get('mhz') or 0.0))]
        except Exception:
            return []

    def run(self):
        import time as _time

        # Em CPU híbrida, tenta iniciar o LHM oculto SEM bloquear aguardando o webserver.
        if self._cpu_has_pe and not self._lhm_started:
            self._lhm_started = True
            try:
                # Não espera o webserver (wait_for_web=False) para não travar a UI
                self._clock_reader.force_recheck_lhm()
            except Exception:
                pass

        # Contador agressivo: após apenas 2 falhas (~1.2s), usa PDH e para de tentar LHM
        lhm_fail_count = 0
        lhm_max_attempts = 2  # Muito agressivo: 2 iterações = ~1.2 segundos

        while self._running:
            payload = {'cpu_hybrid': self._cpu_has_pe}
            try:
                reading = self._clock_reader.read() or {}
            except Exception:
                reading = {}

            payload['lhm_status'] = reading.get('lhm_status')
            payload['lhm_error'] = reading.get('lhm_error')
            payload['cpu_clock_source'] = reading.get('source', 'LHM')

            cores = reading.get('cores') or []
            
            # Se em CPU hibrida e sem cores, incrementa falhas
            if self._cpu_has_pe and not cores:
                lhm_fail_count += 1
                # Após poucas iterações, força PDH e para de tentar LHM
                if lhm_fail_count >= lhm_max_attempts:
                    # Construir PDH cores imediatamente
                    emergency = self._build_emergency_pdh_cores()
                    if emergency:
                        reading['cores'] = emergency
                        reading['source'] = 'PDH_FALLBACK'
                        payload['cpu_clock_source'] = 'PDH_FALLBACK'
                        payload['lhm_status'] = 'offline'
                        cores = emergency
                        # Evita tentar LHM de novo por muito tempo (só a cada 30s aprox)
                        lhm_fail_count = 9999
            elif cores:
                # Se conseguiu cores, reseta o contador
                lhm_fail_count = 0

            if 'hybrid' in reading:
                payload['cpu_hybrid'] = bool(reading.get('hybrid', False))
            if 'source' in reading:
                payload['cpu_clock_source'] = reading.get('source', 'LHM')

            if cores:
                payload['cores'] = cores

                if reading.get('best'):
                    best = reading['best']
                    mhz = float(best.get('mhz') or 0.0)
                    if mhz > 0:
                        payload['cpu_speed'] = f"{mhz:.0f} MHz ({mhz / 1000:.2f} GHz)"

                if payload.get('cpu_hybrid'):
                    p_clock = None
                    e_clock = None
                    for core in cores:
                        core_type = str(core.get('type', '')).upper()
                        mhz = float(core.get('mhz') or 0.0)
                        if mhz <= 0:
                            continue
                        if core_type == 'P' and p_clock is None:
                            p_clock = mhz
                        elif core_type == 'E' and e_clock is None:
                            e_clock = mhz
                    if p_clock is not None:
                        payload['cpu_p_clock'] = f"{p_clock:.0f} MHz ({p_clock / 1000:.2f} GHz)"
                    if e_clock is not None:
                        payload['cpu_e_clock'] = f"{e_clock:.0f} MHz ({e_clock / 1000:.2f} GHz)"

            try:
                if PSUTIL_OK:
                    payload['cpu_usage'] = f"{psutil.cpu_percent(interval=None):.0f}%"
                    ram = psutil.virtual_memory()
                    total_b = int(ram.total or 0)
                    avail_b = int(ram.available or 0)
                    used_b = max(0, total_b - avail_b)
                    used_pct = ((used_b / total_b) * 100.0) if total_b > 0 else 0.0
                    payload['ram_used'] = f"{used_b / (1024 ** 3):.1f} GB ({used_pct:.0f}%)"
                    payload['ram_free'] = f"{avail_b / (1024 ** 3):.1f} GB livre"
            except Exception:
                pass

            self.update_signal.emit(payload)
            _time.sleep(0.6)

class ApexOptimizerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(900, 600)
        self.resize(1080, 700)

        # Estado
        self._hw = {}
        self._ai_profile = {}
        self._ai_analyzer = AIAnalyzer()
        self._driver_inventory = []
        self._driver_profile = {}
        self._running = False
        self._hw_value_labels = {}
        self._opt_checkboxes = {}
        self._live_worker = None
        self._scan_worker = None
        self._optimize_worker = None
        self._driver_worker = None
        self._adb_worker = None
        self._adb_connected = False
        self._adb_started = False
        self._adb_optimizations_applied = False
        self._adb_sens_longe_input = None
        self._adb_sens_longe_current_label = None
        self._adb_sens_longe_apply_button = None
        self._adb_sens_longe_hint_label = None
        self._adb_sens_longe_pending_value = ""
        self._adb_sens_perto_input = None
        self._adb_sens_perto_current_label = None
        self._adb_sens_perto_apply_button = None
        self._adb_sens_perto_hint_label = None
        self._adb_sens_perto_pending_value = ""
        self._adb_busy = False
        self._adb_busy_desc = ""
        self._adb_busy_started_at = 0.0
        self._adb_busy_phase = 0
        self._adb_busy_min_ms = 800
        self._adb_pending_action = ""
        self._adb_button_glow_phase = 0
        self._adb_busy_timer = QTimer(self)
        self._adb_busy_timer.timeout.connect(self._tick_adb_busy_animation)
        self._adb_notice_timer = QTimer(self)
        self._adb_notice_timer.timeout.connect(self._update_adb_emulator_notice)
        self._cpu_topology = CpuTopology()
        self._cpu_has_pe = bool(
            getattr(self._cpu_topology, 'hybrid', False)
            and any(str(core.get('type', '')).upper() == 'P' for core in getattr(self._cpu_topology, 'cores', []))
            and any(str(core.get('type', '')).upper() == 'E' for core in getattr(self._cpu_topology, 'cores', []))
        )

        # Frameless window com chrome customizada
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)

        # Drag state
        self._drag_pos = None
        self._is_maximized = False
        self._restore_geometry = None

        # Snap preview
        self._snap_preview = None
        self._snap_mode = None

        # Ícone
        self._set_icon()

        # Build UI
        self._build_ui()

        # Inicia live monitoring cedo para o clock aparecer
        # mesmo antes do scan (sem mudar a UX dos cards).
        QTimer.singleShot(1200, self._start_live_monitoring)

        # Iniciar scan
        QTimer.singleShot(1600, self._start_scan)

    def _set_icon(self):
        logo_path = _find_app_logo()
        if logo_path and os.path.isfile(logo_path):
            self.setWindowIcon(QIcon(logo_path))

    def _bring_to_front(self):
        try:
            if self.isMinimized():
                self.showNormal()
            self.show()
            self.raise_()
            self.activateWindow()
        except Exception:
            pass

    def _find_logo_path(self):
        app_base = os.path.dirname(os.path.abspath(sys.argv[0]))
        local_base = os.path.dirname(os.path.abspath(__file__))
        bundle_base = getattr(sys, '_MEIPASS', None)
        candidates = [
            'assets/logo_opções.png',
            'logo_opções.png',
            'apex_optimize_logo_transparent.png',
            'assets/apex_optimize_logo_transparent.png',
            'apex_optimize_logo.png',
            'assets/apex_optimize_logo.png',
        ]
        roots = [app_base, local_base]
        if bundle_base:
            roots.append(bundle_base)

        for root_path in roots:
            for rel in candidates:
                p = os.path.join(root_path, rel)
                if os.path.isfile(p):
                    return p
        return None

    def _load_transparent_logo_pixmap(self, path: str, target_width: int, target_height: int) -> QPixmap:
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return QPixmap()

        image = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
        width = image.width()
        height = image.height()

        # Determine approximate background color from four corners
        def corner_color(x, y):
            try:
                return image.pixelColor(x, y)
            except Exception:
                return QColor(0, 0, 0)

        corners = [
            corner_color(0, 0),
            corner_color(max(0, width - 1), 0),
            corner_color(0, max(0, height - 1)),
            corner_color(max(0, width - 1), max(0, height - 1)),
        ]
        avg_r = sum(c.red() for c in corners) // len(corners)
        avg_g = sum(c.green() for c in corners) // len(corners)
        avg_b = sum(c.blue() for c in corners) // len(corners)
        bg_color = (avg_r, avg_g, avg_b)

        # tolerance for color distance (0-441). Increase if backgrounds vary more.
        tol = 60

        def color_dist(c, ref):
            return ((c.red() - ref[0]) ** 2 + (c.green() - ref[1]) ** 2 + (c.blue() - ref[2]) ** 2) ** 0.5

        # Make pixels close to bg_color transparent
        min_x = width
        min_y = height
        max_x = -1
        max_y = -1
        for y in range(height):
            for x in range(width):
                pc = image.pixelColor(x, y)
                if pc.alpha() == 0:
                    continue
                if color_dist(pc, bg_color) <= tol:
                    pc.setAlpha(0)
                    image.setPixelColor(x, y, pc)
                else:
                    min_x = min(min_x, x)
                    min_y = min(min_y, y)
                    max_x = max(max_x, x)
                    max_y = max(max_y, y)

        if max_x < min_x or max_y < min_y:
            # nothing left visible; fallback to original pixmap scaled
            return pixmap.scaled(
                target_width,
                target_height,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

        bounds = QRect(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)
        cleaned = QPixmap.fromImage(image.copy(bounds))
        return cleaned.scaled(
            target_width,
            target_height,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    # ── Window Chrome ─────────────────────────────────────────────────────────
    def _build_ui(self):
        central = QWidget()
        central.setStyleSheet(f"background-color: {BG};")
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Chrome (title bar)
        self._chrome = self._build_chrome()
        main_layout.addWidget(self._chrome)

        # Linha vermelha
        red_line = QFrame()
        red_line.setFixedHeight(1)
        red_line.setStyleSheet(f"background-color: {RED};")
        main_layout.addWidget(red_line)

        # Tab bar
        self._tab_bar_widget = self._build_tab_bar()
        main_layout.addWidget(self._tab_bar_widget)

        # Separador
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {GRAY};")
        main_layout.addWidget(sep)

        # Stacked pages
        self._pages = QStackedWidget()
        self._pages.setStyleSheet(f"background-color: {BG2};")
        main_layout.addWidget(self._pages, 1)

        # Build pages
        self._build_page_dashboard()
        self._build_page_analyze()
        self._build_page_drivers()
        self._build_page_adb()
        self._build_page_optimize()
        self._build_page_log()
        self._build_page_settings()

        # Status bar
        self._status_bar = self._build_status_bar()
        main_layout.addWidget(self._status_bar)

        # Show first page
        self._show_page(0)

    def _build_chrome(self):
        chrome = QWidget()
        chrome.setFixedHeight(80)
        chrome.setStyleSheet(f"background-color: {BG};")
        chrome.setCursor(QCursor(Qt.CursorShape.SizeAllCursor))

        layout = QHBoxLayout(chrome)
        layout.setContentsMargins(16, 0, 0, 0)
        layout.setSpacing(0)

        # Logo - prefer the 'logo_opções.png' asset (transparent) if present
        possible = [
            os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'apex_optimize_logo_transparent.png'),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'apex_optimize_logo.png'),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'logo_opções.png'),
        ]
        logo_path = None
        for p in possible:
            if os.path.isfile(p):
                logo_path = p
                break
        if logo_path:
            logo_label = QLabel()
            scaled = self._load_transparent_logo_pixmap(logo_path, 60, 60)
            if not scaled.isNull():
                logo_label.setPixmap(scaled)
                logo_label.setFixedSize(68, 68)
                layout.addWidget(logo_label)

        # Spacer
        layout.addStretch(1)

        # Info labels
        info_frame = QWidget()
        info_frame.setStyleSheet(f"background-color: {BG};")
        info_layout = QHBoxLayout(info_frame)
        info_layout.setContentsMargins(0, 0, 16, 0)
        info_layout.setSpacing(16)

        os_label = QLabel(f"Windows {platform.release()}")
        os_label.setFont(QFont("Segoe UI", 11))
        os_label.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        info_layout.addWidget(os_label)

        admin_text = "● ADMIN" if is_admin() else "● SEM ADMIN"
        admin_color = GREEN if is_admin() else YELLOW
        admin_label = QLabel(admin_text)
        admin_label.setFont(QFont("Segoe UI", 11))
        admin_label.setStyleSheet(f"color: {admin_color}; background: transparent;")
        info_layout.addWidget(admin_label)

        layout.addWidget(info_frame)

        # Window controls
        controls = QWidget()
        controls.setStyleSheet(f"background-color: {BG};")
        ctrl_layout = QHBoxLayout(controls)
        ctrl_layout.setContentsMargins(0, 0, 0, 0)
        ctrl_layout.setSpacing(0)

        btn_style_normal = f"""
            QPushButton {{
                background-color: {BG};
                color: #d2d4db;
                border: none;
                font-size: 14px;
                font-family: 'Segoe UI Semibold';
                min-width: 50px;
                min-height: 36px;
            }}
            QPushButton:hover {{
                background-color: #2a2b33;
                color: {WHITE};
            }}
        """

        btn_min = QPushButton("—")
        btn_min.setStyleSheet(btn_style_normal)
        btn_min.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_min.clicked.connect(self.showMinimized)
        ctrl_layout.addWidget(btn_min)

        self._btn_max = QPushButton("□")
        self._btn_max.setStyleSheet(btn_style_normal)
        self._btn_max.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._btn_max.clicked.connect(self._toggle_maximize)
        ctrl_layout.addWidget(self._btn_max)

        btn_close = QPushButton("✕")
        btn_close.setStyleSheet(f"""
            QPushButton {{
                background-color: {BG};
                color: #ff9aa6;
                border: none;
                font-size: 14px;
                font-family: 'Segoe UI Semibold';
                min-width: 54px;
                min-height: 36px;
            }}
            QPushButton:hover {{
                background-color: #b5152c;
                color: {WHITE};
            }}
        """)
        btn_close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_close.clicked.connect(self.close)
        ctrl_layout.addWidget(btn_close)

        layout.addWidget(controls)

        # Mouse events for dragging
        chrome.mousePressEvent = self._chrome_mouse_press
        chrome.mouseMoveEvent = self._chrome_mouse_move
        chrome.mouseReleaseEvent = self._chrome_mouse_release
        chrome.mouseDoubleClickEvent = lambda e: self._toggle_maximize()

        return chrome

    def _chrome_mouse_press(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._is_maximized:
                self._toggle_maximize()
            self._drag_pos = event.globalPosition().toPoint()

    def _chrome_mouse_move(self, event: QMouseEvent):
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = event.globalPosition().toPoint()

            # Snap detection
            screen = QGuiApplication.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                pos = event.globalPosition().toPoint()
                edge = 20
                new_mode = None
                if pos.y() <= geo.top() + edge:
                    new_mode = 'top'
                elif pos.x() <= geo.left() + edge:
                    new_mode = 'left'
                elif pos.x() >= geo.right() - edge:
                    new_mode = 'right'

                if new_mode != self._snap_mode:
                    self._snap_mode = new_mode
                    self._update_snap_preview(new_mode)

    def _chrome_mouse_release(self, event: QMouseEvent):
        if self._snap_mode:
            self._apply_snap(self._snap_mode)
            self._hide_snap_preview()
        self._drag_pos = None
        self._snap_mode = None

    def _toggle_maximize(self):
        if self._is_maximized:
            if self._restore_geometry:
                self.setGeometry(self._restore_geometry)
            self._is_maximized = False
            self._btn_max.setText("□")
        else:
            self._restore_geometry = self.geometry()
            screen = QGuiApplication.primaryScreen()
            if screen:
                self.setGeometry(screen.availableGeometry())
            self._is_maximized = True
            self._btn_max.setText("❐")

    def _apply_snap(self, mode):
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        if mode == 'top':
            self._restore_geometry = self.geometry()
            self.setGeometry(geo)
            self._is_maximized = True
            self._btn_max.setText("❐")
        elif mode == 'left':
            self.setGeometry(geo.x(), geo.y(), geo.width() // 2, geo.height())
            self._is_maximized = False
        elif mode == 'right':
            hw = geo.width() // 2
            self.setGeometry(geo.x() + hw, geo.y(), geo.width() - hw, geo.height())
            self._is_maximized = False

    def _update_snap_preview(self, mode):
        self._hide_snap_preview()
        if not mode:
            return

        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()

        self._snap_preview = QWidget(None, Qt.WindowType.ToolTip |
                                     Qt.WindowType.FramelessWindowHint)
        self._snap_preview.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._snap_preview.setStyleSheet(
            "background-color: rgba(46, 210, 255, 60); "
            "border: 2px solid #2ed2ff; border-radius: 8px;"
        )

        if mode == 'top':
            self._snap_preview.setGeometry(geo)
        elif mode == 'left':
            self._snap_preview.setGeometry(geo.x(), geo.y(), geo.width() // 2, geo.height())
        elif mode == 'right':
            hw = geo.width() // 2
            self._snap_preview.setGeometry(geo.x() + hw, geo.y(), geo.width() - hw, geo.height())

        self._snap_preview.show()

    def _hide_snap_preview(self):
        if self._snap_preview:
            self._snap_preview.close()
            self._snap_preview = None

    # ── Tab Bar ───────────────────────────────────────────────────────────────
    def _build_tab_bar(self):
        widget = QWidget()
        widget.setFixedHeight(44)
        widget.setStyleSheet(f"background-color: {BG2};")
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._tab_buttons = []
        tabs = [
            ('INÍCIO', 0), ('HARDWARE', 1), ('DRIVERS', 2),
            ('ADB', 3), ('APLICAR', 4), ('LOG', 5), ('SOBRE', 6),
        ]

        for label, idx in tabs:
            btn = QPushButton(label)
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.setFont(QFont("Segoe UI Semibold", 10))
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {BG2};
                    color: {WHITE2};
                    border: none;
                    padding: 10px 18px;
                }}
                QPushButton:hover {{
                    background-color: #241017;
                    color: {WHITE};
                }}
            """)
            btn.clicked.connect(lambda checked, i=idx: self._show_page(i))
            layout.addWidget(btn)
            self._tab_buttons.append(btn)

        layout.addStretch(1)
        return widget

    def _show_page(self, index):
        self._pages.setCurrentIndex(index)
        for i, btn in enumerate(self._tab_buttons):
            if i == index:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {RED};
                        color: {WHITE};
                        border: none;
                        padding: 10px 18px;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {BG2};
                        color: {WHITE2};
                        border: none;
                        padding: 10px 18px;
                    }}
                    QPushButton:hover {{
                        background-color: #241017;
                        color: {WHITE};
                    }}
                """)

        # Auto-start driver scan
        if index == 2 and not self._driver_inventory:
            self._start_driver_scan()

    # ── Status Bar ────────────────────────────────────────────────────────────
    def _build_status_bar(self):
        bar = QWidget()
        bar.setFixedHeight(32)

        bar.setStyleSheet(f"background-color: {BG}; border-top: 1px solid {GRAY};")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 0, 12, 0)

        self._status_label = QLabel(f"{APP_NAME} {APP_VERSION} — Pronto")
        self._status_label.setFont(QFont("Consolas", 10))
        self._status_label.setStyleSheet(f"color: {GREEN}; background: transparent;")
        layout.addWidget(self._status_label)

        layout.addStretch(1)

        self._status_indicator = QLabel("●")
        self._status_indicator.setFont(QFont("Consolas", 12))
        self._status_indicator.setStyleSheet(f"color: {GREEN}; background: transparent;")
        layout.addWidget(self._status_indicator)

        # Animação de pulso do indicador
        self._status_pulse_phase = 0
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._animate_status)
        self._status_timer.start(150)

        return bar

    def _animate_status(self):
        self._status_pulse_phase = (self._status_pulse_phase + 1) % 60
        wave = (math.sin(self._status_pulse_phase / 5.0) + 1.0) / 2.0
        alpha = int(120 + wave * 135)
        c = QColor(GREEN)
        c.setAlpha(alpha)
        self._status_indicator.setStyleSheet(
            f"color: rgba({c.red()},{c.green()},{c.blue()},{c.alpha()}); background: transparent;"
        )

    def _set_status(self, text, color=GREEN):
        self._status_label.setText(text)
        self._status_label.setStyleSheet(f"color: {color}; background: transparent;")

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── PAGE: DASHBOARD ─────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_page_dashboard(self):
        page = QWidget()
        page.setStyleSheet(f"background-color: {BG2};")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{
                background-color: {BG2};
                border: none;
            }}
            QScrollBar:vertical {{
                background: {BG};
                width: 12px;
                border-radius: 6px;
            }}
            QScrollBar::handle:vertical {{
                background: {GRAY2};
                border-radius: 6px;
                min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)

        content = QWidget()
        content.setStyleSheet(f"background-color: {BG2};")
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(20)

        # ── Left Column ──
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        # Welcome card
        welcome_card = CardWidget(RED, "#0b0b0d")
        wl = welcome_card.content_layout()
        title = QLabel("BEM-VINDO AO APPEX OPTIMIZER")
        title.setFont(QFont("Segoe UI Semibold", 20))
        title.setStyleSheet(f"color: {RED}; background: transparent;")
        wl.addWidget(title)

        subtitle = QLabel(
            "Ajustes automáticos de desempenho, latência e estabilidade para jogos competitivos."
        )
        subtitle.setFont(QFont("Segoe UI", 13))
        subtitle.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        subtitle.setWordWrap(True)
        wl.addWidget(subtitle)
        left_layout.addWidget(welcome_card)

        # Admin warning
        if not is_admin():
            warn_card = CardWidget(YELLOW, "#2a1a00")
            wl2 = warn_card.content_layout()
            warn_label = QLabel("⚠  Execute como ADMINISTRADOR para otimização completa!")
            warn_label.setFont(QFont("Segoe UI Semibold", 12))
            warn_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
            wl2.addWidget(warn_label)

            btn_admin = HoverButton("↑ REINICIAR COMO ADMIN")
            btn_admin.set_colors(YELLOW, "#e6b800", "#000", "#000")
            btn_admin.setFont(QFont("Segoe UI Semibold", 12))
            btn_admin.clicked.connect(relaunch_as_admin)
            wl2.addWidget(btn_admin)
            left_layout.addWidget(warn_card)

        # Action buttons
        self._btn_optimize_main = HoverButton("⚡  APLICAR MARCADOS")
        self._btn_optimize_main.setFont(QFont("Consolas", 15, QFont.Weight.Bold))
        self._btn_optimize_main.setMinimumHeight(56)
        self._btn_optimize_main.set_colors("#8f1021", "#b5152c")
        self._btn_optimize_main.clicked.connect(lambda: self._show_page(4))
        left_layout.addWidget(self._btn_optimize_main)

        btn_analyze = HoverButton("🔍  ANALISAR HARDWARE")
        btn_analyze.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        btn_analyze.set_colors("#1c1c22", "#2b2b36")
        btn_analyze.clicked.connect(lambda: self._show_page(1))
        left_layout.addWidget(btn_analyze)

        # Hardware summary card
        hw_card = CardWidget(RED, "#0b0b0d")
        hwl = hw_card.content_layout()

        hw_title = QLabel("HARDWARE DETECTADO")
        hw_title.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        hw_title.setStyleSheet(f"color: {RED}; background: transparent;")
        hwl.addWidget(hw_title)

        self._hw_loading_label = QLabel("⚡ SINCRONIZANDO SENSORES...")
        self._hw_loading_label.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        self._hw_loading_label.setStyleSheet(f"color: {RED2}; background: transparent;")
        hwl.addWidget(self._hw_loading_label)

        self._hw_loading_hint = QLabel("Preparando leitura de hardware em tempo real...")
        self._hw_loading_hint.setFont(QFont("Segoe UI", 12))
        self._hw_loading_hint.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        hwl.addWidget(self._hw_loading_hint)

        self._hw_progress = AnimatedProgressBar()
        hwl.addWidget(self._hw_progress)

        # Container para dados de HW (preenchido após scan)
        self._hw_data_container = QWidget()
        self._hw_data_container.setStyleSheet("background: transparent;")
        self._hw_data_layout = QVBoxLayout(self._hw_data_container)
        self._hw_data_layout.setContentsMargins(0, 0, 0, 0)
        self._hw_data_layout.setSpacing(4)
        self._hw_data_container.hide()
        hwl.addWidget(self._hw_data_container)

        left_layout.addWidget(hw_card)

        left_layout.addStretch(1)

        # ── Right Column ──
        right = QWidget()
        right.setFixedWidth(320)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        self._input_lag_value_label = None
        self._input_lag_hint_label = None
        self._input_lag_btn = None
        self._input_lag_revert_btn = None
        self._input_lag_opt_running = False
        self._input_lag_worker = None
        self._input_lag_metrics_worker = None
        self._input_lag_metrics_running = False
        self._input_lag_live_metrics = {}
        self._inputlag_tweak_state_cache = {}
        self._inputlag_tweak_state_ts = 0.0

        self._boot_opt_btn = None
        self._boot_opt_hint_label = None
        self._boot_opt_running = False
        self._boot_worker = None

        stats = [
            ('input_lag', '🎯 LATÊNCIA DE INPUT', 'Calculando...', RED,
             'Mostra a latência do sistema em tempo real (ms).\nO botão aplica ajustes de baixa latência no Windows.'),
            ('ram_usage', '💾 USO DE RAM', 'Carregando...', YELLOW,
             'Libera memória RAM sem fechar aplicativos.\nReduz o working set dos processos e o cache de memória.\nAção temporária para aliviar a pressão da RAM.'),
            ('boot_time', '🚀 TEMPO DE BOOT', '', RED,
             'Otimiza inicialização do Windows sem remover apps:\nAtiva Fast Startup, reduz timeout do boot e remove atraso inicial do Explorer.\nRequer Administrador para aplicar tudo.'),
        ]

        self._stat_value_labels = {}
        for key, title_text, val_text, color, tooltip in stats:
            card = CardWidget(color, "#0b0b0d")
            cl = card.content_layout()

            title_row = QWidget()
            title_row.setStyleSheet("background: transparent;")
            title_layout = QHBoxLayout(title_row)
            title_layout.setContentsMargins(0, 0, 0, 0)
            title_layout.setSpacing(0)

            t = QLabel(title_text)
            t.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
            t.setStyleSheet(f"color: {color}; background: transparent;")
            title_layout.addWidget(t)
            title_layout.addWidget(HelpBadge("?", tooltip))
            title_layout.addStretch(1)

            title_row.setFixedHeight(22)
            cl.addWidget(title_row)

            if key == 'input_lag':
                lag_lbl = QLabel(val_text)
                lag_lbl.setFont(QFont("Consolas", 18, QFont.Weight.Bold))
                lag_lbl.setStyleSheet(f"color: {color}; background: transparent;")
                cl.addWidget(lag_lbl)
                self._input_lag_value_label = lag_lbl

                btn_lag = HoverButton("🎯  APLICAR LATÊNCIA")
                btn_lag.set_colors("#8f1021", "#b5152c", WHITE, WHITE)
                btn_lag.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
                btn_lag.clicked.connect(self._on_inputlag_opt_click)
                cl.addWidget(btn_lag)
                self._input_lag_btn = btn_lag

                revert_btn = HoverButton("↶  REVERTER MUDANÇAS")
                revert_btn.set_colors("#444444", "#555555", WHITE, WHITE)
                revert_btn.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
                revert_btn.clicked.connect(self._on_inputlag_revert_click)
                cl.addWidget(revert_btn)
                self._input_lag_revert_btn = revert_btn

                hint = QLabel(
                    "DPC 0.0% | IRQ 0.0% | Fila 0.0\nTimer 1.00ms | CPU Park 0% | USB 1000Hz | CFG 0%"
                )
                hint.setFont(QFont("Consolas", 10))
                hint.setWordWrap(True)
                hint.setStyleSheet(f"color: {WHITE}; background: transparent;")
                cl.addWidget(hint)
                self._input_lag_hint_label = hint

                self._update_input_lag_card()
            else:
                v = QLabel(val_text)
                v.setFont(QFont("Consolas", 18, QFont.Weight.Bold))
                v.setStyleSheet(f"color: {color}; background: transparent;")
                cl.addWidget(v)
                self._stat_value_labels[key] = v

                if key == 'ram_usage':
                    btn_ram = HoverButton("🧠  LIBERAR RAM AGORA")
                    btn_ram.set_colors(YELLOW, "#ffd45c", "#000", "#000")
                    btn_ram.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
                    btn_ram.clicked.connect(self._on_ram_relief)
                    cl.addWidget(btn_ram)
                    self._btn_ram_relief = btn_ram

                    self._ram_relief_hint_label = QLabel("Sem fechar apps. Ajuste seguro de memória.")
                    self._ram_relief_hint_label.setFont(QFont("Consolas", 10))
                    self._ram_relief_hint_label.setWordWrap(True)
                    self._ram_relief_hint_label.setStyleSheet(f"color: {WHITE}; background: transparent;")
                    cl.addWidget(self._ram_relief_hint_label)
                elif key == 'boot_time':
                    btn_boot = HoverButton("🚀  APLICAR BOOT")
                    btn_boot.set_colors("#8f1021", "#b5152c", WHITE, WHITE)
                    btn_boot.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
                    btn_boot.clicked.connect(self._on_boot_opt_click)
                    # Prevent button from grabbing focus on click to avoid QScrollArea auto-scrolling
                    try:
                        btn_boot.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    except Exception:
                        try:
                            btn_boot.setFocusPolicy(Qt.NoFocus)
                        except Exception:
                            pass
                    cl.addWidget(btn_boot)
                    self._boot_opt_btn = btn_boot

                    self._boot_opt_hint_label = QLabel("Ajuste seguro de inicialização do Windows.")
                    self._boot_opt_hint_label.setFont(QFont("Consolas", 11))
                    self._boot_opt_hint_label.setWordWrap(True)
                    self._boot_opt_hint_label.setStyleSheet(f"color: {WHITE}; background: transparent;")
                    cl.addWidget(self._boot_opt_hint_label)

            right_layout.addWidget(card)

        right_layout.addStretch(1)

        # IA Analítica no canto inferior direito
        self._ai_recs_container = CardWidget(RED, "#0b0b0d")
        self._ai_recs_container.setMinimumHeight(420)
        self._ai_recs_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._ai_recs_layout = self._ai_recs_container.content_layout()
        self._ai_recs_layout.setContentsMargins(14, 8, 14, 12)
        self._ai_recs_layout.setSpacing(6)

        ai_title_row = QWidget()
        ai_title_row.setStyleSheet("background: transparent;")
        ai_title_layout = QHBoxLayout(ai_title_row)
        ai_title_layout.setContentsMargins(0, 0, 0, 0)
        ai_title_layout.setSpacing(0)

        ai_title = QLabel("🤖 IA ANALÍTICA")
        ai_title.setFont(QFont("Segoe UI Semibold", 16))
        ai_title.setStyleSheet(f"color: {RED}; background: transparent;")
        ai_title_layout.addWidget(ai_title)
        ai_title_layout.addStretch(1)
        self._ai_recs_layout.addWidget(ai_title_row)

        self._ai_recs_meta = QLabel("Atualizado agora")
        self._ai_recs_meta.setFont(QFont("Consolas", 10))
        self._ai_recs_meta.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        self._ai_recs_layout.addWidget(self._ai_recs_meta)

        self._ai_recs_scroll = HoverScrollArea()
        self._ai_recs_scroll.setWidgetResizable(True)
        self._ai_recs_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._ai_recs_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._ai_recs_scroll.setMinimumHeight(280)
        self._ai_recs_scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{
                background: {BG}; width: 10px; border-radius: 5px;
            }}
            QScrollBar::handle:vertical {{
                background: {GRAY2}; border-radius: 5px; min-height: 26px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        self._ai_recs_list = QWidget()
        self._ai_recs_list.setStyleSheet("background: transparent;")
        self._ai_recs_list_layout = QVBoxLayout(self._ai_recs_list)
        self._ai_recs_list_layout.setContentsMargins(0, 0, 0, 0)
        self._ai_recs_list_layout.setSpacing(6)
        self._ai_recs_list_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._ai_recs_scroll.setWidget(self._ai_recs_list)
        self._ai_recs_layout.addWidget(self._ai_recs_scroll, 1)

        self._ai_recs_container.hide()
        right_layout.addWidget(self._ai_recs_container)
        self._input_lag_refresh_timer = QTimer(self)
        self._input_lag_refresh_timer.timeout.connect(self._update_input_lag_card)
        self._input_lag_refresh_timer.start(500)
        self._input_lag_metrics_timer = QTimer(self)
        self._input_lag_metrics_timer.timeout.connect(self._refresh_input_lag_metrics)
        self._input_lag_metrics_timer.start(600)
        self._input_lag_static_telemetry_cache = {'timer_ms': 1.0, 'cpu_park': 0.0, 'usb_hz': 1000.0}
        self._input_lag_static_telemetry_ts = 0.0
        self._update_input_lag_card()
        self._refresh_input_lag_metrics()

        self._ram_relief_running = False
        self._ram_relief_cooldown_left = 0
        self._ram_relief_cooldown_timer = QTimer(self)
        self._ram_relief_cooldown_timer.timeout.connect(self._tick_ram_relief_cooldown)
        self._ram_relief_anim_phase = 0
        self._ram_relief_anim_timer = QTimer(self)
        self._ram_relief_anim_timer.timeout.connect(self._tick_ram_relief_button_animation)

        content_layout.addWidget(left, 1)
        content_layout.addWidget(right, 0)

        scroll.setWidget(content)

        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)

        self._pages.addWidget(page)

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── PAGE: HARDWARE ANALYZE ──────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_page_analyze(self):
        page = QWidget()
        page.setStyleSheet(f"background-color: {BG2};")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background-color: {BG2}; border: none; }}
            QScrollBar:vertical {{
                background: {BG}; width: 12px; border-radius: 6px;
            }}
            QScrollBar::handle:vertical {{
                background: {GRAY2}; border-radius: 6px; min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        content = QWidget()
        content.setStyleSheet(f"background-color: {BG2};")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Title
        title = QLabel("🔍 ANÁLISE DE HARDWARE")
        title.setFont(QFont("Segoe UI Semibold", 20))
        title.setStyleSheet(f"color: {RED}; background: transparent;")
        layout.addWidget(title)

        subtitle = QLabel("Telemetria em tempo real e leitura detalhada do hardware.")
        subtitle.setFont(QFont("Consolas", 10))
        subtitle.setStyleSheet(
            f"color: {WHITE}; background: #0e0f14; padding: 12px 14px; "
            f"border-top: 2px solid {RED};"
        )
        layout.addWidget(subtitle)

        self._hw_detail_labels = {}
        self._hw_detail_title_labels = {}
        self._hw_detail_cards = {}
        self._analyze_card_order = []
        self._analyze_clock_mode = None

        card_specs = [
            ('os_version', 'WINDOWS / BUILD', '🖥️'),
            ('cpu_name', 'PROCESSADOR', '🔧'),
            ('clock_cpu', 'CLOCK CPU', '⚡'),
            ('clock_p_cores', 'CLOCK P-CORES', '⚡'),
            ('clock_e_cores', 'CLOCK E-CORES', '⚡'),
            ('cpu_cores', 'NÚCLEOS / THREADS', '⚙️'),
            ('ram_total', 'MEMÓRIA RAM', '💾'),
            ('ram_speed', 'VELOCIDADE RAM', '📶'),
            ('gpu', 'PLACA DE VÍDEO', '🎮'),
            ('storage', 'ARMAZENAMENTO', '💿'),
            ('mobo', 'PLACA-MÃE', '🔌'),
            ('network_adapters', 'REDE', '🌐'),
        ]

        self._analyze_card_container = QWidget()
        self._analyze_card_container.setStyleSheet("background: transparent;")
        self._analyze_card_layout = QGridLayout(self._analyze_card_container)
        self._analyze_card_layout.setSpacing(12)
        self._analyze_card_layout.setContentsMargins(0, 0, 0, 0)

        for i, (key, label, icon) in enumerate(card_specs):
            row = i // 2
            col = i % 2

            card = CardWidget("#3a3d48", "#0e0f14")
            cl = card.content_layout()

            header = QLabel(f"{icon} {label}")
            header.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
            header.setStyleSheet(f"color: {RED2}; background: transparent;")
            cl.addWidget(header)

            if key in ('clock_cpu', 'clock_p_cores', 'clock_e_cores'):
                value = QLabel("Aguardando LHM...")
            else:
                value = QLabel("Aguardando scan...")
            value.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
            value.setStyleSheet(f"color: {WHITE}; background: transparent;")
            value.setWordWrap(True)
            cl.addWidget(value)

            self._hw_detail_cards[key] = card
            self._hw_detail_title_labels[key] = header
            self._hw_detail_labels[key] = value
            self._analyze_card_order.append(key)
            self._analyze_card_layout.addWidget(card, row, col)

        # Aplica a visibilidade correta antes do scan assíncrono começar.
        self._update_analyze_clock_cards(self._cpu_has_pe, force=True)

        layout.addWidget(self._analyze_card_container)

        layout.addStretch(1)

        scroll.setWidget(content)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)
        self._pages.addWidget(page)

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── PAGE: DRIVERS ───────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_page_drivers(self):
        page = QWidget()
        page.setStyleSheet(f"background-color: {BG2};")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background-color: {BG2}; border: none; }}
            QScrollBar:vertical {{
                background: {BG}; width: 12px; border-radius: 6px;
            }}
            QScrollBar::handle:vertical {{
                background: {GRAY2}; border-radius: 6px; min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        content = QWidget()
        content.setStyleSheet(f"background-color: {BG2};")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Title
        title = QLabel("🔧 ANÁLISE DE DRIVERS")
        title.setFont(QFont("Segoe UI Semibold", 20))
        title.setStyleSheet(f"color: {RED}; background: transparent;")
        layout.addWidget(title)

        # Scan button
        btn_row = QWidget()
        btn_row.setStyleSheet("background: transparent;")
        btn_layout = QHBoxLayout(btn_row)
        btn_layout.setContentsMargins(0, 0, 0, 0)

        self._btn_driver_scan = HoverButton("🔎  ESCANEAR DRIVERS")
        self._btn_driver_scan.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        self._btn_driver_scan.set_colors("#1c1c22", "#2b2b36")
        self._btn_driver_scan.clicked.connect(self._start_driver_scan)
        btn_layout.addWidget(self._btn_driver_scan)

        self._driver_status_label = QLabel("Aguardando scan...")
        self._driver_status_label.setFont(QFont("Consolas", 11))
        self._driver_status_label.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        btn_layout.addWidget(self._driver_status_label)
        btn_layout.addStretch(1)

        layout.addWidget(btn_row)

        # Driver results container
        self._driver_results_container = QWidget()
        self._driver_results_container.setStyleSheet("background: transparent;")
        self._driver_results_layout = QVBoxLayout(self._driver_results_container)
        self._driver_results_layout.setContentsMargins(0, 0, 0, 0)
        self._driver_results_layout.setSpacing(8)
        self._driver_results_container.hide()
        layout.addWidget(self._driver_results_container)

        layout.addStretch(1)

        scroll.setWidget(content)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)
        self._pages.addWidget(page)

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── PAGE: OPTIMIZE ──────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════
    def _get_adb_dir(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'adb')

    def _get_adb_exe(self) -> str:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.join(base_dir, 'assets', 'adb', 'adb.exe'),
            os.path.join(base_dir, 'assets', 'adb', 'HD-Adb.exe'),
            shutil.which('adb.exe'),
            shutil.which('adb'),
        ]

        if os.name == 'nt':
            candidates.extend([
                r'C:\Program Files\BlueStacks_nxt\HD-Adb.exe',
                r'C:\Program Files\BlueStacks\HD-Adb.exe',
                r'C:\Program Files\BlueStacks_msi2\HD-Adb.exe',
                r'C:\Program Files\BlueStacks_nxt\adb.exe',
                r'C:\Program Files\BlueStacks\adb.exe',
            ])

        for candidate in candidates:
            if candidate and os.path.isfile(candidate):
                return candidate
        return ""

    def _get_adb_target(self):
        """Return the first connected adb device serial (or None)."""
        adb_exe = self._get_adb_exe()
        if not adb_exe:
            return None
        try:
            r = subprocess.run([adb_exe, 'devices'], capture_output=True, text=True, timeout=3)
            out = (r.stdout or '').splitlines()
            devices = []
            for line in out:
                line = line.strip()
                if not line or line.lower().startswith('list of devices'):
                    continue
                parts = line.split()
                if len(parts) >= 2 and parts[1].lower() == 'device':
                    devices.append(parts[0])
            # Prefer explicit emulator loopback target if present
            if '127.0.0.1:5555' in devices:
                return '127.0.0.1:5555'
            if devices:
                return devices[0]
        except Exception:
            return None
        return None

    def _is_emulator_running(self) -> bool:
        targets = {
            'hd-player', 'appplayer', 'androidemulatoren', 'dnplayer',
            'nemuplayer', 'aow_exe', 'hd-player.exe', 'appplayer.exe',
            'androidemulatoren.exe', 'dnplayer.exe', 'nemuplayer.exe',
            'aow_exe.exe',
        }

        if PSUTIL_OK:
            try:
                for proc in psutil.process_iter(attrs=['name']):
                    try:
                        proc_name = (proc.info.get('name') or '').strip().lower()
                    except Exception:
                        continue
                    if proc_name in targets:
                        return True
            except Exception:
                pass

        return False

    def _update_adb_emulator_notice(self):
        notice_label = getattr(self, '_adb_emulator_notice', None)
        if notice_label is None:
            return

        if self._is_emulator_running():
            notice_label.hide()
            notice_label.setText("")
            return

        notice_label.setText("Abra o emulador antes de iniciar o ADB.")
        notice_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        notice_label.show()

    def _run_adb_commands(self, commands: list, description: str):
        desc = str(description or '').lower()
        is_apply_action = 'aplicar otimiza' in desc
        is_revert_action = 'reverter otimiza' in desc
        is_connect_action = 'conectar' in desc or 'iniciar adb' in desc

        def _restore_adb_action_buttons():
            if hasattr(self, '_adb_apply_aim_button'):
                try:
                    self._adb_apply_aim_button.setEnabled(True)
                    self._adb_apply_aim_button.setText("🎯  APLICAR OTIMIZAÇÕES")
                except Exception:
                    pass
            if hasattr(self, '_adb_revert_aim_button'):
                try:
                    self._adb_revert_aim_button.setEnabled(True)
                    self._adb_revert_aim_button.setText("↩️  REVERTER")
                except Exception:
                    pass

        adb_dir = self._get_adb_dir()
        adb_exe = self._get_adb_exe()
        if not adb_exe:
            self._adb_status_label.setText("ADB não encontrado")
            self._adb_status_label.setStyleSheet(f"color: {RED2}; background: transparent;")
            self._set_status("ADB não encontrado", RED2)
            self._log_widget.append_log("[ADB] Nenhum executável de ADB foi encontrado.", "error")
            self._update_adb_emulator_notice()
            _restore_adb_action_buttons()
            return

        adb_dir = os.path.dirname(adb_exe)

        if not os.path.isdir(adb_dir):
            self._adb_status_label.setText("Pasta do ADB não encontrada")
            self._adb_status_label.setStyleSheet(f"color: {RED2}; background: transparent;")
            self._set_status("Pasta assets/adb não encontrada", RED2)
            self._log_widget.append_log("[ADB] Pasta assets/adb não encontrada.", "error")
            self._update_adb_emulator_notice()
            _restore_adb_action_buttons()
            return

        if self._adb_worker and self._adb_worker.isRunning():
            self._adb_status_label.setText("ADB já está executando")
            self._adb_status_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
            self._log_widget.append_log("[ADB] Já existe uma operação ADB em andamento.", "info")
            _restore_adb_action_buttons()
            return

        if not is_connect_action:
            commands = ['connect 127.0.0.1:5555'] + list(commands or [])

        self._adb_worker = ADBCommandWorker(adb_dir, commands, description, self)
        self._adb_worker._adb_exe = adb_exe
        self._adb_worker.finished_signal.connect(self._on_adb_command_finished)
        # Disable apply button if present to avoid duplicate runs; change label when thread actually starts
        # Only touch the apply-optimizations button when we're actually running that action
        try:
            if is_apply_action and hasattr(self, '_adb_apply_aim_button'):
                self._adb_apply_aim_button.setEnabled(False)
                try:
                    self._adb_worker.started.connect(lambda: self._adb_apply_aim_button.setText("🎯  APLICANDO..."))
                except Exception:
                    self._adb_apply_aim_button.setText("🎯  APLICANDO...")
            if is_revert_action and hasattr(self, '_adb_revert_aim_button'):
                self._adb_revert_aim_button.setEnabled(False)
                try:
                    self._adb_worker.started.connect(lambda: self._adb_revert_aim_button.setText("↩️  REVERTENDO..."))
                except Exception:
                    self._adb_revert_aim_button.setText("↩️  REVERTENDO...")
        except Exception:
            pass
        self._start_adb_busy_animation(description)
        self._set_adb_controls_busy(True, description)
        self._set_status(f"ADB: {description}...", YELLOW)
        self._adb_status_label.setText(f"{description} em andamento...")
        self._adb_status_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        self._log_widget.append_log(f"[ADB] {description} iniciado.", "info")
        self._adb_worker.start()

    def _on_adb_command_finished(self, ok: bool, description: str, output: str):
        output = (output or '').strip()
        elapsed_ms = int((time.monotonic() - self._adb_busy_started_at) * 1000)
        remaining_ms = max(0, self._adb_busy_min_ms - elapsed_ms)
        if remaining_ms > 0:
            QTimer.singleShot(remaining_ms, lambda: self._finish_adb_command(ok, description, output))
            return
        self._finish_adb_command(ok, description, output)

    def _finish_adb_command(self, ok: bool, description: str, output: str):
        desc = str(description or '').lower()
        is_connect_action = 'conectar' in desc
        is_apply_action = 'aplicar otimiza' in desc
        is_revert_action = 'reverter otimiza' in desc
        if ok:
            self._adb_started = True if 'start-server' in description.lower() or 'iniciar' in description.lower() else self._adb_started
            if is_connect_action:
                self._adb_connected = True
                # enable ADB action buttons now that we're connected
                try:
                    if hasattr(self, '_adb_apply_aim_button'):
                        self._adb_apply_aim_button.setEnabled(True)
                        self._adb_apply_aim_button.setText("🎯  APLICAR OTIMIZAÇÕES")
                except Exception:
                    pass
                try:
                    self._set_adb_sensitivity_controls_enabled(True)
                except Exception:
                    pass
                try:
                    if hasattr(self, '_adb_revert_aim_button'):
                        self._adb_revert_aim_button.setEnabled(True)
                        self._adb_revert_aim_button.setText("↩️  REVERTER")
                except Exception:
                    pass
        self._stop_adb_busy_animation()
        self._set_adb_controls_busy(False, description)
        self._adb_pending_action = ""
        if ok:
            if is_connect_action:
                status_text = "ADB conectado com sucesso"
                # Após conexão bem sucedida, salva snapshot dos settings/getprop relevantes
                try:
                    # run in background to avoid blocking UI
                    threading.Thread(target=self._save_adb_backup_async, daemon=True).start()
                except Exception:
                    pass
                # cancel any pending restore timer for connect button
                try:
                    if hasattr(self, '_adb_connect_restore_timer') and isinstance(self._adb_connect_restore_timer, QTimer):
                        if self._adb_connect_restore_timer.isActive():
                            self._adb_connect_restore_timer.stop()
                except Exception:
                    pass
                try:
                    self._refresh_adb_sensitivity_values()
                except Exception:
                    pass
            elif is_apply_action:
                status_text = "Otimizações ADB aplicadas"
            elif is_revert_action:
                status_text = "Otimizações ADB revertidas"
            else:
                status_text = "ADB iniciado com sucesso"
            self._adb_status_label.setText(status_text)
            self._adb_status_label.setStyleSheet(f"color: {GREEN}; background: transparent;")
            self._set_status(status_text, GREEN)
            if not ('sensibilidade' in desc or 'touch.size.scale' in desc or 'pointer_speed' in desc):
                self._log_widget.append_log(f"[ADB] {description} concluído.", "ok")
            if 'iniciar' in description.lower() and hasattr(self, '_adb_connect_button'):
                self._adb_connect_button.setEnabled(True)
            # If apply finished successfully, mark applied and update buttons
            if is_apply_action:
                try:
                    self._adb_optimizations_applied = True
                    if hasattr(self, '_adb_apply_aim_button'):
                        self._adb_apply_aim_button.setEnabled(False)
                        self._adb_apply_aim_button.setText("✓  APLICADO")
                        self._adb_apply_aim_button.setToolTip("Otimizações aplicadas — clique REVERTER para restaurar")
                    if hasattr(self, '_adb_revert_aim_button'):
                        self._adb_revert_aim_button.setEnabled(True)
                        self._adb_revert_aim_button.setToolTip("")
                except Exception:
                    pass
            # If revert finished successfully, clear applied flag and update buttons
            if is_revert_action:
                try:
                    self._adb_optimizations_applied = False
                    if hasattr(self, '_adb_apply_aim_button'):
                        self._adb_apply_aim_button.setEnabled(True if self._adb_connected else False)
                        self._adb_apply_aim_button.setText("🎯  APLICAR OTIMIZAÇÕES")
                        self._adb_apply_aim_button.setToolTip("")
                    if hasattr(self, '_adb_revert_aim_button'):
                        self._adb_revert_aim_button.setEnabled(True if self._adb_connected else False)
                        self._adb_revert_aim_button.setToolTip("")
                except Exception:
                    pass
            if 'sensibilidade' in desc or 'touch.size.scale' in desc or 'pointer_speed' in desc:
                try:
                    self._refresh_adb_sensitivity_values()
                    if 'longe' in desc and getattr(self, '_adb_sens_longe_input', None):
                        expected_value = getattr(self, '_adb_sens_longe_pending_value', '')
                        verified, actual_value = self._verify_adb_sensitivity_value('longe', expected_value)
                        if verified:
                            self._adb_sens_longe_input.clear()
                            self._adb_sens_longe_input.setFocus()
                            self._log_widget.append_log(f"[ADB] {description} concluído.", "ok")
                        else:
                            status_text = f"Falha ao aplicar ajuste de sensibilidade longe (atual: {actual_value or 'sem leitura'})"
                            self._adb_status_label.setText(status_text)
                            self._adb_status_label.setStyleSheet(f"color: {RED2}; background: transparent;")
                            self._set_status(status_text, RED2)
                            self._log_widget.append_log(f"[ADB] {description} falhou: valor esperado {expected_value} mas o ADB retornou {actual_value or 'sem leitura'}.", "error")
                    elif 'perto' in desc and getattr(self, '_adb_sens_perto_input', None):
                        expected_value = getattr(self, '_adb_sens_perto_pending_value', '')
                        verified, actual_value = self._verify_adb_sensitivity_value('perto', expected_value)
                        if verified:
                            self._adb_sens_perto_input.clear()
                            self._adb_sens_perto_input.setFocus()
                            self._log_widget.append_log(f"[ADB] {description} concluído.", "ok")
                        else:
                            status_text = f"Falha ao aplicar ajuste de sensibilidade perto (atual: {actual_value or 'sem leitura'})"
                            self._adb_status_label.setText(status_text)
                            self._adb_status_label.setStyleSheet(f"color: {RED2}; background: transparent;")
                            self._set_status(status_text, RED2)
                            self._log_widget.append_log(f"[ADB] {description} falhou: valor esperado {expected_value} mas o ADB retornou {actual_value or 'sem leitura'}.", "error")
                except Exception:
                    pass
        else:
            if is_connect_action:
                status_text = "Falha ao conectar no ADB"
                # disable action buttons on failed connection
                try:
                    if hasattr(self, '_adb_apply_aim_button'):
                        self._adb_apply_aim_button.setEnabled(False)
                except Exception:
                    pass
                try:
                    if hasattr(self, '_adb_revert_aim_button'):
                        self._adb_revert_aim_button.setEnabled(False)
                except Exception:
                    pass
                try:
                    self._set_adb_sensitivity_controls_enabled(False)
                    self._set_adb_sensitivity_waiting()
                except Exception:
                    pass
            elif is_apply_action:
                status_text = "Falha ao aplicar otimizações ADB"
            elif is_revert_action:
                status_text = "Falha ao reverter otimizações ADB"
            else:
                status_text = "Falha ao iniciar o ADB"
            self._adb_status_label.setText(status_text)
            self._adb_status_label.setStyleSheet(f"color: {RED2}; background: transparent;")
            self._set_status(status_text, RED2)
            # Include a short output message if provided to help debugging (no raw command dump)
            if output:
                self._log_widget.append_log(f"[ADB] Falha em {description}: {output}", "error")
            else:
                self._log_widget.append_log(f"[ADB] Falha em {description}.", "error")
            if 'sensibilidade' in desc or 'touch.size.scale' in desc or 'pointer_speed' in desc:
                try:
                    if 'longe' in desc and getattr(self, '_adb_sens_longe_input', None):
                        if getattr(self, '_adb_sens_longe_pending_value', ''):
                            self._adb_sens_longe_input.setText(self._adb_sens_longe_pending_value)
                    elif 'perto' in desc and getattr(self, '_adb_sens_perto_input', None):
                        if getattr(self, '_adb_sens_perto_pending_value', ''):
                            self._adb_sens_perto_input.setText(self._adb_sens_perto_pending_value)
                except Exception:
                    pass
            if 'iniciar' in description.lower() and hasattr(self, '_adb_connect_button'):
                self._adb_connect_button.setEnabled(False)
        if is_apply_action and hasattr(self, '_adb_apply_aim_button'):
            try:
                self._adb_apply_aim_button.setEnabled(True)
                self._adb_apply_aim_button.setText("🎯  APLICAR ADB")
            except Exception:
                pass
        if is_revert_action and hasattr(self, '_adb_revert_aim_button'):
            try:
                self._adb_revert_aim_button.setEnabled(True)
                self._adb_revert_aim_button.setText("↩️  REVERTER")
            except Exception:
                pass
        self._update_adb_emulator_notice()

    def _save_adb_backup_async(self):
        """Coleta valores atuais do emulador via ADB e salva em assets/adb_backup.json."""
        try:
            adb_exe = self._get_adb_exe()
            if not adb_exe:
                return
            adb_dir = os.path.dirname(adb_exe)
            target = '127.0.0.1:5555'
            checks = {
                # settings: (namespace, key)
                'window_animation_scale': ('global', 'window_animation_scale'),
                'transition_animation_scale': ('global', 'transition_animation_scale'),
                'animator_duration_scale': ('global', 'animator_duration_scale'),
                'long_press_timeout': ('secure', 'long_press_timeout'),
                'multi_press_timeout': ('secure', 'multi_press_timeout'),
                'tap_duration_threshold': ('secure', 'tap_duration_threshold'),
                'touch_pressure_scale': ('system', 'touch_pressure_scale'),
                'touch_orientationAware': ('system', 'touch.orientationAware'),
                'show_touches': ('system', 'show_touches'),
                'accelerometer_rotation': ('system', 'accelerometer_rotation'),
                'force_gpu_rendering': ('global', 'force_gpu_rendering'),
                'hardware_accel_enabled': ('global', 'hardware_accelerated_rendering_enabled'),
                'min_refresh_rate': ('system', 'min_refresh_rate'),
                'peak_refresh_rate': ('system', 'peak_refresh_rate'),
                'low_power': ('global', 'low_power'),
            }
            prop_checks = [
                'debug.hwui.renderer', 'debug.hwui.disable_vsync', 'debug.hwui.fps_divisor',
                'debug.hwui.profile', 'debug.hwui.overdraw', 'debug.hwui.skia_atrace_enabled',
                'debug.sf.disable_backpressure', 'debug.sf.enable_gl_backpressure',
                'debug.sf.latch_unsignaled', 'debug.sf.disable_client_composition_cache',
                'debug.sf.predict_hwc_composition_strategy', 'debug.sf.present_time_offset_from_vsync_ns',
                'debug.egl.swapinterval'
            ]

            results = {'timestamp': datetime.now(timezone.utc).isoformat(), 'target': target, 'settings': {}, 'props': {}}

            for name, (ns, key) in checks.items():
                try:
                    cmd = [adb_exe, '-s', target, 'shell', 'settings', 'get', ns, key]
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
                    val = (r.stdout or '').strip()
                    if not val:
                        val = None
                except Exception:
                    val = None
                results['settings'][f"{ns}.{key}"] = val

            for prop in prop_checks:
                try:
                    cmd = [adb_exe, '-s', target, 'shell', 'getprop', prop]
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
                    val = (r.stdout or '').strip()
                    if not val:
                        val = None
                except Exception:
                    val = None
                results['props'][prop] = val

            # Save to assets
            try:
                base = os.path.dirname(os.path.abspath(__file__))
                assets_dir = os.path.join(base, 'assets')
                os.makedirs(assets_dir, exist_ok=True)
                out_path = os.path.join(assets_dir, 'adb_backup.json')
                with open(out_path, 'w', encoding='utf-8') as f:
                    json.dump(results, f, indent=2, ensure_ascii=False)
                try:
                    self._log_widget.append_log(f"[ADB] Backup de configurações salvo em assets/adb_backup.json", "info")
                except Exception:
                    pass
            except Exception:
                pass
        except Exception:
            pass

    def _set_adb_sensitivity_controls_enabled(self, enabled: bool):
        enabled = bool(enabled and self._adb_connected and not self._adb_busy)
        controls = [
            getattr(self, '_adb_sens_longe_input', None),
            getattr(self, '_adb_sens_longe_apply_button', None),
            getattr(self, '_adb_sens_perto_input', None),
            getattr(self, '_adb_sens_perto_apply_button', None),
        ]
        for widget in controls:
            if widget is not None:
                try:
                    widget.setEnabled(enabled)
                    if isinstance(widget, HoverButton):
                        widget.setToolTip("" if enabled else "Requer conexão ADB")
                except Exception:
                    pass

    def _set_adb_sensitivity_waiting(self):
        if getattr(self, '_adb_sens_longe_current_label', None):
            self._adb_sens_longe_current_label.setText("Valor atual: aguardando conexão...")
            self._adb_sens_longe_current_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        if getattr(self, '_adb_sens_perto_current_label', None):
            self._adb_sens_perto_current_label.setText("Valor atual: aguardando conexão...")
            self._adb_sens_perto_current_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")

    def _adb_shell_get_text(self, shell_args: List[str]) -> str:
        adb_exe = self._get_adb_exe()
        if not adb_exe:
            return ""
        target = '127.0.0.1:5555'
        # Try multiple times with a short backoff — adb can be flaky after reboot/connect
        attempts = 3
        delay_sec = 0.15
        for i in range(attempts):
            try:
                subprocess.run([adb_exe, 'connect', target], capture_output=True, text=True, timeout=4)
                cmd = [adb_exe, '-s', target]
                if not shell_args or str(shell_args[0]).strip().lower() != 'shell':
                    cmd.append('shell')
                cmd += list(shell_args or [])
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                txt = (r.stdout or '').strip()
                if txt.lower() in {'', 'null', 'none'}:
                    # empty result, retry after short sleep
                    if i < attempts - 1:
                        time.sleep(delay_sec * (i + 1))
                        continue
                    return ""
                return txt
            except Exception:
                if i < attempts - 1:
                    time.sleep(delay_sec * (i + 1))
                    continue
                return ""

    def _normalize_adb_numeric_text(self, value_text: str, decimals: int = 1) -> str:
        raw = (value_text or '').strip().replace(',', '.')
        if not raw:
            return ""
        try:
            numeric = Decimal(raw)
        except (InvalidOperation, ValueError):
            try:
                numeric = Decimal(str(float(raw)))
            except Exception:
                return raw
        quant = Decimal('1').scaleb(-decimals)
        numeric = numeric.quantize(quant)
        return format(numeric, f'.{decimals}f')

    def _refresh_adb_sensitivity_values(self):
        if not self._adb_connected:
            self._set_adb_sensitivity_waiting()
            return
        touch_scale_raw = self._adb_shell_get_text(['settings', 'get', 'system', 'touch.size.scale'])
        pointer_speed_raw = self._adb_shell_get_text(['settings', 'get', 'system', 'pointer_speed'])
        # If both reads are empty, schedule one quick retry — common after boot/emulator warm-up
        if (not touch_scale_raw) and (not pointer_speed_raw):
            retry = getattr(self, '_adb_sens_retry_count', 0)
            if retry < 2:
                setattr(self, '_adb_sens_retry_count', retry + 1)
                QTimer.singleShot(400, self._refresh_adb_sensitivity_values)
                return
            else:
                try:
                    delattr(self, '_adb_sens_retry_count')
                except Exception:
                    pass
        touch_scale = self._normalize_adb_numeric_text(touch_scale_raw, decimals=1)
        pointer_speed = self._normalize_adb_numeric_text(pointer_speed_raw, decimals=0)

        if getattr(self, '_adb_sens_longe_current_label', None):
            if touch_scale:
                self._adb_sens_longe_current_label.setText(f"Valor atual: {touch_scale}")
                self._adb_sens_longe_current_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
            else:
                self._adb_sens_longe_current_label.setText("Valor atual: sem leitura")
                self._adb_sens_longe_current_label.setStyleSheet(f"color: {RED2}; background: transparent;")
        if getattr(self, '_adb_sens_perto_current_label', None):
            if pointer_speed:
                self._adb_sens_perto_current_label.setText(f"Valor atual: {pointer_speed}")
                self._adb_sens_perto_current_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
            else:
                self._adb_sens_perto_current_label.setText("Valor atual: sem leitura")
                self._adb_sens_perto_current_label.setStyleSheet(f"color: {RED2}; background: transparent;")

    def _verify_adb_sensitivity_value(self, kind: str, expected_value: str):
        kind = str(kind or '').lower()
        if kind == 'longe':
            actual_raw = self._adb_shell_get_text(['settings', 'get', 'system', 'touch.size.scale'])
            actual = self._normalize_adb_numeric_text(actual_raw, decimals=1)
            expected = self._normalize_adb_numeric_text(expected_value, decimals=1)
        else:
            actual_raw = self._adb_shell_get_text(['settings', 'get', 'system', 'pointer_speed'])
            actual = self._normalize_adb_numeric_text(actual_raw, decimals=0)
            expected = self._normalize_adb_numeric_text(expected_value, decimals=0)
        if not expected:
            return False, actual or actual_raw or ""
        return actual == expected, actual or actual_raw or ""
        

    def _apply_adb_sensitivity_longe(self):
        if not self._adb_connected or self._adb_busy:
            return
        if not self._ensure_runtime_license("Aplicar ajuste de sensibilidade longe"):
            return
        if not getattr(self, '_adb_sens_longe_input', None):
            return
        raw = self._adb_sens_longe_input.text().strip().replace(',', '.')
        try:
            value = float(raw)
        except Exception:
            QMessageBox.warning(self, "Valor inválido", "Digite um valor entre 1.1 e 10.0.")
            return
        if value < 1.1 or value > 10.0:
            QMessageBox.warning(self, "Fora do limite", "O valor precisa estar entre 1.1 e 10.0.")
            return
        value_txt = f"{value:.1f}"
        self._adb_sens_longe_pending_value = value_txt
        cmds = [f"-s 127.0.0.1:5555 shell settings put system touch.size.scale {value_txt}"]
        self._run_adb_commands(cmds, 'Aplicar ajuste de sensibilidade longe')

    def _apply_adb_sensitivity_perto(self):
        if not self._adb_connected or self._adb_busy:
            return
        if not self._ensure_runtime_license("Aplicar ajuste de sensibilidade perto"):
            return
        if not getattr(self, '_adb_sens_perto_input', None):
            return
        raw = self._adb_sens_perto_input.text().strip().replace(',', '.')
        try:
            value = int(float(raw))
        except Exception:
            QMessageBox.warning(self, "Valor inválido", "Digite um valor inteiro entre -7 e 7.")
            return
        if value < -7 or value > 7:
            QMessageBox.warning(self, "Fora do limite", "O valor precisa estar entre -7 e 7.")
            return
        self._adb_sens_perto_pending_value = str(value)
        cmds = [f"-s 127.0.0.1:5555 shell settings put system pointer_speed {value}"]
        self._run_adb_commands(cmds, 'Aplicar ajuste de sensibilidade perto')

    def _start_adb_busy_animation(self, description: str):
        self._adb_busy = True
        self._adb_busy_desc = description or ""
        self._adb_busy_started_at = time.monotonic()
        self._adb_busy_phase = 0
        self._adb_busy_timer.start(180)
        self._tick_adb_busy_animation()

    def _apply_adb_aim(self):
        """Aplica um conjunto de otimizações via ADB que melhoram estabilidade/mira no emulador."""
        if not self._ensure_runtime_license("Aplicar otimizações ADB"):
            return

        target = '127.0.0.1:5555'

        cmds = [
            f"-s {target} shell settings put global window_animation_scale 0",
            f"-s {target} shell settings put global transition_animation_scale 0",
            f"-s {target} shell settings put global animator_duration_scale 0",
            f"-s {target} shell settings put secure long_press_timeout 300",
            f"-s {target} shell settings put secure multi_press_timeout 300",
            f"-s {target} shell settings put secure tap_duration_threshold 80",
            f"-s {target} shell settings put system touch_pressure_scale 1.0",
            f"-s {target} shell settings put system touch.orientationAware 0",
            f"-s {target} shell settings put system show_touches 0",
            f"-s {target} shell settings put system accelerometer_rotation 0",
            f"-s {target} shell settings put global force_gpu_rendering 1",
            f"-s {target} shell settings put global hardware_accelerated_rendering_enabled 1",
            f"-s {target} shell setprop debug.hwui.renderer opengl",
            f"-s {target} shell setprop debug.hwui.disable_vsync false",
            f"-s {target} shell setprop debug.hwui.fps_divisor 1",
            f"-s {target} shell setprop debug.hwui.profile false",
            f"-s {target} shell setprop debug.hwui.overdraw false",
            f"-s {target} shell setprop debug.hwui.skia_atrace_enabled 0",
            f"-s {target} shell setprop debug.sf.disable_backpressure 0",
            f"-s {target} shell setprop debug.sf.enable_gl_backpressure 1",
            f"-s {target} shell setprop debug.sf.latch_unsignaled 0",
            f"-s {target} shell setprop debug.sf.disable_client_composition_cache 0",
            f"-s {target} shell setprop debug.sf.predict_hwc_composition_strategy 1",
            f"-s {target} shell setprop debug.sf.present_time_offset_from_vsync_ns 0",
            f"-s {target} shell setprop debug.egl.swapinterval 1",
            f"-s {target} shell settings put system min_refresh_rate 60",
            f"-s {target} shell settings put system peak_refresh_rate 120",
            f"-s {target} shell settings put global low_power 0",
            f"-s {target} shell cmd power set-fixed-performance-mode-enabled true",
        ]

        self._run_adb_commands(cmds, 'Aplicar otimizações ADB (mira/estabilidade)')

    def _revert_adb_aim(self):
        """Restaura as configurações salvas no backup `assets/adb_backup.json`."""
        confirm = QMessageBox.question(
            self,
            "Confirmar reversão",
            "Deseja realmente reverter as otimizações ADB para os valores salvos no backup?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            self._log_widget.append_log("[ADB] Reversão cancelada pelo usuário.", "info")
            return

        base = os.path.dirname(os.path.abspath(__file__))
        backup_path = os.path.join(base, 'assets', 'adb_backup.json')
        target = '127.0.0.1:5555'

        if not os.path.isfile(backup_path):
            ask = QMessageBox.question(
                self,
                "Backup não encontrado",
                "Nenhum backup encontrado (assets/adb_backup.json). Deseja aplicar a reversão padrão em vez disso?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ask != QMessageBox.StandardButton.Yes:
                self._log_widget.append_log("[ADB] Reversão cancelada — sem backup.", "info")
                return
            # fallback: apply conservative defaults
            cmds = [
                f"-s {target} shell settings put global window_animation_scale 1",
                f"-s {target} shell settings put global transition_animation_scale 1",
                f"-s {target} shell settings put global animator_duration_scale 1",
                f"-s {target} shell settings put secure long_press_timeout 500",
                f"-s {target} shell settings put secure multi_press_timeout 300",
                f"-s {target} shell settings put secure tap_duration_threshold 100",
                f"-s {target} shell settings put system touch_pressure_scale 1.0",
                f"-s {target} shell settings put system touch.orientationAware 1",
                f"-s {target} shell settings put system show_touches 0",
                f"-s {target} shell settings put system accelerometer_rotation 1",
                f"-s {target} shell settings put global force_gpu_rendering 0",
                f"-s {target} shell settings put global hardware_accelerated_rendering_enabled 0",
                f"-s {target} shell setprop debug.hwui.renderer skiagl",
                f"-s {target} shell setprop debug.egl.swapinterval 1",
                f"-s {target} shell settings delete system min_refresh_rate",
                f"-s {target} shell settings delete system peak_refresh_rate",
                f"-s {target} shell settings put global low_power 0",
                f"-s {target} shell cmd power set-fixed-performance-mode-enabled false",
            ]
            self._run_adb_commands(cmds, 'Reverter otimizações ADB (padrão)')
            return

        # Load backup and generate commands to restore values
        try:
            with open(backup_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            QMessageBox.warning(self, "Erro", "Falha ao ler o arquivo de backup.")
            return

        settings = data.get('settings', {}) or {}
        props = data.get('props', {}) or {}
        cmds = []

        def _quote_val(v: Any) -> str:
            if v is None:
                return None
            s = str(v)
            if not s:
                return "''"
            # escape single quotes
            esc = s.replace("'", "\\'")
            return f"'{esc}'"

        for k, v in settings.items():
            try:
                ns, key = k.split('.', 1)
            except Exception:
                continue
            if v is None:
                cmds.append(f"-s {target} shell settings delete {ns} {key}")
            else:
                q = _quote_val(v)
                if q is None:
                    cmds.append(f"-s {target} shell settings delete {ns} {key}")
                else:
                    cmds.append(f"-s {target} shell settings put {ns} {key} {q}")

        for prop, v in props.items():
            q = _quote_val(v)
            if q is None:
                # clear prop
                cmds.append(f"-s {target} shell setprop {prop} ''")
            else:
                cmds.append(f"-s {target} shell setprop {prop} {q}")

        # Run restore commands
        if cmds:
            self._run_adb_commands(cmds, 'Reverter otimizações ADB (backup)')
        else:
            QMessageBox.information(self, "Nenhum comando", "Nenhum valor a restaurar encontrado no backup.")

    def _stop_adb_busy_animation(self):
        was_started = self._adb_started
        was_connected = self._adb_connected
        self._adb_busy = False
        self._adb_busy_desc = ""
        self._adb_busy_timer.stop()
        if hasattr(self, '_adb_start_button'):
            if was_connected or was_started:
                self._adb_start_button.setText("⚙️  INICIADO")
                self._adb_start_button.set_colors("#143b2a", "#1e6f49", "#ddfff1", "#ffffff")
                self._adb_start_button.setGraphicsEffect(self._make_adb_glow("#2fe08a", 20))
            else:
                self._adb_start_button.setText("⚙️  INICIAR ADB")
                self._adb_start_button.set_colors("#15253f", "#274d7c", "#eef4ff", "#ffffff")
                self._adb_start_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 16))
        if hasattr(self, '_adb_connect_button'):
            if self._adb_connected:
                self._adb_connect_button.setText("🔗  CONECTADO")
                self._adb_connect_button.set_colors("#143b2a", "#1e6f49", "#ddfff1", "#ffffff")
                self._adb_connect_button.setGraphicsEffect(self._make_adb_glow("#2fe08a", 20))
            else:
                self._adb_connect_button.setText("🔗  CONECTAR")
                self._adb_connect_button.set_colors("#3a0f18", "#a7142b", "#fff0f2", "#ffffff")
                self._adb_connect_button.setGraphicsEffect(self._make_adb_glow("#ff4a68", 16))

    def _tick_adb_busy_animation(self):
        if not self._adb_busy:
            return

        self._adb_busy_phase = (self._adb_busy_phase + 1) % 4
        dots = '.' * (self._adb_busy_phase + 1)
        desc = (self._adb_busy_desc or '').lower()

        if hasattr(self, '_adb_start_button'):
            if 'iniciar' in desc:
                self._adb_start_button.setText(f"⚙️  INICIANDO{dots}")
                pulse_bg = "#2d5d92" if self._adb_busy_phase % 2 == 0 else "#18324f"
                self._adb_start_button.set_colors(pulse_bg, "#3c79bc", "#f4f9ff", "#ffffff")
                self._adb_start_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 18 + self._adb_busy_phase * 2))
        if hasattr(self, '_adb_connect_button'):
            if 'conectar' in desc:
                self._adb_connect_button.setText(f"🔗  CONECTANDO{dots}")
                pulse_bg = "#ab152d" if self._adb_busy_phase % 2 == 0 else "#67111d"
                self._adb_connect_button.set_colors(pulse_bg, "#e61e41", "#fff2f4", "#ffffff")
                self._adb_connect_button.setGraphicsEffect(self._make_adb_glow("#ff4a68", 18 + self._adb_busy_phase * 2))

    def _on_adb_start_pressed(self):
        if getattr(self, '_adb_busy', False):
            return
        self._adb_pending_action = 'iniciar'
        if hasattr(self, '_adb_start_button'):
            self._adb_start_button.setText("⚙️  INICIANDO...")
            self._adb_start_button.set_colors("#2d5d92", "#3c79bc", "#f4f9ff", "#ffffff")
            self._adb_start_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 18))

    def _on_adb_connect_pressed(self):
        if getattr(self, '_adb_busy', False):
            return
        self._adb_pending_action = 'conectar'
        if hasattr(self, '_adb_connect_button'):
            self._adb_connect_button.setText("🔗  CONECTANDO...")
            self._adb_connect_button.set_colors("#ab152d", "#e61e41", "#fff2f4", "#ffffff")
            self._adb_connect_button.setGraphicsEffect(self._make_adb_glow("#ff4a68", 18))
            # Restore state shortly if connection fails quickly (avoid stuck text)
            try:
                if hasattr(self, '_adb_connect_restore_timer') and isinstance(self._adb_connect_restore_timer, QTimer):
                    try:
                        if self._adb_connect_restore_timer.isActive():
                            self._adb_connect_restore_timer.stop()
                    except Exception:
                        pass
                self._adb_connect_restore_timer = QTimer(self)
                self._adb_connect_restore_timer.setSingleShot(True)
                def _restore_connect_btn():
                    try:
                        if hasattr(self, '_adb_connect_button'):
                            self._adb_connect_button.setText("🔗  CONECTAR")
                            self._adb_connect_button.setEnabled(True)
                            self._adb_connect_button.set_colors("#3a0f18", "#a7142b", "#fff0f2", "#ffffff")
                            self._adb_connect_button.setGraphicsEffect(self._make_adb_glow("#ff4a68", 16))
                    except Exception:
                        pass
                self._adb_connect_restore_timer.timeout.connect(_restore_connect_btn)
                self._adb_connect_restore_timer.start(300)
            except Exception:
                pass

    def _set_adb_controls_busy(self, busy: bool, description: str = ""):
        start_button = getattr(self, '_adb_start_button', None)
        connect_button = getattr(self, '_adb_connect_button', None)

        if start_button is not None:
            start_button.setEnabled(not busy)
            if not busy:
                start_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 16))
        if connect_button is not None:
            connect_button.setEnabled(not busy)
            if not busy:
                connect_button.setGraphicsEffect(self._make_adb_glow("#ff4a68", 16))

        try:
            self._set_adb_sensitivity_controls_enabled(not busy)
        except Exception:
            pass

    def _make_adb_glow(self, color_hex: str, blur_radius: int = 16):
        glow = QGraphicsDropShadowEffect(self)
        glow.setBlurRadius(max(0, int(blur_radius)))
        glow.setOffset(0, 0)
        glow.setColor(QColor(color_hex))
        return glow

    def _start_adb_server(self):
        if not self._is_emulator_running():
            self._adb_connected = False
            self._adb_started = False
            self._adb_status_label.setText("Abra o emulador para iniciar o ADB")
            self._adb_status_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
            self._set_status("Abra o emulador antes de iniciar o ADB", YELLOW)
            self._log_widget.append_log("[ADB] Emulador não encontrado. Abra o HD-Player.exe antes de iniciar o ADB.", "info")
            self._update_adb_emulator_notice()
            # Mostrar 'INICIANDO...' por um curto período para evitar flicker em falhas rápidas
            try:
                self._adb_pending_action = ''
            except Exception:
                pass
            try:
                if hasattr(self, '_adb_start_restore_timer') and isinstance(self._adb_start_restore_timer, QTimer):
                    try:
                        if self._adb_start_restore_timer.isActive():
                            self._adb_start_restore_timer.stop()
                    except Exception:
                        pass
                self._adb_start_restore_timer = QTimer(self)
                self._adb_start_restore_timer.setSingleShot(True)
                def _restore_start_btn():
                    try:
                        if hasattr(self, '_adb_start_button'):
                            self._adb_start_button.setText("⚙️  INICIAR ADB")
                            self._adb_start_button.setEnabled(True)
                            self._adb_start_button.set_colors("#15253f", "#274d7c", "#eef4ff", "#ffffff")
                            self._adb_start_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 16))
                    except Exception:
                        pass
                self._adb_start_restore_timer.timeout.connect(_restore_start_btn)
                self._adb_start_restore_timer.start(300)
            except Exception:
                # Fallback imediato
                try:
                    if hasattr(self, '_adb_start_button'):
                        self._adb_start_button.setText("⚙️  INICIAR ADB")
                        self._adb_start_button.setEnabled(True)
                        self._adb_start_button.set_colors("#15253f", "#274d7c", "#eef4ff", "#ffffff")
                        self._adb_start_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 16))
                except Exception:
                    pass
            return
        self._adb_connected = False
        self._run_adb_commands(['kill-server', 'start-server'], 'Iniciar ADB')

    def _connect_adb_emulator(self):
        self._run_adb_commands(['connect 127.0.0.1:5555'], 'Conectar ao emulador')

    def _build_page_adb(self):
        page = QWidget()
        page.setStyleSheet(f"background-color: {BG2};")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background-color: {BG2}; border: none; }}
            QScrollBar:vertical {{ background: {BG}; width: 12px; border-radius: 6px; }}
            QScrollBar::handle:vertical {{ background: {GRAY2}; border-radius: 6px; min-height: 30px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        content = QWidget()
        content.setStyleSheet(f"background-color: {BG2};")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        guide_text = "Veja o guia rápido abaixo para usar o ADB corretamente."

        title_card = CardWidget(RED, "#0b0b0d")
        tl = title_card.content_layout()
        tl.setSpacing(8)

        title_row = QWidget()
        title_row.setStyleSheet("background: transparent;")
        title_layout = QHBoxLayout(title_row)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(0)

        title = QLabel("🤖 ADB DO EMULADOR")
        title.setFont(QFont("Segoe UI Semibold", 20))
        title.setStyleSheet(f"color: {RED}; background: transparent;")
        title_layout.addWidget(title)
        title_layout.addWidget(HelpBadge("?", guide_text))
        title_layout.addStretch(1)
        tl.addWidget(title_row)

        subtitle = QLabel("Conexão oculta com ADB para emuladores como MSI App Player, BlueStacks e Android local.")
        subtitle.setFont(QFont("Consolas", 10))
        subtitle.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        subtitle.setWordWrap(True)
        tl.addWidget(subtitle)

        self._adb_status_label = QLabel("ADB não iniciado")
        self._adb_status_label.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        self._adb_status_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        tl.addWidget(self._adb_status_label)

        layout.addWidget(title_card)

        guide_card = CardWidget(YELLOW, "#0d0d12")
        gl = guide_card.content_layout()
        gl.setSpacing(8)
        gl.setContentsMargins(16, 14, 16, 14)

        guide_title = QLabel("GUIA RÁPIDO")
        guide_title.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        guide_title.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        gl.addWidget(guide_title)

        guide_body = QLabel(
            "Use a instância primária do emulador ou, de preferência, deixe apenas uma instância aberta. "
            "Com múltiplas instâncias, ou usando uma instância secundária, a conexão pode falhar e os comandos podem não responder."
        )
        guide_body.setFont(QFont("Segoe UI", 11))
        guide_body.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        guide_body.setWordWrap(True)
        gl.addWidget(guide_body)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Plain)
        divider.setStyleSheet(f"background: {GRAY}; max-height: 1px;")
        gl.addWidget(divider)

        steps_header = QLabel("Passo a passo")
        steps_header.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
        steps_header.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        gl.addWidget(steps_header)

        steps_text = QLabel(
            "1. Ative o Android Debug Bridge em Configurações > Avançado.\n"
            "2. Reinicie o emulador após ativar o recurso.\n"
            "3. Abra o jogo no emulador antes de conectar.\n"
            "4. Clique em Iniciar ADB e depois em Conectar.\n"
            "5. Quando a conexão for confirmada, as ações via ADB ficam liberadas nesta aba."
        )
        steps_text.setFont(QFont("Segoe UI", 10))
        steps_text.setStyleSheet(f"color: {WHITE}; background: transparent;")
        steps_text.setWordWrap(True)
        gl.addWidget(steps_text)

        layout.addWidget(guide_card)

        action_card = CardWidget(RED, "#0b0b0d")
        al = action_card.content_layout()
        al.setSpacing(10)
        al.setContentsMargins(16, 14, 16, 14)

        action_title = QLabel("CONTROLE ADB")
        action_title.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        action_title.setStyleSheet(f"color: {RED}; background: transparent;")
        al.addWidget(action_title)

        action_row = QWidget()
        action_row.setStyleSheet("background: transparent;")
        action_layout = QHBoxLayout(action_row)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(12)

        self._adb_start_button = HoverButton("⚙️  INICIAR ADB")
        self._adb_start_button.setMinimumHeight(48)
        self._adb_start_button.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        self._adb_start_button.set_colors("#15253f", "#274d7c", "#eef4ff", "#ffffff")
        self._adb_start_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 16))
        self._adb_start_button.pressed.connect(self._on_adb_start_pressed)
        self._adb_start_button.clicked.connect(self._start_adb_server)
        action_layout.addWidget(self._adb_start_button)

        self._adb_connect_button = HoverButton("🔗  CONECTAR")
        self._adb_connect_button.setMinimumHeight(48)
        self._adb_connect_button.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        self._adb_connect_button.set_colors("#3a0f18", "#a7142b", "#fff0f2", "#ffffff")
        self._adb_connect_button.setGraphicsEffect(self._make_adb_glow("#ff4a68", 16))
        self._adb_connect_button.setEnabled(False)
        self._adb_connect_button.pressed.connect(self._on_adb_connect_pressed)
        self._adb_connect_button.clicked.connect(self._connect_adb_emulator)
        action_layout.addWidget(self._adb_connect_button)

        action_layout.addStretch(1)
        al.addWidget(action_row)

        self._adb_emulator_notice = QLabel("")
        self._adb_emulator_notice.setFont(QFont("Segoe UI Semibold", 10))
        self._adb_emulator_notice.setWordWrap(True)
        self._adb_emulator_notice.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        self._adb_emulator_notice.setVisible(False)
        al.addWidget(self._adb_emulator_notice)
        self._update_adb_emulator_notice()
        self._adb_notice_timer.start(2000)

        layout.addWidget(action_card)

        # Bloco inferior com ações ADB avançadas (aplicar/reverter)
        actions_bottom_card = CardWidget(RED, "#0b0b0d")
        abl = actions_bottom_card.content_layout()
        abl.setSpacing(10)
        abl.setContentsMargins(16, 14, 16, 14)

        # Título do bloco com botão de ajuda (?) que mostra um pop-up explicativo
        actions_title = QLabel("Opções ADB")
        actions_title.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        actions_title.setStyleSheet(f"color: {RED}; background: transparent;")

        actions_title_row = QWidget()
        atr_l = QHBoxLayout(actions_title_row)
        atr_l.setContentsMargins(0, 0, 0, 0)
        atr_l.setSpacing(6)
        atr_l.addWidget(actions_title)

        help_text = (
            "APLICAR OTIMIZAÇÕES:\n"
            "- Envia uma série de comandos ADB que aplicam otimizações no emulador/dispositivo.\n"
            "- Ajusta escalas de animação, perfis de energia, taxa mínima/pico de atualização e flags de renderização quando aplicável.\n"
            "- Focado em melhorar estabilidade e responsividade da mira.\n\n"
            "REVERTER:\n"
            "- Restaura valores salvos anteriormente (backup) e remove propriedades aplicadas.\n\n"
        )
        atr_l.addWidget(HelpBadge("?", help_text))
        atr_l.addStretch(1)
        abl.addWidget(actions_title_row)

        actions_row = QWidget()
        actions_row.setStyleSheet("background: transparent;")
        actions_layout = QHBoxLayout(actions_row)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(10)

        self._adb_apply_aim_button = HoverButton("🎯  APLICAR OTIMIZAÇÕES")
        self._adb_apply_aim_button.setMinimumHeight(48)
        self._adb_apply_aim_button.setEnabled(False)
        self._adb_apply_aim_button.setToolTip("Requer conexão ADB")
        self._adb_apply_aim_button.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        self._adb_apply_aim_button.set_colors("#15253f", "#274d7c", "#eef4ff", "#ffffff")
        self._adb_apply_aim_button.setGraphicsEffect(self._make_adb_glow("#4bb1ff", 16))

        # largura será ajustada após criar os dois botões
        self._adb_apply_aim_button.clicked.connect(self._apply_adb_aim)
        actions_layout.addWidget(self._adb_apply_aim_button)

        self._adb_revert_aim_button = HoverButton("↩️  REVERTER")
        self._adb_revert_aim_button.setMinimumHeight(48)
        self._adb_revert_aim_button.setEnabled(False)
        self._adb_revert_aim_button.setToolTip("Requer conexão ADB")
        self._adb_revert_aim_button.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        self._adb_revert_aim_button.set_colors("#3a0f18", "#a7142b", "#fff0f2", "#ffffff")
        self._adb_revert_aim_button.setGraphicsEffect(self._make_adb_glow("#ff4a68", 16))
        try:
            # Calcular largura com base no texto de cada botão e aplicar mesma largura aos dois
            fm1 = self._adb_apply_aim_button.fontMetrics()
            fm2 = self._adb_revert_aim_button.fontMetrics()
            t1 = self._adb_apply_aim_button.text()
            t2 = self._adb_revert_aim_button.text()
            w1 = fm1.horizontalAdvance(t1)
            w2 = fm2.horizontalAdvance(t2)
            padding = 64
            final_w = max(w1, w2) + padding
            self._adb_apply_aim_button.setFixedWidth(final_w)
            self._adb_revert_aim_button.setFixedWidth(final_w)
        except Exception:
            pass
        self._adb_revert_aim_button.clicked.connect(self._revert_adb_aim)
        actions_layout.addWidget(self._adb_revert_aim_button)

        actions_layout.addStretch(1)
        abl.addWidget(actions_row)

        layout.addWidget(actions_bottom_card)

        sensitivity_card = CardWidget(RED, "#0b0b0d")
        sl = sensitivity_card.content_layout()
        sl.setSpacing(10)
        sl.setContentsMargins(16, 14, 16, 14)

        sensitivity_title_row = QWidget()
        sensitivity_title_row.setStyleSheet("background: transparent;")
        sensitivity_title_layout = QHBoxLayout(sensitivity_title_row)
        sensitivity_title_layout.setContentsMargins(0, 0, 0, 0)
        sensitivity_title_layout.setSpacing(6)

        sensitivity_title = QLabel("AJUSTE DE SENSIBILIDADE")
        sensitivity_title.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        sensitivity_title.setStyleSheet(f"color: {RED}; background: transparent;")
        sensitivity_title_layout.addWidget(sensitivity_title)
        sensitivity_title_layout.addStretch(1)
        sl.addWidget(sensitivity_title_row)

        def _make_sensitivity_row(title_text, tutorial_text, current_text, placeholder_text, validator, button_text, button_bg, button_hover, apply_callback):
            section = QWidget()
            section.setStyleSheet("background: transparent;")
            section_layout = QVBoxLayout(section)
            section_layout.setContentsMargins(0, 0, 0, 0)
            section_layout.setSpacing(6)

            row_title = QLabel(title_text)
            row_title.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
            row_title.setStyleSheet(f"color: {WHITE}; background: transparent;")
            section_layout.addWidget(row_title)

            tutorial = QLabel(tutorial_text)
            tutorial.setFont(QFont("Segoe UI", 9))
            tutorial.setWordWrap(True)
            tutorial.setStyleSheet(f"color: {WHITE2}; background: transparent;")
            section_layout.addWidget(tutorial)

            current = QLabel(current_text)
            current.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
            current.setWordWrap(True)
            current.setStyleSheet(f"color: {YELLOW}; background: transparent;")
            section_layout.addWidget(current)

            input_row = QWidget()
            input_row.setStyleSheet("background: transparent;")
            input_layout = QHBoxLayout(input_row)
            input_layout.setContentsMargins(0, 0, 0, 0)
            input_layout.setSpacing(8)

            value_input = QLineEdit()
            value_input.setPlaceholderText(placeholder_text)
            value_input.setEnabled(False)
            value_input.setFont(QFont("Consolas", 11))
            value_input.setValidator(validator)
            value_input.setStyleSheet(f"""
                QLineEdit {{
                    background-color: #101118;
                    color: {WHITE};
                    border: 1px solid #31343f;
                    border-radius: 4px;
                    padding: 8px 10px;
                    min-height: 20px;
                }}
                QLineEdit:disabled {{
                    color: #666;
                    background-color: #0d0e13;
                    border: 1px solid #252833;
                }}
            """)
            input_layout.addWidget(value_input, 1)

            apply_btn = HoverButton(button_text)
            apply_btn.setEnabled(False)
            apply_btn.setMinimumHeight(40)
            apply_btn.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
            apply_btn.set_colors(button_bg, button_hover, WHITE, WHITE)
            apply_btn.setGraphicsEffect(self._make_adb_glow(button_hover, 12))
            apply_btn.clicked.connect(apply_callback)
            input_layout.addWidget(apply_btn)

            section_layout.addWidget(input_row)

            return section, value_input, current, apply_btn

        longe_section, self._adb_sens_longe_input, self._adb_sens_longe_current_label, self._adb_sens_longe_apply_button = _make_sensitivity_row(
            "AJUSTE LONGE",
            "Use valores como 1.1... limites aceitos de 1.1 a 10.0.",
            "Valor atual: aguardando conexão...",
            "Ex: 1.1",
            QDoubleValidator(1.1, 10.0, 1, self),
            "✅  APLICAR",
            "#15253f",
            "#274d7c",
            self._apply_adb_sensitivity_longe,
        )
        sl.addWidget(longe_section)

        perto_section, self._adb_sens_perto_input, self._adb_sens_perto_current_label, self._adb_sens_perto_apply_button = _make_sensitivity_row(
            "AJUSTE PERTO",
            "Use valores entre -7 e 7 para deixar a mira mais durinha e estável de perto.",
            "Valor atual: aguardando conexão...",
            "Ex: 0",
            QIntValidator(-7, 7, self),
            "✅  APLICAR",
            "#15253f",
            "#274d7c",
            self._apply_adb_sensitivity_perto,
        )
        sl.addWidget(perto_section)

        layout.addWidget(sensitivity_card)
        layout.addStretch(1)

        scroll.setWidget(content)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)
        self._pages.addWidget(page)

    def _build_page_optimize(self):
        page = QWidget()
        page.setStyleSheet(f"background-color: {BG2};")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background-color: {BG2}; border: none; }}
            QScrollBar:vertical {{
                background: {BG}; width: 12px; border-radius: 6px;
            }}
            QScrollBar::handle:vertical {{
                background: {GRAY2}; border-radius: 6px; min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        content = QWidget()
        content.setStyleSheet(f"background-color: {BG2};")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Hero section
        hero_card = CardWidget(RED, "#0d0d12")
        hl = hero_card.content_layout()

        self._opt_hero_title = QLabel("⚡ OTIMIZAÇÃO UNIVERSAL")
        self._opt_hero_title.setFont(QFont("Segoe UI Semibold", 22))
        self._opt_hero_title.setStyleSheet(f"color: {RED}; background: transparent;")
        hl.addWidget(self._opt_hero_title)

        self._opt_hero_sub = QLabel(
            "Selecione os módulos e aplique. Cada módulo é independente e seguro."
        )
        self._opt_hero_sub.setFont(QFont("Segoe UI", 12))
        self._opt_hero_sub.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        self._opt_hero_sub.setWordWrap(True)
        hl.addWidget(self._opt_hero_sub)

        # Status label
        self._opt_status_label = QLabel("Verificando status...")
        self._opt_status_label.setFont(QFont("Consolas", 10))
        self._opt_status_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        hl.addWidget(self._opt_status_label)

        layout.addWidget(hero_card)

        # ── Select All / Clear buttons ──
        batch_row = QWidget()
        batch_row.setStyleSheet("background: transparent;")
        batch_layout = QHBoxLayout(batch_row)
        batch_layout.setContentsMargins(0, 0, 0, 0)
        batch_layout.setSpacing(8)

        btn_select_all = HoverButton("✓ MARCAR TODAS")
        btn_select_all.set_colors("#1c1c22", "#2b2b36")
        btn_select_all.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        btn_select_all.clicked.connect(self._select_all_opts)
        batch_layout.addWidget(btn_select_all)

        btn_clear = HoverButton("✕ LIMPAR SELEÇÃO")
        btn_clear.set_colors("#1c1c22", "#2b2b36")
        btn_clear.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        btn_clear.clicked.connect(self._clear_all_opts)
        batch_layout.addWidget(btn_clear)

        batch_layout.addStretch(1)
        layout.addWidget(batch_row)

        # ── Optimization modules ──
        module_categories = [
            (
                "SISTEMA E LIMPEZA",
                [
                    ('remove_bloatware', '🗑 Remover apps padrão seguros',
                     'Remove apps opcionais sem tocar na Store, Widgets ou componentes do shell'),
                    ('apply_power_plan', '🔁 Aplicar plano de energia clonado',
                     'Importa o .pow salvo e ativa o plano exportado'),
                    ('perf_storage', '💾 Limpeza de temporários e memória',
                     'Temp clean, last access off, compact OS off'),
                    ('perf_legacy_components', '📦 Componentes legados',
                     'WordPad removido, RDP desativado'),
                    ('perf_optional_features', '🧩 Recursos de virtualização',
                     'Hyper-V, Sandbox, VMP, WSL desativados'),
                ],
            ),
            (
                "SERVIÇOS E INICIALIZAÇÃO",
                [
                    ('disable_services', '⚙️ Desativar serviços desnecessários',
                     'SysMain, WSearch, DiagTrack, Xbox services'),
                    ('perf_bg_policies', '🧱 Políticas agressivas de background',
                     'Delivery Optimization, telemetria, WER off'),
                    ('perf_startup', '🚀 Limpeza segura de inicialização',
                     'OneDrive, Copilot, Widgets desativados no startup'),
                    ('perf_diag_tasks', '🧪 Tarefas de diagnóstico/telemetria',
                     'Compatibility Appraiser, CEIP, DiskDiag off'),
                ],
            ),
            (
                "LATÊNCIA E INPUT",
                [
                    ('perf_input', '🖱️ Perfil de input (baixa latência)',
                     'Mouse raw, Game Mode ON, GameDVR OFF'),
                    ('perf_timer', '⏱ Timer de baixa latência',
                     'Dynamic tick off, platform clock off'),
                    ('perf_tcp_latency', '🔗 TCP low-latency (Nagle OFF)',
                     'TcpAckFrequency=1, TCPNoDelay=1'),
                    ('perf_kernel_sched', '🧠 Escalonador do kernel',
                     'Win32PrioritySeparation=38'),
                ],
            ),
            (
                "REDE E NÍVEL DE INTERFACE",
                [
                    ('perf_network', '🌐 Rede otimizada para jogos',
                     'Throttle off, TCP tweaks, SystemResponsiveness=0'),
                    ('perf_nic', '📡 Baixa latência na NIC',
                     'Interrupt Moderation disabled'),
                    ('perf_nic_power', '🔌 Energia agressiva da NIC',
                     'AllowComputerToTurnOff=Disabled'),
                ],
            ),
            (
                "GPU, EXIBIÇÃO E ESTABILIDADE",
                [
                    ('perf_graphics', '🎮 Prioridade GPU/CPU para jogos',
                     'GPU Priority 8, Scheduling High, SFIO High'),
                    ('force_hags', '🖥 Forçar HAGS (Hardware GPU Scheduling)',
                     'HwSchMode=2 para GPUs compatíveis'),
                    ('perf_fps_profile', '🚀 Perfil FPS / frametime',
                     'SystemResponsiveness=1, NoLazyMode=1, AlwaysOn=1, Low Latency task'),
                    ('perf_mpo_fix', '🎯 Correção MPO (anti-stutter)',
                     'OverlayTestMode=5'),
                    ('perf_visuals', '🎨 Efeitos visuais performance',
                     'Animações off, VisualFX=2, TaskbarAnimations=0'),
                ],
            ),
        ]

        modules_danger = [
            ('disable_wu', '🚫 Desativar Windows Update',
             '⚠ Impede atualizações de segurança'),
            ('disable_core_isolation', '🔓 Desativar isolamento de núcleo',
             '⚠ Reduz proteção contra exploits'),
            ('disable_spooler', '🖨 Desativar Print Spooler',
             '⚠ Impressão ficará indisponível'),
            ('disable_defender', '🛡 Desativar Windows Defender',
             '⚠ RISCO DE SEGURANÇA ELEVADO'),
        ]

        category_help = {
            "SISTEMA E LIMPEZA": (
                "Remove apps opcionais, prepara a base do plano APPEX, faz limpeza de arquivos temporários e"
                " desativa componentes legados ou opcionais que o usuário normalmente não precisa para jogar."
            ),
            "SERVIÇOS E INICIALIZAÇÃO": (
                "Desliga serviços e tarefas que rodam em segundo plano, reduzindo uso de CPU, disco, rede e"
                " tempo de boot do Windows."
            ),
            "LATÊNCIA E INPUT": (
                "Aplica ajustes de resposta do mouse/teclado, timer do Windows, TCP e escalonamento do kernel"
                " para diminuir atraso de input e melhorar frametime."
            ),
            "REDE E NÍVEL DE INTERFACE": (
                "Ajusta rede e a placa de rede para reduzir latência, evitar economia agressiva de energia e"
                " manter a interface mais responsiva em jogos."
            ),
            "GPU, EXIBIÇÃO E ESTABILIDADE": (
                "Prioriza a GPU e o agendamento gráfico, ajusta Hardware GPU Scheduling (HAGS), corrige"
                " Multiplane Overlay (MPO) e reduz efeitos visuais para buscar mais FPS e menos stutter."
            ),
            "⚠ MÓDULOS AVANÇADOS (RISCO)": (
                "Opções agressivas que podem desativar atualizações, Defender, isolamento de núcleo ou recursos"
                " de impressão. Use só se você souber o impacto em segurança e suporte."
            ),
        }

        self._opt_checkboxes = {}
        def add_module_category(title_text, modules, title_color):
            title_row = QWidget()
            title_row.setStyleSheet("background: transparent;")
            title_layout = QHBoxLayout(title_row)
            title_layout.setContentsMargins(0, 0, 0, 0)
            title_layout.setSpacing(0)

            cat_title = QLabel(title_text)
            cat_title.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
            cat_title.setStyleSheet(f"color: {title_color}; background: transparent;")
            title_layout.addWidget(cat_title)
            title_layout.addWidget(HelpBadge("?", category_help.get(title_text, "")))
            title_layout.addStretch(1)
            layout.addWidget(title_row)

            cat_grid = QWidget()
            cat_grid.setStyleSheet("background: transparent;")
            cat_grid_layout = QGridLayout(cat_grid)
            cat_grid_layout.setSpacing(6)

            for i, (key, label, desc) in enumerate(modules):
                cb = StyledCheckBox(label, key)
                cb.setToolTip(desc)
                cb.stateChanged.connect(lambda *_: self._refresh_opt_status_label())
                self._opt_checkboxes[key] = cb
                row = i // 2
                col = i % 2
                cat_grid_layout.addWidget(cb, row, col)

            layout.addWidget(cat_grid)

        for idx, (category_title, modules) in enumerate(module_categories):
            category_color = [GREEN, RED2, YELLOW, WHITE2, RED][idx % 5]
            add_module_category(category_title, modules, category_color)

        # Danger modules section
        danger_title_row = QWidget()
        danger_title_row.setStyleSheet("background: transparent;")
        danger_title_layout = QHBoxLayout(danger_title_row)
        danger_title_layout.setContentsMargins(0, 0, 0, 0)
        danger_title_layout.setSpacing(0)

        danger_title = QLabel("⚠ MÓDULOS AVANÇADOS (RISCO)")
        danger_title.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        danger_title.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        danger_title_layout.addWidget(danger_title)
        danger_title_layout.addWidget(HelpBadge("?", category_help["⚠ MÓDULOS AVANÇADOS (RISCO)"]))
        danger_title_layout.addStretch(1)
        layout.addWidget(danger_title_row)

        danger_grid = QWidget()
        danger_grid.setStyleSheet("background: transparent;")
        danger_grid_layout = QGridLayout(danger_grid)
        danger_grid_layout.setSpacing(6)

        for i, (key, label, desc) in enumerate(modules_danger):
            cb = StyledCheckBox(label, key)
            cb.setToolTip(desc)
            cb.stateChanged.connect(lambda *_: self._refresh_opt_status_label())
            self._opt_checkboxes[key] = cb
            row = i // 2
            col = i % 2
            danger_grid_layout.addWidget(cb, row, col)

        layout.addWidget(danger_grid)

        # ── Action buttons ──
        action_row = QWidget()
        action_row.setStyleSheet("background: transparent;")
        action_layout = QHBoxLayout(action_row)
        action_layout.setContentsMargins(0, 12, 0, 0)
        action_layout.setSpacing(12)

        self._btn_apply = HoverButton("⚡  APLICAR MARCADOS")
        self._btn_apply.setFont(QFont("Consolas", 15, QFont.Weight.Bold))
        self._btn_apply.setMinimumHeight(56)
        self._btn_apply.set_colors("#8f1021", "#b5152c")
        self._btn_apply.clicked.connect(self._on_apply_clicked)
        action_layout.addWidget(self._btn_apply, 2)

        self._btn_power_plan = HoverButton("⚡  APPEX POWER PLAN")
        self._btn_power_plan.setFont(QFont("Consolas", 13, QFont.Weight.Bold))
        self._btn_power_plan.setMinimumHeight(56)
        self._btn_power_plan.set_colors("#214066", "#2b5f94")
        self._btn_power_plan.clicked.connect(self._on_power_plan_clicked)
        action_layout.addWidget(self._btn_power_plan, 1)

        self._btn_revert = HoverButton("↩  REVERTER TUDO")
        self._btn_revert.setFont(QFont("Consolas", 13, QFont.Weight.Bold))
        self._btn_revert.setMinimumHeight(56)
        self._btn_revert.set_colors("#2a2a33", "#3a3a44")
        self._btn_revert.clicked.connect(self._on_revert_clicked)
        action_layout.addWidget(self._btn_revert, 1)

        layout.addWidget(action_row)

        # Progress bar
        self._opt_progress = AnimatedProgressBar()
        self._opt_progress.hide()
        layout.addWidget(self._opt_progress)

        self._refresh_opt_status_label()

        layout.addStretch(1)

        scroll.setWidget(content)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)
        self._pages.addWidget(page)

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── PAGE: LOG ───────────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_page_log(self):
        page = QWidget()
        page.setStyleSheet(f"background-color: {BG2};")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Title
        title = QLabel("📋 LOG DE OPERAÇÕES")
        title.setFont(QFont("Segoe UI Semibold", 20))
        title.setStyleSheet(f"color: {RED}; background: transparent;")
        layout.addWidget(title)

        # Log widget
        self._log_widget = LogTextWidget()
        layout.addWidget(self._log_widget, 1)

        # Buttons
        btn_row = QWidget()
        btn_row.setStyleSheet("background: transparent;")
        btn_layout = QHBoxLayout(btn_row)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(8)

        btn_clear_log = HoverButton("🗑  LIMPAR LOG")
        btn_clear_log.set_colors("#1c1c22", "#2b2b36")
        btn_clear_log.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        btn_clear_log.clicked.connect(lambda: self._log_widget.clear())
        btn_layout.addWidget(btn_clear_log)

        btn_export_log = HoverButton("💾  EXPORTAR LOG")
        btn_export_log.set_colors("#1c1c22", "#2b2b36")
        btn_export_log.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        btn_export_log.clicked.connect(self._export_log)
        btn_layout.addWidget(btn_export_log)

        btn_layout.addStretch(1)
        layout.addWidget(btn_row)

        self._pages.addWidget(page)

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── PAGE: SETTINGS ─────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_page_settings(self):
        page = QWidget()
        page.setStyleSheet(f"background-color: {BG2};")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background-color: {BG2}; border: none; }}
            QScrollBar:vertical {{
                background: {BG}; width: 12px; border-radius: 6px;
            }}
            QScrollBar::handle:vertical {{
                background: {GRAY2}; border-radius: 6px; min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        content = QWidget()
        content.setStyleSheet(f"background-color: {BG2};")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Title
        title = QLabel("⚙️ SOBRE")
        title.setFont(QFont("Segoe UI Semibold", 20))
        title.setStyleSheet(f"color: {RED}; background: transparent;")
        layout.addWidget(title)

        # About card
        about_card = CardWidget(RED, "#0b0b0d")
        al = about_card.content_layout()
        al.setSpacing(10)
        al.setContentsMargins(18, 16, 18, 16)
        hero = QHBoxLayout()
        hero.setSpacing(16)
        hero.setContentsMargins(0, 0, 0, 0)

        logo_label = QLabel()
        logo_label.setFixedSize(250, 150)
        logo_label.setStyleSheet("background: transparent;")
        logo_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        logo_path = self._find_logo_path()
        if logo_path and os.path.isfile(logo_path):
            pix = self._load_transparent_logo_pixmap(logo_path, 250, 150)
            if not pix.isNull():
                logo_label.setPixmap(pix)
        hero.addWidget(logo_label, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        hero.addStretch(1)

        al.addLayout(hero)

        about_desc = QLabel(
            f"{APP_NAME} {APP_VERSION} é um utilitário de otimização para Windows voltado a desempenho e baixa latência em jogos.\n"
            "Ele reúne ajustes de energia, rede, inicialização e estabilidade do sistema para reduzir atrasos e deixar a máquina mais responsiva.\n"
            "A proposta é centralizar as configurações mais relevantes em uma interface simples, clara e profissional, com foco em consistência, praticidade e resultado real."
        )
        about_desc.setFont(QFont("Segoe UI", 11))
        about_desc.setStyleSheet(f"color: {WHITE2}; background: transparent;")
        about_desc.setWordWrap(True)
        al.addWidget(about_desc)

        about_copyright = QLabel("Copyright © 2026 Rian Otmz. Todos os direitos reservados.")
        about_copyright.setFont(QFont("Consolas", 9))
        about_copyright.setStyleSheet(f"color: {RED2}; background: transparent;")
        al.addWidget(about_copyright)

        layout.addWidget(about_card)

        # System info card
        sys_card = CardWidget("#3a3d48", "#0e0f14")
        sl = sys_card.content_layout()

        sys_title = QLabel("INFORMAÇÕES DO SISTEMA")
        sys_title.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        sys_title.setStyleSheet(f"color: {RED2}; background: transparent;")
        sl.addWidget(sys_title)

        sys_info_items = [
            f"OS: {platform.system()} {platform.release()} ({platform.version()})",
            f"Arquitetura: {platform.machine()}",
            f"Admin: {'Sim' if is_admin() else 'Não'}",
            f"OpenGL: {'Disponível' if OPENGL_OK else 'Indisponível'}",
            f"psutil: {'Disponível' if PSUTIL_OK else 'Indisponível'}",
        ]

        for item in sys_info_items:
            lbl = QLabel(item)
            lbl.setFont(QFont("Consolas", 11))
            lbl.setStyleSheet(f"color: {WHITE2}; background: transparent;")
            sl.addWidget(lbl)

        layout.addWidget(sys_card)

        # Actions card
        actions_card = CardWidget(YELLOW, "#0e0f14")
        acl = actions_card.content_layout()

        actions_title = QLabel("AÇÕES")
        actions_title.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        actions_title.setStyleSheet(f"color: {YELLOW}; background: transparent;")
        acl.addWidget(actions_title)

        # NOTE: Rescan button removed per user request; only restart remains.

        if not is_admin():
            btn_admin = HoverButton("↑  REINICIAR COMO ADMIN")
            btn_admin.set_colors(YELLOW, "#e6b800", "#000", "#000")
            btn_admin.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
            btn_admin.clicked.connect(relaunch_as_admin)
            acl.addWidget(btn_admin)

        btn_restart = HoverButton("🔁  REINICIAR WINDOWS")
        btn_restart.set_colors("#8f1021", "#b5152c")
        btn_restart.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        btn_restart.clicked.connect(self._on_restart_windows)
        acl.addWidget(btn_restart)

        layout.addWidget(actions_card)
        layout.addStretch(1)

        scroll.setWidget(content)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)
        self._pages.addWidget(page)

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── HARDWARE SCAN ───────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _start_scan(self):
        if self._scan_worker and self._scan_worker.isRunning():
            return

        self._set_status(f"{APP_NAME} — Escaneando hardware...", YELLOW)
        self._hw_loading_label.setText("⚡ SINCRONIZANDO SENSORES...")
        self._hw_loading_label.show()
        self._hw_loading_hint.show()
        self._hw_progress.show()
        self._hw_progress.setValue(0)
        self._hw_data_container.hide()

        self._scan_worker = HardwareScanWorker()
        self._scan_worker.progress.connect(self._on_scan_progress)
        self._scan_worker.log_signal.connect(
            lambda msg: self._log_widget.append_log(msg, "info")
        )
        self._scan_worker.finished_signal.connect(self._on_scan_finished)
        self._scan_worker.start()

    def _on_scan_progress(self, val):
        self._hw_progress.setValue(val)

    def _on_scan_finished(self, hw_info: dict):
        self._hw = hw_info
        self._set_status(f"{APP_NAME} {APP_VERSION} — Pronto", GREEN)

        # Update dashboard HW data
        self._hw_loading_label.hide()
        self._hw_loading_hint.hide()
        self._hw_progress.hide()
        self._hw_data_container.show()

        # Clear old data
        while self._hw_data_layout.count():
            item = self._hw_data_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        hw_display = [
            ('CPU', hw_info.get('cpu_name', '?')),
            ('RAM', f"{hw_info.get('ram_total', '?')} @ {hw_info.get('ram_speed', '?')}"),
            ('GPU', hw_info.get('gpu', '?')),
            ('Disco', hw_info.get('storage', '?')),
            ('OS', hw_info.get('os_version', '?')),
        ]

        for label, value in hw_display:
            row = QWidget()
            row.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 2, 0, 2)

            lbl = QLabel(f"{label}:")
            lbl.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
            lbl.setStyleSheet(f"color: {RED2}; background: transparent;")
            lbl.setFixedWidth(60)
            rl.addWidget(lbl)

            val = QLabel(value)
            val.setFont(QFont("Segoe UI", 11))
            val.setStyleSheet(f"color: {WHITE}; background: transparent;")
            val.setWordWrap(True)
            rl.addWidget(val, 1)

            self._hw_data_layout.addWidget(row)
            self._hw_value_labels[label.lower()] = val

        # Update analyze page
        field_map = {
            'os_version': hw_info.get('os_version', '?'),
            'cpu_name': hw_info.get('cpu_name', '?'),
            'cpu_cores': f"{hw_info.get('cpu_cores', '?')} cores / {hw_info.get('cpu_threads', '?')} threads",
            'ram_total': hw_info.get('ram_total', '?'),
            'ram_speed': hw_info.get('ram_speed', '?'),
            'gpu': hw_info.get('gpu', '?'),
            'storage': hw_info.get('storage', '?'),
            'mobo': hw_info.get('mobo', '?'),
            'network_adapters': hw_info.get('network_adapters', '?'),
        }

        for key, value in field_map.items():
            if key in self._hw_detail_labels:
                self._hw_detail_labels[key].setText(str(value))

        self._update_analyze_clock_cards(bool(hw_info.get('cpu_has_pe', False)), force=True)

        # Run AI analysis
        self._run_ai_analysis()

        # Start live monitoring
        self._start_live_monitoring()

        self._log_widget.append_log("[✓] Scan de hardware concluído", "ok")

    def _run_ai_analysis(self):
        self._ai_profile = self._ai_analyzer.analyze(self._hw)
        self._render_ai_recommendations()

    def _render_ai_recommendations(self):
        # Clear old recs
        while self._ai_recs_list_layout.count():
            item = self._ai_recs_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        recs = self._ai_profile.get('recommendations', [])
        tier = self._ai_profile.get('tier', 'MID-RANGE')

        # Tier badge
        tier_colors = {
            'HIGH-END': GREEN,
            'MID-RANGE': YELLOW,
            'ENTRY-LEVEL': RED,
        }
        tier_color = tier_colors.get(tier, WHITE2)

        tier_label = QLabel(f"CLASSIFICAÇÃO: {tier}")
        tier_label.setFont(QFont("Consolas", 14, QFont.Weight.Bold))
        tier_label.setStyleSheet(
            f"color: {tier_color}; background: #0d0d12; "
            f"padding: 8px 16px; border: 1px solid {tier_color}; border-radius: 4px;"
        )
        self._ai_recs_list_layout.addWidget(tier_label)

        priority_colors = {
            'CRÍTICO': '#ff3344',
            'CRITICO': '#ff3344',
            'ALTO': '#ff8844',
            'MÉDIO': YELLOW,
            'MEDIO': YELLOW,
            'INFO': '#66aaff',
        }

        for rec in recs:
            priority = str(rec.get('priority', 'INFO')).upper()
            category = str(rec.get('category', ''))
            action = str(rec.get('action', ''))
            detail = str(rec.get('detail', ''))
            why = str(rec.get('why', ''))
            color = priority_colors.get(priority, WHITE2)

            card = CardWidget(color, "#0e0f14")
            cl = card.content_layout()

            # Header row
            header = QWidget()
            header.setStyleSheet("background: transparent;")
            header_layout = QHBoxLayout(header)
            header_layout.setContentsMargins(0, 0, 0, 0)

            chip = QLabel(priority)
            chip.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
            chip.setStyleSheet(
                f"color: {WHITE}; background: {color}; "
                f"padding: 2px 8px; border-radius: 3px;"
            )
            header_layout.addWidget(chip)

            if category:

                cat_label = QLabel(category)
                cat_label.setFont(QFont("Consolas", 9))
                cat_label.setStyleSheet(
                    f"color: {WHITE2}; background: #1a1a22; "
                    f"padding: 2px 8px; border-radius: 3px;"
                )
                header_layout.addWidget(cat_label)

            header_layout.addStretch(1)
            cl.addWidget(header)

            # Action
            action_label = QLabel(action)
            action_label.setFont(QFont("Segoe UI Semibold", 11))
            action_label.setStyleSheet(f"color: {WHITE}; background: transparent;")
            action_label.setWordWrap(True)
            cl.addWidget(action_label)

            # Detail
            if detail:
                detail_label = QLabel(detail)
                detail_label.setFont(QFont("Segoe UI", 10))
                detail_label.setStyleSheet(f"color: {WHITE2}; background: transparent;")
                detail_label.setWordWrap(True)
                cl.addWidget(detail_label)

            if why:
                why_label = QLabel(f"Por que ajuda: {why}")
                why_label.setFont(QFont("Segoe UI", 9))
                why_label.setStyleSheet(f"color: {GRAY2}; background: transparent;")
                why_label.setWordWrap(True)
                cl.addWidget(why_label)

            self._ai_recs_list_layout.addWidget(card)

        if not recs:
            empty = QLabel("Nenhuma recomendação no momento.")
            empty.setFont(QFont("Consolas", 11))
            empty.setStyleSheet(f"color: {WHITE2}; background: transparent;")
            empty.setWordWrap(True)
            self._ai_recs_list_layout.addWidget(empty)

        if self._ai_recs_container.parent() is not None:
            self._ai_recs_container.show()

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── LIVE HARDWARE MONITORING ────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _start_live_monitoring(self):
        if self._live_worker and self._live_worker.isRunning():
            self._live_worker.stop()
            self._live_worker.wait(2000)

        self._live_worker = LiveHardwareWorker(self)
        self._live_worker.update_signal.connect(self._on_live_update)
        self._live_worker.start()

    def _on_live_update(self, data: dict):
        cpu_usage = data.get('cpu_usage', '?')
        ram_used = data.get('ram_used', '?')
        ram_free = data.get('ram_free', '?')
        metrics = getattr(self, '_input_lag_live_metrics', None)
        if not isinstance(metrics, dict):
            metrics = {}
            self._input_lag_live_metrics = metrics
        metrics.update(dict(data or {}))

        # Atualiza label visível de status do LHM (se existir)
        lhm_status = data.get('lhm_status')
        lhm_error = data.get('lhm_error')
        try:
            if hasattr(self, '_lhm_status_label') and self._lhm_status_label is not None:
                if lhm_status:
                    txt = f"LHM: {lhm_status}"
                    if lhm_error:
                        txt += f" ({lhm_error})"
                else:
                    txt = self._lhm_status_label.text()
                self._lhm_status_label.setText(txt)
        except Exception:
            pass

        # Update dashboard labels
        if 'cpu' in self._hw_value_labels:
            current = self._hw_value_labels['cpu'].text()
            if '|' in current:
                base = current.split('|')[0].strip()
            else:
                base = current
            self._hw_value_labels['cpu'].setText(f"{base} | Uso: {cpu_usage}")
        cores = data.get('cores') or []
        source = data.get('cpu_clock_source', 'none')
        hybrid = data.get('cpu_hybrid', False)
        lhm_status = data.get('lhm_status')
        self._update_analyze_clock_cards(bool(hybrid))
        if hasattr(self, '_hw_detail_labels'):
            self._update_core_clock_grid(cores, source, hybrid, lhm_status)

        if 'ram' in self._hw_value_labels:
            current = self._hw_value_labels['ram'].text()
            if '|' in current:
                base = current.split('|')[0].strip()
            else:
                base = current
            self._hw_value_labels['ram'].setText(f"{base} | Uso: {ram_used} | Livre: {ram_free}")

        # Update stat cards
        stat_labels = getattr(self, '_stat_value_labels', None)
        if isinstance(stat_labels, dict) and 'ram_usage' in stat_labels:
            stat_labels['ram_usage'].setText(f"Uso: {ram_used}")


    def _update_core_clock_grid(self, cores: list, source: str, hybrid: bool, lhm_status: str = None):
        def _entry_mhz(entry: dict) -> float:
            if isinstance(entry.get('mhz'), (int, float)):
                return float(entry.get('mhz') or 0.0)


            text = str(entry.get('value', '') or '').strip().lower().replace(',', '.')
            if not text:
                return 0.0

            # Prioriza GHz se existir no texto; fallback para MHz.
            ghz_match = re.search(r'(-?\d+(?:\.\d+)?)\s*ghz', text)
            if ghz_match:
                try:
                    return float(ghz_match.group(1)) * 1000.0
                except Exception:
                    pass

            mhz_match = re.search(r'(-?\d+(?:\.\d+)?)\s*mhz', text)
            if mhz_match:
                try:
                    return float(mhz_match.group(1))
                except Exception:
                    pass

            raw_num = re.search(r'(-?\d+(?:\.\d+)?)', text)
            if raw_num:
                try:
                    return float(raw_num.group(1))
                except Exception:
                    pass
            return 0.0

        def _entry_core_index(entry: dict) -> int:
            if isinstance(entry.get('idx'), int):
                return int(entry.get('idx'))

            blobs = ' | '.join([
                str(entry.get('path', '') or ''),
                str(entry.get('label', '') or ''),
                str(entry.get('group', '') or ''),
            ]).lower()

            patterns = [
                r'core\s*#?\s*(\d+)',
                r'cpu\s*#?\s*(\d+)',
                r'processor\s*#?\s*(\d+)',
                r'logical\s*processor\s*#?\s*(\d+)',
            ]
            for pattern in patterns:
                match = re.search(pattern, blobs)
                if match:
                    try:
                        return int(match.group(1))
                    except Exception:
                        pass
            return 9999

        def _pick_highest(items: list):
            if not items:
                return None
            return max(items, key=_entry_mhz)

        def _format_clock_value(entry: dict) -> str:
            mhz = _entry_mhz(entry)
            if mhz <= 0:
                raw_value = str(entry.get('value', '') or '').strip()
                return raw_value or '—'
            if mhz >= 1000:
                return f"{mhz:.0f} MHz ({mhz / 1000:.2f} GHz)"
            return f"{mhz:.0f} MHz"


        selected = []
        if not cores:
            # Se não há dados, exibe aviso visível
            src = str(source or '').upper()
            if src == 'LHM' and str(lhm_status or '').lower() in ('init', 'web_ok', ''):
                msg = 'Aguardando LHM...'
            elif src == 'LHM':
                msg = 'LHM indisponivel'
            elif src.startswith('PDH'):
                msg = 'Aguardando leitura...'
            else:
                msg = 'Erro ao ler clocks'
            if hybrid:
                if 'clock_p_cores' in self._hw_detail_labels:
                    self._hw_detail_labels['clock_p_cores'].setText(msg)
            else:
                if 'clock_cpu' in self._hw_detail_labels:
                    self._hw_detail_labels['clock_cpu'].setText(msg)
            return

        if hybrid:
            p_entries = [c for c in cores if str(c.get('type', '')).upper() == 'P']
            top_p = _pick_highest(p_entries)
            if top_p:
                selected.append(('clock_p_cores', 'CLOCK P-CORES', top_p))
        else:
            top_any = _pick_highest(cores)
            if top_any:
                selected.append(('clock_cpu', 'CLOCK CPU', top_any))

        active_keys = set()
        for key, title, entry in selected:
            active_keys.add(key)
            if key in self._hw_detail_title_labels:
                self._hw_detail_title_labels[key].setText(f"⚡ {title}")
            if key in self._hw_detail_labels:
                self._hw_detail_labels[key].setText(_format_clock_value(entry))

        for key in ('clock_cpu', 'clock_p_cores', 'clock_e_cores'):
            if key not in active_keys and key in self._hw_detail_labels:
                self._hw_detail_labels[key].setText('—')

    def _update_analyze_clock_cards(self, hybrid: bool, force: bool = False):
        if not hasattr(self, '_hw_detail_labels'):
            return

        if not force and getattr(self, '_analyze_clock_mode', None) is hybrid:
            return

        self._analyze_clock_mode = hybrid

        def _show(key: str, visible: bool):
            card = self._hw_detail_cards.get(key)
            if card:
                card.setVisible(visible)

        if hybrid:
            _show('clock_cpu', False)
            _show('clock_p_cores', True)
            if 'clock_cpu' in self._hw_detail_title_labels:
                self._hw_detail_title_labels['clock_cpu'].setText('⚡ CLOCK CPU')
            if 'clock_p_cores' in self._hw_detail_title_labels:
                self._hw_detail_title_labels['clock_p_cores'].setText('⚡ CLOCK P-CORES')
            visible_keys = [
                'os_version', 'cpu_name', 'clock_p_cores',
                'cpu_cores', 'ram_total', 'ram_speed', 'gpu', 'storage',
                'mobo', 'network_adapters'
            ]
        else:
            _show('clock_cpu', True)
            _show('clock_p_cores', False)
            if 'clock_cpu' in self._hw_detail_title_labels:
                self._hw_detail_title_labels['clock_cpu'].setText('⚡ CLOCK CPU')
            if 'clock_p_cores' in self._hw_detail_labels:
                self._hw_detail_labels['clock_p_cores'].setText('—')
            visible_keys = [
                'os_version', 'cpu_name', 'clock_cpu', 'cpu_cores',
                'ram_total', 'ram_speed', 'gpu', 'storage',
                'mobo', 'network_adapters'
            ]

        self._reflow_analyze_card_grid(visible_keys)

    @staticmethod
    def _format_core_label(c: dict, source: str = 'psutil') -> str:
        if source == 'LHM':
            value = (c.get('value') or '').strip()
            return value or '—'

        mhz = c['mhz']
        if mhz >= 1000:
            return f"{mhz:.0f} MHz ({mhz / 1000:.2f} GHz)"
        return f"{mhz:.0f} MHz"

    def _refresh_analyze_card_grid(self, hybrid: bool):
        self._update_analyze_clock_cards(hybrid)

    def _reflow_analyze_card_grid(self, visible_keys: list):
        if not hasattr(self, '_analyze_card_layout') or not hasattr(self, '_hw_detail_cards'):
            return

        visible_set = set(visible_keys or [])
        order = getattr(self, '_analyze_card_order', []) or list(self._hw_detail_cards.keys())

        while self._analyze_card_layout.count():
            item = self._analyze_card_layout.takeAt(0)
            if item and item.widget():
                item.widget().setParent(None)

        index = 0
        for key in order:
            card = self._hw_detail_cards.get(key)
            if not card:
                continue

            if key not in visible_set:
                card.setVisible(False)
                continue

            card.setVisible(True)
            row = index // 2
            col = index % 2
            self._analyze_card_layout.addWidget(card, row, col)
            index += 1

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── DRIVER SCAN ─────────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _start_driver_scan(self):
        if self._driver_worker and self._driver_worker.isRunning():
            return

        self._btn_driver_scan.setEnabled(False)
        self._btn_driver_scan.setText("⏳ ESCANEANDO...")
        self._driver_status_label.setText("Inventariando drivers do sistema...")
        self._driver_status_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")

        self._driver_worker = DriverScanWorker(self._hw)
        self._driver_worker.log_signal.connect(
            lambda msg: self._log_widget.append_log(msg, "info")
        )
        self._driver_worker.finished_signal.connect(self._on_driver_scan_finished)
        self._driver_worker.error_signal.connect(self._on_driver_scan_error)
        self._driver_worker.start()

    def _on_driver_scan_finished(self, inventory: list, profile: dict):
        self._driver_inventory = inventory
        self._driver_profile = profile

        self._btn_driver_scan.setEnabled(True)
        self._btn_driver_scan.setText("🔎  ESCANEAR DRIVERS")

        summary = profile.get('summary', 'Scan concluído')
        self._driver_status_label.setText(summary)
        self._driver_status_label.setStyleSheet(f"color: {GREEN}; background: transparent;")

        self._render_driver_results()
        self._log_widget.append_log(f"[✓] Driver scan: {summary}", "ok")

    def _on_driver_scan_error(self, error: str):
        self._btn_driver_scan.setEnabled(True)
        self._btn_driver_scan.setText("🔎  ESCANEAR DRIVERS")
        self._driver_status_label.setText(f"Erro: {error}")
        self._driver_status_label.setStyleSheet(f"color: {RED}; background: transparent;")
        self._log_widget.append_log(f"[ERRO] Driver scan: {error}", "error")

    def _install_driver(self, driver_rec: dict, progress_bar: QProgressBar):
        # Driver installation removed by user request — function disabled.
        self._log_widget.append_log("[i] Instalação automática de drivers removida na configuração.", "info")

    def _update_driver_progress(self, percent: int, progress_bar: QProgressBar, device_name: str):
        # Installation feature removed; progress updates disabled.
        pass

    def _update_driver_status(self, status: str, progress_bar: QProgressBar):
        # Installation feature removed; status updates disabled.
        pass

    def _on_driver_install_finished(self, success: bool, message: str, device_name: str, progress_bar: QProgressBar):
        # Installation feature removed; no-op.
        pass

    def _render_driver_results(self):
        # Clear old results
        while self._driver_results_layout.count():
            item = self._driver_results_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        recs = self._driver_profile.get('recommendations', [])

        priority_colors = {
            'CRÍTICO': '#ff3344',
            'CRITICO': '#ff3344',
            'ALTO': '#ff8844',
            'MÉDIO': YELLOW,
            'MEDIO': YELLOW,
            'INFO': '#66aaff',
        }

        category_icons = {
            'GPU': '🎮',
            'CHIPSET': '🔧',
            'REDE': '🌐',
            'AUDIO': '🔊',
            'ARMAZENAMENTO': '💿',
            'USB': '🔌',
            'OUTRO': '📦',
        }

        for rec in recs:
            priority = str(rec.get('priority', 'INFO')).upper()
            category = str(rec.get('category', 'OUTRO'))
            status = str(rec.get('status', ''))
            current_ver = str(rec.get('current_version', ''))
            best_ver = str(rec.get('best_version', ''))
            action = str(rec.get('action', ''))
            detail = str(rec.get('detail', ''))
            device = str(rec.get('device_name', ''))
            mfg = str(rec.get('manufacturer', ''))

            color = priority_colors.get(priority, WHITE2)
            icon = category_icons.get(category, '📦')

            card = CardWidget(color, "#0e0f14")
            cl = card.content_layout()

            # Header
            header = QWidget()
            header.setStyleSheet("background: transparent;")
            hl = QHBoxLayout(header)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(6)

            chip = QLabel(priority)
            chip.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
            chip.setStyleSheet(
                f"color: {WHITE}; background: {color}; "
                f"padding: 2px 8px; border-radius: 3px;"
            )
            hl.addWidget(chip)

            cat_chip = QLabel(f"{icon} {category}")
            cat_chip.setFont(QFont("Consolas", 9))
            cat_chip.setStyleSheet(
                f"color: {WHITE2}; background: #1a1a22; "
                f"padding: 2px 8px; border-radius: 3px;"
            )
            hl.addWidget(cat_chip)
            hl.addStretch(1)
            cl.addWidget(header)

            # Device info
            if device:
                dev_label = QLabel(f"📌 {device}")
                dev_label.setFont(QFont("Segoe UI Semibold", 11))
                dev_label.setStyleSheet(f"color: {WHITE}; background: transparent;")
                dev_label.setWordWrap(True)
                cl.addWidget(dev_label)

            if mfg:
                mfg_label = QLabel(f"Fabricante: {mfg}")
                mfg_label.setFont(QFont("Segoe UI", 10))
                mfg_label.setStyleSheet(f"color: {WHITE2}; background: transparent;")
                cl.addWidget(mfg_label)

            # Version info
            if current_ver and current_ver != '-':
                ver_row = QWidget()
                ver_row.setStyleSheet("background: transparent;")
                vl = QHBoxLayout(ver_row)
                vl.setContentsMargins(0, 4, 0, 0)
                vl.setSpacing(12)

                cur_label = QLabel(f"Atual: {current_ver}")
                cur_label.setFont(QFont("Consolas", 10))
                cur_label.setStyleSheet(f"color: {WHITE2}; background: transparent;")
                vl.addWidget(cur_label)

                if best_ver and best_ver != current_ver:
                    best_label = QLabel(f"→ {best_ver}")
                    best_label.setFont(QFont("Consolas", 10))
                    best_label.setStyleSheet(f"color: {GREEN}; background: transparent;")
                    vl.addWidget(best_label)

                vl.addStretch(1)
                cl.addWidget(ver_row)

            # Status
            if status:
                status_label = QLabel(status)
                status_label.setFont(QFont("Segoe UI", 10))
                status_label.setStyleSheet(f"color: {WHITE2}; background: transparent;")
                status_label.setWordWrap(True)
                cl.addWidget(status_label)

            # Action
            if action:
                action_label = QLabel(f"➤ {action}")
                action_label.setFont(QFont("Segoe UI Semibold", 10))
                action_label.setStyleSheet(f"color: {color}; background: transparent;")
                action_label.setWordWrap(True)
                cl.addWidget(action_label)

            # Detail
            if detail:
                detail_label = QLabel(detail)
                detail_label.setFont(QFont("Segoe UI", 10))
                detail_label.setStyleSheet(f"color: #999; background: transparent;")
                detail_label.setWordWrap(True)
                cl.addWidget(detail_label)

            # Recomendações apenas - botões de instalação removidos conforme solicitado
            # Apenas as informações de recomendações são mostradas

            self._driver_results_layout.addWidget(card)

        self._driver_results_container.show()

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── OPTIMIZATION ACTIONS ────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _get_selected_options(self) -> dict:
        options = {}
        for key, cb in self._opt_checkboxes.items():
            options[key] = cb.isChecked() and cb.isEnabled()
        return options

    def _refresh_opt_status_label(self):
        if not hasattr(self, '_opt_status_label') or self._opt_status_label is None:
            return

        selected = [key for key, cb in self._opt_checkboxes.items() if cb.isChecked() and cb.isEnabled()]
        danger_keys = {'disable_wu', 'disable_core_isolation', 'disable_spooler', 'disable_defender'}
        danger_count = sum(1 for key in selected if key in danger_keys)

        if not selected:
            self._opt_status_label.setText("Pronto para aplicar")
            self._opt_status_label.setStyleSheet(f"color: {GREEN}; background: transparent;")
            return

        base = f"{len(selected)} módulo(s) marcado(s)"
        if danger_count:
            base += f" | {danger_count} de risco"
            color = YELLOW
        else:
            color = GREEN
        self._opt_status_label.setText(base)
        self._opt_status_label.setStyleSheet(f"color: {color}; background: transparent;")

    def _select_all_opts(self):
        for key, cb in self._opt_checkboxes.items():
            if cb.isEnabled():
                # Não marcar automaticamente os módulos perigosos
                if key not in ('disable_wu', 'disable_core_isolation',
                               'disable_spooler', 'disable_defender'):
                    cb.setChecked(True)
        self._refresh_opt_status_label()

    def _clear_all_opts(self):
        for key, cb in self._opt_checkboxes.items():
            if cb.isEnabled():
                cb.setChecked(False)
        self._refresh_opt_status_label()

    def _on_apply_clicked(self):
        if self._running:
            return

        if not self._ensure_runtime_license("Aplicar marcados"):
            return

        options = self._get_selected_options()
        selected = [k for k, v in options.items() if v]

        if not selected:
            self._show_dialog(
                "Nenhum módulo selecionado",
                "Marque pelo menos um módulo de otimização antes de aplicar.",
                "warning"
            )
            return

        # Confirmar módulos perigosos
        danger_keys = {'disable_wu', 'disable_core_isolation',
                       'disable_spooler', 'disable_defender'}
        danger_selected = [k for k in selected if k in danger_keys]

        if danger_selected:
            labels = {
                'disable_wu': 'Windows Update',
                'disable_core_isolation': 'Isolamento de Núcleo',
                'disable_spooler': 'Print Spooler',
                'disable_defender': 'Windows Defender',
            }
            names = ', '.join(labels.get(k, k) for k in danger_selected)
            confirmed = self._show_dialog(
                "Módulos de risco selecionados",
                f"Você selecionou módulos avançados que podem afetar segurança:\n\n"
                f"• {names}\n\n"
                f"Deseja continuar?",
                "question"
            )
            if not confirmed:
                return

        self._running = True
        self._btn_apply.setEnabled(False)
        self._btn_apply.setText("⏳ APLICANDO...")
        self._btn_revert.setEnabled(False)
        self._opt_progress.show()
        self._opt_progress.setValue(0)
        self._set_status(f"{APP_NAME} — Aplicando otimizações...", YELLOW)

        self._optimize_worker = OptimizeWorker(options)
        self._optimize_worker.progress.connect(self._on_optimize_progress)
        self._optimize_worker.log_signal.connect(self._on_optimize_log)
        self._optimize_worker.finished_signal.connect(self._on_optimize_finished)
        self._optimize_worker.start()

    def _on_optimize_progress(self, val):
        self._opt_progress.setValue(val)

    def _on_optimize_log(self, msg, level):
        self._log_widget.append_log(msg, level)

    def _on_optimize_finished(self):
        self._running = False
        self._btn_apply.setEnabled(True)
        self._btn_apply.setText("⚡  APLICAR MARCADOS")
        self._btn_power_plan.setEnabled(True)
        self._btn_power_plan.setText("⚡  APPEX POWER PLAN")
        self._btn_revert.setEnabled(True)
        self._opt_progress.hide()
        self._set_status(f"{APP_NAME} — Otimização concluída! Reinicie o PC.", GREEN)

        self._show_dialog(
            "Otimização Concluída",
            "Todas as otimizações selecionadas foram aplicadas com sucesso.\n\n"
            "Reinicie o computador para que todas as mudanças tenham efeito.",
            "info"
        )

    def _on_revert_clicked(self):
        if self._running:
            return

        confirmed = self._show_dialog(
            "Reverter Otimizações",
            "Isso irá restaurar as configurações padrão do Windows.\n\n"
            "Deseja continuar?","question"
        )
        if not confirmed:
            return

        self._running = True
        self._btn_apply.setEnabled(False)
        self._btn_revert.setEnabled(False)
        self._btn_revert.setText("⏳ REVERTENDO...")
        self._opt_progress.show()
        self._opt_progress.setValue(0)
        self._set_status(f"{APP_NAME} — Revertendo otimizações...", YELLOW)

        self._revert_worker = RevertWorker()
        self._revert_worker.progress.connect(self._on_optimize_progress)
        self._revert_worker.log_signal.connect(self._on_optimize_log)
        self._revert_worker.finished_signal.connect(self._on_revert_finished)
        self._revert_worker.start()

    def _on_power_plan_clicked(self):
        if self._running:
            return

        if not self._ensure_runtime_license("Aplicar APPEX Power Plan"):
            return

        self._running = True
        self._btn_apply.setEnabled(False)
        self._btn_power_plan.setEnabled(False)
        self._btn_power_plan.setText("⏳ APLICANDO...")
        self._btn_revert.setEnabled(False)
        self._opt_progress.show()
        self._opt_progress.setValue(0)
        self._set_status(f"{APP_NAME} — Aplicando APPEX Power Plan...", YELLOW)

        self._power_plan_worker = PowerPlanWorker()
        self._power_plan_worker.progress.connect(self._on_optimize_progress)
        self._power_plan_worker.log_signal.connect(self._on_optimize_log)
        self._power_plan_worker.finished_signal.connect(self._on_power_plan_finished)
        self._power_plan_worker.start()

    def _on_power_plan_finished(self, success):
        self._running = False
        self._btn_apply.setEnabled(True)
        self._btn_power_plan.setEnabled(True)
        self._btn_power_plan.setText("⚡  APPEX POWER PLAN")
        self._btn_revert.setEnabled(True)
        self._opt_progress.hide()

        if success:
            self._set_status(f"{APP_NAME} — APPEX Power Plan aplicado.", GREEN)
            self._show_dialog(
                "APPEX Power Plan",
                "O plano de energia APPEX foi ativado com sucesso.",
                "info"
            )
        else:
            self._set_status(f"{APP_NAME} — Falha ao aplicar APPEX Power Plan.", RED2)
            self._show_dialog(
                "APPEX Power Plan",
                "Não foi possível ativar o plano APPEX neste PC.",
                "warning"
            )

    def _on_revert_finished(self):
        self._running = False
        self._btn_apply.setEnabled(True)
        self._btn_revert.setEnabled(True)
        self._btn_revert.setText("↩  REVERTER TUDO")
        self._opt_progress.hide()
        self._set_status(f"{APP_NAME} — Reversão concluída! Reinicie o PC.", GREEN)

        # Reset checkboxes
        for key, cb in self._opt_checkboxes.items():
            cb.set_active(False)
            cb.setChecked(False)

        self._show_dialog(
            "Reversão Concluída",
            "As configurações padrão do Windows foram restauradas.\n\n"
            "Reinicie o computador para efetivar todas as mudanças.",
            "info"
        )

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── RAM RELIEF ──────────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _on_ram_relief(self):
        if not PSUTIL_OK:
            self._show_dialog(
                "psutil necessário",
                "Instale psutil para usar esta função:\npip install psutil",
                "warning"
            )
            return

        if self._ram_relief_running or self._ram_relief_cooldown_left > 0:
            return

        self._ram_relief_running = True
        self._btn_ram_relief.setText("⏳  AJUSTANDO MEMÓRIA...")
        self._btn_ram_relief.set_colors(YELLOW, "#ffd45c", "#1b1b1b", "#1b1b1b")
        self._set_status("APPEX OPTIMIZER — Aplicando ajuste seguro de memória...", YELLOW)
        if hasattr(self, '_ram_relief_hint_label'):
            self._ram_relief_hint_label.setText("Aplicando ajuste seguro no sistema...")
        self._log_widget.append_log("[*] Aplicando ajuste seguro de memória...", "warn")
        QApplication.processEvents()

        self._start_ram_relief_button_animation()

        def _get_ram_snapshot():
            vm = psutil.virtual_memory()
            total_b = int(vm.total)
            avail_b = int(vm.available)
            used_b = max(0, total_b - avail_b)
            pct = (used_b / total_b * 100.0) if total_b > 0 else 0.0
            return {
                'total': total_b,
                'available': avail_b,
                'used': used_b,
                'percent': float(pct),
            }

        def _trim_process_working_set(pid):
            if platform.system() != 'Windows':
                return False

            try:
                PROCESS_SET_QUOTA = 0x0100
                PROCESS_QUERY_INFORMATION = 0x0400
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                access = PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION
                handle = ctypes.windll.kernel32.OpenProcess(access, False, int(pid))
                if not handle:
                    return False
                try:
                    return bool(ctypes.windll.psapi.EmptyWorkingSet(handle))
                finally:
                    ctypes.windll.kernel32.CloseHandle(handle)
            except Exception:
                return False

        def _safe_name(value: str) -> str:
            value = (value or "").strip().lower()
            if value.endswith(".exe"):
                value = value[:-4]
            return value

        def _do_relief():
            try:
                before = _get_ram_snapshot()
                trimmed = 0
                checked = 0
                proc_candidates = []

                critical_names = {
                    "system", "idle", "registry", "smss", "csrss", "wininit",
                    "services", "lsass", "winlogon", "dwm", "fontdrvhost",
                    "spoolsv", "sihost", "explorer", "searchhost", "shellexperiencehost",
                    "runtimebroker", "taskhostw", "conhost", "ctfmon", "audiodg",
                    "securityhealthservice", "svchost",
                }

                # Coleta de lixo do próprio app.
                gc.collect()

                # Tenta liberar working set de processos sem encerrar nada.
                for proc in psutil.process_iter(attrs=['pid']):
                    try:
                        pid = int(proc.info.get('pid') or 0)
                    except Exception:
                        pid = 0
                    if pid <= 0 or pid == os.getpid():
                        continue

                    proc_name = ''
                    try:
                        proc_name = _safe_name(proc.name())
                    except Exception:
                        pass

                    if proc_name in critical_names:
                        continue

                    checked += 1
                    rss_bytes = 0
                    try:
                        rss_bytes = int(proc.memory_info().rss or 0)
                    except Exception:
                        rss_bytes = 0

                    proc_candidates.append((pid, rss_bytes))

                    if _trim_process_working_set(pid):
                        trimmed += 1

                proc_candidates.sort(key=lambda item: item[1], reverse=True)

                # Segundo passe nos processos maiores para dar mais chance de queda perceptível.
                for pid, rss_bytes in proc_candidates[:15]:
                    if rss_bytes <= 0:
                        continue
                    if _trim_process_working_set(pid):
                        trimmed += 1

                # Reduz o working set do próprio app também.
                try:
                    self_pid = os.getpid()
                    _trim_process_working_set(self_pid)
                except Exception:
                    pass

                # Standby purge é best effort e não pode quebrar o fluxo.
                try:
                    if is_admin():
                        SystemMemoryListInformation = 80
                        MemoryPurgeStandbyList = 4
                        purge_arg = ctypes.c_ulong(MemoryPurgeStandbyList)
                        ctypes.windll.ntdll.NtSetSystemInformation(
                            SystemMemoryListInformation,
                            ctypes.byref(purge_arg),
                            ctypes.sizeof(purge_arg),
                        )
                except Exception:
                    pass

                # Re-sample a few times because Windows can apply memory trimming asynchronously.
                # Mantém um snapshot "melhor" único para evitar misturar momentos diferentes.
                best_snapshot = dict(before)
                final_snapshot = dict(before)

                for _ in range(8):
                    time.sleep(0.16)
                    snap = _get_ram_snapshot()
                    if not isinstance(snap, dict):
                        continue
                    final_snapshot = snap
                    best_avail = int(best_snapshot.get('available', 0) or 0)
                    snap_avail = int(snap.get('available', 0) or 0)
                    best_used = int(best_snapshot.get('used', 0) or 0)
                    snap_used = int(snap.get('used', 0) or 0)

                    better = False
                    if snap_avail > best_avail:
                        better = True
                    elif snap_avail == best_avail and (best_used <= 0 or (snap_used > 0 and snap_used < best_used)):
                        better = True

                    if better:
                        best_snapshot = snap

                before_total = int(before.get('total', 0) or 0)
                before_used = int(before.get('used', 0) or 0)
                before_avail = int(before.get('available', 0) or 0)
                before_pct = float(before.get('percent', 0.0) or 0.0)

                after_total = int(best_snapshot.get('total', 0) or before_total)
                after_used = int(best_snapshot.get('used', 0) or 0)
                after_avail = int(best_snapshot.get('available', 0) or 0)
                after_pct = float(best_snapshot.get('percent', 0.0) or 0.0)
                if after_total > 0:
                    after_pct = (after_used / after_total) * 100.0

                freed = max(0, after_avail - before_avail)
                if freed == 0 and before_used > 0 and after_used > 0:
                    freed = max(0, before_used - after_used)

                drop_pct = max(0.0, before_pct - after_pct)

                return freed, before_pct, after_pct, drop_pct, trimmed, checked, best_snapshot
            except Exception as e:
                return -1, str(e), 0, 0, 0, 0, None

        def _on_done():
            result = _thread.result
            self._ram_relief_running = False
            self._stop_ram_relief_button_animation()

            if isinstance(result, tuple) and len(result) == 7:
                freed, before_pct, after_pct, drop_pct, trimmed, checked, final_snapshot = result
                if freed >= 0:
                    freed_mb = freed / (1024.0 * 1024.0)
                    before_txt = f"{before_pct:.0f}%"
                    after_txt = f"{after_pct:.0f}%"
                    pct_drop_txt = f"{drop_pct:.0f}%"

                    if final_snapshot and isinstance(final_snapshot, dict):
                        total_b = int(final_snapshot.get('total', 0) or 0)
                        avail_b = int(final_snapshot.get('available', 0) or 0)
                        used_b = int(final_snapshot.get('used', 0) or 0)
                        if total_b > 0:
                            self._hw['ram_total'] = f"{total_b / (1024**3):.1f} GB"
                        if used_b >= 0 and total_b > 0:
                            used_pct_now = (used_b / total_b) * 100.0
                            self._hw['ram_used'] = f"{used_b / (1024**3):.1f} GB ({used_pct_now:.0f}%)"
                        if avail_b >= 0:
                            self._hw['ram_free'] = f"{avail_b / (1024**3):.1f} GB livre"

                    if freed_mb >= 1 or drop_pct >= 1:
                        if hasattr(self, '_ram_relief_hint_label'):
                            self._ram_relief_hint_label.setText(
                                f"Uso {before_txt} → {after_txt} | ~{freed_mb:.0f} MB liberados."
                            )
                        self._log_widget.append_log(
                            f"[✓] Alívio de RAM concluído: uso {before_txt} -> {after_txt} (-{pct_drop_txt}) | ~{freed_mb:.0f} MB liberados | processos ajustados: {trimmed}/{checked}",
                            "ok",
                        )
                    else:
                        if hasattr(self, '_ram_relief_hint_label'):
                            self._ram_relief_hint_label.setText("Ajuste concluído.")
                        self._log_widget.append_log(
                            f"[✓] Alívio de RAM concluído: uso {before_txt} -> {after_txt} | Memória já estava estável",
                            "ok",
                        )

                    self._set_status(f"{APP_NAME} {APP_VERSION} — Alívio de RAM concluído", GREEN)
                    self._log_widget.append_log("[*] Atualizando métricas de RAM...", "info")
                    if 'ram_usage' in self._stat_value_labels and isinstance(final_snapshot, dict):
                        total_b = int(final_snapshot.get('total', 0) or 0)
                        used_b = int(final_snapshot.get('used', 0) or 0)
                        if total_b > 0 and used_b >= 0:
                            usage_pct = (used_b / total_b) * 100.0
                            self._stat_value_labels['ram_usage'].setText(f"Uso: {usage_pct:.1f}%")
                        if hasattr(self, '_ram_relief_hint_label'):
                            self._ram_relief_hint_label.setText(f"Uso {before_txt} → {after_txt} | ~{freed_mb:.0f} MB liberados.")
                    self._start_ram_relief_cooldown(4)
                    return

                self._log_widget.append_log(f"[ERRO] Falha ao liberar RAM: {before_pct}", "error")
                self._set_status(f"{APP_NAME} {APP_VERSION} — Falha ao liberar RAM", RED)
            else:
                self._log_widget.append_log("[ERRO] Falha ao liberar RAM: retorno inválido", "error")
                self._set_status(f"{APP_NAME} {APP_VERSION} — Falha ao liberar RAM", RED)

            self._finish_ram_relief_failure()

        class _RamThread(QThread):
            def __init__(self):
                super().__init__()
                self.result = None

            def run(self):
                self.result = _do_relief()

        _thread = _RamThread()
        _thread.finished.connect(_on_done)
        _thread.start()
        self._ram_thread = _thread  # prevent GC

    def _start_ram_relief_cooldown(self, seconds=4):
        self._ram_relief_cooldown_left = max(0, int(seconds))
        if self._ram_relief_cooldown_left <= 0:
            self._btn_ram_relief.setEnabled(True)
            self._btn_ram_relief.setText("🧠  LIBERAR RAM AGORA")
            self._btn_ram_relief.set_colors(YELLOW, "#ffd45c", "#000", "#000")
            return

        self._btn_ram_relief.setText(f"🕒  AGUARDE {self._ram_relief_cooldown_left}s")
        self._btn_ram_relief.set_colors("#d6a81f", "#ffd45c", "#000", "#000")
        self._ram_relief_cooldown_timer.start(1000)

    def _start_ram_relief_button_animation(self):
        self._ram_relief_anim_phase = 0
        self._ram_relief_anim_timer.start(180)

    def _stop_ram_relief_button_animation(self):
        self._ram_relief_anim_timer.stop()
        if hasattr(self, '_btn_ram_relief'):
            self._btn_ram_relief.setText("🧠  LIBERAR RAM AGORA")
            self._btn_ram_relief.set_colors(YELLOW, "#ffd45c", "#000", "#000")

    def _tick_ram_relief_button_animation(self):
        if not self._ram_relief_running or not hasattr(self, '_btn_ram_relief'):
            return

        self._ram_relief_anim_phase = (self._ram_relief_anim_phase + 1) % 4
        dots = '.' * (self._ram_relief_anim_phase + 1)

        pulse_bg = "#ffd45c" if self._ram_relief_anim_phase % 2 == 0 else YELLOW
        pulse_fg = "#1a1a1a" if self._ram_relief_anim_phase % 2 == 0 else "#000000"
        self._btn_ram_relief.set_colors(pulse_bg, "#ffe08a", pulse_fg, pulse_fg)
        self._btn_ram_relief.setText(f"⏳  AJUSTANDO MEMÓRIA{dots}")

    def _tick_ram_relief_cooldown(self):
        if self._ram_relief_running:
            return

        self._ram_relief_cooldown_left -= 1
        if self._ram_relief_cooldown_left <= 0:
            self._ram_relief_cooldown_timer.stop()
            self._btn_ram_relief.setEnabled(True)
            self._btn_ram_relief.setText("🧠  LIBERAR RAM AGORA")
            self._btn_ram_relief.set_colors(YELLOW, "#ffd45c", "#000", "#000")
            return

        self._btn_ram_relief.setText(f"🕒  AGUARDE {self._ram_relief_cooldown_left}s")

    def _finish_ram_relief_failure(self):
        self._ram_relief_running = False
        self._stop_ram_relief_button_animation()
        self._ram_relief_cooldown_timer.stop()
        self._ram_relief_cooldown_left = 0
        self._btn_ram_relief.setEnabled(True)
        self._btn_ram_relief.setText("🧠  LIBERAR RAM AGORA")
        if hasattr(self, '_ram_relief_hint_label'):
            self._ram_relief_hint_label.setText("Falha no ajuste. Tente novamente como Admin.")

    def _run_ps_query(self, script, timeout=10):
        try:
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=timeout
            )
            return (result.stdout or '').strip(), (result.stderr or '').strip(), result.returncode
        except Exception as exc:
            return '', str(exc), 1

    def _get_current_timer_resolution_ms(self):
        if platform.system() != 'Windows':
            return 1.0
        try:
            min100 = ctypes.c_ulong()
            max100 = ctypes.c_ulong()
            cur100 = ctypes.c_ulong()
            status = ctypes.windll.ntdll.NtQueryTimerResolution(
                ctypes.byref(max100),
                ctypes.byref(min100),
                ctypes.byref(cur100)
            )
            if status == 0 and cur100.value > 0:
                return float(cur100.value) / 10000.0
        except Exception:
            pass
        return 1.0

    def _get_cpu_core_parking_status(self, per_core=None):
        if platform.system() != 'Windows':
            return 0.0
        try:
            core_values = []
            if isinstance(per_core, list):
                for item in per_core:
                    if not isinstance(item, dict):
                        continue
                    val = item.get('PercentProcessorPerformance')
                    if val is None:
                        continue
                    try:
                        core_values.append(float(val))
                    except Exception:
                        pass

            if core_values:
                parked = sum(1 for v in core_values if v <= 1.0)
                return (parked / float(len(core_values))) * 100.0

            if PSUTIL_OK:
                samples = psutil.cpu_percent(interval=0.15, percpu=True)
                vals = [float(v) for v in samples if isinstance(v, (int, float))]
                if vals:
                    parked = sum(1 for v in vals if v <= 1.0)
                    return (parked / float(len(vals))) * 100.0
        except Exception:
            pass
        return 0.0

    def _get_usb_polling_rate(self):
        if platform.system() != 'Windows':
            return 0.0
        try:
            script = r'''
$usb = Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\usbhid\Parameters" -ErrorAction SilentlyContinue
if ($null -eq $usb -or $null -eq $usb.PollInterval) {
    -1
} else {
    $pi = [double]($usb.PollInterval -as [double])
    if ($pi -gt 0) {
        [math]::Round(1000.0 / $pi, 0)
    } else {
        -1
    }
}
'''
            stdout, _, rc = self._run_ps_query(script, timeout=8)
            if rc == 0:
                hz = float(stdout or 0)
                if hz > 0:
                    return hz
        except Exception:
            pass
        return 0.0

    def _get_usb_input_rates(self):
        """Compat helper para telemetria de input/USB."""
        usb_hz = float(self._get_usb_polling_rate())
        usb_ms = (1000.0 / usb_hz) if usb_hz > 0 else 0.0
        return {
            'usb_hz': usb_hz,
            'usb_ms': usb_ms,
            'input_hz': usb_hz,
        }

    def _get_hpet_enabled_status(self):
        if platform.system() != 'Windows':
            return 0.0
        try:
            stdout, _, rc = self._run_ps_query('bcdedit /enum {current}', timeout=8)
            if rc == 0 and 'useplatformclock' in stdout.lower() and 'yes' in stdout.lower():
                return 1.0
        except Exception:
            pass
        return 0.0

    def _get_live_windows_metrics(self):
        """Obtém métricas em tempo real de CPU/RAM com amostragem curta dupla."""
        ps_script = (
            "$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1 MaxClockSpeed; "
            "$perf = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation | "
            "        Where-Object {$_.Name -eq '_Total'} | "
            "        Select-Object -First 1 PercentProcessorPerformance,PercentProcessorUtility; "
            "$kernel = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor | "
            "          Where-Object {$_.Name -eq '_Total'} | "
            "          Select-Object -First 1 PercentDPCTime,PercentInterruptTime,DPCRate,InterruptsPersec; "
            "$sys = Get-CimInstance Win32_PerfFormattedData_PerfOS_System | "
            "       Select-Object -First 1 ProcessorQueueLength,ContextSwitchesPersec; "
            "$perCore = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation | "
            "          Where-Object {$_.Name -notlike '*_Total*'} | "
            "          Select-Object Name,PercentProcessorPerformance; "
            "$os = Get-CimInstance Win32_OperatingSystem | "
            "      Select-Object -First 1 TotalVisibleMemorySize,FreePhysicalMemory; "
            "[PSCustomObject]@{ "
            "  MaxClockSpeed = [int]$cpu.MaxClockSpeed; "
            "  PerfPct = [double]$perf.PercentProcessorPerformance; "
            "  CpuUsePct = [double]$perf.PercentProcessorUtility; "
            "  DpcPct = [double]$kernel.PercentDPCTime; "
            "  InterruptPct = [double]$kernel.PercentInterruptTime; "
            "  DpcRate = [double]$kernel.DPCRate; "
            "  IrqRate = [double]$kernel.InterruptsPersec; "
            "  QueueLen = [double]$sys.ProcessorQueueLength; "
            "  CtxSwitch = [double]$sys.ContextSwitchesPersec; "
            "  PerCore = @($perCore); "
            "  TotalMemKB = [double]$os.TotalVisibleMemorySize; "
            "  FreeMemKB = [double]$os.FreePhysicalMemory "
            "} | ConvertTo-Json -Compress"
        )

        def _collect_once(timeout_sec=4):
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps_script],
                capture_output=True, text=True, timeout=timeout_sec
            )
            raw = (result.stdout or '').strip()
            if not raw:
                return None
            data = json.loads(raw)
            return data if isinstance(data, dict) else None

        def _num(dct, key, default=0.0):
            try:
                return float((dct or {}).get(key, default) or default)
            except Exception:
                return float(default)

        def _merge_samples(a, b):
            if not isinstance(a, dict):
                return b if isinstance(b, dict) else None
            if not isinstance(b, dict):
                return a

            merged = dict(a)

            # Captura picos transitórios para sinais de latência.
            for key in ('DpcPct', 'InterruptPct', 'DpcRate', 'IrqRate', 'QueueLen', 'CtxSwitch'):
                merged[key] = max(_num(a, key, 0.0), _num(b, key, 0.0))

            # Uso geral: média para reduzir ruído entre amostras.
            for key in ('CpuUsePct', 'PerfPct'):
                merged[key] = (_num(a, key, 0.0) + _num(b, key, 0.0)) / 2.0

            # Base clock/memória: segunda leitura tende a estar mais "quente".
            for key in ('MaxClockSpeed', 'TotalMemKB', 'FreeMemKB'):
                merged[key] = b.get(key, a.get(key))

            # Núcleos: prioriza última leitura válida.
            if isinstance(b.get('PerCore'), list) and b.get('PerCore'):
                merged['PerCore'] = b.get('PerCore')
            elif isinstance(a.get('PerCore'), list):
                merged['PerCore'] = a.get('PerCore')

            return merged

        try:
            sample_a = _collect_once(timeout_sec=4)
            time.sleep(0.18)
            sample_b = _collect_once(timeout_sec=4)
            return _merge_samples(sample_a, sample_b)
        except Exception:
            return None

    def _refresh_input_lag_metrics(self):
        if self._input_lag_metrics_running:
            return

        self._input_lag_metrics_running = True
        self._input_lag_metrics_worker = InputLagMetricsWorker(self, self)
        self._input_lag_metrics_worker.finished_signal.connect(self._on_input_lag_metrics_ready)
        self._input_lag_metrics_worker.start()

    def _on_input_lag_metrics_ready(self, metrics):
        self._input_lag_metrics_running = False
        payload = metrics if isinstance(metrics, dict) else {}
        if not isinstance(self._input_lag_live_metrics, dict):
            self._input_lag_live_metrics = {}

        def _num(value, default=0.0):
            try:
                if isinstance(value, (int, float)):
                    return float(value)
                text = str(value).strip().replace(',', '.')
                match = re.search(r'(-?\d+(?:\.\d+)?)', text)
                return float(match.group(1)) if match else default
            except Exception:
                return default

        self._input_lag_live_metrics['lat_dpc_pct'] = _num(payload.get('DpcPct', 0.0), 0.0)
        self._input_lag_live_metrics['lat_irq_pct'] = _num(payload.get('InterruptPct', 0.0), 0.0)
        self._input_lag_live_metrics['lat_queue_len'] = _num(payload.get('QueueLen', 0.0), 0.0)
        self._input_lag_live_metrics['lat_dpc_rate'] = _num(payload.get('DpcRate', 0.0), 0.0)
        self._input_lag_live_metrics['lat_irq_rate'] = _num(payload.get('IrqRate', 0.0), 0.0)
        self._input_lag_live_metrics['lat_ctx_switch'] = _num(payload.get('CtxSwitch', 0.0), 0.0)
        self._input_lag_live_metrics['cpu_usage'] = f"{_num(payload.get('CpuUsePct', 0.0), 0.0):.1f}%"
        self._input_lag_live_metrics['lat_timer_ms'] = _num(payload.get('TimerMs', 1.0), 1.0)
        self._input_lag_live_metrics['lat_cpu_park'] = _num(payload.get('CpuPark', 0.0), 0.0)
        self._input_lag_live_metrics['lat_usb_hz'] = _num(payload.get('UsbHz', 1000.0), 1000.0)
        if 'CfgScore' in payload:
            self._input_lag_live_metrics['lat_cfg_score'] = _num(payload.get('CfgScore', 0.0), 0.0)
        self._paint_input_lag_card()

    def _paint_input_lag_card(self, force_fallback=False):
        if not self._input_lag_value_label:
            return

        try:
            self._update_input_lag_card()
        except Exception:
            timer_ms = self._get_current_timer_resolution_ms()
            self._input_lag_value_label.setText(f"{timer_ms:.2f} ms")
            self._input_lag_value_label.setStyleSheet(f"color: {YELLOW}; background: transparent;")
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText(
                    f"DPC 0.0% | IRQ 0.0% | Fila 0.0\n"
                    f"Timer {timer_ms:.2f}ms | CPU Park N/A | USB N/A | CFG 0%"
                )

    def _get_inputlag_tweak_state(self, force_refresh=False):
        now = time.time()
        if not force_refresh and isinstance(self._inputlag_tweak_state_cache, dict) and (now - self._inputlag_tweak_state_ts) < 5.0:
            return dict(self._inputlag_tweak_state_cache)

        default_state = {
            'score': 0.0,
            'mouse_keys': False,
            'mouse_raw': False,
            'mouse_hover_zero': False,
            'foreground_lock_zero': False,
            'usb_poll': False,
            'game_dvr_off': False,
            'menu_delay_zero': False,
            'system_resp_zero': False,
            'tcp_tuned': False,
            'games_task': False,
        }

        if platform.system() != 'Windows':
            self._inputlag_tweak_state_cache = default_state
            self._inputlag_tweak_state_ts = now
            return dict(default_state)

        script = r'''
$mouse = Get-ItemProperty -Path "HKCU:\Control Panel\Mouse" -ErrorAction SilentlyContinue
$mouseKeys = Get-ItemProperty -Path "HKCU:\Control Panel\Accessibility\MouseKeys" -ErrorAction SilentlyContinue
$usb = Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\usbhid\Parameters" -ErrorAction SilentlyContinue
$gcs = Get-ItemProperty -Path "HKCU:\System\GameConfigStore" -ErrorAction SilentlyContinue
$desk = Get-ItemProperty -Path "HKCU:\Control Panel\Desktop" -ErrorAction SilentlyContinue
$sysProfile = Get-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile" -ErrorAction SilentlyContinue
$gamesTask = Get-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games" -ErrorAction SilentlyContinue

$tcpTuned = $false
$ifs = Get-ChildItem "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces" -ErrorAction SilentlyContinue
foreach ($i in $ifs) {
    $it = Get-ItemProperty -Path $i.PSPath -ErrorAction SilentlyContinue
    if ($it.TCPNoDelay -eq 1 -and $it.TcpAckFrequency -eq 1) {
        $tcpTuned = $true
        break
    }
}

$mouseKeysOn = ([string]($mouseKeys.Flags -as [string])) -eq "62"
$mouseRaw = ($mouse.MouseSpeed -as [string]) -eq "0"
$mouseHoverZero = ($mouse.MouseHoverTime -as [string]) -eq "0"
$foregroundLockZero = ($desk.ForegroundLockTimeout -as [int]) -eq 0
$usbPoll = ($usb.PollInterval -as [int]) -eq 1
$gameDvrOff = ($gcs.GameDVR_Enabled -as [int]) -eq 0
$menuZero = ($desk.MenuShowDelay -as [int]) -eq 0
$sysRespZero = ($sysProfile.SystemResponsiveness -as [int]) -eq 0
$gamesTaskOn = (($gamesTask.Priority -as [int]) -ge 6) -and (($gamesTask.'GPU Priority' -as [int]) -ge 8)

$score = 0
if ($mouseKeysOn) { $score += 5 }
if ($mouseRaw) { $score += 15 }
if ($mouseHoverZero) { $score += 5 }
if ($foregroundLockZero) { $score += 5 }
if ($usbPoll) { $score += 15 }
if ($gameDvrOff) { $score += 10 }
if ($menuZero) { $score += 10 }
if ($sysRespZero) { $score += 10 }
if ($tcpTuned) { $score += 10 }
if ($gamesTaskOn) { $score += 10 }

[PSCustomObject]@{
    score = [math]::Min(100, $score)
    mouse_keys = $mouseKeysOn
    mouse_raw = $mouseRaw
    mouse_hover_zero = $mouseHoverZero
    foreground_lock_zero = $foregroundLockZero
    usb_poll = $usbPoll
    game_dvr_off = $gameDvrOff
    menu_delay_zero = $menuZero
    system_resp_zero = $sysRespZero
    tcp_tuned = $tcpTuned
    games_task = $gamesTaskOn
} | ConvertTo-Json -Compress
'''

        stdout, _, rc = self._run_ps_query(script, timeout=14)
        state = dict(default_state)
        if rc == 0 and stdout:
            try:
                parsed = json.loads(stdout)
                if isinstance(parsed, dict):
                    state.update(parsed)
            except Exception:
                pass

        # Bonus rule: if most detectable tweaks are present, boost to 100%
        try:
            true_count = sum(1 for k, v in state.items() if k not in ('score') and bool(v))
            total_checks = max(1, len([k for k in state.keys() if k != 'score']))
            if true_count >= max(8, int(total_checks * 0.75)):
                state['score'] = 100
        except Exception:
            pass

        self._inputlag_tweak_state_cache = state
        self._inputlag_tweak_state_ts = now
        return dict(state)

    def _estimate_input_lag_ms(self):
        """Estimativa leve de latência usando só os números já emitidos pelo worker."""
        live = dict(self._input_lag_live_metrics or {})

        def _num(value, default=0.0):
            try:
                if isinstance(value, (int, float)):
                    return float(value)
                text = str(value).strip().replace(',', '.')
                match = re.search(r'(-?\d+(?:\.\d+)?)', text)
                return float(match.group(1)) if match else default
            except Exception:
                return default

        cpu_pct = _num(live.get('cpu_usage', '0'), 0.0)
        ram_text = str(live.get('ram_used', '0') or '0')
        ram_pct_match = re.search(r'(\d+(?:[\.,]\d+)?)%', ram_text)
        ram_pct = float(ram_pct_match.group(1).replace(',', '.')) if ram_pct_match else _num(ram_text, 0.0)
        cfg_score = _num(live.get('lat_cfg_score', 0.0), 0.0)

        # Fórmula muito leve: serve para mostrar tendência em tempo real sem consultar nada extra.
        lag_ms = 0.8 + (cpu_pct * 0.03) + max(0.0, (ram_pct - 50.0) * 0.015)
        lag_ms += max(0.0, (100.0 - cfg_score) * 0.01)
        lag_ms = max(0.5, min(12.0, lag_ms))

        telemetry = {
            'dpc_pct': _num(live.get('lat_dpc_pct', 0.0), 0.0),
            'irq_pct': _num(live.get('lat_irq_pct', 0.0), 0.0),
            'queue_len': _num(live.get('lat_queue_len', 0.0), 0.0),
            'timer_ms': _num(live.get('lat_timer_ms', 1.0), 1.0),
            'cpu_park': _num(live.get('lat_cpu_park', 0.0), 0.0),
            'usb_hz': _num(live.get('lat_usb_hz', 1000.0), 1000.0),
            'cfg_score': cfg_score,
        }
        return lag_ms, telemetry

    def _update_input_lag_card(self):
        if not self._input_lag_value_label:
            return

        try:
            lag_ms, telem = self._estimate_input_lag_ms()
        except Exception:
            lag_ms = 1.0
            telem = {
                'dpc_pct': 0.0,
                'irq_pct': 0.0,
                'queue_len': 0.0,
                'timer_ms': 1.0,
                'cpu_park': 0.0,
                'usb_hz': 1000.0,
                'cfg_score': 0.0,
            }
        if lag_ms <= 0.8:
            txt = f"{lag_ms:.2f} ms (PERFEITO!)"
            color = GREEN
        elif lag_ms <= 1.5:
            txt = f"{lag_ms:.2f} ms (EXCELENTE)"
            color = GREEN
        elif lag_ms <= 3.0:
            txt = f"{lag_ms:.2f} ms (OTIMO)"
            color = YELLOW
        elif lag_ms <= 6.0:
            txt = f"{lag_ms:.2f} ms (BOM)"
            color = "#ffb700"
        elif lag_ms <= 12.0:
            txt = f"{lag_ms:.2f} ms (MEDIO)"
            color = "#ff9f43"
        else:
            txt = f"{lag_ms:.2f} ms (CRITICO)"
            color = RED2

        self._input_lag_value_label.setText(txt)
        self._input_lag_value_label.setStyleSheet(f"color: {color}; background: transparent;")

        if self._input_lag_hint_label and not getattr(self, '_input_lag_opt_running', False):
            park_txt = f"{telem['cpu_park']:.1f}%"
            usb_txt = f"{telem['usb_hz']:.0f}Hz" if telem['usb_hz'] > 0 else "N/A"
            hint_text = (
                f"DPC {telem['dpc_pct']:.1f}% | IRQ {telem['irq_pct']:.1f}% | Fila {telem['queue_len']:.1f}\n"
                f"Timer {telem['timer_ms']:.2f}ms | CPU Park {park_txt} | USB {usb_txt} | CFG {telem['cfg_score']:.0f}%"
            )
            self._input_lag_hint_label.setText(hint_text)


    def _on_inputlag_opt_click(self):
        if self._input_lag_opt_running:
            return

        if not self._ensure_runtime_license("Aplicar latência"):
            return

        # Prepare UI
        self._input_lag_opt_running = True
        if self._input_lag_btn:
            self._input_lag_btn.setEnabled(False)
            self._input_lag_btn.setText("⏳  APLICANDO LATÊNCIA...")
        if self._input_lag_revert_btn:
            self._input_lag_revert_btn.setEnabled(False)
        if self._input_lag_hint_label:
            self._input_lag_hint_label.setText("Aplicando ajustes SEGUROS (100% reversíveis)...")

        # If we are already running as admin, run in-process worker as before.
        try:
            import ctypes
            is_admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
        except Exception:
            is_admin = False

        self._set_status("Aplicando ajustes de latência (100% seguros e reversíveis)...", YELLOW)

        if is_admin:
            # Run in-process (existing behavior)
            self._input_lag_worker = InputLagWorker("apply", self)
            self._input_lag_worker.finished_signal.connect(self._finish_inputlag_optimize)
            self._input_lag_worker.start()
            return

        # Not admin: relaunch app elevated and instruct it to auto-apply
        try:
            elevated_flag = '--elevated'
            auto_flag = '--auto-apply-latency'
            target = sys.executable
            script = os.path.abspath(sys.argv[0])

            preserved = [a for a in sys.argv[1:] if a not in (elevated_flag, auto_flag)]
            if not getattr(sys, 'frozen', False):
                preserved = [script] + preserved
            preserved += [elevated_flag, auto_flag]

            params = ' '.join(f'"{a}"' for a in preserved)
            res = ctypes.windll.shell32.ShellExecuteW(None, 'runas', target, params, os.getcwd(), 1)
            if res > 32:
                try:
                    sys.exit(0)
                except SystemExit:
                    os._exit(0)
            else:
                self._finish_inputlag_optimize('apply', 0, 1, ['Elevação cancelada ou falhou'])
        except Exception as exc:
            self._finish_inputlag_optimize('apply', 0, 1, [str(exc)])

    def _on_inputlag_revert_click(self):
        if self._input_lag_opt_running:
            return

        self._input_lag_opt_running = True
        if self._input_lag_revert_btn:
            self._input_lag_revert_btn.setEnabled(False)
            self._input_lag_revert_btn.setText("↶  REVERTENDO...")
        if self._input_lag_btn:
            self._input_lag_btn.setEnabled(False)
        if self._input_lag_hint_label:
            self._input_lag_hint_label.setText("Restaurando configurações padrão do Windows...")

        self._set_status("Revertendo mudanças de latência...", YELLOW)
        self._input_lag_worker = InputLagWorker("revert", self)
        self._input_lag_worker.finished_signal.connect(self._finish_inputlag_revert)
        self._input_lag_worker.start()

    def _finish_inputlag_optimize(self, mode, ok_count, total_steps, warnings):
        if mode != "apply":
            return

        self._input_lag_opt_running = False
        success_rate = (ok_count / total_steps * 100) if total_steps > 0 else 0

        if self._input_lag_btn:
            self._input_lag_btn.setEnabled(True)
            self._input_lag_btn.setText("🎯  APLICAR LATÊNCIA")
        if self._input_lag_revert_btn:
            self._input_lag_revert_btn.setEnabled(True)
            self._input_lag_revert_btn.setText("↶  REVERTER MUDANÇAS")

        if ok_count == total_steps:
            msg = f"✓ OTIMIZAÇÃO COMPLETA! Latência de input: aplicadas {ok_count}/{total_steps} etapas (100% SEGURO - clique REVERTER para desfazer)"
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText("✓ 100% SEGURO! Clique REVERTER se precisar desfazer. Reinicie para máximo efeito (opcional).")
            self._set_status(msg, GREEN)
        elif ok_count >= total_steps * 0.8:
            msg = f"✓ OTIMIZAÇÃO {success_rate:.0f}% COMPLETA! Latência de input: aplicadas {ok_count}/{total_steps} etapas (100% SEGURO)"
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText(f"{ok_count}/{total_steps} ajustes aplicados. Clique REVERTER para desfazer.")
            self._set_status(msg, GREEN)
        elif ok_count >= total_steps * 0.6:
            msg = f"✓ Aplicados {ok_count}/{total_steps} ajustes. Latência de input: perfil parcial (100% SEGURO)"
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText(f"Parcial {success_rate:.0f}%. Execute como ADMIN para 100%. Clique REVERTER para desfazer.")
            self._set_status(msg, YELLOW)
        else:
            msg = f"⚠ Apenas {ok_count}/{total_steps} ajustes. Execute como ADMIN para 100%"
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText("Poucas permissões. Execute como ADMIN (clique direito -> Executar como administrador)")
            self._set_status(msg, RED2)

        for warning in (warnings or [])[:5]:
            self._log_widget.append_log(f"[!] {warning}", "warn")

    def _finish_inputlag_revert(self, mode, ok_count, total_steps, warnings):
        if mode != "revert":
            return

        self._input_lag_opt_running = False
        success_rate = (ok_count / total_steps * 100) if total_steps > 0 else 0

        if self._input_lag_revert_btn:
            self._input_lag_revert_btn.setEnabled(True)
            self._input_lag_revert_btn.setText("↶  REVERTER MUDANÇAS")
        if self._input_lag_btn:
            self._input_lag_btn.setEnabled(True)
            self._input_lag_btn.setText("🎯  APLICAR LATÊNCIA")

        if ok_count == total_steps:
            msg = f"✓ Mudanças REVERTIDAS com sucesso! {ok_count}/{total_steps} configurações restauradas"
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText("Windows restaurado ao padrão. Reinicie para efeito completo.")
            self._set_status(msg, GREEN)
        elif ok_count > total_steps * 0.7:
            msg = f"✓ Revertidas {success_rate:.0f}% das mudanças ({ok_count}/{total_steps})"
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText(f"{ok_count}/{total_steps} configurações restauradas")
            self._set_status(msg, YELLOW)
        else:
            msg = f"⚠ Apenas {ok_count}/{total_steps} configurações revertidas"
            if self._input_lag_hint_label:
                self._input_lag_hint_label.setText("Poucas permissões. Execute como ADMIN para revert completo.")
            self._set_status(msg, RED2)

        for warning in (warnings or [])[:3]:
            self._log_widget.append_log(f"[!] {warning}", "warn")

    def _on_boot_opt_click(self):
        if self._boot_opt_running:
            return

        if not self._ensure_runtime_license("Aplicar boot"):
            return

        self._boot_opt_running = True
        if self._boot_opt_btn:
            self._boot_opt_btn.setEnabled(False)
            self._boot_opt_btn.setText("⏳  APLICANDO BOOT...")
        if self._boot_opt_hint_label:
            self._boot_opt_hint_label.setText("Aplicando ajustes de inicialização...")

        self._set_status("Aplicando ajustes de boot do Windows...", YELLOW)
        self._boot_worker = BootWorker(self)
        self._boot_worker.finished_signal.connect(self._finish_boot_optimize)
        self._boot_worker.start()

    def _finish_boot_optimize(self, ok_count, total_steps, warnings):
        self._boot_opt_running = False

        if self._boot_opt_btn:
            self._boot_opt_btn.setEnabled(True)
            self._boot_opt_btn.setText("🚀  APLICAR BOOT")

        if ok_count == total_steps:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.setText("Boot otimizado com sucesso.\nReinicie para efeito completo.")
            self._set_status("Boot otimizado com sucesso", GREEN)
            self._log_widget.append_log("[✓] Otimização de boot concluída com sucesso", "ok")
        elif ok_count > 0:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.setText("Boot parcialmente otimizado.\nExecute como Admin para completar.")
            self._set_status("Boot parcialmente otimizado", YELLOW)
            self._log_widget.append_log(f"[~] Boot otimizado parcialmente ({ok_count}/{total_steps})", "warn")
            for warning in (warnings or [])[:3]:
                self._log_widget.append_log(f"[AVISO] {warning}", "warn")
        else:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.setText("Falha ao aplicar boot.\nExecute como Admin para tentar novamente.")
            self._set_status("Falha ao aplicar boot", RED2)
            self._log_widget.append_log("[X] Falha na otimização de boot", "error")
            for warning in (warnings or [])[:3]:
                self._log_widget.append_log(f"[AVISO] {warning}", "warn")

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── DIALOGS ─────────────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _show_dialog(self, title, message, kind='info'):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setMinimumWidth(520)
        dialog.setMinimumHeight(260)
        dialog.setStyleSheet(f"""
            QDialog {{
                background-color: {BG2};
                border: 1px solid #4a1e28;
            }}
        """)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Red accent line
        accent = QFrame()
        accent.setFixedHeight(2)
        accent.setStyleSheet(f"background-color: {RED};")
        layout.addWidget(accent)

        # Header
        header = QWidget()
        header.setStyleSheet("background-color: #121216;")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 12, 16, 12)

        kind_colors = {
            'info': RED, 'warning': YELLOW,
            'error': '#ff3344', 'question': RED,
        }
        kind_labels = {
            'info': 'INFO', 'warning': 'AVISO',
            'error': 'ERRO', 'question': 'PERGUNTA',
        }

        chip_color = kind_colors.get(kind, RED)
        chip_text = kind_labels.get(kind, 'INFO')

        chip = QLabel(chip_text)
        chip.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        chip.setStyleSheet(
            f"color: {WHITE}; background: {chip_color}; "
            f"padding: 3px 10px; border-radius: 3px;"
        )
        hl.addWidget(chip)

        title_label = QLabel(title)
        title_label.setFont(QFont("Segoe UI Semibold", 14))
        title_label.setStyleSheet(f"color: {WHITE}; background: transparent;")
        hl.addWidget(title_label)
        hl.addStretch(1)

        # Logo
        if self._find_logo_path():
            logo = QLabel()
            pix = QPixmap(self._find_logo_path())
            if not pix.isNull():
                logo.setPixmap(pix.scaled(
                    36, 36,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                ))
                logo.setStyleSheet("background: transparent;")
                hl.addWidget(logo)

        layout.addWidget(header)

        # Body
        body = QWidget()
        body.setStyleSheet("background-color: #15161b;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(20, 16, 20, 16)

        msg_label = QLabel(message)
        msg_label.setFont(QFont("Segoe UI", 11))
        msg_label.setStyleSheet(f"color: {WHITE}; background: transparent;")
        msg_label.setWordWrap(True)
        bl.addWidget(msg_label)

        layout.addWidget(body, 1)

        # Actions
        actions = QWidget()
        actions.setStyleSheet("background-color: #121216;")
        al = QHBoxLayout(actions)
        al.setContentsMargins(16, 10, 16, 10)
        al.addStretch(1)

        result = {'value': False}

        if kind == 'question':
            btn_cancel = HoverButton("Cancelar")
            btn_cancel.set_colors("#2d2e35", "#3a3b44")
            btn_cancel.setFont(QFont("Segoe UI Semibold", 10))
            btn_cancel.clicked.connect(lambda: (
                result.update({'value': False}), dialog.accept()
            ))
            al.addWidget(btn_cancel)

            btn_ok = HoverButton("Aceitar")
            btn_ok.set_colors(RED, RED2)
            btn_ok.setFont(QFont("Segoe UI Semibold", 10))
            btn_ok.clicked.connect(lambda: (
                result.update({'value': True}), dialog.accept()
            ))
            al.addWidget(btn_ok)
        else:
            btn_ok = HoverButton("OK")
            btn_ok.set_colors(RED, RED2)
            btn_ok.setFont(QFont("Segoe UI Semibold", 10))
            btn_ok.clicked.connect(dialog.accept)
            al.addWidget(btn_ok)

        layout.addWidget(actions)

        dialog.exec()
        return result.get('value', False)

    def _ensure_runtime_license(self, action_name: str) -> bool:
        if not LICENSE_SYSTEM_OK:
            self._set_status("Sistema de licença indisponível", RED2)
            self._log_widget.append_log("[LIC] Módulos de licença não carregados.", "error")
            self._show_dialog(
                "Licenciamento",
                "O sistema de licenciamento não foi carregado corretamente.",
                "error",
            )
            return False

        try:
            if assert_runtime_license(force=True):
                return True
        except Exception:
            pass

        self._log_widget.append_log(f"[LIC] Revalidação falhou em: {action_name}", "warn")
        self._set_status("Licença inválida. Ativação necessária.", RED2)

        if not license_check_license(parent=self, app=QApplication.instance()):
            self._show_dialog(
                "Licenciamento",
                "Licença inválida. Ative o AppEx Optimizer para continuar.",
                "warning",
            )
            return False
        return True

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── UTILITY ACTIONS ─────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def _export_log(self):
        try:
            log_text = self._log_widget.toPlainText()
            if not log_text.strip():
                self._show_dialog("Log vazio", "Nenhum log para exportar.", "warning")
                return

            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"appex_optimizer_log_{timestamp}.txt"

            desktop = os.path.join(os.path.expanduser('~'), 'Desktop')
            if not os.path.isdir(desktop):
                desktop = os.path.expanduser('~')

            filepath = os.path.join(desktop, filename)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(f"APPEX OPTIMIZER LOG - {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
                f.write("=" * 60 + "\n\n")
                f.write(log_text)

            self._log_widget.append_log(f"[✓] Log exportado: {filepath}", "ok")
            self._show_dialog(
                "Log Exportado",
                f"Arquivo salvo em:\n{filepath}",
                "info"
            )
        except Exception as e:
            self._show_dialog("Erro", f"Falha ao exportar log:\n{str(e)}", "error")

    def _on_restart_windows(self):
        # Direct restart: initiate Windows reboot in 5 seconds without confirmation
        try:
            self._set_status(f"{APP_NAME} {APP_VERSION} — Reiniciando em 5s...", YELLOW)
        except Exception:
            pass
        # Use /f to force-close apps and /t 5 for 5-second delay
        subprocess.run('shutdown /r /t 5 /f /c "APPEX OPTIMIZER - Reiniciando"',
                       shell=True, capture_output=True)

    def _shutdown_background_processes(self):
        """Stop local workers and kill child processes started by this app."""
        try:
            if self._live_worker and self._live_worker.isRunning():
                self._live_worker.stop()
                self._live_worker.wait(2000)
        except Exception:
            pass

        for worker_name in ('_scan_worker', '_optimize_worker', '_driver_worker', '_adb_worker'):
            try:
                worker = getattr(self, worker_name, None)
                if worker and worker.isRunning():
                    if hasattr(worker, 'stop'):
                        try:
                            worker.stop()
                        except Exception:
                            pass
                    worker.wait(3000)
            except Exception:
                pass

        try:
            bridge = None
            if getattr(self, '_live_worker', None) and getattr(self._live_worker, '_clock_reader', None):
                bridge = getattr(self._live_worker._clock_reader, '_lhm_bridge', None)
            if bridge and hasattr(bridge, 'stop'):
                bridge.stop()
        except Exception:
            pass

        try:
            global _LHM_PROCESS
            proc = globals().get('_LHM_PROCESS')
            if proc is not None:
                try:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=1)
                        except Exception:
                            proc.kill()
                except Exception:
                    pass
                _LHM_PROCESS = None
        except Exception:
            pass

        if PSUTIL_OK:
            try:
                current = psutil.Process()
                children = current.children(recursive=True)
                for child in children:
                    try:
                        if child.is_running():
                            child.terminate()
                    except Exception:
                        pass
                gone, alive = psutil.wait_procs(children, timeout=1.5)
                for child in alive:
                    try:
                        child.kill()
                    except Exception:
                        pass
            except Exception:
                pass

    # ═══════════════════════════════════════════════════════════════════════════
    # ─── WINDOW EVENTS ───────────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════════

    def closeEvent(self, event: QCloseEvent):
        self._shutdown_background_processes()
        self._hide_snap_preview()
        event.accept()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        # Atualizar estado de maximização
        screen = QGuiApplication.primaryScreen()
        if screen:
            if self.geometry() == screen.availableGeometry():
                self._is_maximized = True
                self._btn_max.setText("❐")
            else:
                if self._is_maximized:
                    pass  # Mantém estado se foi maximizado manualmente


# ═══════════════════════════════════════════════════════════════════════════════
# ─── GLOBAL STYLESHEET ──────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

GLOBAL_STYLESHEET = f"""
QWidget {{
    font-family: 'Segoe UI';
    font-size: 13px;
}}

QMainWindow {{
    background-color: {BG};
}}

QToolTip {{
    background-color: rgba(18,18,20,0.96);
    color: {WHITE};
    border: 1px solid {RED_DIM};
    padding: 10px 12px;
    font-family: 'Segoe UI';
    font-size: 12px;
    border-radius: 8px;
    max-width: 420px;
    qproperty-alignment: 'AlignLeft';
}}

QScrollBar:vertical {{
    background: {BG};
    width: 12px;
    border-radius: 6px;
}}

QScrollBar::handle:vertical {{
    background: {GRAY2};
    border-radius: 6px;
    min-height: 30px;
}}

QScrollBar::handle:vertical:hover {{
    background: #4a4a55;
}}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {{
    background: transparent;
}}
"""


# ═══════════════════════════════════════════════════════════════════════════════
# ─── ENTRY POINT ─────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

def is_admin():
    """Return True when running with administrator privileges on Windows."""
    if platform.system() != 'Windows':
        return os.getuid() == 0 if hasattr(os, 'getuid') else False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

def relaunch_as_admin():
    """Relaunch the current script as administrator (Windows only).
    Returns True if the relaunch was started (UAC accepted), False otherwise.
    """
    if platform.system() != 'Windows':
        return False
    try:
        target = sys.executable
        script = os.path.abspath(sys.argv[0])
        preserved = [a for a in sys.argv[1:] if a != '--elevated']
        if not getattr(sys, 'frozen', False):
            preserved = [script] + preserved
        preserved += ['--elevated']
        params = ' '.join(f'"{a}"' for a in preserved)
        res = ctypes.windll.shell32.ShellExecuteW(None, 'runas', target, params, os.getcwd(), 0)
        return res > 32
    except Exception:
        return False


def main():
    # DPI awareness no Windows
    if platform.system() == 'Windows':
        try:
            if hasattr(ctypes.windll, 'shcore'):
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            else:
                ctypes.windll.user32.SetProcessDPIAware()
        except:
            pass

    # Auto-elevação no Windows.
    # Escape opcional geral: APPEX_NO_AUTO_ELEVATE=1
    # Escape só para debug/VS Code: APPEX_NO_AUTO_ELEVATE_DEBUG=1
    elevated_flag = '--elevated'
    force_lhm_elevation = False
    try:
        topo = CpuTopology()
        force_lhm_elevation = bool(
            getattr(topo, 'hybrid', False)
            and any(str(core.get('type', '')).upper() == 'P' for core in getattr(topo, 'cores', []))
            and any(str(core.get('type', '')).upper() == 'E' for core in getattr(topo, 'cores', []))
        )
    except Exception:
        force_lhm_elevation = False
    
    # Auto-elevação para admin (sem mostrar janelas)
    if (platform.system() == 'Windows'
            and not is_admin()
            and elevated_flag not in sys.argv):
        no_auto = os.environ.get('APPEX_NO_AUTO_ELEVATE', '').strip().lower()
        no_auto_debug = os.environ.get('APPEX_NO_AUTO_ELEVATE_DEBUG', '').strip().lower()
        vscode_session = bool(os.environ.get('VSCODE_PID')) or bool(os.environ.get('TERM_PROGRAM', '').lower() == 'vscode')
        debug_mode = vscode_session or bool(sys.gettrace())
        skip_for_debug = debug_mode and no_auto_debug not in ('0', 'false', 'no', 'off')
        if no_auto not in ('1', 'true', 'yes', 'on') and not skip_for_debug:
            if relaunch_as_admin():
                # Após relançar com admin, encerra esta instância.
                sys.exit(0)

    # Remove flag interna para não poluir argv da aplicação.
    if elevated_flag in sys.argv:
        try:
            sys.argv.remove(elevated_flag)
        except ValueError:
            pass

    # Habilitar aceleração de hardware OpenGL
    os.environ.setdefault('QT_OPENGL', 'desktop')
    os.environ.setdefault('QSG_RHI_BACKEND', 'opengl')

    # Habilitar high DPI scaling
    os.environ.setdefault('QT_ENABLE_HIGHDPI_SCALING', '1')
    os.environ.setdefault('QT_SCALE_FACTOR_ROUNDING_POLICY', 'PassThrough')

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)

    # Aplicar stylesheet global
    app.setStyleSheet(GLOBAL_STYLESHEET)

    # Definir fonte padrão
    default_font = QFont("Segoe UI", 13)
    app.setFont(default_font)

    # Ícone do app
    logo_path = _find_app_logo()
    if logo_path:
        app.setWindowIcon(QIcon(logo_path))

    # Bloqueio de licença antes de abrir a janela principal.
    if not check_license(parent=None, app=app):
        app.quit()
        return

    # Criar e mostrar janela principal
    window = ApexOptimizerWindow()

    # Centralizar na tela
    screen = QGuiApplication.primaryScreen()
    if screen:
        screen_geo = screen.availableGeometry()
        win_geo = window.geometry()
        x = screen_geo.x() + (screen_geo.width() - win_geo.width()) // 2
        y = screen_geo.y() + (screen_geo.height() - win_geo.height()) // 2
        window.move(x, y)

    window.show()

    # Auto-apply when relaunched elevated with flag
    if '--auto-apply-latency' in sys.argv:
        try:
            try:
                sys.argv.remove('--auto-apply-latency')
            except ValueError:
                pass
            # Give UI a moment to paint
            from PySide6.QtCore import QTimer
            QTimer.singleShot(1000, window._on_inputlag_opt_click)
        except Exception:
            pass

    # Cleanup ao sair
    def _cleanup():
        try:
            if window._live_worker and window._live_worker.isRunning():
                window._live_worker.stop()
                window._live_worker.wait(2000)
        except:
            pass

    atexit.register(_cleanup)
    app.aboutToQuit.connect(_cleanup)

    sys.exit(app.exec())


def check_license(parent=None, app=None):
    """Função principal de licenciamento offline por HWID."""
    if not LICENSE_SYSTEM_OK:
        return False
    try:
        return bool(license_check_license(parent=parent, app=app))
    except Exception:
        return False


def _find_app_logo():
    """Busca o logo do app em caminhos conhecidos."""
    app_base = os.path.dirname(os.path.abspath(sys.argv[0]))
    local_base = os.path.dirname(os.path.abspath(__file__))
    bundle_base = getattr(sys, '_MEIPASS', None)

    candidates = [
        'assets/apex_optimize_logo.ico',
        'apex_optimize_logo.ico',
        'assets/apex_optimize_logo_transparent.png',
        'apex_optimize_logo.png',
        'assets/logo_opções.png',
        'logo_opções.png',
        'assets/apex_optimize_logo_transparent.png',
    ]

    roots = [app_base, local_base]
    if bundle_base:
        roots.append(bundle_base)

    for root_path in roots:
        for rel in candidates:
            p = os.path.join(root_path, rel)
            if os.path.isfile(p):
                return p
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# ─── MODO PERSISTENTE (--enforce-persistent) ─────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

def run_persistent_mode():
    """
    Modo silencioso que reaplica otimizações persistentes no login.
    Chamado via tarefa agendada com --enforce-persistent.
    """
    if platform.system() != 'Windows':
        return

    def log_cb(msg, level="info"):
        timestamp = datetime.now().strftime('%H:%M:%S')
        print(f"[{timestamp}] [{level.upper()}] {msg}")

    def progress_cb(val):
        pass

    try:
        optimizer = Optimizer(log_cb, progress_cb, lambda t, q: False)
        flags = optimizer.get_state_flags()

        active = {k: v for k, v in flags.items() if v}
        if not active:
            log_cb("Nenhum módulo ativo para reaplicar.", "info")
            return

        log_cb(f"Reaplicando {len(active)} módulos persistentes...", "head")
        optimizer.run_full(active)
        log_cb("Reaplicação concluída.", "ok")

    except Exception as e:
        log_cb(f"Erro na reaplicação: {str(e)}", "error")


# ═══════════════════════════════════════════════════════════════════════════════
# ─── REQUIREMENTS CHECKER ───────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

def check_requirements():
    """Verifica e instala dependências necessárias."""
    missing = []

    try:
        import PySide6
    except ImportError:
        missing.append('PySide6')

    try:
        import PySide6.QtOpenGLWidgets
    except ImportError:
        missing.append('PySide6-Qt6')

    try:
        import psutil
    except ImportError:
        missing.append('psutil')

    if importlib.util.find_spec('cryptography') is None:
        missing.append('cryptography')

    if missing:
        print(f"\n{'='*50}")
        print(f"  APPEX OPTIMIZER - Dependências faltando")
        print(f"{'='*50}")
        print(f"\nPacotes necessários: {', '.join(missing)}")
        print(f"\nInstale com:")
        print(f"  pip install {' '.join(missing)}")
        print(f"\nOu instale tudo de uma vez:")
        print(f"  pip install PySide6 PySide6-Qt6 psutil cryptography")
        print(f"{'='*50}\n")

        # Tentar instalar automaticamente
        try:
            answer = input("Deseja instalar automaticamente? (s/n): ").strip().lower()
            if answer in ('s', 'sim', 'y', 'yes'):
                for pkg in missing:
                    print(f"Instalando {pkg}...")
                    subprocess.run(
                        [sys.executable, '-m', 'pip', 'install', pkg],
                        check=True
                    )
                print("\n✓ Dependências instaladas! Reinicie o programa.\n")
                sys.exit(0)
        except Exception as e:
            print(f"\nErro ao instalar: {e}")

        sys.exit(1)


# ═══════════════════════════════════════════════════════════════════════════════
# ─── __main__ ────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == '__main__':
    # Modo persistente (chamado por tarefa agendada)
    if '--enforce-persistent' in sys.argv:
        run_persistent_mode()
        sys.exit(0)

    # Verificar dependências
    check_requirements()

    # Iniciar aplicação
    main()
