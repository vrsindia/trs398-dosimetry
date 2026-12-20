"""Persist login sessions to disk so multi-worker Render keeps you signed in."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional

_DIR_CANDIDATES = [
    Path("/tmp/dosepro_auth_sessions"),
    Path(__file__).resolve().parent / "data" / "auth_sessions",
]
_dir: Optional[Path] = None


def _data_dir() -> Optional[Path]:
    global _dir
    if _dir is not None:
        return _dir
    for p in _DIR_CANDIDATES:
        try:
            p.mkdir(parents=True, exist_ok=True)
            t = p / ".w"
            t.write_text("ok")
            t.unlink()
            _dir = p
            return _dir
        except Exception:
            continue
    return None


def save_session(token: str, user_id: str) -> None:
    d = _data_dir()
    if not d or not token:
        return
    try:
        (d / (token[:64] + ".json")).write_text(
            json.dumps({"token": token, "user_id": user_id})
        )
    except Exception as e:
        print("auth_session_disk save:", e)


def load_session(token: str) -> Optional[str]:
    d = _data_dir()
    if not d or not token:
        return None
    path = d / (token[:64] + ".json")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        return data.get("user_id")
    except Exception:
        return None


def delete_session(token: str) -> None:
    d = _data_dir()
    if not d or not token:
        return
    try:
        path = d / (token[:64] + ".json")
        if path.exists():
            path.unlink()
    except Exception:
        pass


def load_all() -> Dict[str, str]:
    d = _data_dir()
    out: Dict[str, str] = {}
    if not d:
        return out
    try:
        for path in d.glob("*.json"):
            try:
                data = json.loads(path.read_text())
                t, uid = data.get("token"), data.get("user_id")
                if t and uid:
                    out[t] = uid
            except Exception:
                continue
    except Exception:
        pass
    return out
