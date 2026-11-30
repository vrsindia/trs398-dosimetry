"""Department: load/save from Supabase (REST) with memory fallback."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Tuple

_LAST_ERROR = ""


def last_error() -> str:
    return _LAST_ERROR or ""


def _set_err(msg: str) -> None:
    global _LAST_ERROR
    _LAST_ERROR = str(msg or "")
    if _LAST_ERROR:
        print("department_store:", _LAST_ERROR)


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


FIELDS = (
    "name", "hospital", "address", "city", "country",
    "phone", "email", "head_physicist", "logo_url", "notes",
)


def _row_to_dept(r: dict):
    from app.models import Department

    kwargs = {k: (r.get(k) if r.get(k) is not None else "") for k in FIELDS}
    for k in kwargs:
        if kwargs[k] is None:
            kwargs[k] = ""
        else:
            kwargs[k] = str(kwargs[k])
    if not kwargs.get("name"):
        kwargs["name"] = "Radiation Oncology Department"
    try:
        return Department(**kwargs)
    except TypeError:
        d = Department()
        for k, v in kwargs.items():
            if hasattr(d, k):
                setattr(d, k, v)
        return d


def fetch_department_row() -> Optional[dict]:
    url, key = _creds()
    if not url or not key:
        _set_err("missing SUPABASE_URL or SUPABASE_KEY")
        return None

    status, raw = _http(
        "GET",
        url + "/rest/v1/department?id=eq.dept&select=*",
        key,
    )
    if status == 200:
        try:
            data = json.loads(raw or "[]")
            if isinstance(data, list) and data:
                _set_err("")
                return data[0]
            if isinstance(data, dict) and data:
                _set_err("")
                return data
        except Exception as e:
            _set_err("parse: " + str(e))
            return None
    elif status == 404 or (status == 200 and raw in ("[]", "")):
        pass
    else:
        # table missing?
        if status in (404, 406) or "does not exist" in (raw or "").lower():
            _set_err("department table missing or inaccessible: %s %s" % (status, (raw or "")[:150]))
            return None

    status2, raw2 = _http("GET", url + "/rest/v1/department?select=*&limit=5", key)
    if status2 == 200:
        try:
            data = json.loads(raw2 or "[]")
            if isinstance(data, list) and data:
                _set_err("")
                return data[0]
            if isinstance(data, list) and not data:
                _set_err("department table empty — insert id=dept row")
                return None
        except Exception as e:
            _set_err("parse2: " + str(e))
            return None
    _set_err(
        "GET department → %s %s | %s %s"
        % (status, (raw or "")[:120], status2, (raw2 or "")[:120])
    )
    return None


def ensure_dept_row() -> bool:
    """Insert default dept row if table is empty."""
    url, key = _creds()
    if not url or not key:
        return False
    row = {"id": "dept", "name": "Radiation Oncology Department"}
    for k in FIELDS:
        row.setdefault(k, "")
    status, raw = _http(
        "POST",
        url + "/rest/v1/department?on_conflict=id",
        key,
        body=row,
        prefer="resolution=merge-duplicates,return=minimal",
    )
    if status in (200, 201, 204):
        return True
    status2, raw2 = _http(
        "POST", url + "/rest/v1/department", key, body=row,
        prefer="return=minimal",
    )
    return status2 in (200, 201, 204)


def load_department():
    from app.models import get_department, update_department

    if not supabase_configured():
        _set_err("Supabase not configured")
        return get_department()

    row = fetch_department_row()
    if not row:
        # try create default then re-fetch
        if ensure_dept_row():
            row = fetch_department_row()
        if not row:
            try:
                from app.db import use_db, sb_get, sb_select
                if use_db():
                    row = sb_get("department", "dept")
                    if not row:
                        rows = sb_select("department") or []
                        row = rows[0] if rows else None
            except Exception as e:
                print("department_store sb:", e)

    if not row:
        return get_department()

    dept = _row_to_dept(row)
    try:
        update_department(**{k: getattr(dept, k, "") for k in FIELDS if hasattr(dept, k)})
    except Exception:
        pass
    _set_err("")
    return dept


def save_department(**kwargs) -> bool:
    from app.models import get_department, update_department

    update_department(**kwargs)
    current = get_department()

    row: Dict[str, Any] = {"id": "dept"}
    for k in FIELDS:
        val = getattr(current, k, "") or ""
        row[k] = val

    if not supabase_configured():
        _set_err("Supabase not configured")
        return False

    url, key = _creds()
    status, raw = _http(
        "POST",
        url + "/rest/v1/department?on_conflict=id",
        key,
        body=row,
        prefer="resolution=merge-duplicates,return=representation",
    )
    if status in (200, 201, 204):
        _set_err("")
        print("department_store save OK", status)
        return True

    status2, raw2 = _http(
        "PATCH",
        url + "/rest/v1/department?id=eq.dept",
        key,
        body=row,
        prefer="return=representation",
    )
    if status2 in (200, 204):
        if status2 == 200 and (raw2 or "").strip() in ("", "[]"):
            status3, raw3 = _http(
                "POST", url + "/rest/v1/department", key, body=row,
                prefer="return=representation",
            )
            if status3 in (200, 201, 204):
                _set_err("")
                return True
            _set_err("POST insert → %s %s" % (status3, (raw3 or "")[:200]))
            return False
        _set_err("")
        return True

    try:
        from app.db import use_db, sb_upsert
        if use_db():
            sb_upsert("department", row)
            _set_err("")
            return True
    except Exception as e:
        _set_err("sb_upsert: " + str(e))

    _set_err(
        "save failed POST %s %s | PATCH %s %s"
        % (status, (raw or "")[:120], status2, (raw2 or "")[:120])
    )
    return False


def status_dict() -> dict:
    url, key = _creds()
    row = None
    if url and key:
        row = fetch_department_row()
    return {
        "supabase_url_set": bool(url),
        "supabase_key_set": bool(key),
        "row_found": bool(row),
        "name": (row or {}).get("name") if row else None,
        "hospital": (row or {}).get("hospital") if row else None,
        "city": (row or {}).get("city") if row else None,
        "last_error": last_error(),
    }
