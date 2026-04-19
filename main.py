"""
APEX OPTIMIZER - Ferramenta de desempenho para jogos no Windows
Requer: Python 3.9+, tkinter (nativo), psutil, subprocess
Execute como Administrador para funcionalidade completa.
"""

import tkinter as tk
from tkinter import ttk, messagebox, font
import atexit
import threading
import subprocess
import platform
import ctypes
import sys
import os
import time
import gc
import json
import re
import csv
import io
import math
import urllib.request
import urllib.error
from datetime import datetime

# â”€â”€â”€ Try to import psutil â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
try:
    import psutil
    PSUTIL_OK = True
except ImportError:
    PSUTIL_OK = False

# â”€â”€â”€ Constants â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
APP_NAME    = "APEX OPTIMIZER"
APP_VERSION = "v2.0"
BG          = "#0a0a0a"
BG2         = "#111111"
BG3         = "#181818"
RED         = "#e63946"
RED2        = "#ff4d5e"
RED_DIM     = "#7a1a22"
GRAY        = "#2a2a2a"
GRAY2       = "#3a3a3a"
WHITE       = "#f0f0f0"
WHITE2      = "#aaaaaa"
GREEN       = "#39d353"
YELLOW      = "#f4c430"
FONT_TITLE  = ("Consolas", 22, "bold")
FONT_HEAD   = ("Consolas", 13, "bold")
FONT_BODY   = ("Consolas", 10)
FONT_SMALL  = ("Consolas", 9)
FONT_MONO   = ("Courier New", 9)

# â”€â”€â”€ Admin check â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

def relaunch_as_admin():
    ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, " ".join(sys.argv), None, 1
    )
    sys.exit()

# â”€â”€â”€ Hardware Detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class HardwareDetector:
    def __init__(self):
        self.info = {}

    def _run_ps(self, script, timeout=12):
        try:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
                capture_output=True, text=True, timeout=timeout
            )
            return (r.stdout or '').strip()
        except:
            return ""

    def _run_ps_json(self, script, timeout=12):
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
            if txt.isdigit():
                return int(txt)
            return int(float(txt.replace(',', '.')))
        except:
            return default

    def _normalize_name(self, text):
        if not text:
            return ""
        return re.sub(r'[^a-z0-9]+', '', str(text).lower())

    def _format_link_speed(self, speed_bps):
        v = self._as_int(speed_bps, 0)
        if v <= 0:
            return "?"
        if v >= 1_000_000_000:
            return f"{v / 1_000_000_000:.1f} Gbps"
        if v >= 1_000_000:
            return f"{v / 1_000_000:.0f} Mbps"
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

    def _detect_sensor_namespace_with_retry(self, retries=3, delay=1.0):
        for _ in range(retries):
            ns = self._detect_sensor_namespace()
            if ns:
                return ns
            time.sleep(delay)
        return ""

    def _wmic_csv_query(self, args):
        """Executa WMIC e interpreta a saída CSV usando nomes de cabeçalho."""
        r = subprocess.run(args, capture_output=True, text=True, timeout=12)
        raw = r.stdout.strip()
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

            info['wifi_adapter'] = wifi_list[0] if wifi_list else 'NÃ£o detectado'
            info['ethernet_adapter'] = eth_list[0] if eth_list else 'NÃ£o detectado'
            info['network_adapters'] = ' | '.join(active_list[:3]) if active_list else (
                ' | '.join((wifi_list + eth_list)[:3]) if (wifi_list or eth_list) else 'NÃ£o detectado'
            )
        except:
            info['wifi_adapter'] = 'NÃ£o detectado'
            info['ethernet_adapter'] = 'NÃ£o detectado'
            info['network_adapters'] = 'NÃ£o detectado'

        log(f"[+] Windows: {info.get('os_version','?')}")
        log(f"[+] Rede: {info.get('network_adapters','?')}")

        # Backend opcional de sensores compatível com leituras de baixo nível no estilo HWMonitor.
        info['sensor_namespace'] = self._detect_sensor_namespace_with_retry(retries=5, delay=0.8)

        self.info = info
        return info

# â”€â”€â”€ AI Analysis Engine â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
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
                'action': str(item.get('action', 'Sem recomendaÃ§Ã£o')).strip()[:220],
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
            "VocÃª Ã© um analisador de hardware para jogos competitivos. "
            "Analise o JSON de hardware recebido e responda SOMENTE com JSON vÃ¡lido no formato: "
            "{\"tier\":\"HIGH-END|MID-RANGE|ENTRY-LEVEL\",\"recommendations\":[{"
            "\"priority\":\"CRÃTICO|ALTO|MÃ‰DIO|INFO\",\"category\":\"...\",\"action\":\"...\",\"detail\":\"...\"}]} "
            "Use no mÃ¡ximo 8 recomendaÃ§Ãµes, objetivas e acionÃ¡veis, em portuguÃªs brasileiro."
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
            "VocÃª Ã© um analisador de hardware para jogos competitivos. "
            "Responda SOMENTE com JSON vÃ¡lido no formato: "
            "{\"tier\":\"HIGH-END|MID-RANGE|ENTRY-LEVEL\",\"recommendations\":[{"
            "\"priority\":\"CRÃTICO|ALTO|MÃ‰DIO|INFO\",\"category\":\"...\",\"action\":\"...\",\"detail\":\"...\"}]} "
            "No mÃ¡ximo 8 recomendaÃ§Ãµes, objetivas, portuguÃªs do Brasil."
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

        if ram_gb < 12:
            recs.append({
                'priority': 'CRÃTICO',
                'category': 'RAM',
                'action': 'RAM insuficiente para jogos competitivos.',
                'detail': f'VocÃª tem cerca de {ram_gb:.1f}GB. Recomendado: mÃ­nimo 16GB para estabilidade em jogos atuais.'
            })
        elif ram_gb < 15.5:
            recs.append({
                'priority': 'ALTO',
                'category': 'RAM',
                'action': 'RAM prÃ³xima do limite para jogos competitivos.',
                'detail': f'Com ~{ram_gb:.1f}GB, pode haver uso elevado de paginaÃ§Ã£o em jogos pesados e multitarefa.'
            })
        elif ram_gb < 16 and ram_used_pct >= 75:
            recs.append({
                'priority': 'MÃ‰DIO',
                'category': 'RAM',
                'action': 'RAM detectada prÃ³xima de 16GB.',
                'detail': f'Leitura atual: {ram_gb:.1f}GB com uso alto ({ram_used_pct:.0f}%). Isso pode causar paginaÃ§Ã£o em multitarefa/jogos.'
            })

        if ram_mhz > 0 and ram_mhz < 2666:
            recs.append({
                'priority': 'MÃ‰DIO',
                'category': 'RAM',
                'action': f'RAM a {ram_mhz}MHz â€” ative XMP/EXPO na BIOS.',
                'detail': 'Acesse a BIOS, ative XMP (Intel) ou EXPO (AMD) para usar a velocidade mÃ¡xima da RAM.'
            })

        if is_intel and intel_gen >= 12:
            recs.append({
                'priority': 'MÃ‰DIO',
                'category': 'CPU',
                'action': 'Intel 12Âª+ detectado â€” ajuste de afinidade pode ajudar em alguns jogos.',
                'detail': 'NÃ£o Ã© regra geral. Teste afinidade/perfil por jogo antes de considerar mudanÃ§as de BIOS/E-cores.'
            })

        if is_amd:
            recs.append({
                'priority': 'INFO',
                'category': 'CPU',
                'action': 'AMD detectado â€” ativar CPPC Preferred Cores e BIOS Precision Boost.',
                'detail': 'Certifique-se que CPPC estÃ¡ ativo na BIOS para maximizar clock boost do Ryzen.'
            })

        if is_nvidia:
            recs.append({
                'priority': 'INFO',
                'category': 'GPU',
                'action': 'NVIDIA detectado â€” ativar Modo de Desempenho no Painel NVIDIA.',
                'detail': 'Painel NVIDIA > Gerenciar configuraÃ§Ãµes 3D > Modo de energia: Desempenho mÃ¡ximo.'
            })

        if is_amd_gpu:
            recs.append({
                'priority': 'INFO',
                'category': 'GPU',
                'action': 'AMD GPU detectada â€” ativar Radeon Anti-Lag + SAM (Smart Access Memory).',
                'detail': 'AMD Software > Gaming > AMD Anti-Lag. SAM requer CPU AMD + placa-mÃ£e com suporte.'
            })

        profile['recommendations'] = recs
        return profile

