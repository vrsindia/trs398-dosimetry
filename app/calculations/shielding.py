"""Radiotherapy facility shielding estimates following the workload method of
NCRP Report No. 151 and IAEA Safety Reports Series No. 47.

Formulas:
  Primary:   B_pri = (P · d_pri²) / (W · U · T)
  Leakage:   B_L   = (P · d_L²) / (W_L · T)     with W_L = 0.001 · W
  Scatter:   B_s   = (P · d_s²) / (a · W · T) · (400 / F)

Thickness: n = −log10(B);  t = n · TVL₁

Design goals (P_week = annual / 50):
  Controlled:   5 mSv/year  → 0.1 mSv/week
  Uncontrolled: 1 mSv/year  → 0.02 mSv/week

Aid for trained staff only. Final designs require a qualified expert and the
full text of NCRP 151 and IAEA SRS No. 47 (and national regulations).
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

TVL1_CM: Dict[str, Dict[str, float]] = {
    "Co-60": {"concrete": 20.6, "lead": 4.0, "steel": 6.9, "earth": 28.0},
    "4 MV": {"concrete": 22.0, "lead": 5.4, "steel": 8.5, "earth": 30.0},
    "6 MV": {"concrete": 22.5, "lead": 5.6, "steel": 9.0, "earth": 31.0},
    "10 MV": {"concrete": 25.5, "lead": 5.7, "steel": 9.5, "earth": 34.0},
    "15 MV": {"concrete": 27.5, "lead": 5.7, "steel": 9.9, "earth": 36.0},
    "18 MV": {"concrete": 28.5, "lead": 5.7, "steel": 10.0, "earth": 37.0},
    "Ir-192": {"concrete": 14.7, "lead": 1.3, "steel": 3.8, "earth": 21.0},
    "Cs-137": {"concrete": 16.3, "lead": 2.1, "steel": 5.0, "earth": 23.0},
}

HVL_CM: Dict[str, Dict[str, float]] = {
    k: {m: max(v / 3.32, 0.1) for m, v in mats.items()}
    for k, mats in TVL1_CM.items()
}

BEAMS = list(TVL1_CM.keys())
MATERIALS = ["concrete", "lead", "steel", "earth"]

DESIGN_GOALS = {
    "controlled": {"annual_msv": 5.0, "label": "Controlled area (5 mSv/y) — NCRP 151 / SRS-47"},
    "uncontrolled": {"annual_msv": 1.0, "label": "Uncontrolled / public (1 mSv/y)"},
    "custom": {"annual_msv": None, "label": "Custom annual limit"},
}

OCCUPANCY_EXAMPLES = {
    "full": 1.0,
    "partial": 0.25,
    "occasional": 0.0625,
}

USE_FACTOR_EXAMPLES = {
    "floor": 1.0,
    "ceiling": 0.25,
    "walls": 0.25,
}

WEEKS_PER_YEAR = 50.0


def weekly_limit_msv(annual_msv: float) -> float:
    return float(annual_msv) / WEEKS_PER_YEAR


def _tvl(beam: str, material: str, tvl_override: Optional[float] = None) -> float:
    if tvl_override is not None and tvl_override > 0:
        return float(tvl_override)
    beam = beam if beam in TVL1_CM else "6 MV"
    material = material if material in MATERIALS else "concrete"
    return float(TVL1_CM[beam][material])


def _hvl(beam: str, material: str) -> float:
    beam = beam if beam in HVL_CM else "6 MV"
    material = material if material in MATERIALS else "concrete"
    return float(HVL_CM[beam][material])


def transmission_to_thickness(
    B: float,
    *,
    beam: str = "6 MV",
    material: str = "concrete",
    tvl_cm: Optional[float] = None,
) -> Dict[str, Any]:
    B = max(min(float(B), 1.0), 1e-15)
    tvl = _tvl(beam, material, tvl_cm)
    n = -math.log10(B)
    t_cm = n * tvl
    return {
        "transmission_B": B,
        "n_tvl": n,
        "tvl_cm": tvl,
        "thickness_cm": t_cm,
        "thickness_mm": t_cm * 10.0,
        "beam": beam,
        "material": material,
    }


def primary_barrier(
    *,
    workload_gy_week: float,
    distance_m: float,
    use_factor: float = 1.0,
    occupancy: float = 1.0,
    annual_limit_msv: float = 5.0,
    beam: str = "6 MV",
    material: str = "concrete",
    tvl_cm: Optional[float] = None,
) -> Dict[str, Any]:
    W = max(float(workload_gy_week), 0.0)
    d = max(float(distance_m), 0.01)
    U = max(float(use_factor), 0.0)
    T = max(float(occupancy), 0.0)
    P_msv_w = weekly_limit_msv(annual_limit_msv)
    P_gy_w = P_msv_w * 0.001

    denom = W * U * T
    if denom <= 0:
        B = 1.0
    else:
        B = (P_gy_w * d * d) / denom
        B = max(min(B, 1.0), 1e-15)

    th = transmission_to_thickness(B, beam=beam, material=material, tvl_cm=tvl_cm)
    return {
        "mode": "primary",
        "reference": "NCRP Report No. 151; IAEA Safety Reports Series No. 47",
        "formula": "B_pri = (P · d²) / (W · U · T)",
        "workload_gy_week": W,
        "distance_m": d,
        "use_factor": U,
        "occupancy": T,
        "annual_limit_msv": float(annual_limit_msv),
        "weekly_limit_msv": P_msv_w,
        "weekly_limit_gy": P_gy_w,
        **th,
        "notes": (
            "Primary barrier workload method (NCRP 151 / IAEA SRS No. 47). "
            "Use tabulated TVLs from those reports or measured data for final design."
        ),
    }


def leakage_barrier(
    *,
    workload_gy_week: float,
    distance_m: float,
    occupancy: float = 1.0,
    annual_limit_msv: float = 1.0,
    leakage_fraction: float = 0.001,
    beam: str = "6 MV",
    material: str = "concrete",
    tvl_cm: Optional[float] = None,
) -> Dict[str, Any]:
    W = max(float(workload_gy_week), 0.0)
    d = max(float(distance_m), 0.01)
    T = max(float(occupancy), 0.0)
    f_L = max(float(leakage_fraction), 0.0)
    W_L = W * f_L
    P_msv_w = weekly_limit_msv(annual_limit_msv)
    P_gy_w = P_msv_w * 0.001

    denom = W_L * T
    B = 1.0 if denom <= 0 else max(min((P_gy_w * d * d) / denom, 1.0), 1e-15)
    th = transmission_to_thickness(B, beam=beam, material=material, tvl_cm=tvl_cm)
    return {
        "mode": "leakage",
        "reference": "NCRP Report No. 151 (leakage secondary); IAEA SRS No. 47",
        "formula": "B_L = (P · d_L²) / (W_L · T),  W_L = 0.001 · W",
        "workload_gy_week": W,
        "workload_leakage_gy_week": W_L,
        "leakage_fraction": f_L,
        "distance_m": d,
        "occupancy": T,
        "annual_limit_msv": float(annual_limit_msv),
        "weekly_limit_msv": P_msv_w,
        **th,
        "notes": (
            "Default leakage fraction 0.1% of primary (typical linac specification in NCRP 151). "
            "Combine with scatter using the secondary combination rule."
        ),
    }


def scatter_barrier(
    *,
    workload_gy_week: float,
    distance_m: float,
    occupancy: float = 1.0,
    annual_limit_msv: float = 1.0,
    scatter_fraction: float = 0.001,
    field_area_cm2: float = 400.0,
    beam: str = "6 MV",
    material: str = "concrete",
    tvl_cm: Optional[float] = None,
) -> Dict[str, Any]:
    W = max(float(workload_gy_week), 0.0)
    d = max(float(distance_m), 0.01)
    T = max(float(occupancy), 0.0)
    a = max(float(scatter_fraction), 0.0)
    F = max(float(field_area_cm2), 1.0)
    P_msv_w = weekly_limit_msv(annual_limit_msv)
    P_gy_w = P_msv_w * 0.001

    denom = a * W * T
    if denom <= 0:
        B = 1.0
    else:
        B = (P_gy_w * d * d) / denom * (400.0 / F)
        B = max(min(B, 1.0), 1e-15)

    th = transmission_to_thickness(B, beam=beam, material=material, tvl_cm=tvl_cm)
    return {
        "mode": "scatter",
        "reference": "NCRP Report No. 151 (patient scatter); IAEA SRS No. 47",
        "formula": "B_s = (P · d_s²)/(a · W · T) · (400/F)",
        "workload_gy_week": W,
        "distance_m": d,
        "occupancy": T,
        "scatter_fraction": a,
        "field_area_cm2": F,
        "annual_limit_msv": float(annual_limit_msv),
        "weekly_limit_msv": P_msv_w,
        **th,
        "notes": (
            "Scatter fraction a is energy- and angle-dependent (NCRP 151 tables). "
            "Replace the default a with the value for your geometry."
        ),
    }


def combine_secondary(
    scatter: Dict[str, Any],
    leakage: Dict[str, Any],
    *,
    beam: str = "6 MV",
    material: str = "concrete",
) -> Dict[str, Any]:
    ts = float(scatter.get("thickness_cm") or 0)
    tl = float(leakage.get("thickness_cm") or 0)
    hvl = _hvl(beam, material)
    ratio = min(ts, tl) / max(max(ts, tl), 1e-9)
    if ratio >= 0.7:
        t = max(ts, tl) + hvl
        rule = "Larger thickness + 1 HVL (scatter and leakage barriers similar — NCRP 151)"
    else:
        t = max(ts, tl)
        rule = "Larger of scatter and leakage thicknesses (NCRP 151)"
    return {
        "mode": "secondary_combined",
        "reference": "NCRP Report No. 151 secondary barrier combination",
        "scatter_thickness_cm": ts,
        "leakage_thickness_cm": tl,
        "hvl_cm": hvl,
        "thickness_cm": t,
        "thickness_mm": t * 10.0,
        "rule": rule,
        "beam": beam,
        "material": material,
        "transmission_B": min(
            float(scatter.get("transmission_B") or 1),
            float(leakage.get("transmission_B") or 1),
        ),
        "n_tvl": -math.log10(
            max(
                min(
                    float(scatter.get("transmission_B") or 1),
                    float(leakage.get("transmission_B") or 1),
                ),
                1e-15,
            )
        ),
        "tvl_cm": _tvl(beam, material),
        "notes": (
            "NCRP 151: if required scatter and leakage barriers are comparable, "
            "add one HVL to the larger; otherwise use the larger alone."
        ),
    }
