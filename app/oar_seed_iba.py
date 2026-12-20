"""Load IBA SRS/SBRT poster constraints into Supabase oar_constraints."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

_SEED = Path(__file__).resolve().parent / "data" / "iba_oar_seed.json"


def load_seed_rows() -> List[dict]:
    if not _SEED.exists():
        return []
    data = json.loads(_SEED.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def seed_iba_constraints(replace_matching: bool = True) -> Dict[str, Any]:
    """Upsert IBA seed rows. Matching = same organ + metric."""
    from app import oar_store

    rows = load_seed_rows()
    if not rows:
        return {"ok": False, "error": "Seed file missing or empty", "saved": 0}

    if not oar_store.supabase_configured():
        return {"ok": False, "error": oar_store.last_error() or "Supabase not configured", "saved": 0}

    existing = oar_store.list_constraints()
    by_key = {}
    for r in existing:
        key = ((r.get("organ") or "").strip().lower(), (r.get("metric") or "").strip().lower())
        by_key[key] = r

    saved = 0
    failed = []
    for raw in rows:
        organ = (raw.get("organ") or "").strip()
        metric = (raw.get("metric") or "").strip()
        key = (organ.lower(), metric.lower())
        row = dict(raw)
        if replace_matching and key in by_key:
            row["id"] = by_key[key].get("id") or ""
        else:
            row["id"] = ""
        # Tag source
        notes = (row.get("notes") or "").strip()
        tag = "Source: IBA Constraints Poster Rev2 05/22 (SRS/SBRT)"
        if tag not in notes:
            row["notes"] = (notes + "; " + tag).strip("; ")
        out = oar_store.upsert_constraint(row)
        if out:
            saved += 1
        else:
            failed.append(organ + " / " + metric + ": " + (oar_store.last_error() or "fail"))

    return {
        "ok": saved > 0 and not failed,
        "saved": saved,
        "total_seed": len(rows),
        "failed": failed[:10],
        "failed_count": len(failed),
        "last_error": oar_store.last_error(),
    }
