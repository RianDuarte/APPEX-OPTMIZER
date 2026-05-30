"""Local encrypted license storage."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Optional, Tuple

from .crypto import CryptoError, decrypt_json, encrypt_json

APP_DIR_NAME = "AppExOptimizer"
FILE_NAME = "license.dat"


class StorageError(Exception):
    """Raised for local file storage failures."""


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    program_data = os.environ.get("PROGRAMDATA")
    app_data = os.environ.get("APPDATA")
    local_app_data = os.environ.get("LOCALAPPDATA")

    if program_data:
        roots.append(Path(program_data))
    if app_data:
        roots.append(Path(app_data))
    if local_app_data:
        roots.append(Path(local_app_data))

    roots.append(Path.home())
    return roots


def get_storage_dir() -> Path:
    for root in _candidate_roots():
        try:
            target = root / APP_DIR_NAME
            target.mkdir(parents=True, exist_ok=True)
            probe = target / ".write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return target
        except Exception:
            continue
    raise StorageError("Nao foi possivel obter pasta de armazenamento de licenca.")


def get_license_file_path() -> Path:
    return get_storage_dir() / FILE_NAME


def write_encrypted_payload(payload: Dict[str, str], hwid: str) -> None:
    token = encrypt_json(payload, hwid)
    wrapper = {
        "version": 1,
        "format": "fernet-json",
        "token": token,
    }

    path = get_license_file_path()
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(json.dumps(wrapper, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except Exception as exc:
        raise StorageError(f"Falha ao salvar arquivo de licenca: {exc}") from exc
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass


def read_encrypted_payload(hwid: str) -> Tuple[Optional[Dict[str, str]], str]:
    path = get_license_file_path()
    if not path.exists():
        return None, "not_found"

    try:
        content = path.read_text(encoding="utf-8")
        wrapper = json.loads(content)
        if not isinstance(wrapper, dict):
            return None, "invalid_wrapper"

        token = wrapper.get("token")
        if not isinstance(token, str) or not token.strip():
            return None, "missing_token"

        payload = decrypt_json(token, hwid)
        return payload, "ok"
    except CryptoError:
        return None, "decrypt_error"
    except json.JSONDecodeError:
        return None, "corrupt_json"
    except Exception:
        return None, "read_error"
