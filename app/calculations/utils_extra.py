"""
Extra utility calculators:
- Equivalent square field
- MU (photon / electron) simple estimates
- Units converter
- Isotope half-lives
- OAR constraints library (load/save via Supabase only)
"""
from __future__ import annotations
from typing import Dict, List, Optional, Any
import math

ISOTOPES: Dict[str, dict] = {
    "Ir-192": {"half_life_days": 73.83, "unit": "days", "use": "HDR brachytherapy"},
    "Co-60": {"half_life_days": 1925.2, "unit": "days", "use": "Teletherapy / HDR"},
    "Cs-137": {"half_life_days": 11019.0, "unit": "days", "use": "LDR / calibration"},
    "I-125": {"half_life_days": 59.4, "unit": "days", "use": "LDR seeds"},
    "Pd-103": {"half_life_days": 16.99, "unit": "days", "use": "LDR seeds"},
    "Au-198": {"half_life_days": 2.70, "unit": "days", "use": "LDR seeds"},
    "Ra-226": {"half_life_days": 584400.0, "unit": "days", "use": "Historical"},
    "Sr-90": {"half_life_days": 10512.0, "unit": "days", "use": "Ophthalmic / beta"},
    "Y-90": {"half_life_days": 2.67, "unit": "days", "use": "Radioembolisation"},
    "I-131": {"half_life_days": 8.02, "unit": "days", "use": "Thyroid"},
    "Tc-99m": {"half_life_days": 0.2504, "unit": "days", "use": "Diagnostic"},
    "F-18": {"half_life_days": 0.076, "unit": "days", "use": "PET"},
}


def decay_activity(a0: float, half_life_days: float, elapsed_days: float) -> dict:
    if half_life_days <= 0:
        raise ValueError("Half-life must be positive.")
    factor = math.exp(-math.log(2) * elapsed_days / half_life_days)
    return {
        "a0": a0,
        "half_life_days": half_life_days,
        "elapsed_days": elapsed_days,
        "activity": a0 * factor,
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
        "factors_product": product,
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
        "factors_product": product,
        "mu": mu,
    }


UNIT_GROUPS = {
    "dose": {"Gy": 1.0, "cGy": 0.01, "mGy": 0.001, "rad": 0.01},
    "activity": {
        "Bq": 1.0, "kBq": 1e3, "MBq": 1e6, "GBq": 1e9,
        "Ci": 3.7e10, "mCi": 3.7e7, "uCi": 3.7e4,
    },
    "length": {"m": 1.0, "cm": 0.01, "mm": 0.001},
}


def convert_unit(value: float, from_unit: str, to_unit: str, group: str) -> dict:
    g = UNIT_GROUPS.get(group)
    if not g:
        raise ValueError("Unknown unit group")
    if from_unit not in g or to_unit not in g:
        raise ValueError("Unknown unit")
    base = float(value) * g[from_unit]
    out = base / g[to_unit]
    return {"value": float(value), "from": from_unit, "to": to_unit, "result": out, "group": group}


# ---------- OAR constraints (Supabase only) ----------

FX_SCHEMES = (
    ("conventional_gy", "Conventional"),
    ("fx1_gy", "1 fraction"),
    ("fx2_gy", "2 fractions"),
    ("fx3_gy", "3 fractions"),
    ("fx5_gy", "5 fractions"),
)


def _opt_float(v) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load_constraints() -> List[dict]:
    """Load OAR constraints from Supabase only. No hardcoded clinical data."""
    try:
        from app.oar_store import list_constraints
        return list_constraints()
    except Exception as e:
        print("load_constraints:", e)
        return []


def save_constraints(rows: List[dict]) -> None:
    """Persist full list by upserting each row to Supabase."""
    try:
        from app.oar_store import replace_all
        replace_all(rows or [])
    except Exception as e:
        print("save_constraints:", e)
        raise


def constraint_from_form(
    organ: str,
    endpoint: str = "",
    metric: str = "Dmax",
    conventional_gy=None,
    fx1_gy=None,
    fx2_gy=None,
    fx3_gy=None,
    fx5_gy=None,
    notes: str = "",
    id: str = "",
) -> dict:
    try:
        from app.oar_store import normalize_row
        return normalize_row({
            "id": id or "",
            "organ": organ,
            "endpoint": endpoint,
            "metric": metric,
            "conventional_gy": conventional_gy,
            "fx1_gy": fx1_gy,
            "fx2_gy": fx2_gy,
            "fx3_gy": fx3_gy,
            "fx5_gy": fx5_gy,
            "notes": notes,
        })
    except Exception:
        return {
            "id": id or "",
            "organ": organ or "",
            "endpoint": endpoint or "",
            "metric": metric or "Dmax",
            "conventional_gy": _opt_float(conventional_gy),
            "fx1_gy": _opt_float(fx1_gy),
            "fx2_gy": _opt_float(fx2_gy),
            "fx3_gy": _opt_float(fx3_gy),
            "fx5_gy": _opt_float(fx5_gy),
            "notes": notes or "",
        }
