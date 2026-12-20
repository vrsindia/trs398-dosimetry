"""OAR constraints: Supabase only — mandatory/optional doses + references."""
from __future__ import annotations

import json
import os
import uuid
from typing import Dict, List, Optional, Tuple

_LAST_ERROR = ""
_TABLE = "oar_constraints"

FX_KEYS = ("conventional", "fx1", "fx2", "fx3", "fx5")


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
    """Normalize DB/form row. Legacy single Gy → mandatory."""
    out = {
        "id": str(c.get("id") or ""),
        "organ": (c.get("organ") or "").strip(),
        "endpoint": (c.get("endpoint") or "").strip(),
        "metric": (c.get("metric") or "Dmax").strip() or "Dmax",
        "notes": (c.get("notes") or "").strip(),
        "ref_title": (c.get("ref_title") or "").strip(),
        "ref_authors": (c.get("ref_authors") or "").strip(),
        "ref_year": str(c.get("ref_year") or "").strip(),
        "ref_doi": (c.get("ref_doi") or "").strip(),
        "ref_url": (c.get("ref_url") or "").strip(),
        "ref_citation": (c.get("ref_citation") or "").strip(),
    }

    legacy = {
        "conventional": c.get("conventional_gy"),
        "fx1": c.get("fx1_gy"),
        "fx2": c.get("fx2_gy"),
        "fx3": c.get("fx3_gy"),
        "fx5": c.get("fx5_gy"),
    }

    for fx in FX_KEYS:
        mand = _opt_float(c.get("%s_mandatory_gy" % fx))
        opt = _opt_float(c.get("%s_optional_gy" % fx))
        if mand is None and legacy.get(fx) is not None:
            mand = _opt_float(legacy[fx])
        out["%s_mandatory_gy" % fx] = mand
        out["%s_optional_gy" % fx] = opt
        # Compatibility aliases for older templates
        out["%s_gy" % fx if fx != "conventional" else "conventional_gy"] = mand

    # Explicit legacy keys
    out["conventional_gy"] = out["conventional_mandatory_gy"]
    out["fx1_gy"] = out["fx1_mandatory_gy"]
    out["fx2_gy"] = out["fx2_mandatory_gy"]
    out["fx3_gy"] = out["fx3_mandatory_gy"]
    out["fx5_gy"] = out["fx5_mandatory_gy"]
    return out


def _row_for_db(c: dict) -> dict:
    n = normalize_row(c)
    if not n["id"]:
        n["id"] = uuid.uuid4().hex[:12]
    body = {
        "id": n["id"],
        "organ": n["organ"],
        "endpoint": n["endpoint"],
        "metric": n["metric"],
        "notes": n["notes"],
        "ref_title": n["ref_title"],
        "ref_authors": n["ref_authors"],
        "ref_year": n["ref_year"],
        "ref_doi": n["ref_doi"],
        "ref_url": n["ref_url"],
        "ref_citation": n["ref_citation"],
    }
    for fx in FX_KEYS:
        body["%s_mandatory_gy" % fx] = n.get("%s_mandatory_gy" % fx)
        body["%s_optional_gy" % fx] = n.get("%s_optional_gy" % fx)
        # Keep legacy columns in sync with mandatory
        if fx == "conventional":
            body["conventional_gy"] = n.get("conventional_mandatory_gy")
        else:
            body["%s_gy" % fx] = n.get("%s_mandatory_gy" % fx)
    return body


def list_constraints() -> List[dict]:
    _set_err("")
    url, key = _creds()
    if not url or not key:
        _set_err("Supabase not configured (SUPABASE_URL / SUPABASE_KEY)")
        return []
    endpoint = url + "/rest/v1/" + _TABLE + "?select=*&order=organ.asc"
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
        return []
    return [normalize_row(r) for r in data if isinstance(r, dict)]


def upsert_constraint(row: dict) -> Optional[dict]:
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
        "supports": ["mandatory", "optional", "references"],
    }
