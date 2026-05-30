"""Runtime integrity verification for license-critical modules.

This module expects a generated module `license._integrity` containing
EXPECTED = { 'crypto.py': 'HEX', ... }
which is produced by `build_compute_integrity.py` during the build pipeline.
"""
from __future__ import annotations

import hashlib
import importlib
import os
import sys


def _sha256_text(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(8192)
            if not b:
                break
            h.update(b)
    return h.hexdigest().upper()


def verify_or_exit():
    """Verify integrity and return (ok, reason).

    Do NOT unconditionally exit here — the caller decides whether to
    abort the process. This makes local development and builds resilient
    when `license._integrity` is not present.
    """
    try:
        integr = importlib.import_module("license._integrity")
    except Exception:
        return False, "integrity_descriptor_missing"

    expected = getattr(integr, "EXPECTED", None)
    if not isinstance(expected, dict):
        return False, "integrity_descriptor_invalid"

    root = os.path.dirname(os.path.abspath(__file__))
    for fname, hexval in expected.items():
        path = os.path.join(root, fname)
        if not os.path.isfile(path):
            return False, f"integrity_missing:{fname}"
        actual = _sha256_text(path)
        if actual != hexval:
            return False, f"integrity_mismatch:{fname}"

    return True, None
