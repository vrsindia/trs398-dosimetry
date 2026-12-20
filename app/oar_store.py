"""OAR constraints: Supabase is the only source of truth (REST).

No hardcoded clinical limits in application code.
"""
from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

_LAST_ERROR = ""
_TABLE = "oar_constraints"


def last_error() -> str:
    return _LAST_ERROR or ""


def _set_err(msg: str) -> None:
    global _LAST_ERROR
    _LAST_ERROR = str(msg or "")
    if _LAST_ERROR:
        print("oar_store:", _LAST_ERROR)


def _creds() -> Tuple[str, str]:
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


def supabase_configured() -> bool:
    url, key = _creds()
    return bool(url and key)


def _headers(key: str, prefer: str = "") -> dict:
    h = {
        "apikey": key,
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if prefer:
        h["Prefer"] = prefer
    return h


def _http(method: str, endpoint: str, key: str, body=None, prefer: str = ""):
    import urllib.request
    import urllib.error

    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        endpoint, data=data, headers=_headers(key, prefer), method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, raw
    except urllib.error.HTTPError as e:
        body_txt = ""
        try:
            body_txt = e.read().decode("utf-8", errors="replace")
        except Exception:
            body_txt = str(e)
        return int(e.code or 0), body_txt
    except Exception as e:
        return 0, str(e)


def _opt_float(v) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalize_row(c: dict) -> dict:
    """Normalize a constraint row (from DB or form). No clinical defaults."""
    out = {
        "id": str(c.get("id") or ""),
        "organ": (c.get("organ") or "").strip(),
        "endpoint": (c.get("endpoint") or "").strip(),
        "metric": (c.get("metric") or "Dmax").strip() or "Dmax",
        "conventional_gy": _opt_float(c.get("conventional_gy")),
        "fx1_gy": _opt_float(c.get("fx1_gy")),
        "fx2_gy": _opt_float(c.get("fx2_gy")),
        "fx3_gy": _opt_float(c.get("fx3_gy")),
        "fx5_gy": _opt_float(c.get("fx5_gy")),
        "notes": (c.get("notes") or "").strip(),
    }
    # Legacy single field → conventional only if present in DB row
    if out["conventional_gy"] is None and c.get("eqd2_gy") is not None:
        out["conventional_gy"] = _opt_float(c.get("eqd2_gy"))
    return out


def _row_for_db(c: dict) -> dict:
    n = normalize_row(c)
    if not n["id"]:
        n["id"] = uuid.uuid4().hex[:12]
    return {
        "id": n["id"],
        "organ": n["organ"],
        "endpoint": n["endpoint"],
        "metric": n["metric"],
        "conventional_gy": n["conventional_gy"],
        "fx1_gy": n["fx1_gy"],
        "fx2_gy": n["fx2_gy"],
        "fx3_gy": n["fx3_gy"],
        "fx5_gy": n["fx5_gy"],
        "notes": n["notes"],
    }


def list_constraints() -> List[dict]:
    """Load all OAR constraints from Supabase only. Empty if not configured or table empty."""
    _set_err("")
    url, key = _creds()
    if not url or not key:
        _set_err("Supabase not configured (SUPABASE_URL / SUPABASE_KEY)")
        return []

    endpoint = (
        url + "/rest/v1/" + _TABLE
        + "?select=*&order=organ.asc"
    )
    status, raw = _http("GET", endpoint, key)
    if status < 200 or status >= 300:
        _set_err("GET %s failed (%s): %s" % (_TABLE, status, raw[:400]))
        return []

    try:
        data = json.loads(raw) if raw else []
    except Exception as e:
        _set_err("JSON parse: %s" % e)
        return []

    if not isinstance(data, list):
        _set_err("Unexpected response type")
        return []

    return [normalize_row(r) for r in data if isinstance(r, dict)]


def get_constraint(cid: str) -> Optional[dict]:
    url, key = _creds()
    if not url or not key or not cid:
        return None
    endpoint = url + "/rest/v1/" + _TABLE + "?id=eq." + cid + "&select=*"
    status, raw = _http("GET", endpoint, key)
    if status < 200 or status >= 300:
        _set_err("GET by id failed (%s): %s" % (status, raw[:300]))
        return None
    try:
        data = json.loads(raw) if raw else []
    except Exception:
        return None
    if isinstance(data, list) and data:
        return normalize_row(data[0])
    return None


def upsert_constraint(row: dict) -> Optional[dict]:
    """Insert or update one constraint in Supabase."""
    _set_err("")
    url, key = _creds()
    if not url or not key:
        _set_err("Supabase not configured")
        return None

    body = _row_for_db(row)
    if not body["organ"]:
        _set_err("Organ name is required")
        return None

    endpoint = url + "/rest/v1/" + _TABLE
    status, raw = _http(
        "POST", endpoint, key, body=body,
        prefer="resolution=merge-duplicates,return=representation",
    )
    if status < 200 or status >= 300:
        _set_err("Upsert failed (%s): %s" % (status, raw[:400]))
        return None
    try:
        data = json.loads(raw) if raw else []
        if isinstance(data, list) and data:
            return normalize_row(data[0])
        if isinstance(data, dict):
            return normalize_row(data)
    except Exception:
        pass
    return normalize_row(body)


def delete_constraint(cid: str) -> bool:
    _set_err("")
    url, key = _creds()
    if not url or not key or not cid:
        _set_err("Missing id or Supabase config")
        return False
    endpoint = url + "/rest/v1/" + _TABLE + "?id=eq." + cid
    status, raw = _http("DELETE", endpoint, key, prefer="return=minimal")
    if status < 200 or status >= 300:
        _set_err("Delete failed (%s): %s" % (status, raw[:300]))
        return False
    return True


def replace_all(rows: List[dict]) -> bool:
    """Optional bulk replace: delete none automatically — upsert each row."""
    ok = True
    for r in rows:
        if not upsert_constraint(r):
            ok = False
    return ok


def status() -> dict:
    rows = list_constraints()
    return {
        "supabase_configured": supabase_configured(),
        "table": _TABLE,
        "count": len(rows),
        "last_error": last_error(),
    }
