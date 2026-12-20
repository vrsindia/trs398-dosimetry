"""Detectors: Supabase is the only source of truth (REST) + machine assignment."""
from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

_LAST_ERROR = ""
_TABLE = "detectors"
_ASSIGN = "machine_detectors"


def last_error() -> str:
    return _LAST_ERROR or ""


def _set_err(msg: str) -> None:
    global _LAST_ERROR
    _LAST_ERROR = str(msg or "")
    if _LAST_ERROR:
        print("detector_store:", _LAST_ERROR)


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


def _opt_float(v, default=None):
    if v is None or v == "":
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def normalize(d: dict) -> dict:
    return {
        "id": str(d.get("id") or ""),
        "name": (d.get("name") or "").strip(),
        "detector_type": (d.get("detector_type") or "").strip(),
        "serial_number": (d.get("serial_number") or "").strip(),
        "calibration_factor": _opt_float(d.get("calibration_factor"), 1.0) or 1.0,
        "calibration_quality": (d.get("calibration_quality") or "Co-60").strip() or "Co-60",
        "calibration_date": (d.get("calibration_date") or "") or "",
        "calibration_lab": (d.get("calibration_lab") or "") or "",
        "next_due_date": (d.get("next_due_date") or "") or "",
        "notes": (d.get("notes") or "") or "",
        "unit": (d.get("unit") or "Gy/nC") or "Gy/nC",
        "machine_ids": list(d.get("machine_ids") or []),
    }


def list_detectors() -> List[dict]:
    """Load all detectors from Supabase only (no in-memory seed)."""
    _set_err("")
    url, key = _creds()
    if not url or not key:
        _set_err("Supabase not configured")
        return []
    endpoint = url + "/rest/v1/" + _TABLE + "?select=*&order=name.asc"
    status, raw = _http("GET", endpoint, key)
    if status < 200 or status >= 300:
        _set_err("GET detectors failed (%s): %s" % (status, raw[:400]))
        return []
    try:
        data = json.loads(raw) if raw else []
    except Exception as e:
        _set_err(str(e))
        return []
    rows = [normalize(r) for r in data if isinstance(r, dict)]
    # Attach machine assignments
    assigns = list_all_assignments()
    by_det: Dict[str, List[str]] = {}
    for a in assigns:
        by_det.setdefault(a["detector_id"], []).append(a["machine_id"])
    for r in rows:
        r["machine_ids"] = by_det.get(r["id"], [])
    return rows


def get_detector(det_id: str) -> Optional[dict]:
    url, key = _creds()
    if not url or not key or not det_id:
        return None
    endpoint = url + "/rest/v1/" + _TABLE + "?id=eq." + det_id + "&select=*"
    status, raw = _http("GET", endpoint, key)
    if status < 200 or status >= 300:
        return None
    try:
        data = json.loads(raw) if raw else []
    except Exception:
        return None
    if not data:
        return None
    row = normalize(data[0])
    row["machine_ids"] = [
        a["machine_id"] for a in list_all_assignments() if a["detector_id"] == det_id
    ]
    return row


def upsert_detector(row: dict) -> Optional[dict]:
    _set_err("")
    url, key = _creds()
    if not url or not key:
        _set_err("Supabase not configured")
        return None
    n = normalize(row)
    if not n["name"]:
        _set_err("Name required")
        return None
    if not n["id"]:
        n["id"] = "det-" + uuid.uuid4().hex[:10]
    body = {
        "id": n["id"],
        "name": n["name"],
        "detector_type": n["detector_type"],
        "serial_number": n["serial_number"],
        "calibration_factor": n["calibration_factor"],
        "calibration_quality": n["calibration_quality"],
        "calibration_date": n["calibration_date"] or None,
        "calibration_lab": n["calibration_lab"] or None,
        "next_due_date": n["next_due_date"] or None,
        "notes": n["notes"],
        "unit": n["unit"],
    }
    endpoint = url + "/rest/v1/" + _TABLE
    status, raw = _http(
        "POST", endpoint, key, body=body,
        prefer="resolution=merge-duplicates,return=representation",
    )
    if status < 200 or status >= 300:
        _set_err("Upsert detector failed (%s): %s" % (status, raw[:400]))
        return None
    # Assignments if provided
    if "machine_ids" in row:
        set_detector_machines(n["id"], row.get("machine_ids") or [])
    return get_detector(n["id"]) or n


