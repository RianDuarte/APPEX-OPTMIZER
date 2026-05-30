"""Basic anti-reversing / anti-analysis helpers.

These are intentionally conservative and can be bypassed during development
by setting environment variable `APPEX_PROTECT_DISABLE=1`.
"""
from __future__ import annotations

import os
import sys
import subprocess
import ctypes
from typing import Tuple


def _env_disabled() -> bool:
    return os.environ.get("APPEX_PROTECT_DISABLE", "0") == "1"


def is_debugger_present() -> bool:
    try:
        # Python-level tracer
        if sys.gettrace():
            return True
    except Exception:
        pass

    try:
        # Native debugger on Windows
        kernel32 = ctypes.windll.kernel32
        return bool(kernel32.IsDebuggerPresent())
    except Exception:
        return False


def _wmic_query(query: str) -> str:
    try:
        r = subprocess.run(["wmic", *query.split()], capture_output=True, text=True, timeout=3)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def is_running_in_vm() -> bool:
    # Check common SMBIOS strings
    try:
        out = _wmic_query("computersystem get model,manufacturer")
        text = out.upper()
        markers = [
            "VIRTUAL", "VBOX", "VIRTUALBOX", "VMWARE", "HYPER-V", "MICROSOFT", "KVM", "QEMU",
        ]
        for m in markers:
            if m in text:
                return True
    except Exception:
        pass
    return False


def is_analysis_environment() -> bool:
    # Simple heuristics: CI env vars, suspicious usernames
    try:
        if os.environ.get("CI"):
            return True
        user = (os.environ.get("USERNAME") or os.environ.get("USER") or "").lower()
        if user in ("vagrant", "ci", "travis", "runner"):
            return True
    except Exception:
        pass
    return False


def enforce_checks(strict: bool = False) -> Tuple[bool, str]:
    """Run checks and optionally block execution.

    Returns (ok, reason). If strict is True and a check fails, exits process.
    """
    if _env_disabled():
        return True, "protection_disabled"

    if is_debugger_present():
        msg = "debugger_detected"
        if strict:
            sys.exit(msg)
        return False, msg

    if is_running_in_vm():
        msg = "vm_detected"
        if strict:
            sys.exit(msg)
        return False, msg

    if is_analysis_environment():
        msg = "analysis_env_detected"
        if strict:
            sys.exit(msg)
        return False, msg

    return True, "ok"
