"""Audit log — who changed what and when (memory + optional Supabase)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

TABLE = "audit_log"
_mem: List[dict] = []
_loaded = False


def _path() -> Optional[Path]:
    for p in (Path("/tmp/dosepro_audit"), Path(__file__).resolve().parent / "data"):
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p / "audit_log.json"
        except Exception:
            continue
    return None


def _load():
    global _loaded, _mem
    if _loaded:
        return
    path = _path()
    if path and path.exists():
        try:
            data = json.loads(path.read_text())
            if isinstance(data, list):
                _mem = data
        except Exception as e:
            print("audit_log load:", e)
    _loaded = True


def _save():
    path = _path()
    if not path:
        return
    try:
        path.write_text(json.dumps(_mem[:2000], indent=2, default=str))
    except Exception as e:
        print("audit_log save:", e)


def log_action(
    actor: str,
    action: str,
    entity: str,
    entity_id: str = "",
    detail: str = "",
) -> dict:
    _load()
    row = {
        "id": "aud" + uuid.uuid4().hex[:10],
        "ts": datetime.utcnow().isoformat() + "Z",
        "actor": actor or "",
        "action": action or "",
        "entity": entity or "",
        "entity_id": entity_id or "",
        "detail": (detail or "")[:500],
    }
    try:
        from app.db import use_db, sb_insert
        if use_db():
            sb_insert(TABLE, row)
    except Exception as e:
        print("audit_log supabase:", e)
    _mem.insert(0, row)
    _save()
    return row


def list_audit(limit: int = 200, entity: str = "") -> List[dict]:
    _load()
    rows = list(_mem)
    try:
        from app.db import use_db, sb_select
        if use_db():
            db = sb_select(TABLE, order="ts", desc=True) or []
            if db:
                # merge unique by id
                seen = {r.get("id") for r in rows}
                for r in db:
                    if r.get("id") not in seen:
                        rows.append(r)
    except Exception:
        pass
    if entity:
        rows = [r for r in rows if (r.get("entity") or "") == entity]
    rows.sort(key=lambda r: r.get("ts") or "", reverse=True)
    return rows[:limit]