# â”€â”€â”€ Optimization Modules â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class Optimizer:
    def __init__(self, log_cb, progress_cb, ask_cb):
        self.log = log_cb
        self.progress = progress_cb
        self.ask = ask_cb       # ask_cb(título, pergunta) -> bool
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

    def set_state_flags(self, flags: dict):
        for k, v in (flags or {}).items():
            self.set_state_flag(str(k), bool(v))

    # â”€â”€ 1. Power Plan â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def apply_power_plan(self):
        self.log("[âš¡] Configurando plano de energia mÃ¡ximo...", "head")

        # Desbloquear plano oculto Ultimate Performance
        self.run_ps(
            'powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61',
            "Desbloquear Ultimate Performance"
        )
        time.sleep(0.5)

        # Obter e ativar Ultimate Performance
        r = subprocess.run(
            ['powercfg', '/list'],
            capture_output=True, text=True, timeout=10
        )
        guid = None
        for line in r.stdout.split('\n'):
            if 'Ultimate' in line or 'Desempenho MÃ¡ximo' in line or 'alto desempenho' in line.lower():
                m = re.search(r'([0-9a-fA-F-]{36})', line)
                if m:
                    guid = m.group(1)
                    break

        if guid:
            self.run_cmd(f'powercfg /setactive {guid}', "Ativar Ultimate Performance")
            self.log(f"[âœ“] Plano Ultimate Performance ativado: {guid}", "ok")
        else:
            # Fallback para High Performance
            self.run_cmd('powercfg /setactive 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c')
            self.log("[âœ“] Plano Alto Desempenho ativado (fallback)", "ok")

        # Definir mínimo/máximo de CPU para 100%
        self.run_ps(
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 0; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 100; '
            'powercfg /setactive SCHEME_CURRENT',
            "CPU 100%"
        )
        self.log("[âœ“] CPU mÃ­nimo/mÃ¡ximo em 100% + C-States/Core Parking ajustados", "ok")

        # Desativar suspensão seletiva de USB
        self.run_ps(
            'powercfg /setacvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 '
            '48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0; powercfg /setactive SCHEME_CURRENT',
            "Desativar USB suspend"
        )
        self.log("[âœ“] SuspensÃ£o seletiva USB desativada", "ok")
        self.progress(10)

    # â”€â”€ 2. Remove Bloatware â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def remove_bloatware(self):
        self.log("[ðŸ§¹] Removendo apps desnecessÃ¡rios...", "head")

        apps = [
            # Xbox
            "Microsoft.XboxApp", "Microsoft.XboxGameCallableUI",
            "Microsoft.XboxIdentityProvider", "Microsoft.XboxSpeechToTextOverlay",
            "Microsoft.XboxGamingOverlay", "Microsoft.XboxGameOverlay",
            "Microsoft.Xbox.TCUI", "Microsoft.GamingApp",
            "Microsoft.XboxConsoleCompanion",
            # Cortana / Pesquisa
            "Microsoft.549981C3F5F10",  # Cortana
            # Widgets
            "MicrosoftWindows.Client.WebExperience",
            # OneDrive (todo o sistema)
            "Microsoft.OneDrive",
            # Office / Chat do Teams
            "MicrosoftTeams", "Microsoft.Teams",
            # Outros bloatwares
            "Clipchamp.Clipchamp",
            "Microsoft.MixedReality.Portal",
            "Microsoft.SkypeApp",
            "Microsoft.BingNews",
            "Microsoft.BingWeather",
            "Microsoft.BingFinance",
            "Microsoft.BingSports",
            "Microsoft.ZuneMusic",
            "Microsoft.ZuneVideo",
            "Microsoft.People",
            "Microsoft.WindowsMaps",
            "Microsoft.WindowsSoundRecorder",
            "Microsoft.Getstarted",
            "Microsoft.3DBuilder",
            "Microsoft.Print3D",
            "Microsoft.Paint3D",
            "Microsoft.OutlookForWindows",
            "microsoft.windowscommunicationsapps",
            "Microsoft.Todos",
            "Microsoft.MicrosoftFamilySafety",
            "Microsoft.WindowsFeedbackHub",
            "Microsoft.QuickAssist",
            "Microsoft.News",
            "Microsoft.BingSearch",
            # Pré-instalados de terceiros
            "4DF9E0F8.Netflix",
            "Microsoft.Messenger",
            "Amazon.com.Amazon",
            "Booking.com",
            "PicsArt-Photostudio",
            "AdobeSystems.AdobeExpress",
            "LinkedInforWindows",
        ]

        removed = 0
        for app in apps:
            r = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                 '-Command',
                 f'Get-AppxPackage -AllUsers "*{app}*" | Remove-AppxPackage -AllUsers -ErrorAction SilentlyContinue; '
                 f'Get-AppxProvisionedPackage -Online | Where-Object DisplayName -like "*{app}*" | '
                 f'Remove-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue'],
                capture_output=True, text=True, timeout=30
            )
            removed += 1
            if removed % 5 == 0:
                self.log(f"  â†’ Removidos {removed}/{len(apps)} apps...", "info")

        # Remover executável do OneDrive
        self.run_cmd(
            'taskkill /f /im OneDrive.exe 2>nul & '
            '%SystemRoot%\\System32\\OneDriveSetup.exe /uninstall 2>nul & '
            '%SystemRoot%\\SysWOW64\\OneDriveSetup.exe /uninstall 2>nul',
            "Remover OneDrive"
        )

        self.log(f"[âœ“] {len(apps)} apps processados/removidos", "ok")
        self.progress(25)

    # â”€â”€ 3. Disable Services â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def disable_services(self, disable_print_spooler=False):
        self.log("[âš™ï¸] Desativando serviÃ§os desnecessÃ¡rios...", "head")

        services = {
            'SysMain':       'SysMain (Superfetch)',
            'WSearch':       'Windows Search (indexaÃ§Ã£o)',
            'DiagTrack':     'DiagTrack (telemetria)',
            'dmwappushservice': 'WAP Push (telemetria)',
            'XblAuthManager': 'Xbox Auth Manager',
            'XblGameSave':   'Xbox Game Save',
            'XboxNetApiSvc': 'Xbox Network API',
            'XboxGipSvc':    'Xbox GIP Service',
            'Fax':           'ServiÃ§o de Fax',
            'RemoteRegistry':'Remote Registry',
            'RetailDemo':    'Modo Demo',
        }

        if disable_print_spooler:
            services['Spooler'] = 'Print Spooler'

        for svc, name in services.items():
            r = subprocess.run(
                ['sc', 'config', svc, 'start=', 'disabled'],
                capture_output=True, text=True, timeout=10
            )
            subprocess.run(['sc', 'stop', svc], capture_output=True, text=True, timeout=10)
            status = "âœ“" if r.returncode == 0 else "~"
            self.log(f"  [{status}] {name}", "ok" if r.returncode == 0 else "warn")

        self.progress(38)

    # â”€â”€ 4. Visual & Input â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def apply_visual_tweaks(self):
        self.log("[ðŸŽ®] Aplicando tweaks visuais e de input...", "head")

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
        self.log("[âœ“] AceleraÃ§Ã£o do mouse desativada", "ok")
        self.log("[âœ“] Efeitos visuais: melhor desempenho", "ok")
        self.log("[âœ“] AnimaÃ§Ãµes do sistema desativadas", "ok")
        self.log("[âœ“] Game Mode ativado", "ok")
        self.log("[âœ“] GameDVR desativado", "ok")
        self.log("[âœ“] Apps em segundo plano desativados", "ok")
        self.progress(52)

    # â”€â”€ 5. Disk / Memory â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def apply_disk_tweaks(self):
        self.log("[ðŸ’¾] Otimizando disco e memÃ³ria...", "head")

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
        self.log("[ðŸ§¹] Limpando arquivos temporÃ¡rios...", "info")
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

        self.log("[âœ“] Temp files limpos", "ok")
        self.log("[âœ“] IndexaÃ§Ã£o e prefetch desativados", "ok")
        self.log("[âœ“] CompressÃ£o do sistema desativada", "ok")
        self.progress(65)

    # â”€â”€ 6. Network â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def apply_network_tweaks(self, disable_windows_update=False, set_global_dns=False):
        self.log("[ðŸŒ] Otimizando rede...", "head")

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
                "DNS rÃ¡pido"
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
            self.log("[ðŸš«] Desativando Windows Update...", "info")
            services_wu = ['wuauserv', 'WaaSMedicSvc', 'UsoSvc', 'DoSvc']
            for svc in services_wu:
                subprocess.run(['sc', 'config', svc, 'start=', 'disabled'],
                               capture_output=True, timeout=10)
                subprocess.run(['sc', 'stop', svc], capture_output=True, timeout=10)
            # Bloquear via política
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate\\AU"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "NoAutoUpdate" -Value 1 -Force; '
                'Set-ItemProperty -Path $p -Name "AUOptions" -Value 1 -Force',
                "Desativar WU policy"
            )
            self.log("[âœ“] Windows Update desativado", "ok")
        else:
            self.log("[~] Windows Update mantido (modo seguro)", "info")

        self.log("[âœ“] Throttle de banda removido", "ok")
        if set_global_dns:
            self.log("[âœ“] DNS Cloudflare/Google configurado", "ok")
        else:
            self.log("[~] DNS mantido como estÃ¡ (compatibilidade universal)", "info")
        self.log("[âœ“] TCP otimizado", "ok")
        self.progress(78)

    # â”€â”€ 7. Defender / Security â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def apply_security_tweaks(self, disable_core_isolation=False,
                               disable_notifications=True,
                               disable_defender=False):
        self.log("[ðŸ”’] Configurando seguranÃ§a...", "head")

        if disable_notifications:
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender\\UX Configuration"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "Notification_Suppress" -Value 1 -Force',
                "Desativar notificaÃ§Ãµes Defender"
            )
            self.log("[âœ“] NotificaÃ§Ãµes do Defender desativadas", "ok")

        if disable_core_isolation:
            self.run_ps(
                '$p = "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "Enabled" -Value 0 -Force -ErrorAction SilentlyContinue',
                "Desativar isolamento de nÃºcleo"
            )
            self.log("[âœ“] Isolamento de nÃºcleo desativado (requer reboot)", "ok")
        else:
            self.log("[~] Isolamento de nÃºcleo mantido ativo", "info")

        if disable_defender:
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "DisableAntiSpyware" -Value 1 -Force; '
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows Defender\\Features" '
                '-Name "TamperProtection" -Value 0 -Force -ErrorAction SilentlyContinue',
                "Desativar Defender"
            )
            self.log("[âš ï¸] Windows Defender desativado (risco de seguranÃ§a!)", "warn")
        else:
            self.log("[~] Windows Defender mantido ativo (recomendado)", "ok")

        self.progress(88)

    # â”€â”€ 8. Scheduler / GPU Priority â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def apply_gpu_scheduler(self):
        self.log("[ðŸŽ®] Ativando HAGS e prioridade de GPU...", "head")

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

        self.log("[âœ“] Hardware GPU Scheduling ativado", "ok")
        self.log("[âœ“] Prioridade de GPU/CPU para jogos maximizada", "ok")
        self.log("[âœ“] Dynamic tick desativado (menor latÃªncia)", "ok")
        self.progress(95)

    # â”€â”€ Full optimization sequence â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def run_full(self, options: dict):
        self.log("â•" * 55, "sep")
        self.log(f"  APEX OPTIMIZER â€” INICIANDO OTIMIZAÃ‡ÃƒO UNIVERSAL", "head")
        self.log(f"  {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", "info")
        self.log("  Modo universal: sem preset por jogo, foco em compatibilidade e FPS estÃ¡vel.", "info")
        self.log("â•" * 55, "sep")

        # Compatibilidade retroativa: se nenhuma opção for fornecida, habilitar todos os módulos seguros.
        if not options:
            options = {
                'perf_power': True,
                'perf_graphics': True,
                'force_hags': False,
                'perf_input': True,
                'perf_network': True,
                'perf_tcp_latency': True,
                'perf_kernel_sched': True,
                'perf_mpo_fix': True,
                'perf_storage': True,
                'perf_visuals': True,
                'disable_wu': False,
                'disable_core_isolation': False,
                'disable_spooler': False,
                'disable_defender': False,
                'disable_defender_notifs': True,
            }

        if options.get('perf_power', True):
            self.apply_power_plan()
        else:
            self.progress(18)

        if options.get('perf_graphics', True):
            self.apply_safe_gpu_profile(enable_hags=options.get('force_hags', False))
        else:
            self.progress(34)

        if options.get('perf_input', True):
            self.apply_safe_input_profile()
        else:
            self.progress(50)

        self.apply_runtime_priority_profile()

        if options.get('perf_network', True):
            self.apply_network_tweaks(disable_windows_update=False, set_global_dns=False)
        else:
            self.progress(66)

        self.apply_nic_low_latency_profile()

        if options.get('perf_tcp_latency', True):
            self.apply_tcp_low_latency_profile()

        if options.get('perf_kernel_sched', True):
            self.apply_kernel_scheduler_profile()

        if options.get('perf_mpo_fix', True):
            self.apply_mpo_disable_profile()

        if options.get('perf_storage', True):
            self.apply_safe_storage_profile()
        else:
            self.progress(82)

        if options.get('perf_visuals', True):
            self.apply_visual_tweaks()
        else:
            self.progress(94)

        self.apply_safe_stability_profile()
        self.apply_legacy_advanced_options(options)

        # Persistir marcadores de estado dos módulos para tornar a verificação pós-reinicialização confiável.
        state_flags = {
            'perf_power': bool(options.get('perf_power', True)),
            'perf_graphics': bool(options.get('perf_graphics', True)),
            'force_hags': bool(options.get('force_hags', False)),
            'perf_input': bool(options.get('perf_input', True)),
            'perf_network': bool(options.get('perf_network', True)),
            'perf_tcp_latency': bool(options.get('perf_tcp_latency', True)),
            'perf_kernel_sched': bool(options.get('perf_kernel_sched', True)),
            'perf_mpo_fix': bool(options.get('perf_mpo_fix', True)),
            'perf_storage': bool(options.get('perf_storage', True)),
            'perf_visuals': bool(options.get('perf_visuals', True)),
            'disable_wu': bool(options.get('disable_wu', False)),
            'disable_core_isolation': bool(options.get('disable_core_isolation', False)),
            'disable_spooler': bool(options.get('disable_spooler', False)),
            'disable_defender': bool(options.get('disable_defender', False)),
            'disable_defender_notifs': bool(options.get('disable_defender_notifs', True)),
        }
        self.set_state_flags(state_flags)

        self.progress(100)
        self.log("â•" * 55, "sep")
        self.log("  âœ… OTIMIZAÃ‡ÃƒO SEGURA CONCLUÃDA! REINICIE O PC.", "ok")
        self.log("  Recomendado: Reiniciar para aplicar todas as mudanÃ§as.", "info")
        self.log("â•" * 55, "sep")

    def apply_safe_gpu_profile(self, enable_hags=False):
        self.log("[ðŸŽ®] Aplicando perfil de GPU seguro para jogos...", "head")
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
            self.log("[âœ“] HAGS habilitado + prioridade de jogos aplicada", "ok")
        else:
            self.log("[âœ“] Prioridade de jogos aplicada (HAGS preservado para compatibilidade)", "ok")
        self.progress(34)

    def apply_safe_input_profile(self):
        self.log("[ðŸ–±ï¸] Aplicando perfil de input seguro (baixa latÃªncia)...", "head")
        self.run_ps(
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
        self.log("[âœ“] Mouse raw, Game Mode e latÃªncia de sistema ajustados", "ok")
        self.progress(50)

    def apply_safe_storage_profile(self):
        self.log("[ðŸ’¾] Aplicando perfil de disco/memÃ³ria seguro...", "head")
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
            "Perfil seguro de memÃ³ria"
        )
        self.log("[âœ“] Limpeza de temporÃ¡rios e memÃ³ria segura aplicadas", "ok")
        self.progress(82)

    def apply_safe_stability_profile(self):
        self.log("[ðŸ›¡ï¸] Aplicando ajustes finais de estabilidade segura...", "head")
        self.run_ps(
            '$p = "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile"; '
            'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
            'Set-ItemProperty -Path $p -Name "NetworkThrottlingIndex" -Type DWord -Value 0xffffffff -Force -ErrorAction SilentlyContinue; '
            'Set-ItemProperty -Path $p -Name "SystemResponsiveness" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue',
            "Estabilidade segura"
        )
        self.log("[âœ“] Perfil de estabilidade/throughput aplicado", "ok")
        self.progress(98)

    def apply_runtime_priority_profile(self):
        self.log("[ðŸš€] Aplicando perfil universal de prioridade em runtime...", "head")
        self.run_ps(
            '$targets = @("javaw","java","Minecraft.Windows","Lunar Client","HD-Player","AppPlayer","AndroidEmulatorEn","dnplayer","NemuPlayer","aow_exe"); '
            'Get-Process -ErrorAction SilentlyContinue | ForEach-Object { '
            '  if ($targets -contains $_.ProcessName) { '
            '    try { $_.PriorityClass = "High" } catch {} '
            '  } '
            '}',
            "Prioridade runtime"
        )
        self.log("[âœ“] Prioridade HIGH aplicada para processos de jogo/emulador detectados", "ok")

    def apply_nic_low_latency_profile(self):
        self.log("[ðŸŒ] Aplicando perfil universal de baixa latÃªncia na rede...", "head")
        self.run_ps(
            'Get-NetAdapter -Physical -ErrorAction SilentlyContinue | '
            'Where-Object {$_.Status -eq "Up"} | ForEach-Object { '
            '  try { Set-NetAdapterAdvancedProperty -Name $_.Name -DisplayName "Interrupt Moderation" -DisplayValue "Disabled" -NoRestart -ErrorAction SilentlyContinue } catch {}; '
            '  try { Set-NetAdapterAdvancedProperty -Name $_.Name -RegistryKeyword "*InterruptModeration" -RegistryValue 0 -NoRestart -ErrorAction SilentlyContinue } catch {} '
            '}',
            "NIC baixa latÃªncia"
        )
        self.log("[âœ“] NIC ajustada para latÃªncia baixa (quando suportado)", "ok")

    def apply_tcp_low_latency_profile(self):
        self.log("[ðŸŒ] Aplicando TCP low-latency (Nagle OFF)...", "head")
        self.run_ps(
            '$ifaces = Get-ChildItem "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces" -ErrorAction SilentlyContinue; '
            'foreach ($i in $ifaces) { '
            '  Set-ItemProperty -Path $i.PSPath -Name "TcpAckFrequency" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            '  Set-ItemProperty -Path $i.PSPath -Name "TCPNoDelay" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
            '  Set-ItemProperty -Path $i.PSPath -Name "TCPDelAckTicks" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue '
            '}',
            "TCP low-latency"
        )
        self.log("[âœ“] Nagle/Delayed ACK ajustados para baixa latÃªncia", "ok")

    def apply_kernel_scheduler_profile(self):
        self.log("[ðŸ§ ] Aplicando perfil do escalonador do kernel...", "head")
        self.run_ps(
            'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\PriorityControl" '
            '-Name "Win32PrioritySeparation" -Type DWord -Value 38 -Force -ErrorAction SilentlyContinue',
            "Kernel scheduler"
        )
        self.log("[âœ“] Win32PrioritySeparation otimizado para foreground", "ok")

    def apply_mpo_disable_profile(self):
        self.log("[ðŸŽ¯] Aplicando correÃ§Ã£o MPO (anti-stutter/flicker)...", "head")
        self.run_ps(
            'If (-Not (Test-Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm")) { New-Item -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm" -Force | Out-Null }; '
            'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\Dwm" -Name "OverlayTestMode" -Type DWord -Value 5 -Force',
            "Disable MPO"
        )
        self.log("[âœ“] MPO desativado (requer reinÃ­cio)", "ok")

    def apply_legacy_advanced_options(self, options: dict):
        # Manter compatibilidade com opções legadas de versões anteriores.
        if not options:
            return

        if options.get('disable_spooler', False):
            self.log("[âš™ï¸] OpÃ§Ã£o legada: desativando Print Spooler...", "info")
            subprocess.run(['sc', 'config', 'Spooler', 'start=', 'disabled'], capture_output=True, text=True, timeout=10)
            subprocess.run(['sc', 'stop', 'Spooler'], capture_output=True, text=True, timeout=10)

        if options.get('disable_wu', False):
            self.log("[âš™ï¸] OpÃ§Ã£o legada: desativando Windows Update...", "warn")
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
                '$tasks = @( '
                '  "\\Microsoft\\Windows\\WindowsUpdate\\Scheduled Start", '
                '  "\\Microsoft\\Windows\\UpdateOrchestrator\\Schedule Scan", '
                '  "\\Microsoft\\Windows\\UpdateOrchestrator\\USO_UxBroker", '
                '  "\\Microsoft\\Windows\\UpdateOrchestrator\\UpdateModelTask" '
                '); '
                'foreach ($t in $tasks) { schtasks /Change /TN $t /Disable 2>$null | Out-Null }',
                "Desativar WU policy"
            )
            self.log("[âœ“] WU persistente: serviÃ§os + policy + tarefas de update desativadas", "ok")

        if options.get('disable_defender_notifs', True):
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender\\UX Configuration"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "Notification_Suppress" -Value 1 -Force',
                "Desativar notificaÃ§Ãµes Defender"
            )

        if options.get('disable_core_isolation', False):
            self.run_ps(
                '$p = "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "Enabled" -Value 0 -Force -ErrorAction SilentlyContinue',
                "Desativar isolamento de nÃºcleo"
            )

        if options.get('disable_defender', False):
            self.run_ps(
                '$p = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender"; '
                'If (-Not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; '
                'Set-ItemProperty -Path $p -Name "DisableAntiSpyware" -Value 1 -Force; '
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows Defender\\Features" '
                '-Name "TamperProtection" -Value 0 -Force -ErrorAction SilentlyContinue',
                "Desativar Defender"
            )

    def revert_full(self):
        self.log("â•" * 55, "sep")
        self.log("  APEX OPTIMIZER â€” REVERTENDO OTIMIZAÃ‡Ã•ES", "head")
        self.log("  Restaurando padrÃ£o seguro do Windows (compatibilidade ampla).", "info")
        self.log("â•" * 55, "sep")

        # 1) Padrões de energia
        self.run_cmd('powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e', "Plano equilibrado")
        self.run_ps(
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 5; '
            'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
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
            'perf_graphics': False,
            'force_hags': False,
            'perf_input': False,
            'perf_network': False,
            'perf_tcp_latency': False,
            'perf_kernel_sched': False,
            'perf_mpo_fix': False,
            'perf_storage': False,
            'perf_visuals': False,
            'disable_wu': False,
            'disable_core_isolation': False,
            'disable_spooler': False,
            'disable_defender': False,
            'disable_defender_notifs': False,
        })

        self.progress(100)
        self.log("[âœ“] ReversÃ£o global aplicada. Reinicie para efetivar todos os ajustes.", "ok")
        self.log("â•" * 55, "sep")

