"""TOTP codes from Algo-Trade accounts.json (optional menu bar feature)."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

try:
    import pyotp
except ImportError:  # pragma: no cover
    pyotp = None  # type: ignore[assignment]

DEFAULT_CONFIG = Path.home() / "data/fun/zerodha/Algo-Trade/config/accounts.json"


@dataclass(frozen=True)
class TotpAccount:
    name: str
    secret: str


def config_path() -> Path:
    raw = os.environ.get("MARKET_HOURS_TOTP_CONFIG", "")
    if raw:
        return Path(raw).expanduser()
    return DEFAULT_CONFIG


def load_accounts() -> list[TotpAccount]:
    if pyotp is None:
        return []
    path = config_path()
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    accounts = data.get("accounts") or {}
    out: list[TotpAccount] = []
    for name in sorted(accounts):
        entry = accounts[name]
        secret = entry.get("totp_secret") or entry.get("totp_secret_key")
        if secret:
            out.append(TotpAccount(name=name, secret=str(secret)))
    return out


def totp_now(secret: str) -> tuple[str, int]:
    if pyotp is None:
        raise RuntimeError("pyotp is not installed")
    t = pyotp.TOTP(secret)
    code = t.now()
    remaining = t.interval - (int(time.time()) % t.interval)
    return code, remaining


def copy_to_clipboard(text: str) -> bool:
    try:
        import AppKit

        pb = AppKit.NSPasteboard.generalPasteboard()
        pb.clearContents()
        return bool(pb.setString_forType_(text, AppKit.NSPasteboardTypeString))
    except Exception:  # noqa: BLE001
        return False