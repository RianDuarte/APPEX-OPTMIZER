"""Cryptographic helpers for offline license validation."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from typing import Dict

from cryptography.fernet import Fernet, InvalidToken

APP_SCOPE = "APPEX_OPTIMIZER_LICENSE_V1"

try:
    # Move secret material to a separate module to make casual discovery harder.
    from ._secret import _SECRET_BYTES_OBF, _XOR_KEY
except Exception:
    # Fallback to in-module defaults (legacy)
    _SECRET_BYTES_OBF = bytes([
        0x14, 0x30, 0x36, 0x35, 0x3B, 0x1A, 0x2B, 0x4F, 0x53, 0x28, 0x3A, 0x0E,
        0x13, 0x37, 0x4B, 0x6D, 0x23, 0x62, 0x75, 0x5D, 0x0B, 0x3F, 0x71, 0x2A,
        0x58, 0x39, 0x46, 0x17, 0x6A, 0x24, 0x5F, 0x3C, 0x7D, 0x01, 0x56, 0x2E,
        0x5B, 0x44, 0x63, 0x19, 0x3D, 0x70, 0x27, 0x4A, 0x61, 0x2D, 0x45, 0x18,
    ])
    _XOR_KEY = 0x5C


class CryptoError(Exception):
    """Raised when encryption/decryption fails."""


def _secret_material() -> bytes:
    raw = bytes(b ^ _XOR_KEY for b in _SECRET_BYTES_OBF)
    return hashlib.sha256(raw + APP_SCOPE.encode("ascii")).digest()


def normalize_license_input(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()
    if len(cleaned) != 20:
        return ""
    groups = [cleaned[i : i + 4] for i in range(0, 20, 4)]
    return "-".join(groups)


def _license_compact(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()


def generate_license_for_hwid(hwid: str) -> str:
    normalized_hwid = re.sub(r"[^A-Fa-f0-9]", "", str(hwid or "")).upper()
    if len(normalized_hwid) != 64:
        raise ValueError("HWID invalido: esperado hash SHA-256 com 64 caracteres hex.")

    message = f"{APP_SCOPE}|{normalized_hwid}|OFFLINE".encode("ascii")
    digest = hmac.new(_secret_material(), message, hashlib.sha256).digest()
    token = base64.b32encode(digest).decode("ascii").rstrip("=")
    compact = token[:20]
    return "-".join(compact[i : i + 4] for i in range(0, 20, 4))


def secure_equals_license(a: str, b: str) -> bool:
    aa = _license_compact(a)
    bb = _license_compact(b)
    return bool(aa and bb and hmac.compare_digest(aa, bb))


def payload_signature(payload: Dict[str, str]) -> str:
    # Signature defends against modified decrypted payloads.
    raw = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(_secret_material(), raw, hashlib.sha256).hexdigest().upper()


def _derive_fernet_key(hwid: str) -> bytes:
    normalized_hwid = re.sub(r"[^A-Fa-f0-9]", "", str(hwid or "")).upper().encode("ascii")
    if len(normalized_hwid) != 64:
        raise CryptoError("HWID invalido para derivacao da chave local.")

    secret = _secret_material()
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        secret + normalized_hwid,
        b"APPEX_LOCAL_LICENSE_SALT_V1",
        180000,
        dklen=32,
    )
    return base64.urlsafe_b64encode(derived)


def encrypt_json(payload: Dict[str, str], hwid: str) -> str:
    try:
        key = _derive_fernet_key(hwid)
        token = Fernet(key).encrypt(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )
        return token.decode("ascii")
    except Exception as exc:
        raise CryptoError(f"Falha ao criptografar payload: {exc}") from exc


def decrypt_json(token_text: str, hwid: str) -> Dict[str, str]:
    try:
        key = _derive_fernet_key(hwid)
        data = Fernet(key).decrypt(str(token_text or "").encode("ascii"))
        obj = json.loads(data.decode("utf-8"))
        if not isinstance(obj, dict):
            raise CryptoError("Payload descriptografado invalido.")
        return obj
    except InvalidToken as exc:
        raise CryptoError("Token invalido ou adulterado.") from exc
    except CryptoError:
        raise
    except Exception as exc:
        raise CryptoError(f"Falha ao descriptografar payload: {exc}") from exc
