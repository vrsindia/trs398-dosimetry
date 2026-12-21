"""Extra clinical calculators used by utility routes."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

# Clinical half-lives (days) — used by Source activity dropdown
ISOTOPES: Dict[str, dict] = {
    "Ir-192": {"half_life_days": 73.83, "unit": "days", "use": "HDR brachytherapy"},
    "Co-60": {"half_life_days": 1925.2, "unit": "days", "use": "Teletherapy / HDR"},
    "Cs-137": {"half_life_days": 11019.0, "unit": "days", "use": "LDR / calibration"},
    "I-125": {"half_life_days": 59.49, "unit": "days", "use": "LDR seeds"},
    "Pd-103": {"half_life_days": 16.991, "unit": "days", "use": "LDR seeds"},
    "Au-198": {"half_life_days": 2.6947, "unit": "days", "use": "LDR seeds"},
    "Ra-226": {"half_life_days": 584400.0, "unit": "days", "use": "Historical"},
    "Sr-90": {"half_life_days": 10512.0, "unit": "days", "use": "Ophthalmic / beta"},
    "Y-90": {"half_life_days": 2.67, "unit": "days", "use": "Radioembolisation"},
    "I-131": {"half_life_days": 8.0233, "unit": "days", "use": "Thyroid"},
    "Tc-99m": {"half_life_days": 0.2503, "unit": "days", "use": "Diagnostic"},
    "F-18": {"half_life_days": 0.0762, "unit": "days", "use": "PET"},
    "Ru-106": {"half_life_days": 371.8, "unit": "days", "use": "Ophthalmic"},
    "P-32": {"half_life_days": 14.268, "unit": "days", "use": "Therapy"},
    "Sm-153": {"half_life_days": 1.9285, "unit": "days", "use": "Therapy"},
    "Lu-177": {"half_life_days": 6.647, "unit": "days", "use": "Therapy"},
    "Ra-223": {"half_life_days": 11.43, "unit": "days", "use": "Alpha therapy"},
    "Ac-225": {"half_life_days": 9.92, "unit": "days", "use": "Alpha therapy"},
    "Am-241": {"half_life_days": 157950.0, "unit": "days", "use": "Calibration"},
    "Cf-252": {"half_life_days": 966.2, "unit": "days", "use": "Neutron source"},
}


def decay_activity(a0: float, half_life_days: float, elapsed_days: float) -> dict:
    if half_life_days <= 0:
        raise ValueError("Half-life must be positive.")
    factor = math.exp(-math.log(2) * float(elapsed_days) / float(half_life_days))
    return {
        "a0": float(a0),
        "half_life_days": float(half_life_days),
        "elapsed_days": float(elapsed_days),
        "activity": float(a0) * factor,
        "decay_factor": factor,
    }


def equivalent_square(length: float, width: float) -> dict:
    L, W = float(length), float(width)
    if L <= 0 or W <= 0:
        raise ValueError("Length and width must be positive.")
    eq = 2.0 * L * W / (L + W)
    return {"length": L, "width": W, "eq_square": eq, "area": L * W, "perimeter": 2 * (L + W)}


def equivalent_square_circular(diameter: float) -> dict:
    d = float(diameter)
    if d <= 0:
        raise ValueError("Diameter must be positive.")
    eq = d * math.sqrt(math.pi / 4.0)
    return {"diameter": d, "eq_square": eq, "area": math.pi * (d / 2) ** 2}


def mu_photon_ssd(
    dose_cgy: float, output_cgy_mu: float, sc: float = 1.0, sp: float = 1.0,
    tmr_or_pdd: float = 1.0, sad_factor: float = 1.0, wedge: float = 1.0,
    tray: float = 1.0, other: float = 1.0,
) -> dict:
    o = float(output_cgy_mu)
    if o <= 0:
        raise ValueError("Output must be positive.")
    product = sc * sp * tmr_or_pdd * sad_factor * wedge * tray * other
    if product <= 0:
        raise ValueError("Product of factors must be positive.")
    mu = float(dose_cgy) / (o * product)
    return {
        "dose_cgy": float(dose_cgy),
        "output_cgy_mu": o,
        "sc": sc, "sp": sp, "tmr_or_pdd": tmr_or_pdd,
        "sad_factor": sad_factor, "wedge": wedge, "tray": tray, "other": other,
        "mu": mu,
    }


def mu_electron(
    dose_cgy: float, output_cgy_mu: float, cutout: float = 1.0,
    insert: float = 1.0, other: float = 1.0,
) -> dict:
    o = float(output_cgy_mu)
    if o <= 0:
        raise ValueError("Output must be positive.")
    product = cutout * insert * other
    if product <= 0:
        raise ValueError("Product of factors must be positive.")
    mu = float(dose_cgy) / (o * product)
    return {
        "dose_cgy": float(dose_cgy),
        "output_cgy_mu": o,
        "cutout": cutout, "insert": insert, "other": other,
        "mu": mu,
    }


def constraint_from_form(data: dict) -> dict:
    """Normalize OAR constraint form fields for oar_store."""
    import json

    def _f(key):
        v = data.get(key)
        if v is None or str(v).strip() == "":
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    row = {
        "id": (data.get("id") or "").strip(),
        "organ": (data.get("organ") or "").strip(),
        "endpoint": (data.get("endpoint") or "").strip(),
        "metric": (data.get("metric") or "Dmax").strip() or "Dmax",
        "notes": (data.get("notes") or "").strip(),
        "ref_title": (data.get("ref_title") or "").strip(),
        "ref_authors": (data.get("ref_authors") or "").strip(),
        "ref_year": (data.get("ref_year") or "").strip(),
        "ref_doi": (data.get("ref_doi") or "").strip(),
        "ref_url": (data.get("ref_url") or "").strip(),
        "ref_citation": (data.get("ref_citation") or "").strip(),
    }
    for fx in ("conventional", "fx1", "fx2", "fx3", "fx5"):
        row["%s_mandatory_gy" % fx] = _f("%s_mandatory_gy" % fx)
        row["%s_optional_gy" % fx] = _f("%s_optional_gy" % fx)

    refs = data.get("references")
    if isinstance(refs, list):
        row["references"] = refs
        row["references_json"] = json.dumps(refs)
    else:
        raw = (data.get("references_json") or "").strip()
        if raw:
            try:
                row["references"] = json.loads(raw)
                row["references_json"] = raw
            except Exception:
                row["references"] = []
                row["references_json"] = "[]"
        else:
            row["references"] = []
            row["references_json"] = "[]"
    return row
