"""Developer-only offline license generator for Appex Optimizer."""

from __future__ import annotations
import re
import sys

from license.crypto import generate_license_for_hwid


def _normalize_hwid(value: str) -> str:
    cleaned = re.sub(r"[^A-Fa-f0-9]", "", str(value or "")).upper()
    return cleaned


def main() -> int:
    print("AppEx Optimizer - Gerador de Licenca Offline")
    print("-" * 46)

    if len(sys.argv) > 1:
        hwid_input = sys.argv[1]
    else:
        hwid_input = input("Digite o HWID:\n> ").strip()

    hwid = _normalize_hwid(hwid_input)
    if len(hwid) != 64:
        print("\nErro: HWID invalido. Informe um hash SHA-256 com 64 caracteres hex.")
        return 1

    try:
        license_key = generate_license_for_hwid(hwid)
    except Exception as exc:
        print(f"\nErro ao gerar licenca: {exc}")
        return 1

    print("\nLicenca:")
    print(license_key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
