"""Application audit log: logins, page visits, changes.
Compatible with feature_routes (log_action / list_audit) and middleware (log_event).
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

_LAST_ERROR = ""
_TABLE = "audit_log"
_MAX_LOCAL = 2000
_LOCAL = Path("/tmp/dosepro_audit.json")


def last_error() -> str:
    return _LAST_ERROR or ""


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


def _http(method: str, endpoint: str, key: str, body=None, prefer: str = ""):
    import urllib.request
    import urllib.error

    headers = {
        "apikey": key,
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", errors="replace")
        except Exception:
            raw = str(e)
        return int(e.code or 0), raw
    except Exception as e:
        return 0, str(e)


def _append_local(row: dict) -> None:
    try:
        rows = []
        if _LOCAL.exists():
            rows = json.loads(_LOCAL.read_text(encoding="utf-8") or "[]")
            if not isinstance(rows, list):
                rows = []
        rows.insert(0, row)
        rows = rows[:_MAX_LOCAL]
        _LOCAL.parent.mkdir(parents=True, exist_ok=True)
        _LOCAL.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    except Exception as e:
        print("audit_log local:", e)


def log_event(
    action: str,
    *,
    username: str = "",
    role: str = "",
    path: str = "",
    method: str = "",
    detail: str = "",
    ip: str = "",
    entity: str = "",
    entity_id: str = "",
) -> None:
    global _LAST_ERROR
    try:
        row = {
            "id": uuid.uuid4().hex,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "username": (username or "")[:80],
            "role": (role or "")[:40],
            "action": (action or "event")[:80],
            "path": (path or "")[:200],
            "method": (method or "")[:12],
            "detail": (detail or "")[:500],
            "ip": (ip or "")[:80],
            "entity": (entity or "")[:80],
            "entity_id": (entity_id or "")[:80],
        }
        _append_local(row)
        url, key = _creds()
        if not url or not key:
            return
        # Try with entity columns, then without
        for body in (row, {k: v for k, v in row.items() if k not in ("entity", "entity_id")}):
            st, raw = _http(
                "POST",
                url + "/rest/v1/" + _TABLE,
                key,
                body=body,
                prefer="return=minimal",
            )
            if 200 <= st < 300:
                return
            _LAST_ERROR = "POST audit_log %s: %s" % (st, (raw or "")[:200])
        if _LAST_ERROR:
            print("audit_log:", _LAST_ERROR)
    except Exception as e:
        _LAST_ERROR = str(e)
        print("audit_log:", e)


def log_action(
    action: str,
    *,
    username: str = "",
    role: str = "",
    entity: str = "",
    entity_id: str = "",
    detail: str = "",
    path: str = "",
    method: str = "",
    ip: str = "",
    **kwargs,
) -> None:
    """Alias used by feature_routes / older code."""
    log_event(
        action,
        username=username or kwargs.get("user", ""),
        role=role,
        path=path,
        method=method,
        detail=detail or kwargs.get("message", ""),
        ip=ip,
        entity=entity,
        entity_id=str(entity_id or ""),
    )


def list_events(limit: int = 200, entity: str = "") -> List[dict]:
    global _LAST_ERROR
    url, key = _creds()
    if url and key:
        endpoint = (
            url + "/rest/v1/" + _TABLE
            + "?select=*&order=created_at.desc&limit=" + str(int(limit))
        )
        if entity:
            endpoint += "&entity=eq." + entity
        st, raw = _http("GET", endpoint, key)
        if 200 <= st < 300:
            try:
                data = json.loads(raw) if raw else []
                if isinstance(data, list):
                    return data
            except Exception as e:
                _LAST_ERROR = str(e)
        else:
            _LAST_ERROR = "GET %s: %s" % (st, (raw or "")[:200])
    try:
        if _LOCAL.exists():
            rows = json.loads(_LOCAL.read_text(encoding="utf-8") or "[]")
            if isinstance(rows, list):
                if entity:
                    rows = [r for r in rows if (r.get("entity") or "") == entity]
                return rows[:limit]
    except Exception:
        pass
    return []


def list_audit(limit: int = 200, entity: str = "") -> List[dict]:
    """Alias for feature_routes."""
    return list_events(limit=limit, entity=entity or "")
