"""Simplified radiotherapy shielding estimates (educational / preliminary design).
Not a substitute for a qualified expert shielding report (NCRP 151 / local regs).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

# Approximate broad-beam TVLs (cm) for primary barriers — order-of-magnitude library
# Sources: typical textbook / NCRP-style values for planning estimates only
TVL_CM: Dict[str, Dict[str, float]] = {
    "Co-60": {"concrete": 20.6, "lead": 4.0, "steel": 7.0, "earth": 28.0},
    "6 MV": {"concrete": 22.5, "lead": 5.6, "steel": 9.0, "earth": 30.0},
    "10 MV": {"concrete": 25.0, "lead": 5.8, "steel": 9.5, "earth": 33.0},
    "15 MV": {"concrete": 27.0, "lead": 5.7, "steel": 9.8, "earth": 35.0},
    "18 MV": {"concrete": 28.0, "lead": 5.7, "steel": 10.0, "earth": 36.0},
    "Ir-192": {"concrete": 15.0, "lead": 1.5, "steel": 4.0, "earth": 22.0},
    "Cs-137": {"concrete": 16.0, "lead": 2.1, "steel": 5.0, "earth": 24.0},
}

BEAMS = list(TVL_CM.keys())
MATERIALS = ["concrete", "lead", "steel", "earth"]

# Weekly dose limits (mSv/week) — configurable presets
LIMIT_PRESETS = {
    "controlled": 0.1,      # ~5 mSv/y style weekly share (illustrative)
    "public": 0.02,         # tighter public area
    "custom": None,
}


def _f(v, default=None) -> Optional[float]:
    if v is None or v == "":
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def primary_barrier(
    *,
    workload_gy_week: float,
    distance_m: float,
    use_factor: float = 1.0,
    occupancy: float = 1.0,
    limit_msv_week: float = 0.1,
    beam: str = "6 MV",
    material: str = "concrete",
    tvl_cm: Optional[float] = None,
) -> Dict[str, Any]:
    """Required transmission B and barrier thickness from TVLs.

    Uses B = (P * d^2) / (W * U * T) with W in Gy/week at 1 m,
    P in Gy/week (from mSv/week assuming 1 mSv ≈ 1 mGy for photons — illustrative).
    """
    W = max(float(workload_gy_week), 0.0)
    d = max(float(distance_m), 0.01)
    U = max(float(use_factor), 0.0)
    T = max(float(occupancy), 0.0)
    P_mSv = max(float(limit_msv_week), 1e-12)
    # Illustrative: treat 1 mSv ≈ 0.001 Gy for photons at shielding level
    P_gy = P_mSv * 0.001

    denom = W * U * T
    if denom <= 0:
        B = 1.0
    else:
        B = (P_gy * d * d) / denom
        B = max(min(B, 1.0), 1e-12)

    beam = beam if beam in TVL_CM else "6 MV"
    material = material if material in MATERIALS else "concrete"
    tvl = float(tvl_cm) if tvl_cm not in (None, "") else float(TVL_CM[beam][material])

    # number of TVLs: B = 10^(-n) → n = -log10(B)
    n_tvl = -math.log10(B)
    thickness_cm = n_tvl * tvl

    return {
        "workload_gy_week": W,
        "distance_m": d,
        "use_factor": U,
        "occupancy": T,
        "limit_msv_week": P_mSv,
        "limit_gy_week": P_gy,
        "beam": beam,
        "material": material,
        "tvl_cm": tvl,
        "transmission_B": B,
        "n_tvl": n_tvl,
        "thickness_cm": thickness_cm,
        "thickness_mm": thickness_cm * 10.0,
        "notes": (
            "Preliminary estimate only. Use NCRP 151 / local regulations and a qualified expert "
            "for final barrier design. TVLs are approximate broad-beam values."
        ),
    }


def secondary_scatter(
    *,
    workload_gy_week: float,
    distance_m: float,
    scatter_fraction: float = 0.001,
    occupancy: float = 1.0,
    limit_msv_week: float = 0.02,
    beam: str = "6 MV",
    material: str = "concrete",
    tvl_cm: Optional[float] = None,
) -> Dict[str, Any]:
    """Very simplified secondary barrier using scatter fraction a at 1 m."""
    W = max(float(workload_gy_week), 0.0)
    d = max(float(distance_m), 0.01)
    a = max(float(scatter_fraction), 0.0)
    T = max(float(occupancy), 0.0)
    P_gy = max(float(limit_msv_week), 1e-12) * 0.001

    # Effective workload at barrier: W * a / d^2 ; B = P / (W_sc * T)
    W_sc = W * a / (d * d)
    denom = W_sc * T
    B = 1.0 if denom <= 0 else max(min(P_gy / denom, 1.0), 1e-12)

    beam = beam if beam in TVL_CM else "6 MV"
    material = material if material in MATERIALS else "concrete"
    tvl = float(tvl_cm) if tvl_cm not in (None, "") else float(TVL_CM[beam][material])
    n_tvl = -math.log10(B)
    thickness_cm = n_tvl * tvl

    return {
        "workload_gy_week": W,
        "distance_m": d,
        "scatter_fraction": a,
        "occupancy": T,
        "limit_msv_week": float(limit_msv_week),
        "beam": beam,
        "material": material,
        "tvl_cm": tvl,
        "transmission_B": B,
        "n_tvl": n_tvl,
        "thickness_cm": thickness_cm,
        "thickness_mm": thickness_cm * 10.0,
        "notes": (
            "Scatter secondary barrier is highly simplified. Leakage (0.1% primary) and "
            "patient scatter must be combined properly in a full design."
        ),
    }


def thickness_for_transmission(
    B: float,
    beam: str = "6 MV",
    material: str = "concrete",
    tvl_cm: Optional[float] = None,
) -> Dict[str, Any]:
    B = max(min(float(B), 1.0), 1e-12)
    beam = beam if beam in TVL_CM else "6 MV"
    material = material if material in MATERIALS else "concrete"
    tvl = float(tvl_cm) if tvl_cm not in (None, "") else float(TVL_CM[beam][material])
    n_tvl = -math.log10(B)
    return {
        "transmission_B": B,
        "beam": beam,
        "material": material,
        "tvl_cm": tvl,
        "n_tvl": n_tvl,
        "thickness_cm": n_tvl * tvl,
        "thickness_mm": n_tvl * tvl * 10.0,
    }
