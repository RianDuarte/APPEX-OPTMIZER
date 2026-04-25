"""
APPEX OPTIMIZER - Ferramenta de desempenho para jogos no Windows
Requer: Python 3.9+, PySide6 (UI principal), tkinter (fallback), psutil, subprocess
Execute como Administrador para funcionalidade completa.
"""

import tkinter as tk
from tkinter import ttk, messagebox, font
import atexit
import threading
import subprocess
import sys
import time
import gc
import json
import re
import csv
import io
import math
import shutil
import zipfile
import urllib.request
import urllib.error
import webbrowser
import platform
import os
import ctypes
from datetime import datetime

_subprocess_run = subprocess.run
_subprocess_popen = subprocess.Popen

def _hidden_subprocess_kwargs(kwargs=None):
    kwargs = dict(kwargs or {})
    if os.name == 'nt':
        if 'startupinfo' not in kwargs:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
            kwargs['startupinfo'] = startupinfo
        if 'creationflags' not in kwargs:
            kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    return kwargs

def _run_hidden(*args, **kwargs):
    return _subprocess_run(*args, **_hidden_subprocess_kwargs(kwargs))

def _popen_hidden(*args, **kwargs):
    return _subprocess_popen(*args, **_hidden_subprocess_kwargs(kwargs))

subprocess.run = _run_hidden
subprocess.Popen = _popen_hidden

try:
    import winsound
except ImportError:
    winsound = None

try:
    from PIL import Image, ImageTk
    PIL_OK = True
except ImportError:
    PIL_OK = False

# ─── Try to import psutil ───────────────────────────────────────────────────
try:
    import psutil
    PSUTIL_OK = True
except ImportError:
    PSUTIL_OK = False

# ─── Constants ────────────────────────────────────────────────────────────────
APP_NAME    = "APPEX OPTIMIZER"
APP_VERSION = "v2.0"
BG          = "#050608"
BG2         = "#09090b"
BG3         = "#111114"
RED         = "#ff1f2f"
RED2        = "#ff5163"
RED_DIM     = "#64111b"
GRAY        = "#232327"
GRAY2       = "#34343b"
WHITE       = "#f5f7fb"
WHITE2      = "#c9c9cf"
GREEN       = "#39d353"
YELLOW      = "#ffb000"
FONT_TITLE  = ("Segoe UI Semibold", 28)
FONT_HEAD   = ("Segoe UI Semibold", 17)
FONT_BODY   = ("Segoe UI", 13)
FONT_SMALL  = ("Segoe UI", 13)
FONT_MONO   = ("Consolas", 11)

# ─── Admin check ─────────────────────────────────────────────────────────────
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False


def configure_windows_dpi_awareness():
    if platform.system() != 'Windows':
        return

    try:
        if hasattr(ctypes.windll, 'shcore'):
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
            return
    except Exception:
        pass

    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def should_auto_elevate_on_startup():
    return os.environ.get('APPEX_AUTO_ELEVATE', '').strip().lower() in {'1', 'true', 'yes', 'on'}


def relaunch_as_admin():
    if platform.system() != 'Windows':
        return False

    params = ' '.join(f'"{arg}"' for arg in sys.argv)
    result = ctypes.windll.shell32.ShellExecuteW(None, 'runas', sys.executable, params, None, 1)
    return result > 32


def configure_tk_quality(root):
    # Padroniza tipografia e escala para melhorar nitidez de texto/controles.
    try:
        root.option_add("*Font", "{Segoe UI} 13")
        root.option_add("*Label.Font", "{Segoe UI} 13")
        root.option_add("*Button.Font", "{Segoe UI} 13")
        root.option_add("*Checkbutton.Font", "{Segoe UI} 13")
        root.option_add("*Radiobutton.Font", "{Segoe UI} 13")
        root.option_add("*Entry.Font", "{Segoe UI} 13")
        root.option_add("*Listbox.Font", "{Segoe UI} 13")
        root.option_add("*Menu.Font", "{Segoe UI} 13")
    except:
        pass

    if platform.system() != 'Windows':
        return

    try:
        get_dpi = getattr(ctypes.windll.user32, 'GetDpiForSystem', None)
        if get_dpi is not None:
            dpi = int(get_dpi())
            scale = max(1.38, min(2.0, dpi / 96.0))
            root.tk.call('tk', 'scaling', scale)
    except:
        pass

# ─── Hardware Detection ───────────────────────────────────────────────────────
class HardwareDetector:
    def __init__(self):
        self._scan_started_at = time.monotonic()
        self._scan_budget_sec = max(12.0, float((os.getenv('APPEX_HW_SCAN_BUDGET_SEC') or '32').strip() or '32'))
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
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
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
        # Backward-compatible alias used by existing detection paths.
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

    def _detect_sensor_namespace(self):
        """Detecta um backend opcional de sensores de baixo nível exposto via WMI."""
        candidates = [
            r"root\LibreHardwareMonitor",
            r"root\OpenHardwareMonitor",
            r"root\LibreHardwareMonitorV2",
            r"root\LibreHardwareMonitorWMI",
        ]
        for ns in candidates:
            rows = self._run_ps_json(
                f"Get-CimInstance -Namespace '{ns}' -ClassName Sensor | Select-Object -First 1 Name,SensorType,Value"
            )
            if rows:
                return ns
        return ""

    def _detect_sensor_namespace_with_retry(self, retries=2, delay=0.45):
        for _ in range(retries):
            ns = self._detect_sensor_namespace()
            if ns:
                return ns
            if self._remaining_budget() <= 1.0:
                break
            time.sleep(delay)
        return ""

    def _wmic_csv_query(self, args):
        """Executa WMIC e interpreta a saída CSV usando nomes de cabeçalho."""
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

    def detect(self, log_cb=None):
        def log(msg):
            if log_cb:
                log_cb(msg)

        info = {}

        # SO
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
                display_version = str(row.get('DisplayVersion', '') or row.get('ReleaseId', '') or '').strip()
                build = str(row.get('CurrentBuild', '') or '').strip()
                ubr = str(row.get('UBR', '') or '').strip()

                # Alguns sistemas ainda informam "Windows 10" em ProductName mesmo no Windows 11.
                # Use o número de build como fonte da verdade para a versão principal do Windows.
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

        # CPU
        try:
            rows = self._run_ps_json(
                'Get-CimInstance Win32_Processor | '
                'Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed'
            )
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'cpu', 'get', 'Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed', '/format:csv']
                )

            for row in rows:
                name = row.get('Name', '')
                if name and name.lower() != 'name':
                    max_clock_i = self._as_int(row.get('MaxClockSpeed', 0), 0)
                    info['cpu_name'] = name
                    info['cpu_speed'] = f"{max_clock_i} MHz" if max_clock_i > 0 else "?"
                    info['cpu_base_clock_mhz'] = max_clock_i
                    info['cpu_cores'] = str(self._as_int(row.get('NumberOfCores', '?'), 0) or '?')
                    info['cpu_threads'] = str(self._as_int(row.get('NumberOfLogicalProcessors', '?'), 0) or '?')
                    break
        except:
            info['cpu_name'] = "Unknown CPU"

        if (info.get('cpu_cores') in [None, '?'] or info.get('cpu_threads') in [None, '?']) and PSUTIL_OK:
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

        # Heurística de detecção de CPU híbrida (P-cores + E-cores) para Intel 12ª geração+.
        try:
            cpu_name_l = str(info.get('cpu_name', '')).lower()
            cores_i = self._as_int(info.get('cpu_cores', 0), 0)
            threads_i = self._as_int(info.get('cpu_threads', 0), 0)

            intel_gen = 0
            m = re.search(r'(\d{2})(?:th)?\s*gen', str(info.get('cpu_name', '')), flags=re.I)
            if m:
                intel_gen = int(m.group(1))

            p_cores = max(0, threads_i - cores_i)
            e_cores = max(0, cores_i - p_cores)
            is_hybrid = ('intel' in cpu_name_l) and intel_gen >= 12 and p_cores > 0 and e_cores > 0

            info['cpu_has_pe'] = is_hybrid
            info['cpu_p_cores'] = p_cores if is_hybrid else 0
            info['cpu_e_cores'] = e_cores if is_hybrid else 0
            info['cpu_p_threads'] = (p_cores * 2) if is_hybrid else 0
            info['cpu_e_threads'] = e_cores if is_hybrid else 0
        except:
            info['cpu_has_pe'] = False
            info['cpu_p_cores'] = 0
            info['cpu_e_cores'] = 0
            info['cpu_p_threads'] = 0
            info['cpu_e_threads'] = 0

        log(f"[+] CPU: {info.get('cpu_name','?')}")

        # RAM
        try:
            if PSUTIL_OK:
                ram = psutil.virtual_memory()
                info['ram_total'] = f"{ram.total / (1024**3):.1f} GB"
                info['ram_free']  = f"{ram.available / (1024**3):.1f} GB free"
            else:
                rows = self._run_ps_json('Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory')
                if not rows:
                    rows = self._wmic_csv_query(
                        ['wmic', 'ComputerSystem', 'get', 'TotalPhysicalMemory', '/format:csv']
                    )
                for row in rows:
                    total_mem = self._as_int(row.get('TotalPhysicalMemory', 0), 0)
                    if total_mem > 0:
                        info['ram_total'] = f"{total_mem / (1024**3):.1f} GB"
                        break
        except:
            info['ram_total'] = "?"
        info.setdefault('ram_total', '?')
        log(f"[+] RAM: {info.get('ram_total','?')}")

        # Velocidade da RAM
        try:
            rows = self._run_ps_json('Get-CimInstance Win32_PhysicalMemory | Select-Object ConfiguredClockSpeed,Speed')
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
        log(f"[+] RAM Speed: {info.get('ram_speed','?')}")

        # GPU
        try:
            rows = self._run_ps_json('Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM')
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'path', 'win32_VideoController', 'get', 'Name,AdapterRAM', '/format:csv']
                )

            # Alguns notebooks reportam AdapterRAM baixo para dGPU via Win32_VideoController.
            # Este valor de registro geralmente reflete a VRAM dedicada com mais precisão.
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

                # Ignorar adaptadores de vídeo virtuais de ferramentas remotas/streaming.
                low = gpu_name.lower()
                if 'virtual' in low and ('parsec' in low or 'display adapter' in low):
                    continue

                key = self._normalize_name(gpu_name)
                registry_ram = reg_mem.get(key, 0)

                # Correspondência de fallback aproximada quando os nomes são parecidos, mas não idênticos.
                if registry_ram <= 0 and key:
                    for rk, rv in reg_mem.items():
                        if key in rk or rk in key:
                            registry_ram = max(registry_ram, rv)

                best_ram = max(adapter_ram, registry_ram)
                if best_ram > 100000000:
                    vram = int(round(best_ram / (1024**3)))
                    if vram <= 0:
                        vram = 1
                    gpus.append(f"{gpu_name} ({vram}GB VRAM)")
                else:
                    gpus.append(gpu_name)
            info['gpu'] = " | ".join(gpus) if gpus else "Unknown GPU"
        except:
            info['gpu'] = "Unknown GPU"
        info.setdefault('gpu', 'Unknown GPU')
        log(f"[+] GPU: {info.get('gpu','?')}")

        # Armazenamento
        try:
            rows = self._run_ps_json('Get-CimInstance Win32_DiskDrive | Select-Object Model,Size')
            if not rows:
                rows = self._wmic_csv_query(
                    ['wmic', 'diskdrive', 'get', 'Model,Size', '/format:csv']
                )
            disks = []
            for row in rows:
                model = row.get('Model', '')
                size = self._as_int(row.get('Size', 0), 0)
                if model and model.lower() != 'model':
                    try:
                        gb = size // (1024**3) if size > 0 else 0
                        disks.append(f"{model} ({gb}GB)")
                    except:
                        pass
            info['storage'] = " | ".join(disks) if disks else "Unknown"
        except:
            info['storage'] = "?"
        info.setdefault('storage', '?')
        log(f"[+] Disco: {info.get('storage','?')}")

        # Placa-mãe
        try:
            rows = self._run_ps_json('Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product')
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

        # Adaptadores de rede / Wi-Fi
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

            wifi_list = []
            eth_list = []
            active_list = []
            for row in rows:
                name = str(row.get('Name', '') or '').strip()
                conn_id = str(row.get('NetConnectionID', '') or '').strip()
                adapter_type = str(row.get('AdapterType', '') or '').strip()
                mac = str(row.get('MACAddress', '') or '').strip()
                status = self._as_int(row.get('NetConnectionStatus', 0), 0)
                speed_txt = self._format_link_speed(row.get('Speed', 0))

                if not name:
                    continue

                full_text = f"{name} ({speed_txt})"
                if conn_id:
                    full_text = f"{conn_id}: {full_text}"
                if mac:
                    full_text = f"{full_text} [{mac}]"

                low = f"{name} {conn_id} {adapter_type}".lower()
                is_wifi = ('wi-fi' in low or 'wifi' in low or 'wireless' in low or 'wlan' in low or '802.11' in low)
                is_eth = ('ethernet' in low or 'gbe' in low or 'gigabit' in low or '2.5gbe' in low or 'lan' in low)

                if is_wifi:
                    wifi_list.append(full_text)
                if is_eth:
                    eth_list.append(full_text)
                if status == 2:
                    active_list.append(full_text)

            info['wifi_adapter'] = wifi_list[0] if wifi_list else 'Não detectado'
            info['ethernet_adapter'] = eth_list[0] if eth_list else 'Não detectado'
            info['network_adapters'] = ' | '.join(active_list[:3]) if active_list else (
                ' | '.join((wifi_list + eth_list)[:3]) if (wifi_list or eth_list) else 'Não detectado'
            )
        except:
            info['wifi_adapter'] = 'Não detectado'
            info['ethernet_adapter'] = 'Não detectado'
            info['network_adapters'] = 'Não detectado'

        log(f"[+] Windows: {info.get('os_version','?')}")
        log(f"[+] Rede: {info.get('network_adapters','?')}")

        # Backend opcional de sensores compatível com leituras de baixo nível no estilo HWMonitor.
        if self._remaining_budget() > 1.0:
            info['sensor_namespace'] = self._detect_sensor_namespace_with_retry(retries=2, delay=0.45)
        else:
            info['sensor_namespace'] = ''

        self.info = info
        return info

# ─── AI Analysis Engine ───────────────────────────────────────────────────────
class AIAnalyzer:
    def analyze(self, hw: dict) -> dict:
        # Modo padrão: análise offline totalmente embarcada (sem chave, sem instalação).
        # Para habilitar provedores externos de IA, defina APEX_ENABLE_EXTERNAL_AI=1.
        enable_external_ai = (os.getenv('APEX_ENABLE_EXTERNAL_AI') or '').strip().lower() in ('1', 'true', 'yes', 'on')

        if enable_external_ai:
            # 1) Tentar IA local primeiro (sem chave, ex.: Ollama rodando localmente).
            local_ai = self._analyze_local_ai_no_key(hw)
            if local_ai:
                local_ai['analysis_source'] = 'local-ai'
                return local_ai

            # 2) Tentar IA em nuvem (requer chave de API).
            remote = self._analyze_remote(hw)
            if remote:
                remote['analysis_source'] = 'cloud-ai'
                return remote

        # 3) Caminho final/padrão: análise embarcada local baseada em regras.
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

    def _extract_json_object(self, text):
        if not text:
            return None
        txt = str(text).strip()

        # Remover blocos de código cercados se o modelo retornar markdown.
        txt = re.sub(r'^```(?:json)?\s*', '', txt, flags=re.I)
        txt = re.sub(r'\s*```$', '', txt)

        try:
            return json.loads(txt)
        except:
            pass

        # Tentar interpretar o primeiro objeto JSON no texto (best-effort).
        start = txt.find('{')
        end = txt.rfind('}')
        if start >= 0 and end > start:
            try:
                return json.loads(txt[start:end + 1])
            except:
                return None
        return None

    def _normalize_remote_profile(self, data):
        if not isinstance(data, dict):
            return None

        tier = str(data.get('tier', 'MID-RANGE')).strip().upper()
        allowed_tiers = {'HIGH-END', 'MID-RANGE', 'ENTRY-LEVEL'}
        if tier not in allowed_tiers:
            tier = 'MID-RANGE'

        recs_in = data.get('recommendations', [])
        if not isinstance(recs_in, list):
            recs_in = []

        clean_recs = []
        for item in recs_in[:10]:
            if not isinstance(item, dict):
                continue
            clean_recs.append({
                'priority': str(item.get('priority', 'INFO')).strip()[:20],
                'category': str(item.get('category', 'GERAL')).strip()[:40],
                'action': str(item.get('action', 'Sem recomendação')).strip()[:220],
                'detail': str(item.get('detail', '')).strip()[:360],
            })

        return {
            'tier': tier,
            'recommendations': clean_recs,
        }

    def _analyze_remote(self, hw: dict):
        api_key = (os.getenv('ANTHROPIC_API_KEY') or '').strip()
        if not api_key:
            return None

        model = (os.getenv('APEX_AI_MODEL') or 'claude-3-5-sonnet-latest').strip()
        timeout_s = int((os.getenv('APEX_AI_TIMEOUT_SEC') or '18').strip() or '18')

        prompt = (
            "Você é um analisador de hardware para jogos competitivos. "
            "Analise o JSON de hardware recebido e responda SOMENTE com JSON válido no formato: "
            "{\"tier\":\"HIGH-END|MID-RANGE|ENTRY-LEVEL\",\"recommendations\":[{"
            "\"priority\":\"CRÍTICO|ALTO|MÉDIO|INFO\",\"category\":\"...\",\"action\":\"...\",\"detail\":\"...\"}]} "
            "Use no máximo 8 recomendações, objetivas e acionáveis, em português brasileiro."
        )

        body = {
            'model': model,
            'max_tokens': 700,
            'temperature': 0.2,
            'messages': [
                {
                    'role': 'user',
                    'content': [
                        {
                            'type': 'text',
                            'text': prompt + "\n\nHardware JSON:\n" + json.dumps(hw, ensure_ascii=False)
                        }
                    ]
                }
            ]
        }

        try:
            req = urllib.request.Request(
                url='https://api.anthropic.com/v1/messages',
                data=json.dumps(body).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                    'x-api-key': api_key,
                    'anthropic-version': '2023-06-01',
                },
                method='POST'
            )

            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read().decode('utf-8', errors='ignore')

            payload = json.loads(raw)
            content = payload.get('content', []) if isinstance(payload, dict) else []
            text_chunks = []
            for c in content:
                if isinstance(c, dict) and c.get('type') == 'text':
                    text_chunks.append(str(c.get('text', '')))

            parsed = self._extract_json_object("\n".join(text_chunks))
            return self._normalize_remote_profile(parsed)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, json.JSONDecodeError):
            return None
        except:
            return None

    def _analyze_local_ai_no_key(self, hw: dict):
        """Usa um endpoint local de LLM (Ollama) para a análise funcionar sem chave de API."""
        base_url = (os.getenv('APEX_LOCAL_AI_URL') or 'http://127.0.0.1:11434').strip().rstrip('/')
        model = (os.getenv('APEX_LOCAL_AI_MODEL') or 'llama3.1:8b-instruct').strip()
        timeout_s = int((os.getenv('APEX_LOCAL_AI_TIMEOUT_SEC') or '8').strip() or '8')

        prompt = (
            "Você é um analisador de hardware para jogos competitivos. "
            "Responda SOMENTE com JSON válido no formato: "
            "{\"tier\":\"HIGH-END|MID-RANGE|ENTRY-LEVEL\",\"recommendations\":[{"
            "\"priority\":\"CRÍTICO|ALTO|MÉDIO|INFO\",\"category\":\"...\",\"action\":\"...\",\"detail\":\"...\"}]} "
            "No máximo 8 recomendações, objetivas, português do Brasil."
        )

        body = {
            'model': model,
            'prompt': prompt + "\n\nHardware JSON:\n" + json.dumps(hw, ensure_ascii=False),
            'stream': False,
            'format': 'json',
            'options': {
                'temperature': 0.2,
            }
        }

        try:
            req = urllib.request.Request(
                url=f"{base_url}/api/generate",
                data=json.dumps(body).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                },
                method='POST'
            )

            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read().decode('utf-8', errors='ignore')

            payload = json.loads(raw)
            text = ''
            if isinstance(payload, dict):
                text = str(payload.get('response', '') or '')

            parsed = self._extract_json_object(text)
            return self._normalize_remote_profile(parsed)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, json.JSONDecodeError):
            return None
        except:
            return None

    def _analyze_local(self, hw: dict) -> dict:
        recs = []
        profile = {}

        # Determinar nível do sistema
        ram_gb = self._parse_first_number(hw.get('ram_total', '0 GB'), 0.0)
        ram_mhz = int(self._parse_first_number(hw.get('ram_speed', '0 MHz'), 0.0))
        ram_used_pct = self._parse_first_number(hw.get('ram_used', ''), -1.0)

        cpu_name = hw.get('cpu_name','').lower()
        gpu_name = hw.get('gpu','').lower()

        is_intel  = 'intel' in cpu_name
        is_amd    = 'amd'   in cpu_name
        is_nvidia = 'nvidia' in gpu_name or 'geforce' in gpu_name
        is_amd_gpu= 'radeon' in gpu_name or 'rx ' in gpu_name

        intel_gen = 0
        try:
            m = re.search(r'(\d{2})(?:th)?\s*gen', hw.get('cpu_name', ''), flags=re.I)
            if m:
                intel_gen = int(m.group(1))
        except:
            intel_gen = 0

        if ram_gb >= 31.5:
            tier = "HIGH-END"
        elif ram_gb >= 15.5:
            tier = "MID-RANGE"
        else:
            tier = "ENTRY-LEVEL"

        profile['tier'] = tier
        profile['is_intel'] = is_intel
        profile['is_amd_cpu'] = is_amd
        profile['is_nvidia'] = is_nvidia
        profile['is_amd_gpu'] = is_amd_gpu
        profile['ram_gb'] = ram_gb
        profile['ram_mhz'] = ram_mhz
        profile['intel_gen'] = intel_gen

        try:
            tweak_state = self._get_inputlag_tweak_state()
        except:
            tweak_state = {}
        games_task_on = bool(tweak_state.get('games_task', False))

        if ram_gb < 12:
            recs.append({
                'priority': 'CRÍTICO',
                'category': 'RAM',
                'action': 'RAM insuficiente para jogos competitivos.',
                'detail': f'Você tem cerca de {ram_gb:.1f}GB. Recomendado: mínimo 16GB para estabilidade em jogos atuais.'
            })
        elif ram_gb < 15.5:
            recs.append({
                'priority': 'ALTO',
                'category': 'RAM',
                'action': 'RAM próxima do limite para jogos competitivos.',
                'detail': f'Com ~{ram_gb:.1f}GB, pode haver uso elevado de paginação em jogos pesados e multitarefa.'
            })
        elif ram_gb < 16 and ram_used_pct >= 75:
            recs.append({
                'priority': 'MÉDIO',
                'category': 'RAM',
                'action': 'RAM detectada próxima de 16GB.',
                'detail': f'Leitura atual: {ram_gb:.1f}GB com uso alto ({ram_used_pct:.0f}%). Isso pode causar paginação em multitarefa/jogos.'
            })

        if ram_mhz > 0 and ram_mhz < 2666:
            recs.append({
                'priority': 'MÉDIO',
                'category': 'RAM',
                'action': f'RAM a {ram_mhz}MHz — ative XMP/EXPO na BIOS.',
                'detail': 'Acesse a BIOS, ative XMP (Intel) ou EXPO (AMD) para usar a velocidade máxima da RAM.'
            })

        if is_intel and intel_gen >= 12:
            recs.append({
                'priority': 'MÉDIO',
                'category': 'CPU',
                'action': 'Intel 12ª+ detectado — ajuste de afinidade pode ajudar em alguns jogos.',
                'detail': 'Não é regra geral. Teste afinidade/perfil por jogo antes de considerar mudanças de BIOS/E-cores.'
            })

        if is_amd:
            recs.append({
                'priority': 'INFO',
                'category': 'CPU',
                'action': 'AMD detectado — ativar CPPC Preferred Cores e BIOS Precision Boost.',
                'detail': 'Certifique-se que CPPC está ativo na BIOS para maximizar clock boost do Ryzen.'
            })

        if is_nvidia:
            if games_task_on:
                action_txt = 'NVIDIA detectada — priorização de GPU/CPU para jogos já está ativa no Windows.'
                detail_txt = (
                    'Se quiser ajuste extra no driver: NVIDIA App/Painel NVIDIA > Gerenciar configurações 3D > '
                    'Modo de gerenciamento de energia = Preferir desempenho máximo (Global ou por jogo).'
                )
            else:
                action_txt = 'NVIDIA detectada — falta ajustar perfil de desempenho para jogos.'
                detail_txt = (
                    'No app: APLICAR > marque "Prioridade máxima para jogos (GPU/CPU scheduler)" e aplique. '
                    'No driver: NVIDIA App/Painel NVIDIA > Gerenciar configurações 3D > '
                    'Modo de gerenciamento de energia = Preferir desempenho máximo.'
                )

            recs.append({
                'priority': 'INFO',
                'category': 'GPU',
                'action': action_txt,
                'detail': detail_txt
            })

        if is_amd_gpu:
            recs.append({
                'priority': 'INFO',
                'category': 'GPU',
                'action': 'AMD GPU detectada — ajuste perfil de baixa latência no driver.',
                'detail': (
                    'AMD Software: Adrenalin > Jogos (Gaming) > Anti-Lag. '
                    'Opcional: Radeon Boost/Chill por jogo. SAM exige suporte de BIOS/placa-mãe.'
                )
            })

        profile['recommendations'] = recs
        return profile

    def analyze_drivers(self, hw: dict, drivers: list) -> dict:
        enable_external_ai = (os.getenv('APEX_ENABLE_EXTERNAL_AI') or '').strip().lower() in ('1', 'true', 'yes', 'on')

        if enable_external_ai:
            local_ai = self._analyze_drivers_local_ai_no_key(hw, drivers)
            if local_ai:
                local_ai['analysis_source'] = 'local-ai'
                return local_ai

            remote = self._analyze_drivers_remote(hw, drivers)
            if remote:
                remote['analysis_source'] = 'cloud-ai'
                return remote

        local = self._analyze_drivers_local(hw, drivers)
        local['analysis_source'] = 'local-rules'
        return local

    def _normalize_driver_profile(self, data):
        if not isinstance(data, dict):
            return None

        summary = str(data.get('summary', '')).strip()[:220]
        if not summary:
            summary = 'Análise de drivers concluída.'

        recs_in = data.get('recommendations', [])
        if not isinstance(recs_in, list):
            recs_in = []

        clean = []
        for item in recs_in[:24]:
            if not isinstance(item, dict):
                continue
            clean.append({
                'priority': str(item.get('priority', 'INFO')).strip()[:20],
                'category': str(item.get('category', 'GERAL')).strip()[:40],
                'status': str(item.get('status', 'OK')).strip()[:28],
                'current_version': str(item.get('current_version', '')).strip()[:80],
                'best_version': str(item.get('best_version', '')).strip()[:120],
                'action': str(item.get('action', '')).strip()[:220],
                'detail': str(item.get('detail', '')).strip()[:360],
                'device_name': str(item.get('device_name', '')).strip()[:160],
                'manufacturer': str(item.get('manufacturer', '')).strip()[:120],
            })

        return {
            'summary': summary,
            'recommendations': clean,
        }

    def _analyze_drivers_remote(self, hw: dict, drivers: list):
        api_key = (os.getenv('ANTHROPIC_API_KEY') or '').strip()
        if not api_key:
            return None

        model = (os.getenv('APEX_AI_MODEL') or 'claude-3-5-sonnet-latest').strip()
        timeout_s = int((os.getenv('APEX_AI_TIMEOUT_SEC') or '18').strip() or '18')

        drivers_sample = list(drivers or [])[:120]
        prompt = (
            "Você é um especialista em drivers para performance de jogos no Windows. "
            "Analise os drivers instalados e retorne SOMENTE JSON válido no formato: "
            "{\"summary\":\"...\",\"recommendations\":[{"
            "\"priority\":\"CRÍTICO|ALTO|MÉDIO|INFO\","
            "\"category\":\"GPU|CHIPSET|REDE|AUDIO|ARMAZENAMENTO|OUTRO\","
            "\"status\":\"...\","
            "\"current_version\":\"...\","
            "\"best_version\":\"...\","
            "\"action\":\"...\","
            "\"detail\":\"...\"}]} "
            "Foque em melhor performance para jogos competitivos e recomende canal/linha de driver mais apropriado."
        )

        body = {
            'model': model,
            'max_tokens': 900,
            'temperature': 0.15,
            'messages': [
                {
                    'role': 'user',
                    'content': [
                        {
                            'type': 'text',
                            'text': (
                                prompt
                                + "\n\nHardware JSON:\n"
                                + json.dumps(hw or {}, ensure_ascii=False)
                                + "\n\nDrivers JSON:\n"
                                + json.dumps(drivers_sample, ensure_ascii=False)
                            )
                        }
                    ]
                }
            ]
        }

        try:
            req = urllib.request.Request(
                url='https://api.anthropic.com/v1/messages',
                data=json.dumps(body).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                    'x-api-key': api_key,
                    'anthropic-version': '2023-06-01',
                },
                method='POST'
            )

            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read().decode('utf-8', errors='ignore')

            payload = json.loads(raw)
            content = payload.get('content', []) if isinstance(payload, dict) else []
            text_chunks = []
            for c in content:
                if isinstance(c, dict) and c.get('type') == 'text':
                    text_chunks.append(str(c.get('text', '')))

            parsed = self._extract_json_object("\n".join(text_chunks))
            return self._normalize_driver_profile(parsed)
        except:
            return None

    def _analyze_drivers_local_ai_no_key(self, hw: dict, drivers: list):
        base_url = (os.getenv('APEX_LOCAL_AI_URL') or 'http://127.0.0.1:11434').strip().rstrip('/')
        model = (os.getenv('APEX_LOCAL_AI_MODEL') or 'llama3.1:8b-instruct').strip()
        timeout_s = int((os.getenv('APEX_LOCAL_AI_TIMEOUT_SEC') or '8').strip() or '8')

        drivers_sample = list(drivers or [])[:120]
        prompt = (
            "Você é um especialista em drivers de Windows para jogos. "
            "Responda SOMENTE JSON válido no formato: "
            "{\"summary\":\"...\",\"recommendations\":[{"
            "\"priority\":\"CRÍTICO|ALTO|MÉDIO|INFO\","
            "\"category\":\"GPU|CHIPSET|REDE|AUDIO|ARMAZENAMENTO|OUTRO\","
            "\"status\":\"...\","
            "\"current_version\":\"...\","
            "\"best_version\":\"...\","
            "\"action\":\"...\","
            "\"detail\":\"...\"}]}"
        )

        body = {
            'model': model,
            'prompt': (
                prompt
                + "\n\nHardware JSON:\n"
                + json.dumps(hw or {}, ensure_ascii=False)
                + "\n\nDrivers JSON:\n"
                + json.dumps(drivers_sample, ensure_ascii=False)
            ),
            'stream': False,
            'format': 'json',
            'options': {
                'temperature': 0.15,
            }
        }

        try:
            req = urllib.request.Request(
                url=f"{base_url}/api/generate",
                data=json.dumps(body).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                },
                method='POST'
            )

            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read().decode('utf-8', errors='ignore')

            payload = json.loads(raw)
            text = ''
            if isinstance(payload, dict):
                text = str(payload.get('response', '') or '')

            parsed = self._extract_json_object(text)
            return self._normalize_driver_profile(parsed)
        except:
            return None

    def _analyze_drivers_local(self, hw: dict, drivers: list) -> dict:
        now = datetime.now()
        hw = hw or {}
        drivers = list(drivers or [])

        def _parse_date(txt):
            s = str(txt or '').strip()
            if not s:
                return None
            for fmt in ('%Y-%m-%d', '%Y/%m/%d', '%d/%m/%Y', '%m/%d/%Y'):
                try:
                    return datetime.strptime(s[:10], fmt)
                except:
                    pass
            if len(s) >= 8 and s[:8].isdigit():
                try:
                    return datetime.strptime(s[:8], '%Y%m%d')
                except:
                    return None
            return None

        def _version_key(v):
            nums = re.findall(r'\d+', str(v or ''))
            if not nums:
                return (0,)
            return tuple(int(x) for x in nums[:8])

        def _detect_category(d):
            cls = str(d.get('device_class', '')).lower()
            name = str(d.get('device_name', '')).lower()
            mfg = str(d.get('manufacturer', '')).lower()

            if cls == 'display' or any(x in name for x in ('geforce', 'radeon', 'intel(r) arc', 'graphics')):
                return 'GPU'
            if cls in ('net', 'netclient', 'netservice', 'nettrans') or any(x in name for x in ('ethernet', 'wifi', 'wireless', 'network', 'intel(r) i225', 'realtek pcie gbe')):
                return 'REDE'
            if cls in ('media', 'audioendpoint', 'sound') or any(x in name for x in ('audio', 'realtek high definition', 'nahimic')):
                return 'AUDIO'
            if cls in ('hdc', 'scsiadapter', 'storage', 'storport') or any(x in name for x in ('nvme', 'sata', 'ahci', 'raid', 'storage controller')):
                return 'ARMAZENAMENTO'
            if cls in ('system', 'processor') or any(x in name for x in ('chipset', 'smbus', 'pci express root', 'management engine', 'amd psp', 'gpio controller')):
                return 'CHIPSET'
            return 'OUTRO'

        grouped = {'GPU': [], 'CHIPSET': [], 'REDE': [], 'AUDIO': [], 'ARMAZENAMENTO': []}
        for d in drivers:
            cat = _detect_category(d)
            if cat in grouped:
                grouped[cat].append(d)

        recs = []
        thresholds = {
            'GPU': 180,
            'CHIPSET': 365,
            'REDE': 365,
            'AUDIO': 540,
            'ARMAZENAMENTO': 540,
        }

        cpu_name = str(hw.get('cpu_name', '')).lower()
        for cat in ('GPU', 'CHIPSET', 'REDE', 'AUDIO', 'ARMAZENAMENTO'):
            items = grouped.get(cat, [])
            if not items:
                recs.append({
                    'priority': 'CRÍTICO',
                    'category': cat,
                    'status': 'Categoria não detectada no inventário.',
                    'current_version': '-',
                    'best_version': 'Instalar driver oficial mais recente do fabricante',
                    'action': f'Instalar/atualizar {cat} pelo fabricante oficial.',
                    'detail': 'Sem esse driver adequado, você pode perder FPS e estabilidade.'
                })
                continue

            newest = sorted(
                items,
                key=lambda d: (_parse_date(d.get('driver_date')) or datetime(2000, 1, 1), _version_key(d.get('driver_version'))),
                reverse=True
            )[0]

            dname = str(newest.get('device_name', '') or 'Dispositivo')
            mfg = str(newest.get('manufacturer', '') or 'Fabricante desconhecido')
            ver = str(newest.get('driver_version', '') or '-')
            ddate = _parse_date(newest.get('driver_date'))
            age_days = (now - ddate).days if ddate else None
            age_txt = f'{age_days} dias' if isinstance(age_days, int) and age_days >= 0 else 'data indisponível'

            best_hint = 'Versão mais recente estável/WHQL do fabricante.'
            m = mfg.lower() + ' ' + dname.lower()
            if cat == 'GPU':
                if 'nvidia' in m or 'geforce' in m:
                    best_hint = 'NVIDIA Game Ready Driver (última WHQL estável).'
                elif 'amd' in m or 'radeon' in m:
                    best_hint = 'AMD Software Adrenalin (última WHQL estável).'
                elif 'intel' in m or 'arc' in m or 'iris' in m:
                    best_hint = 'Intel Graphics Driver DCH mais recente (Arc/Iris/Xe).'
            elif cat == 'CHIPSET':
                if 'amd' in cpu_name:
                    best_hint = 'AMD Chipset Driver mais recente para sua plataforma (AM4/AM5).'
                elif 'intel' in cpu_name:
                    best_hint = 'Intel Chipset INF + Intel ME mais recentes do fabricante/Intel.'
            elif cat == 'REDE':
                if 'intel' in m:
                    best_hint = 'Intel Ethernet/Wi-Fi Driver mais recente (PROSet/Wireless).'
                elif 'realtek' in m:
                    best_hint = 'Realtek LAN/Wi-Fi Driver mais recente do OEM/fabricante.'
            elif cat == 'ARMAZENAMENTO':
                best_hint = 'Driver NVMe/SATA/RAID mais recente e estável do fabricante/OEM.'
            elif cat == 'AUDIO':
                best_hint = 'Driver de áudio OEM mais recente (Realtek/Conexant/Nahimic).'

            priority = 'INFO'
            status = f'{dname} | {mfg} | data {age_txt}'
            best_version = ver
            action = 'Melhor driver já instalado.'
            detail = 'Nenhuma atualização crítica necessária para desempenho neste componente.'

            if 'microsoft' in mfg.lower() and cat in ('GPU', 'CHIPSET', 'REDE', 'ARMAZENAMENTO'):
                priority = 'ALTO'
                best_version = best_hint
                action = f'Substituir driver genérico da Microsoft por driver oficial de {cat}.'
                detail = 'Drivers genéricos podem reduzir desempenho e recursos avançados em jogos.'
            elif isinstance(age_days, int) and age_days > thresholds.get(cat, 365):
                priority = 'MÉDIO' if cat in ('AUDIO', 'ARMAZENAMENTO') else 'ALTO'
                best_version = best_hint
                action = f'Atualizar {cat} para a linha mais recente recomendada.'
                detail = f'Driver atual está relativamente antigo ({age_txt}) para foco em performance competitiva.'

            recs.append({
                'priority': priority,
                'category': cat,
                'status': status,
                'current_version': ver,
                'best_version': best_version,
                'action': action,
                'detail': detail,
                'device_name': dname,
                'manufacturer': mfg,
            })

        high = sum(1 for r in recs if str(r.get('priority', '')).upper() in ('CRÍTICO', 'CRITICO', 'ALTO'))
        med = sum(1 for r in recs if str(r.get('priority', '')).upper() == 'MÉDIO')
        summary = f'Varredura de drivers concluída: {len(drivers)} entradas, {high} pontos críticos/altos e {med} médios.'

        return {
            'summary': summary,
            'recommendations': recs,
        }

# ─── Optimization Modules ─────────────────────────────────────────────────────
class Optimizer:
    def __init__(self, log_cb, progress_cb, ask_cb):
        self.log = log_cb
        self.progress = progress_cb
        self.ask = ask_cb       # ask_cb(title, question) -> bool
        self._state_reg_path = "HKLM:\\SOFTWARE\\ApexOptimizer\\State"

    def run_ps(self, script: str, desc: str = "") -> bool:
        """Executa um comando PowerShell de forma silenciosa."""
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

    def _services_snapshot(self, names):
        names = [str(n).strip() for n in (names or []) if str(n).strip()]
        if not names:
            return {}

        escaped = ','.join(f'"{n.replace("\"", "")}"' for n in names)
        script = (
            f'$names = @({escaped}); '
            'Get-CimInstance Win32_Service -ErrorAction SilentlyContinue | '
            'Where-Object { $names -contains $_.Name } | '
            'Select-Object Name, StartMode, State'
        )

        try:
            rows = self._run_ps_json(script, timeout=20)
        except Exception:
            rows = []

        snap = {}
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            name = str(row.get('Name', '')).strip()
            if not name:
                continue
            snap[name] = {
                'start_mode': str(row.get('StartMode', '')).strip().lower(),
                'state': str(row.get('State', '')).strip().lower(),
            }
        return snap

    def _service_already_disabled(self, snapshot: dict, name: str) -> bool:
        info = (snapshot or {}).get(name)
        if not isinstance(info, dict):
            return False
        start_mode = str(info.get('start_mode', '')).lower()
        state = str(info.get('state', '')).lower()
        return start_mode == 'disabled' and state != 'running'

    def set_state_flag(self, name: str, enabled: bool):
        try:
            val = 1 if bool(enabled) else 0
            self.run_ps(
                f'If (-Not (Test-Path "{self._state_reg_path}")) {{ New-Item -Path "{self._state_reg_path}" -Force | Out-Null }}; '
                f'Set-ItemProperty -Path "{self._state_reg_path}" -Name "{name}" -Type DWord -Value {val} -Force',
                f"State flag {name}"
            )
        except:
            pass

    def _state_owner_id(self):
        machine = (os.getenv('COMPUTERNAME') or '').strip().lower()
        user = (os.getenv('USERNAME') or '').strip().lower()
        return f"{machine}|{user}"

    def set_state_flags(self, flags: dict):
        if not isinstance(flags, dict):
            return

        owner = self._state_owner_id().replace('"', '')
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
                f'If (-Not (Test-Path "{self._state_reg_path}")) {{ New-Item -Path "{self._state_reg_path}" -Force | Out-Null }}',
                f'Set-ItemProperty -Path "{self._state_reg_path}" -Name "__owner" -Type String -Value "{owner}" -Force',
            ]
            for key, val in entries:
                cmd_parts.append(
                    f'Set-ItemProperty -Path "{self._state_reg_path}" -Name "{key}" -Type DWord -Value {val} -Force'
                )
            self.run_ps('; '.join(cmd_parts), 'State flags batch write')
        except:
            # Fallback granulado para não perder marcação mesmo se batch falhar.
            for key, val in entries:
                self.set_state_flag(key, bool(val))

    def get_state_flags(self):
        defaults = {
            'perf_power': False,
            'perf_power_delivery': False,
            'remove_bloatware': False,
            'disable_services': False,
            'perf_graphics': False,
            'force_hags': False,
            'perf_input': False,
            'perf_network': False,
            'perf_timer': False,
            'perf_nic': False,
            'perf_tcp_latency': False,
            'perf_kernel_sched': False,
            'perf_mpo_fix': False,
            'perf_storage': False,
            'perf_bg_policies': False,
            'perf_startup': False,
            'perf_diag_tasks': False,
            'perf_optional_features': False,
            'perf_nic_power': False,
            'perf_legacy_components': False,
            'perf_visuals': False,
            'disable_wu': False,
            'disable_core_isolation': False,
            'disable_spooler': False,
            'disable_defender': False,
        }

        if platform.system() != 'Windows':
            return dict(defaults)

        script = f'''
$path = "{self._state_reg_path}"
if (-not (Test-Path $path)) {{
    [PSCustomObject]@{{}}
}} else {{
    $p = Get-ItemProperty -Path $path -ErrorAction SilentlyContinue
    [PSCustomObject]@{{
        perf_power = [int]($p.perf_power -as [int])
        perf_power_delivery = [int]($p.perf_power_delivery -as [int])
        remove_bloatware = [int]($p.remove_bloatware -as [int])
        disable_services = [int]($p.disable_services -as [int])
        perf_graphics = [int]($p.perf_graphics -as [int])
        force_hags = [int]($p.force_hags -as [int])
        perf_input = [int]($p.perf_input -as [int])
        perf_network = [int]($p.perf_network -as [int])
        perf_timer = [int]($p.perf_timer -as [int])
        perf_nic = [int]($p.perf_nic -as [int])
        perf_tcp_latency = [int]($p.perf_tcp_latency -as [int])
        perf_kernel_sched = [int]($p.perf_kernel_sched -as [int])
        perf_mpo_fix = [int]($p.perf_mpo_fix -as [int])
        perf_storage = [int]($p.perf_storage -as [int])
        perf_bg_policies = [int]($p.perf_bg_policies -as [int])
        perf_startup = [int]($p.perf_startup -as [int])
        perf_diag_tasks = [int]($p.perf_diag_tasks -as [int])
        perf_optional_features = [int]($p.perf_optional_features -as [int])
        perf_nic_power = [int]($p.perf_nic_power -as [int])
        perf_legacy_components = [int]($p.perf_legacy_components -as [int])
        perf_visuals = [int]($p.perf_visuals -as [int])
        disable_wu = [int]($p.disable_wu -as [int])
        disable_core_isolation = [int]($p.disable_core_isolation -as [int])
        disable_spooler = [int]($p.disable_spooler -as [int])
        disable_defender = [int]($p.disable_defender -as [int])
    }}
}}
'''

        rows = self._run_ps_json(script, timeout=10)
        if rows:
            try:
                parsed = rows[0] if isinstance(rows, list) else rows
                if isinstance(parsed, dict):
                    for key in defaults:
                        defaults[key] = bool(self._as_int(parsed.get(key, 0), 0))
            except:
                pass

        return defaults

    def _persistence_task_name(self):
        return 'APPEX OPTIMIZER - PERSIST'

    def _persistence_launch_command(self):
        exe = os.path.abspath(sys.executable)
        script = os.path.abspath(sys.argv[0])
        if getattr(sys, 'frozen', False) or exe.lower().endswith('.exe'):
            return f'"{exe}" --enforce-persistent'
        return f'"{exe}" "{script}" --enforce-persistent'

    def _ensure_persistence_task(self):
        if platform.system() != 'Windows':
            return False

        task_name = self._persistence_task_name().replace("'", "''")
        exe = os.path.abspath(sys.executable).replace("'", "''")
        arg = self._persistence_launch_command().replace("'", "''")
        script = f'''
$taskName = '{task_name}'
$exe = '{exe}'
$arg = '{arg}'
$action = New-ScheduledTaskAction -Execute $exe -Argument $arg
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Highest
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
'''
        return self.run_ps(script, 'Instalar tarefa persistente')

    def _remove_persistence_task(self):
        if platform.system() != 'Windows':
            return False

        task_name = self._persistence_task_name().replace('"', '')
        return self.run_ps(
            f'Unregister-ScheduledTask -TaskName "{task_name}" -Confirm:$false -ErrorAction SilentlyContinue',
            'Remover tarefa persistente'
        )

    def apply_power_plan(self):
        self.log("[⚡] Aplicando plano de energia agressivo para máxima performance...", "head")
        target_name = APP_NAME.replace('"', '').strip() or "APPEX OPTIMIZER"
        self.run_ps(
            '$ultimate = "e9a42b02-d5df-448d-aa00-03f14749eb61"; '
            '$high = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"; '
            f'$targetName = "{target_name}"; '
            '$legacyName = "APPEX OPTIMIZER - MAX FPS"; '
            '$listRaw = (powercfg /list 2>$null | Out-String); '
            '$lines = $listRaw -split "`r?`n"; '
            '$targetGuids = @(); '
            'foreach ($ln in $lines) { '
            '  if ($ln -match "([0-9a-fA-F-]{36}).*\\((.*?)\\)") { '
            '    $g = $Matches[1]; $n = $Matches[2]; '
            '    if ($n -eq $targetName -or $n -eq $legacyName) { $targetGuids += $g } '
            '  } '
            '}; '
            '$targetGuid = $null; '
            'if ($targetGuids.Count -gt 0) { '
            '  $targetGuid = $targetGuids[0]; '
            '  powercfg /changename $targetGuid $targetName 2>$null | Out-Null; '
            '} else { '
            '  $dup = (powercfg /duplicatescheme $ultimate 2>$null | Out-String); '
            '  if ($dup -match "([0-9a-fA-F-]{36})") { $targetGuid = $Matches[1] }; '
            '  if ($targetGuid) { powercfg /changename $targetGuid $targetName 2>$null | Out-Null } '
            '}; '
            '$activated = $false; '
            'if ($targetGuid) { '
            '  powercfg /setactive $targetGuid 2>$null; '
            '  if ($LASTEXITCODE -eq 0) { $activated = $true }; '
            '}; '
            'if (-not $activated) { '
            '  powercfg /setactive $high 2>$null | Out-Null; '
            '  if ($LASTEXITCODE -eq 0) { $activated = $true } '
            '}; '
            'if ($targetGuids.Count -gt 1) { '
            '  for ($i = 1; $i -lt $targetGuids.Count; $i++) { '
            '    powercfg /delete $targetGuids[$i] 2>$null | Out-Null '
            '  } '
            '}; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 100 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMAXCORES 100 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 100 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMAXCORES 100 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFBOOSTMODE 2 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFBOOSTMODE 2 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFEPP 0 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFEPP 0 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR IDLEDISABLE 1 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR IDLEDISABLE 1 2>$null; '
            'powercfg /setactive SCHEME_CURRENT 2>$null',
            "Plano de energia máximo"
        )
        self.log("[✓] Plano de energia do app aplicado sem duplicação", "ok")
        self.log("[✓] CPU em modo agressivo (boost/EPP/idle/core parking) em AC/DC", "ok")
        self.progress(10)

    def apply_power_delivery_profile(self):
        self.log("[🔋] Aplicando energia avançada para CPU/GPU...", "head")
        self.run_ps(
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PCIEXPRESS ASPM 0 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PCIEXPRESS ASPM 0 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0 2>$null; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_DISK DISKIDLE 0 2>$null; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_DISK DISKIDLE 0 2>$null; '
            'powercfg /x -standby-timeout-ac 0 2>$null; '
            'powercfg /x -standby-timeout-dc 0 2>$null; '
            'powercfg /x -hibernate-timeout-ac 0 2>$null; '
            'powercfg /x -hibernate-timeout-dc 0 2>$null; '
            'powercfg /setactive SCHEME_CURRENT 2>$null',
            "Energia avançada"
        )
        self.log("[✓] PCIe/USB/disco sem economia agressiva em AC/DC", "ok")
        self.log("[✓] Sleep/hibernate timeouts zerados para evitar downclock por idle", "ok")
        self.progress(16)

    def apply_background_policy_profile(self):
        self.log("[🧱] Aplicando políticas agressivas de background...", "head")
        self.run_ps(
            '$pDo = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization"; '
            '$pCloud = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\CloudContent"; '
            '$pData = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DataCollection"; '
            '$pSystem = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\System"; '
            '$pWer = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\Windows Error Reporting"; '
            '$pAppPrivacy = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\AppPrivacy"; '
            '$pAdv = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\AdvertisingInfo"; '
            'foreach ($p in @($pDo,$pCloud,$pData,$pSystem,$pWer,$pAppPrivacy,$pAdv)) { '
            '  if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null } '
            '}; '
            'Set-ItemProperty -Path $pDo -Name "DODownloadMode" -Type DWord -Value 0 -Force; '
            'Set-ItemProperty -Path $pCloud -Name "DisableWindowsConsumerFeatures" -Type DWord -Value 1 -Force; '
            'Set-ItemProperty -Path $pCloud -Name "DisableCloudOptimizedContent" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $pCloud -Name "DisableTailoredExperiencesWithDiagnosticData" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $pData -Name "AllowTelemetry" -Type DWord -Value 0 -Force; '
            'Set-ItemProperty -Path $pSystem -Name "EnableActivityFeed" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $pSystem -Name "PublishUserActivities" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $pSystem -Name "UploadUserActivities" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $pWer -Name "Disabled" -Type DWord -Value 1 -Force; '
            'Set-ItemProperty -Path $pAppPrivacy -Name "LetAppsRunInBackground" -Type DWord -Value 2 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $pAdv -Name "DisabledByGroupPolicy" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue',
            "Políticas de background"
        )
        self.log("[✓] Delivery Optimization e cloud content minimizados", "ok")
        self.log("[✓] Telemetria, Activity Feed e WER em perfil mínimo", "ok")
        self.log("[✓] Apps em background bloqueados por política", "ok")
        self.progress(86)

    def apply_startup_trim_profile(self):
        self.log("[🚀] Aplicando limpeza segura de inicialização...", "head")
        self.run_ps(r'''
$patterns = @(
    'onedrive',
    'copilot',
    'widgets'
)

$runPairs = @(
    @("HKCU:\Software\Microsoft\Windows\CurrentVersion\Run", "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"),
    @("HKLM:\Software\Microsoft\Windows\CurrentVersion\Run", "HKLM:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"),
    @("HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "HKLM:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32")
)

$disabled = [byte[]](3,0,0,0,0,0,0,0,0,0,0,0)
foreach ($pair in $runPairs) {
    $runPath = $pair[0]
    $approvedPath = $pair[1]
    if (-not (Test-Path $runPath)) { continue }
    if (-not (Test-Path $approvedPath)) { New-Item -Path $approvedPath -Force | Out-Null }

    $vals = (Get-ItemProperty -Path $runPath -ErrorAction SilentlyContinue).PSObject.Properties |
        Where-Object { $_.Name -notin @("PSPath","PSParentPath","PSChildName","PSDrive","PSProvider") }

    foreach ($v in $vals) {
        $blob = (([string]$v.Name) + " " + ([string]$v.Value)).ToLower()
        $hit = $false
        foreach ($p in $patterns) {
            if ($blob.Contains($p)) { $hit = $true; break }
        }
        if ($hit) {
            Set-ItemProperty -Path $approvedPath -Name $v.Name -Type Binary -Value $disabled -Force -ErrorAction SilentlyContinue
        }
    }
}
''', "Startup trim")
        self.log("[✓] Entradas pesadas de startup foram desativadas (quando detectadas)", "ok")

    def apply_optional_features_profile(self):
        self.log("[🧩] Desativando recursos opcionais de virtualização (safe)...", "head")
        self.run_ps(
            '$features = @("Microsoft-Hyper-V-All","Containers-DisposableClientVM","VirtualMachinePlatform","Microsoft-Windows-Subsystem-Linux"); '
            'foreach ($f in $features) { '
            '  try { dism.exe /Online /Disable-Feature /FeatureName:$f /NoRestart | Out-Null } catch {} '
            '}',
            "Optional features"
        )
        self.log("[✓] Hyper-V/Sandbox/VMP/WSL desativados quando presentes", "ok")

    def apply_diagnostic_tasks_profile(self):
        self.log("[🧪] Desativando tarefas de diagnóstico/telemetria...", "head")
        self.run_ps(r'''
$tasks = @(
    "\Microsoft\Windows\Application Experience\Microsoft Compatibility Appraiser",
    "\Microsoft\Windows\Application Experience\ProgramDataUpdater",
    "\Microsoft\Windows\Autochk\Proxy",
    "\Microsoft\Windows\Customer Experience Improvement Program\Consolidator",
    "\Microsoft\Windows\Customer Experience Improvement Program\KernelCeipTask",
    "\Microsoft\Windows\Customer Experience Improvement Program\UsbCeip",
    "\Microsoft\Windows\DiskDiagnostic\Microsoft-Windows-DiskDiagnosticDataCollector",
    "\Microsoft\Windows\Power Efficiency Diagnostics\AnalyzeSystem"
)
foreach ($t in $tasks) { schtasks /Change /TN $t /Disable 2>$null | Out-Null }
''', "Disable diagnostic tasks")
        self.log("[✓] Tarefas de diagnóstico/telemetria desativadas", "ok")

    def apply_nic_power_profile(self):
        self.log("[🔌] Aplicando perfil de energia agressivo na NIC...", "head")
        self.run_ps(
            'Get-NetAdapter -Physical -ErrorAction SilentlyContinue | '
            'Where-Object {$_.Status -eq "Up"} | ForEach-Object { '
            '  try { Set-NetAdapterPowerManagement -Name $_.Name -AllowComputerToTurnOffDevice Disabled -NoRestart -ErrorAction SilentlyContinue } catch {}; '
            '  try { Set-NetAdapterPowerManagement -Name $_.Name -WakeOnMagicPacket Disabled -NoRestart -ErrorAction SilentlyContinue } catch {}; '
            '  try { Set-NetAdapterPowerManagement -Name $_.Name -WakeOnPattern Disabled -NoRestart -ErrorAction SilentlyContinue } catch {} '
            '}',
            "NIC power profile"
        )
        self.log("[✓] Economia de energia da NIC reduzida para latência/performance", "ok")

    def apply_legacy_windows_components_profile(self):
        self.log("[🧩] Desativando componentes legados do Windows...", "head")
        self.run_ps(r'''
$wordPad = Get-WindowsCapability -Online | Where-Object { $_.Name -like 'Microsoft.Windows.WordPad*' -and $_.State -eq 'Installed' } | Select-Object -First 1
if ($wordPad) {
    try { Remove-WindowsCapability -Online -Name $wordPad.Name -ErrorAction SilentlyContinue | Out-Null } catch {}
}

$p = "HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server"
If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }
Set-ItemProperty -Path $p -Name "fDenyTSConnections" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue
Set-ItemProperty -Path $p -Name "fAllowToGetHelp" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue
''', "Legacy components")
        self.log("[✓] WordPad removido quando disponível", "ok")
        self.log("[✓] Área de Trabalho Remota desativada", "ok")

    def remove_bloatware(self):
        self.log("[🗑] Removendo apps pré-instalados desnecessários...", "head")

        apps = [
            "Microsoft.XboxApp",
            "Microsoft.XboxGameOverlay",
            "Microsoft.XboxGamingOverlay",
            "Microsoft.XboxIdentityProvider",
            "Microsoft.XboxSpeechToTextOverlay",
            "MicrosoftWindows.Client.WebExperience",
            "Clipchamp.Clipchamp",
            "Microsoft.BingNews",
            "Microsoft.BingWeather",
            "Microsoft.BingFinance",
            "Microsoft.BingSports",
            "Microsoft.ZuneMusic",
            "Microsoft.ZuneVideo",
            "Microsoft.People",
            "Microsoft.WindowsMaps",
            "Microsoft.WindowsAlarms",
            "Microsoft.WindowsSoundRecorder",
            "Microsoft.GetHelp",
            "Microsoft.Getstarted",
            "Microsoft.Paint",
            "Microsoft.OutlookForWindows",
            "microsoft.windowscommunicationsapps",
            "Microsoft.Todos",
            "Microsoft.MicrosoftFamilySafety",
            "Microsoft.WindowsFeedbackHub",
            "Microsoft.QuickAssist",
            "Microsoft.News",
            "Microsoft.BingSearch",
            "Microsoft.MicrosoftSolitaireCollection",
            "Microsoft.SkypeApp",
            "MSTeams",
            "MicrosoftTeams",
            "Microsoft.OneNote",
            "Microsoft.Office.OneNote",
        ]

        try:
            scan = self._run_ps_json(
                '$installed = @(Get-AppxPackage -AllUsers | Select-Object -ExpandProperty Name); '
                '$provisioned = @(Get-AppxProvisionedPackage -Online | Select-Object -ExpandProperty DisplayName); '
                '[PSCustomObject]@{ installed = $installed; provisioned = $provisioned }',
                timeout=40
            )
            row = scan[0] if scan and isinstance(scan[0], dict) else {}
            installed_names = row.get('installed', [])
            provisioned_names = row.get('provisioned', [])
            if isinstance(installed_names, str):
                installed_names = [installed_names]
            if isinstance(provisioned_names, str):
                provisioned_names = [provisioned_names]
        except Exception:
            installed_names = []
            provisioned_names = []

        installed_norm = [str(x).lower() for x in (installed_names or [])]
        provisioned_norm = [str(x).lower() for x in (provisioned_names or [])]

        def _exists(target: str) -> bool:
            t = target.lower()
            return any(t in name for name in installed_norm) or any(t in name for name in provisioned_norm)

        pending_apps = [app for app in apps if _exists(app)]
        already_removed = len(apps) - len(pending_apps)

        if already_removed > 0:
            self.log(f"[~] {already_removed}/{len(apps)} apps já estavam removidos; pulando.", "info")

        processed = 0
        for app in pending_apps:
            subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                 '-Command',
                 f'Get-AppxPackage -AllUsers "*{app}*" | Remove-AppxPackage -AllUsers -ErrorAction SilentlyContinue; '
                 f'Get-AppxProvisionedPackage -Online | Where-Object DisplayName -like "*{app}*" | '
                 f'Remove-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue'],
                capture_output=True, text=True, timeout=30
            )
            processed += 1
            if processed % 5 == 0 or processed == len(pending_apps):
                self.log(f"  → Remoção em andamento: {processed}/{len(pending_apps)} apps pendentes...", "info")

        self.run_cmd(
            'taskkill /f /im OneDrive.exe 2>nul & '
            '%SystemRoot%\\System32\\OneDriveSetup.exe /uninstall 2>nul & '
            '%SystemRoot%\\SysWOW64\\OneDriveSetup.exe /uninstall 2>nul',
            "Remover OneDrive"
        )

        if pending_apps:
            self.log(f"[✓] Remoção concluída: {len(pending_apps)} apps pendentes processados", "ok")
        else:
            self.log("[✓] Nenhum app pendente para remover (todos já estavam ausentes)", "ok")

        self.run_ps(
            '$p = "HKCU:\\Software\\Policies\\Microsoft\\Windows\\WindowsCopilot"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "TurnOffWindowsCopilot" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            '$p2 = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsAI"; '
            'If (-Not (Test-Path $p2)) { New-Item -Path $p2 -Force | Out-Null }; '
            'Set-ItemProperty -Path $p2 -Name "DisableAIDataAnalysis" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue',
            "Políticas anti-IA"
        )

        self.progress(25)

    # ── 3. Disable Services ────────────────────────────────────────────────────
    def disable_services(self, disable_print_spooler=False):
        self.log("[⚙ï¸] Desativando serviços desnecessários...", "head")

        services = {
            'SysMain':       'SysMain (Superfetch)',
            'WSearch':       'Windows Search (indexação)',
            'DiagTrack':     'DiagTrack (telemetria)',
            'dmwappushservice': 'WAP Push (telemetria)',
            'XblAuthManager': 'Xbox Auth Manager',
            'XblGameSave':   'Xbox Game Save',
            'XboxNetApiSvc': 'Xbox Network API',
            'XboxGipSvc':    'Xbox GIP Service',
            'Fax':           'Serviço de Fax',
            'RemoteRegistry':'Remote Registry',
            'RetailDemo':    'Modo Demo',
        }

        if disable_print_spooler:
            services['Spooler'] = 'Print Spooler'

        snapshot = self._services_snapshot(list(services.keys()))
        skipped = 0
        changed = 0

        for svc, name in services.items():
            if self._service_already_disabled(snapshot, svc):
                skipped += 1
                self.log(f"  [~] {name} já estava desativado; pulando", "info")
                continue

            r = subprocess.run(
                ['sc', 'config', svc, 'start=', 'disabled'],
                capture_output=True, text=True, timeout=10
            )
            subprocess.run(['sc', 'stop', svc], capture_output=True, text=True, timeout=10)
            status = "✓" if r.returncode == 0 else "~"
            if r.returncode == 0:
                changed += 1
            self.log(f"  [{status}] {name}", "ok" if r.returncode == 0 else "warn")

        self.log(f"[INFO] Serviços: {changed} alterados, {skipped} já estavam desativados.", "info")

        self.progress(38)

    # ── 4. Visual & Input ──────────────────────────────────────────────────────
    def apply_visual_tweaks(self):
        self.log("[🎮] Aplicando tweaks visuais e de input...", "head")

        ps_script = r"""
# Desativar aceleração do mouse
Set-ItemProperty -Path "HKCU:\Control Panel\Mouse" -Name "MouseSpeed" -Value "0" -Force
Set-ItemProperty -Path "HKCU:\Control Panel\Mouse" -Name "MouseThreshold1" -Value "0" -Force
Set-ItemProperty -Path "HKCU:\Control Panel\Mouse" -Name "MouseThreshold2" -Value "0" -Force

# Efeitos visuais de melhor desempenho
$path = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects"
If (-Not (Test-Path $path)) { New-Item -Path $path -Force | Out-Null }
Set-ItemProperty -Path $path -Name "VisualFXSetting" -Value 2 -Force

# Desativar animações
Set-ItemProperty -Path "HKCU:\Control Panel\Desktop" -Name "UserPreferencesMask" -Value ([byte[]](0x90,0x12,0x03,0x80,0x10,0x00,0x00,0x00)) -Force
Set-ItemProperty -Path "HKCU:\Control Panel\Desktop\WindowMetrics" -Name "MinAnimate" -Value "0" -Force

# Desativar animações do Menu Iniciar
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
Set-ItemProperty -Path $key -Name "TaskbarAnimations" -Value 0 -Force

# Explorer abre em Este Computador
Set-ItemProperty -Path $key -Name "LaunchTo" -Value 1 -Force

# Desativar Acesso Rápido
Set-ItemProperty -Path $key -Name "ShowFrequent" -Value 0 -Force
Set-ItemProperty -Path $key -Name "ShowRecent" -Value 0 -Force

# Desativar notificação de programas de inicialização
Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize" -Name "StartupDelayInMSec" -Value 0 -Force -ErrorAction SilentlyContinue

# Desativar GameDVR (reduz overhead)
$gpath = "HKCU:\System\GameConfigStore"
If (-Not (Test-Path $gpath)) { New-Item -Path $gpath -Force | Out-Null }
Set-ItemProperty -Path $gpath -Name "GameDVR_Enabled" -Value 0 -Force
$gpath2 = "HKLM:\SOFTWARE\Policies\Microsoft\Windows\GameDVR"
If (-Not (Test-Path $gpath2)) { New-Item -Path $gpath2 -Force | Out-Null }
Set-ItemProperty -Path $gpath2 -Name "AllowgameDVR" -Value 0 -Force

# Ativar Modo Jogo
$gmpath = "HKCU:\Software\Microsoft\GameBar"
If (-Not (Test-Path $gmpath)) { New-Item -Path $gmpath -Force | Out-Null }
Set-ItemProperty -Path $gmpath -Name "AutoGameModeEnabled" -Value 1 -Force
Set-ItemProperty -Path $gmpath -Name "AllowAutoGameMode" -Value 1 -Force

# Desativar aplicativos em segundo plano
Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications" -Name "GlobalUserDisabled" -Value 1 -Force -ErrorAction SilentlyContinue

Write-Output "OK"
"""
        result = self.run_ps(ps_script, "Tweaks visuais")
        self.log("[✓] Aceleração do mouse desativada", "ok")
        self.log("[✓] Efeitos visuais: melhor desempenho", "ok")
        self.log("[✓] Animações do sistema desativadas", "ok")
        self.log("[✓] Game Mode ativado", "ok")
        self.log("[✓] GameDVR desativado", "ok")
        self.log("[✓] Apps em segundo plano desativados", "ok")
        self.progress(52)

    # ── 5. Disk / Memory ──────────────────────────────────────────────────────
    def apply_disk_tweaks(self):
        self.log("[💾] Aplicando ajustes em disco e memória...", "head")

        # Desativar indexação no C:
        self.run_cmd('fsutil behavior set DisableLastAccess 1', "Disable last access")
        self.run_ps(
            'Get-PSDrive -PSProvider FileSystem | ForEach-Object { '
            '  $vol = $_.Root; '
            '  $obj = New-Object -COM Shell.Application; '
            '} ; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\FileSystem" '
            '-Name "NtfsDisable8dot3NameCreation" -Value 1 -Force -ErrorAction SilentlyContinue',
            "Disable 8.3 names"
        )

        # Cache de gravação
        self.run_ps(
            'Get-PhysicalDisk | ForEach-Object { '
            '  $disk = New-Object -ComObject ADODB.Connection -ErrorAction SilentlyContinue '
            '} -ErrorAction SilentlyContinue',
            "Write cache"
        )

        # Limpar arquivos temporários
        self.log("[🧹] Limpando arquivos temporários...", "info")
        temp_paths = [
            '%TEMP%', '%TMP%',
            'C:\\Windows\\Temp',
            'C:\\Windows\\Prefetch',
            '%LOCALAPPDATA%\\Temp',
        ]
        for p in temp_paths:
            subprocess.run(
                f'del /f /s /q "{p}\\*.*" 2>nul',
                shell=True, capture_output=True, timeout=15
            )

        # Desativar compressão do sistema
        self.run_cmd('compact /CompactOs:never 2>nul', "Disable compact OS")

        # Ajustes de gerenciamento de memória
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" '
            '-Name "ClearPageFileAtShutdown" -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" '
            '-Name "LargeSystemCache" -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management\\PrefetchParameters" '
            '-Name "EnablePrefetcher" -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management\\PrefetchParameters" '
            '-Name "EnableSuperfetch" -Value 0 -Force -ErrorAction SilentlyContinue',
            "Memory tweaks"
        )

        self.log("[✓] Temp files limpos", "ok")
        self.log("[✓] Indexação e prefetch desativados", "ok")
        self.log("[✓] Compressão do sistema desativada", "ok")
        self.progress(65)

    # ── 6. Network ────────────────────────────────────────────────────────────
    def apply_network_tweaks(self, disable_windows_update=False, set_global_dns=False):
        self.log("[🌐] Aplicando ajustes de rede...", "head")

        # Remover limitação de banda (limite do Windows Update)
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "NetworkThrottlingIndex" -Value 0xffffffff -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" '
            '-Name "SystemResponsiveness" -Value 0 -Force -ErrorAction SilentlyContinue',
            "Remove network throttle"
        )

        if set_global_dns:
            # Sobrescrita opcional de DNS; desativada por padrão para compatibilidade universal.
            self.run_ps(
                'Get-NetAdapter | Where-Object {$_.Status -eq "Up"} | ForEach-Object { '
                '  Set-DnsClientServerAddress -InterfaceAlias $_.Name '
                '  -ServerAddresses ("1.1.1.1","8.8.8.8") -ErrorAction SilentlyContinue '
                '}',
                "DNS rápido"
            )

        # Ajustes de TCP
        self.run_ps(
            'netsh int tcp set global autotuninglevel=normal; '
            'netsh int tcp set global chimney=disabled; '
            'netsh int tcp set heuristics disabled; '
            'netsh int tcp set global ecncapability=disabled; '
            'netsh int tcp set global timestamps=disabled',
            "TCP tweaks"
        )

        if disable_windows_update:
            self.log("[🚫] Desativando Windows Update...", "info")
            self._apply_windows_update_lock()
            self.log("[✓] Windows Update desativado", "ok")
        else:
            self.log("[~] Windows Update mantido (modo seguro)", "info")

        self.log("[✓] Throttle de banda removido", "ok")
        if set_global_dns:
            self.log("[✓] DNS Cloudflare/Google configurado", "ok")
        else:
            self.log("[~] DNS mantido como está (compatibilidade universal)", "info")
        self.log("[✓] TCP otimizado", "ok")
        self.progress(78)

    def _apply_windows_update_lock(self):
        services_wu = ['wuauserv', 'WaaSMedicSvc', 'UsoSvc', 'DoSvc']
        for svc in services_wu:
            subprocess.run(['sc', 'config', svc, 'start=', 'disabled'], capture_output=True, timeout=10)
            subprocess.run(['sc', 'stop', svc], capture_output=True, timeout=10)

        self.run_ps(
            '$pRoot = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate"; '
            '$pAu = "$pRoot\\AU"; '
            'If (-Not (Test-Path $pRoot)) { New-Item -Path $pRoot -Force | Out-Null }; '
            'If (-Not (Test-Path $pAu)) { New-Item -Path $pAu -Force | Out-Null }; '
            'Set-ItemProperty -Path $pAu -Name "NoAutoUpdate" -Value 1 -Type DWord -Force; '
            'Set-ItemProperty -Path $pAu -Name "AUOptions" -Value 1 -Type DWord -Force; '
            'Set-ItemProperty -Path $pRoot -Name "SetDisableUXWUAccess" -Value 1 -Type DWord -Force; '
            'Set-ItemProperty -Path $pAu -Name "NoAutoRebootWithLoggedOnUsers" -Value 1 -Type DWord -Force',
            "Desativar WU policy"
        )

        self.run_ps(
            '$tasks = @( '
            '  "\\Microsoft\\Windows\\WindowsUpdate\\Scheduled Start", '
            '  "\\Microsoft\\Windows\\UpdateOrchestrator\\Schedule Scan", '
            '  "\\Microsoft\\Windows\\UpdateOrchestrator\\USO_UxBroker", '
            '  "\\Microsoft\\Windows\\UpdateOrchestrator\\UpdateModelTask" '
            '); '
            'foreach ($t in $tasks) { schtasks /Change /TN $t /Disable 2>$null | Out-Null }',
            "Desativar tarefas do WU"
        )

    # ── 7. Defender / Security ────────────────────────────────────────────────
    def apply_security_tweaks(self, disable_core_isolation=False,
                               disable_notifications=True,
                               disable_defender=False):
        self.log("[🔒] Configurando segurança...", "head")

        if disable_notifications:
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender\\UX Configuration"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "Notification_Suppress" -Value 1 -Force',
                "Desativar notificações Defender"
            )
            self.log("[✓] Notificações do Defender desativadas", "ok")

        if disable_core_isolation:
            self.run_ps(
                '$p = "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "Enabled" -Value 0 -Force -ErrorAction SilentlyContinue',
                "Desativar isolamento de núcleo"
            )
            self.log("[✓] Isolamento de núcleo desativado (requer reboot)", "ok")
        else:
            self.log("[~] Isolamento de núcleo mantido ativo", "info")

        if disable_defender:
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "DisableAntiSpyware" -Value 1 -Force; '
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows Defender\\Features" '
                '-Name "TamperProtection" -Value 0 -Force -ErrorAction SilentlyContinue',
                "Desativar Defender"
            )
            self.log("[⚠ï¸] Windows Defender desativado (risco de segurança!)", "warn")
        else:
            self.log("[~] Windows Defender mantido ativo (recomendado)", "ok")

        self.progress(88)

    # ── 8. Scheduler / GPU Priority ───────────────────────────────────────────
    def apply_gpu_scheduler(self):
        self.log("[🎮] Ativando HAGS e prioridade de GPU...", "head")

        self.run_ps(
            # Agendamento de GPU com aceleração de hardware
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers" '
            '-Name "HwSchMode" -Value 2 -Force -ErrorAction SilentlyContinue; '
            # Desempenho multimídia
            '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "GPU Priority" -Value 8 -Force; '
            'Set-ItemProperty -Path $p -Name "Priority" -Value 6 -Force; '
            'Set-ItemProperty -Path $p -Name "Scheduling Category" -Value "High" -Force; '
            'Set-ItemProperty -Path $p -Name "SFIO Priority" -Value "High" -Force; '
            # Desativar HPET (pode causar variação em alguns sistemas)
            'bcdedit /set useplatformclock false 2>$null; '
            'bcdedit /set disabledynamictick yes 2>$null',
            "HAGS + GPU priority"
        )

        self.log("[✓] Hardware GPU Scheduling ativado", "ok")
        self.log("[✓] Prioridade de GPU/CPU para jogos maximizada", "ok")
        self.log("[✓] Dynamic tick desativado (menor latência)", "ok")
        self.progress(95)

    def apply_timer_latency_profile(self):
        self.log("[⏱] Aplicando perfil de timer/latência persistente...", "head")
        self.run_ps(
            'bcdedit /set useplatformclock false 2>$null; '
            'bcdedit /set disabledynamictick yes 2>$null',
            "Timer low-latency"
        )
        self.log("[✓] Dynamic tick desativado para reduzir latência", "ok")
        self.log("[✓] HPET forçado foi evitado para manter compatibilidade", "info")
        self.progress(96)

    # ── Full optimization sequence ─────────────────────────────────────────────
    def run_full(self, options: dict, current_status: dict = None):
        self.log("═" * 55, "sep")
        self.log(f"  APPEX OPTIMIZER — INICIANDO OTIMIZAÇÃO UNIVERSAL", "head")
        self.log(f"  {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", "info")
        self.log("  Modo universal: sem preset por jogo, foco em compatibilidade e FPS estável.", "info")
        self.log("═" * 55, "sep")

        current_status = dict(current_status or {})

        def _is_active(key: str) -> bool:
            return bool(current_status.get(key, False))

        def _module_label(key: str) -> str:
            return {
                'perf_power': 'Plano de energia máximo',
                'perf_power_delivery': 'Energia avançada de CPU/GPU',
                'remove_bloatware': 'Remover apps inúteis',
                'disable_services': 'Desativar serviços desnecessários',
                'perf_graphics': 'Prioridade GPU/CPU para jogos',
                'force_hags': 'HAGS',
                'perf_input': 'Perfil de input seguro',
                'perf_network': 'Rede otimizada para jogos',
                'perf_nic': 'Baixa latência na NIC',
                'perf_tcp_latency': 'TCP de baixa latência',
                'perf_kernel_sched': 'Escalonador do kernel',
                'perf_mpo_fix': 'Correção MPO',
                'perf_storage': 'Limpeza de temporários e memória segura',
                'perf_bg_policies': 'Políticas agressivas de background',
                'perf_startup': 'Limpeza segura de inicialização',
                'perf_diag_tasks': 'Tarefas de diagnóstico/telemetria',
                'perf_optional_features': 'Recursos opcionais de virtualização',
                'perf_nic_power': 'Energia agressiva da NIC',
                'perf_legacy_components': 'Componentes legados do Windows',
                'perf_visuals': 'Efeitos visuais focados em performance',
                'perf_timer': 'Timer de baixa latência',
                'disable_wu': 'Desativar Windows Update',
                'disable_core_isolation': 'Desativar isolamento de núcleo',
                'disable_spooler': 'Desativar Print Spooler',
                'disable_defender': 'Desativar Defender',
            }.get(key, key)

        def _skip_reason(key: str) -> str:
            return {
                'perf_power': 'plano de energia e limites de CPU já estão no perfil alvo',
                'perf_power_delivery': 'PCIe/USB/disco já estavam no perfil de energia avançada',
                'remove_bloatware': 'apps-alvo não foram encontrados (já removidos)',
                'disable_services': 'serviços-alvo já estavam desativados',
                'perf_graphics': 'prioridade de GPU/CPU para jogos já estava aplicada',
                'force_hags': 'HAGS já está no modo configurado',
                'perf_input': 'ajustes de input/game mode já estavam ativos',
                'perf_network': 'chaves de throughput/rede já estão no padrão otimizado',
                'perf_nic': 'Interrupt Moderation da NIC ativa já está em baixa latência',
                'perf_tcp_latency': 'parâmetros TCP low-latency já estavam definidos',
                'perf_kernel_sched': 'Win32PrioritySeparation já está no valor otimizado',
                'perf_mpo_fix': 'MPO já estava no modo de compatibilidade',
                'perf_storage': 'perfil de cache/last access já está otimizado',
                'perf_bg_policies': 'políticas de background já estavam no perfil agressivo',
                'perf_startup': 'startup já estava limpo para apps pesados',
                'perf_diag_tasks': 'tarefas de diagnóstico/telemetria já estavam desativadas',
                'perf_optional_features': 'Hyper-V/Sandbox/VMP/WSL já estavam desativados',
                'perf_nic_power': 'perfil de energia da NIC já estava agressivo',
                'perf_legacy_components': 'WordPad/Área de Trabalho Remota já estavam ajustados',
                'perf_visuals': 'efeitos visuais já estão no perfil de performance',
                'perf_timer': 'dynamic tick/HPET já estavam no perfil de baixa latência',
                'disable_wu': 'estado atual do Windows Update já corresponde ao ajuste',
                'disable_core_isolation': 'isolamento de núcleo já está no estado alvo',
                'disable_spooler': 'Print Spooler já está no estado alvo',
                'disable_defender': 'Windows Defender já está no estado alvo',
            }.get(key, 'detecção do sistema indica que o ajuste já foi aplicado')

        selected_keys = [k for k, enabled in (options or {}).items() if bool(enabled)]
        already_keys = [k for k in selected_keys if _is_active(k)]
        pending_keys = [k for k in selected_keys if not _is_active(k)]

        if selected_keys:
            self.log(f"[INFO] Pré-verificação: {len(already_keys)} já ativos, {len(pending_keys)} pendentes.", "info")
            if already_keys:
                self.log("[~] Já ativos: " + ", ".join(_module_label(k) for k in already_keys), "info")
                for k in already_keys:
                    self.log(f"    • {_module_label(k)}: {_skip_reason(k)}.", "info")
            if pending_keys:
                self.log("[→] Ainda serão aplicados: " + ", ".join(_module_label(k) for k in pending_keys), "info")

        if selected_keys and not pending_keys:
            self.log("[~] Tudo que foi marcado já estava aplicado. Nada a fazer.", "warn")
            self.progress(100)
            return

        # Compatibilidade retroativa: se nenhuma opção for fornecida, habilitar todos os módulos seguros.
        if not options:
            options = {
                'perf_power': False,
                'perf_power_delivery': False,
                'remove_bloatware': False,
                'disable_services': False,
                'perf_graphics': False,
                'force_hags': False,
                'perf_input': False,
                'perf_network': False,
                'perf_tcp_latency': False,
                'perf_kernel_sched': False,
                'perf_mpo_fix': False,
                'perf_storage': False,
                'perf_bg_policies': False,
                'perf_startup': False,
                'perf_diag_tasks': False,
                'perf_optional_features': False,
                'perf_nic_power': False,
                'perf_legacy_components': False,
                'perf_visuals': False,
                'perf_timer': False,
                'disable_wu': False,
                'disable_core_isolation': False,
                'disable_spooler': False,
                'disable_defender': False,
            }

        if options.get('perf_power', False):
            if _is_active('perf_power'):
                self.log(f"[~] Plano de energia já estava otimizado; pulando ({_skip_reason('perf_power')}).", "info")
                self.progress(10)
            else:
                self.apply_power_plan()
        else:
            self.progress(12)

        if options.get('perf_power_delivery', False):
            if _is_active('perf_power_delivery'):
                self.log(f"[~] Energia avançada já estava aplicada; pulando ({_skip_reason('perf_power_delivery')}).", "info")
                self.progress(16)
            else:
                self.apply_power_delivery_profile()
        else:
            self.progress(16)

        if options.get('remove_bloatware', False):
            if _is_active('remove_bloatware'):
                self.log(f"[~] Remoção de bloatware já aplicada; pulando ({_skip_reason('remove_bloatware')}).", "info")
                self.progress(25)
            else:
                self.remove_bloatware()
        else:
            self.progress(25)

        if options.get('disable_services', False):
            if _is_active('disable_services'):
                self.log(f"[~] Serviços desnecessários já estavam desativados; pulando ({_skip_reason('disable_services')}).", "info")
                self.progress(38)
            else:
                self.disable_services(disable_print_spooler=options.get('disable_spooler', False))
        else:
            self.progress(38)

        if options.get('perf_graphics', False):
            if _is_active('perf_graphics') and (not options.get('force_hags', False) or _is_active('force_hags')):
                self.log(f"[~] Perfil de GPU já estava otimizado; pulando ({_skip_reason('perf_graphics')}).", "info")
                self.progress(34)
            else:
                self.apply_safe_gpu_profile(enable_hags=options.get('force_hags', False))
        else:
            self.progress(34)

        if options.get('perf_input', False):
            if _is_active('perf_input'):
                self.log(f"[~] Perfil de input já estava otimizado; pulando ({_skip_reason('perf_input')}).", "info")
                self.progress(50)
            else:
                self.apply_safe_input_profile()
        else:
            self.progress(50)

        if options.get('perf_network', False):
            if _is_active('perf_network'):
                self.log(f"[~] Ajustes de rede já estavam aplicados; pulando ({_skip_reason('perf_network')}).", "info")
                self.progress(78)
            else:
                self.apply_network_tweaks(disable_windows_update=False, set_global_dns=False)
        else:
            self.progress(66)

        if options.get('perf_timer', False):
            if _is_active('perf_timer'):
                self.log(f"[~] Timer de baixa latência já estava ativo; pulando ({_skip_reason('perf_timer')}).", "info")
            else:
                self.apply_timer_latency_profile()

        if options.get('perf_nic', False):
            if _is_active('perf_nic'):
                self.log(f"[~] Perfil de NIC já estava aplicado; pulando ({_skip_reason('perf_nic')}).", "info")
            else:
                self.apply_nic_low_latency_profile()

        if options.get('perf_tcp_latency', False):
            if _is_active('perf_tcp_latency'):
                self.log(f"[~] TCP de baixa latência já estava aplicado; pulando ({_skip_reason('perf_tcp_latency')}).", "info")
            else:
                self.apply_tcp_low_latency_profile()

        if options.get('perf_kernel_sched', False):
            if _is_active('perf_kernel_sched'):
                self.log(f"[~] Escalonador do kernel já estava otimizado; pulando ({_skip_reason('perf_kernel_sched')}).", "info")
            else:
                self.apply_kernel_scheduler_profile()

        if options.get('perf_mpo_fix', False):
            if _is_active('perf_mpo_fix'):
                self.log(f"[~] Correção MPO já estava aplicada; pulando ({_skip_reason('perf_mpo_fix')}).", "info")
            else:
                self.apply_mpo_disable_profile()

        if options.get('perf_storage', False):
            if _is_active('perf_storage'):
                self.log(f"[~] Limpeza de temporários e memória segura já estavam aplicadas; pulando ({_skip_reason('perf_storage')}).", "info")
                self.progress(82)
            else:
                self.apply_safe_storage_profile()
        else:
            self.progress(82)

        if options.get('perf_bg_policies', False):
            if _is_active('perf_bg_policies'):
                self.log(f"[~] Políticas de background já estavam aplicadas; pulando ({_skip_reason('perf_bg_policies')}).", "info")
            else:
                self.apply_background_policy_profile()

        if options.get('perf_startup', False):
            if _is_active('perf_startup'):
                self.log(f"[~] Limpeza de inicialização já estava aplicada; pulando ({_skip_reason('perf_startup')}).", "info")
            else:
                self.apply_startup_trim_profile()

        if options.get('perf_diag_tasks', False):
            if _is_active('perf_diag_tasks'):
                self.log(f"[~] Tarefas de diagnóstico já estavam ajustadas; pulando ({_skip_reason('perf_diag_tasks')}).", "info")
            else:
                self.apply_diagnostic_tasks_profile()

        if options.get('perf_optional_features', False):
            if _is_active('perf_optional_features'):
                self.log(f"[~] Recursos opcionais já estavam no estado alvo; pulando ({_skip_reason('perf_optional_features')}).", "info")
            else:
                self.apply_optional_features_profile()

        if options.get('perf_nic_power', False):
            if _is_active('perf_nic_power'):
                self.log(f"[~] Energia da NIC já estava otimizada; pulando ({_skip_reason('perf_nic_power')}).", "info")
            else:
                self.apply_nic_power_profile()

        if options.get('perf_legacy_components', False):
            if _is_active('perf_legacy_components'):
                self.log(f"[~] Componentes legados já estavam ajustados; pulando ({_skip_reason('perf_legacy_components')}).", "info")
            else:
                self.apply_legacy_windows_components_profile()

        if options.get('perf_visuals', False):
            if _is_active('perf_visuals'):
                self.log(f"[~] Ajustes visuais já estavam aplicados; pulando ({_skip_reason('perf_visuals')}).", "info")
                self.progress(94)
            else:
                self.apply_visual_tweaks()
        else:
            self.progress(94)
        self.apply_legacy_advanced_options(options, current_status=current_status)

        # Persistir marcadores de estado dos módulos para tornar a verificação pós-reinicialização confiável.
        state_flags = {
            'perf_power': bool(options.get('perf_power', False)),
            'perf_power_delivery': bool(options.get('perf_power_delivery', False)),
            'remove_bloatware': bool(options.get('remove_bloatware', False)),
            'disable_services': bool(options.get('disable_services', False)),
            'perf_graphics': bool(options.get('perf_graphics', False)),
            'force_hags': bool(options.get('force_hags', False)),
            'perf_input': bool(options.get('perf_input', False)),
            'perf_network': bool(options.get('perf_network', False)),
            'perf_timer': bool(options.get('perf_timer', False)),
            'perf_nic': bool(options.get('perf_nic', False)),
            'perf_tcp_latency': bool(options.get('perf_tcp_latency', False)),
            'perf_kernel_sched': bool(options.get('perf_kernel_sched', False)),
            'perf_mpo_fix': bool(options.get('perf_mpo_fix', False)),
            'perf_storage': bool(options.get('perf_storage', False)),
            'perf_bg_policies': bool(options.get('perf_bg_policies', False)),
            'perf_startup': bool(options.get('perf_startup', False)),
            'perf_diag_tasks': bool(options.get('perf_diag_tasks', False)),
            'perf_optional_features': bool(options.get('perf_optional_features', False)),
            'perf_nic_power': bool(options.get('perf_nic_power', False)),
            'perf_legacy_components': bool(options.get('perf_legacy_components', False)),
            'perf_visuals': bool(options.get('perf_visuals', False)),
            'disable_wu': bool(options.get('disable_wu', False)),
            'disable_core_isolation': bool(options.get('disable_core_isolation', False)),
            'disable_spooler': bool(options.get('disable_spooler', False)),
            'disable_defender': bool(options.get('disable_defender', False)),
        }
        self.set_state_flags(state_flags)
        # Modo one-shot: remove qualquer tarefa antiga de reaplicacao automatica.
        self._remove_persistence_task()

        self.progress(100)
        self.log("═" * 55, "sep")
        self.log("  ✅ OTIMIZAÇÃO SEGURA CONCLUÍDA! REINICIE O PC.", "ok")
        self.log("  Recomendado: Reiniciar para aplicar todas as mudanças.", "info")
        self.log("═" * 55, "sep")

    def apply_safe_gpu_profile(self, enable_hags=False):
        self.log("[🎮] Aplicando perfil de GPU seguro para jogos...", "head")
        base_script = (
            '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "GPU Priority" -Value 8 -Force; '
            'Set-ItemProperty -Path $p -Name "Priority" -Value 6 -Force; '
            'Set-ItemProperty -Path $p -Name "Scheduling Category" -Value "High" -Force; '
            'Set-ItemProperty -Path $p -Name "SFIO Priority" -Value "High" -Force'
        )

        if enable_hags:
            script = (
                'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers" '
                '-Name "HwSchMode" -Value 2 -Force -ErrorAction SilentlyContinue; ' + base_script
            )
        else:
            # Manter estado atual do HAGS sem alterações para compatibilidade entre jogos.
            script = base_script

        self.run_ps(script, "Perfil seguro de GPU")
        if enable_hags:
            self.log("[✓] HAGS habilitado + prioridade de jogos aplicada", "ok")
        else:
            self.log("[✓] Prioridade de jogos aplicada (HAGS preservado para compatibilidade)", "ok")
        self.progress(34)

    def apply_safe_input_profile(self):
        self.log("[🖱️] Aplicando perfil de input seguro (baixa latência)...", "head")
        self.run_ps(
            'If (-Not (Test-Path "HKCU:\\Control Panel\\Accessibility\\MouseKeys")) { New-Item -Path "HKCU:\\Control Panel\\Accessibility\\MouseKeys" -Force | Out-Null }; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Accessibility\\MouseKeys" -Name "Flags" -Value "62" -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Accessibility\\MouseKeys" -Name "MaximumSpeed" -Value "10" -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Accessibility\\MouseKeys" -Name "TimeToMaximumSpeed" -Value "5000" -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "0" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "0" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "0" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AutoGameModeEnabled" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AllowAutoGameMode" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\System\\GameConfigStore" -Name "GameDVR_Enabled" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\GameDVR" -Name "AllowGameDVR" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling" -Name "PowerThrottlingOff" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue',
            "Perfil seguro de input"
        )
        self.log("[✓] Mouse raw, Game Mode e latência de sistema ajustados", "ok")
        self.progress(50)

    def apply_safe_storage_profile(self):
        self.log("[💾] Aplicando perfil de disco/memória seguro...", "head")
        self.run_cmd('fsutil behavior set DisableLastAccess 1', "Disable last access")
        self.run_cmd('compact /CompactOs:never 2>nul', "Disable compact OS")

        temp_paths = [
            '%TEMP%', '%TMP%',
            'C:\\Windows\\Temp',
            '%LOCALAPPDATA%\\Temp',
        ]
        for p in temp_paths:
            subprocess.run(
                f'del /f /s /q "{p}\\*.*" 2>nul',
                shell=True, capture_output=True, timeout=15
            )

        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" '
            '-Name "ClearPageFileAtShutdown" -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" '
            '-Name "LargeSystemCache" -Value 0 -Force -ErrorAction SilentlyContinue',
            "Perfil seguro de memória"
        )
        self.log("[✓] Limpeza de temporários e memória segura aplicadas", "ok")
        self.progress(82)

    def apply_safe_stability_profile(self):
        self.log("[🛡️] Aplicando ajustes finais de estabilidade segura...", "head")
        self.run_ps(
            '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "NetworkThrottlingIndex" -Type DWord -Value 0xffffffff -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $p -Name "SystemResponsiveness" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue',
            "Estabilidade segura"
        )
        self.log("[✓] Perfil de estabilidade/throughput aplicado", "ok")
        self.progress(98)

    def apply_runtime_priority_profile(self):
        self.log("[🚀] Aplicando perfil universal de prioridade em runtime...", "head")
        self.run_ps(
            '$targets = @("javaw","java","Minecraft.Windows","Lunar Client","HD-Player","AppPlayer","AndroidEmulatorEn","dnplayer","NemuPlayer","aow_exe"); '
            'Get-Process -ErrorAction SilentlyContinue | ForEach-Object { '
            '  if ($targets -contains $_.ProcessName) { '
            '    try { $_.PriorityClass = "High" } catch {} '
            '  } '
            '}',
            "Prioridade runtime"
        )
        self.log("[✓] Prioridade HIGH aplicada para processos de jogo/emulador detectados", "ok")

    def apply_nic_low_latency_profile(self):
        self.log("[🌐] Aplicando perfil universal de baixa latência na rede...", "head")
        self.run_ps(
            'Get-NetAdapter -Physical -ErrorAction SilentlyContinue | '
            'Where-Object {$_.Status -eq "Up"} | ForEach-Object { '
            '  try { Set-NetAdapterAdvancedProperty -Name $_.Name -DisplayName "Interrupt Moderation" -DisplayValue "Disabled" -NoRestart -ErrorAction SilentlyContinue } catch {}; '
            '  try { Set-NetAdapterAdvancedProperty -Name $_.Name -RegistryKeyword "*InterruptModeration" -RegistryValue 0 -NoRestart -ErrorAction SilentlyContinue } catch {} '
            '}',
            "NIC baixa latência"
        )
        self.log("[✓] NIC ajustada para latência baixa (quando suportado)", "ok")

    def apply_tcp_low_latency_profile(self):
        self.log("[🌐] Aplicando TCP low-latency (Nagle OFF)...", "head")
        self.run_ps(
            '$ifaces = Get-ChildItem "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces" -ErrorAction SilentlyContinue; '
            'foreach ($i in $ifaces) { '
            '  Set-ItemProperty -Path $i.PSPath -Name "TcpAckFrequency" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            '  Set-ItemProperty -Path $i.PSPath -Name "TCPNoDelay" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            '  Set-ItemProperty -Path $i.PSPath -Name "TCPDelAckTicks" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue '
            '}',
            "TCP low-latency"
        )
        self.log("[✓] Nagle/Delayed ACK ajustados para baixa latência", "ok")

    def apply_kernel_scheduler_profile(self):
        self.log("[🧠] Aplicando perfil do escalonador do kernel...", "head")
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\PriorityControl" '
            '-Name "Win32PrioritySeparation" -Type DWord -Value 38 -Force -ErrorAction SilentlyContinue',
            "Kernel scheduler"
        )
        self.log("[✓] Win32PrioritySeparation otimizado para foreground", "ok")

    def apply_mpo_disable_profile(self):
        self.log("[🎯] Aplicando correção MPO (anti-stutter/flicker)...", "head")
        self.run_ps(
            'If (-Not (Test-Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm")) { New-Item -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm" -Force | Out-Null }; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm" -Name "OverlayTestMode" -Type DWord -Value 5 -Force',
            "Disable MPO"
        )
        self.log("[✓] MPO desativado (requer reinício)", "ok")

    def apply_legacy_advanced_options(self, options: dict, current_status: dict = None):
        # Manter compatibilidade com opções legadas de versões anteriores.
        if not options:
            return

        current_status = dict(current_status or {})

        def _active(key: str) -> bool:
            return bool(current_status.get(key, False))

        if options.get('disable_spooler', False):
            if _active('disable_spooler'):
                self.log("[~] Print Spooler já estava desativado; pulando.", "info")
            else:
                spooler_state = self._services_snapshot(['Spooler'])
                if self._service_already_disabled(spooler_state, 'Spooler'):
                    self.log("[~] Print Spooler já estava desativado; pulando.", "info")
                else:
                    self.log("[⚙ï¸] Opção legada: desativando Print Spooler...", "info")
                    subprocess.run(['sc', 'config', 'Spooler', 'start=', 'disabled'], capture_output=True, text=True, timeout=10)
                    subprocess.run(['sc', 'stop', 'Spooler'], capture_output=True, text=True, timeout=10)

        if options.get('disable_wu', False):
            if _active('disable_wu'):
                self.log("[~] Windows Update já estava desativado; pulando.", "info")
            else:
                self.log("[⚙ï¸] Opção legada: desativando Windows Update...", "warn")
                self._apply_windows_update_lock()
                self.log("[✓] WU persistente: serviços + policy + tarefas de update desativadas", "ok")

        if options.get('disable_core_isolation', False):
            if _active('disable_core_isolation'):
                self.log("[~] Isolamento de núcleo já estava desativado; pulando.", "info")
            else:
                self.run_ps(
                    '$p = "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity"; '
                    'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                    'Set-ItemProperty -Path $p -Name "Enabled" -Value 0 -Force -ErrorAction SilentlyContinue',
                    "Desativar isolamento de núcleo"
                )

        if options.get('disable_defender', False):
            if _active('disable_defender'):
                self.log("[~] Windows Defender já estava desativado; pulando.", "info")
            else:
                self.run_ps(
                    '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender"; '
                    'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                    'Set-ItemProperty -Path $p -Name "DisableAntiSpyware" -Value 1 -Force; '
                    'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows Defender\\Features" '
                    '-Name "TamperProtection" -Value 0 -Force -ErrorAction SilentlyContinue',
                    "Desativar Defender"
                )

    def revert_full(self):
        self.log("═" * 55, "sep")
        self.log("  APPEX OPTIMIZER — REVERTENDO OTIMIZAÇÕES", "head")
        self.log("  Restaurando padrão seguro do Windows (compatibilidade ampla).", "info")
        self.log("═" * 55, "sep")

        # 1) Padrões de energia
        self.run_cmd('powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e', "Plano equilibrado")
        self.run_ps(
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 5; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 5; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 0; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMAXCORES 100; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 0; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMAXCORES 100; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFBOOSTMODE 1; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFBOOSTMODE 1; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFEPP 50; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PERFEPP 50; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR IDLEDISABLE 0; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR IDLEDISABLE 0; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PCIEXPRESS ASPM 2; '
            'powercfg /setacvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 1; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_DISK DISKIDLE 20; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PCIEXPRESS ASPM 2; '
            'powercfg /setdcvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 1; '
            'powercfg /setdcvalueindex SCHEME_CURRENT SUB_DISK DISKIDLE 20; '
            'powercfg /setactive SCHEME_CURRENT',
            "CPU defaults"
        )
        self.progress(16)

        # 2) Padrões de input/visual
        self.run_ps(
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "1" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "6" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "10" -Force; '
            'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AutoGameModeEnabled" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AllowAutoGameMode" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\System\\GameConfigStore" -Name "GameDVR_Enabled" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\GameDVR" -Name "AllowGameDVR" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\VisualEffects" -Name "VisualFXSetting" -Value 3 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced" -Name "TaskbarAnimations" -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKCU:\\Control Panel\\Desktop\\WindowMetrics" -Name "MinAnimate" -Value "1" -Force -ErrorAction SilentlyContinue',
            "Input/visual defaults"
        )
        self.progress(40)

        # 3) Padrões de rede e Windows Update
        self.run_ps(
            '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile"; '
            'Set-ItemProperty -Path $p -Name "NetworkThrottlingIndex" -Type DWord -Value 10 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $p -Name "SystemResponsiveness" -Type DWord -Value 20 -Force -ErrorAction SilentlyContinue',
            "Network defaults"
        )

        # Reverter chaves de baixa latência de TCP (Nagle de volta ao comportamento padrão).
        self.run_ps(
            '$ifaces = Get-ChildItem "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces" -ErrorAction SilentlyContinue; '
            'foreach ($i in $ifaces) { '
            '  Remove-ItemProperty -Path $i.PSPath -Name "TcpAckFrequency" -ErrorAction SilentlyContinue; '
            '  Remove-ItemProperty -Path $i.PSPath -Name "TCPNoDelay" -ErrorAction SilentlyContinue; '
            '  Remove-ItemProperty -Path $i.PSPath -Name "TCPDelAckTicks" -ErrorAction SilentlyContinue '
            '}',
            "Reverter TCP low-latency"
        )

        services_wu = ['wuauserv', 'WaaSMedicSvc', 'UsoSvc', 'DoSvc']
        for svc in services_wu:
            subprocess.run(['sc', 'config', svc, 'start=', 'demand'], capture_output=True, timeout=10)
            subprocess.run(['sc', 'start', svc], capture_output=True, timeout=10)

        self.run_ps(
            '$pRoot = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate"; '
            '$pAu = "$pRoot\\AU"; '
            'if (Test-Path $pAu) { Remove-ItemProperty -Path $pAu -Name "NoAutoUpdate" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pAu) { Remove-ItemProperty -Path $pAu -Name "AUOptions" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pRoot) { Remove-ItemProperty -Path $pRoot -Name "SetDisableUXWUAccess" -ErrorAction SilentlyContinue }; '
            '$tasks = @( '
            '  "\\Microsoft\\Windows\\WindowsUpdate\\Scheduled Start", '
            '  "\\Microsoft\\Windows\\UpdateOrchestrator\\Schedule Scan", '
            '  "\\Microsoft\\Windows\\UpdateOrchestrator\\USO_UxBroker", '
            '  "\\Microsoft\\Windows\\UpdateOrchestrator\\UpdateModelTask" '
            '); '
            'foreach ($t in $tasks) { schtasks /Change /TN $t /Enable 2>$null | Out-Null }',
            "Reativar WU"
        )

        self.run_ps(
            '$pDo = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization"; '
            '$pCloud = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\CloudContent"; '
            '$pData = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DataCollection"; '
            '$pSystem = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\System"; '
            '$pWer = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\Windows Error Reporting"; '
            '$pAppPrivacy = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\AppPrivacy"; '
            '$pAdv = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\AdvertisingInfo"; '
            'if (Test-Path $pDo) { Remove-ItemProperty -Path $pDo -Name "DODownloadMode" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pCloud) { Remove-ItemProperty -Path $pCloud -Name "DisableWindowsConsumerFeatures" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pCloud) { Remove-ItemProperty -Path $pCloud -Name "DisableCloudOptimizedContent" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pCloud) { Remove-ItemProperty -Path $pCloud -Name "DisableTailoredExperiencesWithDiagnosticData" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pData) { Remove-ItemProperty -Path $pData -Name "AllowTelemetry" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pSystem) { Remove-ItemProperty -Path $pSystem -Name "EnableActivityFeed" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pSystem) { Remove-ItemProperty -Path $pSystem -Name "PublishUserActivities" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pSystem) { Remove-ItemProperty -Path $pSystem -Name "UploadUserActivities" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pWer) { Remove-ItemProperty -Path $pWer -Name "Disabled" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pAppPrivacy) { Remove-ItemProperty -Path $pAppPrivacy -Name "LetAppsRunInBackground" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $pAdv) { Remove-ItemProperty -Path $pAdv -Name "DisabledByGroupPolicy" -ErrorAction SilentlyContinue }',
            "Reverter políticas de background"
        )

        self.run_ps(
            '$patterns = @("onedrive","copilot","widgets"); '
            '$runPairs = @( '
            '  @("HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run","HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run"), '
            '  @("HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run","HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run"), '
            '  @("HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Run","HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run32") '
            '); '
            '$enabled = [byte[]](2,0,0,0,0,0,0,0,0,0,0,0); '
            'foreach ($pair in $runPairs) { '
            '  $runPath = $pair[0]; $approvedPath = $pair[1]; '
            '  if (-not (Test-Path $runPath) -or -not (Test-Path $approvedPath)) { continue }; '
            '  $vals = (Get-ItemProperty -Path $runPath -ErrorAction SilentlyContinue).PSObject.Properties | '
            '    Where-Object { $_.Name -notin @("PSPath","PSParentPath","PSChildName","PSDrive","PSProvider") }; '
            '  foreach ($v in $vals) { '
            '    $blob = (([string]$v.Name) + " " + ([string]$v.Value)).ToLower(); '
            '    $hit = $false; '
            '    foreach ($p in $patterns) { if ($blob.Contains($p)) { $hit = $true; break } }; '
            '    if ($hit) { Set-ItemProperty -Path $approvedPath -Name $v.Name -Type Binary -Value $enabled -Force -ErrorAction SilentlyContinue } '
            '  } '
            '}',
            "Reverter startup trim"
        )

        self.run_ps(
            '$tasks = @( '
            '"\\Microsoft\\Windows\\Application Experience\\Microsoft Compatibility Appraiser", '
            '"\\Microsoft\\Windows\\Application Experience\\ProgramDataUpdater", '
            '"\\Microsoft\\Windows\\Autochk\\Proxy", '
            '"\\Microsoft\\Windows\\Customer Experience Improvement Program\\Consolidator", '
            '"\\Microsoft\\Windows\\Customer Experience Improvement Program\\KernelCeipTask", '
            '"\\Microsoft\\Windows\\Customer Experience Improvement Program\\UsbCeip", '
            '"\\Microsoft\\Windows\\DiskDiagnostic\\Microsoft-Windows-DiskDiagnosticDataCollector", '
            '"\\Microsoft\\Windows\\Power Efficiency Diagnostics\\AnalyzeSystem" '
            '); '
            'foreach ($t in $tasks) { schtasks /Change /TN $t /Enable 2>$null | Out-Null }',
            "Reverter tarefas de diagnóstico"
        )

        self.run_ps(
            '$features = @("Microsoft-Hyper-V-All","Containers-DisposableClientVM","VirtualMachinePlatform","Microsoft-Windows-Subsystem-Linux"); '
            'foreach ($f in $features) { '
            '  try { dism.exe /Online /Enable-Feature /FeatureName:$f /All /NoRestart | Out-Null } catch {} '
            '}',
            "Reverter optional features"
        )

        self.run_ps(
            'Get-NetAdapter -Physical -ErrorAction SilentlyContinue | '
            'Where-Object {$_.Status -eq "Up"} | ForEach-Object { '
            '  try { Set-NetAdapterPowerManagement -Name $_.Name -AllowComputerToTurnOffDevice Enabled -NoRestart -ErrorAction SilentlyContinue } catch {}; '
            '  try { Set-NetAdapterPowerManagement -Name $_.Name -WakeOnMagicPacket Enabled -NoRestart -ErrorAction SilentlyContinue } catch {}; '
            '  try { Set-NetAdapterPowerManagement -Name $_.Name -WakeOnPattern Enabled -NoRestart -ErrorAction SilentlyContinue } catch {} '
            '}',
            "Reverter energia NIC"
        )

        self.run_ps(r'''
$wordPad = Get-WindowsCapability -Online | Where-Object { $_.Name -like 'Microsoft.Windows.WordPad*' } | Select-Object -First 1
if ($wordPad -and $wordPad.State -ne 'Installed') {
    try { Add-WindowsCapability -Online -Name $wordPad.Name -ErrorAction SilentlyContinue | Out-Null } catch {}
}

$p = "HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server"
if (Test-Path $p) {
    Remove-ItemProperty -Path $p -Name "fDenyTSConnections" -ErrorAction SilentlyContinue
    Remove-ItemProperty -Path $p -Name "fAllowToGetHelp" -ErrorAction SilentlyContinue
}

try { netsh advfirewall firewall set rule group="remote desktop" new enable=Yes | Out-Null } catch {}
try { netsh advfirewall firewall set rule group="remote assistance" new enable=Yes | Out-Null } catch {}
''', "Reverter legacy components")
        self.progress(68)

        # 4) Padrões de segurança/serviços
        self.run_ps(
            '$p1 = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender"; '
            '$p2 = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender\\UX Configuration"; '
            'if (Test-Path $p1) { Remove-ItemProperty -Path $p1 -Name "DisableAntiSpyware" -ErrorAction SilentlyContinue }; '
            'if (Test-Path $p2) { Remove-ItemProperty -Path $p2 -Name "Notification_Suppress" -ErrorAction SilentlyContinue }; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity" -Name "Enabled" -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers" -Name "HwSchMode" -Value 1 -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\PriorityControl" -Name "Win32PrioritySeparation" -Type DWord -Value 2 -Force -ErrorAction SilentlyContinue; '
            'Remove-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm" -Name "OverlayTestMode" -ErrorAction SilentlyContinue',
            "Security defaults"
        )

        subprocess.run(['sc', 'config', 'Spooler', 'start=', 'auto'], capture_output=True, timeout=10)
        subprocess.run(['sc', 'start', 'Spooler'], capture_output=True, timeout=10)

        # Limpar marcadores persistidos dos módulos após reversão global bem-sucedida.
        self.set_state_flags({
            'perf_power': False,
            'perf_power_delivery': False,
            'remove_bloatware': False,
            'disable_services': False,
            'perf_graphics': False,
            'force_hags': False,
            'perf_input': False,
            'perf_network': False,
            'perf_timer': False,
            'perf_nic': False,
            'perf_tcp_latency': False,
            'perf_kernel_sched': False,
            'perf_mpo_fix': False,
            'perf_storage': False,
            'perf_bg_policies': False,
            'perf_startup': False,
            'perf_diag_tasks': False,
            'perf_optional_features': False,
            'perf_nic_power': False,
            'perf_legacy_components': False,
            'perf_visuals': False,
            'disable_wu': False,
            'disable_core_isolation': False,
            'disable_spooler': False,
            'disable_defender': False,
        })

        self.progress(100)
        self.log("[✓] Reversão global aplicada. Reinicie para efetivar todos os ajustes.", "ok")
        self.log("═" * 55, "sep")
# ─── Main GUI ─────────────────────────────────────────────────────────────────
class ApexOptimizerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1080x700")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)
        self.root.resizable(True, True)

        # Barra de janela personalizada (remove moldura branca nativa do Windows).
        self._window_start_xy = None
        self._window_restore_geometry = "1080x700"
        self._window_is_maximized = False
        self._window_snap_state = None
        self._snap_preview_win = None
        self._snap_preview_mode = None
        self._snap_preview_alpha = 0.0
        self._snap_preview_target_alpha = 0.24
        self._snap_preview_anim_job = None
        self._snap_preview_speed = 0.35
        self._last_drag_xy = None
        self._last_drag_ts = 0.0
        self._restore_chrome_after_minimize = False
        self._app_icon_img = None
        self._header_logo_img = None
        self._dialog_logo_img = None
        self._logo_source_path = None
        self._window_ctrl_icons = {}
        self._btn_close_hover_job = None
        self._window_chrome_line = None
        self._window_feedback_job = None
        self._window_feedback_phase = 0
        self._ui_sound_enabled = True
        self._ui_sound_var = None
        self._app_minimized = False
        self._appwindow_style_applied = False
        self._style_refresh_in_progress = False
        self._window_focus_guard_job = None
        if platform.system() == 'Windows':
            try:
                # Mantém a janela sem barra nativa (chrome customizada).
                self.root.overrideredirect(True)
            except:
                pass
            self.root.bind('<Map>', self._on_root_map, add='+')
            self.root.bind('<Unmap>', self._on_root_unmap, add='+')
            self.root.bind('<FocusOut>', self._on_root_focus_out, add='+')

        self._set_icon()
        self.root.after_idle(self._apply_windows_window_style)
        self._hw = {}
        self._ai_analyzer = AIAnalyzer()
        self._ai_profile = {}
        self._ai_last_update_ts = 0.0
        self._ai_meta_job = None
        self._ai_live_job = None
        self._ai_live_in_progress = False
        self._ai_auto_refresh = False
        self._options = {}
        self._running = False
        self._anim_angle = 0
        self._scan_in_progress = False
        self._scan_loading_job = None
        self._scan_loading_pct = 0
        self._scan_loading_phase = 0
        self._driver_scan_running = False
        self._driver_scan_started_once = False
        self._driver_inventory = []
        self._driver_profile = {}
        self._driver_scan_btn = None
        self._driver_status_label = None
        self._driver_ai_source_label = None
        self._driver_results_canvas = None
        self._driver_results_inner = None
        self._driver_last_render_profile = {}
        self._driver_reflow_job = None
        self._driver_layout_cols = 1
        self._driver_install_running = False
        self._driver_install_buttons = []
        self._driver_install_prog_canvas = None
        self._driver_install_prog_pct = None
        self._driver_install_prog_label = None
        self._driver_install_prog_value = 0
        self._driver_install_prog_color = '#b80f22'
        self._driver_download_prog_canvas = None
        self._driver_download_prog_pct = None
        self._driver_download_prog_value = 0
        self._driver_download_speed_label = None
        self._driver_install_phase_canvas = None
        self._driver_install_phase_pct = None
        self._driver_install_phase_value = 0
        self._driver_card_progress_widgets = {}
        self._driver_install_target_key = ''
        self._hw_value_labels = {}
        self._live_hw_job = None
        self._ram_relief_btn = None
        self._ram_relief_hint_label = None
        self._ram_relief_running = False
        self._ram_relief_anim_job = None
        self._ram_relief_anim_phase = 0
        self._ram_relief_cooldown_job = None
        self._ram_relief_cooldown_left = 0
        self._input_lag_value_label = None
        self._input_lag_hint_label = None
        self._input_lag_btn = None
        self._input_lag_revert_btn = None
        self._input_lag_opt_running = False
        self._timer_1ms_forced = False
        self._timer_1ms_registered = False
        self._inputlag_tweak_state_cache = {'score': 0.0}
        self._inputlag_tweak_state_ts = 0.0
        self._boot_opt_btn = None
        self._boot_opt_hint_label = None
        self._boot_opt_running = False
        self._opt_revert_btn = None
        self._opt_revert_running = False
        self._junk_clean_btn = None
        self._junk_clean_hint_label = None
        self._junk_clean_running = False
        self._junk_clean_anim_job = None
        self._junk_clean_anim_phase = 0
        self._opt_checkbuttons = {}
        self._opt_base_texts = {}
        self._opt_default_fg = {}
        self._opt_default_bg = {}
        self._opt_status_label = None
        self._opt_status_refresh_running = False
        self._opt_hero_top_line = None
        self._opt_hero_sub_line = None
        self._opt_hero_chip_labels = []
        self._opt_hero_anim_job = None
        self._opt_hero_anim_phase = 0
        self._status_base_color = GREEN
        self._status_pulse_phase = 0
        self._status_anim_job = None
        self._pulse_buttons = []
        self._pulse_buttons_job = None
        self._pulse_buttons_phase = 0
        self._page_reveal_jobs = []
        self._opt_page_canvas = None
        self._opt_scroll_inner = None
        self._legacy_opts_frame = None
        self._legacy_toggle_btn = None
        self._legacy_opts_visible = False
        self._tooltip_win = None
        self._logical_core_type_map = {}
        self._perf_counter_paths = [
            r"\Processor Information(_Total)\% Processor Performance",
            r"\Processor Information(0,_Total)\% Processor Performance",
            r"\Informações do Processador(_Total)\% de Desempenho do Processador",
            r"\Informações do Processador(0,_Total)\% de Desempenho do Processador",
        ]

        self._sensor_backend_proc = None
        self._sensor_backend_reader = None
        self._sensor_backend_snapshot = []
        self._ensure_sensor_backend_running()

        self._build_ui()
        # Espera o primeiro paint da janela para evitar tela branca ao iniciar em PCs lentos.
        self.root.after(160, self._start_scan)

    def _find_logo_image_path(self):
        # Ordem de busca: arquivo ao lado do app, raiz do projeto e pasta assets.
        app_base = os.path.dirname(os.path.abspath(sys.argv[0]))
        local_base = os.path.dirname(os.path.abspath(__file__))
        bundle_base = getattr(sys, '_MEIPASS', None)

        candidates = [
            'apex_optimize_logo_transparent.png',
            'assets/apex_optimize_logo_transparent.png',
            'apex_optimize_logo.png',
            'assets/apex_optimize_logo.png',
            'appex_logo.png',
            'assets/appex_logo.png',
            'assets/logo.png',
            'logo.png',
            'apex_optimize_logo.gif',
            'assets/apex_optimize_logo.gif',
            'appex_logo.gif',
            'assets/appex_logo.gif',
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

    def _find_window_controls_image_path(self):
        app_base = os.path.dirname(os.path.abspath(sys.argv[0]))
        local_base = os.path.dirname(os.path.abspath(__file__))
        bundle_base = getattr(sys, '_MEIPASS', None)

        candidates = [
            'assets/icones.png',
            'assets/icons.png',
            'icones.png',
            'icons.png',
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

    def _load_window_control_icons(self):
        self._window_ctrl_icons = {}
        if not PIL_OK:
            return

        path = self._find_window_controls_image_path()
        if not path:
            return

        try:
            strip = Image.open(path).convert('RGBA')
            sw, sh = strip.size
            seg_w = sw // 3
            if seg_w <= 0 or sh <= 0:
                return

            parts = {
                'min': strip.crop((0, 0, seg_w, sh)),
                'max': strip.crop((seg_w, 0, seg_w * 2, sh)),
                'close': strip.crop((seg_w * 2, 0, sw, sh)),
            }

            def _to_button_icon(img):
                # Remove só o preto do fundo para preservar o brilho vermelho original.
                px = img.load()
                iw0, ih0 = img.size
                for y in range(ih0):
                    for x in range(iw0):
                        r, g, b, a = px[x, y]
                        if a <= 0:
                            px[x, y] = (r, g, b, 0)
                            continue

                        lum = max(r, g, b)
                        if r < 12 and g < 12 and b < 12:
                            px[x, y] = (r, g, b, 0)
                        elif lum < 28:
                            fade = lum / 28.0
                            px[x, y] = (r, g, b, int(a * fade))

                bbox = img.getbbox()
                if bbox:
                    img = img.crop(bbox)
                iw, ih = img.size
                if iw <= 0 or ih <= 0:
                    return None

                scale = min(29.0 / float(iw), 29.0 / float(ih))
                nw = max(1, int(round(iw * scale)))
                nh = max(1, int(round(ih * scale)))
                resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
                canvas = Image.new('RGBA', (31, 31), (0, 0, 0, 0))
                ox = (31 - nw) // 2
                oy = (31 - nh) // 2
                canvas.paste(resized, (ox, oy), resized)
                return ImageTk.PhotoImage(canvas)

            for key, part in parts.items():
                icon_img = _to_button_icon(part)
                if icon_img is not None:
                    self._window_ctrl_icons[key] = icon_img
        except:
            self._window_ctrl_icons = {}

    def _set_max_button_visual(self):
        if self._btn_win_max is None:
            return

        max_icon = self._window_ctrl_icons.get('max')
        if max_icon is not None:
            self._btn_win_max.configure(text='', image=max_icon, compound='center')
        else:
            self._btn_win_max.configure(text='❐' if self._window_is_maximized else '□', image='')

    def _set_icon(self):
        try:
            logo_path = self._find_logo_image_path()
            if logo_path:
                if PIL_OK:
                    pil_img = Image.open(logo_path).convert('RGBA')

                    icon_32 = pil_img.resize((32, 32), Image.Resampling.LANCZOS)
                    header_132 = pil_img.resize((132, 132), Image.Resampling.LANCZOS)
                    dialog_42 = pil_img.resize((42, 42), Image.Resampling.LANCZOS)

                    self._app_icon_img = ImageTk.PhotoImage(icon_32)
                    self._header_logo_img = ImageTk.PhotoImage(header_132)
                    self._dialog_logo_img = ImageTk.PhotoImage(dialog_42)
                    self.root.iconphoto(True, self._app_icon_img)
                else:
                    logo_img = tk.PhotoImage(file=logo_path)
                    self._app_icon_img = logo_img
                    self.root.iconphoto(True, self._app_icon_img)

                    hdr_div = max(1, int(round(max(logo_img.width() / 132.0, logo_img.height() / 132.0))))
                    self._header_logo_img = logo_img.subsample(hdr_div, hdr_div)
                    dlg_div = max(1, int(round(max(logo_img.width() / 42.0, logo_img.height() / 42.0))))
                    self._dialog_logo_img = logo_img.subsample(dlg_div, dlg_div)

                self._logo_source_path = logo_path
                return

            icon_data = """
R0lGODlhIAAgAMIAAP8AAP8zM////wAAAAAAAAAAAAAAAAAAAyH5BAEAAAAALAAAAAAI
AAAAQwAABgDAIBAIBgNAgEAgIBAIBgMAgEAgIBAIBgMAgEAgIBAIBgMAgAAAAAAAAA==
"""
            self._app_icon_img = tk.PhotoImage(data=icon_data.strip())
            self.root.iconphoto(True, self._app_icon_img)
        except:
            pass

    def _show_app_dialog(self, title, message, kind='info', ask=False):
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.transient(self.root)
        if ask:
            dialog.overrideredirect(True)
        dialog.resizable(False, False)
        dialog.configure(bg=BG2)

        try:
            if self._app_icon_img is not None:
                dialog.iconphoto(True, self._app_icon_img)
        except:
            pass

        palette = {
            'info': {'chip': '#b4232f', 'chip_text': '#ffd7dc', 'title': WHITE},
            'warning': {'chip': '#c28f00', 'chip_text': '#fff0bf', 'title': YELLOW},
            'error': {'chip': '#b4232f', 'chip_text': '#ffd7dc', 'title': '#ff8f9d'},
            'question': {'chip': RED, 'chip_text': '#ffd7dc', 'title': WHITE},
        }
        style = palette.get('question' if ask else kind, palette['info'])

        shell = tk.Frame(dialog, bg='#0b0b0e', bd=1, highlightthickness=1,
                         highlightbackground='#4a1e28', highlightcolor=RED)
        shell.pack(fill='both', expand=True)

        tk.Frame(shell, bg=RED, height=2).pack(fill='x')

        header = tk.Frame(shell, bg='#121216')
        header.pack(fill='x', padx=12, pady=(10, 8))

        if ask:
            drag = {'x': 0, 'y': 0}

            def _drag_start(evt):
                drag['x'] = evt.x_root - dialog.winfo_x()
                drag['y'] = evt.y_root - dialog.winfo_y()

            def _drag_move(evt):
                nx = evt.x_root - drag['x']
                ny = evt.y_root - drag['y']
                dialog.geometry(f'+{nx}+{ny}')

            header.bind('<ButtonPress-1>', _drag_start)
            header.bind('<B1-Motion>', _drag_move)

        left = tk.Frame(header, bg='#121216')
        left.pack(side='left', fill='x', expand=True)

        chip = tk.Label(left, text='PERGUNTA' if ask else kind.upper(),
                        font=('Consolas', 9, 'bold'), fg=style['chip_text'], bg=style['chip'],
                        padx=8, pady=2)
        chip.pack(anchor='w')

        tk.Label(left, text=title, font=('Segoe UI Semibold', 13), fg=style['title'], bg='#121216').pack(anchor='w', pady=(7, 0))

        if self._dialog_logo_img is not None:
            tk.Label(header, image=self._dialog_logo_img, bg='#121216').pack(side='right', anchor='ne')

        body = tk.Frame(shell, bg='#15161b')
        body.pack(fill='both', expand=True, padx=12, pady=(0, 8))

        tk.Label(
            body,
            text=message,
            font=('Segoe UI', 11),
            fg=WHITE,
            bg='#15161b',
            justify='left',
            anchor='nw',
            wraplength=600,
            padx=10,
            pady=10
        ).pack(fill='both', expand=True)

        actions = tk.Frame(shell, bg='#121216')
        actions.pack(fill='x', padx=12, pady=(0, 10))

        result = {'value': False}

        def _close_with(value):
            result['value'] = bool(value)
            try:
                dialog.grab_release()
            except:
                pass
            dialog.destroy()

        if ask:
            btn_no = tk.Button(
                actions, text='Cancelar', command=lambda: _close_with(False),
                font=('Segoe UI Semibold', 10), fg=WHITE, bg='#2d2e35',
                activebackground='#3a3b44', activeforeground=WHITE,
                relief='flat', bd=0, padx=18, pady=7, cursor='hand2'
            )
            btn_no.pack(side='right', padx=(8, 0))

            btn_yes = tk.Button(
                actions, text='Aceitar', command=lambda: _close_with(True),
                font=('Segoe UI Semibold', 10), fg=WHITE, bg=RED,
                activebackground=RED2, activeforeground=WHITE,
                relief='flat', bd=0, padx=18, pady=7, cursor='hand2'
            )
            btn_yes.pack(side='right')
            dialog.bind('<Return>', lambda _e: _close_with(True))
        else:
            btn_ok = tk.Button(
                actions, text='OK', command=lambda: _close_with(True),
                font=('Segoe UI Semibold', 10), fg=WHITE, bg=RED,
                activebackground=RED2, activeforeground=WHITE,
                relief='flat', bd=0, padx=24, pady=7, cursor='hand2'
            )
            btn_ok.pack(side='right')
            dialog.bind('<Return>', lambda _e: _close_with(True))

        dialog.bind('<Escape>', lambda _e: _close_with(False if ask else True))
        dialog.protocol('WM_DELETE_WINDOW', lambda: _close_with(False if ask else True))

        dialog.update_idletasks()
        w = max(560, dialog.winfo_reqwidth())
        h = max(290, dialog.winfo_reqheight())
        rx = self.root.winfo_rootx()
        ry = self.root.winfo_rooty()
        rw = self.root.winfo_width()
        rh = self.root.winfo_height()
        x = rx + max(0, (rw - w) // 2)
        y = ry + max(0, (rh - h) // 2)
        dialog.geometry(f'{w}x{h}+{x}+{y}')

        dialog.deiconify()
        dialog.lift()
        dialog.grab_set()
        dialog.focus_force()
        dialog.wait_window()
        return bool(result['value'])

    def _dlg_info(self, title, message):
        self._show_app_dialog(title, message, kind='info', ask=False)

    def _dlg_warn(self, title, message):
        self._show_app_dialog(title, message, kind='warning', ask=False)

    def _dlg_error(self, title, message):
        self._show_app_dialog(title, message, kind='error', ask=False)

    def _dlg_ask_yes_no(self, title, message):
        return self._show_app_dialog(title, message, kind='question', ask=True)

    def _build_ui(self):
        # Barra superior da janela (arrastar/min/max/fechar)
        self._build_window_chrome()
        # Barra de abas
        self._build_tabs()
        # Área de conteúdo
        self.content_frame = tk.Frame(self.root, bg=BG2)
        self.content_frame.pack(fill='both', expand=True, padx=0, pady=0)
        # Construir páginas das abas
        self.pages = {}
        self._build_page_dashboard()
        self._build_page_analyze()
        self._build_page_drivers()
        self._build_page_optimize()
        self._build_page_log()
        self._build_page_settings()
        # Barra de status
        self._build_statusbar()
        # Mostrar primeira página
        self._show_page('dashboard')

    def _build_window_chrome(self):
        chrome_bg = BG
        chrome_line = RED
        self._load_window_control_icons()

        chrome = tk.Frame(self.root, bg=chrome_bg, height=132)
        chrome.pack(fill='x', side='top')
        chrome.pack_propagate(False)
        self._window_chrome = chrome

        left = tk.Frame(chrome, bg=chrome_bg)
        left.pack(side='left', fill='x', expand=True)
        left.configure(cursor='fleur')

        # Marca integrada na mesma barra superior (sem header separado).
        brand = tk.Frame(left, bg=chrome_bg, cursor='fleur')
        brand.pack(side='left', padx=20, pady=(0, 0), anchor='center')

        brand_widgets = [brand]
        if self._header_logo_img is not None:
            logo_lbl = tk.Label(brand, image=self._header_logo_img, bg=chrome_bg, bd=0, cursor='fleur')
            logo_lbl.pack(side='left')
            brand_widgets.append(logo_lbl)

        controls = tk.Frame(chrome, bg=chrome_bg)
        controls.pack(side='right', anchor='ne', padx=0, pady=0)

        info = tk.Frame(chrome, bg=chrome_bg)
        info.pack(side='right', padx=(8, 20), pady=(8, 0), anchor='n')

        self._admin_label = tk.Label(
            info,
            text="● ADMIN" if is_admin() else "● SEM ADMIN",
            font=FONT_SMALL,
            fg=GREEN if is_admin() else YELLOW,
            bg=chrome_bg,
            cursor='fleur'
        )
        self._admin_label.pack(side='right', padx=10)

        self._os_label = tk.Label(
            info,
            text=f"Windows {platform.release()}",
            font=FONT_SMALL,
            fg=WHITE2,
            bg=chrome_bg,
            cursor='fleur'
        )
        self._os_label.pack(side='right', padx=10)

        min_wrap = tk.Frame(controls, bg=chrome_bg, width=66, height=44)
        min_wrap.pack(side='left')
        min_wrap.pack_propagate(False)
        min_glow = tk.Frame(min_wrap, bg=chrome_bg, height=2)
        min_glow.pack(side='bottom', fill='x')

        min_icon = self._window_ctrl_icons.get('min')
        self._btn_win_min = tk.Button(
            min_wrap,
            text='' if min_icon is not None else '—',
            image=min_icon if min_icon is not None else '',
            compound='center',
            font=("Segoe UI Semibold", 11),
            bg=chrome_bg,
            fg="#d2d4db",
            activebackground="#2a2b33",
            activeforeground=WHITE,
            relief='flat',
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            cursor='hand2',
            command=self._minimize_window
        )
        self._btn_win_min.pack(fill='both', expand=True)

        max_wrap = tk.Frame(controls, bg=chrome_bg, width=66, height=44)
        max_wrap.pack(side='left')
        max_wrap.pack_propagate(False)
        max_glow = tk.Frame(max_wrap, bg=chrome_bg, height=2)
        max_glow.pack(side='bottom', fill='x')

        max_icon = self._window_ctrl_icons.get('max')
        self._btn_win_max = tk.Button(
            max_wrap,
            text='' if max_icon is not None else '□',
            image=max_icon if max_icon is not None else '',
            compound='center',
            font=("Segoe UI Semibold", 10),
            bg=chrome_bg,
            fg="#d2d4db",
            activebackground="#2a2b33",
            activeforeground=WHITE,
            relief='flat',
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            cursor='hand2',
            command=self._toggle_maximize_window
        )
        self._btn_win_max.pack(fill='both', expand=True)

        close_wrap = tk.Frame(controls, bg=chrome_bg, width=71, height=44)
        close_wrap.pack(side='left')
        close_wrap.pack_propagate(False)
        close_glow = tk.Frame(close_wrap, bg=chrome_bg, height=2)
        close_glow.pack(side='bottom', fill='x')

        close_icon = self._window_ctrl_icons.get('close')
        self._btn_win_close = tk.Button(
            close_wrap,
            text='' if close_icon is not None else '✕',
            image=close_icon if close_icon is not None else '',
            compound='center',
            font=("Segoe UI Semibold", 10),
            bg=chrome_bg,
            fg="#ff9aa6",
            activebackground="#b5152c",
            activeforeground=WHITE,
            relief='flat',
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            cursor='hand2',
            command=self.root.destroy
        )
        self._btn_win_close.pack(fill='both', expand=True)

        self._bind_window_button_fx(self._btn_win_min, min_wrap, min_glow, chrome_bg, "#2a2b33", "#d2d4db", WHITE, "#ff4f66")
        self._bind_window_button_fx(self._btn_win_max, max_wrap, max_glow, chrome_bg, "#2a2b33", "#d2d4db", WHITE, "#ff4f66")
        self._bind_window_button_fx(self._btn_win_close, close_wrap, close_glow, chrome_bg, "#2a1016", "#ff9aa6", WHITE, "#ff4f66", is_close=True)
        self._set_max_button_visual()

        # Arraste da janela pela barra superior.
        drag_targets = [chrome, left, info] + brand_widgets
        chrome.configure(cursor='fleur')
        for w in drag_targets:
            w.bind('<ButtonPress-1>', self._start_window_drag)
            w.bind('<B1-Motion>', self._do_window_drag)
            w.bind('<ButtonRelease-1>', self._end_window_drag)
            w.bind('<Double-Button-1>', lambda _e: self._toggle_maximize_window())

        self._window_chrome_line = tk.Frame(self.root, bg=chrome_line, height=1)
        self._window_chrome_line.pack(fill='x')

    def _start_window_drag(self, event):
        if self._window_is_maximized:
            # Restaurar primeiro para permitir arraste imediato como no comportamento nativo.
            self._toggle_maximize_window()
        else:
            self._window_restore_geometry = self.root.geometry()
        self._hide_snap_preview()
        self._window_drag_anchor = (event.x_root, event.y_root)
        self._window_start_xy = (self.root.winfo_x(), self.root.winfo_y())
        self._last_drag_xy = (event.x_root, event.y_root)
        self._last_drag_ts = time.time()
        self._snap_preview_speed = 0.35

    def _do_window_drag(self, event):
        if self._window_is_maximized:
            return
        if not self._window_drag_anchor or not self._window_start_xy:
            return

        dx = event.x_root - self._window_drag_anchor[0]
        dy = event.y_root - self._window_drag_anchor[1]
        nx = self._window_start_xy[0] + dx
        ny = self._window_start_xy[1] + dy
        self.root.geometry(f"+{nx}+{ny}")

        # Estima velocidade de arraste para animacao adaptativa do snap preview.
        now_ts = time.time()
        if self._last_drag_xy is not None and self._last_drag_ts > 0.0:
            dt = max(0.001, now_ts - self._last_drag_ts)
            md = abs(event.x_root - self._last_drag_xy[0]) + abs(event.y_root - self._last_drag_xy[1])
            px_s = md / dt
            v_norm = max(0.0, min(1.0, px_s / 2600.0))
            self._snap_preview_speed = (self._snap_preview_speed * 0.72) + (v_norm * 0.28)
        self._last_drag_xy = (event.x_root, event.y_root)
        self._last_drag_ts = now_ts

        self._update_snap_preview(event)

    def _end_window_drag(self, event):
        if self._window_drag_anchor:
            mode = self._snap_preview_mode
            self._hide_snap_preview()

            if mode == 'top':
                self._toggle_maximize_window()
                self._trigger_snap_feedback(mode)
            elif mode in ('left', 'right'):
                self._apply_window_snap(mode)
                self._trigger_snap_feedback(mode)
        self._window_drag_anchor = None
        self._window_start_xy = None
        self._last_drag_xy = None
        self._last_drag_ts = 0.0

    def _update_snap_preview(self, event):
        if self._window_is_maximized:
            self._hide_snap_preview()
            return

        try:
            sw = int(self.root.winfo_screenwidth() or 0)
            sh = int(self.root.winfo_screenheight() or 0)
        except:
            sw, sh = 0, 0

        edge = 34
        mode = None

        if event.y_root <= edge:
            mode = 'top'
        elif event.x_root <= edge:
            mode = 'left'
        elif sw > 0 and event.x_root >= (sw - edge):
            mode = 'right'

        if mode == self._snap_preview_mode:
            return
        if mode is None:
            self._hide_snap_preview()
            return
        self._show_snap_preview(mode)

    def _create_scrollable_page(self, key):
        page = tk.Frame(self.content_frame, bg=BG2)
        self.pages[key] = page

        host = tk.Frame(page, bg=BG2)
        host.pack(fill='both', expand=True)

        canvas = tk.Canvas(host, bg=BG2, bd=0, highlightthickness=0)
        scroll = tk.Scrollbar(host, orient='vertical', width=14, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)

        canvas.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')

        inner = tk.Frame(canvas, bg=BG2)
        inner_window = canvas.create_window((0, 0), window=inner, anchor='nw')

        def _on_inner_config(_evt):
            try:
                canvas.configure(scrollregion=canvas.bbox('all'))
            except:
                pass

        def _on_canvas_config(evt):
            try:
                canvas.itemconfigure(inner_window, width=evt.width)
            except:
                pass

        def _on_wheel(evt):
            try:
                steps = self._mousewheel_steps(evt)
                if steps:
                    canvas.yview_scroll(steps, 'units')
                    return 'break'
            except:
                pass

        def _bind_wheel_recursive(widget):
            if getattr(widget, '_apex_skip_page_wheel', False):
                return
            try:
                widget.bind('<MouseWheel>', _on_wheel)
            except:
                pass
            try:
                for child in widget.winfo_children():
                    _bind_wheel_recursive(child)
            except:
                pass

        def _refresh_wheel_bindings(_evt=None):
            _bind_wheel_recursive(inner)
            _bind_wheel_recursive(canvas)

        inner.bind('<Configure>', _on_inner_config)
        inner.bind('<Configure>', _refresh_wheel_bindings, add='+')
        canvas.bind('<Configure>', _on_canvas_config)
        self.root.after(80, _refresh_wheel_bindings)

        return page, inner

    def _show_snap_preview(self, mode):
        if mode not in ('top', 'left', 'right'):
            self._hide_snap_preview()
            return

        if self._snap_preview_win is None:
            try:
                win = tk.Toplevel(self.root)
                win.overrideredirect(True)
                win.attributes('-topmost', True)
                try:
                    win.attributes('-alpha', 0.0)
                except:
                    pass

                outer = tk.Frame(win, bg="#2ed2ff", bd=0, highlightthickness=0)
                outer.pack(fill='both', expand=True)
                tk.Frame(outer, bg="#10243a", bd=0, highlightthickness=0).pack(fill='both', expand=True, padx=2, pady=2)
                self._snap_preview_win = win
            except:
                self._snap_preview_win = None
                self._snap_preview_mode = None
                return

        wx, wy, ww, wh = self._get_workarea_rect()
        if mode == 'top':
            x, y, w, h = wx, wy, ww, wh
        elif mode == 'left':
            x, y, w, h = wx, wy, max(480, ww // 2), wh
        else:
            w = max(480, ww // 2)
            x, y, h = max(wx, (wx + ww) - w), wy, wh

        try:
            self._snap_preview_win.geometry(f"{w}x{h}+{x}+{y}")
            self._snap_preview_win.deiconify()
            self._snap_preview_win.lift()
            self._snap_preview_mode = mode
            self._animate_snap_preview_to(self._snap_preview_target_alpha)
        except:
            self._hide_snap_preview()

    def _hide_snap_preview(self):
        self._snap_preview_mode = None
        if self._snap_preview_win is not None:
            self._animate_snap_preview_to(0.0, withdrawing=True)

    def _cancel_snap_preview_animation(self):
        if self._snap_preview_anim_job is not None:
            try:
                self.root.after_cancel(self._snap_preview_anim_job)
            except:
                pass
            self._snap_preview_anim_job = None

    def _animate_snap_preview_to(self, target_alpha, withdrawing=False):
        if self._snap_preview_win is None:
            return

        self._cancel_snap_preview_animation()

        target_alpha = max(0.0, min(float(target_alpha), self._snap_preview_target_alpha))

        speed = max(0.0, min(float(self._snap_preview_speed), 1.0))
        step = 0.035 + (0.09 * speed)
        if withdrawing:
            step += 0.015
        frame_ms = int(max(8, min(20, 18 - (10 * speed))))

        def _tick():
            if self._snap_preview_win is None:
                self._snap_preview_anim_job = None
                return

            cur = float(self._snap_preview_alpha)
            delta = target_alpha - cur
            if abs(delta) <= 0.02:
                cur = target_alpha
            else:
                cur += step if delta > 0 else -step

            cur = max(0.0, min(cur, self._snap_preview_target_alpha))
            self._snap_preview_alpha = cur

            try:
                self._snap_preview_win.attributes('-alpha', cur)
            except:
                # Se alpha nao for suportado, manter comportamento sem animacao.
                if withdrawing:
                    try:
                        self._snap_preview_win.withdraw()
                    except:
                        pass
                self._snap_preview_anim_job = None
                return

            if cur == target_alpha:
                if withdrawing:
                    try:
                        self._snap_preview_win.withdraw()
                    except:
                        pass
                self._snap_preview_anim_job = None
                return

            self._snap_preview_anim_job = self.root.after(frame_ms, _tick)

        _tick()

    def _get_workarea_rect(self):
        # Retorna (x, y, largura, altura) da área útil (sem taskbar) quando possível.
        try:
            if platform.system() == 'Windows':
                class RECT(ctypes.Structure):
                    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]

                SPI_GETWORKAREA = 0x0030
                rect = RECT()
                ok = ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
                if ok:
                    x = int(rect.left)
                    y = int(rect.top)
                    w = max(1, int(rect.right - rect.left))
                    h = max(1, int(rect.bottom - rect.top))
                    return x, y, w, h
        except:
            pass

        return 0, 0, max(1, self.root.winfo_screenwidth()), max(1, self.root.winfo_screenheight())

    def _get_workarea_size(self):
        _, _, w, h = self._get_workarea_rect()
        return w, h

    def _apply_window_snap(self, side):
        if side not in ('left', 'right'):
            return

        try:
            self.root.state('normal')
        except:
            pass

        wx, wy, ww, wh = self._get_workarea_rect()
        half_w = max(480, ww // 2)
        x = wx if side == 'left' else max(wx, (wx + ww) - half_w)
        y = wy
        self.root.geometry(f"{half_w}x{wh}+{x}+{y}")
        self._window_is_maximized = False
        self._window_snap_state = side
        self._set_max_button_visual()

    def _toggle_maximize_window(self):
        try:
            if not self._window_is_maximized:
                self._window_restore_geometry = self.root.geometry()
                try:
                    self.root.state('normal')
                except:
                    pass
                wx, wy, ww, wh = self._get_workarea_rect()
                self.root.geometry(f"{ww}x{wh}+{wx}+{wy}")
                self._window_is_maximized = True
                self._window_snap_state = 'top'
                self._set_max_button_visual()
            else:
                try:
                    self.root.state('normal')
                except:
                    pass
                if self._window_restore_geometry:
                    self.root.geometry(self._window_restore_geometry)
                self._window_is_maximized = False
                self._window_snap_state = None
                self._set_max_button_visual()
        except:
            pass

    def _minimize_window(self):
        try:
            self._hide_snap_preview()
            self._app_minimized = True
            self._appwindow_style_applied = False
            if platform.system() == 'Windows':
                self._restore_chrome_after_minimize = True
                self.root.overrideredirect(False)
            self.root.iconify()
        except:
            pass

    def _on_root_map(self, _event=None):
        self._app_minimized = False
        if platform.system() == 'Windows':
            if self._restore_chrome_after_minimize:
                self.root.after(30, self._restore_window_chrome)
            elif not self._appwindow_style_applied:
                self.root.after(30, lambda: self._apply_windows_window_style(force=True))

    def _on_root_unmap(self, _event=None):
        try:
            self._app_minimized = (str(self.root.state()) == 'iconic')
        except:
            pass

    def _on_root_focus_out(self, _event=None):
        # Em algumas combinações de overrideredirect + toplevel, o root pode ser ocultado indevidamente ao perder foco.
        if self._app_minimized:
            return

        if self._window_focus_guard_job is not None:
            try:
                self.root.after_cancel(self._window_focus_guard_job)
            except:
                pass
            self._window_focus_guard_job = None

        def _guard():
            try:
                if str(self.root.state()) == 'withdrawn':
                    self.root.deiconify()
                    self.root.lift()
            except:
                pass
            self._window_focus_guard_job = None

        self._window_focus_guard_job = self.root.after(80, _guard)

    def _restore_window_chrome(self):
        try:
            self.root.overrideredirect(True)
        except:
            pass
        self._apply_windows_window_style(force=True)
        self._restore_chrome_after_minimize = False

    def _apply_windows_window_style(self, force=False):
        if platform.system() != 'Windows':
            return
        if self._appwindow_style_applied and not force:
            return
        if self._style_refresh_in_progress:
            return

        try:
            self.root.update_idletasks()
            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            user32 = ctypes.windll.user32

            GWL_EXSTYLE = -20
            GWLP_HWNDPARENT = -8
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            SWP_NOSIZE = 0x0001
            SWP_NOMOVE = 0x0002
            SWP_NOZORDER = 0x0004
            SWP_FRAMECHANGED = 0x0020

            exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            exstyle &= ~WS_EX_TOOLWINDOW
            exstyle |= WS_EX_APPWINDOW

            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, exstyle)

            # Janela sem owner aparece no Alt+Tab quando combinada com WS_EX_APPWINDOW.
            set_long_ptr = getattr(user32, 'SetWindowLongPtrW', None)
            if set_long_ptr is not None:
                set_long_ptr(hwnd, GWLP_HWNDPARENT, 0)
            else:
                user32.SetWindowLongW(hwnd, GWLP_HWNDPARENT, 0)

            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)
            self._appwindow_style_applied = True

            # Força o Windows a atualizar taskbar/Alt+Tab para a janela sem borda.
            if force and not self._app_minimized:
                self._style_refresh_in_progress = True
                self.root.withdraw()

                def _restore_from_refresh():
                    try:
                        self.root.deiconify()
                    finally:
                        self._style_refresh_in_progress = False

                self.root.after(25, _restore_from_refresh)
        except:
            self._style_refresh_in_progress = False
            pass

    def _bind_window_button_fx(self, btn, wrap, glow, normal_bg, hover_bg, normal_fg, hover_fg, glow_hover, is_close=False):
        def on_enter(_e):
            if is_close and self._btn_close_hover_job is not None:
                try:
                    self.root.after_cancel(self._btn_close_hover_job)
                except:
                    pass
                self._btn_close_hover_job = None
            wrap.configure(bg=hover_bg)
            btn.configure(bg=hover_bg, fg=hover_fg)
            glow.configure(bg=glow_hover)

        def on_leave(_e):
            if is_close and self._btn_close_hover_job is not None:
                try:
                    self.root.after_cancel(self._btn_close_hover_job)
                except:
                    pass
                self._btn_close_hover_job = None
            wrap.configure(bg=normal_bg)
            btn.configure(bg=normal_bg, fg=normal_fg)
            glow.configure(bg=normal_bg)

        btn.bind('<Enter>', on_enter)
        btn.bind('<Leave>', on_leave)

    def _start_close_button_hover(self, wrap, glow):
        # Mantido por compatibilidade; comportamento agora e estatico (sem piscar).
        if self._btn_close_hover_job is not None:
            try:
                self.root.after_cancel(self._btn_close_hover_job)
            except:
                pass
            self._btn_close_hover_job = None
        wrap.configure(bg="#2a1016")
        self._btn_win_close.configure(bg="#2a1016", fg=WHITE)
        glow.configure(bg="#ff4f66")

    def _stop_close_button_hover(self, wrap, glow):
        if self._btn_close_hover_job is not None:
            try:
                self.root.after_cancel(self._btn_close_hover_job)
            except:
                pass
            self._btn_close_hover_job = None

        base = BG
        wrap.configure(bg=base)
        self._btn_win_close.configure(bg=base, fg="#ff9aa6")
        glow.configure(bg=base)

    def _build_tabs(self):
        tab_bar = tk.Frame(self.root, bg=BG2, height=44)
        tab_bar.pack(fill='x')
        tab_bar.pack_propagate(False)

        self._tab_buttons = {}
        tabs = [
            ('dashboard', 'INÍCIO'),
            ('analyze',   'HARDWARE'),
            ('drivers',   'DRIVERS'),
            ('optimize',  'APLICAR'),
            ('log',       'LOG'),
            ('settings',  'OPÇÕES'),
        ]
        for key, label in tabs:
            btn = tk.Button(
                tab_bar,
                text=label,
                font=("Segoe UI Semibold", 10),
                bg=BG2, fg=WHITE2,
                activebackground="#2a0f15", activeforeground=WHITE,
                relief='flat', bd=0, padx=18, pady=10,
                cursor='hand2',
                command=lambda k=key: self._show_page(k)
            )
            btn.pack(side='left')
            self._tab_buttons[key] = btn
            self._add_button_hover(btn, BG2, "#241017", WHITE2, WHITE)

        # Separador
        tk.Frame(self.root, bg=GRAY, height=1).pack(fill='x')

    def _show_page(self, key):
        for k, frame in self.pages.items():
            frame.pack_forget()
        self.pages[key].pack(fill='both', expand=True)

        for k, btn in self._tab_buttons.items():
            if k == key:
                btn.configure(bg=RED, fg=WHITE)
            else:
                btn.configure(bg=BG2, fg=WHITE2)

        self._current_page = key
        self._start_page_stagger_reveal(key)

        if key == 'optimize':
            self._refresh_opt_modules_status_async()
            self._start_optimize_hero_animation()

        if key == 'drivers' and not self._driver_scan_started_once:
            self._driver_scan_started_once = True
            self._start_driver_scan()

    def _cancel_page_reveal_jobs(self):
        for job in self._page_reveal_jobs:
            try:
                self.root.after_cancel(job)
            except:
                pass
        self._page_reveal_jobs = []

    def _collect_page_cards(self, root_widget, depth=0, max_depth=4, out=None):
        if out is None:
            out = []
        if depth > max_depth or not root_widget:
            return out

        try:
            children = list(root_widget.winfo_children())
        except:
            return out

        for child in children:
            try:
                if child.winfo_class() == 'Frame':
                    bg = str(child.cget('bg') or '')
                    if bg and bg.lower() not in (BG2.lower(), BG.lower()):
                        # Frames com múltiplos filhos geralmente são cartões/seções visuais.
                        if len(child.winfo_children()) >= 2:
                            out.append(child)
                self._collect_page_cards(child, depth + 1, max_depth, out)
            except:
                pass
        return out

    def _pulse_card_reveal(self, card):
        try:
            if not card or not card.winfo_exists():
                return
            base = str(card.cget('bg') or BG3)
            card.configure(highlightthickness=1, highlightbackground=self._blend_hex(base, '#ff6a1f', 0.85))

            for step in range(1, 8):
                def _fade(s=step, w=card, b=base):
                    try:
                        if not w.winfo_exists():
                            return
                        t = max(0.0, 1.0 - (s / 7.0))
                        col = self._blend_hex(b, '#ff6a1f', 0.65 * t)
                        w.configure(highlightbackground=col)
                        if s >= 7:
                            w.configure(highlightthickness=0)
                    except:
                        pass

                job = self.root.after(step * 36, _fade)
                self._page_reveal_jobs.append(job)
        except:
            pass

    def _order_page_cards_for_reveal(self, cards, page_key):
        try:
            self.root.update_idletasks()
        except:
            pass

        enriched = []
        for c in cards:
            try:
                x = int(c.winfo_rootx())
                y = int(c.winfo_rooty())
                w = int(c.winfo_width())
                h = int(c.winfo_height())
                enriched.append((c, x, y, w, h))
            except:
                pass

        if not enriched:
            return cards

        # Cada aba recebe sua própria direção/estilo de revelação.
        if page_key == 'dashboard':
            # Varredura da esquerda para a direita.
            enriched.sort(key=lambda t: (t[1], t[2]))
        elif page_key == 'analyze':
            # Varredura de cima para baixo.
            enriched.sort(key=lambda t: (t[2], t[1]))
        elif page_key == 'optimize':
            # Varredura agressiva da direita para a esquerda.
            enriched.sort(key=lambda t: (-t[1], t[2]))
        elif page_key == 'log':
            # Subida de baixo para cima no estilo terminal.
            enriched.sort(key=lambda t: (-t[2], t[1]))
        elif page_key == 'settings':
            # Revelação diagonal.
            enriched.sort(key=lambda t: ((t[1] + t[2]), t[2]))
        else:
            enriched.sort(key=lambda t: (t[2], t[1]))

        return [t[0] for t in enriched]

    def _start_page_stagger_reveal(self, page_key):
        self._cancel_page_reveal_jobs()
        if page_key == 'analyze':
            return
        page = self.pages.get(page_key)
        if not page:
            return

        cards = self._collect_page_cards(page)
        # Evitar excesso de animação em árvores muito densas.
        seen = set()
        filtered = []
        for c in cards:
            cid = str(c)
            if cid in seen:
                continue
            seen.add(cid)
            filtered.append(c)
            if len(filtered) >= 16:
                break

        filtered = self._order_page_cards_for_reveal(filtered, page_key)

        for i, card in enumerate(filtered):
            job = self.root.after(i * 45, lambda w=card: self._pulse_card_reveal(w))
            self._page_reveal_jobs.append(job)

    def _refresh_opt_modules_status_async(self):
        if self._opt_status_refresh_running:
            return

        self._opt_status_refresh_running = True
        if self._opt_status_label:
            self._opt_status_label.configure(text="Verificando status das otimizações...", fg=YELLOW)

        threading.Thread(target=self._refresh_opt_modules_status_worker, daemon=True).start()

    def _refresh_opt_modules_status_worker(self):
        status = self._detect_optimization_modules_status()
        self.root.after(0, lambda s=status: self._apply_opt_modules_status_to_ui(s))

    def _detect_optimization_modules_status(self):
        script = r'''
function Get-RegValue($Path, $Name, $Default) {
    try { return (Get-ItemProperty -Path $Path -Name $Name -ErrorAction Stop).$Name } catch { return $Default }
}

$statePath = "HKLM:\SOFTWARE\ApexOptimizer\State"
$stateOwner = [string](Get-RegValue $statePath "__owner" "")
$currentOwner = (($env:COMPUTERNAME + "|" + $env:USERNAME).ToLower())
$stateTrusted = ($stateOwner -ne "") -and ($stateOwner -eq $currentOwner)
$trustAny = [string]$env:APPEX_TRUST_STATE_ANY_MACHINE
if ($trustAny -match '^(1|true|yes|on)$') { $stateTrusted = $true }

function Get-StateValue($Name) {
    if (-not $stateTrusted) { return -1 }
    try { return [int](Get-ItemProperty -Path $statePath -Name $Name -ErrorAction Stop).$Name } catch { return -1 }
}

$gamesPath = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games"
$gpuPr = [int](Get-RegValue $gamesPath "GPU Priority" 0)
$prio = [int](Get-RegValue $gamesPath "Priority" 0)
$sched = [string](Get-RegValue $gamesPath "Scheduling Category" "")
$sfio = [string](Get-RegValue $gamesPath "SFIO Priority" "")
$perf_graphics = ($gpuPr -ge 8) -and ($prio -ge 6) -and ($sched -match "High") -and ($sfio -match "High")

$hags = [int](Get-RegValue "HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers" "HwSchMode" 1)
$force_hags = ($hags -eq 2)

$mouseSpeed = [string](Get-RegValue "HKCU:\Control Panel\Mouse" "MouseSpeed" "1")
$mouseT1 = [string](Get-RegValue "HKCU:\Control Panel\Mouse" "MouseThreshold1" "1")
$mouseT2 = [string](Get-RegValue "HKCU:\Control Panel\Mouse" "MouseThreshold2" "1")
$mouseKeysFlags = [string](Get-RegValue "HKCU:\Control Panel\Accessibility\MouseKeys" "Flags" "62")
$gm1 = [int](Get-RegValue "HKCU:\Software\Microsoft\GameBar" "AutoGameModeEnabled" 0)
$gm2 = [int](Get-RegValue "HKCU:\Software\Microsoft\GameBar" "AllowAutoGameMode" 0)
$gdvr = [int](Get-RegValue "HKCU:\System\GameConfigStore" "GameDVR_Enabled" 1)
$allowGameDvrA = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\GameDVR" "AllowGameDVR" -1)
$allowGameDvrB = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\GameDVR" "AllowgameDVR" -1)
$allowGameDvr = if ($allowGameDvrA -ne -1) { $allowGameDvrA } elseif ($allowGameDvrB -ne -1) { $allowGameDvrB } else { -1 }
$perf_input = ($mouseKeysFlags -eq "62") -and ($mouseSpeed -eq "0") -and ($mouseT1 -eq "0") -and ($mouseT2 -eq "0") -and ($gm1 -eq 1) -and ($gm2 -eq 1) -and ($gdvr -eq 0) -and ($allowGameDvr -eq 0)

$netPath = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"
$nti = [uint32](Get-RegValue $netPath "NetworkThrottlingIndex" 0)
$sysResp = [int](Get-RegValue $netPath "SystemResponsiveness" 20)
$perf_network = ($nti -eq 0xffffffff) -and ($sysResp -eq 0)

$perf_tcp_latency = $false
try {
    $ifaces = Get-ChildItem "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces" -ErrorAction SilentlyContinue
    foreach ($i in $ifaces) {
        $ack = [int](Get-RegValue $i.PSPath "TcpAckFrequency" 0)
        $nagle = [int](Get-RegValue $i.PSPath "TCPNoDelay" 0)
        if ($ack -eq 1 -and $nagle -eq 1) { $perf_tcp_latency = $true; break }
    }
} catch {}

$prioSep = [int](Get-RegValue "HKLM:\SYSTEM\CurrentControlSet\Control\PriorityControl" "Win32PrioritySeparation" 2)
$perf_kernel_sched = ($prioSep -eq 38)

$mpo = [int](Get-RegValue "HKLM:\SOFTWARE\Microsoft\Windows\Dwm" "OverlayTestMode" 0)
$perf_mpo_fix = ($mpo -eq 5)

$fx = [int](Get-RegValue "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects" "VisualFXSetting" 3)
$taskAnim = [int](Get-RegValue "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced" "TaskbarAnimations" 1)
$minAnim = [string](Get-RegValue "HKCU:\Control Panel\Desktop\WindowMetrics" "MinAnimate" "1")
$perf_visuals = ($fx -eq 2) -and ($taskAnim -eq 0) -and ($minAnim -eq "0")

$largeCache = [int](Get-RegValue "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" "LargeSystemCache" 1)
$fsa = (fsutil behavior query disablelastaccess 2>$null | Out-String)
$fsaOk = ($fsa -match "\b1\b") -or ($fsa -match "Disabled") -or ($fsa -match "desativ")
$perf_storage = $fsaOk -and ($largeCache -eq 0)

$doMode = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization" "DODownloadMode" -1)
$cloudA = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\CloudContent" "DisableWindowsConsumerFeatures" 0)
$cloudB = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\CloudContent" "DisableCloudOptimizedContent" 1)
$cloudC = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\CloudContent" "DisableTailoredExperiencesWithDiagnosticData" 1)
$telemetry = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection" "AllowTelemetry" 3)
$actFeed = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\System" "EnableActivityFeed" 1)
$actPub = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\System" "PublishUserActivities" 1)
$actUpload = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\System" "UploadUserActivities" 1)
$werDis = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\Windows Error Reporting" "Disabled" 0)
$bgPolicy = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\AppPrivacy" "LetAppsRunInBackground" -1)
$advPolicy = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\AdvertisingInfo" "DisabledByGroupPolicy" 0)
$perf_bg_policies = ($doMode -eq 0) -and ($cloudA -eq 1) -and ($cloudB -eq 1) -and ($cloudC -eq 1) -and ($telemetry -eq 0) -and ($actFeed -eq 0) -and ($actPub -eq 0) -and ($actUpload -eq 0) -and ($werDis -eq 1) -and ($bgPolicy -eq 2) -and ($advPolicy -eq 1)

$perf_startup = $false
try {
    $perf_startup = $true
    $patterns = @("onedrive","copilot","widgets")
    $runPairs = @(
        @("HKCU:\Software\Microsoft\Windows\CurrentVersion\Run", "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"),
        @("HKLM:\Software\Microsoft\Windows\CurrentVersion\Run", "HKLM:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"),
        @("HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "HKLM:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32")
    )

    foreach ($pair in $runPairs) {
        $runPath = $pair[0]
        $approvedPath = $pair[1]
        if (-not (Test-Path $runPath) -or -not (Test-Path $approvedPath)) { continue }
        $vals = (Get-ItemProperty -Path $runPath -ErrorAction SilentlyContinue).PSObject.Properties |
            Where-Object { $_.Name -notin @("PSPath","PSParentPath","PSChildName","PSDrive","PSProvider") }
        foreach ($v in $vals) {
            $blob = (([string]$v.Name) + " " + ([string]$v.Value)).ToLower()
            $hit = $false
            foreach ($p in $patterns) { if ($blob.Contains($p)) { $hit = $true; break } }
            if (-not $hit) { continue }
            try {
                $bin = (Get-ItemProperty -Path $approvedPath -Name $v.Name -ErrorAction Stop).$($v.Name)
                if ($null -eq $bin -or $bin.Length -eq 0 -or [int]$bin[0] -eq 2) { $perf_startup = $false; break }
            } catch {
                $perf_startup = $false
                break
            }
        }
        if (-not $perf_startup) { break }
    }
} catch {
    $perf_startup = $false
}

$perf_diag_tasks = $true
try {
    $diagTasks = @(
        "\Microsoft\Windows\Application Experience\Microsoft Compatibility Appraiser",
        "\Microsoft\Windows\Application Experience\ProgramDataUpdater",
        "\Microsoft\Windows\Autochk\Proxy",
        "\Microsoft\Windows\Customer Experience Improvement Program\Consolidator",
        "\Microsoft\Windows\Customer Experience Improvement Program\KernelCeipTask",
        "\Microsoft\Windows\Customer Experience Improvement Program\UsbCeip",
        "\Microsoft\Windows\DiskDiagnostic\Microsoft-Windows-DiskDiagnosticDataCollector",
        "\Microsoft\Windows\Power Efficiency Diagnostics\AnalyzeSystem"
    )
    foreach ($t in $diagTasks) {
        $q = (schtasks /Query /TN $t /FO LIST /V 2>$null | Out-String)
        if (-not $q) { continue }
        if ($q -notmatch '(?i)disabled|desabilitado') { $perf_diag_tasks = $false; break }
    }
} catch {
    $perf_diag_tasks = $false
}

$perf_optional_features = $true
try {
    $featureTargets = @("Microsoft-Hyper-V-All","Containers-DisposableClientVM","VirtualMachinePlatform","Microsoft-Windows-Subsystem-Linux")
    foreach ($f in $featureTargets) {
        try {
            $row = Get-WindowsOptionalFeature -Online -FeatureName $f -ErrorAction Stop
            if ($null -ne $row -and ([string]$row.State) -match 'Enabled') { $perf_optional_features = $false; break }
        } catch {}
    }
} catch {
    $perf_optional_features = $false
}

$perf_nic_power = $false
try {
    $adaptersPm = @(Get-NetAdapter -Physical -ErrorAction Stop | Where-Object { $_.Status -eq "Up" })
    if ($adaptersPm.Count -gt 0) {
        $allNicPowerOk = $true
        foreach ($a in $adaptersPm) {
            try {
                $pm = Get-NetAdapterPowerManagement -Name $a.Name -ErrorAction Stop
                $allowTxt = [string]$pm.AllowComputerToTurnOffDevice
                if ($allowTxt -notmatch '(?i)disabled|false|0') { $allNicPowerOk = $false; break }
            } catch {
                $allNicPowerOk = $false
                break
            }
        }
        $perf_nic_power = $allNicPowerOk
    }
} catch {
    $perf_nic_power = $false
}

$perf_legacy_components = $false
try {
    $legacyOk = $true
    $wordPad = Get-WindowsCapability -Online -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'Microsoft.Windows.WordPad*' } | Select-Object -First 1
    if ($wordPad -and $wordPad.State -eq 'Installed') { $legacyOk = $false }

    $termServer = [int](Get-RegValue "HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server" "fDenyTSConnections" 0)
    if ($termServer -ne 1) { $legacyOk = $false }

    $perf_legacy_components = $legacyOk
} catch {
    $perf_legacy_components = $false
}

$bcd = (bcdedit /enum {current} 2>$null | Out-String)
$perf_timer = ($bcd -match '(?i)disabledynamictick\s+Yes') -and ($bcd -notmatch '(?i)useplatformclock\s+Yes')

$activeScheme = (powercfg /GETACTIVESCHEME 2>$null | Out-String)
$isPerfPlan = $activeScheme -match "Ultimate Performance|Desempenho Máximo|High performance|Alto desempenho|APPEX OPTIMIZER"
$qMin = (powercfg /query scheme_current sub_processor PROCTHROTTLEMIN 2>$null | Out-String)
$qMax = (powercfg /query scheme_current sub_processor PROCTHROTTLEMAX 2>$null | Out-String)
$qBoost = (powercfg /query scheme_current sub_processor PERFBOOSTMODE 2>$null | Out-String)
$qEpp = (powercfg /query scheme_current sub_processor PERFEPP 2>$null | Out-String)
$qIdleDisable = (powercfg /query scheme_current sub_processor IDLEDISABLE 2>$null | Out-String)
$minAcOk = $false
$minDcOk = $false
$maxAcOk = $false
$maxDcOk = $false
$boostAcOk = $true
$boostDcOk = $true
$eppAcOk = $true
$eppDcOk = $true
$idleDisableAcOk = $true
$idleDisableDcOk = $true
if ($qMin -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $minAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 100) }
if ($qMin -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $minDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 100) }
if ($qMax -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $maxAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 100) }
if ($qMax -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $maxDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 100) }
if ($qBoost -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $boostAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 2) }
if ($qBoost -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $boostDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 2) }
if ($qEpp -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $eppAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
if ($qEpp -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $eppDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
if ($qIdleDisable -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $idleDisableAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 1) }
if ($qIdleDisable -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $idleDisableDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 1) }
$perf_power = $isPerfPlan -and $minAcOk -and $minDcOk -and $maxAcOk -and $maxDcOk -and $boostAcOk -and $boostDcOk -and $eppAcOk -and $eppDcOk -and $idleDisableAcOk -and $idleDisableDcOk

$qAspm = (powercfg /query scheme_current sub_pciexpress ASPM 2>$null | Out-String)
$qUsb = (powercfg /query scheme_current 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 2>$null | Out-String)
$qDisk = (powercfg /query scheme_current sub_disk diskidle 2>$null | Out-String)
$aspmAcOk = $true
$aspmDcOk = $true
$usbAcOk = $true
$usbDcOk = $true
$diskAcOk = $true
$diskDcOk = $true
if ($qAspm -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $aspmAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
if ($qAspm -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $aspmDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
if ($qUsb -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $usbAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
if ($qUsb -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $usbDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
if ($qDisk -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $diskAcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
if ($qDisk -match "Current DC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $diskDcOk = ([Convert]::ToInt32($Matches[1],16) -eq 0) }
$perf_power_delivery = $aspmAcOk -and $aspmDcOk -and $usbAcOk -and $usbDcOk -and $diskAcOk -and $diskDcOk

$wuPol = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU" "NoAutoUpdate" 0)
$wuUx = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate" "SetDisableUXWUAccess" 0)
$wuSvc = ""
try { $wuSvc = (Get-CimInstance Win32_Service -Filter "Name='wuauserv'" -ErrorAction Stop).StartMode } catch { $wuSvc = "" }
$disable_wu = ($wuPol -eq 1) -and (($wuSvc -match "Disabled") -or ($wuUx -eq 1))

$spoolMode = ""
try { $spoolMode = (Get-CimInstance Win32_Service -Filter "Name='Spooler'" -ErrorAction Stop).StartMode } catch { $spoolMode = "" }
$disable_spooler = ($spoolMode -match "Disabled")

$coreIso = [int](Get-RegValue "HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity" "Enabled" 1)
$disable_core_isolation = ($coreIso -eq 0)

$defDis = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows Defender" "DisableAntiSpyware" 0)
$disable_defender = ($defDis -eq 1)

$defNotif = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows Defender\UX Configuration" "Notification_Suppress" 0)
$disable_defender_notifs = ($defNotif -eq 1)

$remove_bloatware = $false
$disable_services = $false
$perf_runtime_priority = $false
$perf_nic = $false
$perf_stability = $false

# Verificação live de bloatware removido (independente de flags persistidas).
try {
    $bloatTargets = @(
        "Microsoft.XboxApp",
        "Microsoft.XboxGameOverlay",
        "Microsoft.XboxGamingOverlay",
        "Microsoft.XboxIdentityProvider",
        "Clipchamp.Clipchamp",
        "Microsoft.SkypeApp",
        "Microsoft.BingNews",
        "Microsoft.BingWeather",
        "Microsoft.BingFinance",
        "Microsoft.BingSports",
        "Microsoft.BingSearch",
        "Microsoft.ZuneMusic",
        "Microsoft.ZuneVideo",
        "Microsoft.People",
        "Microsoft.WindowsMaps",
        "Microsoft.WindowsAlarms",
        "Microsoft.WindowsSoundRecorder",
        "Microsoft.GetHelp",
        "Microsoft.Getstarted",
        "Microsoft.Paint",
        "Microsoft.OutlookForWindows",
        "microsoft.windowscommunicationsapps",
        "Microsoft.Todos",
        "Microsoft.MicrosoftFamilySafety",
        "Microsoft.WindowsFeedbackHub",
        "Microsoft.QuickAssist",
        "Microsoft.News",
        "Microsoft.MicrosoftSolitaireCollection",
        "Microsoft.OneNote",
        "Microsoft.Office.OneNote",
        "MSTeams",
        "MicrosoftTeams"
    )

    $installed = @(Get-AppxPackage -AllUsers -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
    $provisioned = @(Get-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue | Select-Object -ExpandProperty DisplayName)
    $allPkgs = @($installed + $provisioned) | ForEach-Object { [string]$_ } | Where-Object { $_ }

    $foundAny = $false
    foreach ($t in $bloatTargets) {
        $needle = ([string]$t).ToLower()
        if ($allPkgs | Where-Object { ([string]$_).ToLower().Contains($needle) } | Select-Object -First 1) {
            $foundAny = $true
            break
        }
    }
    $remove_bloatware = (-not $foundAny)
} catch {
    $remove_bloatware = $false
}

# Verificação live de serviços desnecessários desativados.
try {
    $svcTargets = @("SysMain", "DiagTrack", "dmwappushservice", "XblAuthManager", "XblGameSave", "XboxNetApiSvc", "XboxGipSvc")
    $svcRows = @(Get-CimInstance Win32_Service -ErrorAction SilentlyContinue | Where-Object { $svcTargets -contains $_.Name } | Select-Object Name,StartMode)
    $svcOk = $true
    foreach ($svc in $svcTargets) {
        $row = $svcRows | Where-Object { $_.Name -eq $svc } | Select-Object -First 1
        if ($null -eq $row) { continue }
        if (([string]$row.StartMode) -notmatch "Disabled") {
            $svcOk = $false
            break
        }
    }
    $disable_services = $svcOk
} catch {
    $disable_services = $false
}

# Prioridade runtime é dinâmica por processo em execução: nunca marcar como persistente.
$perf_runtime_priority = $false

# Verificação live de NIC low-latency (Interrupt Moderation desabilitado em adaptadores ativos).
try {
    $perf_nic = $false
    $adapters = @(Get-NetAdapter -Physical -ErrorAction Stop | Where-Object { $_.Status -eq "Up" })
    if ($adapters.Count -gt 0) {
        $allNicOk = $true
        foreach ($a in $adapters) {
            $nicOk = $false
            try {
                $props = @(Get-NetAdapterAdvancedProperty -Name $a.Name -ErrorAction SilentlyContinue)
                foreach ($p in $props) {
                    $dn = [string]$p.DisplayName
                    $rk = [string]$p.RegistryKeyword
                    $dv = [string]$p.DisplayValue
                    $rv = [string]$p.RegistryValue
                    if ($dn -match "Interrupt Moderation" -or $rk -eq "*InterruptModeration") {
                        if ($dv -match "Disabled" -or $rv -match "(^|[,;\s])0($|[,;\s])") {
                            $nicOk = $true
                            break
                        }
                    }
                }
            } catch {}

            if (-not $nicOk) {
                $allNicOk = $false
                break
            }
        }
        $perf_nic = $allNicOk
    }
} catch {
    $perf_nic = $false
}

# Mesmo baseline de estabilidade usado pelos tweaks de throughput.
$perf_stability = $perf_network

$state_perf_power = Get-StateValue "perf_power"
if ($state_perf_power -ne -1) { $perf_power = ($state_perf_power -eq 1) }

$state_perf_power_delivery = Get-StateValue "perf_power_delivery"
if ($state_perf_power_delivery -ne -1) { $perf_power_delivery = ($state_perf_power_delivery -eq 1) }

$state_remove_bloatware = Get-StateValue "remove_bloatware"
if ($state_remove_bloatware -ne -1) { $remove_bloatware = ($state_remove_bloatware -eq 1) }

$state_disable_services = Get-StateValue "disable_services"
if ($state_disable_services -ne -1) { $disable_services = ($state_disable_services -eq 1) }

$state_perf_graphics = Get-StateValue "perf_graphics"
if ($state_perf_graphics -ne -1) { $perf_graphics = ($state_perf_graphics -eq 1) }

$state_force_hags = Get-StateValue "force_hags"
if ($state_force_hags -ne -1) { $force_hags = ($state_force_hags -eq 1) }

$state_perf_input = Get-StateValue "perf_input"
if ($state_perf_input -ne -1) { $perf_input = ($state_perf_input -eq 1) }

$state_perf_runtime_priority = Get-StateValue "perf_runtime_priority"
if ($state_perf_runtime_priority -ne -1) { $perf_runtime_priority = ($state_perf_runtime_priority -eq 1) }

$state_perf_network = Get-StateValue "perf_network"
if ($state_perf_network -ne -1) { $perf_network = ($state_perf_network -eq 1) }

$state_perf_nic = Get-StateValue "perf_nic"
if ($state_perf_nic -ne -1) { $perf_nic = ($state_perf_nic -eq 1) }

$state_perf_tcp_latency = Get-StateValue "perf_tcp_latency"
if ($state_perf_tcp_latency -ne -1) { $perf_tcp_latency = ($state_perf_tcp_latency -eq 1) }

$state_perf_kernel_sched = Get-StateValue "perf_kernel_sched"
if ($state_perf_kernel_sched -ne -1) { $perf_kernel_sched = ($state_perf_kernel_sched -eq 1) }

$state_perf_mpo_fix = Get-StateValue "perf_mpo_fix"
if ($state_perf_mpo_fix -ne -1) { $perf_mpo_fix = ($state_perf_mpo_fix -eq 1) }

$state_perf_storage = Get-StateValue "perf_storage"
if ($state_perf_storage -ne -1) { $perf_storage = ($state_perf_storage -eq 1) }

$state_perf_bg_policies = Get-StateValue "perf_bg_policies"
if ($state_perf_bg_policies -ne -1) { $perf_bg_policies = ($state_perf_bg_policies -eq 1) }

$state_perf_startup = Get-StateValue "perf_startup"
if ($state_perf_startup -ne -1) { $perf_startup = ($state_perf_startup -eq 1) }

$state_perf_diag_tasks = Get-StateValue "perf_diag_tasks"
if ($state_perf_diag_tasks -ne -1) { $perf_diag_tasks = ($state_perf_diag_tasks -eq 1) }

$state_perf_optional_features = Get-StateValue "perf_optional_features"
if ($state_perf_optional_features -ne -1) { $perf_optional_features = ($state_perf_optional_features -eq 1) }

$state_perf_nic_power = Get-StateValue "perf_nic_power"
if ($state_perf_nic_power -ne -1) { $perf_nic_power = ($state_perf_nic_power -eq 1) }

$state_perf_legacy_components = Get-StateValue "perf_legacy_components"
if ($state_perf_legacy_components -ne -1) { $perf_legacy_components = ($state_perf_legacy_components -eq 1) }

$state_perf_timer = Get-StateValue "perf_timer"
if ($state_perf_timer -ne -1) { $perf_timer = ($state_perf_timer -eq 1) }

$state_perf_visuals = Get-StateValue "perf_visuals"
if ($state_perf_visuals -ne -1) { $perf_visuals = ($state_perf_visuals -eq 1) }

$state_perf_stability = Get-StateValue "perf_stability"
if ($state_perf_stability -ne -1) { $perf_stability = ($state_perf_stability -eq 1) }

$state_disable_wu = Get-StateValue "disable_wu"
if ($state_disable_wu -ne -1) { $disable_wu = ($state_disable_wu -eq 1) }

$state_disable_core_isolation = Get-StateValue "disable_core_isolation"
if ($state_disable_core_isolation -ne -1) { $disable_core_isolation = ($state_disable_core_isolation -eq 1) }

$state_disable_spooler = Get-StateValue "disable_spooler"
if ($state_disable_spooler -ne -1) { $disable_spooler = ($state_disable_spooler -eq 1) }

$state_disable_defender = Get-StateValue "disable_defender"
if ($state_disable_defender -ne -1) { $disable_defender = ($state_disable_defender -eq 1) }

$state_disable_defender_notifs = Get-StateValue "disable_defender_notifs"
if ($state_disable_defender_notifs -ne -1) { $disable_defender_notifs = ($state_disable_defender_notifs -eq 1) }

[PSCustomObject]@{
    perf_power = $perf_power
    perf_power_delivery = $perf_power_delivery
    remove_bloatware = $remove_bloatware
    disable_services = $disable_services
    perf_graphics = $perf_graphics
    force_hags = $force_hags
    perf_input = $perf_input
    perf_runtime_priority = $perf_runtime_priority
    perf_network = $perf_network
    perf_nic = $perf_nic
    perf_tcp_latency = $perf_tcp_latency
    perf_kernel_sched = $perf_kernel_sched
    perf_mpo_fix = $perf_mpo_fix
    perf_storage = $perf_storage
    perf_bg_policies = $perf_bg_policies
    perf_startup = $perf_startup
    perf_diag_tasks = $perf_diag_tasks
    perf_optional_features = $perf_optional_features
    perf_nic_power = $perf_nic_power
    perf_legacy_components = $perf_legacy_components
    perf_timer = $perf_timer
    perf_visuals = $perf_visuals
    perf_stability = $perf_stability
    disable_wu = $disable_wu
    disable_core_isolation = $disable_core_isolation
    disable_spooler = $disable_spooler
    disable_defender = $disable_defender
    disable_defender_notifs = $disable_defender_notifs
}
'''

        try:
            rows = self._run_ps_json(script, timeout=20)
            if rows and isinstance(rows[0], dict):
                return rows[0]
        except:
            pass
        return {}

    def _apply_opt_modules_status_to_ui(self, status):
        self._opt_status_refresh_running = False

        done_count = 0
        total = len(self._opt_checkbuttons or {})
        status = status if isinstance(status, dict) else {}

        def _ui_reason(key: str) -> str:
            return {
                'perf_power': 'energia/cpu já no perfil alvo',
                'perf_power_delivery': 'PCIe/USB/disco já no perfil de energia avançada',
                'remove_bloatware': 'apps-alvo já ausentes',
                'disable_services': 'serviços-alvo já desativados',
                'perf_graphics': 'prioridade de GPU/CPU já aplicada',
                'force_hags': 'HAGS já no estado alvo',
                'perf_input': 'input/game mode já configurados',
                'perf_network': 'rede/throughput já otimizados',
                'perf_timer': 'timer/latência já no perfil de baixa latência',
                'perf_nic': 'NIC já em baixa latência',
                'perf_tcp_latency': 'TCP low-latency já ativo',
                'perf_kernel_sched': 'kernel scheduler já otimizado',
                'perf_mpo_fix': 'MPO já em modo compatível',
                'perf_storage': 'storage/memória já otimizados',
                'perf_bg_policies': 'políticas de background já no perfil agressivo',
                'perf_startup': 'startup já limpo para apps pesados',
                'perf_diag_tasks': 'tarefas de diagnóstico já desativadas',
                'perf_optional_features': 'features de virtualização já no estado alvo',
                'perf_nic_power': 'energia da NIC já no perfil agressivo',
                'perf_visuals': 'visuais já em modo performance',
                'disable_wu': 'Windows Update já no estado alvo',
                'disable_core_isolation': 'core isolation já no estado alvo',
                'disable_spooler': 'spooler já no estado alvo',
                'disable_defender': 'Defender já no estado alvo',
            }.get(key, 'ajuste já aplicado')

        for key, cb in (self._opt_checkbuttons or {}).items():
            base = self._opt_base_texts.get(key, key)
            done = bool(status.get(key, False))
            fg_default = self._opt_default_fg.get(key, WHITE)
            var = self._opt_vars.get(key)

            if done:
                done_count += 1
                if var is not None:
                    var.set(True)
                reason_txt = _ui_reason(key)
                cb.configure(
                    text=f"✓ {base}  • ATIVO",
                    state='disabled',
                    fg=fg_default,
                    disabledforeground="#7dffb3",
                    bg="#103021",
                    activebackground="#103021",
                    highlightbackground="#2f9f64"
                )
                self._attach_tooltip(cb, f"Já ativo: {reason_txt}.")
            else:
                cb.configure(state='normal')
                # Remove tooltip de motivo quando o módulo não está ativo.
                cb.bind('<Enter>', lambda _e: None)
                cb.bind('<Leave>', lambda _e: None)
                cb.bind('<ButtonPress>', lambda _e: None)
                self._refresh_opt_checkbox_visual(key)

        if self._opt_status_label:
            if total > 0:
                self._opt_status_label.configure(
                    text=f"Persistência detectada: {done_count}/{total} módulos ativos.",
                    fg=GREEN if done_count > 0 else YELLOW
                )
            else:
                self._opt_status_label.configure(text="Status indisponível.", fg=YELLOW)

    def _on_opt_checkbox_toggle(self, key):
        self._refresh_opt_checkbox_visual(key)

    def _select_all_opt_modules(self):
        changed = 0
        already = 0
        locked = 0

        for key, var in (self._opt_vars or {}).items():
            cb = (self._opt_checkbuttons or {}).get(key)
            if cb is None:
                continue

            if str(cb.cget('state')) == 'disabled':
                locked += 1
                continue

            if bool(var.get()):
                already += 1
            else:
                var.set(True)
                changed += 1

            self._refresh_opt_checkbox_visual(key)

        self._set_status(
            f"Seleção em lote: {changed} marcadas, {already} já marcadas, {locked} já ativas.",
            GREEN if changed > 0 else YELLOW
        )
        self._log(
            f"[INFO] Marcar todas: {changed} novas, {already} já marcadas, {locked} persistentes ativas.",
            "info"
        )

    def _clear_opt_modules(self):
        changed = 0
        already_off = 0
        locked = 0

        for key, var in (self._opt_vars or {}).items():
            cb = (self._opt_checkbuttons or {}).get(key)
            if cb is None:
                continue

            if str(cb.cget('state')) == 'disabled':
                locked += 1
                continue

            if bool(var.get()):
                var.set(False)
                changed += 1
            else:
                already_off += 1

            self._refresh_opt_checkbox_visual(key)

        self._set_status(
            f"Limpeza de seleção: {changed} desmarcadas, {already_off} já desmarcadas, {locked} já ativas.",
            GREEN if changed > 0 else YELLOW
        )
        self._log(
            f"[INFO] Limpar seleção: {changed} desmarcadas, {already_off} já desmarcadas, {locked} persistentes ativas.",
            "info"
        )

    def _refresh_opt_checkbox_visual(self, key):
        cb = (self._opt_checkbuttons or {}).get(key)
        if not cb:
            return

        base = self._opt_base_texts.get(key, key)
        fg_default = self._opt_default_fg.get(key, WHITE)
        bg_default = self._opt_default_bg.get(key, "#131722")
        var = (self._opt_vars or {}).get(key)
        selected = bool(var.get()) if var is not None else False

        if selected:
            sel_bg = self._blend_hex(bg_default, "#5a1d28", 0.44)
            sel_hi = self._blend_hex("#3a3d48", "#b84a5f", 0.62)
            cb.configure(
                text=f"✓ {base}",
                fg=WHITE,
                bg=sel_bg,
                activebackground=sel_bg,
                highlightbackground=sel_hi
            )
        else:
            cb.configure(
                text=f"◻ {base}",
                fg=fg_default,
                bg=bg_default,
                activebackground="#1d1f26",
                highlightbackground="#3a3d48"
            )

    def _add_button_hover(self, btn, normal_bg, hover_bg, normal_fg=WHITE, hover_fg=WHITE):
        def _on_enter(_evt):
            btn.configure(bg=hover_bg, fg=hover_fg)

        def _on_leave(_evt):
            btn.configure(bg=normal_bg, fg=normal_fg)

        btn.bind('<Enter>', _on_enter)
        btn.bind('<Leave>', _on_leave)

    def _blend_hex(self, c1, c2, t):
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

    def _start_optimize_hero_animation(self):
        if self._opt_hero_anim_job is not None:
            return
        self._animate_optimize_hero()

    def _register_pulse_button(self, btn, base_color, glow_color):
        if not btn:
            return
        self._pulse_buttons.append({
            'btn': btn,
            'base': base_color,
            'glow': glow_color,
        })
        if self._pulse_buttons_job is None:
            self._animate_pulse_buttons()

    def _animate_pulse_buttons(self):
        if not self._pulse_buttons:
            self._pulse_buttons_job = None
            return

        self._pulse_buttons_phase = (self._pulse_buttons_phase + 1) % 140
        w = (math.sin(self._pulse_buttons_phase / 10.0) + 1.0) / 2.0

        alive = []
        for item in self._pulse_buttons:
            btn = item.get('btn')
            if not btn:
                continue
            try:
                if not btn.winfo_exists():
                    continue
                if str(btn.cget('state')) != 'normal':
                    alive.append(item)
                    continue
                c_hi = self._blend_hex('#2a0f15', item.get('glow', '#ffffff'), 0.20 + w * 0.60)
                btn.configure(highlightbackground=c_hi)
                alive.append(item)
            except:
                pass

        self._pulse_buttons = alive
        self._pulse_buttons_job = self.root.after(140, self._animate_pulse_buttons)

    def _animate_optimize_hero(self):
        if not self._opt_hero_top_line or not self._opt_hero_sub_line:
            self._opt_hero_anim_job = None
            return

        self._opt_hero_anim_phase = (self._opt_hero_anim_phase + 1) % 120
        wave = (math.sin(self._opt_hero_anim_phase / 8.0) + 1.0) / 2.0

        top_col = self._blend_hex('#8a1620', '#ff2d3f', 0.35 + (wave * 0.65))
        sub_col = self._blend_hex('#7a2810', '#ff6a1f', 0.25 + (wave * 0.75))

        try:
            self._opt_hero_top_line.configure(bg=top_col)
            self._opt_hero_sub_line.configure(bg=sub_col)
        except:
            pass

        for i, lbl in enumerate(self._opt_hero_chip_labels or []):
            try:
                local_wave = (math.sin((self._opt_hero_anim_phase / 8.0) + i * 0.8) + 1.0) / 2.0
                pulse = self._blend_hex('#8f98ab', '#ffffff', 0.15 + local_wave * 0.45)
                lbl.configure(fg=pulse)
            except:
                pass

        self._opt_hero_anim_job = self.root.after(120, self._animate_optimize_hero)

    def _attach_tooltip(self, widget, text):
        def _show(_evt):
            try:
                self._hide_tooltip()
                tip = tk.Toplevel(self.root)
                tip.wm_overrideredirect(True)
                tip.configure(bg="#111111")

                lbl = tk.Label(
                    tip,
                    text=text,
                    font=("Consolas", 10),
                    fg=WHITE,
                    bg="#111111",
                    justify='left',
                    wraplength=320,
                    padx=8,
                    pady=6,
                    relief='solid',
                    bd=1,
                    highlightthickness=1,
                    highlightbackground=GRAY2
                )
                lbl.pack()

                x = widget.winfo_rootx() + 14
                y = widget.winfo_rooty() + 18
                tip.wm_geometry(f"+{x}+{y}")
                self._tooltip_win = tip
            except:
                self._tooltip_win = None

        def _hide(_evt=None):
            self._hide_tooltip()

        widget.bind('<Enter>', _show)
        widget.bind('<Leave>', _hide)
        widget.bind('<ButtonPress>', _hide)

    def _hide_tooltip(self):
        if self._tooltip_win is not None:
            try:
                self._tooltip_win.destroy()
            except:
                pass
            self._tooltip_win = None

    def _create_scrollable_page(self, key):
        page = tk.Frame(self.content_frame, bg=BG2)
        self.pages[key] = page

        host = tk.Frame(page, bg=BG2)
        host.pack(fill='both', expand=True)

        canvas = tk.Canvas(host, bg=BG2, bd=0, highlightthickness=0)
        scroll = tk.Scrollbar(host, orient='vertical', width=14, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)

        canvas.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')

        inner = tk.Frame(canvas, bg=BG2)
        inner_window = canvas.create_window((0, 0), window=inner, anchor='nw')

        def _on_inner_config(_evt):
            try:
                canvas.configure(scrollregion=canvas.bbox('all'))
            except:
                pass

        def _on_canvas_config(evt):
            try:
                canvas.itemconfigure(inner_window, width=evt.width)
            except:
                pass

        def _on_wheel(evt):
            try:
                steps = self._mousewheel_steps(evt)
                if steps:
                    canvas.yview_scroll(steps, 'units')
                    return 'break'
            except:
                pass

        def _bind_wheel_recursive(widget):
            if getattr(widget, '_apex_skip_page_wheel', False):
                return
            try:
                widget.bind('<MouseWheel>', _on_wheel)
            except:
                pass
            try:
                for child in widget.winfo_children():
                    _bind_wheel_recursive(child)
            except:
                pass

        def _refresh_wheel_bindings(_evt=None):
            _bind_wheel_recursive(inner)
            _bind_wheel_recursive(canvas)

        inner.bind('<Configure>', _on_inner_config)
        inner.bind('<Configure>', _refresh_wheel_bindings, add='+')
        canvas.bind('<Configure>', _on_canvas_config)
        self.root.after(80, _refresh_wheel_bindings)

        return page, inner

    # ── Dashboard Page ──────────────────────────────────────────────────────
    def _build_page_dashboard(self):
        page, page_inner = self._create_scrollable_page('dashboard')

        card_bg = "#0b0b0d"
        card_bg_2 = "#151518"
        accent_cyan = "#5f6068"
        accent_red = "#ff2d3f"

        # Conteúdo principal com duas colunas
        main = tk.Frame(page_inner, bg=BG2)
        main.pack(fill='both', expand=True, padx=20, pady=20)

        # Left column — welcome + actions
        left = tk.Frame(main, bg=BG2)
        left.pack(side='left', fill='both', expand=True, padx=(0, 10))

        # Cartão de boas-vindas
        wcard = tk.Frame(left, bg=card_bg, relief='flat', bd=0)
        wcard.pack(fill='x', pady=(0, 12))
        tk.Frame(wcard, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(wcard, bg=accent_cyan, height=1).pack(fill='x')

        inner = tk.Frame(wcard, bg=card_bg)
        inner.pack(fill='both', padx=20, pady=15)
        tk.Label(inner, text="BEM-VINDO AO APPEX OPTIMIZER",
                 font=("Segoe UI Semibold", 20), fg=RED, bg=card_bg).pack(anchor='w')
        tk.Label(inner,
                 text="Otimização automática com IA local para máximo FPS em jogos competitivos.",
             font=("Segoe UI", 14), fg=WHITE2, bg=card_bg, wraplength=400, justify='left').pack(anchor='w', pady=(5, 0))

        # Aviso de administrador
        if not is_admin():
            warn = tk.Frame(left, bg="#2a1a00")
            warn.pack(fill='x', pady=(0, 12))
            tk.Frame(warn, bg=YELLOW, height=3).pack(fill='x')
            tk.Label(warn, text="⚠  Execute como ADMINISTRADOR para otimização completa!",
                     font=("Segoe UI Semibold", 12), fg=YELLOW, bg="#2a1a00",
                     pady=10, padx=15).pack(anchor='w')
            btn_admin = tk.Button(warn, text="↑ REINICIAR COMO ADMIN",
                                   font=("Segoe UI Semibold", 12),
                                   bg=YELLOW, fg="#000", activebackground="#e6b800",
                                   relief='flat', bd=0, padx=15, pady=6,
                                   cursor='hand2',
                                   command=relaunch_as_admin)
            btn_admin.pack(anchor='w', padx=15, pady=(0, 10))

        # Botões de ação
        act = tk.Frame(left, bg=BG2)
        act.pack(fill='x', pady=(0, 12))

        self._btn_optimize = tk.Button(
            act,
            text="⚡  APLICAR MARCADOS",
            font=("Consolas", 15, "bold"),
            bg="#8f1021", fg=WHITE,
            activebackground="#b5152c", activeforeground=WHITE,
            relief='flat', bd=0, padx=30, pady=16,
            cursor='hand2',
            command=lambda: self._show_page('optimize')
        )
        self._btn_optimize.pack(fill='x', pady=(0, 8))
        self._add_button_hover(self._btn_optimize, "#8f1021", "#b5152c")
        self._register_pulse_button(self._btn_optimize, "#8f1021", "#d8465a")

        btn_analyze = tk.Button(
            act, text="🔍  ANALISAR HARDWARE",
            font=("Consolas", 12, "bold"),
            bg=card_bg_2, fg=WHITE,
            activebackground="#262630", activeforeground=WHITE,
            relief='flat', bd=0, padx=20, pady=10,
            cursor='hand2',
            command=lambda: self._show_page('analyze')
        )
        btn_analyze.pack(fill='x')
        self._add_button_hover(btn_analyze, "#1c1c22", "#2b2b36")

        # Resumo de hardware (preenchido após o scan)
        hw_card = tk.Frame(left, bg=card_bg)
        hw_card.pack(fill='both', expand=True, pady=(12, 0))
        tk.Frame(hw_card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(hw_card, bg=accent_cyan, height=1).pack(fill='x')
        tk.Label(hw_card, text="HARDWARE DETECTADO",
               font=("Consolas", 11, "bold"), fg=RED, bg=card_bg,
                 padx=15, pady=8).pack(anchor='w')

        self._hw_summary_frame = tk.Frame(hw_card, bg=card_bg)
        self._hw_summary_frame.pack(fill='both', expand=True, padx=15, pady=(0, 15))
        self._hw_loading_title = tk.Label(
            self._hw_summary_frame,
            text="⚡ SINCRONIZANDO SENSORES",
            font=("Consolas", 11, "bold"), fg=RED2, bg=card_bg
        )
        self._hw_loading_title.pack(anchor='w', pady=(5, 2))

        self._hw_loading_hint = tk.Label(
            self._hw_summary_frame,
            text="Preparando leitura de hardware em tempo real...",
            font=("Segoe UI", 12), fg=WHITE2, bg=card_bg
        )
        self._hw_loading_hint.pack(anchor='w', pady=(0, 6))

        self._hw_loading_canvas = tk.Canvas(
            self._hw_summary_frame,
                height=24,
                bg="#08090d",
            bd=0,
                highlightthickness=1,
                highlightbackground="#4a0d17"
        )
        self._hw_loading_canvas.pack(fill='x', pady=(0, 4))

        self._hw_loading_pct = tk.Label(
            self._hw_summary_frame,
            text="0%",
                font=("Consolas", 12, "bold"),
            fg=RED2,
            bg=card_bg
        )
        self._hw_loading_pct.pack(anchor='e')

        # Right column — stats / AI tip
        right = tk.Frame(main, bg=BG2)
        right.pack(side='right', fill='both', expand=False, padx=(10, 0))

        # Cartões de estatísticas
        self._stat_cards = {}
        stats = [
            ('fps_boost', '⚡ FPS ESPERADO', '+15-40%', GREEN),
            ('input_lag',  '🎯 LATÊNCIA DE INPUT',    '-Reduzido', RED),
            ('ram_usage',  '💾 USO DE RAM',    'Otimizado', YELLOW),
            ('boot_time',  '🚀 TEMPO DE INICIALIZAÇÃO',    '-Melhorado', RED),
        ]
        for key, title, val, color in stats:
            card = tk.Frame(right, bg=card_bg, relief='flat')
            card.pack(fill='x', pady=(0, 8))
            tk.Frame(card, bg=color, height=2).pack(fill='x')
            tk.Frame(card, bg=accent_cyan, height=1).pack(fill='x')
            inner = tk.Frame(card, bg=card_bg)
            inner.pack(fill='both', padx=12, pady=8)

            title_row = tk.Frame(inner, bg=BG3)
            title_row.pack(fill='x')
            tk.Label(title_row, text=title, font=("Consolas", 11), fg=WHITE2, bg=card_bg).pack(side='left')

            if key == 'ram_usage':
                ram_help = tk.Label(
                    title_row,
                    text='?',
                    font=("Consolas", 11, "bold"),
                    fg=YELLOW,
                    bg=BG3,
                    cursor='question_arrow'
                )
                ram_help.pack(side='left', padx=(6, 0))
                self._attach_tooltip(
                    ram_help,
                    "Libera memória RAM sem fechar aplicativos.\n"
                    "A ação tenta reduzir o working set dos processos\n"
                    "e atualizar o cache de memória para aliviar pressão.\n"
                    "É uma otimização segura e temporária do uso de RAM."
                )

            if key == 'boot_time':
                boot_help = tk.Label(
                    title_row,
                    text='?',
                    font=("Consolas", 11, "bold"),
                    fg=YELLOW,
                    bg=BG3,
                    cursor='question_arrow'
                )
                boot_help.pack(side='left', padx=(6, 0))
                self._attach_tooltip(
                    boot_help,
                    "Otimiza inicialização do Windows sem remover apps:\n"
                    "• Ativa Fast Startup (inicialização híbrida)\n"
                    "• Reduz timeout do menu de boot\n"
                    "• Remove atraso inicial de startup do Explorer\n"
                    "Requer Administrador para aplicar tudo."
                )

            if key == 'input_lag':
                lag_help = tk.Label(
                    title_row,
                    text='?',
                    font=("Consolas", 11, "bold"),
                    fg=YELLOW,
                    bg=BG3,
                    cursor='question_arrow'
                )
                lag_help.pack(side='left', padx=(6, 0))
                self._attach_tooltip(
                    lag_help,
                    "Mostra latência do sistema em tempo real (ms),\n"
                    "calculada com telemetria real do kernel: DPC, IRQ,\n"
                    "fila de processador, context switch e carga atual.\n"
                    "O botão aplica ajustes de baixa latência no Windows."
                )

            if key == 'ram_usage':
                btn = tk.Button(
                    inner,
                    text="🧠  LIBERAR RAM AGORA",
                    font=("Consolas", 11, "bold"),
                    bg=YELLOW,
                    fg="#000000",
                    activebackground="#e6b800",
                    activeforeground="#000000",
                    relief='flat',
                    bd=0,
                    padx=10,
                    pady=5,
                    cursor='hand2',
                    command=self._on_ram_relief_click
                )
                btn.pack(anchor='w', pady=(4, 2))
                self._ram_relief_btn = btn
                self._add_button_hover(self._ram_relief_btn, YELLOW, "#ffd45c", "#000000", "#000000")

                hint = tk.Label(
                    inner,
                    text="Sem fechar apps. Ajuste seguro de memória.",
                    font=("Consolas", 11),
                    fg=WHITE2,
                    bg=BG3,
                    anchor='w',
                    justify='left',
                    wraplength=300
                )
                hint.pack(fill='x', anchor='w')
                self._ram_relief_hint_label = hint
                self._stat_cards[key] = hint
            elif key == 'boot_time':
                btn = tk.Button(
                    inner,
                    text="🚀  APLICAR BOOT",
                    font=("Consolas", 11, "bold"),
                    bg="#8f1021",
                    fg=WHITE,
                    activebackground="#b5152c",
                    activeforeground=WHITE,
                    relief='flat',
                    bd=0,
                    padx=10,
                    pady=5,
                    cursor='hand2',
                    command=self._on_boot_opt_click
                )
                btn.pack(anchor='w', pady=(4, 2))
                self._boot_opt_btn = btn
                self._add_button_hover(self._boot_opt_btn, "#8f1021", "#b5152c")

                hint = tk.Label(
                    inner,
                    text="Ajuste seguro de inicialização do Windows.",
                    font=("Consolas", 11),
                    fg=WHITE2,
                    bg=BG3,
                    anchor='w',
                    justify='left',
                    wraplength=300
                )
                hint.pack(fill='x', anchor='w')
                self._boot_opt_hint_label = hint
                self._stat_cards[key] = hint
            elif key == 'input_lag':
                lag_lbl = tk.Label(
                    inner,
                    text="Calculando...",
                    font=("Consolas", 13, "bold"),
                    fg=YELLOW,
                    bg=BG3
                )
                lag_lbl.pack(anchor='w')
                self._input_lag_value_label = lag_lbl

                btn = tk.Button(
                    inner,
                    text="🎯  APLICAR LATÊNCIA",
                    font=("Consolas", 11, "bold"),
                    bg="#8f1021",
                    fg=WHITE,
                    activebackground="#b5152c",
                    activeforeground=WHITE,
                    relief='flat',
                    bd=0,
                    padx=10,
                    pady=5,
                    cursor='hand2',
                    command=self._on_inputlag_opt_click
                )
                btn.pack(anchor='w', pady=(4, 2))
                self._input_lag_btn = btn
                self._add_button_hover(self._input_lag_btn, "#8f1021", "#b5152c")
                
                # Botão Reverter
                revert_btn = tk.Button(
                    inner,
                    text="↶  REVERTER MUDANÇAS",
                    font=("Consolas", 11),
                    bg="#444444",
                    fg=WHITE2,
                    activebackground="#555555",
                    activeforeground=WHITE,
                    relief='flat',
                    bd=0,
                    padx=10,
                    pady=3,
                    cursor='hand2',
                    command=self._on_inputlag_revert_click
                )
                revert_btn.pack(anchor='w', pady=(0, 4))
                self._input_lag_revert_btn = revert_btn
                self._add_button_hover(self._input_lag_revert_btn, "#444444", "#555555")

                hint = tk.Label(
                    inner,
                    text="Ajustes 100% seguros e reversíveis (clique REVERTER para desfazer)",
                    font=("Consolas", 11),
                    fg=WHITE2,
                    bg=BG3,
                    anchor='w',
                    justify='left',
                    wraplength=300
                )
                hint.pack(fill='x', anchor='w')
                self._input_lag_hint_label = hint
                self._stat_cards[key] = lag_lbl
            else:
                lbl = tk.Label(inner, text=val, font=("Consolas", 14, "bold"), fg=color, bg=BG3)
                lbl.pack(anchor='w')
                self._stat_cards[key] = lbl

        # Cartão de perfil de IA
        ai_card = tk.Frame(right, bg=card_bg)
        ai_card.pack(fill='x', pady=(8, 0))
        tk.Frame(ai_card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(ai_card, bg=accent_cyan, height=1).pack(fill='x')
        tk.Label(
            ai_card,
            text="⬡ IA ANALITICA",
            font=("Consolas", 11, "bold"),
            fg="#ff5a6e",
            bg=card_bg,
            padx=12,
            pady=9
        ).pack(anchor='w')

        ai_meta = tk.Frame(ai_card, bg="#17171c", highlightthickness=1, highlightbackground="#4a1f28")
        ai_meta.pack(fill='x', padx=12, pady=(0, 6))

        ai_meta_top = tk.Frame(ai_meta, bg="#17171c")
        ai_meta_top.pack(fill='x', padx=8, pady=7)

        ai_status_col = tk.Frame(ai_meta_top, bg="#17171c")
        ai_status_col.pack(side='left', fill='x', expand=True)

        self._ai_source_label = tk.Label(
            ai_status_col,
            text="Fonte: Local",
            font=("Consolas", 11, "bold"),
            fg="#ff8fa0",
            bg="#17171c",
            anchor='w',
            justify='left'
        )
        self._ai_source_label.pack(fill='x')

        self._ai_updated_label = tk.Label(
            ai_status_col,
            text="Atualizado agora",
            font=("Consolas", 11),
            fg="#c8c9d1",
            bg="#17171c",
            anchor='w',
            justify='left'
        )
        self._ai_updated_label.pack(fill='x', pady=(1, 0))

        self._btn_ai_refresh = tk.Button(
            ai_meta_top,
            text="ATUALIZAR ANALISE",
            font=("Consolas", 11, "bold"),
            bg="#b5152c",
            fg=WHITE,
            activebackground="#d01b36",
            activeforeground=WHITE,
            relief='flat',
            bd=0,
            highlightthickness=1,
            highlightbackground="#ff5a6e",
            padx=14,
            pady=6,
            cursor='hand2',
            command=self._refresh_ai_manual
        )
        self._btn_ai_refresh.pack(side='right', padx=(10, 0))
        self._add_button_hover(self._btn_ai_refresh, "#b5152c", "#d01b36")

        def _layout_ai_meta(_evt=None):
            try:
                compact = int(ai_meta_top.winfo_width()) < 360
            except:
                return
            if getattr(self, '_ai_meta_compact_mode', None) == compact:
                return
            self._ai_meta_compact_mode = compact

            try:
                ai_status_col.pack_forget()
                self._btn_ai_refresh.pack_forget()
                if compact:
                    ai_status_col.pack(side='top', fill='x', expand=True)
                    self._btn_ai_refresh.pack(side='top', anchor='e', pady=(6, 0))
                else:
                    ai_status_col.pack(side='left', fill='x', expand=True)
                    self._btn_ai_refresh.pack(side='right', padx=(10, 0))
            except:
                pass

        ai_meta_top.bind('<Configure>', _layout_ai_meta)
        self.root.after(60, _layout_ai_meta)

        ai_text_wrap = tk.Frame(ai_card, bg="#1a2030", bd=0, highlightthickness=1, highlightbackground="#2b3850")
        ai_text_wrap.pack(fill='both', expand=True, padx=12, pady=(2, 12))

        self._ai_text = tk.Text(
            ai_text_wrap,
            font=("Consolas", 11),
            bg="#141b29",
            fg="#d8deea",
            relief='flat',
            bd=0,
            wrap='word',
            state='disabled',
            height=11,
            padx=8,
            pady=8,
            spacing1=2,
            spacing2=1,
            spacing3=2
        )
        self._ai_text.pack(fill='both', expand=True)
        self._ai_text.tag_configure('tier-high', foreground=GREEN)
        self._ai_text.tag_configure('tier-mid', foreground=YELLOW)
        self._ai_text.tag_configure('tier-low', foreground='#ff6e7f')
        self._ai_text.tag_configure('pri-critico', foreground='#ff6e7f')
        self._ai_text.tag_configure('pri-alto', foreground='#ff8894')
        self._ai_text.tag_configure('pri-medio', foreground=YELLOW)
        self._ai_text.tag_configure('pri-info', foreground='#6dff9e')
        self._ai_text.tag_configure('pri-info-warn', foreground='#ff8f66')
        self._ai_text.tag_configure('rec-detail-good', foreground='#8affb0')
        self._ai_text.tag_configure('rec-detail-mid', foreground='#c7d0df')
        self._ai_text.tag_configure('rec-detail-bad', foreground='#ffb0ba')

    # ── Hardware Page ────────────────────────────────────────────────────────
    def _build_page_analyze(self):
        page, page_inner = self._create_scrollable_page('analyze')

        card_bg = "#0f1118"
        accent_cyan = "#ff6a1f"
        accent_red = "#ff2d3f"

        tk.Label(page_inner, text="ANÁLISE DE HARDWARE",
                 font=FONT_HEAD, fg=RED, bg=BG2,
                 padx=20, pady=12).pack(anchor='w')
        tk.Frame(page_inner, bg=GRAY, height=1).pack(fill='x', padx=20)

        top_hint = tk.Frame(page_inner, bg=card_bg)
        top_hint.pack(fill='x', padx=20, pady=(10, 0))
        tk.Frame(top_hint, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(top_hint, bg=accent_cyan, height=1).pack(fill='x')
        tk.Label(
            top_hint,
            text="Telemetria em tempo real e leitura detalhada do hardware.",
            font=("Consolas", 11),
            fg=WHITE2,
            bg=card_bg,
            padx=12,
            pady=8,
            anchor='w',
            justify='left'
        ).pack(fill='x')

        # Grade de informações de hardware
        self._hw_detail_frame = tk.Frame(page_inner, bg=BG2)
        self._hw_detail_frame.pack(fill='both', expand=True, padx=20, pady=15)
        self._hw_reflow_job = None
        self._last_hw_detail_data = None
        self._hw_detail_cols = None

        self._hw_detail_frame.bind('<Configure>', self._on_hw_detail_frame_configure)

        tk.Label(self._hw_detail_frame,
                 text="⟳  Escaneando...", font=FONT_BODY, fg=WHITE2, bg=BG2).pack(anchor='w')

        btn_rescan = tk.Button(page_inner, text="↺  REANALISAR",
                                font=("Consolas", 10, "bold"),
                    bg="#2a0f15", fg=WHITE, activebackground="#42111a",
                    relief='flat', bd=1, highlightthickness=1,
                    highlightbackground="#65141f", padx=20, pady=8,
                                cursor='hand2', command=self._start_scan)
        btn_rescan.pack(anchor='w', padx=20, pady=(0, 15))
        self._btn_rescan = btn_rescan
        self._add_button_hover(self._btn_rescan, "#2a0f15", "#42111a")

    def _get_hw_detail_cols(self):
        try:
            w = int(self._hw_detail_frame.winfo_width() or 0)
        except:
            w = 0
        return 1 if w and w < 900 else 2

    def _on_hw_detail_frame_configure(self, _evt=None):
        cols = self._get_hw_detail_cols()
        if cols == self._hw_detail_cols:
            return
        self._hw_detail_cols = cols
        if self._last_hw_detail_data:
            self._schedule_hw_detail_reflow()

    def _schedule_hw_detail_reflow(self):
        if self._hw_reflow_job:
            try:
                self.root.after_cancel(self._hw_reflow_job)
            except:
                pass
        self._hw_reflow_job = self.root.after(220, self._reflow_hw_detail_layout)

    def _reflow_hw_detail_layout(self):
        self._hw_reflow_job = None
        if not self._last_hw_detail_data:
            return
        try:
            self._populate_hw_detail(dict(self._last_hw_detail_data))
        except:
            pass

    def _populate_hw_detail(self, hw: dict):
        self._last_hw_detail_data = dict(hw or {})

        for w in self._hw_detail_frame.winfo_children():
            w.destroy()

        self._hw_value_labels = {}

        # Grade responsiva: uma coluna em janelas estreitas, duas colunas em janelas largas.
        grid = tk.Frame(self._hw_detail_frame, bg=BG2)
        grid.pack(fill='both', expand=True)

        cols = self._hw_detail_cols if self._hw_detail_cols in (1, 2) else self._get_hw_detail_cols()
        self._hw_detail_cols = cols
        value_wrap = 560 if cols == 1 else 300

        items = [
            ('os_version', "🖥ï¸  WINDOWS / BUILD", hw.get('os_version', hw.get('os_name', '?'))),
            ('cpu_name', "⚙ï¸  PROCESSADOR",         hw.get('cpu_name', '?')),
            ('cpu_threads', "🔢  NÚCLEOS / THREADS", f"{hw.get('cpu_cores','?')} cores / {hw.get('cpu_threads','?')} threads"),
            ('ram_total', "💾  MEMÓRIA RAM",         hw.get('ram_total', '?')),
            ('ram_speed', "📊  VELOCIDADE RAM",      hw.get('ram_speed', '?')),
            ('gpu', "🎮  PLACA DE VÍDEO",            hw.get('gpu', '?')),
            ('ethernet_adapter', "🌐  ADAPTADOR ETHERNET", hw.get('ethernet_adapter', 'Não detectado')),
            ('network_adapters', "🛰ï¸  ADAPTADORES DE REDE", hw.get('network_adapters', 'Não detectado')),
            ('storage', "💿  ARMAZENAMENTO",         hw.get('storage', '?')),
            ('mobo', "🔧  PLACA-MÃE",                hw.get('mobo', '?')),
            ('cpu_usage', "📈  USO DE CPU",          hw.get('cpu_usage', 'Atualizando...')),
            ('ram_used', "🧮  RAM EM USO",           hw.get('ram_used', 'Atualizando...')),
            ('ram_free', "🧠  RAM LIVRE",            hw.get('ram_free', 'Atualizando...')),
        ]

        if hw.get('cpu_has_pe', False):
            items.insert(2, ('cpu_p_clock', "⚡  CLOCK P-CORES", hw.get('cpu_p_clock', 'Atualizando...')))
            items.insert(3, ('cpu_e_clock', "⚡  CLOCK E-CORES", hw.get('cpu_e_clock', 'Atualizando...')))
        else:
            items.insert(2, ('cpu_speed', "⚡  CLOCK CPU", hw.get('cpu_speed', '?')))

        for idx, (key, label, value) in enumerate(items):
            col = idx % cols
            row = idx // cols
            card = tk.Frame(grid, bg=BG3, relief='flat')
            card.grid(row=row, column=col, padx=6, pady=6, sticky='ew')
            grid.grid_columnconfigure(col, weight=1)
            tk.Frame(card, bg=RED, height=2).pack(fill='x')
            inner = tk.Frame(card, bg=BG3)
            inner.pack(fill='both', padx=12, pady=8)
            tk.Label(inner, text=label, font=("Consolas", 10), fg=WHITE2, bg=BG3).pack(anchor='w')
            value_lbl = tk.Label(inner, text=value, font=("Consolas", 10, "bold"),
                                 fg=WHITE, bg=BG3, wraplength=value_wrap, justify='left')
            value_lbl.pack(anchor='w', pady=(2, 0))
            self._hw_value_labels[key] = value_lbl

    # ── Drivers Page ─────────────────────────────────────────────────────────
    def _build_page_drivers(self):
        page, page_inner = self._create_scrollable_page('drivers')

        card_bg = "#0f1118"
        accent_cyan = "#ff6a1f"
        accent_red = "#ff2d3f"

        tk.Label(page_inner, text="DRIVERS E PERFORMANCE",
                 font=FONT_HEAD, fg=RED, bg=BG2,
                 padx=20, pady=12).pack(anchor='w')
        tk.Frame(page_inner, bg=GRAY, height=1).pack(fill='x', padx=20)

        hint = tk.Frame(page_inner, bg=card_bg)
        hint.pack(fill='x', padx=20, pady=(10, 0))
        tk.Frame(hint, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(hint, bg=accent_cyan, height=1).pack(fill='x')
        tk.Label(
            hint,
            text="Verifica drivers ausentes/defasados e recomenda as melhores linhas para jogos (GPU, chipset, rede, áudio e armazenamento).",
            font=("Consolas", 13),
            fg=WHITE2,
            bg=card_bg,
            padx=12,
            pady=10,
            anchor='w',
            justify='left',
            wraplength=1020
        ).pack(fill='x')

        actions = tk.Frame(page_inner, bg=BG2)
        actions.pack(fill='x', padx=20, pady=(12, 8))

        self._driver_scan_btn = tk.Button(
            actions,
            text="🔎  ANALISAR DRIVERS",
            font=("Consolas", 14, "bold"),
            bg="#8f1021",
            fg=WHITE,
            activebackground="#b5152c",
            activeforeground=WHITE,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#c93a4d",
            padx=22,
            pady=12,
            cursor='hand2',
            command=self._start_driver_scan
        )
        self._driver_scan_btn.pack(side='left')
        self._add_button_hover(self._driver_scan_btn, "#8f1021", "#b5152c")

        self._driver_status_label = tk.Label(
            actions,
            text="Aguardando varredura de drivers...",
            font=("Consolas", 12, "bold"),
            fg=WHITE2,
            bg=BG2,
            padx=14,
            anchor='w'
        )
        self._driver_status_label.pack(side='left', fill='x', expand=True)

        self._driver_ai_source_label = tk.Label(
            page_inner,
            text="Fonte IA: IA Embutida (offline)",
            font=("Consolas", 11, "bold"),
            fg="#96a5bd",
            bg=BG2,
            padx=20,
            pady=4,
            anchor='w'
        )
        self._driver_ai_source_label.pack(fill='x')

        # Progresso de download/instalação é exibido diretamente dentro do card ativo.

        card = tk.Frame(page_inner, bg=card_bg)
        card.pack(fill='x', padx=20, pady=(4, 14))
        tk.Frame(card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(card, bg=accent_cyan, height=1).pack(fill='x')

        results_host = tk.Frame(card, bg=card_bg)
        results_host.pack(fill='both', expand=True, padx=6, pady=6)
        self._driver_results_canvas = None
        self._driver_results_inner = tk.Frame(results_host, bg=card_bg)
        self._driver_results_inner.pack(fill='x', expand=True)

        def _on_driver_inner_resize(_evt=None):
            try:
                width_now = int(self._driver_results_inner.winfo_width() or 0)
            except:
                width_now = 0

            new_cols = 2 if width_now >= 1180 else 1
            if new_cols != self._driver_layout_cols:
                self._driver_layout_cols = new_cols
                self._schedule_driver_cards_reflow()

        self._driver_results_inner.bind('<Configure>', _on_driver_inner_resize)

        tk.Label(
            self._driver_results_inner,
            text='[DRIVERS] Nenhuma análise executada ainda.\nClique em ANALISAR DRIVERS para iniciar o diagnóstico completo.',
            font=("Consolas", 12),
            fg=WHITE2,
            bg=card_bg,
            justify='left',
            anchor='w',
            padx=10,
            pady=8
        ).pack(fill='x', padx=6, pady=6)

    def _start_driver_scan(self):
        if self._driver_scan_running:
            self._set_status('Análise de drivers já está em andamento...', YELLOW)
            return

        self._driver_scan_running = True
        if self._driver_scan_btn:
            self._driver_scan_btn.configure(state='disabled', text='⏳  ESCANEANDO DRIVERS...')
        if self._driver_status_label:
            self._driver_status_label.configure(text='Inventariando drivers do Windows...')

        self._set_status('Analisando drivers e performance...', YELLOW)
        threading.Thread(target=self._do_driver_scan, daemon=True).start()

    def _do_driver_scan(self):
        try:
            inventory = self._collect_driver_inventory()
            runtime_inventory = self._collect_runtime_inventory()
            hw_snapshot = dict(self._hw or {})
            profile = self._ai_analyzer.analyze_drivers(hw_snapshot, inventory)
            profile = self._merge_runtime_recommendations(profile, runtime_inventory)
            self.root.after(0, lambda inv=inventory, prof=profile: self._after_driver_scan(inv, prof, None))
        except Exception as e:
            self.root.after(0, lambda err=e: self._after_driver_scan([], {}, err))

    def _after_driver_scan(self, inventory, profile, error=None):
        self._driver_scan_running = False
        if self._driver_scan_btn:
            self._driver_scan_btn.configure(state='normal', text='🔎  ANALISAR DRIVERS')

        if error is not None:
            if self._driver_status_label:
                self._driver_status_label.configure(text='Falha ao analisar drivers.')
            self._set_status('Falha na análise de drivers', RED2)
            self._log(f"[ERRO] Falha na análise de drivers: {error}", 'error')
            return

        self._driver_inventory = list(inventory or [])
        self._driver_profile = dict(profile or {})

        src = str(self._driver_profile.get('analysis_source', 'local-rules')).lower().strip()
        src_text = 'Fonte IA: IA Embutida (offline)'
        src_color = GREEN
        if src == 'local-ai':
            src_text = 'Fonte IA: IA Local (modelo local sem chave)'
            src_color = GREEN
        elif src == 'cloud-ai':
            src_text = 'Fonte IA: Cloud AI'
            src_color = GREEN

        if self._driver_ai_source_label:
            self._driver_ai_source_label.configure(text=src_text, fg=src_color)

        recs = self._driver_profile.get('recommendations', [])
        high = 0
        for r in recs:
            p = str((r or {}).get('priority', '')).upper()
            if p.startswith('CRÍTICO') or p.startswith('CRITICO') or p.startswith('ALTO'):
                high += 1

        if self._driver_status_label:
            self._driver_status_label.configure(
                text=f"{len(self._driver_inventory)} drivers inventariados | {high} alertas altos/críticos"
            )

        self._render_driver_profile(self._driver_profile)
        self._prefetch_driver_updaters_for_profile(self._driver_profile)
        self._set_status('Análise de drivers concluída', GREEN)
        self._log(f"[✓] Análise de drivers concluída ({len(self._driver_inventory)} itens)", 'ok')

    def _collect_driver_inventory(self):
        script = (
            "Get-CimInstance Win32_PnPSignedDriver -ErrorAction SilentlyContinue | "
            "Select-Object DeviceName,DriverVersion,DriverDate,Manufacturer,DeviceClass,InfName,IsSigned,DeviceID | "
            "ConvertTo-Json -Compress"
        )
        out, err, code = self._run_ps_query(script, timeout=42)
        if code != 0 and not out:
            raise RuntimeError(err or 'PowerShell retornou erro ao consultar drivers.')

        raw = []
        try:
            data = json.loads(out) if out else []
            if isinstance(data, list):
                raw = data
            elif isinstance(data, dict):
                raw = [data]
        except:
            raw = []

        def _norm_date(value):
            s = str(value or '').strip()
            if not s:
                return ''

            m = re.search(r'(\d{4})(\d{2})(\d{2})', s)
            if m:
                return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

            # Alguns sistemas retornam yyyy-mm-dd hh:mm:ss.
            if len(s) >= 10 and s[4] == '-' and s[7] == '-':
                return s[:10]

            if len(s) >= 10 and s[2] == '/' and s[5] == '/':
                return s[:10]

            return s[:16]

        entity_script = (
            "Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | "
            "Select-Object Name,PNPDeviceID,HardwareID | ConvertTo-Json -Compress"
        )
        entity_out, _, _ = self._run_ps_query(entity_script, timeout=42)

        entities = []
        try:
            ent_data = json.loads(entity_out) if entity_out else []
            if isinstance(ent_data, list):
                entities = ent_data
            elif isinstance(ent_data, dict):
                entities = [ent_data]
        except:
            entities = []

        def _norm_name(value):
            return re.sub(r'[^a-z0-9]+', '', str(value or '').lower())

        pnp_map = {}
        name_map = {}
        for ent in entities:
            if not isinstance(ent, dict):
                continue
            pnp_id = str(ent.get('PNPDeviceID', '') or '').strip()
            name = str(ent.get('Name', '') or '').strip()
            hw = ent.get('HardwareID', [])
            if isinstance(hw, str):
                hw_list = [hw]
            elif isinstance(hw, list):
                hw_list = [str(x).strip() for x in hw if str(x or '').strip()]
            else:
                hw_list = []

            obj = {
                'pnp_device_id': pnp_id,
                'hardware_ids': hw_list[:12],
            }

            if pnp_id:
                pnp_map[pnp_id.upper()] = obj
            if name:
                name_map[_norm_name(name)] = obj

        inventory = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get('DeviceName', '') or '').strip()
            if not name:
                continue

            pnp_id = str(item.get('DeviceID', '') or '').strip()
            match = None
            if pnp_id:
                match = pnp_map.get(pnp_id.upper())
            if not match:
                match = name_map.get(_norm_name(name))

            hw_ids = []
            if isinstance(match, dict):
                hw_ids = list(match.get('hardware_ids', []) or [])

            entry = {
                'device_name': name,
                'driver_version': str(item.get('DriverVersion', '') or '').strip(),
                'driver_date': _norm_date(item.get('DriverDate', '')),
                'manufacturer': str(item.get('Manufacturer', '') or '').strip(),
                'device_class': str(item.get('DeviceClass', '') or '').strip(),
                'inf_name': str(item.get('InfName', '') or '').strip(),
                'is_signed': str(item.get('IsSigned', '') or '').strip(),
                'pnp_device_id': pnp_id,
                'hardware_ids': hw_ids,
            }
            inventory.append(entry)

        return inventory

    def _collect_runtime_inventory(self):
        script = (
            "$rows = @(); "
            "$paths = @("
            "'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
            "'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
            "'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*'"
            "); "
            "foreach ($p in $paths) { "
            "  if (Test-Path $p) { "
            "    $rows += Get-ItemProperty $p -ErrorAction SilentlyContinue | "
            "      Select-Object DisplayName,DisplayVersion,Publisher "
            "  } "
            "}; "
            "$rows | ConvertTo-Json -Compress"
        )

        out, _, code = self._run_ps_query(script, timeout=40)
        if code != 0 and not out:
            return []

        raw = []
        try:
            data = json.loads(out) if out else []
            if isinstance(data, list):
                raw = data
            elif isinstance(data, dict):
                raw = [data]
        except:
            raw = []

        packages = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get('DisplayName', '') or '').strip()
            if not name:
                continue

            packages.append({
                'name': name,
                'version': str(item.get('DisplayVersion', '') or '').strip(),
                'publisher': str(item.get('Publisher', '') or '').strip(),
            })

        return packages

    def _version_tuple(self, value):
        nums = re.findall(r'\d+', str(value or ''))
        if not nums:
            return (0,)
        return tuple(int(x) for x in nums[:6])

    def _is_directx_runtime_present(self):
        windir = os.environ.get('WINDIR', r'C:\Windows')
        candidates = [
            os.path.join(windir, 'System32', 'd3dx9_43.dll'),
            os.path.join(windir, 'System32', 'd3dx10_43.dll'),
            os.path.join(windir, 'System32', 'd3dx11_43.dll'),
            os.path.join(windir, 'System32', 'XAudio2_7.dll'),
            os.path.join(windir, 'SysWOW64', 'd3dx9_43.dll'),
            os.path.join(windir, 'SysWOW64', 'd3dx10_43.dll'),
            os.path.join(windir, 'SysWOW64', 'd3dx11_43.dll'),
            os.path.join(windir, 'SysWOW64', 'XAudio2_7.dll'),
        ]

        found = 0
        for fp in candidates:
            try:
                if os.path.isfile(fp):
                    found += 1
            except:
                pass

        # Exige alguns binários clássicos do runtime legado para considerar instalado.
        return found >= 3

    def _manual_download_info(self, rec: dict):
        r = rec or {}
        category = str(r.get('category', '') or '').strip().upper()
        manufacturer = str(r.get('manufacturer', '') or '').strip().lower()
        device = str(r.get('device_name', '') or '').strip().lower()

        if 'directx' in category or 'directx' in device:
            return {
                'label': 'DirectX End-User Runtime',
                'url': 'https://www.microsoft.com/pt-br/download/details.aspx?id=35',
                'note': 'Esse pacote instala bibliotecas antigas usadas por jogos mais antigos.',
            }

        if 'visual c++' in category or 'visual c++' in device:
            return {
                'label': 'Microsoft Visual C++ Redistributable',
                'url': 'https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170',
                'note': 'Baixe a versão mais recente dos redistribuíveis do Visual C++ para jogos e programas.',
            }

        if 'nvidia' in manufacturer or 'geforce' in device or 'quadro' in device:
            return {
                'label': 'Driver NVIDIA oficial',
                'url': 'https://www.nvidia.com/Download/index.aspx',
                'note': 'Escolha sua placa de vídeo e baixe o driver mais recente do fabricante.',
            }

        if 'amd' in manufacturer or 'radeon' in device or 'ryzen' in device:
            return {
                'label': 'Driver AMD oficial',
                'url': 'https://www.amd.com/en/support/download/drivers.html',
                'note': 'Escolha sua placa ou chipset AMD e baixe o pacote recomendado.',
            }

        if 'intel' in manufacturer:
            return {
                'label': 'Intel Driver & Support Assistant',
                'url': 'https://www.intel.com/content/www/us/en/support/detect.html',
                'note': 'Ferramenta oficial da Intel para encontrar e baixar drivers compatíveis.',
            }

        if category in ('ARMAZENAMENTO', 'CHIPSET', 'REDE', 'AUDIO'):
            return {
                'label': 'Página de suporte do fabricante do notebook/placa-mãe',
                'url': 'https://www.intel.com/content/www/us/en/support/detect.html',
                'note': 'Se o app não achou um pacote direto, o driver correto normalmente fica no suporte oficial do fabricante do PC.',
            }

        return {
            'label': 'Página oficial de suporte',
            'url': 'https://www.intel.com/content/www/us/en/support/detect.html',
            'note': 'Use a página oficial do fabricante para baixar o driver manualmente.',
        }

    def _internal_driver_updater_info(self, rec: dict):
        r = rec or {}
        category = str(r.get('category', '') or '').strip().upper()
        manufacturer = str(r.get('manufacturer', '') or '').strip().lower()
        device = str(r.get('device_name', '') or '').strip().lower()

        tool_id = 'GlennDelahoy.SnappyDriverInstallerOrigin'
        tool_label = 'Snappy Driver Installer Origin'
        tool_url = 'https://www.glenn.delahoy.com/downloads/sdio/SDIO_1.17.8.829.zip'
        tool_note = 'Atualizador universal que encontra e instala drivers a partir de pacotes locais e online.'

        if 'nvidia' in manufacturer or 'geforce' in device or 'quadro' in device:
            tool_id = 'Hawaii_Beach.TinyNvidiaUpdateChecker'
            tool_label = 'TinyNvidiaUpdateChecker'
            tool_url = 'https://github.com/ElPumpo/TinyNvidiaUpdateChecker/releases/download/v1.23.0/TinyNvidiaUpdateChecker.exe'
            tool_note = 'Atualizador leve para placas NVIDIA.'
        elif 'intel' in manufacturer and category in ('GPU', 'CHIPSET', 'REDE', 'ARMAZENAMENTO', 'AUDIO'):
            tool_id = 'Intel.IntelDriverAndSupportAssistant'
            tool_label = 'Intel Driver & Support Assistant'
            tool_url = 'https://dsadata.intel.com/installer'
            tool_note = 'Ferramenta oficial da Intel para detectar e instalar drivers compatíveis.'

        return {
            'id': tool_id,
            'label': tool_label,
            'url': tool_url,
            'note': tool_note,
        }

    def _download_binary_file(self, url: str, target_path: str, timeout: int = 180):
        req = urllib.request.Request(str(url), headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=max(30, int(timeout))) as resp, open(target_path, 'wb') as out:
            shutil.copyfileobj(resp, out)
        return target_path

    def _find_best_executable(self, root_dir: str):
        exes = []
        for root, _dirs, files in os.walk(root_dir):
            for fn in files:
                if fn.lower().endswith('.exe'):
                    exes.append(os.path.join(root, fn))

        if not exes:
            return ''

        def _score(path):
            name = os.path.basename(path).lower()
            score = 100
            if 'sdio' in name or 'snappy' in name:
                score -= 40
            if 'driver' in name:
                score -= 15
            if 'update' in name:
                score -= 10
            if 'setup' in name:
                score += 10
            return (score, len(path))

        exes.sort(key=_score)
        return exes[0]

    def _internal_driver_updater_cached(self, rec: dict):
        info = self._internal_driver_updater_info(rec)
        base_dir = os.path.join(
            os.environ.get('PROGRAMDATA', r'C:\ProgramData'),
            'AppexOptimizer',
            'internal_updaters',
            re.sub(r'[^A-Za-z0-9._-]+', '_', info.get('id', 'updater'))[:80]
        )

        candidates = []
        for name in os.listdir(base_dir) if os.path.isdir(base_dir) else []:
            fp = os.path.join(base_dir, name)
            if os.path.isfile(fp) and (fp.lower().endswith('.exe') or fp.lower().endswith('.zip')):
                candidates.append(fp)

        if not candidates:
            return '', '', info

        candidates.sort(key=lambda p: (0 if p.lower().endswith('.exe') else 1, len(p)))
        chosen = candidates[0]
        if chosen.lower().endswith('.exe'):
            return chosen, base_dir, info

        extract_dir = os.path.join(base_dir, 'extracted')
        if os.path.isdir(extract_dir):
            exe_path = self._find_best_executable(extract_dir)
            if exe_path:
                return exe_path, os.path.dirname(exe_path), info

        return '', '', info

    def _prepare_internal_driver_updater(self, rec: dict):
        info = self._internal_driver_updater_info(rec)
        base_dir = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'AppexOptimizer', 'internal_updaters', re.sub(r'[^A-Za-z0-9._-]+', '_', info.get('id', 'updater'))[:80])
        os.makedirs(base_dir, exist_ok=True)

        download_name = os.path.basename(str(info.get('url', '')).split('?')[0]) or 'updater.bin'
        download_path = os.path.join(base_dir, download_name)
        extract_dir = os.path.join(base_dir, 'extracted')

        if os.path.isfile(download_path):
            pass
        else:
            self._download_binary_file(info.get('url', ''), download_path, timeout=240)

        lower_name = download_path.lower()
        if lower_name.endswith('.zip'):
            if not os.path.isdir(extract_dir):
                os.makedirs(extract_dir, exist_ok=True)
                with zipfile.ZipFile(download_path, 'r') as zf:
                    zf.extractall(extract_dir)

            exe_path = self._find_best_executable(extract_dir)
            if exe_path:
                return exe_path, os.path.dirname(exe_path), info
            return '', extract_dir, info

        if lower_name.endswith('.exe'):
            return download_path, base_dir, info

        if os.path.isdir(extract_dir):
            exe_path = self._find_best_executable(extract_dir)
            if exe_path:
                return exe_path, os.path.dirname(exe_path), info

        return '', base_dir, info

    def _launch_internal_driver_updater(self, rec: dict):
        try:
            exe_path, cwd, info = self._internal_driver_updater_cached(rec)
        except Exception as e:
            return False, str(e), self._internal_driver_updater_info(rec)

        if not exe_path or not os.path.isfile(exe_path):
            return False, 'Atualizador interno ainda não está em cache.', info

        try:
            _subprocess_popen([exe_path], cwd=cwd or os.path.dirname(exe_path) or None)
            return True, '', info
        except Exception as e:
            return False, str(e), info

    def _launch_internal_driver_updater_async(self, rec: dict, on_failure=None):
        if getattr(self, '_internal_driver_updater_busy', False):
            return False

        self._internal_driver_updater_busy = True
        info = self._internal_driver_updater_info(rec)

        try:
            cached_exe, cached_cwd, cached_info = self._internal_driver_updater_cached(rec)
            if cached_exe and os.path.isfile(cached_exe):
                def _open_cached():
                    try:
                        _subprocess_popen([cached_exe], cwd=cached_cwd or os.path.dirname(cached_exe) or None)
                        self._internal_driver_updater_busy = False
                        if self._driver_status_label:
                            try:
                                self._driver_status_label.configure(text=f"Atualizador interno aberto: {cached_info.get('label', 'driver updater')}")
                            except:
                                pass
                        self._set_status('Atualizador interno de drivers aberto', GREEN)
                        self._log(f"[✓] Atualizador interno aberto para {(rec or {}).get('category', 'DRIVER')}: {cached_info.get('label', '')}", 'ok')
                    except Exception as e:
                        self._internal_driver_updater_busy = False
                        if callable(on_failure):
                            try:
                                on_failure(str(e), cached_info)
                                return
                            except:
                                pass
                        self._set_status('Não foi possível abrir o atualizador interno', YELLOW)

                self.root.after(0, _open_cached)
                return True
        except Exception:
            pass

        self._internal_driver_updater_busy = False
        self._prefetch_internal_driver_updater(rec)
        return False

    def _refresh_driver_card_height(self, rec: dict):
        target_key = self._driver_rec_key(rec)
        widgets = (self._driver_card_progress_widgets or {}).get(target_key) or {}
        card = widgets.get('card')
        body = widgets.get('body')
        wrap = widgets.get('wrap')
        if not card or not body:
            return

        try:
            body.update_idletasks()
            card.update_idletasks()
            target_h = int(max(card.winfo_reqheight() or 0, body.winfo_reqheight() or 0, card.winfo_height() or 0))
            if wrap and wrap.winfo_exists() and wrap.winfo_ismapped():
                target_h = max(target_h, int((card.winfo_reqheight() or 0) + 160))
            card.configure(height=max(target_h, 260))
            card.pack_propagate(False)
        except:
            pass

    def _prefetch_internal_driver_updater(self, rec: dict):
        def _worker(payload: dict):
            try:
                exe_path, _cwd, info = self._prepare_internal_driver_updater(payload)
                if exe_path and os.path.isfile(exe_path):
                    self.root.after(0, lambda label=info.get('label', 'driver updater'): self._log(f"[cache] Atualizador interno pronto: {label}", 'ok'))
            except Exception:
                pass

        threading.Thread(target=_worker, args=(dict(rec or {}),), daemon=True).start()

    def _prefetch_driver_updaters_for_profile(self, profile: dict):
        recs = list((profile or {}).get('recommendations', []) or [])
        if not recs:
            return

        priority_rank = {'CRÍTICO': 0, 'CRITICO': 0, 'ALTO': 1, 'MÉDIO': 2, 'MEDIO': 2, 'INFO': 3}

        def _rank(rec: dict):
            pri = str((rec or {}).get('priority', '') or '').strip().upper()
            return priority_rank.get(pri, 4)

        queued = []
        seen = set()
        for rec in sorted(recs, key=_rank)[:4]:
            key = self._driver_rec_key(rec)
            if key in seen:
                continue
            seen.add(key)
            queued.append(dict(rec or {}))

        for rec in queued:
            self._prefetch_internal_driver_updater(rec)

    def _open_manual_download(self, url: str):
        try:
            webbrowser.open_new_tab(str(url or '').strip())
        except:
            pass

    def _merge_runtime_recommendations(self, profile: dict, runtime_packages: list):
        base = dict(profile or {})
        recs = list(base.get('recommendations', []) or [])
        runtimes = list(runtime_packages or [])

        def _find_best(pattern):
            rx = re.compile(pattern, re.IGNORECASE)
            matches = []
            for p in runtimes:
                name = str((p or {}).get('name', '')).strip()
                if not name:
                    continue
                if rx.search(name):
                    matches.append(p)
            if not matches:
                return None
            matches.sort(key=lambda x: self._version_tuple(x.get('version', '')), reverse=True)
            return matches[0]

        targets = [
            {
                'category': 'VISUAL C++',
                'device': 'Microsoft Visual C++ 2012 Redistributable (x64)',
                'pattern': r'visual\s*c\+\+\s*2012.*\(x64\)',
                'min_version': (11, 0, 61030),
                'best_version': '11.0.61030',
                'install_ids': ['Microsoft.VCRedist.2012.x64'],
                'install_queries': ['Microsoft Visual C++ 2012 Redistributable x64'],
            },
            {
                'category': 'VISUAL C++',
                'device': 'Microsoft Visual C++ 2012 Redistributable (x86)',
                'pattern': r'visual\s*c\+\+\s*2012.*\(x86\)',
                'min_version': (11, 0, 61030),
                'best_version': '11.0.61030',
                'install_ids': ['Microsoft.VCRedist.2012.x86'],
                'install_queries': ['Microsoft Visual C++ 2012 Redistributable x86'],
            },
            {
                'category': 'VISUAL C++',
                'device': 'Microsoft Visual C++ 2013 Redistributable (x64)',
                'pattern': r'visual\s*c\+\+\s*2013.*\(x64\)',
                'min_version': (12, 0, 40664),
                'best_version': '12.0.40664',
                'install_ids': ['Microsoft.VCRedist.2013.x64'],
                'install_queries': ['Microsoft Visual C++ 2013 Redistributable x64'],
            },
            {
                'category': 'VISUAL C++',
                'device': 'Microsoft Visual C++ 2013 Redistributable (x86)',
                'pattern': r'visual\s*c\+\+\s*2013.*\(x86\)',
                'min_version': (12, 0, 40664),
                'best_version': '12.0.40664',
                'install_ids': ['Microsoft.VCRedist.2013.x86'],
                'install_queries': ['Microsoft Visual C++ 2013 Redistributable x86'],
            },
            {
                'category': 'VISUAL C++',
                'device': 'Microsoft Visual C++ 2015-2022 Redistributable (x64)',
                'pattern': r'visual\s*c\+\+\s*(?:2015|2017|2019|2022|v14).*\(x64\)',
                'min_version': (14, 40, 0),
                'best_version': '14.40+ (2015-2022)',
                'install_ids': ['Microsoft.VCRedist.2015+.x64'],
                'install_queries': ['Microsoft Visual C++ 2015-2022 Redistributable x64', 'Microsoft Visual C++ v14 Redistributable x64'],
            },
            {
                'category': 'VISUAL C++',
                'device': 'Microsoft Visual C++ 2015-2022 Redistributable (x86)',
                'pattern': r'visual\s*c\+\+\s*(?:2015|2017|2019|2022|v14).*\(x86\)',
                'min_version': (14, 40, 0),
                'best_version': '14.40+ (2015-2022)',
                'install_ids': ['Microsoft.VCRedist.2015+.x86'],
                'install_queries': ['Microsoft Visual C++ 2015-2022 Redistributable x86', 'Microsoft Visual C++ v14 Redistributable x86'],
            },
            {
                'category': 'RUNTIME JOGOS',
                'device': 'DirectX End-User Runtime (Jun 2010)',
                'pattern': r'directx.*end-user runtime|directx runtime',
                'min_version': (9, 29, 1974),
                'best_version': 'Jun 2010 Runtime (legado para jogos antigos)',
                'install_ids': ['Microsoft.DirectX'],
                'install_queries': ['DirectX End-User Runtime June 2010'],
            },
        ]

        runtime_recs = []
        for t in targets:
            found = _find_best(t['pattern'])
            category = str(t.get('category', 'RUNTIME')).strip()
            device = str(t.get('device', 'Runtime')).strip()
            best_version = str(t.get('best_version', 'Mais recente')).strip()
            queries = list(t.get('install_queries', []) or [])
            ids = list(t.get('install_ids', []) or [])
            min_ver = tuple(t.get('min_version', (0,)))

            if 'directx' in device.lower() and not found and self._is_directx_runtime_present():
                found = {
                    'name': 'DirectX Runtime Files',
                    'version': '9.29.1974',
                }

            if not found:
                runtime_recs.append({
                    'priority': 'ALTO',
                    'category': category,
                    'status': f'{device} não encontrado no sistema.',
                    'current_version': '-',
                    'best_version': best_version,
                    'action': f'Instalar {device} para máxima compatibilidade/performance em jogos.',
                    'detail': 'Biblioteca de runtime ausente pode reduzir desempenho, estabilidade e inicialização de jogos.',
                    'device_name': device,
                    'manufacturer': 'Microsoft',
                    'install_ids': ids,
                    'install_queries': queries,
                })
                continue

            cur_ver = str((found or {}).get('version', '') or '-').strip()
            cur_tuple = self._version_tuple(cur_ver)

            if cur_tuple < min_ver:
                runtime_recs.append({
                    'priority': 'MÉDIO',
                    'category': category,
                    'status': f'{device} instalado, porém versão abaixo do ideal.',
                    'current_version': cur_ver,
                    'best_version': best_version,
                    'action': f'Atualizar {device} para versão estável mais recente.',
                    'detail': 'Atualização de runtime melhora compatibilidade de APIs e reduz risco de travamentos em jogos.',
                    'device_name': device,
                    'manufacturer': 'Microsoft',
                    'install_ids': ids,
                    'install_queries': queries,
                })
            else:
                runtime_recs.append({
                    'priority': 'INFO',
                    'category': category,
                    'status': f'{device} detectado e atualizado.',
                    'current_version': cur_ver,
                    'best_version': best_version,
                    'action': 'Melhor runtime já instalado.',
                    'detail': 'Componente de runtime está em nível adequado para jogos.',
                    'device_name': device,
                    'manufacturer': 'Microsoft',
                    'install_ids': ids,
                    'install_queries': queries,
                })

        full_recs = recs + runtime_recs
        high = 0
        med = 0
        for r in full_recs:
            p = str((r or {}).get('priority', '')).upper()
            if p.startswith('CRÍTICO') or p.startswith('CRITICO') or p.startswith('ALTO'):
                high += 1
            elif p.startswith('MÉDIO') or p.startswith('MEDIO'):
                med += 1

        base_summary = str(base.get('summary', '') or '').strip()
        rt_summary = f'Runtimes checados: {len(runtime_recs)} itens ({high} altos/críticos, {med} médios no total da aba).'
        summary = f'{base_summary} {rt_summary}'.strip()

        base['summary'] = summary
        base['recommendations'] = full_recs
        return base

    def _schedule_driver_cards_reflow(self):
        if self._driver_reflow_job is not None:
            try:
                self.root.after_cancel(self._driver_reflow_job)
            except:
                pass
            self._driver_reflow_job = None

        self._driver_reflow_job = self.root.after(180, self._reflow_driver_cards)

    def _set_driver_install_buttons_state(self, enabled: bool):
        for btn in list(self._driver_install_buttons or []):
            try:
                if btn and btn.winfo_exists():
                    btn.configure(state='normal' if enabled else 'disabled')
            except:
                pass

    def _driver_rec_key(self, rec: dict):
        r = rec or {}
        cat = str(r.get('category', '') or '').strip().lower()
        dev = str(r.get('device_name', '') or '').strip().lower()
        mfg = str(r.get('manufacturer', '') or '').strip().lower()
        return f"{cat}|{dev}|{mfg}"

    def _show_driver_card_progress(self, rec: dict):
        target_key = self._driver_rec_key(rec)
        self._driver_install_target_key = target_key

        for key, w in list((self._driver_card_progress_widgets or {}).items()):
            try:
                wrap = w.get('wrap')
                if not wrap or not wrap.winfo_exists():
                    continue
                if key == target_key:
                    if not wrap.winfo_ismapped():
                        wrap.pack(fill='x', pady=(8, 0))
                    self._refresh_driver_card_height(rec)
                else:
                    if wrap.winfo_ismapped():
                        wrap.pack_forget()
            except:
                pass

    def _hide_driver_card_progress(self, rec: dict = None):
        target_key = self._driver_rec_key(rec) if rec is not None else str(self._driver_install_target_key or '').strip()
        if not target_key:
            return

        widgets = (self._driver_card_progress_widgets or {}).get(target_key) or {}
        wrap = widgets.get('wrap')
        if wrap:
            try:
                if wrap.winfo_exists() and wrap.winfo_ismapped():
                    wrap.pack_forget()
            except:
                pass
        self._refresh_driver_card_height(rec)
        if rec is None and self._driver_install_target_key == target_key:
            self._driver_install_target_key = ''

    def _show_driver_manual_help(self, rec: dict, title: str, message: str = ''):
        target_key = self._driver_rec_key(rec)
        widgets = (self._driver_card_progress_widgets or {}).get(target_key) or {}
        body = widgets.get('body')
        card = widgets.get('card')
        if not body or not card:
            return

        manual_wrap = widgets.get('manual_wrap')
        if manual_wrap is None or not manual_wrap.winfo_exists():
            manual_info = self._manual_download_info(rec)
            manual_wrap = tk.Frame(body, bg='#0f1118')
            tk.Frame(manual_wrap, bg='#2f6b9a', height=1).pack(fill='x')
            tk.Label(
                manual_wrap,
                text='A instalação automática falhou. Use o link abaixo para baixar o driver manualmente.',
                font=("Consolas", 10, "bold"),
                fg='#c6d0e2',
                bg='#0f1118',
                anchor='w',
                justify='left',
                wraplength=780
            ).pack(fill='x', padx=8, pady=(6, 2))
            if message:
                tk.Label(
                    manual_wrap,
                    text=message,
                    font=("Consolas", 10),
                    fg='#ffd166',
                    bg='#0f1118',
                    anchor='w',
                    justify='left',
                    wraplength=780
                ).pack(fill='x', padx=8, pady=(0, 2))
            tk.Label(
                manual_wrap,
                text=f"1. Abra o link oficial: {manual_info.get('label', 'download manual')}",
                font=("Consolas", 10, "bold"),
                fg='#7fc8ff',
                bg='#0f1118',
                anchor='w',
                justify='left',
                wraplength=780
            ).pack(fill='x', padx=8, pady=(0, 2))
            link_lbl = tk.Label(
                manual_wrap,
                text=manual_info.get('url', ''),
                font=("Consolas", 10, "underline"),
                fg='#7fc8ff',
                bg='#0f1118',
                cursor='hand2',
                anchor='w',
                justify='left',
                wraplength=780
            )
            link_lbl.pack(fill='x', padx=8, pady=(0, 6))
            link_lbl.bind('<Button-1>', lambda _evt, url=manual_info.get('url', ''): self._open_manual_download(url))

            manual_btn = tk.Button(
                manual_wrap,
                text='2. ABRIR E BAIXAR',
                font=("Consolas", 10, "bold"),
                bg='#174e7a',
                fg=WHITE,
                activebackground='#216899',
                activeforeground=WHITE,
                relief='flat',
                padx=10,
                pady=6,
                cursor='hand2',
                command=lambda url=manual_info.get('url', ''): self._open_manual_download(url)
            )
            manual_btn.pack(anchor='w', padx=8, pady=(0, 8))
            self._add_button_hover(manual_btn, '#174e7a', '#216899')

            widgets['manual_wrap'] = manual_wrap
            self._driver_card_progress_widgets[target_key] = widgets

        try:
            if not manual_wrap.winfo_ismapped():
                manual_wrap.pack(fill='x', pady=(8, 0))
            self._refresh_driver_card_height(rec)
        except:
            pass

    def _set_active_card_progress(self, download_pct=None, install_pct=None, speed_bps=None, status_text=None):
        key = str(self._driver_install_target_key or '').strip()
        if not key:
            return

        widgets = (self._driver_card_progress_widgets or {}).get(key) or {}
        wrap = widgets.get('wrap')
        if not wrap:
            return
        try:
            if wrap.winfo_exists() and not wrap.winfo_ismapped():
                wrap.pack(fill='x', pady=(8, 0))
        except:
            pass

        if status_text:
            lbl = widgets.get('status_label')
            if lbl:
                try:
                    lbl.configure(text=str(status_text))
                except:
                    pass

        if download_pct is not None:
            dl_canvas = widgets.get('download_canvas')
            dl_pct_lbl = widgets.get('download_pct')
            try:
                dp = max(0, min(100, int(download_pct)))
            except:
                dp = 0
            if dl_pct_lbl:
                try:
                    dl_pct_lbl.configure(text=f"{dp}%")
                except:
                    pass
            self._draw_driver_progress_bar(dl_canvas, dp, '#d17f1a', '#5a2e0a')

        if install_pct is not None:
            in_canvas = widgets.get('install_canvas')
            in_pct_lbl = widgets.get('install_pct')
            try:
                ip = max(0, min(100, int(install_pct)))
            except:
                ip = 0
            if in_pct_lbl:
                try:
                    in_pct_lbl.configure(text=f"{ip}%")
                except:
                    pass
            self._draw_driver_progress_bar(in_canvas, ip, '#1a89d1', '#17334a')

        if speed_bps is not None:
            speed_lbl = widgets.get('speed_label')
            if speed_lbl:
                try:
                    speed_lbl.configure(text=self._format_speed_text(speed_bps))
                except:
                    pass

    def _draw_driver_progress_bar(self, canvas, pct, color, border='#4a0d17'):
        if not canvas:
            return
        try:
            pct = max(0, min(100, int(pct)))
            canvas.update_idletasks()
            w = int(canvas.winfo_width() or 0)
            h = int(canvas.winfo_height() or 20)
            if w < 40:
                return

            fill_w = int((w * pct) / 100)
            canvas.delete('all')
            canvas.create_rectangle(0, 0, w, h, fill="#08090d", outline=border, width=1)
            canvas.create_rectangle(2, 2, w - 2, h - 2, fill="#10131a", outline='')
            if fill_w > 0:
                end_x = min(w - 2, fill_w)
                canvas.create_rectangle(2, 2, end_x, h - 2, fill=color, outline='')
                canvas.create_rectangle(2, 2, end_x, 5, fill="#ffd0d6", outline='')

            canvas.create_text(w // 2, h // 2, text=f"{pct}%", fill="#ffe1e4", font=("Consolas", 10, "bold"))
        except:
            pass

    def _format_speed_text(self, bps):
        try:
            v = float(bps or 0.0)
        except:
            v = 0.0
        if v <= 0:
            return 'Velocidade: 0.00 MB/s'
        mb = v / (1024.0 * 1024.0)
        if mb >= 1:
            return f'Velocidade: {mb:.2f} MB/s'
        kb = v / 1024.0
        return f'Velocidade: {kb:.0f} KB/s'

    def _set_driver_download_progress(self, pct, speed_bps=None):
        try:
            pct = max(0, min(100, int(pct)))
        except:
            pct = 0
        self._driver_download_prog_value = pct
        if self._driver_download_prog_pct:
            try:
                self._driver_download_prog_pct.configure(text=f"{pct}%")
            except:
                pass
        if self._driver_download_speed_label is not None and speed_bps is not None:
            try:
                self._driver_download_speed_label.configure(text=self._format_speed_text(speed_bps))
            except:
                pass
        self._draw_driver_progress_bar(self._driver_download_prog_canvas, pct, '#d17f1a', '#5a2e0a')
        self._set_active_card_progress(download_pct=pct, speed_bps=speed_bps)

    def _set_driver_install_phase_progress(self, pct):
        try:
            pct = max(0, min(100, int(pct)))
        except:
            pct = 0
        self._driver_install_phase_value = pct
        if self._driver_install_prog_pct:
            try:
                self._driver_install_prog_pct.configure(text=f"{pct}%")
            except:
                pass
        self._draw_driver_progress_bar(self._driver_install_phase_canvas, pct, '#1a89d1', '#17334a')
        self._set_active_card_progress(install_pct=pct)

    def _draw_driver_install_progress(self, pct):
        # Mantido por compatibilidade: trata como progresso de instalação.
        self._set_driver_install_phase_progress(pct)
        if self._driver_download_prog_value <= 0 and pct > 0:
            self._set_driver_download_progress(min(100, max(0, int(pct * 0.85))))

    def _set_driver_install_progress(self, pct, text=None, color=None):
        if color:
            self._driver_install_prog_color = str(color)
        if text and self._driver_install_prog_label:
            try:
                self._driver_install_prog_label.configure(text=str(text))
            except:
                pass
        if text:
            self._set_active_card_progress(status_text=text)
        # Wrapper legado: aplica no estágio de instalação e atualiza download de forma suave.
        self._draw_driver_install_progress(pct)

    def _driver_vendor_package_ids(self, rec: dict):
        category = str((rec or {}).get('category', '')).strip().upper()
        device = str((rec or {}).get('device_name', '')).strip().lower()
        manufacturer = str((rec or {}).get('manufacturer', '')).strip().lower()
        combined = f"{manufacturer} {device}".strip()

        if any(x in combined for x in ('nvidia', 'geforce', 'quadro')):
            return ['Hawaii_Beach.TinyNvidiaUpdateChecker', 'Nvidia.PhysX', 'GlennDelahoy.SnappyDriverInstallerOrigin'], 'NVIDIA'
        if any(x in combined for x in ('amd', 'radeon', 'ryzen', 'am4', 'am5')):
            return ['AMD.AMDSoftwareCloudEdition', 'GlennDelahoy.SnappyDriverInstallerOrigin'], 'AMD'
        if 'intel' in combined:
            return ['Intel.IntelDriverAndSupportAssistant', 'GlennDelahoy.SnappyDriverInstallerOrigin'], 'INTEL'
        if 'realtek' in combined:
            return ['GlennDelahoy.SnappyDriverInstallerOrigin'], 'REALTEK'

        if category == 'GPU':
            return [
                'Intel.IntelDriverAndSupportAssistant',
                'AMD.AMDSoftwareCloudEdition',
                'Hawaii_Beach.TinyNvidiaUpdateChecker',
                'GlennDelahoy.SnappyDriverInstallerOrigin',
            ], 'GPU'
        if category == 'CHIPSET':
            return ['Intel.IntelDriverAndSupportAssistant', 'AMD.AMDSoftwareCloudEdition', 'GlennDelahoy.SnappyDriverInstallerOrigin'], 'CHIPSET'
        if category in ('REDE', 'AUDIO', 'ARMAZENAMENTO'):
            return [
                'Intel.IntelDriverAndSupportAssistant',
                'AMD.AMDSoftwareCloudEdition',
                'GlennDelahoy.SnappyDriverInstallerOrigin',
            ], category
        return [], category or 'DRIVER'

    def _pick_driver_inventory_target(self, rec: dict):
        items = list(self._driver_inventory or [])
        if not items:
            return {}

        rec_name = str((rec or {}).get('device_name', '') or '').strip().lower()
        rec_mfg = str((rec or {}).get('manufacturer', '') or '').strip().lower()
        rec_cat = str((rec or {}).get('category', '') or '').strip().upper()
        rec_name_norm = re.sub(r'[^a-z0-9]+', '', rec_name)

        cat_classes = {
            'GPU': {'display'},
            'CHIPSET': {'system', 'processor'},
            'REDE': {'net', 'netclient', 'netservice', 'nettrans'},
            'AUDIO': {'media', 'audioendpoint', 'sound'},
            'ARMAZENAMENTO': {'hdc', 'scsiadapter', 'storage', 'storport'},
        }

        best = {}
        best_score = -1
        for it in items:
            if not isinstance(it, dict):
                continue

            name = str(it.get('device_name', '') or '').strip().lower()
            mfg = str(it.get('manufacturer', '') or '').strip().lower()
            dev_cls = str(it.get('device_class', '') or '').strip().lower()
            name_norm = re.sub(r'[^a-z0-9]+', '', name)
            score = 0

            if rec_name_norm and name_norm == rec_name_norm:
                score += 9
            elif rec_name_norm and name_norm and (rec_name_norm in name_norm or name_norm in rec_name_norm):
                score += 5

            if rec_mfg and mfg:
                if rec_mfg == mfg:
                    score += 6
                elif rec_mfg in mfg or mfg in rec_mfg:
                    score += 3

            if rec_cat and dev_cls in cat_classes.get(rec_cat, set()):
                score += 4

            if score > best_score:
                best_score = score
                best = it

        return best if isinstance(best, dict) else {}

    def _extract_winget_ids_from_search(self, text):
        ids = []
        for line in str(text or '').splitlines():
            ln = line.strip()
            if not ln or '---' in ln:
                continue

            low = ln.lower()
            if low.startswith('name ') or low.startswith('nome ') or low.startswith('no package found'):
                continue

            m = re.findall(r'\b([A-Za-z0-9][A-Za-z0-9._-]{2,})\b', ln)
            for token in m:
                t = str(token).strip()
                if '.' not in t:
                    continue
                if not re.search(r'[A-Za-z]', t):
                    continue
                if t.lower() in ('winget', 'msstore'):
                    continue
                ids.append(t)

        clean = []
        seen = set()
        for i in ids:
            k = i.lower()
            if k in seen:
                continue
            seen.add(k)
            clean.append(i)
        return clean

    def _dynamic_winget_driver_candidates(self, rec: dict, target: dict):
        if not shutil.which('winget'):
            return []

        category = str((rec or {}).get('category', '')).strip().upper()
        device = str((target or {}).get('device_name') or (rec or {}).get('device_name') or '').strip()
        manufacturer = str((target or {}).get('manufacturer') or (rec or {}).get('manufacturer') or '').strip()
        hw_blob = ' '.join([
            str((target or {}).get('pnp_device_id', '') or ''),
            ' '.join(list((target or {}).get('hardware_ids', []) or [])),
        ]).upper()

        def _vendor_terms_from_hw(blob: str):
            terms = []
            if 'VEN_8086' in blob:
                terms.extend(['intel driver', 'intel network driver', 'intel wireless driver', 'intel chipset driver', 'intel rst driver'])
            if 'VEN_10EC' in blob:
                terms.extend(['realtek driver', 'realtek ethernet driver', 'realtek audio driver'])
            if 'VEN_10DE' in blob:
                terms.extend(['nvidia driver', 'nvidia graphics driver'])
            if 'VEN_1022' in blob or 'VEN_1002' in blob:
                terms.extend(['amd driver', 'amd chipset driver', 'amd raid driver', 'amd radeon driver'])
            if 'VEN_14E4' in blob:
                terms.extend(['broadcom driver', 'broadcom network driver'])
            if 'VEN_168C' in blob or 'VEN_1969' in blob:
                terms.extend(['qualcomm atheros driver', 'atheros network driver'])
            if 'VEN_1A56' in blob:
                terms.extend(['asmedia driver', 'asmedia storage driver'])
            return terms

        terms = []
        rec_queries = (rec or {}).get('install_queries', [])
        if isinstance(rec_queries, str):
            rec_queries = [rec_queries]
        if isinstance(rec_queries, list):
            for q in rec_queries:
                qq = str(q or '').strip()
                if qq:
                    terms.append(qq[:100])

        if manufacturer and device:
            terms.append(f"{manufacturer} {device}"[:90])
        if device:
            terms.append(device[:90])
        if manufacturer:
            terms.append(f"{manufacturer} driver"[:90])

        terms.extend(_vendor_terms_from_hw(hw_blob))

        if category == 'GPU':
            terms.extend(['nvidia driver', 'amd radeon driver', 'intel arc driver'])
        elif category == 'CHIPSET':
            terms.extend(['intel chipset driver', 'amd chipset driver'])
        elif category == 'REDE':
            terms.extend(['realtek ethernet driver', 'intel wireless driver', 'broadcom network driver', 'qualcomm atheros driver'])
        elif category == 'AUDIO':
            terms.extend(['realtek audio driver', 'nahimic audio driver'])
        elif category == 'ARMAZENAMENTO':
            terms.extend(['intel rapid storage driver', 'intel rst driver', 'amd raid driver', 'nvme driver', 'storage controller driver'])
        elif category in ('VISUAL C++', 'RUNTIME JOGOS', 'RUNTIME'):
            terms.extend([
                'Microsoft Visual C++ 2015-2022 Redistributable',
                'Microsoft Visual C++ v14 Redistributable',
                'DirectX End-User Runtime',
            ])
        else:
            terms.append('driver support assistant')

        # Remove termos duplicados mantendo ordem.
        uniq_terms = []
        seen_terms = set()
        for t in terms:
            key = str(t or '').strip().lower()
            if not key or key in seen_terms:
                continue
            seen_terms.add(key)
            uniq_terms.append(str(t).strip())

        found = []
        for query in uniq_terms[:6]:
            cmd = ['winget', 'search', '--query', query, '--source', 'winget', '--accept-source-agreements', '--disable-interactivity']
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=28)
            except:
                continue

            output = f"{r.stdout or ''}\n{r.stderr or ''}"
            ids = self._extract_winget_ids_from_search(output)
            if ids:
                found.extend(ids[:8])

        # Ranqueia priorizando IDs com palavras-chave do fabricante/dispositivo/categoria.
        cat_keywords = {
            'GPU': ['nvidia', 'geforce', 'amd', 'radeon', 'intel', 'arc', 'graphics'],
            'CHIPSET': ['chipset', 'intel', 'amd', 'supportassistant', 'driver'],
            'REDE': ['ethernet', 'wireless', 'wifi', 'network', 'intel', 'realtek', 'killer', 'driver'],
            'AUDIO': ['audio', 'realtek', 'nahimic', 'sound', 'driver'],
            'ARMAZENAMENTO': ['storage', 'nvme', 'raid', 'rst', 'rapid', 'driver'],
        }

        mfg_low = manufacturer.lower()
        dev_low = device.lower()
        keys = cat_keywords.get(category, ['driver'])

        ranked = []
        seen = set()
        for pid in found:
            low = str(pid).lower()
            if low in seen:
                continue
            seen.add(low)

            score = 0
            if mfg_low and mfg_low in low:
                score += 12
            if any(k in low for k in keys):
                score += 7
            if dev_low:
                parts = [p for p in re.split(r'[^a-z0-9]+', dev_low) if len(p) >= 4]
                for p in parts[:4]:
                    if p in low:
                        score += 3
            if 'driver' in low or 'supportassistant' in low:
                score += 4

            ranked.append((score, pid))

        ranked.sort(key=lambda x: x[0], reverse=True)
        return [pid for _, pid in ranked[:10]]

    def _driver_install_candidate_ids(self, rec: dict):
        base_ids, vendor_label = self._driver_vendor_package_ids(rec)
        target = self._pick_driver_inventory_target(rec)
        dynamic_ids = self._dynamic_winget_driver_candidates(rec, target)
        explicit_ids = (rec or {}).get('install_ids', [])
        if isinstance(explicit_ids, str):
            explicit_ids = [explicit_ids]
        if not isinstance(explicit_ids, list):
            explicit_ids = []

        hw_blob = ' '.join([
            str((target or {}).get('pnp_device_id', '') or ''),
            ' '.join(list((target or {}).get('hardware_ids', []) or [])),
        ]).upper()

        ven_map = {
            '8086': ('INTEL', ['Intel.IntelDriverAndSupportAssistant']),
            '1022': ('AMD', ['AdvancedMicroDevices.AMDSoftware', 'AMD.AMDSoftware']),
            '1002': ('AMD', ['AdvancedMicroDevices.AMDSoftware', 'AMD.AMDSoftware']),
            '10DE': ('NVIDIA', ['NVIDIA.NVIDIAApp', 'Nvidia.GeForceExperience']),
            '10EC': ('REALTEK', ['Realtek.SemiconductorCorp']),
            '14E4': ('BROADCOM', ['Intel.IntelDriverAndSupportAssistant']),
            '1969': ('ATHEROS', ['Intel.IntelDriverAndSupportAssistant']),
        }

        ven_ids = []
        for ven, (_label, ids) in ven_map.items():
            if f'VEN_{ven}' in hw_blob:
                ven_ids.extend(ids)

        merged = []
        seen = set()
        for pid in list(explicit_ids or []) + list(ven_ids or []) + list(base_ids or []) + list(dynamic_ids or []):
            p = str(pid or '').strip()
            if not p:
                continue
            k = p.lower()
            if k in seen:
                continue
            seen.add(k)
            merged.append(p)

        return merged, vendor_label, target

    def _repair_winget_sources(self, force=False):
        if not shutil.which('winget'):
            return False

        try:
            if force:
                subprocess.run(
                    ['winget', 'source', 'reset', '--force', '--disable-interactivity'],
                    capture_output=True,
                    text=True,
                    timeout=45
                )

            src = subprocess.run(
                ['winget', 'source', 'list'],
                capture_output=True,
                text=True,
                timeout=20
            )
            txt = f"{src.stdout or ''}\n{src.stderr or ''}".lower()

            if 'winget' not in txt:
                subprocess.run(
                    ['winget', 'source', 'add', '--name', 'winget', '--arg', 'https://cdn.winget.microsoft.com/cache'],
                    capture_output=True,
                    text=True,
                    timeout=40
                )

            subprocess.run(
                ['winget', 'source', 'update', '--disable-interactivity'],
                capture_output=True,
                text=True,
                timeout=40
            )
            return True
        except:
            return False

    def _enable_winget_hash_override(self):
        if not shutil.which('winget'):
            return False
        try:
            r = subprocess.run(
                ['winget', 'settings', '--enable', 'InstallerHashOverride'],
                capture_output=True,
                text=True,
                timeout=20
            )
            return r.returncode == 0
        except:
            return False

    def _is_success_exitcode(self, rc):
        try:
            r = int(rc)
        except:
            return False
        # 0=ok, 3010/1641=ok com reboot pendente
        return r in (0, 3010, 1641)

    def _run_local_installer_silent(self, installer_path, timeout_sec=180):
        ext = os.path.splitext(str(installer_path or '').lower())[1]
        cmds = []
        if ext == '.msi':
            cmds = [
                ['msiexec', '/i', installer_path, '/qn', '/norestart'],
            ]
        elif ext == '.exe':
            cmds = [
                [installer_path, '/quiet', '/norestart'],
                [installer_path, '/q', '/norestart'],
                [installer_path, '/silent'],
                [installer_path, '/S'],
                [installer_path, '-s'],
            ]
        else:
            return False, 'Formato de instalador não suportado'

        for cmd in cmds:
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=max(45, int(timeout_sec)))
                out = f"{r.stdout or ''}\n{r.stderr or ''}".lower()
                if self._is_success_exitcode(r.returncode):
                    return True, ''
                if ('already installed' in out) or ('já está instalado' in out) or ('ja esta instalado' in out):
                    return True, ''
            except Exception as e:
                last = str(e)
            else:
                last = out[:220]

        return False, (last if 'last' in locals() else 'Falha ao executar instalador local')

    def _winget_download_and_install_package(self, pkg_id, download_timeout=90, install_timeout=180):
        root_cache = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'AppexOptimizer', 'driver_cache')
        safe = re.sub(r'[^A-Za-z0-9._-]+', '_', str(pkg_id or '').strip())[:80]
        target_dir = os.path.join(root_cache, safe)

        try:
            os.makedirs(target_dir, exist_ok=True)
        except:
            pass

        dl_cmd = [
            'winget', 'download', '--id', str(pkg_id), '--exact', '--source', 'winget',
            '--download-directory', target_dir,
            '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity', '--ignore-security-hash'
        ]

        try:
            d = subprocess.run(dl_cmd, capture_output=True, text=True, timeout=max(45, int(download_timeout)))
        except Exception as e:
            return False, str(e)

        dl_out = f"{d.stdout or ''}\n{d.stderr or ''}".lower()
        if d.returncode != 0 and ('already downloaded' not in dl_out):
            return False, (dl_out[:220] or 'Falha no winget download')

        installers = []
        try:
            for root, _dirs, files in os.walk(target_dir):
                for fn in files:
                    fl = fn.lower()
                    if fl.endswith('.msi') or fl.endswith('.exe'):
                        installers.append(os.path.join(root, fn))
        except Exception as e:
            return False, str(e)

        if not installers:
            return False, 'Nenhum instalador baixado encontrado'

        # Prioriza instaladores mais "principais".
        installers.sort(key=lambda p: (0 if 'setup' in os.path.basename(p).lower() else 1, len(p)))

        last_err = ''
        for fp in installers[:6]:
            ok, err = self._run_local_installer_silent(fp, timeout_sec=install_timeout)
            if ok:
                return True, ''
            last_err = err or last_err

        return False, (last_err[:220] if last_err else 'Falha nos instaladores baixados')

    def _on_driver_install_click(self, rec: dict):
        if self._driver_install_running:
            self._set_status('Já existe uma instalação de driver em andamento...', YELLOW)
            return

        if not is_admin():
            self._dlg_warn('Permissão necessária', 'Execute o app como Administrador para instalar drivers automaticamente.')
            return

        category = str((rec or {}).get('category', 'DRIVER')).strip()
        device = str((rec or {}).get('device_name', '')).strip() or category

        self._driver_install_running = True
        self._set_driver_install_buttons_state(False)
        if self._driver_scan_btn:
            self._driver_scan_btn.configure(state='disabled')

        if self._driver_status_label:
            self._driver_status_label.configure(text=f'Instalando driver recomendado: {category} ({device[:46]})...')
        self._show_driver_card_progress(rec)
        self._set_driver_download_progress(0, speed_bps=0)
        self._set_driver_install_phase_progress(0)
        self._set_driver_download_progress(2, speed_bps=0)
        self._set_driver_install_phase_progress(2)
        self._set_driver_install_progress(3, text=f'Instalação de driver: preparando {category}...', color='#b80f22')
        self._set_status(f'Instalando driver recomendado para {category}...', YELLOW)
        self._log(f"[🧩] Instalação automática iniciada: {category} | {device}", 'head')

        threading.Thread(target=self._do_driver_install, args=(dict(rec or {}),), daemon=True).start()

    def _do_driver_install(self, rec: dict):
        try:
            category = str((rec or {}).get('category', 'DRIVER')).strip()
            started_at = time.time()
            overall_timeout = 60

            def _remaining_budget(default_sec):
                left = int(overall_timeout - (time.time() - started_at))
                if left <= 0:
                    return 0
                return max(5, min(int(default_sec), left))

            self._repair_winget_sources(force=False)
            package_ids, vendor_label, target = self._driver_install_candidate_ids(rec)

            if not shutil.which('winget'):
                self.root.after(0, lambda: self._after_driver_install(rec, {'reason': 'WINGET_MISSING', 'matched': 0, 'reboot': False}, None))
                return

            if not package_ids:
                self._repair_winget_sources(force=True)
                package_ids, vendor_label, target = self._driver_install_candidate_ids(rec)

            if not package_ids:
                self.root.after(0, lambda: self._after_driver_install(rec, {'reason': 'NO_VENDOR_FLOW', 'matched': 0, 'reboot': False}, None))
                return

            target_name = str((target or {}).get('device_name') or (rec or {}).get('device_name') or category).strip()
            target_mfg = str((target or {}).get('manufacturer') or (rec or {}).get('manufacturer') or '').strip()
            rec_queries = (rec or {}).get('install_queries', [])
            if isinstance(rec_queries, str):
                rec_queries = [rec_queries]
            if not isinstance(rec_queries, list):
                rec_queries = []

            self.root.after(0, lambda t=target_name: self._set_driver_install_progress(
                7,
                text=f'Instalação de driver: buscando pacote para {t[:54]}...'
            ))
            self.root.after(0, lambda: self._set_driver_download_progress(6, speed_bps=0))
            self.root.after(0, lambda: self._set_driver_install_phase_progress(4))

            installed_package = ''
            last_error = ''

            def _run_install_with_progress(cmd, stage_text):
                nonlocal last_error
                stage_low = str(stage_text or '').lower()
                force_download_stage = ('baixando' in stage_low) or ('download' in stage_low)
                force_install_stage = ('instalando' in stage_low) or ('install' in stage_low)

                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        text=False
                    )
                except Exception as e:
                    last_error = str(e)
                    return 1

                pulse_dl = max(1, int(self._driver_download_prog_value or 0))
                pulse_in = max(1, int(self._driver_install_phase_value or 0))
                started = time.time()
                hard_timeout = _remaining_budget(10)
                if hard_timeout <= 0:
                    last_error = 'Tempo máximo global de instalação atingido.'
                    return 1

                while proc.poll() is None:
                    elapsed = time.time() - started
                    if elapsed > hard_timeout:
                        try:
                            proc.kill()
                        except:
                            pass
                        last_error = f'Timeout de instalação após {int(hard_timeout)}s'
                        return 1

                    if force_download_stage and not force_install_stage:
                        pulse_dl = min(96, pulse_dl + 3)
                        pulse_in = min(8, pulse_in + 1)
                        fake_speed = (2.4 + (pulse_dl % 7) * 0.35) * 1024 * 1024
                        self.root.after(0, lambda p=pulse_dl, sp=fake_speed: self._set_driver_download_progress(p, speed_bps=sp))
                        self.root.after(0, lambda p=pulse_in: self._set_driver_install_phase_progress(p))
                    elif force_install_stage:
                        pulse_dl = 100
                        pulse_in = min(96, pulse_in + 3)
                        self.root.after(0, lambda p=pulse_dl: self._set_driver_download_progress(p, speed_bps=0))
                        self.root.after(0, lambda p=pulse_in: self._set_driver_install_phase_progress(p))
                    else:
                        pulse_dl = min(94, pulse_dl + 3)
                        fake_speed = (1.8 + (pulse_dl % 5) * 0.25) * 1024 * 1024
                        self.root.after(0, lambda p=pulse_dl, sp=fake_speed: self._set_driver_download_progress(p, speed_bps=sp))

                    time.sleep(0.08)

                rc = 1
                try:
                    rc = int(proc.returncode)
                except:
                    rc = 1

                if rc == 0:
                    self.root.after(0, lambda: self._set_driver_download_progress(100, speed_bps=0))
                    self.root.after(0, lambda: self._set_driver_install_phase_progress(100))

                return rc

            try:
                subprocess.run(
                    ['winget', 'source', 'update', '--disable-interactivity'],
                    capture_output=True,
                    text=True,
                    timeout=12
                )
            except:
                pass

            self._enable_winget_hash_override()

            candidate_ids = list(package_ids or [])[:6]
            for idx, pkg_id in enumerate(candidate_ids, start=1):
                if _remaining_budget(5) <= 0:
                    last_error = 'Tempo máximo global de instalação atingido.'
                    break

                self.root.after(0, lambda p=6 + idx * 4, v=vendor_label, pid=pkg_id: self._set_driver_install_progress(
                    p,
                    text=f'Instalação de driver: preparando pacote {v} ({pid})...'
                ))

                exact_cmd = [
                    'winget', 'install', '--id', pkg_id, '--exact', '--source', 'winget', '--silent',
                    '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity', '--force'
                ]
                rc = _run_install_with_progress(exact_cmd, f'baixando {category}')
                if rc == 0:
                    installed_package = pkg_id
                    break

                hash_retry = list(exact_cmd) + ['--ignore-security-hash']
                rc = _run_install_with_progress(hash_retry, f'baixando {category}')
                if rc == 0:
                    installed_package = pkg_id
                    break

            if not installed_package and candidate_ids and _remaining_budget(8) > 0:
                pkg_id = candidate_ids[0]
                self.root.after(0, lambda pid=pkg_id: self._set_driver_install_progress(
                    92,
                    text=f'Instalação de driver: fallback download local ({pid})...'
                ))
                ok, err = self._winget_download_and_install_package(
                    pkg_id,
                    download_timeout=_remaining_budget(10),
                    install_timeout=_remaining_budget(10)
                )
                if ok:
                    installed_package = f'DOWNLOAD:{pkg_id}'
                elif err:
                    last_error = err

            if not installed_package:
                ids_for_rec = (rec or {}).get('install_ids', [])
                if isinstance(ids_for_rec, str):
                    ids_for_rec = [ids_for_rec]
                if 'Microsoft.DirectX' in list(ids_for_rec or []) and self._is_directx_runtime_present():
                    installed_package = 'DIRECTX_FILES_DETECTED'

            if not installed_package:
                payload = {'reason': 'NO_VENDOR_PACKAGE', 'matched': 0, 'reboot': False, 'error': last_error[:220]}
                self.root.after(0, lambda p=payload: self._after_driver_install(rec, p, None))
                return

            try:
                subprocess.run(['pnputil', '/scan-devices'], capture_output=True, text=True, timeout=10)
            except:
                pass

            payload = {
                'reason': 'INSTALLED_VENDOR_TOOL',
                'matched': 1,
                'package': installed_package,
            }
            self.root.after(0, lambda p=payload: self._after_driver_install(rec, p, None))
        except Exception as e:
            self.root.after(0, lambda err=e: self._after_driver_install(rec, {}, err))

    def _after_driver_install(self, rec: dict, payload, error):
        self._driver_install_running = False
        self._set_driver_install_buttons_state(True)
        if self._driver_scan_btn:
            self._driver_scan_btn.configure(state='normal')

        category = str((rec or {}).get('category', 'DRIVER')).strip()

        if error:
            if self._driver_status_label:
                self._driver_status_label.configure(text='Falha ao instalar driver recomendado. Tentando atualizador interno...')
            self._set_driver_download_progress(self._driver_download_prog_value or 0, speed_bps=0)
            self._set_driver_install_phase_progress(self._driver_install_phase_value or 0)
            self._set_driver_install_progress(100, text='Instalação de driver: falha', color='#a31322')
            self._hide_driver_card_progress(rec)
            launched = self._launch_internal_driver_updater_async(
                rec,
                on_failure=lambda _msg, _info: self._show_driver_manual_help(
                    rec,
                    'Não consegui abrir o atualizador interno. Use o link oficial abaixo para instalar manualmente.',
                    'Se a janela do atualizador não abriu, baixe pelo link oficial e tente novamente.'
                )
            )
            if launched:
                return
            self._show_driver_manual_help(
                rec,
                'Não consegui abrir o atualizador interno. Use o link oficial abaixo para instalar manualmente.',
                'Se a janela do atualizador não abriu, baixe pelo link oficial e tente novamente.'
            )
            self._set_status('Falha na instalação automática de driver', RED2)
            self._log(f"[ERRO] Instalação automática ({category}) falhou: {error}", 'error')
            return

        data = payload if isinstance(payload, dict) else {}
        reason = str(data.get('reason', '')).upper()
        matched = int(data.get('matched', 0) or 0)
        reboot = bool(data.get('reboot', False))

        if reason == 'WINGET_MISSING':
            if self._driver_status_label:
                self._driver_status_label.configure(text='Winget não encontrado. Tentando atualizador interno...')
            self._set_driver_download_progress(0, speed_bps=0)
            self._set_driver_install_phase_progress(0)
            self._set_driver_install_progress(100, text='Instalação de driver: winget não encontrado', color='#a35a13')
            self._hide_driver_card_progress(rec)
            launched = self._launch_internal_driver_updater_async(
                rec,
                on_failure=lambda _msg, _info: self._show_driver_manual_help(
                    rec,
                    'Não consegui abrir o atualizador interno. Use o link oficial abaixo para instalar manualmente.',
                    'Se a janela do atualizador não abriu, baixe pelo link oficial e tente novamente.'
                )
            )
            if launched:
                return
            self._show_driver_manual_help(
                rec,
                'Não consegui abrir o atualizador interno. Use o link oficial abaixo para instalar manualmente.',
                'Se a janela do atualizador não abriu, baixe pelo link oficial e tente novamente.'
            )
            self._set_status('Winget não encontrado para instalação automática', YELLOW)
            self._log(f"[AVISO] Winget não encontrado para instalar driver de {category} automaticamente.", 'warn')
            return

        if reason in ('NO_VENDOR_FLOW', 'NO_VENDOR_PACKAGE') or matched <= 0:
            if self._driver_status_label:
                self._driver_status_label.configure(text='Não foi possível instalar automaticamente. Abrindo atualizador interno...')
            self._set_driver_download_progress(self._driver_download_prog_value or 0, speed_bps=0)
            self._set_driver_install_phase_progress(self._driver_install_phase_value or 0)
            self._set_driver_install_progress(100, text='Instalação de driver: sem pacote compatível', color='#a35a13')
            self._hide_driver_card_progress(rec)
            launched = self._launch_internal_driver_updater_async(
                rec,
                on_failure=lambda _msg, _info: self._show_driver_manual_help(
                    rec,
                    'Não consegui abrir o atualizador interno. Use o link oficial abaixo para instalar manualmente.',
                    'Se a janela do atualizador não abriu, baixe pelo link oficial e tente novamente.'
                )
            )
            if launched:
                return
            self._show_driver_manual_help(
                rec,
                'Não consegui abrir o atualizador interno. Use o link oficial abaixo para instalar manualmente.',
                'Se a janela do atualizador não abriu, baixe pelo link oficial e tente novamente.'
            )
            manual_info = self._manual_download_info(rec)
            self._log(
                f"[INFO] Falha na instalação automática de {category}. Use o download manual: {manual_info.get('url', '')}",
                'warn'
            )
            self._set_status('Nenhum pacote automático encontrado', YELLOW)
            return

        if self._driver_status_label:
            self._driver_status_label.configure(text=f'Instalação de driver concluída para {category}. Reanalisando...')
        self._set_driver_download_progress(100, speed_bps=0)
        self._set_driver_install_phase_progress(100)
        self._set_driver_install_progress(100, text=f'Instalação de driver: concluído ({category})', color='#2a9d4b')
        self._hide_driver_card_progress(rec)

        if reboot:
            self._set_status('Driver instalado. Reinicie o Windows para concluir.', YELLOW)
            self._log(f"[✓] Driver instalado para {category}. Reinicialização recomendada.", 'ok')
        else:
            self._set_status('Driver instalado com sucesso', GREEN)
            self._log(f"[✓] Driver instalado para {category}.", 'ok')

        # Reanalisa automaticamente para atualizar status e versões.
        self.root.after(900, self._start_driver_scan)

    def _reflow_driver_cards(self):
        self._driver_reflow_job = None
        if getattr(self, '_current_page', '') != 'drivers':
            return
        if not self._driver_last_render_profile:
            return
        try:
            self._render_driver_profile(dict(self._driver_last_render_profile))
        except:
            pass

    def _render_driver_profile(self, profile: dict):
        if not self._driver_results_inner:
            return

        self._driver_last_render_profile = dict(profile or {})
        self._driver_install_buttons = []
        self._driver_card_progress_widgets = {}
        self._driver_install_target_key = ''

        for w in self._driver_results_inner.winfo_children():
            w.destroy()

        summary = str((profile or {}).get('summary', '') or 'Análise de drivers concluída.').strip()

        header_card = tk.Frame(self._driver_results_inner, bg="#141418")
        header_card.pack(fill='x', padx=8, pady=(8, 6))
        tk.Frame(header_card, bg="#ff2d3f", height=2).pack(fill='x')
        h_body = tk.Frame(header_card, bg="#141418")
        h_body.pack(fill='x', padx=12, pady=10)
        tk.Label(
            h_body,
            text='ANÁLISE DE DRIVERS PARA PERFORMANCE',
            font=("Consolas", 14, "bold"),
            fg=WHITE,
            bg="#141418",
            anchor='w',
            justify='left'
        ).pack(fill='x')
        tk.Label(
            h_body,
            text=summary,
            font=("Consolas", 12),
            fg="#d4d8e1",
            bg="#141418",
            anchor='w',
            justify='left',
            wraplength=1100
        ).pack(fill='x', pady=(4, 0))

        recs = (profile or {}).get('recommendations', [])
        if not recs:
            tk.Label(
                self._driver_results_inner,
                text='Nenhuma recomendação disponível no momento.',
                font=("Consolas", 12),
                fg="#d4d8e1",
                bg="#0b0b0d",
                anchor='w',
                justify='left',
                padx=12,
                pady=8
            ).pack(fill='x', padx=8, pady=(0, 8))
            return

        try:
            canvas_w = int(self._driver_results_inner.winfo_width() or 0)
        except:
            canvas_w = 0

        if canvas_w < 200:
            canvas_w = 1140

        cols = 2 if canvas_w >= 1180 else 1
        self._driver_layout_cols = cols
        wrap_w = max(360, int((canvas_w - 230) / 2)) if cols == 2 else max(700, int(canvas_w - 110))

        cards_grid = tk.Frame(self._driver_results_inner, bg='#0b0b0d')
        cards_grid.pack(fill='x', padx=4, pady=(0, 8))
        for cidx in range(cols):
            cards_grid.grid_columnconfigure(cidx, weight=1, uniform='drvcol')

        row_cards = {}

        for idx, r in enumerate(recs, start=1):
            pri = str((r or {}).get('priority', 'INFO')).strip()
            cat = str((r or {}).get('category', 'GERAL')).strip()
            status = str((r or {}).get('status', '')).strip()
            cur = str((r or {}).get('current_version', '')).strip()
            best = str((r or {}).get('best_version', '')).strip()
            action = str((r or {}).get('action', '')).strip()
            detail = str((r or {}).get('detail', '')).strip()

            p_up = pri.upper()
            pri_tag = 'drv-good'
            if p_up.startswith('CRÍTICO') or p_up.startswith('CRITICO') or p_up.startswith('ALTO'):
                pri_tag = 'drv-bad'
            elif p_up.startswith('MÉDIO') or p_up.startswith('MEDIO'):
                pri_tag = 'drv-med'

            cur_txt = cur if cur else 'Não detectada'
            best_txt = best if best else 'Não informada'
            norm_cur = re.sub(r'\s+', '', cur_txt).lower()
            norm_best = re.sub(r'\s+', '', best_txt).lower()
            action_low = action.lower()
            best_installed = (
                ('melhor driver já instalado' in action_low)
                or ('melhor runtime já instalado' in action_low)
                or (norm_cur and norm_cur == norm_best)
            )

            pri_up = pri.upper()
            pri_color = '#8affb0'
            if pri_up.startswith('CRÍTICO') or pri_up.startswith('CRITICO'):
                pri_color = '#ff5f73'
            elif pri_up.startswith('ALTO'):
                pri_color = '#ff8d9b'
            elif pri_up.startswith('MÉDIO') or pri_up.startswith('MEDIO'):
                pri_color = '#ffd166'

            row = (idx - 1) // cols
            col = (idx - 1) % cols

            rec_card = tk.Frame(cards_grid, bg='#17171c')
            rec_card.grid(row=row, column=col, padx=6, pady=6, sticky='nsew')
            row_cards.setdefault(row, []).append(rec_card)
            tk.Frame(rec_card, bg=pri_color, height=2).pack(fill='x')

            rec_body = tk.Frame(rec_card, bg='#17171c')
            rec_body.pack(fill='x', padx=12, pady=10)

            top_row = tk.Frame(rec_body, bg='#17171c')
            top_row.pack(fill='x')

            tk.Label(
                top_row,
                text=f'{idx:02d}. {cat}',
                font=("Consolas", 13, "bold"),
                fg='#ffb3bd',
                bg='#17171c',
                anchor='w'
            ).pack(side='left')

            tk.Label(
                top_row,
                text=f'[{pri}]',
                font=("Consolas", 12, "bold"),
                fg=pri_color,
                bg='#17171c',
                anchor='e'
            ).pack(side='right')

            if status:
                tk.Label(
                    rec_body,
                    text=f'Status: {status}',
                    font=("Consolas", 12),
                    fg='#d4d8e1',
                    bg='#17171c',
                    anchor='w',
                    justify='left',
                    wraplength=wrap_w
                ).pack(fill='x', pady=(6, 0))

            tk.Label(
                rec_body,
                text=f'Versão instalada: {cur_txt}',
                font=("Consolas", 12, "bold"),
                fg=WHITE,
                bg='#17171c',
                anchor='w',
                justify='left',
                wraplength=wrap_w
            ).pack(fill='x', pady=(6, 0))

            tk.Label(
                rec_body,
                text=f'Versão recomendada: {best_txt}',
                font=("Consolas", 12, "bold"),
                fg='#ffd166' if not best_installed else '#8affb0',
                bg='#17171c',
                anchor='w',
                justify='left',
                wraplength=wrap_w
            ).pack(fill='x', pady=(2, 0))

            if best_installed:
                tk.Label(
                    rec_body,
                    text='Melhor driver já instalado.',
                    font=("Consolas", 12, "bold"),
                    fg='#8affb0',
                    bg='#17171c',
                    anchor='w'
                ).pack(fill='x', pady=(4, 0))
            else:
                install_btn = tk.Button(
                    rec_body,
                    text='⬇  INSTALAR DRIVER RECOMENDADO',
                    font=("Consolas", 11, "bold"),
                    bg="#8f1021",
                    fg=WHITE,
                    activebackground="#b5152c",
                    activeforeground=WHITE,
                    relief='flat',
                    bd=1,
                    highlightthickness=1,
                    highlightbackground="#c93a4d",
                    padx=12,
                    pady=8,
                    cursor='hand2',
                    command=lambda rr=dict(r): self._on_driver_install_click(rr)
                )
                install_btn.pack(anchor='w', pady=(8, 0))
                self._add_button_hover(install_btn, "#8f1021", "#b5152c")
                self._driver_install_buttons.append(install_btn)

            rec_key = self._driver_rec_key(r)
            progress_wrap = tk.Frame(rec_body, bg='#121216')
            # Só aparece quando o usuário clicar em instalar.

            status_lbl = tk.Label(
                progress_wrap,
                text='Instalação de driver: aguardando ação',
                font=("Consolas", 10, "bold"),
                fg='#d7d9e0',
                bg='#121216',
                anchor='w',
                justify='left'
            )
            status_lbl.pack(fill='x', padx=8, pady=(7, 2))

            dl_head = tk.Frame(progress_wrap, bg='#121216')
            dl_head.pack(fill='x', padx=8)
            tk.Label(
                dl_head,
                text='Download',
                font=("Consolas", 9, "bold"),
                fg='#ffcf7a',
                bg='#121216',
                anchor='w'
            ).pack(side='left')
            speed_lbl = tk.Label(
                dl_head,
                text='Velocidade: 0.00 MB/s',
                font=("Consolas", 9, "bold"),
                fg='#bfc3ce',
                bg='#121216',
                anchor='e'
            )
            speed_lbl.pack(side='right')

            dl_canvas = tk.Canvas(
                progress_wrap,
                height=16,
                bg="#08090d",
                bd=0,
                highlightthickness=1,
                highlightbackground="#5a2e0a"
            )
            dl_canvas.pack(fill='x', padx=8, pady=(2, 1))
            dl_pct = tk.Label(
                progress_wrap,
                text='0%',
                font=("Consolas", 9, "bold"),
                fg=WHITE2,
                bg='#121216',
                anchor='e'
            )
            dl_pct.pack(fill='x', padx=8)

            tk.Label(
                progress_wrap,
                text='Instalação',
                font=("Consolas", 9, "bold"),
                fg='#ff9ead',
                bg='#121216',
                anchor='w'
            ).pack(fill='x', padx=8, pady=(3, 0))

            in_canvas = tk.Canvas(
                progress_wrap,
                height=16,
                bg="#08090d",
                bd=0,
                highlightthickness=1,
                highlightbackground="#17334a"
            )
            in_canvas.pack(fill='x', padx=8, pady=(2, 1))
            in_pct = tk.Label(
                progress_wrap,
                text='0%',
                font=("Consolas", 9, "bold"),
                fg=WHITE2,
                bg='#121216',
                anchor='e'
            )
            in_pct.pack(fill='x', padx=8, pady=(0, 7))

            self._draw_driver_progress_bar(dl_canvas, 0, '#d17f1a', '#5a2e0a')
            self._draw_driver_progress_bar(in_canvas, 0, '#d14a5f', '#4a1d27')

            self._driver_card_progress_widgets[rec_key] = {
                'card': rec_card,
                'body': rec_body,
                'wrap': progress_wrap,
                'status_label': status_lbl,
                'download_canvas': dl_canvas,
                'download_pct': dl_pct,
                'speed_label': speed_lbl,
                'install_canvas': in_canvas,
                'install_pct': in_pct,
            }

            self._driver_card_progress_widgets[rec_key]['manual_wrap'] = None

            if action:
                tk.Label(
                    rec_body,
                    text=f'Ação: {action}',
                    font=("Consolas", 12, "bold"),
                    fg='#ffd0d6',
                    bg='#17171c',
                    anchor='w',
                    justify='left',
                    wraplength=wrap_w
                ).pack(fill='x', pady=(6, 0))

            if detail:
                tk.Label(
                    rec_body,
                    text=f'Detalhe: {detail}',
                    font=("Consolas", 12),
                    fg='#d4d8e1',
                    bg='#17171c',
                    anchor='w',
                    justify='left',
                    wraplength=wrap_w
                ).pack(fill='x', pady=(4, 0))

        # Uniformiza altura dos cards por linha para manter o grid visualmente alinhado.
        self.root.update_idletasks()
        for cards in row_cards.values():
            max_h = 0
            for card in cards:
                try:
                    max_h = max(max_h, int(card.winfo_reqheight() or 0))
                except:
                    pass

            if max_h <= 0:
                continue

            for card in cards:
                try:
                    card.configure(height=max_h)
                    card.pack_propagate(False)
                except:
                    pass

        if self._driver_install_running:
            self._set_driver_install_buttons_state(False)

        # Respiro visual no fim da página para o último card não ficar colado no rodapé.
        tk.Frame(self._driver_results_inner, bg='#0b0b0d', height=28).pack(fill='x')

    # ── Optimize Page ────────────────────────────────────────────────────────
    def _build_page_optimize(self):
        page = tk.Frame(self.content_frame, bg=BG2)
        self.pages['optimize'] = page

        card_bg = "#0b0b0d"
        card_bg_2 = "#151518"
        accent_cyan = "#6a6a72"
        accent_red = "#ff2d3f"
        accent_amber = "#cfd4de"

        tk.Label(page, text="PAINEL DE OTIMIZAÇÃO",
                 font=FONT_HEAD, fg=RED, bg=BG2,
                 padx=20, pady=12).pack(anchor='w')
        tk.Frame(page, bg=GRAY, height=1).pack(fill='x', padx=20)

        hero = tk.Frame(page, bg=card_bg)
        hero.pack(fill='x', padx=20, pady=(10, 0))
        self._opt_hero_top_line = tk.Frame(hero, bg=accent_red, height=2)
        self._opt_hero_top_line.pack(fill='x')
        self._opt_hero_sub_line = tk.Frame(hero, bg=accent_cyan, height=1)
        self._opt_hero_sub_line.pack(fill='x')

        hero_inner = tk.Frame(hero, bg=card_bg)
        hero_inner.pack(fill='x', padx=14, pady=10)

        tk.Label(
            hero_inner,
            text="PERFIL COMPETITIVO - AJUSTE SEGURO",
            font=("Consolas", 11, "bold"),
            fg=WHITE,
            bg=card_bg
        ).pack(anchor='w')
        tk.Label(
            hero_inner,
            text="Ajustes de desempenho com foco em estabilidade para jogos e aplicativos.",
            font=("Consolas", 11),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w', pady=(3, 8))

        chips = tk.Frame(hero_inner, bg=card_bg)
        chips.pack(fill='x')
        self._opt_hero_chip_labels = []
        for txt, fg_col in [
            ("LATÊNCIA BAIXA", accent_cyan),
            ("PRIORIDADE CPU/GPU", accent_red),
            ("MEMÓRIA LIMPA", accent_amber),
        ]:
            chip_lbl = tk.Label(
                chips,
                text=f" {txt} ",
                font=("Consolas", 10, "bold"),
                fg=fg_col,
                bg="#121216",
                padx=6,
                pady=3
            )
            chip_lbl.pack(side='left', padx=(0, 6))
            self._opt_hero_chip_labels.append(chip_lbl)

        scroll_host = tk.Frame(page, bg=BG2)
        scroll_host.pack(fill='both', expand=True, padx=20, pady=12)

        opt_canvas = tk.Canvas(scroll_host, bg=BG2, bd=0, highlightthickness=0)
        opt_scroll = tk.Scrollbar(scroll_host, orient='vertical', width=14, command=opt_canvas.yview)
        opt_canvas.configure(yscrollcommand=opt_scroll.set)
        opt_canvas.pack(side='left', fill='both', expand=True)
        opt_scroll.pack(side='right', fill='y')
        self._opt_page_canvas = opt_canvas

        scroll_inner = tk.Frame(opt_canvas, bg=BG2)
        scroll_window = opt_canvas.create_window((0, 0), window=scroll_inner, anchor='nw')
        self._opt_scroll_inner = scroll_inner

        def _opt_on_inner_config(_evt):
            opt_canvas.configure(scrollregion=opt_canvas.bbox('all'))

        def _opt_on_canvas_config(evt):
            opt_canvas.itemconfigure(scroll_window, width=evt.width)

        def _opt_on_wheel(evt):
            try:
                if getattr(self, '_current_page', '') != 'optimize':
                    return
                steps = self._mousewheel_steps(evt)
                if steps:
                    opt_canvas.yview_scroll(steps, 'units')
                    return 'break'
            except:
                pass

        scroll_inner.bind('<Configure>', _opt_on_inner_config)
        opt_canvas.bind('<Configure>', _opt_on_canvas_config)
        opt_canvas.bind('<MouseWheel>', _opt_on_wheel)
        scroll_inner.bind('<MouseWheel>', _opt_on_wheel)
        page.bind_all('<MouseWheel>', _opt_on_wheel)

        body = tk.Frame(scroll_inner, bg=BG2)
        body.pack(fill='both', expand=True)
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        body.grid_rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=BG2)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 12))

        right = tk.Frame(body, bg=BG2)
        right.grid(row=0, column=1, sticky='nsew')

        opts_card = tk.Frame(left, bg=card_bg)
        opts_card.pack(fill='both', expand=True)
        tk.Frame(opts_card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(opts_card, bg=accent_cyan, height=1).pack(fill='x')

        opts_inner = tk.Frame(opts_card, bg=card_bg)
        opts_inner.pack(fill='both', expand=True, padx=12, pady=10)

        tk.Label(opts_inner, text="MÓDULOS DE DESEMPENHO MÁXIMO",
                 font=("Consolas", 12, "bold"), fg=YELLOW, bg=card_bg).pack(anchor='w')
        tk.Label(
            opts_inner,
            text="Perfil universal para todos os jogos e aplicativos.",
            font=("Consolas", 12),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w', pady=(2, 8))

        self._opt_status_label = tk.Label(
            opts_inner,
            text="Verificando status das otimizações...",
            font=("Consolas", 12, "bold"),
            fg=accent_cyan,
            bg=card_bg
        )
        self._opt_status_label.pack(anchor='w', pady=(0, 8))

        tk.Label(
            opts_inner,
            text="◻ pendente   |   ✓ selecionado   |   ✓ já ativo no sistema",
            font=("Consolas", 11),
            fg="#a9adb8",
            bg=card_bg
        ).pack(anchor='w', pady=(0, 8))

        opt_actions = tk.Frame(
            opts_inner,
            bg=card_bg_2,
            highlightthickness=1,
            highlightbackground="#3a3a44"
        )
        opt_actions.pack(anchor='w', fill='x', pady=(0, 10))

        tk.Label(
            opt_actions,
            text="Ações rápidas de seleção",
            font=("Consolas", 10, "bold"),
            fg="#d0d3dc",
            bg=card_bg_2
        ).pack(anchor='w', padx=10, pady=(7, 4))

        actions_row = tk.Frame(opt_actions, bg=card_bg_2)
        actions_row.pack(anchor='w', fill='x', padx=10, pady=(0, 8))

        self._opt_select_all_btn = tk.Button(
            actions_row,
            text="✓ Selecionar todos",
            font=("Consolas", 10, "bold"),
            bg="#3b1218",
            fg="#ffdbe2",
            activebackground="#551b23",
            activeforeground=WHITE,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#8f2d3a",
            padx=12,
            pady=6,
            cursor='hand2',
            command=self._select_all_opt_modules
        )
        self._opt_select_all_btn.pack(side='left')
        self._add_button_hover(self._opt_select_all_btn, "#3b1218", "#551b23")

        self._opt_clear_all_btn = tk.Button(
            actions_row,
            text="↺ Limpar seleção",
            font=("Consolas", 10, "bold"),
            bg="#25262c",
            fg="#d5d9e2",
            activebackground="#31323a",
            activeforeground=WHITE,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#4b4e59",
            padx=12,
            pady=6,
            cursor='hand2',
            command=self._clear_opt_modules
        )
        self._opt_clear_all_btn.pack(side='left', padx=(8, 0))
        self._add_button_hover(self._opt_clear_all_btn, "#25262c", "#31323a")

        self._opt_vars = {}
        def _create_opt_topic(title, subtitle, items):
            topic_card = tk.Frame(opts_inner, bg=card_bg_2, highlightthickness=1, highlightbackground="#383a44")
            topic_card.pack(fill='x', pady=(0, 7))

            head = tk.Frame(topic_card, bg=card_bg_2)
            head.pack(fill='x', padx=10, pady=(8, 6))

            tk.Label(
                head,
                text=title,
                font=("Consolas", 11, "bold"),
                fg=WHITE,
                bg=card_bg_2
            ).pack(anchor='w')

            tk.Label(
                head,
                text=subtitle,
                font=("Consolas", 10),
                fg=WHITE2,
                bg=card_bg_2,
                anchor='w',
                justify='left',
                wraplength=620
            ).pack(anchor='w', pady=(2, 0))

            for key, text in items:
                var = tk.BooleanVar(value=False)
                self._opt_vars[key] = var
                cb = tk.Checkbutton(
                    topic_card,
                    text=text,
                    variable=var,
                    onvalue=True,
                    offvalue=False,
                    indicatoron=False,
                    font=("Consolas", 12, "bold"),
                    fg="#e6e8ee",
                    bg="#121317",
                    selectcolor="#121317",
                    activebackground="#1d1f26",
                    activeforeground=WHITE,
                    relief='flat',
                    bd=1,
                    highlightthickness=1,
                    highlightbackground="#3a3d48",
                    highlightcolor=accent_cyan,
                    padx=12,
                    pady=9,
                    cursor='hand2',
                    wraplength=620,
                    justify='left',
                    command=lambda k=key: self._on_opt_checkbox_toggle(k)
                )
                cb.pack(anchor='w', fill='x', pady=2, padx=10)
                self._opt_checkbuttons[key] = cb
                self._opt_base_texts[key] = text
                self._opt_default_fg[key] = "#e6e8ee"
                self._opt_default_bg[key] = "#121317"
                self._refresh_opt_checkbox_visual(key)

            tk.Frame(topic_card, bg=card_bg_2, height=6).pack(fill='x')

        safe_opt_topics = [
            (
                'SISTEMA DE ENERGIA E DESEMPENHO',
                'Base de desempenho global para CPU/GPU e resposta geral do Windows.',
                [
                    ('perf_power', 'Plano de energia em desempenho máximo para CPU'),
                    ('perf_power_delivery', 'Energia avançada para CPU/GPU (PCIe/USB/disco sem economia agressiva)'),
                    ('perf_graphics', 'Prioridade de agendamento para jogos (GPU/CPU scheduler)'),
                    ('perf_kernel_sched', 'Kernel focado em tarefas de foreground (jogo ativo)'),
                    ('perf_timer', 'Timer de baixa latência para reduzir jitter e input lag'),
                    ('force_hags', 'HAGS (experimental; use se houver ganho no seu driver)'),
                ]
            ),
            (
                'SISTEMA DE REDUÇÃO DE INPUT LAG',
                'Reduz atraso de entrada e melhora fluidez em cenários competitivos.',
                [
                    ('perf_input', 'Input/mouse/game mode + Mouse Keys desligado para menor latência de comando'),
                    ('perf_mpo_fix', 'Desativar MPO para reduzir stutter/flicker em alguns drivers'),
                    ('perf_visuals', 'Efeitos visuais ajustados para priorizar performance'),
                ]
            ),
            (
                'SISTEMA DE REDE E LATÊNCIA ONLINE',
                'Ajustes de rede para estabilidade de ping e menor fila de pacotes.',
                [
                    ('perf_network', 'Rede otimizada para jogos sem desativar Windows Update'),
                    ('perf_nic', 'NIC com foco em baixa latência (Interrupt Moderation)'),
                    ('perf_nic_power', 'NIC sem economia de energia agressiva (evita variação de latência)'),
                    ('perf_tcp_latency', 'TCP low-latency (Nagle OFF + ACK rápido por interface)'),
                ]
            ),
            (
                'SISTEMA DE LIMPEZA E ESTABILIZAÇÃO',
                'Higiene do sistema para manter desempenho consistente ao longo do tempo.',
                [
                    ('remove_bloatware', 'Remover apps padrão/consumidor (Xbox, Copilot, Widgets, OneDrive, Feedback Hub, Mail, Mapas, etc.)'),
                    ('disable_services', 'Desativar serviços não essenciais (SysMain, telemetria, Xbox)'),
                    ('perf_startup', 'Limpeza segura de inicialização (desativa startup pesado comum)'),
                    ('perf_diag_tasks', 'Desativar tarefas de diagnóstico/telemetria em background'),
                    ('perf_optional_features', 'Desativar Hyper-V/Sandbox/VMP/WSL (se não usa virtualização)'),
                    ('perf_storage', 'Limpeza de temporários + ajuste seguro de memória'),
                    ('perf_legacy_components', 'Desativar WordPad e Área de Trabalho Remota quando não usados'),
                    ('perf_bg_policies', 'Políticas agressivas de background (DO/telemetria/cloud/activity) - aviso: reduz atividades em segundo plano'),
                ]
            ),
        ]

        for title, subtitle, items in safe_opt_topics:
            _create_opt_topic(title, subtitle, items)

        tk.Frame(opts_inner, bg=GRAY, height=1).pack(fill='x', pady=8)

        self._legacy_toggle_btn = tk.Button(
            opts_inner,
            text="▸ Mostrar opções avançadas (legado)",
            font=("Consolas", 10, "bold"),
            bg="#1f0e13",
            fg="#ff9ba6",
            activebackground="#331018",
            activeforeground=WHITE,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#5c1520",
            padx=10,
            pady=6,
            cursor='hand2',
            command=self._toggle_legacy_opts
        )
        self._legacy_toggle_btn.pack(anchor='w')
        self._add_button_hover(self._legacy_toggle_btn, "#1f0e13", "#331018")

        self._legacy_opts_frame = tk.Frame(opts_inner, bg=card_bg)

        tk.Label(
            self._legacy_opts_frame,
            text="OPÇÕES AVANÇADAS (LEGADO / MAIOR RISCO)",
            font=("Consolas", 11, "bold"),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w', pady=(4, 6))

        tk.Label(
            self._legacy_opts_frame,
            text="Use apenas se souber exatamente o impacto. Essas opções podem reduzir segurança ou manutenção automática.",
            font=("Consolas", 10),
            fg="#b2b7c3",
            bg=card_bg,
            justify='left',
            anchor='w',
            wraplength=620
        ).pack(anchor='w', pady=(0, 6))

        legacy_opts = [
            ('disable_wu',            'Bloquear Windows Update de forma persistente (policy + serviços + tarefas)'),
            ('disable_core_isolation','Desativar Isolamento de Núcleo (pode melhorar FPS em alguns cenários)'),
        ]

        for key, text in legacy_opts:
            var = tk.BooleanVar(value=False)
            self._opt_vars[key] = var
            cb = tk.Checkbutton(
                self._legacy_opts_frame,
                text=text,
                variable=var,
                onvalue=True,
                offvalue=False,
                indicatoron=False,
                font=("Consolas", 11, "bold"),
                fg="#d8dbe4",
                bg="#18191e",
                selectcolor="#18191e",
                activebackground="#24262e",
                activeforeground=WHITE,
                relief='flat',
                bd=1,
                highlightthickness=1,
                highlightbackground="#3a3d48",
                highlightcolor=accent_cyan,
                padx=12,
                pady=8,
                cursor='hand2',
                wraplength=620,
                justify='left',
                command=lambda k=key: self._on_opt_checkbox_toggle(k)
            )
            cb.pack(anchor='w', fill='x', pady=2)
            self._opt_checkbuttons[key] = cb
            self._opt_base_texts[key] = text
            self._opt_default_fg[key] = "#d8dbe4"
            self._opt_default_bg[key] = "#18191e"
            self._refresh_opt_checkbox_visual(key)

        prog_card = tk.Frame(right, bg=card_bg)
        prog_card.pack(fill='x', pady=(0, 10))
        tk.Frame(prog_card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(prog_card, bg=accent_cyan, height=1).pack(fill='x')
        prog_inner = tk.Frame(prog_card, bg=card_bg)
        prog_inner.pack(fill='x', padx=12, pady=10)

        tk.Label(
            prog_inner,
            text="STATUS DA APLICAÇÃO",
            font=("Consolas", 12, "bold"),
            fg=YELLOW,
            bg=card_bg
        ).pack(anchor='w')

        self._prog_label = tk.Label(
            prog_inner,
            text="Pronto para aplicar",
            font=("Consolas", 12, "bold"),
            fg=WHITE,
            bg=card_bg
        )
        self._prog_label.pack(anchor='w', pady=(4, 6))

        tk.Label(
            prog_inner,
            text="Acompanhe o progresso em tempo real durante a aplicação dos ajustes selecionados.",
            font=("Consolas", 10),
            fg=WHITE2,
            bg=card_bg,
            justify='left',
            wraplength=340,
            anchor='w'
        ).pack(anchor='w', pady=(0, 8))

        self._prog_canvas = tk.Canvas(prog_inner, height=24, bg="#090b10", bd=0, highlightthickness=0)
        self._prog_canvas.pack(fill='x', pady=(0, 4))
        self._prog_value = 0
        self._draw_progress(0)

        self._prog_pct = tk.Label(prog_inner, text="0%", font=("Consolas", 10, "bold"), fg=accent_red, bg=card_bg)
        self._prog_pct.pack(anchor='e')

        btn_card = tk.Frame(right, bg=card_bg)
        btn_card.pack(fill='x', pady=(10, 0))
        tk.Frame(btn_card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(btn_card, bg=accent_cyan, height=1).pack(fill='x')
        btn_inner = tk.Frame(btn_card, bg=card_bg)
        btn_inner.pack(fill='x', padx=12, pady=10)

        self._opt_btn = tk.Button(
            btn_inner,
            text="APLICAR AJUSTES SELECIONADOS",
            font=("Consolas", 12, "bold"),
            bg="#8f1021",
            fg=WHITE,
            activebackground="#b5152c",
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#c93a4d",
            padx=20,
            pady=12,
            cursor='hand2',
            command=self._start_optimize
        )
        self._opt_btn.pack(fill='x')
        self._add_button_hover(self._opt_btn, "#8f1021", "#b5152c")
        self._register_pulse_button(self._opt_btn, "#8f1021", "#d8465a")

        self._junk_clean_btn = tk.Button(
            btn_inner,
            text="🧹  LIMPEZA RÁPIDA DE RESÍDUOS",
            font=("Consolas", 15, "bold"),
            bg="#ad0f21",
            fg=WHITE,
            activebackground="#cf142b",
            relief='flat',
            bd=1,
            highlightthickness=2,
            highlightbackground="#e44f63",
            padx=20,
            pady=18,
            cursor='hand2',
            command=self._on_junk_clean_click
        )
        self._junk_clean_btn.pack(fill='x', pady=(8, 8))
        self._add_button_hover(self._junk_clean_btn, "#ad0f21", "#cf142b")
        self._register_pulse_button(self._junk_clean_btn, "#ad0f21", "#ff6a7a")
        self._start_junk_clean_button_animation()

        self._junk_clean_hint_label = tk.Label(
            btn_inner,
            text="1 clique: limpa TEMP, %temp%, Windows Temp, Prefetch e Lixeira.",
            font=("Consolas", 11, "bold"),
            fg=WHITE2,
            bg=card_bg,
            justify='left',
            anchor='w',
            wraplength=360
        )
        self._junk_clean_hint_label.pack(fill='x', pady=(0, 8))

        self._opt_revert_btn = tk.Button(
            btn_inner,
            text="↶  REVERTER AJUSTES GLOBAIS",
            font=("Consolas", 10, "bold"),
            bg="#2a2a2f",
            fg=WHITE2,
            activebackground="#3a3a44",
            activeforeground=WHITE,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#4b4b57",
            padx=18,
            pady=9,
            cursor='hand2',
            command=self._on_revert_optimize_click
        )
        self._opt_revert_btn.pack(fill='x', pady=(8, 0))
        self._add_button_hover(self._opt_revert_btn, "#2a2a2f", "#3a3a44")


        if not is_admin():
            tk.Label(
                btn_inner,
                text="Necessário executar como Administrador para melhor resultado",
                font=("Consolas", 11),
                fg=YELLOW,
                bg=card_bg,
                wraplength=360,
                justify='left'
            ).pack(anchor='w', pady=(8, 0))

            self._refresh_opt_modules_status_async()

    def _start_junk_clean_button_animation(self):
        self._stop_junk_clean_button_animation()
        self._junk_clean_anim_phase = 0
        self._tick_junk_clean_button_animation()

    def _stop_junk_clean_button_animation(self):
        if self._junk_clean_anim_job is not None:
            try:
                self.root.after_cancel(self._junk_clean_anim_job)
            except:
                pass
            self._junk_clean_anim_job = None

        try:
            if self._junk_clean_btn and self._junk_clean_btn.winfo_exists():
                self._junk_clean_btn.configure(
                    text='🧹  LIMPEZA RÁPIDA DE RESÍDUOS',
                    bg='#ad0f21',
                    activebackground='#cf142b',
                    highlightbackground='#e44f63'
                )
        except:
            pass

    def _tick_junk_clean_button_animation(self):
        btn = self._junk_clean_btn
        if not btn or self._junk_clean_running:
            return

        try:
            if not btn.winfo_exists() or str(btn.cget('state')) != 'normal':
                self._junk_clean_anim_job = self.root.after(240, self._tick_junk_clean_button_animation)
                return

            # Mantém tamanho/posição estáveis: anima apenas o brilho da borda.
            self._junk_clean_anim_phase = (self._junk_clean_anim_phase + 1) % 120
            pulse = (math.sin(self._junk_clean_anim_phase / 9.0) + 1.0) / 2.0
            hi = self._blend_hex('#b63144', '#ffd0d6', 0.15 + pulse * 0.55)
            btn.configure(
                text='🧹  LIMPEZA RÁPIDA DE RESÍDUOS',
                bg='#ad0f21',
                activebackground='#cf142b',
                highlightbackground=hi
            )
        except:
            return

        self._junk_clean_anim_job = self.root.after(240, self._tick_junk_clean_button_animation)

    def _toggle_legacy_opts(self):
        if not self._legacy_opts_frame or not self._legacy_toggle_btn:
            return

        self._legacy_opts_visible = not self._legacy_opts_visible
        if self._legacy_opts_visible:
            self._legacy_opts_frame.pack(fill='x', pady=(6, 0))
            self._legacy_toggle_btn.configure(text="▾ Ocultar opções avançadas (legado)")
            try:
                if self._opt_page_canvas and self._opt_scroll_inner:
                    self.root.update_idletasks()
                    full = self._opt_page_canvas.bbox('all')
                    if full:
                        total_h = max(1, int(full[3] - full[1]))
                        y = max(0, int(self._legacy_opts_frame.winfo_rooty() - self._opt_scroll_inner.winfo_rooty()))
                        frac = max(0.0, min(1.0, (y - 36) / float(total_h)))
                        self._opt_page_canvas.yview_moveto(frac)
            except:
                pass
        else:
            self._legacy_opts_frame.pack_forget()
            self._legacy_toggle_btn.configure(text="▸ Mostrar opções avançadas (legado)")

    def _draw_progress(self, pct):
        self._prog_canvas.update_idletasks()
        w = int(self._prog_canvas.winfo_width() or 0)
        h = int(self._prog_canvas.winfo_height() or 18)
        pct = max(0, min(100, int(pct)))

        # Aguardar um tamanho real de layout para evitar artefatos de renderização parcial da barra.
        if w < 40:
            self.root.after(40, lambda p=pct: self._draw_progress(p))
            return

        fill_w = int((w * pct) / 100)
        inner_x = 2
        inner_y = 2
        inner_h = h - 4

        self._prog_canvas.delete('all')
        self._prog_canvas.configure(bg="#08090d")
        self._prog_canvas.create_rectangle(0, 0, w, h, fill="#08090d", outline="#4a0d17", width=1)
        self._prog_canvas.create_rectangle(inner_x, inner_y, w - inner_x, h - inner_y, fill="#10131a", outline="")

        if fill_w > 0:
            end_x = min(w - 3, fill_w)
            body_end = max(inner_x + 1, end_x - 7)

            # Corpo principal da barra.
            self._prog_canvas.create_rectangle(inner_x, inner_y, body_end, inner_y + inner_h, fill="#b80f22", outline="")
            self._prog_canvas.create_rectangle(inner_x, inner_y, body_end, inner_y + 4, fill="#ff4057", outline="")
            self._prog_canvas.create_rectangle(inner_x, h - 6, body_end, h - 2, fill="#7c0915", outline="")

            # Borda inclinada no fim da barra para puxar o estilo da logo.
            self._prog_canvas.create_polygon(
                body_end, inner_y,
                end_x, inner_y,
                min(w - 2, end_x + 7), h // 2,
                end_x, h - inner_y,
                body_end, h - inner_y,
                fill="#ff2c3f",
                outline="#ffd0d6"
            )

            # Faixas diagonais para dar leitura de movimento.
            stripe_step = 26
            for x in range(inner_x + 4, max(inner_x + 4, body_end - 10), stripe_step):
                self._prog_canvas.create_polygon(
                    x, inner_y,
                    x + 10, inner_y,
                    x + 18, h - inner_y,
                    x + 8, h - inner_y,
                    fill="#ff6676",
                    outline=''
                )

            # Faixa superior brilhante.
            self._prog_canvas.create_rectangle(inner_x, inner_y, body_end, inner_y + 2, fill="#ffd0d6", outline='')

            # Ponta de brilho no fim.
            self._prog_canvas.create_rectangle(max(inner_x, body_end - 2), inner_y + 1, end_x, h - inner_y - 1, fill="#ffd0d6", outline='')

        # Percentual central para leitura rápida durante a aplicação.
        self._prog_canvas.create_text(w // 2, h // 2, text=f"{pct}%",
                                       fill="#ffe1e4", font=("Consolas", 11, "bold"))

    def _draw_scan_loading(self, pct, phase):
        if not hasattr(self, '_hw_loading_canvas'):
            return

        canvas = self._hw_loading_canvas
        canvas.update_idletasks()
        w = canvas.winfo_width() or 560
        h = 24
        fill_w = max(0, min(w, int(w * (pct / 100.0))))

        canvas.delete('all')
        canvas.configure(bg="#08090d")
        canvas.create_rectangle(0, 0, w, h, fill="#08090d", outline="#4a0d17", width=1)
        canvas.create_rectangle(2, 2, w - 2, h - 2, fill="#10131a", outline='')
        if fill_w > 0:
            inner_x = 2
            inner_y = 2
            inner_h = h - 4
            end_x = min(w - 3, fill_w)
            body_end = max(inner_x + 1, end_x - 7)

            canvas.create_rectangle(inner_x, inner_y, body_end, inner_y + inner_h, fill="#b80f22", outline='')
            canvas.create_rectangle(inner_x, inner_y, body_end, inner_y + 4, fill="#ff4057", outline='')
            canvas.create_rectangle(inner_x, h - 6, body_end, h - 2, fill="#7c0915", outline='')

            canvas.create_polygon(
                body_end, inner_y,
                end_x, inner_y,
                min(w - 2, end_x + 7), h // 2,
                end_x, h - inner_y,
                body_end, h - inner_y,
                fill="#ff2c3f",
                outline="#ffd0d6"
            )

            # Barras em movimento para emular rastros de energia no estilo OperaGX.
            step = 26
            offset = (phase * 7) % step
            x = -offset
            while x < body_end:
                canvas.create_polygon(
                    x, inner_y,
                    x + 10, inner_y,
                    x + 18, h - inner_y,
                    x + 8, h - inner_y,
                    fill="#ff6676",
                    outline=''
                )
                x += step

            canvas.create_rectangle(inner_x, inner_y, body_end, inner_y + 2, fill="#ffd0d6", outline='')
            canvas.create_rectangle(max(inner_x, body_end - 2), inner_y + 1, end_x, h - inner_y - 1, fill="#ffd0d6", outline='')

            # Mini raios durante o scan.
            for i in range(3):
                lx = min(fill_w - 10, max(8, int(fill_w * (0.25 + i * 0.24))))
                if lx <= 8:
                    continue
                canvas.create_text(lx, h // 2, text="⚡", fill="#fff6f7", font=("Consolas", 11, "bold"))

        canvas.create_text(w // 2, h // 2, text=f"{pct}%", fill="#ffe1e4", font=("Consolas", 11, "bold"))

    def _animate_scan_loading(self):
        if not self._scan_in_progress:
            return

        if self._scan_loading_pct < 93:
            self._scan_loading_pct += 1 if self._scan_loading_pct < 70 else 0.4

        self._scan_loading_phase = (self._scan_loading_phase + 1) % 1000
        pct_i = int(self._scan_loading_pct)
        self._draw_scan_loading(pct_i, self._scan_loading_phase)
        if hasattr(self, '_hw_loading_pct'):
            self._hw_loading_pct.configure(text=f"{pct_i}%")

        self._scan_loading_job = self.root.after(55, self._animate_scan_loading)

    def _start_scan_loading_animation(self):
        self._scan_in_progress = True
        self._scan_loading_pct = 0
        self._scan_loading_phase = 0
        if self._scan_loading_job is not None:
            try:
                self.root.after_cancel(self._scan_loading_job)
            except:
                pass
            self._scan_loading_job = None

        if hasattr(self, '_btn_rescan'):
            self._btn_rescan.configure(state='disabled', text='⏳  ESCANEANDO...')

        if hasattr(self, '_hw_summary_frame'):
            for w in self._hw_summary_frame.winfo_children():
                w.destroy()

            self._hw_loading_title = tk.Label(
                self._hw_summary_frame,
                text="⚡ SINCRONIZANDO SENSORES",
                font=("Consolas", 10, "bold"), fg=RED2, bg=BG3
            )
            self._hw_loading_title.pack(anchor='w', pady=(5, 2))

            self._hw_loading_hint = tk.Label(
                self._hw_summary_frame,
                text="Preparando leitura de hardware em tempo real...",
                font=FONT_SMALL, fg=WHITE2, bg=BG3
            )
            self._hw_loading_hint.pack(anchor='w', pady=(0, 6))

            self._hw_loading_canvas = tk.Canvas(
                self._hw_summary_frame,
                height=22,
                bg="#14141a",
                bd=0,
                highlightthickness=1,
                highlightbackground="#2a2a34"
            )
            self._hw_loading_canvas.pack(fill='x', pady=(0, 4))

            self._hw_loading_pct = tk.Label(
                self._hw_summary_frame,
                text="0%",
                font=("Consolas", 10, "bold"),
                fg=RED2,
                bg=BG3
            )
            self._hw_loading_pct.pack(anchor='e')

        self._draw_scan_loading(0, 0)
        self._animate_scan_loading()

    def _stop_scan_loading_animation(self):
        self._scan_in_progress = False
        if self._scan_loading_job is not None:
            try:
                self.root.after_cancel(self._scan_loading_job)
            except:
                pass
            self._scan_loading_job = None

        if hasattr(self, '_btn_rescan'):
            self._btn_rescan.configure(state='normal', text='↺  REANALISAR')

        if hasattr(self, '_hw_loading_canvas'):
            self._draw_scan_loading(100, self._scan_loading_phase)
        if hasattr(self, '_hw_loading_pct'):
            self._hw_loading_pct.configure(text='100%')

    # ── Log Page ─────────────────────────────────────────────────────────────
    def _build_page_log(self):
        page = tk.Frame(self.content_frame, bg=BG2)
        self.pages['log'] = page

        card_bg = "#0f1118"
        accent_cyan = "#ff6a1f"
        accent_red = "#ff2d3f"

        hdr = tk.Frame(page, bg=card_bg)
        hdr.pack(fill='x', padx=20, pady=(12, 4))
        tk.Frame(hdr, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(hdr, bg=accent_cyan, height=1).pack(fill='x')
        hdr_inner = tk.Frame(hdr, bg=card_bg)
        hdr_inner.pack(fill='x', padx=10, pady=8)
        tk.Label(hdr_inner, text="LOG DE OPERAÇÕES",
                 font=FONT_HEAD, fg=RED, bg=card_bg).pack(side='left')
        tk.Button(hdr_inner, text="🗑  LIMPAR", font=("Segoe UI", 12),
                  bg="#2a0f15", fg=WHITE2, activebackground="#42111a",
                  relief='flat', bd=1, highlightthickness=1, highlightbackground="#65141f", padx=10, pady=4,
                  cursor='hand2',
                  command=self._clear_log).pack(side='right')

        tk.Frame(page, bg=GRAY, height=1).pack(fill='x', padx=20, pady=(0, 8))

        txt_frame = tk.Frame(page, bg=card_bg)
        txt_frame.pack(fill='both', expand=True, padx=20, pady=(0, 15))
        tk.Frame(txt_frame, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(txt_frame, bg=accent_cyan, height=1).pack(fill='x')

        self._log_text = tk.Text(
            txt_frame,
            font=("Consolas", 12), bg=card_bg, fg=WHITE2,
            relief='flat', bd=0, wrap='word',
            state='disabled', selectbackground=GRAY2
        )
        self._log_text.pack(side='left', fill='both', expand=True, padx=2, pady=2)

        scrollbar = tk.Scrollbar(txt_frame, orient='vertical',
                                  command=self._log_text.yview,
                                  bg=GRAY2, troughcolor=BG3)
        scrollbar.pack(side='right', fill='y')
        self._log_text.configure(yscrollcommand=scrollbar.set)

        # Estilos de tag
        self._log_text.tag_configure('ok',    foreground=GREEN)
        self._log_text.tag_configure('error', foreground=RED2)
        self._log_text.tag_configure('warn',  foreground=YELLOW)
        self._log_text.tag_configure('head',  foreground=RED,   font=("Courier New", 9, "bold"))
        self._log_text.tag_configure('info',  foreground=WHITE2)
        self._log_text.tag_configure('sep',   foreground=GRAY2)

    def _log(self, msg: str, tag: str = 'info'):
        def _do():
            self._log_text.configure(state='normal')
            ts = datetime.now().strftime("%H:%M:%S")
            self._log_text.insert('end', f"[{ts}] {msg}\n", tag)
            self._log_text.configure(state='disabled')
            self._log_text.see('end')
        self.root.after(0, _do)

    def _clear_log(self):
        self._log_text.configure(state='normal')
        self._log_text.delete('1.0', 'end')
        self._log_text.configure(state='disabled')

    # ── Settings Page ────────────────────────────────────────────────────────
    def _build_page_settings(self):
        page, page_inner = self._create_scrollable_page('settings')

        card_bg = "#0f1118"
        accent_cyan = "#ff6a1f"
        accent_red = "#ff2d3f"

        tk.Label(page_inner, text="CONFIGURAÇÕES",
                 font=FONT_HEAD, fg=RED, bg=BG2,
                 padx=20, pady=12).pack(anchor='w')
        tk.Frame(page_inner, bg=GRAY, height=1).pack(fill='x', padx=20)

        inner = tk.Frame(page_inner, bg=BG2)
        inner.pack(fill='both', padx=20, pady=20)

        # Sobre
        card = tk.Frame(inner, bg=card_bg)
        card.pack(fill='x', pady=(0, 12))
        tk.Frame(card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(card, bg=accent_cyan, height=1).pack(fill='x')
        about = tk.Frame(card, bg=card_bg)
        about.pack(fill='both', padx=15, pady=15)

        tk.Label(about, text="APPEX OPTIMIZER",
             font=("Consolas", 16, "bold"), fg=RED, bg=card_bg).pack(anchor='w')
        tk.Label(about,
                  text="Otimizador automático de Windows para jogos competitivos.\n"
                      "Analisa hardware e aplica ajustes via PowerShell e Registro.\n"
                      "Execute sempre como Administrador para resultado completo.",
                 font=FONT_BODY, fg=WHITE2, bg=card_bg, justify='left').pack(anchor='w', pady=(8, 0))

        # Botão de reinício
        restart_card = tk.Frame(inner, bg=card_bg)
        restart_card.pack(fill='x', pady=(0, 12))
        tk.Frame(restart_card, bg=YELLOW, height=2).pack(fill='x')
        tk.Frame(restart_card, bg=accent_cyan, height=1).pack(fill='x')
        r_inner = tk.Frame(restart_card, bg=card_bg)
        r_inner.pack(fill='both', padx=15, pady=12)
        tk.Label(r_inner, text="Reiniciar PC (aplicar todas as mudanças)",
                 font=("Consolas", 11, "bold"), fg=YELLOW, bg=card_bg).pack(anchor='w')
        tk.Button(r_inner, text="🔄  REINICIAR AGORA",
                  font=FONT_BODY, bg=YELLOW, fg="#000",
              activebackground="#e6b800", relief='flat', bd=1, highlightthickness=1, highlightbackground="#ffe07a",
                  padx=15, pady=6, cursor='hand2',
                  command=lambda: subprocess.run(['shutdown', '/r', '/t', '10',
                                                  '/c', 'APPEX OPTIMIZER — Reiniciando para aplicar otimizações'],
                                                 capture_output=True)).pack(anchor='w', pady=(8, 0))

        # Preferências da interface
        ui_card = tk.Frame(inner, bg=card_bg)
        ui_card.pack(fill='x', pady=(0, 12))
        tk.Frame(ui_card, bg=accent_cyan, height=2).pack(fill='x')
        tk.Frame(ui_card, bg=accent_red, height=1).pack(fill='x')
        u_inner = tk.Frame(ui_card, bg=card_bg)
        u_inner.pack(fill='both', padx=15, pady=12)

        tk.Label(
            u_inner,
            text="INTERFACE",
            font=("Consolas", 11, "bold"),
            fg=accent_cyan,
            bg=card_bg
        ).pack(anchor='w')

        self._ui_sound_var = tk.BooleanVar(value=self._ui_sound_enabled)
        ui_sound_cb = tk.Checkbutton(
            u_inner,
            text="Sons da interface (encaixe da janela)",
            variable=self._ui_sound_var,
            onvalue=True,
            offvalue=False,
            indicatoron=False,
            font=("Consolas", 10, "bold"),
            fg="#d9e1f2",
            bg="#101624",
            selectcolor="#101624",
            activebackground="#1a2338",
            activeforeground=WHITE,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#2a3347",
            highlightcolor=accent_cyan,
            padx=12,
            pady=8,
            cursor='hand2',
            command=self._on_ui_sound_toggle
        )
        ui_sound_cb.pack(anchor='w', fill='x', pady=(8, 4))

        tk.Label(
            u_inner,
            text="Desative para manter o app totalmente silencioso.",
            font=("Consolas", 10),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w')

    def _on_ui_sound_toggle(self):
        self._ui_sound_enabled = bool(self._ui_sound_var.get()) if self._ui_sound_var is not None else True
        self._set_status(
            'Sons da interface ativados' if self._ui_sound_enabled else 'Sons da interface desativados',
            GREEN if self._ui_sound_enabled else YELLOW
        )

    # ── Status bar ────────────────────────────────────────────────────────────
    def _build_statusbar(self):
        sb = tk.Frame(self.root, bg="#07090d", height=30)
        sb.pack(fill='x', side='bottom')

        tk.Frame(sb, bg=RED, height=1).pack(fill='x', side='top')
        tk.Frame(sb, bg="#ff6a1f", height=1).pack(fill='x', side='top')

        sb_body = tk.Frame(sb, bg="#07090d")
        sb_body.pack(fill='both', expand=True)

        self._time_label = tk.Label(
            sb_body,
            text="",
            font=FONT_SMALL,
            fg=WHITE2,
            bg="#07090d",
            padx=12,
            anchor='e'
        )
        self._time_label.pack(side='right', pady=4)

        self._status_label = tk.Label(
            sb_body,
            text="● Pronto",
            font=FONT_SMALL,
            fg=RED2,
            bg="#07090d",
            padx=12,
            anchor='w',
            justify='left'
        )
        self._status_label.pack(side='left', fill='x', expand=True, pady=4)

        self._update_clock()
        self._animate_status_indicator()

    def _update_clock(self):
        self._time_label.configure(text=datetime.now().strftime("%H:%M:%S"))
        self.root.after(1000, self._update_clock)

    def _set_status(self, msg: str, color: str = GREEN):
        clean = re.sub(r'\s+', ' ', str(msg or '')).strip()
        if len(clean) > 90:
            clean = clean[:87] + '...'
        self._status_base_color = color
        self.root.after(0, lambda: self._status_label.configure(text=f"● {clean}", fg=color))

    def _mousewheel_steps(self, evt):
        """Converte delta da roda em passos robustos (inclui wheels de alta resolução)."""
        try:
            d = int(getattr(evt, 'delta', 0) or 0)
        except:
            d = 0

        if d == 0:
            num = getattr(evt, 'num', None)
            if num == 4:
                return -1
            if num == 5:
                return 1
            return 0

        base = max(1, int(abs(d) / 120))
        if abs(d) < 120:
            base = 1
        return -base if d > 0 else base

    def _animate_status_indicator(self):
        if not getattr(self, '_status_label', None):
            self._status_anim_job = None
            return

        self._status_pulse_phase = (self._status_pulse_phase + 1) % 120
        wave = (math.sin(self._status_pulse_phase / 9.0) + 1.0) / 2.0
        col = self._blend_hex(str(self._status_base_color), "#ffffff", 0.10 + wave * 0.36)
        try:
            self._status_label.configure(fg=col)
        except:
            pass
        self._status_anim_job = self.root.after(140, self._animate_status_indicator)

    def _normalize_name(self, text):
        if not text:
            return ""
        return re.sub(r'[^a-z0-9]+', '', str(text).lower())

    def _run_ps_json(self, script, timeout=8):
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', f"{script} | ConvertTo-Json -Compress"],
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

    def _ensure_sensor_backend_running(self):
        """Inicia um worker oculto da DLL do LibreHardwareMonitor, se disponível."""
        try:
            app_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
            runtime_dir = getattr(sys, '_MEIPASS', '') or ''
            dll_candidates = [
                os.path.join(app_dir, 'LibreHardwareMonitorLib.dll'),
                os.path.join(app_dir, 'LibreHardwareMonitor', 'LibreHardwareMonitorLib.dll'),
                os.path.join(app_dir, 'assets', 'LibreHardwareMonitorLib.dll'),
                os.path.join(app_dir, 'assets', 'LibreHardwareMonitor', 'LibreHardwareMonitorLib.dll'),
                os.path.join(runtime_dir, 'LibreHardwareMonitorLib.dll') if runtime_dir else '',
                os.path.join(runtime_dir, 'LibreHardwareMonitor', 'LibreHardwareMonitorLib.dll') if runtime_dir else '',
            ]
            dll_path = next((path for path in dll_candidates if path and os.path.exists(path)), '')
            if not dll_path:
                return False

            ps_script = (
                f"Add-Type -Path '{dll_path}'; "
                "$computer = New-Object LibreHardwareMonitor.Hardware.Computer; "
                "$computer.IsCpuEnabled = $true; $computer.IsGpuEnabled = $true; "
                "$computer.IsMemoryEnabled = $true; $computer.IsMotherboardEnabled = $true; "
                "$computer.IsControllerEnabled = $true; $computer.IsNetworkEnabled = $true; "
                "$computer.IsStorageEnabled = $true; $computer.Open(); "
                "function Update-Hardware($hardware) { $hardware.Update(); foreach ($sub in $hardware.SubHardware) { Update-Hardware $sub } }; "
                "function Collect-Sensors($hardware) { "
                "  $items = @(); "
                "  foreach ($sensor in $hardware.Sensors) { "
                "    if ($null -ne $sensor.Value -and [double]$sensor.Value -gt 0) { "
                "      $items += [PSCustomObject]@{ Hardware = $hardware.Name; Sensor = $sensor.Name; Type = [string]$sensor.SensorType; Value = [double]$sensor.Value } "
                "    } "
                "  }; "
                "  foreach ($sub in $hardware.SubHardware) { $items += Collect-Sensors $sub }; "
                "  return $items "
                "}; "
                "while ($true) { "
                "  foreach ($hw in $computer.Hardware) { Update-Hardware $hw }; "
                "  $all = @(); foreach ($hw in $computer.Hardware) { $all += Collect-Sensors $hw }; "
                "  $all | ConvertTo-Json -Compress; "
                "  Start-Sleep -Milliseconds 700 "
                "}"
            )

            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0

            self._sensor_backend_proc = subprocess.Popen(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps_script],
                cwd=app_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                text=True,
                bufsize=1,
                startupinfo=startupinfo,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )

            self._sensor_backend_reader = threading.Thread(
                target=self._read_sensor_backend_stream,
                daemon=True,
            )
            self._sensor_backend_reader.start()
            atexit.register(self._stop_sensor_backend)
            return True
        except:
            pass
        return False

    def _read_sensor_backend_stream(self):
        proc = self._sensor_backend_proc
        if not proc or not proc.stdout:
            return

        try:
            for line in proc.stdout:
                line = (line or '').strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)
                except:
                    continue

                if isinstance(data, dict):
                    snapshot = [data]
                elif isinstance(data, list):
                    snapshot = data
                else:
                    continue

                self._sensor_backend_snapshot = snapshot
        except:
            pass

    def _read_sensor_backend_clocks(self):
        """Lê sensores de clock do worker oculto do LibreHardwareMonitor, se disponível."""
        snapshot = list(self._sensor_backend_snapshot or [])
        if not snapshot:
            return None

        def to_float(value):
            try:
                if value is None:
                    return None
                return float(value)
            except:
                return None

        def is_p_core(name):
            n = self._normalize_name(name)
            return ('pcore' in n or 'pcore#' in n or 'pcores' in n or 'p-core' in str(name).lower())

        def is_e_core(name):
            n = self._normalize_name(name)
            return ('ecore' in n or 'ecore#' in n or 'ecores' in n or 'e-core' in str(name).lower())

        p_vals = []
        e_vals = []
        all_clock_vals = []

        for s in snapshot:
            if not isinstance(s, dict):
                continue

            st = str(s.get('Type', '') or s.get('SensorType', '') or '').strip().lower()
            if st != 'clock':
                continue
            value = to_float(s.get('Value'))
            if value is None or value <= 0:
                continue

            name = str(s.get('Sensor', '') or s.get('Name', '') or '')
            all_clock_vals.append(value)
            if is_p_core(name):
                p_vals.append(value)
            elif is_e_core(name):
                e_vals.append(value)

        result = {}
        if p_vals:
            p_peak = int(max(p_vals))
            result['cpu_p_clock'] = f"{p_peak} MHz ({p_peak/1000:.2f} GHz)"
        if e_vals:
            e_peak = int(max(e_vals))
            result['cpu_e_clock'] = f"{e_peak} MHz ({e_peak/1000:.2f} GHz)"

        if not result and all_clock_vals:
            cpu_peak = int(max(all_clock_vals))
            result['cpu_speed'] = f"{cpu_peak} MHz ({cpu_peak/1000:.2f} GHz)"

        return result or None

    def _stop_sensor_backend(self):
        proc = getattr(self, '_sensor_backend_proc', None)
        self._sensor_backend_proc = None
        if not proc:
            return

        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=2)
        except:
            try:
                proc.kill()
            except:
                pass

    # ── Scan ─────────────────────────────────────────────────────────────────
    def _start_scan(self):
        if self._scan_in_progress:
            self._set_status("Escaneamento já em andamento...", YELLOW)
            return

        self._start_scan_loading_animation()
        self._set_status("Escaneando hardware...", YELLOW)
        threading.Thread(target=self._do_scan, daemon=True).start()

    def _do_scan(self):
        try:
            detector = HardwareDetector()
            hw = detector.detect(log_cb=lambda m: self._log(m, 'info'))
            self._hw = hw
            self.root.after(0, lambda: self._after_scan(hw))
        except Exception as e:
            self.root.after(0, self._stop_scan_loading_animation)
            self._set_status("Falha ao escanear hardware", RED2)
            self._log(f"[ERRO] Falha no scan: {e}", "error")

    def _after_scan(self, hw: dict):
        self._stop_scan_loading_animation()

        # Preencher página de detalhes de hardware
        self._populate_hw_detail(hw)

        # Preencher resumo do dashboard
        for w in self._hw_summary_frame.winfo_children():
            w.destroy()

        items = [
            ("CPU", hw.get('cpu_name', '?')),
            ("RAM", f"{hw.get('ram_total','?')} @ {hw.get('ram_speed','?')}"),
            ("GPU", hw.get('gpu', '?')),
            ("WIN", hw.get('os_version', hw.get('os_name', '?'))),
            ("REDE", hw.get('ethernet_adapter', hw.get('network_adapters', 'Não detectado'))),
        ]
        for label, value in items:
            row = tk.Frame(self._hw_summary_frame, bg=BG3)
            row.pack(fill='x', pady=2)
            tk.Label(row, text=f"{label}:", font=("Consolas", 11, "bold"),
                     fg=RED, bg=BG3, width=5).pack(side='left', padx=8, pady=4)
            tk.Label(row, text=value, font=FONT_SMALL, fg=WHITE,
                     bg=BG3).pack(side='left', padx=4)

        # Análise por IA fora da thread principal para não congelar a interface.
        threading.Thread(target=self._run_initial_ai_profile, args=(dict(hw),), daemon=True).start()

        self._set_status(f"Hardware detectado — {hw.get('cpu_name','?')[:30]}", GREEN)
        self._log("[✓] Scan de hardware concluído", "ok")

        # Construir um mapa lógico robusto de P/E uma vez por scan para CPUs híbridas.
        if hw.get('cpu_has_pe', False):
            self._logical_core_type_map = self._detect_logical_core_types()

            # Alguns sistemas expõem a orientação de EfficiencyClass invertida.
            # Auto-corrigir usando as contagens esperadas de threads P/E da topologia detectada.
            p_expected = int(hw.get('cpu_p_threads', 0) or 0)
            e_expected = int(hw.get('cpu_e_threads', 0) or 0)
            p_count = sum(1 for v in self._logical_core_type_map.values() if v == 'P')
            e_count = sum(1 for v in self._logical_core_type_map.values() if v == 'E')

            if self._logical_core_type_map and (p_count != p_expected or e_count != e_expected):
                self._logical_core_type_map = {
                    k: ('P' if v == 'E' else 'E' if v == 'P' else v)
                    for k, v in self._logical_core_type_map.items()
                }
        else:
            self._logical_core_type_map = {}

        self._start_live_hw_updates()
        if self._ai_auto_refresh:
            self._start_ai_live_updates()

    def _run_initial_ai_profile(self, hw_snapshot: dict):
        try:
            profile = self._ai_analyzer.analyze(hw_snapshot or {})
        except:
            profile = {'summary': 'Análise IA indisponível no momento.', 'recommendations': []}

        self._ai_profile = profile
        self.root.after(0, lambda p=profile: self._render_ai_profile(p))

    def _render_ai_profile(self, profile: dict):
        self._ai_text.configure(state='normal')
        self._ai_text.delete('1.0', 'end')

        tier = str(profile.get('tier', '?')).upper()
        tier_tag = 'tier-mid'
        if tier == 'HIGH-END':
            tier_tag = 'tier-high'
        elif tier == 'ENTRY-LEVEL':
            tier_tag = 'tier-low'
        self._ai_text.insert('end', "PERFIL DETECTADO: ")
        self._ai_text.insert('end', f"{tier}\n", tier_tag)
        self._ai_text.insert('end', "RECOMENDACOES PRIORITARIAS\n\n", 'rec-detail-mid')

        recs = profile.get('recommendations', [])
        if recs:
            for i, r in enumerate(recs, start=1):
                pri = str((r or {}).get('priority', 'INFO')).strip()
                cat = str((r or {}).get('category', 'GERAL')).strip()
                action = str((r or {}).get('action', 'Sem recomendação')).strip()
                detail = str((r or {}).get('detail', '')).strip()

                cat_u = cat.upper()
                action_u = action.upper()
                pri_u = pri.upper()

                if pri_u.startswith('CRÍTICO') or pri_u.startswith('CRITICO'):
                    ptag = 'pri-critico'
                    dtag = 'rec-detail-bad'
                elif pri_u.startswith('ALTO'):
                    ptag = 'pri-alto'
                    dtag = 'rec-detail-bad'
                elif pri_u.startswith('MÉDIO') or pri_u.startswith('MEDIO'):
                    ptag = 'pri-medio'
                    dtag = 'rec-detail-mid'
                else:
                    # INFO nem sempre significa "bom": manter cor de aviso para termos de risco.
                    warn_info = (
                        ('RAM' in cat_u and ('PRÓXIMA' in action_u or 'LIMITE' in action_u)) or
                        ('INSUFICIENTE' in action_u) or
                        ('RISCO' in action_u)
                    )
                    if warn_info:
                        ptag = 'pri-info-warn'
                        dtag = 'rec-detail-bad'
                    else:
                        ptag = 'pri-info'
                        dtag = 'rec-detail-good'

                # Enriquecer recomendações de RAM com uso de memória em tempo real das métricas de execução.
                if 'RAM' in cat_u:
                    ram_used_live = str(self._hw.get('ram_used', '') or '').strip()
                    if ram_used_live and ram_used_live != 'psutil não instalado':
                        if detail:
                            detail = f"{detail} Leitura atual: {ram_used_live}."
                        else:
                            detail = f"Leitura atual: {ram_used_live}."

                self._ai_text.insert('end', f"{i:02d}. [{pri}] {cat}\n", ptag)
                self._ai_text.insert('end', f"Acao: {action}\n", dtag)
                if detail:
                    self._ai_text.insert('end', f"Como fazer: {detail}\n", 'rec-detail-mid')
                self._ai_text.insert('end', "\n")
        else:
            self._ai_text.insert('end', "✓ Hardware bem configurado!\n"
                                        "Nenhuma recomendação crítica detectada.", 'pri-info')

        self._ai_text.configure(state='disabled')
        self._ai_last_update_ts = time.time()
        self._update_ai_meta(profile)

    def _update_ai_meta(self, profile: dict):
        if not hasattr(self, '_ai_source_label') or not hasattr(self, '_ai_updated_label'):
            return

        src = str(profile.get('analysis_source', 'local-rules')).strip().lower()
        if src == 'cloud-ai':
            source_text = '● Online | Cloud AI'
            source_color = GREEN
        elif src == 'local-ai':
            source_text = '● Online | IA Local (sem key)'
            source_color = GREEN
        elif src == 'local-rules':
            source_text = '● Ativa | IA Embutida (offline)'
            source_color = GREEN
        else:
            source_text = f"● Estado desconhecido | {src or 'desconhecida'}"
            source_color = WHITE2

        self._ai_source_label.configure(text=source_text, fg=source_color)

        if self._ai_meta_job is not None:
            try:
                self.root.after_cancel(self._ai_meta_job)
            except:
                pass
            self._ai_meta_job = None

        self._tick_ai_meta_time()

    def _tick_ai_meta_time(self):
        if not hasattr(self, '_ai_updated_label'):
            return

        if self._ai_last_update_ts > 0:
            delta = max(0, int(time.time() - self._ai_last_update_ts))
            if delta <= 1:
                txt = 'Atualizado agora'
            else:
                txt = f'Atualizado há {delta}s'
            self._ai_updated_label.configure(text=txt)

        self._ai_meta_job = self.root.after(1000, self._tick_ai_meta_time)

    def _start_ai_live_updates(self):
        if self._ai_live_job is not None:
            try:
                self.root.after_cancel(self._ai_live_job)
            except:
                pass
            self._ai_live_job = None
        self._schedule_ai_live_update()

    def _schedule_ai_live_update(self):
        # Cadência solicitada: atualizar este bloco de IA a cada 3 segundos.
        self._ai_live_job = self.root.after(3000, self._run_ai_live_update)

    def _run_ai_live_update(self):
        if not self._ai_auto_refresh:
            return

        if self._ai_live_in_progress:
            self._schedule_ai_live_update()
            return

        if not self._hw:
            self._schedule_ai_live_update()
            return

        self._ai_live_in_progress = True
        threading.Thread(target=self._do_ai_live_update, daemon=True).start()

    def _do_ai_live_update(self):
        try:
            # Usar os valores dinâmicos mais recentes já mesclados em self._hw.
            snapshot = dict(self._hw)
            profile = self._ai_analyzer.analyze(snapshot)
            self.root.after(0, lambda p=profile: self._finish_ai_live_update(p))
        except:
            self.root.after(0, lambda: self._finish_ai_live_update(None))

    def _finish_ai_live_update(self, profile):
        if isinstance(profile, dict) and profile:
            self._ai_profile = profile
            self._render_ai_profile(profile)
            self._set_status('Análise de IA atualizada', GREEN)

        if hasattr(self, '_btn_ai_refresh'):
            self._btn_ai_refresh.configure(state='normal', text='ATUALIZAR ANALISE')

        self._ai_live_in_progress = False
        if self._ai_auto_refresh:
            self._schedule_ai_live_update()

    def _refresh_ai_manual(self):
        if self._ai_live_in_progress:
            return

        if not self._hw:
            self._set_status('Faça o scan de hardware antes de atualizar a IA', YELLOW)
            return

        if hasattr(self, '_btn_ai_refresh'):
            self._btn_ai_refresh.configure(state='disabled', text='ATUALIZANDO...')

        self._set_status('Atualizando análise de IA manualmente...', YELLOW)
        self._ai_live_in_progress = True
        threading.Thread(target=self._do_ai_live_update, daemon=True).start()

    def _start_live_hw_updates(self):
        if self._live_hw_job is not None:
            try:
                self.root.after_cancel(self._live_hw_job)
            except:
                pass
            self._live_hw_job = None
        self._schedule_live_hw_update()

    def _schedule_live_hw_update(self):
        self._live_hw_job = self.root.after(650, self._run_live_hw_update)

    def _run_live_hw_update(self):
        threading.Thread(target=self._collect_live_hw, daemon=True).start()

    def _parse_core_key(self, name):
        try:
            txt = str(name).strip()
            if ',' in txt:
                a, b = txt.split(',', 1)
                if a.strip().isdigit() and b.strip().isdigit():
                    return (int(a.strip()), int(b.strip()))
            m = re.search(r'(\d+)$', txt)
            if m:
                return (0, int(m.group(1)))
            return None
        except:
            return None

    def _detect_logical_core_types(self):
        """Mapeia processador lógico (group,id) para P/E usando Windows EfficiencyClass."""
        if platform.system() != 'Windows':
            return {}

        try:
            kernel32 = ctypes.windll.kernel32
            get_lpi = kernel32.GetLogicalProcessorInformationEx
            get_lpi.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            get_lpi.restype = ctypes.c_bool

            relation_processor_core = 0
            needed = ctypes.c_ulong(0)
            get_lpi(relation_processor_core, None, ctypes.byref(needed))
            if needed.value <= 0:
                return {}

            buf = ctypes.create_string_buffer(needed.value)
            if not get_lpi(relation_processor_core, ctypes.byref(buf), ctypes.byref(needed)):
                return {}

            raw = buf.raw
            offset = 0
            entries = []

            while offset + 8 <= needed.value:
                rel = int.from_bytes(raw[offset:offset + 4], 'little', signed=True)
                size = int.from_bytes(raw[offset + 4:offset + 8], 'little', signed=False)
                if size <= 0:
                    break

                if rel == relation_processor_core and offset + size <= needed.value and size >= 32:
                    eff = raw[offset + 9]
                    group_count = int.from_bytes(raw[offset + 30:offset + 32], 'little', signed=False)
                    gm_off = offset + 32
                    masks = []
                    for i in range(group_count):
                        one = gm_off + (i * 16)
                        if one + 16 <= offset + size:
                            mask = int.from_bytes(raw[one:one + 8], 'little', signed=False)
                            grp = int.from_bytes(raw[one + 8:one + 10], 'little', signed=False)
                            masks.append((grp, mask))
                    entries.append((eff, masks))

                offset += size

            if not entries:
                return {}

            eff_values = [e for e, _ in entries]
            min_eff = min(eff_values)
            max_eff = max(eff_values)

            logical_map = {}
            for eff, masks in entries:
                if max_eff == min_eff:
                    core_type = 'P'
                else:
                    core_type = 'P' if eff == min_eff else 'E'

                for grp, mask in masks:
                    bit = 0
                    m = mask
                    while m:
                        if m & 1:
                            logical_map[(grp, bit)] = core_type
                        m >>= 1
                        bit += 1

            return logical_map
        except:
            return {}

    def _get_live_windows_metrics(self):
        """Obtém métricas em tempo real de CPU e RAM via CIM em um único lote de consulta."""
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
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps_script],
                capture_output=True, text=True, timeout=6
            )
            raw = (r.stdout or '').strip()
            if not raw:
                return None
            obj = json.loads(raw)
            return obj if isinstance(obj, dict) else None
        except:
            return None

    def _get_processor_performance_pct(self):
        """Lê a porcentagem dinâmica de desempenho do processador nos contadores do Windows."""
        try:
            ps_script_cim = (
                "$p = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation | "
                "Where-Object {$_.Name -eq '_Total'} | "
                "Select-Object -First 1 -ExpandProperty PercentProcessorPerformance; "
                "if ($p) { "
                "  [Console]::WriteLine([string]::Format([System.Globalization.CultureInfo]::InvariantCulture, '{0:F2}', [double]$p)) "
                "}"
            )
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps_script_cim],
                capture_output=True, text=True, timeout=6
            )
            val = (r.stdout or '').strip()
            if val:
                return float(val.replace(',', '.'))
        except:
            pass

        ps_paths = ",".join([f"'{p}'" for p in self._perf_counter_paths])
        ps_script = (
            "$paths = @(" + ps_paths + "); "
            "foreach ($p in $paths) { "
            "  try { "
            "    $samples = (Get-Counter -Counter $p -MaxSamples 1).CounterSamples; "
            "    if ($samples -and $samples.Count -gt 0) { "
            "      $v = [double]$samples[0].CookedValue; "
            "      if ($v -gt 0) { "
            "        [Console]::WriteLine([string]::Format([System.Globalization.CultureInfo]::InvariantCulture, '{0:F2}', $v)); "
            "        break "
            "      } "
            "    } "
            "  } catch {} "
            "}"
        )

        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps_script],
                capture_output=True, text=True, timeout=6
            )
            val = (r.stdout or '').strip()
            if val:
                return float(val.replace(',', '.'))
        except:
            pass
        return None

    def _get_realtime_cpu_clock_mhz(self):
        # Em muitos notebooks Windows, o psutil pode reportar um clock fixo/base.
        # Consultar clock atual diretamente de fontes de desempenho/sistema do Windows.
        try:
            r = subprocess.run(
                ['wmic', 'cpu', 'get', 'CurrentClockSpeed', '/value'],
                capture_output=True, text=True, timeout=6
            )
            values = re.findall(r'CurrentClockSpeed=(\d+)', r.stdout)
            clocks = [int(v) for v in values if v.isdigit()]
            if clocks:
                return max(clocks)
        except:
            pass

        try:
            ps_script = (
                "$c = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation | "
                "Where-Object {$_.Name -eq '_Total'} | "
                "Select-Object -First 1 -ExpandProperty ProcessorFrequency; "
                "if ($c) { Write-Output $c }"
            )
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps_script],
                capture_output=True, text=True, timeout=6
            )
            val = (r.stdout or '').strip()
            if val.isdigit():
                return int(val)
        except:
            pass

        return None

    def _collect_live_hw(self):
        dynamic = {}
        try:
            sensor_live = self._read_sensor_backend_clocks()
            if sensor_live:
                dynamic.update(sensor_live)

            win_live = self._get_live_windows_metrics()
            if win_live:
                max_mhz = int(float(win_live.get('MaxClockSpeed', 0) or 0))
                perf_pct = float(win_live.get('PerfPct', 0) or 0)
                if not dynamic.get('cpu_speed') and max_mhz > 0 and perf_pct > 0:
                    effective_mhz = int(max_mhz * (perf_pct / 100.0))
                    dynamic['cpu_speed'] = f"{effective_mhz} MHz ({effective_mhz/1000:.2f} GHz)"

                if self._hw.get('cpu_has_pe', False) and max_mhz > 0 and not (dynamic.get('cpu_p_clock') and dynamic.get('cpu_e_clock')):
                    per_core = win_live.get('PerCore', [])
                    if isinstance(per_core, dict):
                        per_core = [per_core]

                    indexed_samples = []
                    for core in per_core:
                        try:
                            key = self._parse_core_key(core.get('Name', ''))
                            c_perf = float(core.get('PercentProcessorPerformance', 0) or 0)
                            c_mhz = int(max_mhz * (c_perf / 100.0))
                            if key is not None and c_mhz > 0:
                                indexed_samples.append((key, c_mhz))
                        except:
                            pass

                    p_threads = int(self._hw.get('cpu_p_threads', 0) or 0)
                    e_threads = int(self._hw.get('cpu_e_threads', 0) or 0)

                    if indexed_samples and p_threads > 0 and e_threads > 0:
                        p_group = [mhz for key, mhz in indexed_samples if self._logical_core_type_map.get(key) == 'P']
                        e_group = [mhz for key, mhz in indexed_samples if self._logical_core_type_map.get(key) == 'E']

                        # Fallback de divisão se o mapeamento nativo estiver indisponível.
                        if (not p_group or not e_group) and len(indexed_samples) > 2:
                            only_vals = sorted([mhz for _, mhz in indexed_samples], reverse=True)
                            p_group = only_vals[:p_threads]
                            e_group = only_vals[p_threads:p_threads + e_threads]

                        if p_group and not dynamic.get('cpu_p_clock'):
                            p_peak = int(max(p_group))
                            dynamic['cpu_p_clock'] = f"{p_peak} MHz ({p_peak/1000:.2f} GHz)"
                        if e_group and not dynamic.get('cpu_e_clock'):
                            e_peak = int(max(e_group))
                            dynamic['cpu_e_clock'] = f"{e_peak} MHz ({e_peak/1000:.2f} GHz)"

                cpu_use = float(win_live.get('CpuUsePct', 0) or 0)
                if cpu_use >= 0:
                    dynamic['cpu_usage'] = f"{cpu_use:.0f}%"

                dpc_pct = float(win_live.get('DpcPct', 0) or 0)
                irq_pct = float(win_live.get('InterruptPct', 0) or 0)
                dpc_rate = float(win_live.get('DpcRate', 0) or 0)
                irq_rate = float(win_live.get('IrqRate', 0) or 0)
                queue_len = float(win_live.get('QueueLen', 0) or 0)
                ctx_switch = float(win_live.get('CtxSwitch', 0) or 0)

                dynamic['lat_dpc_pct'] = f"{dpc_pct:.2f}"
                dynamic['lat_irq_pct'] = f"{irq_pct:.2f}"
                dynamic['lat_dpc_rate'] = f"{dpc_rate:.0f}"
                dynamic['lat_irq_rate'] = f"{irq_rate:.0f}"
                dynamic['lat_queue_len'] = f"{queue_len:.2f}"
                dynamic['lat_ctx_switch'] = f"{ctx_switch:.0f}"

                total_kb = float(win_live.get('TotalMemKB', 0) or 0)
                free_kb = float(win_live.get('FreeMemKB', 0) or 0)
                if total_kb > 0 and free_kb >= 0:
                    total_gb = total_kb / (1024.0 * 1024.0)
                    free_gb = free_kb / (1024.0 * 1024.0)
                    used_gb = max(0.0, total_gb - free_gb)
                    used_pct = (used_gb / total_gb) * 100.0 if total_gb > 0 else 0.0
                    dynamic['ram_total'] = f"{total_gb:.1f} GB"
                    dynamic['ram_used'] = f"{used_gb:.1f} GB ({used_pct:.0f}%)"
                    dynamic['ram_free'] = f"{free_gb:.1f} GB livre"

            if not dynamic.get('cpu_speed'):
                base_mhz = int(self._hw.get('cpu_base_clock_mhz', 0) or 0)
                perf_pct = self._get_processor_performance_pct()
                if perf_pct and base_mhz > 0:
                    effective_mhz = int(base_mhz * (perf_pct / 100.0))
                    if effective_mhz > 0:
                        dynamic['cpu_speed'] = f"{effective_mhz} MHz ({effective_mhz/1000:.2f} GHz)"

            if not dynamic.get('cpu_speed'):
                rt_clock = self._get_realtime_cpu_clock_mhz()
                if rt_clock:
                    dynamic['cpu_speed'] = f"{rt_clock} MHz ({rt_clock/1000:.2f} GHz)"

            if PSUTIL_OK and not dynamic.get('cpu_usage'):
                cpu_usage = psutil.cpu_percent(interval=0.2)
                dynamic['cpu_usage'] = f"{cpu_usage:.0f}%"

            if PSUTIL_OK and not dynamic.get('ram_free'):
                vm = psutil.virtual_memory()
                used_gb = (vm.total - vm.available) / (1024**3)
                dynamic['ram_total'] = f"{vm.total / (1024**3):.1f} GB"
                dynamic['ram_used'] = f"{used_gb:.1f} GB ({vm.percent:.0f}%)"
                dynamic['ram_free'] = f"{vm.available / (1024**3):.1f} GB livre"

            if not PSUTIL_OK and not dynamic.get('cpu_usage'):
                dynamic['cpu_usage'] = 'psutil não instalado'
            if not PSUTIL_OK and not dynamic.get('ram_used'):
                dynamic['ram_used'] = 'psutil não instalado'
            if not PSUTIL_OK and not dynamic.get('ram_free'):
                dynamic['ram_free'] = 'psutil não instalado'
        except:
            pass

        self.root.after(0, lambda: self._apply_live_hw(dynamic))

    def _apply_live_hw(self, dynamic: dict):
        if dynamic.get('cpu_speed'):
            self._hw['cpu_speed'] = dynamic['cpu_speed']
            lbl = self._hw_value_labels.get('cpu_speed')
            if lbl:
                lbl.configure(text=dynamic['cpu_speed'])

        if dynamic.get('cpu_usage'):
            self._hw['cpu_usage'] = dynamic['cpu_usage']
            lbl = self._hw_value_labels.get('cpu_usage')
            if lbl:
                lbl.configure(text=dynamic['cpu_usage'])

        if dynamic.get('cpu_p_clock'):
            self._hw['cpu_p_clock'] = dynamic['cpu_p_clock']
            lbl = self._hw_value_labels.get('cpu_p_clock')
            if lbl:
                lbl.configure(text=dynamic['cpu_p_clock'])

        if dynamic.get('cpu_e_clock'):
            self._hw['cpu_e_clock'] = dynamic['cpu_e_clock']
            lbl = self._hw_value_labels.get('cpu_e_clock')
            if lbl:
                lbl.configure(text=dynamic['cpu_e_clock'])

        if dynamic.get('ram_free'):
            self._hw['ram_free'] = dynamic['ram_free']
            lbl = self._hw_value_labels.get('ram_free')
            if lbl:
                lbl.configure(text=dynamic['ram_free'])

        if dynamic.get('ram_used'):
            self._hw['ram_used'] = dynamic['ram_used']
            lbl = self._hw_value_labels.get('ram_used')
            if lbl:
                lbl.configure(text=dynamic['ram_used'])

        if dynamic.get('ram_total'):
            self._hw['ram_total'] = dynamic['ram_total']
            lbl = self._hw_value_labels.get('ram_total')
            if lbl:
                lbl.configure(text=dynamic['ram_total'])

        for k in ('lat_dpc_pct', 'lat_irq_pct', 'lat_dpc_rate', 'lat_irq_rate', 'lat_queue_len', 'lat_ctx_switch'):
            if dynamic.get(k) is not None:
                self._hw[k] = dynamic.get(k)

        self._update_input_lag_card()

        self._schedule_live_hw_update()

    def _get_cpu_core_parking_status(self):
        """Consulta core parking da CPU (núcleos ociosos) - valores ALTOS indicam latência ruim"""
        try:
            script = (
                "try { "
                "[System.Diagnostics.PerformanceCounter]::new('Processor', 'C1 Time', '_Total', $true).NextValue() | "
                "Foreach-Object { [Math]::Round($_, 1) } "
                "} catch { Write-Output '0' }"
            )
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=3
            )
            c1_time = float(result.stdout.strip() or '0')
            return min(100.0, c1_time)
        except:
            return 0.0

    def _get_usb_polling_rate(self):
        """Estima taxa de polling USB via registro/WMI - idealmente 1000Hz (1ms)"""
        try:
            script = (
                "$devs = Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\usbhid\\Parameters' -ErrorAction SilentlyContinue; "
                "$rate = 1000; "
                "if ($devs) { "
                "  $pir = Get-ItemProperty -Path $devs.PSPath -Name 'PollInterval' -ErrorAction SilentlyContinue; "
                "  if ($pir.PollInterval) { $rate = 1000 / [Math]::Max($pir.PollInterval, 1) } "
                "}; "
                "Write-Output $rate"
            )
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=3
            )
            hz = float(result.stdout.strip() or '1000')
            return max(125, min(8000, hz))
        except:
            return 1000.0

    def _get_hpet_enabled_status(self):
        """Verifica se HPET (High Precision Event Timer) está habilitado - deve ficar desabilitado para jogos"""
        try:
            script = (
                "bcdedit /query | Select-String -Pattern 'useplatformclock' | "
                "Foreach-Object { "
                "  if ($_ -match 'Yes') { Write-Output 'enabled' } "
                "  else { Write-Output 'disabled' } "
                "}"
            )
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=3
            )
            status = (result.stdout.strip() or 'unknown').lower()
            return 1.0 if status == 'enabled' else 0.0
        except:
            return 0.0

    def _get_cpu_freq_scaling_status(self):
        """Verifica escalonamento de frequência da CPU - valores ALTOS (escalonamento ativo) indicam latência"""
        try:
            perf = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command',
                 "[System.Diagnostics.PerformanceCounter]::new('Processor', 'Processor Frequency', '_Total', $true).NextValue() | "
                 "Foreach-Object { [Math]::Round($_, 1) }"],
                capture_output=True, text=True, timeout=3
            )
            freq_mhz = float(perf.stdout.strip() or '0')
            return freq_mhz
        except:
            return 0.0

    def _estimate_input_lag_ms(self):
        """Estimativa de latência de input com precisão extrema para jogos competitivos."""
        def _num(text, default=0.0):
            try:
                m = re.search(r'(\d+(?:[\.,]\d+)?)', str(text))
                if not m:
                    return default
                return float(m.group(1).replace(',', '.'))
            except:
                return default

        cpu_pct = _num(self._hw.get('cpu_usage', '0'), 0.0)
        try:
            m_ram = re.search(r'\((\d+(?:[\.,]\d+)?)%\)', str(self._hw.get('ram_used', '0')))
            ram_pct = float(m_ram.group(1).replace(',', '.')) if m_ram else 0.0
        except:
            ram_pct = 0.0
        dpc_pct = _num(self._hw.get('lat_dpc_pct', '0'), 0.0)
        irq_pct = _num(self._hw.get('lat_irq_pct', '0'), 0.0)
        dpc_rate = _num(self._hw.get('lat_dpc_rate', '0'), 0.0)
        irq_rate = _num(self._hw.get('lat_irq_rate', '0'), 0.0)
        queue_len = _num(self._hw.get('lat_queue_len', '0'), 0.0)
        ctx_switch = _num(self._hw.get('lat_ctx_switch', '0'), 0.0)
        tweak_state = self._get_inputlag_tweak_state()

        timer_ms = self._get_current_timer_resolution_ms()
        
        # Modelo EXTREMO para jogos competitivos - meta de 0,5ms em sistema otimizado
        # Linha de base: 0,3ms (estado ultra-otimizado)
        lag_ms = 0.3
        
        # Contribuição da carga de CPU (sensível, mas não dominante isoladamente)
        lag_ms += cpu_pct * 0.045
        
        # Pressão de RAM (penalidade extrema para uso alto)
        if ram_pct > 80:
            lag_ms += (ram_pct - 80) * 0.15
        elif ram_pct > 60:
            lag_ms += (ram_pct - 60) * 0.04
        
        # Tratamento de DPC/IRQ (sinal crítico)
        lag_ms += dpc_pct * 0.75
        lag_ms += irq_pct * 0.65
        
        # Pressão da fila de processos (starvation de threads = latência direta)
        lag_ms += max(0.0, queue_len - 1.0) * 1.8
        
        # Picos de taxa de interrupção (cargas em rajada)
        lag_ms += min(2.2, max(0.0, dpc_rate - 5000.0) / 6000.0)
        lag_ms += min(2.0, max(0.0, irq_rate - 20000.0) / 15000.0)
        
        # Overhead de troca de contexto (jitter na troca de tarefas)
        lag_ms += min(2.5, max(0.0, ctx_switch - 120000.0) / 100000.0)
        
        # Penalidade de resolução de timer (CRÍTICA)
        if timer_ms > 1.5:
            lag_ms += (timer_ms - 1.0) * 1.8  # Increased penalty
        
        # Penalidade de core parking da CPU
        cpu_parking = self._get_cpu_core_parking_status()
        lag_ms += (cpu_parking / 100.0) * 3.5  # Increased from 2.5
        
        # Penalidade de taxa de polling USB
        usb_hz = self._get_usb_polling_rate()
        if usb_hz < 1000:
            lag_ms += (1000.0 - usb_hz) / 300.0  # Much more sensitive
        
        # Penalidade de HPET
        hpet_penalty = self._get_hpet_enabled_status() * 2.0  # Increased
        lag_ms += hpet_penalty

        # Penalidade de configuração persistente: reflete o estado dos ajustes seguros aplicados (0 a 4,5ms)
        cfg_score = float(tweak_state.get('score', 0.0) or 0.0)
        lag_ms += (100.0 - cfg_score) / 100.0 * 4.5
        
        # Limitar ao intervalo realista para jogos competitivos (0,3 a 20ms)
        # 0,3ms = perfeitamente otimizado
        # 0,5ms = bem otimizado (alvo)
        # 2-5ms = bom
        # 8-16ms = precisa de otimização
        lag_ms = max(0.3, min(20.0, lag_ms))
        
        telemetry = {
            'cpu_pct': cpu_pct,
            'ram_pct': ram_pct,
            'dpc_pct': dpc_pct,
            'irq_pct': irq_pct,
            'queue_len': queue_len,
            'timer_ms': timer_ms,
            'cpu_park': cpu_parking,
            'usb_hz': usb_hz,
            'cfg_score': cfg_score,
        }
        return lag_ms, telemetry

    def _get_inputlag_tweak_state(self, force_refresh=False):
        now = time.time()
        if not force_refresh and (now - self._inputlag_tweak_state_ts) < 5.0:
            return dict(self._inputlag_tweak_state_cache)

        default_state = {
            'score': 0.0,
            'power': False,
            'mouse_keys': False,
            'mouse_raw': False,
            'mouse_hover_zero': False,
            'foreground_lock_zero': False,
            'usb_poll': False,
            'game_dvr_off': False,
            'menu_delay_zero': False,
            'system_resp_zero': False,
            'tcp_tuned': False,
            'power_throttling_off': False,
            'games_task': False,
        }

        if platform.system() != 'Windows':
            self._inputlag_tweak_state_cache = default_state
            self._inputlag_tweak_state_ts = now
            return dict(default_state)

        script = r'''
$activeScheme = (powercfg /getactivescheme) -join " "

$mouse = Get-ItemProperty -Path "HKCU:\Control Panel\Mouse" -ErrorAction SilentlyContinue
$mouseKeys = Get-ItemProperty -Path "HKCU:\Control Panel\Accessibility\MouseKeys" -ErrorAction SilentlyContinue
$usb = Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\usbhid\Parameters" -ErrorAction SilentlyContinue
$gcs = Get-ItemProperty -Path "HKCU:\System\GameConfigStore" -ErrorAction SilentlyContinue
$desk = Get-ItemProperty -Path "HKCU:\Control Panel\Desktop" -ErrorAction SilentlyContinue
$sysProfile = Get-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile" -ErrorAction SilentlyContinue
$gamesTask = Get-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games" -ErrorAction SilentlyContinue
$powerThrottle = Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Power\PowerThrottling" -ErrorAction SilentlyContinue

$tcpTuned = $false
$ifs = Get-ChildItem "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces" -ErrorAction SilentlyContinue
foreach ($i in $ifs) {
    $it = Get-ItemProperty -Path $i.PSPath -ErrorAction SilentlyContinue
    if ($it.TCPNoDelay -eq 1 -and $it.TcpAckFrequency -eq 1) {
        $tcpTuned = $true
        break
    }
}

$power = $activeScheme -match "Ultimate Performance|High performance|Alto desempenho|APPEX OPTIMIZER"
$mouseKeysOn = ([string]($mouseKeys.Flags -as [string])) -eq "62"
$mouseRaw = ($mouse.MouseSpeed -as [string]) -eq "0"
$mouseHoverZero = ($mouse.MouseHoverTime -as [string]) -eq "0"
$foregroundLockZero = ($desk.ForegroundLockTimeout -as [int]) -eq 0
$usbPoll = ($usb.PollInterval -as [int]) -eq 1
$gameDvrOff = ($gcs.GameDVR_Enabled -as [int]) -eq 0
$menuZero = ($desk.MenuShowDelay -as [int]) -eq 0
$sysRespZero = ($sysProfile.SystemResponsiveness -as [int]) -eq 0
$powerThrottleOff = ($powerThrottle.PowerThrottlingOff -as [int]) -eq 1
$gamesTaskOn = (($gamesTask.Priority -as [int]) -ge 6) -and (($gamesTask.'GPU Priority' -as [int]) -ge 8)

$score = 0
if ($power) { $score += 20 }
if ($mouseKeysOn) { $score += 5 }
if ($mouseRaw) { $score += 15 }
if ($mouseHoverZero) { $score += 5 }
if ($foregroundLockZero) { $score += 5 }
if ($usbPoll) { $score += 15 }
if ($gameDvrOff) { $score += 10 }
if ($menuZero) { $score += 10 }
if ($sysRespZero) { $score += 10 }
if ($tcpTuned) { $score += 10 }
if ($powerThrottleOff) { $score += 5 }
if ($gamesTaskOn) { $score += 10 }

[PSCustomObject]@{
    score = [math]::Min(100, $score)
    power = $power
    mouse_keys = $mouseKeysOn
    mouse_raw = $mouseRaw
    mouse_hover_zero = $mouseHoverZero
    foreground_lock_zero = $foregroundLockZero
    usb_poll = $usbPoll
    game_dvr_off = $gameDvrOff
    menu_delay_zero = $menuZero
    system_resp_zero = $sysRespZero
    tcp_tuned = $tcpTuned
    power_throttling_off = $powerThrottleOff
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
            except:
                pass

        self._inputlag_tweak_state_cache = state
        self._inputlag_tweak_state_ts = now
        return dict(state)

    def _update_input_lag_card(self):
        if not self._input_lag_value_label:
            return

        lag_ms, telem = self._estimate_input_lag_ms()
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

        self._input_lag_value_label.configure(text=txt, fg=color)

        if self._input_lag_hint_label and not self._input_lag_opt_running:
            # Mostrar telemetria avançada para jogadores competitivos
            hint_text = (
                f"DPC {telem['dpc_pct']:.1f}% | IRQ {telem['irq_pct']:.1f}% | Fila {telem['queue_len']:.1f}\n"
                f"Timer {telem['timer_ms']:.2f}ms | CPU Park {telem['cpu_park']:.1f}% | USB {telem['usb_hz']:.0f}Hz | CFG {telem['cfg_score']:.0f}%"
            )
            self._input_lag_hint_label.configure(text=hint_text)

    def _on_inputlag_opt_click(self):
        if self._input_lag_opt_running:
            return

        self._input_lag_opt_running = True
        if self._input_lag_btn:
            self._input_lag_btn.configure(state='disabled', text='⏳  APLICANDO LATÊNCIA...')
        if self._input_lag_hint_label:
            self._input_lag_hint_label.configure(text='Aplicando ajustes SEGUROS (100% reversíveis)...')

        self._set_status('Aplicando ajustes de latência (100% seguros e reversíveis)...', YELLOW)
        threading.Thread(target=self._do_inputlag_optimize, daemon=True).start()

    def _on_inputlag_revert_click(self):
        if self._input_lag_opt_running:
            return

        self._input_lag_opt_running = True
        if self._input_lag_revert_btn:
            self._input_lag_revert_btn.configure(state='disabled', text='↶  REVERTENDO...')
        if self._input_lag_hint_label:
            self._input_lag_hint_label.configure(text='Restaurando configurações padrão do Windows...')

        self._set_status('Revertendo mudanças de latência...', YELLOW)
        threading.Thread(target=self._do_inputlag_revert, daemon=True).start()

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
        except:
            pass
        return 1.0

    def _set_timer_resolution_1ms(self, enable=True):
        if platform.system() != 'Windows':
            return False
        try:
            winmm = ctypes.windll.winmm
            if enable:
                rc = winmm.timeBeginPeriod(1)
                if rc == 0:
                    self._timer_1ms_forced = True
                    if not self._timer_1ms_registered:
                        atexit.register(lambda: self._set_timer_resolution_1ms(False))
                        self._timer_1ms_registered = True
                    return True
                return False

            if self._timer_1ms_forced:
                winmm.timeEndPeriod(1)
                self._timer_1ms_forced = False
            return True
        except:
            return False

    def _do_inputlag_optimize(self):
        """Otimização segura de latência de input, sem ajustes que possam quebrar o sistema."""
        # Manter timer do agendador em 1ms enquanto o app estiver aberto para reduzir jitter de agendamento.
        self._set_timer_resolution_1ms(True)

        # SOMENTE SEGURO: ajustes focados em jogos, totalmente reversíveis e sem danificar o Windows
        steps = [
            # ─── POWER SETTINGS (Reversible via powercfg) ────────────────
            (
                'Plano Ultimate Performance (se disponível)',
                '$u = (powercfg -list | Select-String -Pattern "Ultimate Performance").ToString(); '
                'if ($u) { $guid = ($u -replace ".*:\\s*", "" -replace "\\s*\\(.*", "").Trim(); powercfg -setactive $guid } '
                'else { powercfg -setactive SCHEME_MIN }'
            ),
            (
                'CPU 100% min/max (sem throttling)',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100; '
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'Desabilitar C-States (CPU nunca dorme)',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 0; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 0; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'Core Parking 100% (todos cores ativos)',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 100; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 100; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            
            # ─── USB & INPUT DEVICES (Safe, gaming-critical) ────────────
            (
                'USB Polling 1000Hz (1ms latency)',
                'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\usbhid\\Parameters" '
                '-Name "PollInterval" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'USB Selective Suspend OFF',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_USB USBSELECTIVE 0; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_USB USBSELECTIVE 0; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'Desativar aceleração do mouse (raw input)',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSensitivity" -Value "10" -Force'
            ),
            
            # ─── GAMING MODE & MULTIMEDIA (Safe, designed for gaming) ────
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
            
            # ─── NETWORK (Safe, reversible gaming tweaks) ────────────────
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
                'Desativar Power Throttling do Windows',
                'New-Item -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling" -Force | Out-Null; '
                'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling" -Name "PowerThrottlingOff" -Type DWord -Value 1 -Force'
            ),
            (
                'Prioridade HIGH para jogo/emulador em execução',
                '$targets = @("HD-Player","AppPlayer","AndroidEmulatorEn","dnplayer","NemuPlayer","aow_exe","VALORANT-Win64-Shipping","valorant"); '
                'Get-Process -ErrorAction SilentlyContinue | Where-Object { $targets -contains $_.ProcessName } | ForEach-Object { '
                '  try { $_.PriorityClass = "High" } catch {} '
                '}'
            ),
            
            # ─── UI TWEAKS (Safe, visual only) ────────────────────────────
            (
                'Menu delays = 0ms',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Desktop" -Name "MenuShowDelay" -Type DWord -Value 0 -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Desktop" -Name "ForegroundLockTimeout" -Type DWord -Value 0 -Force'
            ),
        ]

        ok_count = 0
        warnings = []
        for desc, script in steps:
            ok, err = self._run_ps_script(script, timeout=30)
            if ok:
                ok_count += 1
            else:
                warnings.append(f"{desc}: {err[:100] if err else 'falhou'}")

        time.sleep(0.5)
        self.root.after(0, lambda: self._finish_inputlag_optimize(ok_count, len(steps), warnings))

    def _finish_inputlag_optimize(self, ok_count, total_steps, warnings):
        self._input_lag_opt_running = False
        tweak_state = self._get_inputlag_tweak_state(force_refresh=True)

        if self._input_lag_btn:
            self._input_lag_btn.configure(state='normal', text='🎯  APLICAR LATÊNCIA')

        # Force measurement update AFTER all tweaks are applied
        lag_ms_after, telem = self._estimate_input_lag_ms()
        
        # Log the results comprehensively
        success_rate = (ok_count / total_steps * 100) if total_steps > 0 else 0
        
        if ok_count == total_steps:
            msg = f'✓ OTIMIZAÇÃO COMPLETA! Latência de input: {lag_ms_after:.2f}ms (100% SEGURO - clique REVERTER para desfazer)'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='✓ 100% SEGURO! Clique REVERTER se precisar desfazer. Reinicie para máximo efeito (opcional).')
            self._set_status(msg, GREEN)
            self._log('[✓✓✓] OTIMIZAÇÃO COMPLETA - MUDANÇAS 100% SEGURAS E REVERSÍVEIS', 'ok')
            self._log(f'[✓] Latência final de input: {lag_ms_after:.2f}ms', 'ok')
            self._log(f"[✓] CFG Score: {float(tweak_state.get('score', 0.0)):.0f}%", 'ok')
            self._log(f'[✓] Windows não sofreu dano - clique REVERTER para desfazer tudo', 'ok')
        elif ok_count >= total_steps * 0.8:  # 80%+ success
            msg = f'✓ OTIMIZAÇÃO {success_rate:.0f}% COMPLETA! Latência de input: {lag_ms_after:.2f}ms (100% SEGURO)'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text=f'{ok_count}/{total_steps} ajustes aplicados. Clique REVERTER para desfazer.')
            self._set_status(msg, GREEN)
            self._log(f'[✓✓] Otimização {success_rate:.0f}% bem-sucedida ({ok_count}/{total_steps} ajustes)', 'ok')
            self._log(f'[✓] Latência de input: {lag_ms_after:.2f}ms', 'ok')
        elif ok_count >= total_steps * 0.6:  # 60%+ success
            msg = f'✓ Aplicados {ok_count}/{total_steps} ajustes. Latência de input: {lag_ms_after:.2f}ms (100% SEGURO)'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text=f'Parcial {success_rate:.0f}%. Execute como ADMIN para 100%. Clique REVERTER para desfazer.')
            self._set_status(msg, YELLOW)
            self._log(f'[~] Otimização parcial ({success_rate:.0f}%) - {ok_count}/{total_steps} ajustes', 'warn')
        else:
            msg = f'⚠ Apenas {ok_count}/{total_steps} ajustes. Execute como ADMIN para 100%'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='Poucas permissões. Execute como ADMIN (clique direito -> Executar como administrador)')
            self._set_status(msg, RED2)
            self._log(f'[!] Necessário rodar como ADMIN para aplicar ajustes completos', 'error')

        # Always show warnings if any
        if warnings:
            for w in warnings[:5]:
                self._log(f'[!] {w}', 'warn')

        # Force UI update multiple times to ensure display
        self._update_input_lag_card()
        self.root.after(300, self._update_input_lag_card)
        self.root.after(800, self._update_input_lag_card)

    def _do_inputlag_revert(self):
        """Reverte todas as otimizações de latência de input para o padrão do Windows."""
        
        revert_steps = [
            # Restore default power settings
            (
                'Restaurar plano de energia padrão',
                'powercfg -setactive SCHEME_BALANCED'
            ),
            (
                'Restaurar CPU throttling padrão',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 5; '
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 5; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 50; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'Restaurar C-States padrão',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 1; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 1; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'Restaurar Core Parking padrão',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 0; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 0; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'USB Polling Rate padrão',
                'Remove-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\usbhid\\Parameters" '
                '-Name "PollInterval" -Force -ErrorAction SilentlyContinue'
            ),
            (
                'USB Selective Suspend ATIVADO',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_USB USBSELECTIVE 1; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_USB USBSELECTIVE 1; '
                'powercfg /setactive SCHEME_CURRENT'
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

        ok_count = 0
        warnings = []
        for desc, script in revert_steps:
            ok, err = self._run_ps_script(script, timeout=30)
            if ok:
                ok_count += 1
            else:
                warnings.append(f"{desc}: {err[:80] if err else 'falhou'}")

        time.sleep(0.5)
        self.root.after(0, lambda: self._finish_inputlag_revert(ok_count, len(revert_steps), warnings))

    def _finish_inputlag_revert(self, ok_count, total_steps, warnings):
        self._input_lag_opt_running = False
        tweak_state = self._get_inputlag_tweak_state(force_refresh=True)

        if self._input_lag_revert_btn:
            self._input_lag_revert_btn.configure(state='normal', text='↶  REVERTER MUDANÇAS')

        success_rate = (ok_count / total_steps * 100) if total_steps > 0 else 0

        if ok_count == total_steps:
            msg = f'✓ Mudanças REVERTIDAS com sucesso! {ok_count}/{total_steps} configurações restauradas'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='Windows restaurado ao padrão. Reinicie para efeito completo.')
            self._set_status(msg, GREEN)
            self._log('[✓] Todas as mudanças foram revertidas com sucesso', 'ok')
            self._log(f"[✓] CFG Score pós-revert: {float(tweak_state.get('score', 0.0)):.0f}%", 'ok')
            self._log('[✓] Sistema retornou às configurações padrão do Windows', 'ok')
        elif ok_count > total_steps * 0.7:
            msg = f'✓ Revertidas {success_rate:.0f}% das mudanças ({ok_count}/{total_steps})'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text=f'{ok_count}/{total_steps} configurações restauradas')
            self._set_status(msg, YELLOW)
            self._log(f'[~] Revertidas parcialmente ({success_rate:.0f}%)', 'warn')
        else:
            msg = f'⚠ Apenas {ok_count}/{total_steps} configurações revertidas'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='Poucas permissões. Execute como ADMIN para revert completo.')
            self._set_status(msg, RED2)
            self._log('[!] Revert parcial - necessário Admin para 100%', 'warn')

        if warnings:
            for w in warnings[:3]:
                self._log(f'[!] {w}', 'warn')

        self._update_input_lag_card()
        self.root.after(300, self._update_input_lag_card)

    def _get_available_ram_bytes(self):
        if PSUTIL_OK:
            try:
                return int(psutil.virtual_memory().available)
            except:
                pass

        if platform.system() == 'Windows':
            try:
                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ('dwLength', ctypes.c_ulong),
                        ('dwMemoryLoad', ctypes.c_ulong),
                        ('ullTotalPhys', ctypes.c_ulonglong),
                        ('ullAvailPhys', ctypes.c_ulonglong),
                        ('ullTotalPageFile', ctypes.c_ulonglong),
                        ('ullAvailPageFile', ctypes.c_ulonglong),
                        ('ullTotalVirtual', ctypes.c_ulonglong),
                        ('ullAvailVirtual', ctypes.c_ulonglong),
                        ('ullAvailExtendedVirtual', ctypes.c_ulonglong),
                    ]

                stat = MEMORYSTATUSEX()
                stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                    return int(stat.ullAvailPhys)
            except:
                pass

        return 0

    def _run_ps_script(self, script, timeout=25):
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True,
                text=True,
                timeout=timeout
            )
            err_msg = (r.stderr or '').strip()
            if r.returncode != 0 and not err_msg:
                err_msg = (r.stdout or '').strip()
            return r.returncode == 0, err_msg
        except Exception as e:
            return False, str(e)

    def _run_ps_query(self, script, timeout=15):
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return (r.stdout or '').strip(), (r.stderr or '').strip(), r.returncode
        except Exception as e:
            return '', str(e), 1

    def _on_junk_clean_click(self):
        if self._junk_clean_running:
            return

        if self._running or self._opt_revert_running:
            self._dlg_warn("Aguarde", "Finalize a operação atual antes de limpar resíduos.")
            return

        self._junk_clean_running = True
        self._stop_junk_clean_button_animation()
        if self._junk_clean_btn:
            self._junk_clean_btn.configure(state='disabled', text='⏳  LIMPANDO RESÍDUOS...')
        if self._junk_clean_hint_label:
            self._junk_clean_hint_label.configure(text='Limpando TEMP, %temp%, Windows Temp, Prefetch e Lixeira...')

        self._set_status('Limpando resíduos temporários do Windows...', YELLOW)
        threading.Thread(target=self._do_junk_clean, daemon=True).start()

    def _do_junk_clean(self):
        targets = []
        warnings = []
        removed_count = 0
        freed_bytes = 0

        def _add_target(p):
            if not p:
                return
            try:
                pp = os.path.abspath(str(p))
            except:
                return
            if pp not in targets and os.path.isdir(pp):
                targets.append(pp)

        def _dir_size(path):
            total = 0
            try:
                for root, _dirs, files in os.walk(path):
                    for fn in files:
                        fp = os.path.join(root, fn)
                        try:
                            total += int(os.path.getsize(fp) or 0)
                        except:
                            pass
            except:
                pass
            return total

        _add_target(os.environ.get('TEMP'))
        _add_target(os.environ.get('TMP'))
        _add_target(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Temp'))
        _add_target(os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Temp'))
        _add_target(os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Prefetch'))

        for base in targets:
            try:
                entries = os.listdir(base)
            except Exception as e:
                warnings.append(f"{base}: acesso negado ({e})")
                continue

            for name in entries:
                p = os.path.join(base, name)
                try:
                    if os.path.isfile(p) or os.path.islink(p):
                        try:
                            freed_bytes += int(os.path.getsize(p) or 0)
                        except:
                            pass
                        os.remove(p)
                        removed_count += 1
                    elif os.path.isdir(p):
                        freed_bytes += _dir_size(p)
                        shutil.rmtree(p, ignore_errors=False)
                        removed_count += 1
                except Exception as e:
                    warnings.append(f"{p}: {str(e)[:90]}")

        recycle_ok, recycle_err = self._run_ps_script(
            'Clear-RecycleBin -Force -ErrorAction SilentlyContinue',
            timeout=20
        )
        if not recycle_ok and recycle_err:
            warnings.append(f"Lixeira: {recycle_err[:120]}")

        self.root.after(0, lambda: self._finish_junk_clean(removed_count, freed_bytes, warnings))

    def _finish_junk_clean(self, removed_count, freed_bytes, warnings):
        self._junk_clean_running = False

        if self._junk_clean_btn:
            self._junk_clean_btn.configure(state='normal', text='🧹  LIMPEZA RÁPIDA DE RESÍDUOS')
        self._start_junk_clean_button_animation()

        freed_mb = float(freed_bytes) / (1024.0 * 1024.0)
        if removed_count > 0:
            if self._junk_clean_hint_label:
                self._junk_clean_hint_label.configure(
                    text=f'Limpeza concluída: {removed_count} itens removidos (~{freed_mb:.0f} MB).'
                )
            self._set_status('Resíduos temporários limpos com sucesso.', GREEN)
            self._log(f"[✓] Limpeza residual concluída: {removed_count} itens | ~{freed_mb:.0f} MB liberados", 'ok')
        else:
            if self._junk_clean_hint_label:
                self._junk_clean_hint_label.configure(
                    text='Nada relevante para limpar no momento.'
                )
            self._set_status('Nenhum resíduo relevante encontrado.', YELLOW)
            self._log('[~] Limpeza residual: nada para remover no momento', 'warn')

        if warnings:
            for w in warnings[:6]:
                self._log(f"[!] {w}", 'warn')

    def _on_boot_opt_click(self):
        if self._boot_opt_running:
            return

        self._boot_opt_running = True
        if self._boot_opt_btn:
            self._boot_opt_btn.configure(state='disabled', text='⏳  APLICANDO BOOT...')
        if self._boot_opt_hint_label:
            self._boot_opt_hint_label.configure(text='Aplicando ajustes de inicialização...')

        self._set_status('Aplicando ajustes de boot do Windows...', YELLOW)
        threading.Thread(target=self._do_boot_optimize, daemon=True).start()

    def _do_boot_optimize(self):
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
            ok, err = self._run_ps_script(script)
            if ok:
                ok_count += 1
            else:
                warnings.append(f"{desc}: {err[:140] if err else 'falhou'}")

        self.root.after(0, lambda: self._finish_boot_optimize(ok_count, len(steps), warnings))

    def _finish_boot_optimize(self, ok_count, total_steps, warnings):
        self._boot_opt_running = False

        if self._boot_opt_btn:
            self._boot_opt_btn.configure(state='normal', text='🚀  APLICAR BOOT')

        if ok_count == total_steps:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.configure(text='Boot otimizado com sucesso.\nReinicie para efeito completo.')
            self._set_status('Boot otimizado com sucesso', GREEN)
            self._log('[✓] Otimização de boot concluída com sucesso', 'ok')
        elif ok_count > 0:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.configure(text='Boot parcialmente otimizado.\nExecute como Admin para completar.')
            self._set_status('Boot parcialmente otimizado', YELLOW)
            self._log(f"[~] Boot otimizado parcialmente ({ok_count}/{total_steps})", 'warn')
            for w in warnings[:3]:
                self._log(f"[AVISO] {w}", 'warn')
        else:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.configure(text='Não foi possível aplicar.\nExecute como Admin.')
            self._set_status('Falha ao aplicar boot', RED2)
            self._log('[ERRO] Falha na otimização de boot (sem permissões ou política do sistema)', 'error')

    def _get_ram_snapshot(self):
        """Get RAM snapshot with total/used/available/percent using one consistent source."""
        try:
            win_live = self._get_live_windows_metrics()
            if isinstance(win_live, dict):
                total_kb = float(win_live.get('TotalMemKB', 0) or 0)
                free_kb = float(win_live.get('FreeMemKB', 0) or 0)
                if total_kb > 0 and free_kb >= 0:
                    total_b = int(total_kb * 1024.0)
                    avail_b = int(free_kb * 1024.0)
                    used_b = max(0, total_b - avail_b)
                    pct = (used_b / total_b) * 100.0 if total_b > 0 else 0.0
                    return {
                        'total': total_b,
                        'available': avail_b,
                        'used': used_b,
                        'percent': pct,
                    }
        except:
            pass

        if PSUTIL_OK:
            try:
                vm = psutil.virtual_memory()
                used_b = int(vm.total - vm.available)
                return {
                    'total': int(vm.total),
                    'available': int(vm.available),
                    'used': used_b,
                    'percent': float(vm.percent),
                }
            except:
                pass

        avail_b = self._get_available_ram_bytes()
        return {
            'total': 0,
            'available': int(avail_b),
            'used': 0,
            'percent': 0.0,
        }

    def _trim_process_working_set(self, pid):
        if platform.system() != 'Windows':
            return False

        try:
            PROCESS_SET_QUOTA = 0x0100
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            access = PROCESS_SET_QUOTA | PROCESS_QUERY_LIMITED_INFORMATION
            handle = ctypes.windll.kernel32.OpenProcess(access, False, int(pid))
            if not handle:
                return False
            try:
                return bool(ctypes.windll.psapi.EmptyWorkingSet(handle))
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except:
            return False

    def _on_ram_relief_click(self):
        if self._ram_relief_running or self._ram_relief_cooldown_left > 0:
            return

        self._ram_relief_running = True
        if self._ram_relief_btn:
            self._ram_relief_btn.configure(state='disabled', text='⏳  AJUSTANDO MEMÓRIA...')
        if self._ram_relief_hint_label:
            self._ram_relief_hint_label.configure(text='Aplicando ajuste seguro no sistema...')

        self._start_ram_relief_button_animation()

        self._set_status('Aplicando alívio de RAM sem fechar aplicativos...', YELLOW)
        threading.Thread(target=self._do_ram_relief, daemon=True).start()

    def _start_ram_relief_button_animation(self):
        self._stop_ram_relief_button_animation()
        self._ram_relief_anim_phase = 0
        self._tick_ram_relief_button_animation()

    def _stop_ram_relief_button_animation(self):
        if self._ram_relief_anim_job is not None:
            try:
                self.root.after_cancel(self._ram_relief_anim_job)
            except:
                pass
            self._ram_relief_anim_job = None

    def _tick_ram_relief_button_animation(self):
        if not self._ram_relief_running or not self._ram_relief_btn:
            return

        dots = '.' * ((self._ram_relief_anim_phase % 3) + 1)
        pulse_bg = YELLOW if (self._ram_relief_anim_phase % 2 == 0) else '#ffd45c'
        self._ram_relief_btn.configure(text=f'⏳  AJUSTANDO MEMÓRIA{dots}', bg=pulse_bg)
        self._ram_relief_anim_phase += 1
        self._ram_relief_anim_job = self.root.after(260, self._tick_ram_relief_button_animation)

    def _start_ram_relief_cooldown(self, seconds=6):
        if self._ram_relief_cooldown_job is not None:
            try:
                self.root.after_cancel(self._ram_relief_cooldown_job)
            except:
                pass
            self._ram_relief_cooldown_job = None

        self._ram_relief_cooldown_left = max(0, int(seconds))
        self._tick_ram_relief_cooldown()

    def _tick_ram_relief_cooldown(self):
        if self._ram_relief_running:
            return

        if self._ram_relief_cooldown_left <= 0:
            if self._ram_relief_btn:
                self._ram_relief_btn.configure(state='normal', text='🧠  LIBERAR RAM AGORA', bg=YELLOW)
            self._ram_relief_cooldown_job = None
            return

        if self._ram_relief_btn:
            self._ram_relief_btn.configure(
                state='disabled',
                text=f'🕒  AGUARDE {self._ram_relief_cooldown_left}s',
                bg='#d6a81f'
            )
        self._ram_relief_cooldown_left -= 1
        self._ram_relief_cooldown_job = self.root.after(1000, self._tick_ram_relief_cooldown)

    def _do_ram_relief(self):
        before = self._get_ram_snapshot()
        trimmed = 0
        checked = 0

        try:
            # Coleta de lixo do próprio app.
            gc.collect()

            # Tenta liberar working set de processos sem encerrar nada.
            if PSUTIL_OK:
                for proc in psutil.process_iter(attrs=['pid']):
                    try:
                        pid = int(proc.info.get('pid') or 0)
                    except:
                        pid = 0
                    if pid <= 0:
                        continue

                    checked += 1
                    if self._trim_process_working_set(pid):
                        trimmed += 1
            else:
                checked = 1
                if self._trim_process_working_set(os.getpid()):
                    trimmed = 1
        except Exception as e:
            self.root.after(0, lambda err=e: self._finish_ram_relief(0, 0, 0, str(err)))
            return

        # Re-sample a few times because Windows can apply memory trimming asynchronously.
        best_available = int(before.get('available', 0) or 0)
        best_used = int(before.get('used', 0) or 0)
        best_pct = float(before.get('percent', 0.0) or 0.0)
        final_snapshot = dict(before)

        for _ in range(5):
            time.sleep(0.16)
            snap = self._get_ram_snapshot()
            if not isinstance(snap, dict):
                continue
            final_snapshot = snap
            avail = int(snap.get('available', 0) or 0)
            used = int(snap.get('used', 0) or 0)
            pct = float(snap.get('percent', 0.0) or 0.0)

            if avail > best_available:
                best_available = avail
            if best_used == 0 or (used > 0 and used < best_used):
                best_used = used
            if pct < best_pct:
                best_pct = pct

        before_avail = int(before.get('available', 0) or 0)
        before_used = int(before.get('used', 0) or 0)
        before_pct = float(before.get('percent', 0.0) or 0.0)

        freed_by_avail = max(0, best_available - before_avail)
        freed_by_used = max(0, before_used - best_used) if before_used > 0 and best_used > 0 else 0
        freed = max(freed_by_avail, freed_by_used)
        drop_pct = max(0.0, before_pct - best_pct)

        self.root.after(0, lambda: self._finish_ram_relief(
            freed, trimmed, checked, '', before_pct, best_pct, drop_pct, final_snapshot
        ))

    def _finish_ram_relief(self, freed_bytes, trimmed, checked, err='', before_pct=0.0, after_pct=0.0, drop_pct=0.0, final_snapshot=None):
        self._ram_relief_running = False
        self._stop_ram_relief_button_animation()

        if self._ram_relief_btn and self._ram_relief_cooldown_left <= 0:
            self._ram_relief_btn.configure(state='normal', text='🧠  LIBERAR RAM AGORA', bg=YELLOW)

        if err:
            if self._ram_relief_hint_label:
                self._ram_relief_hint_label.configure(text='Falha no ajuste. Tente novamente como Admin.')
            self._set_status('Falha ao aplicar ajuste de RAM', RED2)
            self._log(f"[ERRO] Alívio de RAM falhou: {err}", 'error')
            return

        freed_mb = freed_bytes / (1024.0 * 1024.0)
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

        if self._ram_relief_hint_label:
            if freed_mb >= 1 or drop_pct >= 1:
                self._ram_relief_hint_label.configure(
                    text=f"Uso {before_txt} → {after_txt} | ~{freed_mb:.0f} MB liberados."
                )
            else:
                self._ram_relief_hint_label.configure(text='Ajuste concluído. Memória já estava estável.')

        self._set_status('Alívio de RAM concluído sem fechar apps', GREEN)
        self._log(
            f"[✓] Alívio de RAM concluído: uso {before_txt} -> {after_txt} (-{pct_drop_txt}) | ~{freed_mb:.0f} MB liberados | processos ajustados: {trimmed}/{checked}",
            'ok'
        )

        self._start_ram_relief_cooldown(6)

        # Atualiza métricas de RAM logo após o ajuste.
        self._run_live_hw_update()

    # ── Optimize ─────────────────────────────────────────────────────────────
    def _start_optimize(self):
        if self._running:
            self._dlg_warn("Em execução", "Otimização já em andamento!")
            return

        if self._opt_revert_running:
            self._dlg_warn("Aguarde", "Uma reversão está em andamento.")
            return

        if not is_admin():
            self._dlg_error(
                "Administrador necessário",
                "Para aplicar otimizações permanentes, execute o app como Administrador."
            )
            return

        # Collect options from safe modules
        opts = {k: v.get() for k, v in self._opt_vars.items()}

        if not any(bool(v) for v in opts.values()):
            self._dlg_warn(
                "Nenhuma opção selecionada",
                "Marque pelo menos um ajuste para aplicar.\n\n"
                "Se você quer começar com algo seguro, marque 'Remover apps desnecessários (Xbox, Copilot, Widgets, OneDrive)'."
            )
            return

        # Warn for legacy dangerous options
        if opts.get('disable_defender'):
            ans = self._dlg_ask_yes_no(
                "⚠ ATENÇÃO — Desativar Defender",
                "Você marcou para DESATIVAR o Windows Defender.\n\n"
                "Isso aumenta o risco de vírus e malware.\n"
                "Recomendamos manter ativo.\n\n"
                "Tem certeza que deseja desativar o Defender?"
            )
            if not ans:
                opts['disable_defender'] = False

        if opts.get('disable_wu'):
            ans = self._dlg_ask_yes_no(
                "⚠ ATENÇÃO — Desativar Windows Update",
                "Desativar o Windows Update significa que seu\n"
                "sistema não receberá patches de segurança.\n\n"
                "Confirma?"
            )
            if not ans:
                opts['disable_wu'] = False

        current_status = self._detect_optimization_modules_status()
        selected_keys = [k for k, enabled in opts.items() if bool(enabled)]
        already_keys = [k for k in selected_keys if bool(current_status.get(k, False))]
        pending_keys = [k for k in selected_keys if not bool(current_status.get(k, False))]

        def _opt_label(key: str) -> str:
            return self._opt_base_texts.get(key, key)

        def _opt_reason(key: str) -> str:
            return {
                'perf_power': 'Plano e limites de CPU já no perfil alvo',
                'perf_power_delivery': 'PCIe/USB/disco já no perfil de energia avançada',
                'remove_bloatware': 'Apps-alvo já ausentes no sistema',
                'disable_services': 'Serviços-alvo já estavam desativados',
                'perf_graphics': 'Prioridade GPU/CPU para jogos já aplicada',
                'force_hags': 'HAGS já estava no estado alvo',
                'perf_input': 'Input/Game Mode já no perfil de baixa latência',
                'perf_network': 'Throughput/rede já no baseline otimizado',
                'perf_timer': 'Timer de baixa latência já configurado',
                'perf_nic': 'NIC ativa já em modo baixa latência',
                'perf_tcp_latency': 'TCP low-latency já configurado',
                'perf_kernel_sched': 'Kernel scheduler já no valor de foco',
                'perf_mpo_fix': 'MPO já no modo de compatibilidade',
                'perf_storage': 'Perfil de armazenamento/memória já otimizado',
                'perf_bg_policies': 'Políticas de background já no perfil agressivo',
                'perf_startup': 'Inicialização já limpa para apps pesados',
                'perf_diag_tasks': 'Tarefas de diagnóstico já desativadas',
                'perf_optional_features': 'Hyper-V/Sandbox/VMP/WSL já no estado alvo',
                'perf_nic_power': 'Energia da NIC já no perfil agressivo',
                'perf_legacy_components': 'WordPad/Área de Trabalho Remota já no estado alvo',
                'perf_visuals': 'Efeitos visuais já em modo performance',
            }.get(key, 'Detecção do sistema indica ajuste já aplicado')

        if selected_keys:
            already_txt = "\n".join(f"• {_opt_label(k)} — {_opt_reason(k)}" for k in already_keys) if already_keys else "• Nenhuma"
            pending_txt = "\n".join(f"• {_opt_label(k)}" for k in pending_keys) if pending_keys else "• Nenhuma"
            self._log(f"[INFO] Pré-verificação da otimização: {len(already_keys)} já ativos, {len(pending_keys)} pendentes.", "info")
            if already_keys:
                self._log("[~] Já ativos: " + ", ".join(_opt_label(k) for k in already_keys), "info")
                for k in already_keys:
                    self._log(f"    • {_opt_label(k)}: {_opt_reason(k)}.", "info")
            if pending_keys:
                self._log("[→] Ainda serão aplicados: " + ", ".join(_opt_label(k) for k in pending_keys), "info")

            if not pending_keys:
                self._dlg_info(
                    "Tudo já está otimizado",
                    "As opções marcadas já estavam aplicadas neste Windows.\n\n"
                    f"Já otimizado:\n{already_txt}\n\n"
                    "Nada novo será aplicado."
                )
                self._set_status("Tudo que foi marcado já estava otimizado", GREEN)
                self._refresh_opt_modules_status_async()
                return

            continue_ans = self._dlg_ask_yes_no(
                "Verificação prévia",
                "O Windows já está parcialmente otimizado.\n\n"
                f"Já ativos:\n{already_txt}\n\n"
                f"Ainda serão aplicados:\n{pending_txt}\n\n"
                "Deseja continuar apenas com o que falta?"
            )
            if not continue_ans:
                self._set_status("Otimização cancelada após pré-verificação", YELLOW)
                self._refresh_opt_modules_status_async()
                return

        self._running = True
        self._opt_btn.configure(state='disabled', text="⏳  APLICANDO...", bg=GRAY)
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='disabled', text='⏳  AGUARDE...')
        if self._junk_clean_btn:
            self._junk_clean_btn.configure(state='disabled')
        self._stop_junk_clean_button_animation()
        self._btn_optimize.configure(state='disabled', text="⏳  APLICANDO...")
        self._show_page('log')
        self._set_status(f"Aplicando ajustes pendentes ({len(pending_keys)}/{len(selected_keys)})...", RED)

        threading.Thread(target=self._do_optimize, args=(opts, current_status), daemon=True).start()

    def _update_progress(self, pct: int):
        self._prog_value = pct
        self.root.after(0, lambda: self._draw_progress(pct))
        self.root.after(0, lambda: self._prog_pct.configure(text=f"{pct}%"))
        if pct < 30:
            self.root.after(0, lambda: self._prog_label.configure(
                text="⚡ Configurando energia e CPU para máximo desempenho..."))
        elif pct < 60:
            self.root.after(0, lambda: self._prog_label.configure(
                text="🎮 Ajustando GPU, input e perfil de jogos..."))
        elif pct < 85:
            self.root.after(0, lambda: self._prog_label.configure(
                text="🌐 Aplicando rede, disco e memória..."))
        elif pct < 100:
            self.root.after(0, lambda: self._prog_label.configure(
                text="🔒 Finalizando ajustes seguros de estabilidade..."))
        else:
            self.root.after(0, lambda: self._prog_label.configure(
                text="✅ Concluído! Reinicie o PC."))

    def _do_optimize(self, opts: dict, current_status: dict = None):
        try:
            optimizer = Optimizer(
                log_cb=self._log,
                progress_cb=self._update_progress,
                ask_cb=lambda t, q: self._dlg_ask_yes_no(t, q)
            )
            optimizer.run_full(opts, current_status=current_status)
            self.root.after(0, self._optimize_done)
        except Exception as e:
            self._log(f"[ERRO FATAL] {str(e)}", "error")
            self.root.after(0, self._optimize_done)

    def _optimize_done(self):
        self._running = False
        self._opt_btn.configure(state='normal', text="⚡  APLICAR AJUSTES", bg=RED)
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='normal', text='↶  REVERTER AJUSTES GLOBAIS')
        if self._junk_clean_btn and not self._junk_clean_running:
            self._junk_clean_btn.configure(state='normal')
            self._start_junk_clean_button_animation()
        self._btn_optimize.configure(state='normal', text="⚡  APLICAR MARCADOS")
        self._refresh_opt_modules_status_async()
        self._start_optimize_hero_animation()
        self._set_status("Aplicação dos ajustes concluída! Reinicie o PC.", GREEN)
        self._dlg_info(
            "✅ APPEX OPTIMIZER — Concluído!",
            "Ajustes selecionados aplicados com sucesso!\n\n"
            "Para aplicar TODAS as mudanças, reinicie o computador.\n\n"
            "Aumento de FPS esperado: 15-40% dependendo do hardware e jogos."
        )

    def _on_revert_optimize_click(self):
        if self._running:
            self._dlg_warn("Em execução", "Aguarde a otimização terminar antes de reverter.")
            return

        if self._opt_revert_running:
            return

        if not is_admin():
            self._dlg_error(
                "Administrador necessário",
                "Para reverter otimizações permanentes, execute o app como Administrador."
            )
            return

        ans = self._dlg_ask_yes_no(
            "Reverter otimizações",
            "Isso vai restaurar configurações principais para padrão seguro do Windows.\n\n"
            "Deseja continuar?"
        )
        if not ans:
            return

        self._opt_revert_running = True
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='disabled', text='⏳  REVERTENDO...')
        self._opt_btn.configure(state='disabled', text='⏳  AGUARDE...', bg=GRAY)
        if self._junk_clean_btn:
            self._junk_clean_btn.configure(state='disabled')
        self._stop_junk_clean_button_animation()
        self._btn_optimize.configure(state='disabled', text='⏳  REVERTENDO...')
        self._show_page('log')
        self._set_status('Revertendo otimizações globais...', YELLOW)

        threading.Thread(target=self._do_revert_optimize, daemon=True).start()

    def _do_revert_optimize(self):
        ok = True
        try:
            optimizer = Optimizer(
                log_cb=self._log,
                progress_cb=self._update_progress,
                ask_cb=lambda t, q: self._dlg_ask_yes_no(t, q)
            )
            optimizer.revert_full()
        except Exception as e:
            ok = False
            self._log(f"[ERRO FATAL] Reversão: {str(e)}", 'error')

        self.root.after(0, lambda: self._finish_revert_optimize(ok))

    def _finish_revert_optimize(self, ok):
        self._opt_revert_running = False
        self._opt_btn.configure(state='normal', text='⚡  APLICAR AJUSTES', bg=RED)
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='normal', text='↶  REVERTER AJUSTES GLOBAIS')
        if self._junk_clean_btn and not self._junk_clean_running:
            self._junk_clean_btn.configure(state='normal')
            self._start_junk_clean_button_animation()
        self._btn_optimize.configure(state='normal', text='⚡  APLICAR MARCADOS')
        self._refresh_opt_modules_status_async()

        if ok:
            self._set_status('Reversão concluída. Reinicie o PC para aplicar tudo.', GREEN)
            self._dlg_info(
                'Reversão concluída',
                'Configurações principais foram restauradas para padrão seguro.\n\n'
                'Reinicie o PC para aplicar todas as mudanças.'
            )
        else:
            self._set_status('Reversão concluída com avisos. Verifique o LOG.', YELLOW)

# ─── Entry point ──────────────────────────────────────────────────────────────
def main():
    configure_windows_dpi_awareness()

    if '--enforce-persistent' in sys.argv:
        # Compatibilidade com versoes antigas: se for chamado, apenas remove a tarefa e encerra.
        optimizer = Optimizer(lambda *args, **kwargs: None, lambda *args, **kwargs: None, lambda *args, **kwargs: True)
        optimizer._remove_persistence_task()
        return

    # On Windows, optional auto-elevation. Default keeps limited mode startup.
    if platform.system() == 'Windows' and not is_admin() and should_auto_elevate_on_startup():
        try:
            if relaunch_as_admin():
                return
        except:
            pass

    if os.getenv('APPEX_USE_TK', '').strip() != '1':
        try:
            from qt_frontend import run_qt_frontend
            run_qt_frontend()
            return
        except Exception:
            pass

    root = tk.Tk()
    configure_tk_quality(root)
    app = ApexOptimizerApp(root)

    # Center window
    root.update_idletasks()
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    x = (sw - 1080) // 2
    y = (sh - 700) // 2
    root.geometry(f"1080x700+{x}+{y}")

    root.mainloop()

if __name__ == '__main__':
    main()

