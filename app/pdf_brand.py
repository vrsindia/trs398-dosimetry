"""Shared PDF header/footer from department settings."""
from __future__ import annotations

from typing import Any, Optional


def get_dept() -> Any:
    try:
        from app.db import use_db
        from app import repo
        if use_db():
            return repo.get_department()
    except Exception:
        pass
    try:
        from app.models import get_department
        return get_department()
    except Exception:
        return None


def dept_lines(dept=None) -> dict:
    d = dept or get_dept()
    if not d:
        return {
            "hospital": "",
            "name": "",
            "address": "",
            "footer": 'DOSE pro · Project "GARUDA" · VRS DOSIMETRY SOLUTIONS',
            "signature": "Physicist signature: ______________________",
            "protocol": "Protocol: institutional / TRS-398",
            "logo_url": "",
        }
    hospital = getattr(d, "hospital", None) or (d.get("hospital") if isinstance(d, dict) else "") or ""
    name = getattr(d, "name", None) or (d.get("name") if isinstance(d, dict) else "") or ""
    address = getattr(d, "address", None) or (d.get("address") if isinstance(d, dict) else "") or ""
    logo = getattr(d, "logo_url", None) or (d.get("logo_url") if isinstance(d, dict) else "") or ""
    return {
        "hospital": hospital,
        "name": name,
        "address": address,
        "footer": 'DOSE pro · Project "GARUDA" · VRS DOSIMETRY SOLUTIONS',
        "signature": "Physicist signature: ______________________    Date: __________",
        "protocol": "Reference: TRS-398 / institutional protocol",
        "logo_url": logo,
    }