def delete_detector(det_id: str) -> bool:
    _set_err("")
    url, key = _creds()
    if not url or not key or not det_id:
        return False
    # Clear assignments first
    set_detector_machines(det_id, [])
    endpoint = url + "/rest/v1/" + _TABLE + "?id=eq." + det_id
    status, raw = _http("DELETE", endpoint, key, prefer="return=minimal")
    if status < 200 or status >= 300:
        _set_err("Delete failed (%s): %s" % (status, raw[:300]))
        return False
    return True


def list_all_assignments() -> List[dict]:
    url, key = _creds()
    if not url or not key:
        return []
    endpoint = url + "/rest/v1/" + _ASSIGN + "?select=*"
    status, raw = _http("GET", endpoint, key)
    if status < 200 or status >= 300:
        # Table may not exist yet
        if status == 404 or "does not exist" in (raw or "").lower():
            _set_err("machine_detectors table missing — run app/supabase_detectors.sql")
        return []
    try:
        data = json.loads(raw) if raw else []
    except Exception:
        return []
    out = []
    for r in data if isinstance(data, list) else []:
        out.append({
            "machine_id": r.get("machine_id") or "",
            "detector_id": r.get("detector_id") or "",
            "is_primary": bool(r.get("is_primary")),
            "notes": r.get("notes") or "",
        })
    return out


def detectors_for_machine(machine_id: str) -> List[dict]:
    assigns = [a for a in list_all_assignments() if a["machine_id"] == machine_id]
    dets = {d["id"]: d for d in list_detectors()}
    out = []
    for a in assigns:
        d = dets.get(a["detector_id"])
        if d:
            dd = dict(d)
            dd["is_primary"] = a.get("is_primary")
            out.append(dd)
    return out


def set_detector_machines(detector_id: str, machine_ids: List[str], primary_machine_id: str = "") -> bool:
    """Replace all machine assignments for one detector."""
    _set_err("")
    url, key = _creds()
    if not url or not key or not detector_id:
        return False
    # Delete existing
    endpoint = url + "/rest/v1/" + _ASSIGN + "?detector_id=eq." + detector_id
    status, raw = _http("DELETE", endpoint, key, prefer="return=minimal")
    if status and status >= 400 and status != 404:
        _set_err("Clear assignments failed (%s): %s" % (status, raw[:200]))
        # continue try insert
    ids = [str(m).strip() for m in (machine_ids or []) if str(m).strip()]
    if not ids:
        return True
    body = []
    for mid in ids:
        body.append({
            "machine_id": mid,
            "detector_id": detector_id,
            "is_primary": (mid == primary_machine_id) if primary_machine_id else False,
        })
    endpoint = url + "/rest/v1/" + _ASSIGN
    status, raw = _http(
        "POST", endpoint, key, body=body,
        prefer="resolution=merge-duplicates,return=representation",
    )
    if status < 200 or status >= 300:
        _set_err("Assign machines failed (%s): %s" % (status, raw[:400]))
        return False
    return True


def set_machine_detectors(machine_id: str, detector_ids: List[str], primary_detector_id: str = "") -> bool:
    """Replace all detector assignments for one machine."""
    _set_err("")
    url, key = _creds()
    if not url or not key or not machine_id:
        return False
    endpoint = url + "/rest/v1/" + _ASSIGN + "?machine_id=eq." + machine_id
    status, raw = _http("DELETE", endpoint, key, prefer="return=minimal")
    ids = [str(d).strip() for d in (detector_ids or []) if str(d).strip()]
    if not ids:
        return True
    body = [{
        "machine_id": machine_id,
        "detector_id": did,
        "is_primary": (did == primary_detector_id) if primary_detector_id else False,
    } for did in ids]
    endpoint = url + "/rest/v1/" + _ASSIGN
    status, raw = _http(
        "POST", endpoint, key, body=body,
        prefer="resolution=merge-duplicates,return=representation",
    )
    if status < 200 or status >= 300:
        _set_err("Assign detectors failed (%s): %s" % (status, raw[:400]))
        return False
    return True


def status() -> dict:
    rows = list_detectors()
    return {
        "supabase_configured": supabase_configured(),
        "table": _TABLE,
        "count": len(rows),
        "assignments": len(list_all_assignments()),
        "last_error": last_error(),
    }
