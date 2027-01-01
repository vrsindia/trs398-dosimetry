"""Radiotherapy facility shielding estimates following the workload method of
NCRP Report No. 151 and IAEA Safety Reports Series No. 47.

Formulas implemented (primary / leakage / scatter barrier transmission):

  Primary:   B_pri = (P · d_pri²) / (W · U · T)
  Leakage:   B_L   = (P · d_L²) / (W_L · T)     with W_L = 0.001 · W  (0.1% leakage)
  Scatter:   B_s   = (P · d_s²) / (a · W · T) · (400 / F)

Thickness from transmission uses tenth-value layers (TVL):
  n = −log10(B);   t = n · TVL₁  (first TVL; equilibrium TVL optional).

Design goals (weekly P = annual / 50 weeks):
  Controlled area:   5 mSv/year  → 0.1 mSv/week
  Uncontrolled area: 1 mSv/year  → 0.02 mSv/week

This module is a calculation aid for trained staff. Final designs must be signed
off by a qualified expert using the full recommendations of NCRP 151 and
IAEA SRS No. 47 (and national regulations). Approximate TVL values are provided
for planning estimates only.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

# Approximate primary broad-beam TVL₁ (cm) for common barriers — planning estimates.
# Users should replace with values from NCRP 151 / manufacturer / measurement.
TVL1_CM: Dict[str, Dict[str, float]] = {
    "Co-60": {
        "concrete": 20.6, "lead": 4.0, "steel": 6.9, "earth": 28.0,
    },
    "4 MV": {
        "concrete": 22.0, "lead": 5.4, "steel": 8.5, "earth": 30.0,
    },
    "6 MV": {
        "concrete": 22.5, "lead": 5.6, "steel": 9.0, "earth": 31.0,
    },
    "10 MV": {
        "concrete": 25.5, "lead": 5.7, "steel": 9.5, "earth": 34.0,
    },
    "15 MV": {
        "concrete": 27.5, "lead": 5.7, "steel": 9.9, "earth": 36.0,
    },
    "18 MV": {
        "concrete": 28.5, "lead": 5.7, "steel": 10.0, "earth": 37.0,
    },
    "Ir-192": {
        "concrete": 14.7, "lead": 1.3, "steel": 3.8, "earth": 21.0,
    },
    "Cs-137": {
        "concrete": 16.3, "lead": 2.1, "steel": 5.0, "earth": 23.0,
    },
}

# Typical first HVL (cm) for optional “add one HVL” when B_s ≈ B_L (NCRP practice)
HVL_CM: Dict[str, Dict[str, float]] = {
    k: {m: max(v / 3.32, 0.1) for m, v in mats.items()}  # TVL ≈ 3.32 HVL for exponential
    for k, mats in TVL1_CM.items()
}

BEAMS = list(TVL1_CM.keys())
MATERIALS = ["concrete", "lead", "steel", "earth"]

# NCRP 151 / IAEA SRS-47 style design goals (mSv/year)
DESIGN_GOALS = {
    "controlled": {"annual_msv": 5.0, "label": "Controlled (5 mSv/y)"},
    "uncontrolled": {"annual_msv": 1.0, "label": "Uncontrolled / public (1 mSv/y)"},
    "custom": {"annual_msv": None, "label": "Custom annual limit"},
}

# Example occupancy factors T (NCRP 151 Table 3.1 style — illustrative)
OCCUPANCY_EXAMPLES = {
    "full": 1.0,
    "partial": 1.0 / 4.0,
    "occasional": 1.0 / 16.0,
}

# Example use factors U for primary barriers
USE_FACTOR_EXAMPLES = {
    "floor": 1.0,
    "ceiling": 0.25–0.5 if False else 0.25,  # noqa — fixed below
    "walls": 0.25,
}
USE_FACTOR_EXAMPLES = {
    "floor": 1.0,
    "ceiling": 0.25,
    "walls": 0.25,
}

WEEKS_PER_YEAR = 50.0  # conventional conversion annual → weekly design goal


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
) -> Dict[str, float]:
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
    """NCRP 151 / IAEA SRS-47 primary barrier transmission and thickness.

    B_pri = (P · d²) / (W · U · T)
    P in Gy/week with 1 mSv treated as 0.001 Gy for photons (conservative planning).
    W = weekly workload at 1 m (Gy/week).
    """
    W = max(float(workload_gy_week), 0.0)
    d = max(float(distance_m), 0.01)
    U = max(float(use_factor), 0.0)
    T = max(float(occupancy), 0.0)
    P_msv_w = weekly_limit_msv(annual_limit_msv)
    P_gy_w = P_msv_w * 0.001  # 1 mSv ≈ 1 mGy for x/γ planning

    denom = W * U * T
    if denom <= 0:
        B = 1.0
    else:
        B = (P_gy_w * d * d) / denom
        B = max(min(B, 1.0), 1e-15)

    th = transmission_to_thickness(B, beam=beam, material=material, tvl_cm=tvl_cm)
    return {
        "mode": "primary",
        "reference": "NCRP 151 §4 / IAEA SRS No. 47 (workload method)",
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
            "Primary barrier per NCRP Report No. 151 and IAEA Safety Reports Series No. 47. "
            "Replace library TVLs with values from the reports / local data for final design."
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
    """Leakage secondary barrier. NCRP 151 assumes head leakage ≤ 0.1% of primary.

    W_L = leakage_fraction · W
    B_L = (P · d_L²) / (W_L · T)
    """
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
        "reference": "NCRP 151 secondary (leakage) / IAEA SRS No. 47",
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
            "Linac head leakage taken as 0.1% of primary workload unless overridden. "
            "IAEA SRS No. 47 and NCRP 151 require leakage and scatter to be considered together."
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
    """Patient-scatter secondary barrier (NCRP 151 form).

    B_s = (P · d_s²) / (a · W · T) · (400 / F)
    a = scatter fraction at 1 m; F = field area at mid-scatter (cm²).
    """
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
        "reference": "NCRP 151 scatter barrier / IAEA SRS No. 47",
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
            "Scatter fraction a depends on beam energy and angle (see NCRP 151 tables). "
            "Default a=0.001 is only a placeholder — replace with tabulated a for the geometry."
        ),
    }


def combine_secondary(
    scatter: Dict[str, Any],
    leakage: Dict[str, Any],
    *,
    beam: str = "6 MV",
    material: str = "concrete",
) -> Dict[str, Any]:
    """NCRP guidance: if thicknesses are similar, use the larger and add one HVL;
otherwise use the larger thickness.
    """
    ts = float(scatter.get("thickness_cm") or 0)
    tl = float(leakage.get("thickness_cm") or 0)
    hvl = _hvl(beam, material)
    ratio = min(ts, tl) / max(max(ts, tl), 1e-9)
    if ratio >= 0.7:  # similar
        t = max(ts, tl) + hvl
        rule = "larger + 1 HVL (scatter and leakage barriers similar)"
    else:
        t = max(ts, tl)
        rule = "larger of scatter and leakage thicknesses"
    return {
        "mode": "secondary_combined",
        "reference": "NCRP 151 secondary barrier combination rule",
        "scatter_thickness_cm": ts,
        "leakage_thickness_cm": tl,
        "hvl_cm": hvl,
        "thickness_cm": t,
        "thickness_mm": t * 10.0,
        "rule": rule,
        "beam": beam,
        "material": material,
        "notes": (
            "Combination rule from NCRP 151: when required scatter and leakage barriers "
            "are comparable, add one HVL to the larger; otherwise take the larger alone."
        ),
    }
