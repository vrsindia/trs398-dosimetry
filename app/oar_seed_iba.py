"""Removed: IBA poster PDF seed no longer used."""
from __future__ import annotations
from typing import Any, Dict


def load_seed_rows():
    return []


def seed_iba_constraints(replace_matching: bool = True) -> Dict[str, Any]:
    return {
        "ok": False,
        "error": "IBA poster seed has been removed",
        "saved": 0,
        "total_seed": 0,
    }
