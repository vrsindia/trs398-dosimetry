"""Library sync status helpers — last sync time and DB health snippet."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

_last: Dict[str, str] = {}


def mark_synced(library: str) -> None:
    _last[library] = datetime.utcnow().isoformat() + "Z"


def get_synced(library: str) -> str:
    return _last.get(library) or ""


def banner_context(library: str = "") -> Dict[str, Any]:
    cfg = False
    using = False
    err = ""
    try:
        from app.db import status as db_status
        st = db_status()
        cfg = bool(st.get("supabase_configured"))
        using = bool(st.get("using_database"))
    except Exception as e:
        err = str(e)
    return {
        "sync_library": library,
        "sync_last": get_synced(library) if library else "",
        "sync_db_configured": cfg,
        "sync_db_active": using,
        "sync_error": err,
    }
