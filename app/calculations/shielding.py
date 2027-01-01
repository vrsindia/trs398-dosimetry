"""Radiotherapy facility shielding estimates — NCRP Report No. 151 &
IAEA Safety Reports Series No. 47 workload method.

Primary:   B_pri = (P · d²) / (W · U · T)
Leakage:   B_L   = (P · d_L²) / (W_L · T),  W_L = 0.001 · W
Scatter:   B_s   = (P · d_s²) / (a · W · T) · (400 / F)

Workload (Gy/week at 1 m):
  W = D_iso · N_frac · N_pat · N_days · f_other
  (or enter W directly).

Design goals: weekly P = annual_mSv / 50.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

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
    "controlled": {"annual_msv": 5.0, "label": "Controlled area (5 mSv/y)"},
    "uncontrolled": {"annual_msv": 1.0, "label": "Uncontrolled / public (1 mSv/y)"},
    "custom": {"annual_msv": None, "label": "Custom annual limit"},
}

# NCRP 151–style use factors U (primary barrier orientation)
USE_FACTOR_OPTIONS: List[Tuple[str, float, str]] = [
    ("1.0", 1.0, "Floor (U = 1)"),
    ("0.5", 0.5, "Ceiling (U = 0.5)"),
    ("0.25", 0.25, "Walls — typical (U = 0.25)"),
    ("0.2", 0.2, "Walls — low use (U = 0.2)"),
    ("0.125", 0.125, "Rare orientation (U = 1/8)"),
    ("custom", 0.0, "Custom value…"),
]

# NCRP 151 Table 3.1 style occupancy factors T
OCCUPANCY_OPTIONS: List[Tuple[str, float, str]] = [
    ("1", 1.0, "Full occupancy (T = 1) — offices, nursing stations, staff rooms"),
    ("0.5", 0.5, "Partial — adjacent treatment / corridors with desks (T = 1/2)"),
    ("0.25", 0.25, "Partial — corridors, rest rooms (T = 1/4)"),
    ("0.125", 0.125, "Occasional — stairways, unattended waiting (T = 1/8)"),
    ("0.0625", 0.0625, "Occasional — outdoor areas, parking (T = 1/16)"),
    ("0.05", 0.05, "Very low — unattended elevators, parking (T ≈ 1/20)"),
    ("custom", 0.0, "Custom value…"),
]

# Representative patient-scatter fractions a at 1 m (order-of-magnitude;
# replace with NCRP 151 tabulated a for energy & angle)
SCATTER_OPTIONS: List[Tuple[str, float, str]] = [
    ("0.0005", 0.0005, "a = 5×10⁻⁴ (low scatter / favourable angle)"),
    ("0.001", 0.001, "a = 1×10⁻³ (typical planning default)"),
    ("0.002", 0.002, "a = 2×10⁻³"),
    ("0.005", 0.005, "a = 5×10⁻³ (higher scatter)"),
    ("0.01", 0.01, "a = 1×10⁻² (conservative)"),
    ("custom", 0.0, "Custom value…"),
]

LEAKAGE_OPTIONS: List[Tuple[str, float, str]] = [
    ("0.001", 0.001, "0.1% of primary (NCRP 151 typical linac)"),
    ("0.0005", 0.0005, "0.05% of primary"),
    ("0.002", 0.002, "0.2% of primary (conservative)"),
    ("custom", 0.0, "Custom value…"),
]

FIELD_AREA_OPTIONS: List[Tuple[str, float, str]] = [
    ("100", 100.0, "10 × 10 cm² (F = 100)"),
    ("400", 400.0, "20 × 20 cm² (F = 400) — reference"),
    ("900", 900.0, "30 × 30 cm² (F = 900)"),
    ("custom", 0.0, "Custom area…"),
]

WEEKS_PER_YEAR = 50.0


def weekly_limit_msv(annual_msv: float) -> float:
    return float(annual_msv) / WEEKS_PER_YEAR


def workload_gy_week(
    *,
    dose_per_fraction_gy: float,
    fractions_per_patient: float = 1.0,
    patients_per_day: float = 1.0,
    days_per_week: float = 5.0,
    other_factor: float = 1.0,
) -> Dict[str, Any]:
    """Weekly workload at isocentre / 1 m (Gy/week).

    W = D_frac · N_frac · N_pat · N_days · f_other
    Matches the structure used with NCRP 151 / IAEA SRS-47 workload method.
    """
    D = max(float(dose_per_fraction_gy), 0.0)
    nf = max(float(fractions_per_patient), 0.0)
    np_ = max(float(patients_per_day), 0.0)
    nd = max(float(days_per_week), 0.0)
    fo = max(float(other_factor), 0.0)
    W = D * nf * np_ * nd * fo
    return {
        "dose_per_fraction_gy": D,
        "fractions_per_patient": nf,
        "patients_per_day": np_,
        "days_per_week": nd,
        "other_factor": fo,
        "workload_gy_week": W,
        "formula": "W = D_frac · N_frac · N_pat · N_days · f_other",
        "reference": "NCRP 151 / IAEA SRS No. 47 workload definition",
        "notes": (
            "W is the absorbed dose workload at 1 m (Gy/week). "
            "Include IMRT/VMAT MU factors in f_other if required by local protocol."
        ),
    }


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
    B = 1.0 if denom <= 0 else max(min((P_gy_w * d * d) / denom, 1.0), 1e-15)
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
            "Primary barrier (NCRP 151 / IAEA SRS No. 47). "
            "Replace library TVLs with report or measured values for final design."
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
        "reference": "NCRP Report No. 151 (leakage); IAEA SRS No. 47",
        "formula": "B_L = (P · d_L²) / (W_L · T),  W_L = 0.001 · W",
        "workload_gy_week": W,
        "workload_leakage_gy_week": W_L,
        "leakage_fraction": f_L,
        "distance_m": d,
        "occupancy": T,
        "annual_limit_msv": float(annual_limit_msv),
        "weekly_limit_msv": P_msv_w,
        **th,
        "notes": "Default leakage 0.1% of primary (NCRP 151 typical linac).",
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
        "reference": "NCRP Report No. 151 (scatter); IAEA SRS No. 47",
        "formula": "B_s = (P · d_s²)/(a · W · T) · (400/F)",
        "workload_gy_week": W,
        "distance_m": d,
        "occupancy": T,
        "scatter_fraction": a,
        "field_area_cm2": F,
        "annual_limit_msv": float(annual_limit_msv),
        "weekly_limit_msv": P_msv_w,
        **th,
        "notes": "Use NCRP 151 tabulated scatter fractions a for energy and angle when available.",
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
        rule = "Larger thickness + 1 HVL (barriers similar — NCRP 151)"
    else:
        t = max(ts, tl)
        rule = "Larger of scatter and leakage thicknesses (NCRP 151)"
    Bs = float(scatter.get("transmission_B") or 1)
    Bl = float(leakage.get("transmission_B") or 1)
    Bmin = min(Bs, Bl)
    return {
        "mode": "secondary_combined",
        "reference": "NCRP Report No. 151 secondary combination rule",
        "scatter_thickness_cm": ts,
        "leakage_thickness_cm": tl,
        "hvl_cm": hvl,
        "thickness_cm": t,
        "thickness_mm": t * 10.0,
        "rule": rule,
        "beam": beam,
        "material": material,
        "transmission_B": Bmin,
        "n_tvl": -math.log10(max(Bmin, 1e-15)),
        "tvl_cm": _tvl(beam, material),
        "notes": (
            "NCRP 151: if scatter and leakage barriers are comparable, "
            "add one HVL to the larger; otherwise use the larger alone."
        ),
    }
