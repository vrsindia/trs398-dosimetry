"""Apply calc profile factors, average readings, MR magnetic correction.

CT Linac (TRS-398):
  Dw = MR × N_D,w,Q0 × k_TP × k_Q,Q0 × k_pol × k_sat  (+ electrometer)

MR Linac:
  Output = MR × N_D,w,Q0 × k_TP × k_Q,Q0 × k_pol × k_sat × k_magnetic
"""

from __future__ import annotations
from typing import List, Optional, Tuple
from app.models import CalcProfile, get_default_calc_profile
from app.calculations.photon import PhotonMeasurementInput, calculate_dose_to_water_photon
from app.session import SessionCorrectionFactors


def effective_factors(corr: SessionCorrectionFactors, profile: Optional[CalcProfile],
                      k_Q: float, electrometer: float = 1.0) -> Tuple[float, float, float, float, float]:
    if profile is None:
        profile = get_default_calc_profile()
    use_k_TP = True if profile is None else profile.use_k_TP
    use_k_pol = True if profile is None else profile.use_k_pol
    use_k_s = True if profile is None else profile.use_k_s
    use_k_Q = True if profile is None else profile.use_k_Q
    use_elec = True if profile is None else profile.use_electrometer_factor
    k_TP = corr.k_TP if use_k_TP else 1.0
    k_pol = corr.k_pol if use_k_pol else 1.0
    k_s = corr.k_s if use_k_s else 1.0
    k_Q_eff = k_Q if use_k_Q else 1.0
    elec = electrometer if use_elec else 1.0
    return k_TP, k_pol, k_s, k_Q_eff, elec


def compute_output(
    readings: List[float],
    mu: float,
    N_Dw: float,
    k_Q: float,
    corr: SessionCorrectionFactors,
    profile: Optional[CalcProfile] = None,
    k_B: float = 1.0,
    k_magnetic: Optional[float] = None,
    electrometer: float = 1.0,
) -> dict:
    """
    Absolute output calculation.

    MR Linac formula (user specification):
        Output = MR × N_D,w,Q0 × k_TP × k_Q,Q0 × k_pol × k_sat × k_magnetic

    where MR is the (mean) meter reading in nC, scaled by electrometer factor if used.
    k_sat is ion recombination (k_s). k_magnetic defaults to 1.0 for CT linac.
    Result dose in Gy; output reported as cGy/MU = (Dw × 100) / MU.
    """
    if not readings:
        raise ValueError("No readings")
    avg = float(sum(readings) / len(readings))
    mu = float(mu) if mu else 100.0
    N_Dw = float(N_Dw)
    k_Q = float(k_Q)
    # k_magnetic preferred; k_B kept for older session field name
    if k_magnetic is not None:
        k_mag = float(k_magnetic) if k_magnetic else 1.0
    else:
        k_mag = float(k_B) if k_B else 1.0

    k_TP, k_pol, k_s, k_Q_eff, elec = effective_factors(
        corr, profile, k_Q, electrometer=electrometer,
    )
    t_c = getattr(corr, "temperature_C", 20.0) or 20.0
    p_h = getattr(corr, "pressure_hPa", 1013.25) or 1013.25
    if profile is not None and not profile.use_k_TP:
        t_c, p_h = 20.0, 1013.25

    # Explicit product matching MR formula (electrometer folds into corrected MR)
    # Dw = MR_corr × NDw × kQ  with MR_corr = MR × elec × kpol × ksat × kTP × kmag
    inp = PhotonMeasurementInput(
        raw_charge_nC=avg,
        N_Dw=N_Dw,
        k_Q=k_Q_eff,
        electrometer_calibration_factor=elec,
        k_pol=k_pol,
        k_s=k_s,
        temperature_C=t_c,
        pressure_hPa=p_h,
        k_other=k_mag,  # k_magnetic
    )
    dr = calculate_dose_to_water_photon(inp)
    out = (dr.dose_to_water_Gy * 100.0) / mu if mu > 0 else 0.0

    formula = (
        "Output = MR × N_D,w,Q0 × k_TP × k_Q,Q0 × k_pol × k_sat × k_magnetic"
        if abs(k_mag - 1.0) > 1e-9
        else "Output = MR × N_D,w,Q0 × k_TP × k_Q,Q0 × k_pol × k_sat"
    )

    return {
        "dose_Gy": dr.dose_to_water_Gy,
        "M_Q": dr.M_Q_corrected,
        "MR": avg,
        "output_cGy_MU": out,
        "mu": mu,
        "avg_charge": avg,
        "n_readings": len(readings),
        "readings": readings,
        "last_charge": readings[-1],
        "N_Dw": N_Dw,
        "N_Dw_Q0": N_Dw,
        "k_Q": k_Q_eff,
        "k_Q_Q0": k_Q_eff,
        "k_TP": k_TP,
        "k_pol": k_pol,
        "k_sat": k_s,
        "k_s": k_s,
        "k_magnetic": k_mag,
        "k_B": k_mag,
        "electrometer": elec,
        "formula": formula,
        "readings_json": ",".join(str(x) for x in readings),
        "factors_used": dict(dr.factors_used),
    }
