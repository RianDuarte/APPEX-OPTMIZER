"""Compute SHA256 of license modules after obfuscation and write license/_integrity.py

Usage: run this after pyarmor obfuscation target directory is created.
Example:
    .venv\Scripts\python.exe build_compute_integrity.py --src obf_src
"""
from __future__ import annotations

import hashlib
import json
import os
import argparse


FILES = [
    os.path.join("license", "crypto.py"),
    os.path.join("license", "hwid.py"),
    os.path.join("license", "validator.py"),
]


def sha256_of_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(8192)
            if not b:
                break
            h.update(b)
    return h.hexdigest().upper()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", default=".", help="Source root (where license/ resides)")
    args = p.parse_args()

    root = args.src
    integrity = {}
    for rel in FILES:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            raise SystemExit(f"File not found for integrity: {path}")
        integrity[os.path.basename(rel)] = sha256_of_file(path)

    out_dir = os.path.join(root, "license")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "_integrity.py")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# Auto-generated integrity file\n")
        f.write("EXPECTED = ")
        json.dump(integrity, f, indent=2)
        f.write("\n")
    print("Wrote", out_path)


if __name__ == "__main__":
    main()
