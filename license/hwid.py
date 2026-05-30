"""Hardware fingerprint generation for AppEx Optimizer (Windows only)."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from typing import Dict

try:
    import winreg
except Exception:  # pragma: no cover - non-Windows fallback
    winreg = None


def _clean(value: str) -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s+", "", text)
    return text.upper()


def _hidden_run(command: list[str], timeout: int = 5) -> str:
    kwargs = {
        "capture_output": True,
        "text": True,
        "timeout": timeout,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "nt":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        kwargs["startupinfo"] = startupinfo
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        result = subprocess.run(command, **kwargs)
        output = (result.stdout or "").strip()
        if output:
            return output
        return (result.stderr or "").strip()
    except Exception:
        return ""


def _first_non_empty(lines: str) -> str:
    for line in (lines or "").splitlines():
        candidate = line.strip()
        if candidate and "UUID" not in candidate.upper() and "PROCESSORID" not in candidate.upper():
            return candidate
    return ""


def get_machine_guid() -> str:
    if winreg is None:
        return ""
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography")
        try:
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
            return _clean(value)
        finally:
            winreg.CloseKey(key)
    except Exception:
        return ""


def get_motherboard_uuid() -> str:
    out = _hidden_run(["wmic", "csproduct", "get", "UUID"])
    val = _first_non_empty(out)
    if val:
        return _clean(val)

    ps = "(Get-CimInstance -ClassName Win32_ComputerSystemProduct).UUID"
    out = _hidden_run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps])
    return _clean(_first_non_empty(out))


def get_processor_id() -> str:
    out = _hidden_run(["wmic", "cpu", "get", "ProcessorId"])
    val = _first_non_empty(out)
    if val:
        return _clean(val)

    ps = "(Get-CimInstance -ClassName Win32_Processor | Select-Object -First 1 -ExpandProperty ProcessorId)"
    out = _hidden_run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps])
    return _clean(_first_non_empty(out))


def get_computer_name() -> str:
    name = os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or ""
    return _clean(name)


def get_hardware_fields() -> Dict[str, str]:
    return {
        "machine_guid": get_machine_guid(),
        "motherboard_uuid": get_motherboard_uuid(),
        "computer_name": get_computer_name(),
        "processor_id": get_processor_id(),
    }


def generate_hwid() -> str:
    fields = get_hardware_fields()
    seed = "|".join(
        [
            fields.get("machine_guid") or "NO_GUID",
            fields.get("motherboard_uuid") or "NO_BOARD_UUID",
            fields.get("computer_name") or "NO_HOST",
            fields.get("processor_id") or "NO_CPU_ID",
        ]
    )
    return hashlib.sha256(seed.encode("utf-8", errors="ignore")).hexdigest().upper()
