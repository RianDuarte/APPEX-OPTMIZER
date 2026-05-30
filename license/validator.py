"""License validation and activation entrypoints."""

from __future__ import annotations

import os
import secrets
import hmac
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Tuple

from .crypto import (
    generate_license_for_hwid,
    normalize_license_input,
    payload_signature,
    secure_equals_license,
)
from .hwid import generate_hwid
from .storage import read_encrypted_payload, write_encrypted_payload
from .integrity import verify_or_exit

_RUNTIME_RECHECK_SECONDS = 120
_last_ok_ts: float = 0.0


@dataclass
class ValidationResult:
    is_valid: bool
    reason: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _build_payload(license_key: str, hwid: str) -> dict:
    payload = {
        "license": normalize_license_input(license_key),
        "hwid": hwid,
        "nonce": secrets.token_hex(16).upper(),
        "activated_at": _now_iso(),
        "app": "Appex Optimizer",
        "schema": "v1",
    }
    payload["sig"] = payload_signature(payload)
    return payload


def _validate_payload_shape(payload: dict) -> ValidationResult:
    required = {"license", "hwid", "nonce", "activated_at", "app", "schema", "sig"}
    if not isinstance(payload, dict):
        return ValidationResult(False, "payload_invalido")
    if not required.issubset(set(payload.keys())):
        return ValidationResult(False, "payload_incompleto")

    sig = payload.get("sig", "")
    cloned = dict(payload)
    cloned.pop("sig", None)
    expected_sig = payload_signature(cloned)
    if not hmac.compare_digest(str(sig), str(expected_sig)):
        return ValidationResult(False, "assinatura_local_invalida")

    return ValidationResult(True, "ok")


def validate_current_license() -> ValidationResult:
    # Verify integrity of license-critical modules first
    try:
        verify_or_exit()
    except SystemExit:
        return ValidationResult(False, "integrity_failed")

    hwid = generate_hwid()
    if not hwid:
        return ValidationResult(False, "hwid_insuficiente")

    payload, status = read_encrypted_payload(hwid)
    if payload is None:
        return ValidationResult(False, status)

    shape = _validate_payload_shape(payload)
    if not shape.is_valid:
        return shape

    license_from_file = normalize_license_input(payload.get("license", ""))
    if not license_from_file:
        return ValidationResult(False, "licenca_no_arquivo_invalida")

    if payload.get("hwid") != hwid:
        return ValidationResult(False, "hwid_diferente")

    expected = generate_license_for_hwid(hwid)
    if not secure_equals_license(license_from_file, expected):
        return ValidationResult(False, "licenca_nao_corresponde_ao_hwid")

    return ValidationResult(True, "ok")


def activate_license(typed_license: str) -> Tuple[bool, str]:
    hwid = generate_hwid()
    if not hwid:
        return False, (
            "HWID insuficiente: menos de 2 identificadores de hardware confiaveis. "
            "Execute o diagnostico de hardware e contate o suporte."
        )
    normalized = normalize_license_input(typed_license)
    if not normalized:
        return False, "Formato de licença inválido. Use XXXX-XXXX-XXXX-XXXX-XXXX."

    expected = generate_license_for_hwid(hwid)
    if not secure_equals_license(normalized, expected):
        return False, "Licença inválida para este computador."

    try:
        payload = _build_payload(normalized, hwid)
        write_encrypted_payload(payload, hwid)
    except Exception:
        return False, "Falha ao salvar licença local. Execute como administrador e tente novamente."

    return True, "Licença ativada com sucesso."


def assert_runtime_license(force: bool = False) -> bool:
    global _last_ok_ts
    now = datetime.now().timestamp()

    if not force and _last_ok_ts and (now - _last_ok_ts) < _RUNTIME_RECHECK_SECONDS:
        return True

    result = validate_current_license()
    if result.is_valid:
        _last_ok_ts = now
        return True

    _last_ok_ts = 0.0
    return False


def check_license(parent=None, app=None) -> bool:
    current = validate_current_license()
    if current.is_valid:
        return True

    # Import tardio para evitar ciclo entre janela e validador.
    from .activation_window import ActivationWindow

    window = ActivationWindow(parent=parent)
    accepted = bool(window.exec())
    if not accepted:
        return False

    final = validate_current_license()
    return final.is_valid


def get_current_hwid() -> str:
    return generate_hwid()
