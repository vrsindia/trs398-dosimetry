"""Persist login sessions to disk + Supabase so multi-worker Render keeps you signed in."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Optional, Tuple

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


def _supabase_creds() -> Tuple[str, str]:
    url = (
        os.environ.get("SUPABASE_URL")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
        or ""
    ).strip().rstrip("/")
    key = (
        os.environ.get("SUPABASE_KEY")
        or os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    return url, key


def _http(method: str, endpoint: str, key: str, body=None):
    import urllib.request
    import urllib.error

    headers = {
        "apikey": key,
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", errors="replace")
        except Exception:
            raw = str(e)
        return int(e.code or 0), raw
    except Exception as e:
        return 0, str(e)


def save_session(token: str, user_id: str) -> None:
    if not token or not user_id:
        return
    d = _data_dir()
    if d:
        try:
            (d / (token[:64] + ".json")).write_text(
                json.dumps({"token": token, "user_id": user_id})
            )
        except Exception as e:
            print("auth_session_disk save:", e)
    # Best-effort Supabase (table may not exist yet)
    url, key = _supabase_creds()
    if url and key:
        try:
            _http(
                "POST",
                url + "/rest/v1/app_sessions?on_conflict=token",
                key,
                {"token": token[:128], "user_id": str(user_id)},
            )
        except Exception as e:
            print("auth_session supabase save:", e)


def load_session(token: str) -> Optional[str]:
    if not token:
        return None
    d = _data_dir()
    if d:
        path = d / (token[:64] + ".json")
        if path.exists():
            try:
                data = json.loads(path.read_text())
                uid = data.get("user_id")
                if uid:
                    return str(uid)
            except Exception:
                pass
    url, key = _supabase_creds()
    if url and key:
        try:
            st, raw = _http(
                "GET",
                url + "/rest/v1/app_sessions?token=eq." + token[:128] + "&select=user_id",
                key,
            )
            if 200 <= st < 300 and raw:
                rows = json.loads(raw)
                if isinstance(rows, list) and rows:
                    uid = rows[0].get("user_id")
                    if uid:
                        # cache to disk
                        if d:
                            try:
                                (d / (token[:64] + ".json")).write_text(
                                    json.dumps({"token": token, "user_id": uid})
                                )
                            except Exception:
                                pass
                        return str(uid)
        except Exception as e:
            print("auth_session supabase load:", e)
    return None


def delete_session(token: str) -> None:
    if not token:
        return
    d = _data_dir()
    if d:
        try:
            path = d / (token[:64] + ".json")
            if path.exists():
                path.unlink()
        except Exception:
            pass
    url, key = _supabase_creds()
    if url and key:
        try:
            _http(
                "DELETE",
                url + "/rest/v1/app_sessions?token=eq." + token[:128],
                key,
            )
        except Exception:
            pass


def load_all() -> Dict[str, str]:
    out: Dict[str, str] = {}
    d = _data_dir()
    if d:
        try:
            for path in d.glob("*.json"):
                try:
                    data = json.loads(path.read_text())
                    t, uid = data.get("token"), data.get("user_id")
                    if t and uid:
                        out[t] = str(uid)
                except Exception:
                    continue
        except Exception:
            pass
    return out
