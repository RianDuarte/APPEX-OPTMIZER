"""Call this early at app startup to verify integrity and basic anti-reversing.

This will call license.integrity.verify_or_exit() and anti_reversing.enforce_checks().
"""
from __future__ import annotations
import os

def run_protections():
    try:
        # runtime integrity check
        from license.integrity import verify_or_exit
        ok, reason = verify_or_exit()
        if not ok:
            # Respect environment variables to allow development/debug runs
            if os.environ.get("APPEX_PROTECT_STRICT", "0") == "1":
                raise SystemExit(reason)
            else:
                # return a non-fatal failure to the caller
                return False, reason
    except SystemExit:
        raise
    except Exception:
        # If integrity module missing or other error, fail closed
        raise SystemExit("integrity_bootstrap_failed")

    try:
        from security.anti_reversing import enforce_checks
        ok, reason = enforce_checks(strict=False)
        return ok, reason
    except Exception:
        return False, "anti_checks_failed"