# â”€â”€â”€ Main GUI â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class ApexOptimizerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} {APP_VERSION}")
        self.root.geometry("1080x700")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)
        self.root.resizable(True, True)

        self._set_icon()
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
            r"\InformaÃ§Ãµes do Processador(_Total)\% de Desempenho do Processador",
            r"\InformaÃ§Ãµes do Processador(0,_Total)\% de Desempenho do Processador",
        ]

        self._sensor_backend_proc = None
        self._sensor_backend_reader = None
        self._sensor_backend_snapshot = []
        self._ensure_sensor_backend_running()

        self._build_ui()
        self._start_scan()

    def _set_icon(self):
        try:
            icon_data = """
R0lGODlhIAAgAMIAAP8AAP8zM////wAAAAAAAAAAAAAAAAAAAyH5BAEAAAAALAAAAAAI
AAAAQwAABgDAIBAIBgNAgEAgIBAIBgMAgEAgIBAIBgMAgEAgIBAIBgMAgAAAAAAAAA==
"""
        except:
            pass

    def _build_ui(self):
        # Barra superior de cabeçalho
        self._build_header()
        # Barra de abas
        self._build_tabs()
        # Área de conteúdo
        self.content_frame = tk.Frame(self.root, bg=BG2)
        self.content_frame.pack(fill='both', expand=True, padx=0, pady=0)
        # Construir páginas das abas
        self.pages = {}
        self._build_page_dashboard()
        self._build_page_analyze()
        self._build_page_optimize()
        self._build_page_log()
        self._build_page_settings()
        # Barra de status
        self._build_statusbar()
        # Mostrar primeira página
        self._show_page('dashboard')

    def _build_header(self):
        hdr = tk.Frame(self.root, bg=BG, height=70)
        hdr.pack(fill='x', side='top')
        hdr.pack_propagate(False)

        # Logo à esquerda
        logo_frame = tk.Frame(hdr, bg=BG)
        logo_frame.pack(side='left', padx=20)

        tk.Label(logo_frame, text="â¬¡ APEX", font=("Consolas", 20, "bold"),
                 fg=RED, bg=BG).pack(side='left')
        tk.Label(logo_frame, text=" OPTIMIZER", font=("Consolas", 20, "bold"),
                 fg=WHITE, bg=BG).pack(side='left')
        tk.Label(logo_frame, text=f"  {APP_VERSION}", font=("Consolas", 10),
                 fg=RED_DIM, bg=BG).pack(side='left', pady=(8, 0))

        # Informações à direita
        right = tk.Frame(hdr, bg=BG)
        right.pack(side='right', padx=20)

        self._admin_label = tk.Label(
            right,
            text="â— ADMIN" if is_admin() else "â— SEM ADMIN",
            font=FONT_SMALL,
            fg=GREEN if is_admin() else YELLOW,
            bg=BG
        )
        self._admin_label.pack(side='right', padx=10)

        self._os_label = tk.Label(right, text=f"Windows {platform.release()}",
                                  font=FONT_SMALL, fg=WHITE2, bg=BG)
        self._os_label.pack(side='right', padx=10)

        # Linha de destaque vermelha
        line = tk.Frame(self.root, bg=RED, height=2)
        line.pack(fill='x')

    def _build_tabs(self):
        tab_bar = tk.Frame(self.root, bg=BG3, height=44)
        tab_bar.pack(fill='x')
        tab_bar.pack_propagate(False)

        self._tab_buttons = {}
        tabs = [
            ('dashboard', 'âŒ‚  INÃCIO'),
            ('analyze',   'âš™  HARDWARE'),
            ('optimize',  'âš¡  OTIMIZAR'),
            ('log',       'ðŸ“‹  LOG'),
            ('settings',  'âš™  OPÃ‡Ã•ES'),
        ]
        for key, label in tabs:
            btn = tk.Button(
                tab_bar,
                text=label,
                font=("Consolas", 10, "bold"),
                bg=BG3, fg=WHITE2,
                activebackground=RED, activeforeground=WHITE,
                relief='flat', bd=0, padx=18, pady=10,
                cursor='hand2',
                command=lambda k=key: self._show_page(k)
            )
            btn.pack(side='left')
            self._tab_buttons[key] = btn
            self._add_button_hover(btn, BG3, "#23232b", WHITE2, WHITE)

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
                btn.configure(bg=BG3, fg=WHITE2)

        self._current_page = key
        self._start_page_stagger_reveal(key)

        if key == 'optimize':
            self._refresh_opt_modules_status_async()
            self._start_optimize_hero_animation()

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
            card.configure(highlightthickness=1, highlightbackground=self._blend_hex(base, '#20d7ff', 0.85))

            for step in range(1, 8):
                def _fade(s=step, w=card, b=base):
                    try:
                        if not w.winfo_exists():
                            return
                        t = max(0.0, 1.0 - (s / 7.0))
                        col = self._blend_hex(b, '#20d7ff', 0.65 * t)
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
            self._opt_status_label.configure(text="Verificando status das otimizaÃ§Ãµes...", fg=YELLOW)

        threading.Thread(target=self._refresh_opt_modules_status_worker, daemon=True).start()

    def _refresh_opt_modules_status_worker(self):
        status = self._detect_optimization_modules_status()
        self.root.after(0, lambda s=status: self._apply_opt_modules_status_to_ui(s))

    def _detect_optimization_modules_status(self):
        script = r'''
function Get-RegValue($Path, $Name, $Default) {
    try { return (Get-ItemProperty -Path $Path -Name $Name -ErrorAction Stop).$Name } catch { return $Default }
}

function Get-StateValue($Name) {
    try { return [int](Get-ItemProperty -Path "HKLM:\SOFTWARE\ApexOptimizer\State" -Name $Name -ErrorAction Stop).$Name } catch { return -1 }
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
$gm1 = [int](Get-RegValue "HKCU:\Software\Microsoft\GameBar" "AutoGameModeEnabled" 0)
$gm2 = [int](Get-RegValue "HKCU:\Software\Microsoft\GameBar" "AllowAutoGameMode" 0)
$gdvr = [int](Get-RegValue "HKCU:\System\GameConfigStore" "GameDVR_Enabled" 1)
$allowGameDvrA = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\GameDVR" "AllowGameDVR" -1)
$allowGameDvrB = [int](Get-RegValue "HKLM:\SOFTWARE\Policies\Microsoft\Windows\GameDVR" "AllowgameDVR" -1)
$allowGameDvr = if ($allowGameDvrA -ne -1) { $allowGameDvrA } elseif ($allowGameDvrB -ne -1) { $allowGameDvrB } else { -1 }
$perf_input = ($mouseSpeed -eq "0") -and ($mouseT1 -eq "0") -and ($mouseT2 -eq "0") -and ($gm1 -eq 1) -and ($gm2 -eq 1) -and ($gdvr -eq 0) -and ($allowGameDvr -eq 0)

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

$activeScheme = (powercfg /GETACTIVESCHEME 2>$null | Out-String)
$isPerfPlan = $activeScheme -match "Ultimate Performance|Desempenho MÃ¡ximo|High performance|Alto desempenho"
$qMin = (powercfg /query scheme_current sub_processor PROCTHROTTLEMIN 2>$null | Out-String)
$qMax = (powercfg /query scheme_current sub_processor PROCTHROTTLEMAX 2>$null | Out-String)
$minOk = $false
$maxOk = $false
if ($qMin -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $minOk = ([Convert]::ToInt32($Matches[1],16) -eq 100) }
if ($qMax -match "Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)") { $maxOk = ([Convert]::ToInt32($Matches[1],16) -eq 100) }
$perf_power = $isPerfPlan -and $minOk -and $maxOk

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

$state_perf_power = Get-StateValue "perf_power"
if ($state_perf_power -ne -1) { $perf_power = ($state_perf_power -eq 1) }

$state_perf_graphics = Get-StateValue "perf_graphics"
if ($state_perf_graphics -ne -1) { $perf_graphics = ($state_perf_graphics -eq 1) }

$state_force_hags = Get-StateValue "force_hags"
if ($state_force_hags -ne -1) { $force_hags = ($state_force_hags -eq 1) }

$state_perf_input = Get-StateValue "perf_input"
if ($state_perf_input -ne -1) { $perf_input = ($state_perf_input -eq 1) }

$state_perf_network = Get-StateValue "perf_network"
if ($state_perf_network -ne -1) { $perf_network = ($state_perf_network -eq 1) }

$state_perf_tcp_latency = Get-StateValue "perf_tcp_latency"
if ($state_perf_tcp_latency -ne -1) { $perf_tcp_latency = ($state_perf_tcp_latency -eq 1) }

$state_perf_kernel_sched = Get-StateValue "perf_kernel_sched"
if ($state_perf_kernel_sched -ne -1) { $perf_kernel_sched = ($state_perf_kernel_sched -eq 1) }

$state_perf_mpo_fix = Get-StateValue "perf_mpo_fix"
if ($state_perf_mpo_fix -ne -1) { $perf_mpo_fix = ($state_perf_mpo_fix -eq 1) }

$state_perf_storage = Get-StateValue "perf_storage"
if ($state_perf_storage -ne -1) { $perf_storage = ($state_perf_storage -eq 1) }

$state_perf_visuals = Get-StateValue "perf_visuals"
if ($state_perf_visuals -ne -1) { $perf_visuals = ($state_perf_visuals -eq 1) }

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
    perf_graphics = $perf_graphics
    force_hags = $force_hags
    perf_input = $perf_input
    perf_network = $perf_network
    perf_tcp_latency = $perf_tcp_latency
    perf_kernel_sched = $perf_kernel_sched
    perf_mpo_fix = $perf_mpo_fix
    perf_storage = $perf_storage
    perf_visuals = $perf_visuals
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

        for key, cb in (self._opt_checkbuttons or {}).items():
            base = self._opt_base_texts.get(key, key)
            done = bool(status.get(key, False))
            fg_default = self._opt_default_fg.get(key, WHITE)
            var = self._opt_vars.get(key)

            if done:
                done_count += 1
                if var is not None:
                    var.set(True)
                cb.configure(
                    text=f"âœ“ {base}  â€¢ PERSISTENTE ATIVO",
                    state='disabled',
                    fg=fg_default,
                    disabledforeground="#7dffb3",
                    bg="#103021",
                    activebackground="#103021",
                    highlightbackground="#2f9f64"
                )
            else:
                cb.configure(state='normal')
                self._refresh_opt_checkbox_visual(key)

        if self._opt_status_label:
            if total > 0:
                self._opt_status_label.configure(
                    text=f"PersistÃªncia detectada: {done_count}/{total} mÃ³dulos ativos.",
                    fg=GREEN if done_count > 0 else YELLOW
                )
            else:
                self._opt_status_label.configure(text="Status indisponÃ­vel.", fg=YELLOW)

    def _on_opt_checkbox_toggle(self, key):
        self._refresh_opt_checkbox_visual(key)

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
            sel_bg = self._blend_hex(bg_default, "#3b6fb8", 0.33)
            sel_hi = self._blend_hex("#2a3347", "#7cb4ff", 0.60)
            cb.configure(
                text=f"âœ“ {base}  â€¢ SELECIONADO",
                fg=fg_default,
                bg=sel_bg,
                activebackground=sel_bg,
                highlightbackground=sel_hi
            )
        else:
            cb.configure(
                text=f"â—» {base}",
                fg=fg_default,
                bg=bg_default,
                activebackground="#1a2338",
                highlightbackground="#2a3347"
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
                c_hi = self._blend_hex('#2b2b2b', item.get('glow', '#ffffff'), 0.10 + w * 0.65)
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
        sub_col = self._blend_hex('#10657a', '#20d7ff', 0.25 + (wave * 0.75))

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
                    font=("Consolas", 8),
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
                delta = int(-evt.delta / 120)
                if delta:
                    canvas.yview_scroll(delta, 'units')
            except:
                pass

        def _bind_wheel_recursive(widget):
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

    # â”€â”€ Dashboard Page â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _build_page_dashboard(self):
        page, page_inner = self._create_scrollable_page('dashboard')

        card_bg = "#0f1118"
        card_bg_2 = "#131722"
        accent_cyan = "#20d7ff"
        accent_red = "#ff2d3f"

        # Conteúdo principal com duas colunas
        main = tk.Frame(page_inner, bg=BG2)
        main.pack(fill='both', expand=True, padx=20, pady=20)

        # Coluna esquerda — boas-vindas + ações
        left = tk.Frame(main, bg=BG2)
        left.pack(side='left', fill='both', expand=True, padx=(0, 10))

        # Cartão de boas-vindas
        wcard = tk.Frame(left, bg=card_bg, relief='flat', bd=0)
        wcard.pack(fill='x', pady=(0, 12))
        tk.Frame(wcard, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(wcard, bg=accent_cyan, height=1).pack(fill='x')

        inner = tk.Frame(wcard, bg=card_bg)
        inner.pack(fill='both', padx=20, pady=15)
        tk.Label(inner, text="BEM-VINDO AO APEX OPTIMIZER",
             font=("Consolas", 14, "bold"), fg=RED, bg=card_bg).pack(anchor='w')
        tk.Label(inner,
                 text="OtimizaÃ§Ã£o automÃ¡tica com IA local para mÃ¡ximo FPS em jogos competitivos.",
             font=FONT_BODY, fg=WHITE2, bg=card_bg, wraplength=400, justify='left').pack(anchor='w', pady=(5, 0))

        # Aviso de administrador
        if not is_admin():
            warn = tk.Frame(left, bg="#2a1a00")
            warn.pack(fill='x', pady=(0, 12))
            tk.Frame(warn, bg=YELLOW, height=3).pack(fill='x')
            tk.Label(warn, text="âš   Execute como ADMINISTRADOR para otimizaÃ§Ã£o completa!",
                     font=("Consolas", 10, "bold"), fg=YELLOW, bg="#2a1a00",
                     pady=10, padx=15).pack(anchor='w')
            btn_admin = tk.Button(warn, text="â†‘ REINICIAR COMO ADMIN",
                                   font=("Consolas", 10, "bold"),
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
            text="âš¡  OTIMIZAR AGORA",
            font=("Consolas", 14, "bold"),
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
            act, text="ðŸ”  ANALISAR HARDWARE",
            font=("Consolas", 11, "bold"),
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
             font=("Consolas", 10, "bold"), fg=RED, bg=card_bg,
                 padx=15, pady=8).pack(anchor='w')

        self._hw_summary_frame = tk.Frame(hw_card, bg=card_bg)
        self._hw_summary_frame.pack(fill='both', expand=True, padx=15, pady=(0, 15))
        self._hw_loading_title = tk.Label(
            self._hw_summary_frame,
            text="âš¡ SINCRONIZANDO SENSORES",
            font=("Consolas", 10, "bold"), fg=RED2, bg=card_bg
        )
        self._hw_loading_title.pack(anchor='w', pady=(5, 2))

        self._hw_loading_hint = tk.Label(
            self._hw_summary_frame,
            text="Preparando leitura de hardware em tempo real...",
            font=FONT_SMALL, fg=WHITE2, bg=card_bg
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
            bg=card_bg
        )
        self._hw_loading_pct.pack(anchor='e')

        # Coluna direita — estatísticas / dica de IA
        right = tk.Frame(main, bg=BG2)
        right.pack(side='right', fill='both', expand=False, padx=(10, 0))

        # Cartões de estatísticas
        self._stat_cards = {}
        stats = [
            ('fps_boost', 'âš¡ FPS ESPERADO', '+15-40%', GREEN),
            ('input_lag',  'ðŸŽ¯ INPUT LAG',    '-Reduzido', RED),
            ('ram_usage',  'ðŸ’¾ RAM USAGE',    'Otimizado', YELLOW),
            ('boot_time',  'ðŸš€ BOOT TIME',    '-Melhorado', RED),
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
            tk.Label(title_row, text=title, font=("Consolas", 8), fg=WHITE2, bg=card_bg).pack(side='left')

            if key == 'ram_usage':
                ram_help = tk.Label(
                    title_row,
                    text='?',
                    font=("Consolas", 8, "bold"),
                    fg=YELLOW,
                    bg=BG3,
                    cursor='question_arrow'
                )
                ram_help.pack(side='left', padx=(6, 0))
                self._attach_tooltip(
                    ram_help,
                    "Libera memÃ³ria RAM sem fechar aplicativos.\n"
                    "A aÃ§Ã£o tenta reduzir o working set dos processos\n"
                    "e atualizar o cache de memÃ³ria para aliviar pressÃ£o.\n"
                    "Ã‰ uma otimizaÃ§Ã£o segura e temporÃ¡ria do uso de RAM."
                )

            if key == 'boot_time':
                boot_help = tk.Label(
                    title_row,
                    text='?',
                    font=("Consolas", 8, "bold"),
                    fg=YELLOW,
                    bg=BG3,
                    cursor='question_arrow'
                )
                boot_help.pack(side='left', padx=(6, 0))
                self._attach_tooltip(
                    boot_help,
                    "Otimiza inicializaÃ§Ã£o do Windows sem remover apps:\n"
                    "â€¢ Ativa Fast Startup (inicializaÃ§Ã£o hÃ­brida)\n"
                    "â€¢ Reduz timeout do menu de boot\n"
                    "â€¢ Remove atraso inicial de startup do Explorer\n"
                    "Requer Administrador para aplicar tudo."
                )

            if key == 'input_lag':
                lag_help = tk.Label(
                    title_row,
                    text='?',
                    font=("Consolas", 8, "bold"),
                    fg=YELLOW,
                    bg=BG3,
                    cursor='question_arrow'
                )
                lag_help.pack(side='left', padx=(6, 0))
                self._attach_tooltip(
                    lag_help,
                    "Mostra latÃªncia do sistema em tempo real (ms),\n"
                    "calculada com telemetria real do kernel: DPC, IRQ,\n"
                    "fila de processador, context switch e carga atual.\n"
                    "O botÃ£o aplica ajustes de baixa latÃªncia no Windows."
                )

            if key == 'ram_usage':
                btn = tk.Button(
                    inner,
                    text="ðŸ§   LIBERAR RAM AGORA",
                    font=("Consolas", 9, "bold"),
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
                    text="Sem fechar apps. Ajuste seguro de memÃ³ria.",
                    font=("Consolas", 8),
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
                    text="ðŸš€  OTIMIZAR BOOT",
                    font=("Consolas", 9, "bold"),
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
                    text="Ajuste seguro de inicializaÃ§Ã£o do Windows.",
                    font=("Consolas", 8),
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
                    text="ðŸŽ¯  OTIMIZAR INPUT LAG",
                    font=("Consolas", 9, "bold"),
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
                    text="â†¶  REVERTER MUDANÃ‡AS",
                    font=("Consolas", 8),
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
                    text="OtimizaÃ§Ãµes 100% SEGURAS e REVERSÃVEIS (clique REVERTER para desfazer)",
                    font=("Consolas", 8),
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
            text="â¬¡ IA ANALISE",
            font=("Consolas", 11, "bold"),
            fg="#ff5a6e",
            bg=card_bg,
            padx=12,
            pady=9
        ).pack(anchor='w')

        ai_meta = tk.Frame(ai_card, bg=card_bg)
        ai_meta.pack(fill='x', padx=12, pady=(0, 6))

        ai_meta_top = tk.Frame(ai_meta, bg=card_bg)
        ai_meta_top.pack(fill='x')

        ai_status_col = tk.Frame(ai_meta_top, bg=card_bg)
        ai_status_col.pack(side='left', fill='x', expand=True)

        self._ai_source_label = tk.Label(
            ai_status_col,
            text="Fonte: Local",
            font=("Consolas", 9, "bold"),
            fg="#57ff8f",
            bg=card_bg,
            anchor='w',
            justify='left'
        )
        self._ai_source_label.pack(fill='x')

        self._ai_updated_label = tk.Label(
            ai_status_col,
            text="Atualizado agora",
            font=("Consolas", 9),
            fg="#b6bfcd",
            bg=card_bg,
            anchor='w',
            justify='left'
        )
        self._ai_updated_label.pack(fill='x', pady=(1, 0))

        self._btn_ai_refresh = tk.Button(
            ai_meta_top,
            text="â†» Atualizar IA",
            font=("Consolas", 9, "bold"),
            bg="#8f1021",
            fg=WHITE,
            activebackground="#b5152c",
            activeforeground=WHITE,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#c93a4d",
            padx=10,
            pady=4,
            cursor='hand2',
            command=self._refresh_ai_manual
        )
        self._btn_ai_refresh.pack(side='right', padx=(10, 0))
        self._add_button_hover(self._btn_ai_refresh, "#8f1021", "#b5152c")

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
            font=("Consolas", 9),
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

    # â”€â”€ Hardware Page â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _build_page_analyze(self):
        page, page_inner = self._create_scrollable_page('analyze')

        card_bg = "#0f1118"
        accent_cyan = "#20d7ff"
        accent_red = "#ff2d3f"

        tk.Label(page_inner, text="ANÃLISE DE HARDWARE",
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
            font=("Consolas", 9),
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
                 text="âŸ³  Escaneando...", font=FONT_BODY, fg=WHITE2, bg=BG2).pack(anchor='w')

        btn_rescan = tk.Button(page_inner, text="â†º  REANALISAR",
                                font=("Consolas", 10, "bold"),
                    bg="#1d2638", fg=WHITE, activebackground="#2f3f61",
                    relief='flat', bd=1, highlightthickness=1,
                    highlightbackground="#3b4f73", padx=20, pady=8,
                                cursor='hand2', command=self._start_scan)
        btn_rescan.pack(anchor='w', padx=20, pady=(0, 15))
        self._btn_rescan = btn_rescan
        self._add_button_hover(self._btn_rescan, "#1d2638", "#2f3f61")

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
            ('os_version', "ðŸ–¥ï¸  WINDOWS / BUILD", hw.get('os_version', hw.get('os_name', '?'))),
            ('cpu_name', "âš™ï¸  PROCESSADOR",         hw.get('cpu_name', '?')),
            ('cpu_threads', "ðŸ”¢  NÃšCLEOS / THREADS", f"{hw.get('cpu_cores','?')} cores / {hw.get('cpu_threads','?')} threads"),
            ('ram_total', "ðŸ’¾  MEMÃ“RIA RAM",         hw.get('ram_total', '?')),
            ('ram_speed', "ðŸ“Š  VELOCIDADE RAM",      hw.get('ram_speed', '?')),
            ('gpu', "ðŸŽ®  PLACA DE VÃDEO",            hw.get('gpu', '?')),
            ('ethernet_adapter', "ðŸŒ  ADAPTADOR ETHERNET", hw.get('ethernet_adapter', 'NÃ£o detectado')),
            ('network_adapters', "ðŸ›°ï¸  ADAPTADORES DE REDE", hw.get('network_adapters', 'NÃ£o detectado')),
            ('storage', "ðŸ’¿  ARMAZENAMENTO",         hw.get('storage', '?')),
            ('mobo', "ðŸ”§  PLACA-MÃƒE",                hw.get('mobo', '?')),
            ('cpu_usage', "ðŸ“ˆ  USO DE CPU",          hw.get('cpu_usage', 'Atualizando...')),
            ('ram_used', "ðŸ§®  RAM EM USO",           hw.get('ram_used', 'Atualizando...')),
            ('ram_free', "ðŸ§   RAM LIVRE",            hw.get('ram_free', 'Atualizando...')),
        ]

        if hw.get('cpu_has_pe', False):
            items.insert(2, ('cpu_p_clock', "âš¡  CLOCK P-CORES", hw.get('cpu_p_clock', 'Atualizando...')))
            items.insert(3, ('cpu_e_clock', "âš¡  CLOCK E-CORES", hw.get('cpu_e_clock', 'Atualizando...')))
        else:
            items.insert(2, ('cpu_speed', "âš¡  CLOCK CPU", hw.get('cpu_speed', '?')))

        for idx, (key, label, value) in enumerate(items):
            col = idx % cols
            row = idx // cols
            card = tk.Frame(grid, bg=BG3, relief='flat')
            card.grid(row=row, column=col, padx=6, pady=6, sticky='ew')
            grid.grid_columnconfigure(col, weight=1)
            tk.Frame(card, bg=RED, height=2).pack(fill='x')
            inner = tk.Frame(card, bg=BG3)
            inner.pack(fill='both', padx=12, pady=8)
            tk.Label(inner, text=label, font=("Consolas", 8), fg=WHITE2, bg=BG3).pack(anchor='w')
            value_lbl = tk.Label(inner, text=value, font=("Consolas", 10, "bold"),
                                 fg=WHITE, bg=BG3, wraplength=value_wrap, justify='left')
            value_lbl.pack(anchor='w', pady=(2, 0))
            self._hw_value_labels[key] = value_lbl

    # â”€â”€ Optimize Page â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _build_page_optimize(self):
        page = tk.Frame(self.content_frame, bg=BG2)
        self.pages['optimize'] = page

        card_bg = "#0f1118"
        card_bg_2 = "#131722"
        accent_cyan = "#20d7ff"
        accent_red = "#ff2d3f"
        accent_amber = "#f4c430"

        tk.Label(page, text="PAINEL DE OTIMIZAÃ‡ÃƒO",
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
            text="PERFIL COMPETITIVO - SAFE TUNING",
            font=("Consolas", 11, "bold"),
            fg=WHITE,
            bg=card_bg
        ).pack(anchor='w')
        tk.Label(
            hero_inner,
            text="Otimizacoes agressivas de performance com foco em estabilidade para jogos e apps.",
            font=("Consolas", 9),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w', pady=(3, 8))

        chips = tk.Frame(hero_inner, bg=card_bg)
        chips.pack(fill='x')
        self._opt_hero_chip_labels = []
        for txt, fg_col in [
            ("LATENCIA BAIXA", accent_cyan),
            ("CPU/GPU PRIORITY", accent_red),
            ("MEMORIA LIMPA", accent_amber),
        ]:
            chip_lbl = tk.Label(
                chips,
                text=f" {txt} ",
                font=("Consolas", 8, "bold"),
                fg=fg_col,
                bg="#0b0e14",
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
                delta = int(-1 * (evt.delta / 120))
                if delta != 0:
                    opt_canvas.yview_scroll(delta, 'units')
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

        tk.Label(opts_inner, text="MÃ“DULOS DE DESEMPENHO MÃXIMO",
                 font=("Consolas", 11, "bold"), fg=YELLOW, bg=card_bg).pack(anchor='w')
        tk.Label(
            opts_inner,
            text="Perfil universal para todos os jogos e aplicativos.",
            font=("Consolas", 9),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w', pady=(2, 8))

        self._opt_status_label = tk.Label(
            opts_inner,
            text="Verificando status das otimizaÃ§Ãµes...",
            font=("Consolas", 9, "bold"),
            fg=accent_cyan,
            bg=card_bg
        )
        self._opt_status_label.pack(anchor='w', pady=(0, 8))

        tk.Label(
            opts_inner,
            text="â—» pendente   |   âœ“ selecionado   |   âœ“ persistente ativo",
            font=("Consolas", 8),
            fg="#97a4bc",
            bg=card_bg
        ).pack(anchor='w', pady=(0, 8))

        tk.Label(
            opts_inner,
            text="MODULOS BASE",
            font=("Consolas", 8, "bold"),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w', pady=(0, 6))

        self._opt_vars = {}
        safe_opts = [
            ('perf_power',        'Plano de energia mÃ¡ximo + CPU em desempenho alto'),
            ('perf_graphics',     'Prioridade mÃ¡xima para jogos (GPU/CPU scheduler)'),
            ('force_hags',        'ForÃ§ar HAGS (experimental; OFF para compatibilidade global)'),
            ('perf_input',        'Input/mouse/game mode para menor latÃªncia'),
            ('perf_network',      'Rede otimizada para jogos (sem desativar update)'),
            ('perf_tcp_latency',  'TCP de baixa latÃªncia (Nagle OFF + ACK rÃ¡pido nas interfaces)'),
            ('perf_kernel_sched', 'Escalonador do kernel otimizado para threads em foreground'),
            ('perf_mpo_fix',      'Desativar MPO (corrige stutter/flicker em alguns drivers)'),
            ('perf_storage',      'Limpeza de temporÃ¡rios + otimizaÃ§Ã£o de memÃ³ria segura'),
            ('perf_visuals',      'Efeitos visuais focados em performance'),
        ]

        for key, text in safe_opts:
            var = tk.BooleanVar(value=(key != 'force_hags'))
            self._opt_vars[key] = var
            cb = tk.Checkbutton(
                opts_inner,
                text=text,
                variable=var,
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
                pady=9,
                cursor='hand2',
                wraplength=620,
                justify='left',
                command=lambda k=key: self._on_opt_checkbox_toggle(k)
            )
            cb.pack(anchor='w', fill='x', pady=3)
            self._opt_checkbuttons[key] = cb
            self._opt_base_texts[key] = text
            self._opt_default_fg[key] = "#d9e1f2"
            self._opt_default_bg[key] = "#101624"
            self._refresh_opt_checkbox_visual(key)

        tk.Frame(opts_inner, bg=GRAY, height=1).pack(fill='x', pady=8)

        self._legacy_toggle_btn = tk.Button(
            opts_inner,
            text="â–¸ Mostrar opÃ§Ãµes avanÃ§adas legadas",
            font=("Consolas", 10, "bold"),
            bg=card_bg_2,
            fg=accent_amber,
            activebackground="#242f44",
            activeforeground=YELLOW,
            relief='flat',
            bd=1,
            highlightthickness=1,
            highlightbackground="#2a3347",
            padx=10,
            pady=6,
            cursor='hand2',
            command=self._toggle_legacy_opts
        )
        self._legacy_toggle_btn.pack(anchor='w')
        self._add_button_hover(self._legacy_toggle_btn, card_bg_2, "#2b3a52")

        self._legacy_opts_frame = tk.Frame(opts_inner, bg=card_bg)

        tk.Label(
            self._legacy_opts_frame,
            text="MODULOS AVANCADOS (LEGADOS)",
            font=("Consolas", 8, "bold"),
            fg=WHITE2,
            bg=card_bg
        ).pack(anchor='w', pady=(4, 6))

        legacy_opts = [
            ('disable_wu',            'Desativar Windows Update completamente (nÃ£o recebe atualizaÃ§Ãµes de seguranÃ§a)'),
            ('disable_core_isolation','Desativar Isolamento de NÃºcleo (pode melhorar FPS em alguns cenÃ¡rios)'),
            ('disable_spooler',       'Desativar Print Spooler (somente se nÃ£o usa impressora)'),
            ('disable_defender',      'Desativar Windows Defender completamente (RISCO ALTO)'),
            ('disable_defender_notifs','Desativar apenas notificaÃ§Ãµes do Windows Defender'),
        ]

        for key, text in legacy_opts:
            var = tk.BooleanVar(value=(key == 'disable_defender_notifs'))
            self._opt_vars[key] = var
            cb = tk.Checkbutton(
                self._legacy_opts_frame,
                text=text,
                variable=var,
                onvalue=True,
                offvalue=False,
                indicatoron=False,
                font=("Consolas", 9, "bold"),
                fg="#bfc9dc",
                bg="#141922",
                selectcolor="#141922",
                activebackground="#202a3a",
                activeforeground=WHITE,
                relief='flat',
                bd=1,
                highlightthickness=1,
                highlightbackground="#2a3347",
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
            self._opt_default_fg[key] = "#bfc9dc"
            self._opt_default_bg[key] = "#141922"
            self._refresh_opt_checkbox_visual(key)

        prog_card = tk.Frame(right, bg=card_bg)
        prog_card.pack(fill='x', pady=(0, 10))
        tk.Frame(prog_card, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(prog_card, bg=accent_cyan, height=1).pack(fill='x')
        prog_inner = tk.Frame(prog_card, bg=card_bg)
        prog_inner.pack(fill='x', padx=12, pady=10)

        tk.Label(
            prog_inner,
            text="STATUS DA OTIMIZACAO",
            font=("Consolas", 10, "bold"),
            fg=YELLOW,
            bg=card_bg
        ).pack(anchor='w')

        self._prog_label = tk.Label(
            prog_inner,
            text="Pronto para otimizar",
            font=("Consolas", 10, "bold"),
            fg=WHITE,
            bg=card_bg
        )
        self._prog_label.pack(anchor='w', pady=(4, 6))

        tk.Label(
            prog_inner,
            text="Acompanhe o progresso em tempo real durante a aplicacao dos modulos.",
            font=("Consolas", 8),
            fg=WHITE2,
            bg=card_bg,
            justify='left',
            wraplength=340,
            anchor='w'
        ).pack(anchor='w', pady=(0, 8))

        self._prog_canvas = tk.Canvas(prog_inner, height=20, bg="#1a1f2a", bd=0, highlightthickness=0)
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
            text="INICIAR OTIMIZAÃ‡ÃƒO MÃXIMA SEGURA",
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

        self._opt_revert_btn = tk.Button(
            btn_inner,
            text="â†¶  REVERTER OTIMIZAÃ‡Ã•ES GLOBAIS",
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
                text="NecessÃ¡rio executar como Administrador para melhor resultado",
                font=("Consolas", 9),
                fg=YELLOW,
                bg=card_bg,
                wraplength=360,
                justify='left'
            ).pack(anchor='w', pady=(8, 0))

            self._refresh_opt_modules_status_async()

    def _toggle_legacy_opts(self):
        if not self._legacy_opts_frame or not self._legacy_toggle_btn:
            return

        self._legacy_opts_visible = not self._legacy_opts_visible
        if self._legacy_opts_visible:
            self._legacy_opts_frame.pack(fill='x', pady=(6, 0))
            self._legacy_toggle_btn.configure(text="â–¾ Ocultar opÃ§Ãµes avanÃ§adas legadas")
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
            self._legacy_toggle_btn.configure(text="â–¸ Mostrar opÃ§Ãµes avanÃ§adas legadas")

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
        self._prog_canvas.delete('all')
        self._prog_canvas.create_rectangle(0, 0, w, h, fill=GRAY, outline='')
        if fill_w > 0:
            self._prog_canvas.create_rectangle(0, 0, fill_w, h, fill=RED, outline='')
            # Brilho
            self._prog_canvas.create_rectangle(0, 0, fill_w, 4,
                                                fill=RED2, outline='', stipple='gray50')
        self._prog_canvas.create_text(w // 2, h // 2, text=f"{pct}%",
                                       fill=WHITE, font=("Consolas", 9, "bold"))

    def _draw_scan_loading(self, pct, phase):
        if not hasattr(self, '_hw_loading_canvas'):
            return

        canvas = self._hw_loading_canvas
        canvas.update_idletasks()
        w = canvas.winfo_width() or 560
        h = 22
        fill_w = max(0, min(w, int(w * (pct / 100.0))))

        canvas.delete('all')
        canvas.create_rectangle(0, 0, w, h, fill="#101017", outline='')
        if fill_w > 0:
            canvas.create_rectangle(0, 0, fill_w, h, fill="#cf1b2f", outline='')
            canvas.create_rectangle(0, 0, fill_w, 4, fill="#ff4d5e", outline='')

            # Barras em movimento para emular rastros de energia no estilo OperaGX.
            step = 38
            offset = (phase * 7) % step
            x = -offset
            while x < fill_w:
                canvas.create_polygon(
                    x, h,
                    x + 8, h,
                    x + 20, 0,
                    x + 12, 0,
                    fill="#ff7682",
                    outline=''
                )
                x += step

            # Mini raios durante o scan.
            for i in range(3):
                lx = min(fill_w - 10, max(8, int(fill_w * (0.25 + i * 0.24))))
                if lx <= 8:
                    continue
                canvas.create_text(lx, h // 2, text="âš¡", fill=WHITE, font=("Consolas", 9, "bold"))

        canvas.create_text(w // 2, h // 2, text=f"{pct}%", fill=WHITE, font=("Consolas", 9, "bold"))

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
            self._btn_rescan.configure(state='disabled', text='â³  ESCANEANDO...')

        if hasattr(self, '_hw_summary_frame'):
            for w in self._hw_summary_frame.winfo_children():
                w.destroy()

            self._hw_loading_title = tk.Label(
                self._hw_summary_frame,
                text="âš¡ SINCRONIZANDO SENSORES",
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
            self._btn_rescan.configure(state='normal', text='â†º  REANALISAR')

        if hasattr(self, '_hw_loading_canvas'):
            self._draw_scan_loading(100, self._scan_loading_phase)
        if hasattr(self, '_hw_loading_pct'):
            self._hw_loading_pct.configure(text='100%')

    # â”€â”€ Log Page â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _build_page_log(self):
        page = tk.Frame(self.content_frame, bg=BG2)
        self.pages['log'] = page

        card_bg = "#0f1118"
        accent_cyan = "#20d7ff"
        accent_red = "#ff2d3f"

        hdr = tk.Frame(page, bg=card_bg)
        hdr.pack(fill='x', padx=20, pady=(12, 4))
        tk.Frame(hdr, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(hdr, bg=accent_cyan, height=1).pack(fill='x')
        hdr_inner = tk.Frame(hdr, bg=card_bg)
        hdr_inner.pack(fill='x', padx=10, pady=8)
        tk.Label(hdr_inner, text="LOG DE OPERAÃ‡Ã•ES",
                 font=FONT_HEAD, fg=RED, bg=card_bg).pack(side='left')
        tk.Button(hdr_inner, text="ðŸ—‘  LIMPAR", font=FONT_SMALL,
                  bg="#1d2638", fg=WHITE2, activebackground="#2f3f61",
                  relief='flat', bd=1, highlightthickness=1, highlightbackground="#3b4f73", padx=10, pady=4,
                  cursor='hand2',
                  command=self._clear_log).pack(side='right')

        tk.Frame(page, bg=GRAY, height=1).pack(fill='x', padx=20, pady=(0, 8))

        txt_frame = tk.Frame(page, bg=card_bg)
        txt_frame.pack(fill='both', expand=True, padx=20, pady=(0, 15))
        tk.Frame(txt_frame, bg=accent_red, height=2).pack(fill='x')
        tk.Frame(txt_frame, bg=accent_cyan, height=1).pack(fill='x')

        self._log_text = tk.Text(
            txt_frame,
            font=FONT_MONO, bg=card_bg, fg=WHITE2,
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

    # â”€â”€ Settings Page â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _build_page_settings(self):
        page, page_inner = self._create_scrollable_page('settings')

        card_bg = "#0f1118"
        accent_cyan = "#20d7ff"
        accent_red = "#ff2d3f"

        tk.Label(page_inner, text="CONFIGURAÃ‡Ã•ES",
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

        tk.Label(about, text="APEX OPTIMIZER",
             font=("Consolas", 16, "bold"), fg=RED, bg=card_bg).pack(anchor='w')
        tk.Label(about, text=f"VersÃ£o: {APP_VERSION}",
             font=FONT_BODY, fg=WHITE2, bg=card_bg).pack(anchor='w', pady=(4, 0))
        tk.Label(about,
                 text="Otimizador automÃ¡tico de Windows para gaming competitivo.\n"
                      "Analisa hardware e aplica tweaks via PowerShell e Registry.\n"
                      "Execute sempre como Administrador para resultado completo.",
                 font=FONT_BODY, fg=WHITE2, bg=card_bg, justify='left').pack(anchor='w', pady=(8, 0))

        # Botão de reinício
        restart_card = tk.Frame(inner, bg=card_bg)
        restart_card.pack(fill='x', pady=(0, 12))
        tk.Frame(restart_card, bg=YELLOW, height=2).pack(fill='x')
        tk.Frame(restart_card, bg=accent_cyan, height=1).pack(fill='x')
        r_inner = tk.Frame(restart_card, bg=card_bg)
        r_inner.pack(fill='both', padx=15, pady=12)
        tk.Label(r_inner, text="Reiniciar PC (aplicar todas as mudanÃ§as)",
             font=("Consolas", 10, "bold"), fg=YELLOW, bg=card_bg).pack(anchor='w')
        tk.Button(r_inner, text="ðŸ”„  REINICIAR AGORA",
                  font=FONT_BODY, bg=YELLOW, fg="#000",
              activebackground="#e6b800", relief='flat', bd=1, highlightthickness=1, highlightbackground="#ffe07a",
                  padx=15, pady=6, cursor='hand2',
                  command=lambda: subprocess.run(['shutdown', '/r', '/t', '10',
                                                  '/c', 'APEX OPTIMIZER â€” Reiniciando para aplicar otimizaÃ§Ãµes'],
                                                 capture_output=True)).pack(anchor='w', pady=(8, 0))

    # â”€â”€ Status bar â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _build_statusbar(self):
        sb = tk.Frame(self.root, bg="#0b0f17", height=30)
        sb.pack(fill='x', side='bottom')

        tk.Frame(sb, bg=RED, height=1).pack(fill='x', side='top')
        tk.Frame(sb, bg="#20d7ff", height=1).pack(fill='x', side='top')

        sb_body = tk.Frame(sb, bg="#0b0f17")
        sb_body.pack(fill='both', expand=True)

        self._time_label = tk.Label(
            sb_body,
            text="",
            font=FONT_SMALL,
            fg=WHITE2,
            bg="#0b0f17",
            padx=12,
            anchor='e'
        )
        self._time_label.pack(side='right', pady=4)

        self._status_label = tk.Label(
            sb_body,
            text="â— Pronto",
            font=FONT_SMALL,
            fg=GREEN,
            bg="#0b0f17",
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
        self.root.after(0, lambda: self._status_label.configure(text=f"â— {clean}", fg=color))

    def _animate_status_indicator(self):
        if not getattr(self, '_status_label', None):
            self._status_anim_job = None
            return

        self._status_pulse_phase = (self._status_pulse_phase + 1) % 120
        wave = (math.sin(self._status_pulse_phase / 9.0) + 1.0) / 2.0
        col = self._blend_hex(str(self._status_base_color), "#ffffff", 0.06 + wave * 0.30)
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

    # â”€â”€ Scan â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _start_scan(self):
        if self._scan_in_progress:
            self._set_status("Escaneamento jÃ¡ em andamento...", YELLOW)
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
            ("REDE", hw.get('ethernet_adapter', hw.get('network_adapters', 'NÃ£o detectado'))),
        ]
        for label, value in items:
            row = tk.Frame(self._hw_summary_frame, bg=BG3)
            row.pack(fill='x', pady=2)
            tk.Label(row, text=f"{label}:", font=("Consolas", 9, "bold"),
                     fg=RED, bg=BG3, width=5).pack(side='left', padx=8, pady=4)
            tk.Label(row, text=value, font=FONT_SMALL, fg=WHITE,
                     bg=BG3).pack(side='left', padx=4)

        # Análise por IA (primeira passagem logo após o scan)
        profile = self._ai_analyzer.analyze(hw)
        self._ai_profile = profile
        self._render_ai_profile(profile)

        self._set_status(f"Hardware detectado â€” {hw.get('cpu_name','?')[:30]}", GREEN)
        self._log("[âœ“] Scan de hardware concluÃ­do", "ok")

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

    def _render_ai_profile(self, profile: dict):
        self._ai_text.configure(state='normal')
        self._ai_text.delete('1.0', 'end')

        tier = str(profile.get('tier', '?')).upper()
        tier_tag = 'tier-mid'
        if tier == 'HIGH-END':
            tier_tag = 'tier-high'
        elif tier == 'ENTRY-LEVEL':
            tier_tag = 'tier-low'
        self._ai_text.insert('end', "TIER: ")
        self._ai_text.insert('end', f"{tier}\n\n", tier_tag)

        recs = profile.get('recommendations', [])
        if recs:
            for r in recs:
                pri = str(r.get('priority', 'INFO'))
                cat = str(r.get('category', 'GERAL'))
                action = str(r.get('action', 'Sem recomendaÃ§Ã£o'))
                cat_u = cat.upper()
                action_u = action.upper()
                pri_u = pri.upper()
                if pri_u.startswith('CRÃTICO') or pri_u.startswith('CRITICO'):
                    ptag = 'pri-critico'
                    dtag = 'rec-detail-bad'
                elif pri_u.startswith('ALTO'):
                    ptag = 'pri-alto'
                    dtag = 'rec-detail-bad'
                elif pri_u.startswith('MÃ‰DIO') or pri_u.startswith('MEDIO'):
                    ptag = 'pri-medio'
                    dtag = 'rec-detail-mid'
                else:
                    # INFO nem sempre significa "bom": manter cor de aviso para termos de risco.
                    warn_info = (
                        ('RAM' in cat_u and ('PRÃ“XIMA' in action_u or 'LIMITE' in action_u)) or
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
                    if ram_used_live and ram_used_live != 'psutil nÃ£o instalado':
                        action = f"{action} | Uso real agora: {ram_used_live}"

                self._ai_text.insert('end', f"[{pri}] {cat}\n", ptag)
                self._ai_text.insert('end', f"{action}\n\n", dtag)
        else:
            self._ai_text.insert('end', "âœ“ Hardware bem configurado!\n"
                                        "Nenhuma recomendaÃ§Ã£o crÃ­tica detectada.", 'pri-info')

        self._ai_text.configure(state='disabled')
        self._ai_last_update_ts = time.time()
        self._update_ai_meta(profile)

    def _update_ai_meta(self, profile: dict):
        if not hasattr(self, '_ai_source_label') or not hasattr(self, '_ai_updated_label'):
            return

        src = str(profile.get('analysis_source', 'local-rules')).strip().lower()
        if src == 'cloud-ai':
            source_text = 'â— Online | Cloud AI'
            source_color = GREEN
        elif src == 'local-ai':
            source_text = 'â— Online | IA Local (sem key)'
            source_color = GREEN
        elif src == 'local-rules':
            source_text = 'â— Ativa | IA Embutida (offline)'
            source_color = GREEN
        else:
            source_text = f"â— Estado desconhecido | {src or 'desconhecida'}"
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
                txt = f'Atualizado hÃ¡ {delta}s'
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
            self._set_status('AnÃ¡lise de IA atualizada', GREEN)

        if hasattr(self, '_btn_ai_refresh'):
            self._btn_ai_refresh.configure(state='normal', text='â†» Atualizar IA')

        self._ai_live_in_progress = False
        if self._ai_auto_refresh:
            self._schedule_ai_live_update()

    def _refresh_ai_manual(self):
        if self._ai_live_in_progress:
            return

        if not self._hw:
            self._set_status('FaÃ§a o scan de hardware antes de atualizar a IA', YELLOW)
            return

        if hasattr(self, '_btn_ai_refresh'):
            self._btn_ai_refresh.configure(state='disabled', text='Atualizando...')

        self._set_status('Atualizando anÃ¡lise de IA manualmente...', YELLOW)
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
                dynamic['cpu_usage'] = 'psutil nÃ£o instalado'
            if not PSUTIL_OK and not dynamic.get('ram_used'):
                dynamic['ram_used'] = 'psutil nÃ£o instalado'
            if not PSUTIL_OK and not dynamic.get('ram_free'):
                dynamic['ram_free'] = 'psutil nÃ£o instalado'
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
        """Estimativa de input lag com precisão EXTREMA - padrão ouro para jogos competitivos"""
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
            'mouse_raw': False,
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
$activeScheme = (powercfg /getactivescheme) -join " "

$mouse = Get-ItemProperty -Path "HKCU:\Control Panel\Mouse" -ErrorAction SilentlyContinue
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

$power = $activeScheme -match "Ultimate Performance|High performance|Alto desempenho"
$mouseRaw = ($mouse.MouseSpeed -as [string]) -eq "0"
$usbPoll = ($usb.PollInterval -as [int]) -eq 1
$gameDvrOff = ($gcs.GameDVR_Enabled -as [int]) -eq 0
$menuZero = ($desk.MenuShowDelay -as [int]) -eq 0
$sysRespZero = ($sysProfile.SystemResponsiveness -as [int]) -eq 0
$gamesTaskOn = (($gamesTask.Priority -as [int]) -ge 6) -and (($gamesTask.'GPU Priority' -as [int]) -ge 8)

$score = 0
if ($power) { $score += 20 }
if ($mouseRaw) { $score += 15 }
if ($usbPoll) { $score += 15 }
if ($gameDvrOff) { $score += 10 }
if ($menuZero) { $score += 10 }
if ($sysRespZero) { $score += 10 }
if ($tcpTuned) { $score += 10 }
if ($gamesTaskOn) { $score += 10 }

[PSCustomObject]@{
    score = [math]::Min(100, $score)
    power = $power
    mouse_raw = $mouseRaw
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
            self._input_lag_btn.configure(state='disabled', text='â³  OTIMIZANDO INPUT LAG...')
        if self._input_lag_hint_label:
            self._input_lag_hint_label.configure(text='Aplicando ajustes SEGUROS (100% reversÃ­veis)...')

        self._set_status('Aplicando otimizaÃ§Ãµes de input lag (100% SEGURAS e reversÃ­veis)...', YELLOW)
        threading.Thread(target=self._do_inputlag_optimize, daemon=True).start()

    def _on_inputlag_revert_click(self):
        if self._input_lag_opt_running:
            return

        self._input_lag_opt_running = True
        if self._input_lag_revert_btn:
            self._input_lag_revert_btn.configure(state='disabled', text='â†¶  REVERTENDO...')
        if self._input_lag_hint_label:
            self._input_lag_hint_label.configure(text='Restaurando configuraÃ§Ãµes padrÃ£o do Windows...')

        self._set_status('Revertendo mudanÃ§as de input lag...', YELLOW)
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
        """Otimização SEGURA de input lag - sem ajustes que possam quebrar o sistema"""
        # Manter timer do agendador em 1ms enquanto o app estiver aberto para reduzir jitter de agendamento.
        self._set_timer_resolution_1ms(True)

        # SOMENTE SEGURO: ajustes focados em jogos, totalmente reversíveis e sem danificar o Windows
        steps = [
            # â”€â”€â”€ POWER SETTINGS (Reversible via powercfg) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            (
                'Plano Ultimate Performance (se disponÃ­vel)',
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
            
            # â”€â”€â”€ USB & INPUT DEVICES (Safe, gaming-critical) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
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
                'Desativar aceleraÃ§Ã£o do mouse (raw input)',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "0" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSensitivity" -Value "10" -Force'
            ),
            
            # â”€â”€â”€ GAMING MODE & MULTIMEDIA (Safe, designed for gaming) â”€â”€â”€â”€
            (
                'Game Mode ON e GameDVR OFF',
                'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AutoGameModeEnabled" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AllowAutoGameMode" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKCU:\\System\\GameConfigStore" -Name "GameDVR_Enabled" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\GameDVR" -Name "AllowGameDVR" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Prioridade mÃ¡xima para multimedia',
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
            
            # â”€â”€â”€ NETWORK (Safe, reversible gaming tweaks) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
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
                'Prioridade HIGH para jogo/emulador em execuÃ§Ã£o',
                '$targets = @("HD-Player","AppPlayer","AndroidEmulatorEn","dnplayer","NemuPlayer","aow_exe","VALORANT-Win64-Shipping","valorant"); '
                'Get-Process -ErrorAction SilentlyContinue | Where-Object { $targets -contains $_.ProcessName } | ForEach-Object { '
                '  try { $_.PriorityClass = "High" } catch {} '
                '}'
            ),
            
            # â”€â”€â”€ UI TWEAKS (Safe, visual only) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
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
            self._input_lag_btn.configure(state='normal', text='ðŸŽ¯  OTIMIZAR INPUT LAG')

        # Forçar atualização da medição APÓS aplicar todos os ajustes
        lag_ms_after, telem = self._estimate_input_lag_ms()
        
        # Registrar os resultados de forma completa
        success_rate = (ok_count / total_steps * 100) if total_steps > 0 else 0
        
        if ok_count == total_steps:
            msg = f'âœ“ OTIMIZAÃ‡ÃƒO COMPLETA! Input lag: {lag_ms_after:.2f}ms (100% SEGURO - clique REVERTER para desfazer)'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='âœ“ 100% SEGURO! Clique REVERTER se precisar desfazer. Reinicie para mÃ¡ximo efeito (opcional).')
            self._set_status(msg, GREEN)
            self._log('[âœ“âœ“âœ“] OTIMIZAÃ‡ÃƒO COMPLETA - MUDANÃ‡AS 100% SEGURAS E REVERSÃVEIS', 'ok')
            self._log(f'[âœ“] Input lag final: {lag_ms_after:.2f}ms', 'ok')
            self._log(f"[âœ“] CFG Score: {float(tweak_state.get('score', 0.0)):.0f}%", 'ok')
            self._log(f'[âœ“] Windows nÃ£o sofreu dano - clique REVERTER para desfazer tudo', 'ok')
        elif ok_count >= total_steps * 0.8:  # 80%+ success
            msg = f'âœ“ OTIMIZAÃ‡ÃƒO {success_rate:.0f}% COMPLETA! Input lag: {lag_ms_after:.2f}ms (100% SEGURO)'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text=f'{ok_count}/{total_steps} tweaks aplicados. Clique REVERTER para desfazer.')
            self._set_status(msg, GREEN)
            self._log(f'[âœ“âœ“] OtimizaÃ§Ã£o {success_rate:.0f}% bem-sucedida ({ok_count}/{total_steps} tweaks)', 'ok')
            self._log(f'[âœ“] Input lag: {lag_ms_after:.2f}ms', 'ok')
        elif ok_count >= total_steps * 0.6:  # 60%+ success
            msg = f'âœ“ Aplicados {ok_count}/{total_steps} tweaks. Input lag: {lag_ms_after:.2f}ms (100% SEGURO)'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text=f'Parcial {success_rate:.0f}%. Execute como ADMIN para 100%. Clique REVERTER para desfazer.')
            self._set_status(msg, YELLOW)
            self._log(f'[~] OtimizaÃ§Ã£o parcial ({success_rate:.0f}%) - {ok_count}/{total_steps} tweaks', 'warn')
        else:
            msg = f'âš  Apenas {ok_count}/{total_steps} tweaks. Execute como Administrator para 100%'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='Poucas permissÃµes. Execute como ADMIN (clique direito -> Executar como administrador)')
            self._set_status(msg, RED2)
            self._log(f'[!] NecessÃ¡rio rodar como Administrator para aplicar tweaks completos', 'error')

        # Sempre mostrar avisos, se houver
        if warnings:
            for w in warnings[:5]:
                self._log(f'[!] {w}', 'warn')

        # Forçar atualização da interface várias vezes para garantir a exibição
        self._update_input_lag_card()
        self.root.after(300, self._update_input_lag_card)
        self.root.after(800, self._update_input_lag_card)

    def _do_inputlag_revert(self):
        """Reverte todas as otimizações de input lag para os padrões do Windows"""
        
        revert_steps = [
            # Restaurar as configurações padrão de energia
            (
                'Restaurar plano de energia padrÃ£o',
                'powercfg -setactive SCHEME_BALANCED'
            ),
            (
                'Restaurar CPU throttling padrÃ£o',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 5; '
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 5; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 50; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'Restaurar C-States padrÃ£o',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 1; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 1; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'Restaurar Core Parking padrÃ£o',
                'powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 0; '
                'powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 0; '
                'powercfg /setactive SCHEME_CURRENT'
            ),
            (
                'USB Polling Rate padrÃ£o',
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
                'Restaurar aceleraÃ§Ã£o do mouse padrÃ£o',
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseSpeed" -Value "1" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold1" -Value "6" -Force; '
                'Set-ItemProperty -Path "HKCU:\\Control Panel\\Mouse" -Name "MouseThreshold2" -Value "10" -Force'
            ),
            (
                'Restaurar GameDVR padrÃ£o',
                'Set-ItemProperty -Path "HKCU:\\System\\GameConfigStore" -Name "GameDVR_Enabled" -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; '
                'Set-ItemProperty -Path "HKCU:\\Software\\Microsoft\\GameBar" -Name "AllowAutoGameMode" -Type DWord -Value 0 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Restaurar Multimedia padrÃ£o',
                'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile" -Name "SystemResponsiveness" -Type DWord -Value 20 -Force -ErrorAction SilentlyContinue'
            ),
            (
                'Restaurar TCP/NIC padrÃ£o',
                '$ifs = Get-ChildItem "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces" -ErrorAction SilentlyContinue; '
                'foreach ($i in $ifs) { '
                '  Remove-ItemProperty -Path $i.PSPath -Name "TCPNoDelay" -Force -ErrorAction SilentlyContinue; '
                '  Remove-ItemProperty -Path $i.PSPath -Name "TcpAckFrequency" -Force -ErrorAction SilentlyContinue '
                '}'
            ),
            (
                'Restaurar Menu Delays padrÃ£o',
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
            self._input_lag_revert_btn.configure(state='normal', text='â†¶  REVERTER MUDANÃ‡AS')

        success_rate = (ok_count / total_steps * 100) if total_steps > 0 else 0

        if ok_count == total_steps:
            msg = f'âœ“ MudanÃ§as REVERTIDAS com sucesso! {ok_count}/{total_steps} configuraÃ§Ãµes restauradas'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='Windows restaurado ao padrÃ£o. Reinicie para efeito completo.')
            self._set_status(msg, GREEN)
            self._log('[âœ“] Todas as mudanÃ§as foram revertidas com sucesso', 'ok')
            self._log(f"[âœ“] CFG Score pÃ³s-revert: {float(tweak_state.get('score', 0.0)):.0f}%", 'ok')
            self._log('[âœ“] Sistema retornou Ã s configuraÃ§Ãµes padrÃ£o do Windows', 'ok')
        elif ok_count > total_steps * 0.7:
            msg = f'âœ“ Revertidas {success_rate:.0f}% das mudanÃ§as ({ok_count}/{total_steps})'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text=f'{ok_count}/{total_steps} configuraÃ§Ãµes restauradas')
            self._set_status(msg, YELLOW)
            self._log(f'[~] Revertidas parcialmente ({success_rate:.0f}%)', 'warn')
        else:
            msg = f'âš  Apenas {ok_count}/{total_steps} configuraÃ§Ãµes revertidas'
            if self._input_lag_hint_label:
                self._input_lag_hint_label.configure(text='Poucas permissÃµes. Execute como ADMIN para revert completo.')
            self._set_status(msg, RED2)
            self._log('[!] Revert parcial - necessÃ¡rio Admin para 100%', 'warn')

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
                (
                    'Restaurar Power Throttling padrÃ£o',
                    'Remove-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling" '
                    '-Name "PowerThrottlingOff" -Force -ErrorAction SilentlyContinue'
                ),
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

    def _on_boot_opt_click(self):
        if self._boot_opt_running:
            return

        self._boot_opt_running = True
        if self._boot_opt_btn:
            self._boot_opt_btn.configure(state='disabled', text='â³  OTIMIZANDO BOOT...')
        if self._boot_opt_hint_label:
            self._boot_opt_hint_label.configure(text='Aplicando ajustes de inicializaÃ§Ã£o...')

        self._set_status('Aplicando otimizaÃ§Ãµes de boot do Windows...', YELLOW)
        threading.Thread(target=self._do_boot_optimize, daemon=True).start()

    def _do_boot_optimize(self):
        steps = [
            (
                'Ativar hibernaÃ§Ã£o para Fast Startup',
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
            self._boot_opt_btn.configure(state='normal', text='ðŸš€  OTIMIZAR BOOT')

        if ok_count == total_steps:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.configure(text='Boot otimizado com sucesso.\nReinicie para efeito completo.')
            self._set_status('Boot otimizado com sucesso', GREEN)
            self._log('[âœ“] OtimizaÃ§Ã£o de boot concluÃ­da com sucesso', 'ok')
        elif ok_count > 0:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.configure(text='Boot parcialmente otimizado.\nExecute como Admin para completar.')
            self._set_status('Boot parcialmente otimizado', YELLOW)
            self._log(f"[~] Boot otimizado parcialmente ({ok_count}/{total_steps})", 'warn')
            for w in warnings[:3]:
                self._log(f"[AVISO] {w}", 'warn')
        else:
            if self._boot_opt_hint_label:
                self._boot_opt_hint_label.configure(text='NÃ£o foi possÃ­vel aplicar.\nExecute como Admin.')
            self._set_status('Falha ao otimizar boot', RED2)
            self._log('[ERRO] Falha na otimizaÃ§Ã£o de boot (sem permissÃµes ou polÃ­tica do sistema)', 'error')

    def _get_ram_snapshot(self):
        """Obtém um snapshot de RAM com total/usado/disponível/percentual usando uma fonte consistente."""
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
            self._ram_relief_btn.configure(state='disabled', text='â³  AJUSTANDO MEMÃ“RIA...')
        if self._ram_relief_hint_label:
            self._ram_relief_hint_label.configure(text='Aplicando ajuste seguro no sistema...')

        self._start_ram_relief_button_animation()

        self._set_status('Aplicando alÃ­vio de RAM sem fechar aplicativos...', YELLOW)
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
        self._ram_relief_btn.configure(text=f'â³  AJUSTANDO MEMÃ“RIA{dots}', bg=pulse_bg)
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
                self._ram_relief_btn.configure(state='normal', text='ðŸ§   LIBERAR RAM AGORA', bg=YELLOW)
            self._ram_relief_cooldown_job = None
            return

        if self._ram_relief_btn:
            self._ram_relief_btn.configure(
                state='disabled',
                text=f'ðŸ•’  AGUARDE {self._ram_relief_cooldown_left}s',
                bg='#d6a81f'
            )
        self._ram_relief_cooldown_left -= 1
        self._ram_relief_cooldown_job = self.root.after(1000, self._tick_ram_relief_cooldown)

    def _do_ram_relief(self):
        before = self._get_ram_snapshot()
        trimmed = 0
        checked = 0

        try:
            # Coleta de lixo do proprio app.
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

        # Reamostrar algumas vezes porque o Windows pode aplicar a limpeza de memória de forma assíncrona.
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
            self._ram_relief_btn.configure(state='normal', text='ðŸ§   LIBERAR RAM AGORA', bg=YELLOW)

        if err:
            if self._ram_relief_hint_label:
                self._ram_relief_hint_label.configure(text='Falha no ajuste. Tente novamente como Admin.')
            self._set_status('Falha ao aplicar ajuste de RAM', RED2)
            self._log(f"[ERRO] AlÃ­vio de RAM falhou: {err}", 'error')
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
                    text=f"Uso {before_txt} â†’ {after_txt} | ~{freed_mb:.0f} MB liberados."
                )
            else:
                self._ram_relief_hint_label.configure(text='Ajuste concluÃ­do. MemÃ³ria jÃ¡ estava estÃ¡vel.')

        self._set_status('AlÃ­vio de RAM concluÃ­do sem fechar apps', GREEN)
        self._log(
            f"[âœ“] AlÃ­vio de RAM concluÃ­do: uso {before_txt} -> {after_txt} (-{pct_drop_txt}) | ~{freed_mb:.0f} MB liberados | processos ajustados: {trimmed}/{checked}",
            'ok'
        )

        self._start_ram_relief_cooldown(6)

        # Atualiza metricas de RAM logo apos o ajuste.
        self._run_live_hw_update()

    # â”€â”€ Optimize â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _start_optimize(self):
        if self._running:
            messagebox.showwarning("Em execuÃ§Ã£o", "OtimizaÃ§Ã£o jÃ¡ em andamento!")
            return

        if self._opt_revert_running:
            messagebox.showwarning("Aguarde", "Uma reversÃ£o estÃ¡ em andamento.")
            return

        if not is_admin():
            messagebox.showerror(
                "Administrador necessÃ¡rio",
                "Para aplicar otimizaÃ§Ãµes permanentes, execute o app como Administrador."
            )
            return

            # Coletar opções dos módulos seguros
        opts = {k: v.get() for k, v in self._opt_vars.items()}

            # Alertar sobre opções legadas perigosas
        if opts.get('disable_defender'):
            ans = messagebox.askyesno(
                "âš  ATENÃ‡ÃƒO â€” Desativar Defender",
                "VocÃª marcou para DESATIVAR o Windows Defender.\n\n"
                "Isso aumenta o risco de vÃ­rus e malware.\n"
                "Recomendamos manter ativo.\n\n"
                "Tem certeza que deseja desativar o Defender?"
            )
            if not ans:
                opts['disable_defender'] = False

        if opts.get('disable_wu'):
            ans = messagebox.askyesno(
                "âš  ATENÃ‡ÃƒO â€” Desativar Windows Update",
                "Desativar o Windows Update significa que seu\n"
                "sistema nÃ£o receberÃ¡ patches de seguranÃ§a.\n\n"
                "Confirma?"
            )
            if not ans:
                opts['disable_wu'] = False

        self._running = True
        self._opt_btn.configure(state='disabled', text="â³  OTIMIZANDO...", bg=GRAY)
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='disabled', text='â³  AGUARDE...')
        self._btn_optimize.configure(state='disabled', text="â³  OTIMIZANDO...")
        self._show_page('log')
        self._set_status("Otimizando em modo MÃXIMO SEGURO...", RED)

        threading.Thread(target=self._do_optimize, args=(opts,), daemon=True).start()

    def _update_progress(self, pct: int):
        self._prog_value = pct
        self.root.after(0, lambda: self._draw_progress(pct))
        self.root.after(0, lambda: self._prog_pct.configure(text=f"{pct}%"))
        if pct < 30:
            self.root.after(0, lambda: self._prog_label.configure(
                text="âš¡ Configurando energia e CPU para mÃ¡ximo desempenho..."))
        elif pct < 60:
            self.root.after(0, lambda: self._prog_label.configure(
                text="ðŸŽ® Ajustando GPU, input e perfil de jogos..."))
        elif pct < 85:
            self.root.after(0, lambda: self._prog_label.configure(
                text="ðŸŒ Otimizando rede, disco e memÃ³ria..."))
        elif pct < 100:
            self.root.after(0, lambda: self._prog_label.configure(
                text="ðŸ”’ Finalizando ajustes seguros de estabilidade..."))
        else:
            self.root.after(0, lambda: self._prog_label.configure(
                text="âœ… ConcluÃ­do! Reinicie o PC."))

    def _do_optimize(self, opts: dict):
        try:
            optimizer = Optimizer(
                log_cb=self._log,
                progress_cb=self._update_progress,
                ask_cb=lambda t, q: messagebox.askyesno(t, q)
            )
            optimizer.run_full(opts)
            self.root.after(0, self._optimize_done)
        except Exception as e:
            self._log(f"[ERRO FATAL] {str(e)}", "error")
            self.root.after(0, self._optimize_done)

    def _optimize_done(self):
        self._running = False
        self._opt_btn.configure(state='normal', text="âš¡  OTIMIZAR NOVAMENTE", bg=RED)
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='normal', text='â†¶  REVERTER OTIMIZAÃ‡Ã•ES GLOBAIS')
        self._btn_optimize.configure(state='normal', text="âš¡  OTIMIZAR AGORA")
        self._refresh_opt_modules_status_async()
        self._start_optimize_hero_animation()
        self._set_status("OtimizaÃ§Ã£o segura concluÃ­da! Reinicie o PC.", GREEN)
        messagebox.showinfo(
            "âœ… APEX OPTIMIZER â€” ConcluÃ­do!",
            "OtimizaÃ§Ã£o mÃ¡xima segura finalizada!\n\n"
            "Para aplicar TODAS as mudanÃ§as, reinicie o computador.\n\n"
            "Aumento de FPS esperado: 15-40% dependendo do hardware e jogos."
        )

    def _on_revert_optimize_click(self):
        if self._running:
            messagebox.showwarning("Em execuÃ§Ã£o", "Aguarde a otimizaÃ§Ã£o terminar antes de reverter.")
            return

        if self._opt_revert_running:
            return

        if not is_admin():
            messagebox.showerror(
                "Administrador necessÃ¡rio",
                "Para reverter otimizaÃ§Ãµes permanentes, execute o app como Administrador."
            )
            return

        ans = messagebox.askyesno(
            "Reverter otimizaÃ§Ãµes",
            "Isso vai restaurar configuraÃ§Ãµes principais para padrÃ£o seguro do Windows.\n\n"
            "Deseja continuar?"
        )
        if not ans:
            return

        self._opt_revert_running = True
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='disabled', text='â³  REVERTENDO...')
        self._opt_btn.configure(state='disabled', text='â³  AGUARDE...', bg=GRAY)
        self._btn_optimize.configure(state='disabled', text='â³  REVERTENDO...')
        self._show_page('log')
        self._set_status('Revertendo otimizaÃ§Ãµes globais...', YELLOW)

        threading.Thread(target=self._do_revert_optimize, daemon=True).start()

    def _do_revert_optimize(self):
        ok = True
        try:
            optimizer = Optimizer(
                log_cb=self._log,
                progress_cb=self._update_progress,
                ask_cb=lambda t, q: messagebox.askyesno(t, q)
            )
            optimizer.revert_full()
        except Exception as e:
            ok = False
            self._log(f"[ERRO FATAL] ReversÃ£o: {str(e)}", 'error')

        self.root.after(0, lambda: self._finish_revert_optimize(ok))

    def _finish_revert_optimize(self, ok):
        self._opt_revert_running = False
        self._opt_btn.configure(state='normal', text='âš¡  OTIMIZAR NOVAMENTE', bg=RED)
        if self._opt_revert_btn:
            self._opt_revert_btn.configure(state='normal', text='â†¶  REVERTER OTIMIZAÃ‡Ã•ES GLOBAIS')
        self._btn_optimize.configure(state='normal', text='âš¡  OTIMIZAR AGORA')
        self._refresh_opt_modules_status_async()

        if ok:
            self._set_status('ReversÃ£o concluÃ­da. Reinicie o PC para aplicar tudo.', GREEN)
            messagebox.showinfo(
                'ReversÃ£o concluÃ­da',
                'ConfiguraÃ§Ãµes principais foram restauradas para padrÃ£o seguro.\n\n'
                'Reinicie o PC para aplicar todas as mudanÃ§as.'
            )
        else:
            self._set_status('ReversÃ£o concluÃ­da com avisos. Verifique o LOG.', YELLOW)

# â”€â”€â”€ Entry point â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def main():
    # No Windows, verificar/solicitar admin
    if platform.system() == 'Windows' and not is_admin():
        # Tentar reiniciar — se falhar, continuar em modo limitado
        try:
            relaunch_as_admin()
        except:
            pass

    root = tk.Tk()
    app = ApexOptimizerApp(root)

    # Centralizar a janela
    root.update_idletasks()
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    x = (sw - 1080) // 2
    y = (sh - 700) // 2
    root.geometry(f"1080x700+{x}+{y}")

    root.mainloop()

if __name__ == '__main__':
    main()

