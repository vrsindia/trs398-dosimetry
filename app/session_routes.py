"""Full guided session flow — overrides legacy core routes (first-match safe via strip)."""
from __future__ import annotations

from typing import Optional, List

from fastapi import Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

from app.auth import get_user_by_token, PERM_CALCULATE
from app.models import (
    get_linac, list_linacs, list_beams, get_beam, get_detector, list_detectors,
    find_tolerance, check_tolerance, get_default_calc_profile,
)
from app.session import create_session, get_session, SessionCorrectionFactors
from app.calculations.photon import calculate_k_TP, calculate_k_pol, calculate_k_s_two_voltage
from app.measurement_helpers import compute_output

COOKIE = "dosepro_session"

SESSION_PATHS = (
    "/session/{sid}/corrections",
    "/session/{sid}/energies",
    "/session/{sid}/energy/{bid}",
    "/session/{sid}/energy/{bid}/save",
    "/session/{sid}/beam/{bid}/quality",
    "/session/{sid}/switch-modality",
)


def _strip(app, paths=None):
    paths = set(paths or SESSION_PATHS)
    n = 0
    for r in list(app.router.routes):
        if getattr(r, "path", None) in paths:
            try:
                app.router.routes.remove(r)
                n += 1
            except ValueError:
                pass
    return n


def _user(request: Request):
    try:
        return get_user_by_token(request.cookies.get(COOKIE))
    except Exception:
        return None


def _login():
    return RedirectResponse("/login", 303)


def _float(v, default=0.0):
    try:
        if v is None or str(v).strip() == "":
            return default
        return float(v)
    except Exception:
        return default


def _tpl(templates, request, name, **ctx):
    try:
        return templates.TemplateResponse(request=request, name=name, context=ctx)
    except TypeError:
        ctx["request"] = request
        return templates.TemplateResponse(name, ctx)


def install(app, templates=None):
    if templates is None:
        from app.main import templates as templates  # type: ignore

    removed = _strip(app)
    print("session_routes: stripped %d routes" % removed)

    # ---- start session helpers often on /linac/{id}/photon ----
    # Keep existing start routes; only session body is replaced.

    @app.get("/session/{sid}/corrections", response_class=HTMLResponse)
    async def session_corr_get(request: Request, sid: str):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess = get_session(sid)
        if not sess:
            raise HTTPException(404, "Session expired — start measurement again")
        linac = get_linac(sess.linac_id)
        is_mr = bool(linac and (getattr(linac, "category", "") or "") == "mr_linac")
        return _tpl(
            templates, request, "session_corrections.html",
            session=sess, linac=linac, modality=sess.modality,
            detectors=list_detectors(), current_user=user, is_mr=is_mr,
        )

    @app.post("/session/{sid}/corrections")
    async def session_corr_post(request: Request, sid: str):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess = get_session(sid)
        if not sess:
            raise HTTPException(404, "Session expired — start measurement again")

        form = await request.form()
        temperature_C = _float(form.get("temperature_C"), 20.0)
        pressure_hPa = _float(form.get("pressure_hPa"), 1013.25)
        k_TP = calculate_k_TP(temperature_C, pressure_hPa)

        if form.get("k_pol") not in (None, ""):
            k_pol_val = _float(form.get("k_pol"), 1.0)
        elif form.get("M_plus") not in (None, "") and form.get("M_minus") not in (None, ""):
            try:
                k_pol_val = calculate_k_pol(_float(form.get("M_plus")), _float(form.get("M_minus")))
            except Exception:
                k_pol_val = 1.0
        else:
            k_pol_val = 1.0

        if form.get("k_s") not in (None, "") or form.get("k_sat") not in (None, ""):
            k_s_val = _float(form.get("k_s") or form.get("k_sat"), 1.0)
        elif all(form.get(x) not in (None, "") for x in ("M1", "M2", "V1", "V2")):
            try:
                k_s_val = calculate_k_s_two_voltage(
                    _float(form.get("M1")), _float(form.get("M2")),
                    _float(form.get("V1")), _float(form.get("V2")),
                )
            except Exception:
                k_s_val = 1.0
        else:
            k_s_val = 1.0

        k_B_val = _float(form.get("k_B") or form.get("k_magnetic"), 1.0)
        detector_id = str(form.get("detector_id") or "").strip()

        sess.corrections = SessionCorrectionFactors(
            k_TP=k_TP, k_pol=k_pol_val, k_s=k_s_val,
            temperature_C=temperature_C, pressure_hPa=pressure_hPa, calculated=True,
        )
        sess.k_B = k_B_val
        if detector_id:
            sess.detector_id = detector_id

        return RedirectResponse(f"/session/{sid}/energies", 303)

    @app.get("/session/{sid}/energies", response_class=HTMLResponse)
    async def session_energies(request: Request, sid: str):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess = get_session(sid)
        if not sess:
            raise HTTPException(404, "Session expired — start measurement again")
        detector = get_detector(sess.detector_id) if getattr(sess, "detector_id", None) else None
        beams = list_beams(linac_id=sess.linac_id, modality=sess.modality) or []
        # MR linac: photons only
        linac = get_linac(sess.linac_id)
        if linac and (getattr(linac, "category", "") or "") == "mr_linac":
            beams = [b for b in beams if (getattr(b, "modality", "") or "").lower() != "electron"]
        return _tpl(
            templates, request, "session_energies.html",
            session=sess, linac=linac, beams=beams,
            detector=detector, current_user=user,
        )

    @app.get("/session/{sid}/energy/{bid}", response_class=HTMLResponse)
    async def session_energy_get(request: Request, sid: str, bid: str):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess, beam = get_session(sid), get_beam(bid)
        if not sess or not beam:
            raise HTTPException(404, "Session or beam not found")
        detector = get_detector(sess.detector_id) if getattr(sess, "detector_id", None) else None
        return _tpl(
            templates, request, "session_energy_calc.html",
            session=sess, beam=beam, linac=get_linac(sess.linac_id),
            detector=detector, result=None, status=None, tolerance=None,
            nominal_output=getattr(beam, "nominal_output_cGy_MU", 1.0),
            current_user=user, error=None,
        )

    @app.post("/session/{sid}/energy/{bid}", response_class=HTMLResponse)
    async def session_energy_post(
        request: Request,
        sid: str,
        bid: str,
        raw_charge_nC: float = Form(...),
        mu: float = Form(100.0),
        N_Dw: float = Form(0.0),
        k_Q: float = Form(0.0),
        nominal_output: float = Form(1.0),
        append_reading: str = Form("0"),
        repeat_charge_nC: Optional[float] = Form(None),
    ):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess, beam = get_session(sid), get_beam(bid)
        if not sess or not beam:
            raise HTTPException(404, "Session or beam not found")
        linac = get_linac(sess.linac_id)
        detector = get_detector(sess.detector_id) if getattr(sess, "detector_id", None) else None

        if detector:
            N_Dw = float(detector.calibration_factor)
        else:
            N_Dw = float(N_Dw) if N_Dw else 0.04521
        k_Q = float(k_Q) if k_Q else float(getattr(beam, "k_Q", 1.0) or 1.0)
        nominal = float(nominal_output) if nominal_output else float(
            getattr(beam, "nominal_output_cGy_MU", 1.0) or 1.0
        )
        k_B = float(getattr(sess, "k_B", 1.0) or 1.0)

        if not hasattr(sess, "beam_readings") or sess.beam_readings is None:
            sess.beam_readings = {}

        try:
            if append_reading == "1" and repeat_charge_nC is not None:
                sess.beam_readings.setdefault(bid, []).append(float(repeat_charge_nC))
            else:
                sess.beam_readings[bid] = [float(raw_charge_nC)]
            readings = list(sess.beam_readings[bid])
            profile = get_default_calc_profile()
            result = compute_output(
                readings, float(mu), N_Dw, k_Q, sess.corrections, profile, k_B=k_B,
            )
            tol = find_tolerance(sess.modality, beam.nominal_energy, sess.linac_id, parameter="output")
            status = check_tolerance(result["output_cGy_MU"], nominal, tol)
            return _tpl(
                templates, request, "session_energy_calc.html",
                session=sess, beam=beam, linac=linac, detector=detector,
                result=result, status=status, tolerance=tol,
                nominal_output=nominal, current_user=user, error=None,
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return _tpl(
                templates, request, "session_energy_calc.html",
                session=sess, beam=beam, linac=linac, detector=detector,
                result=None, status=None, tolerance=None,
                nominal_output=nominal, current_user=user, error=str(e),
            )

    @app.post("/session/{sid}/energy/{bid}/save")
    async def session_energy_save(
        request: Request,
        sid: str,
        bid: str,
        measured_output: float = Form(...),
        nominal_output: float = Form(1.0),
        avg_charge: float = Form(0.0),
        readings_json: str = Form(""),
        mu: float = Form(100.0),
        tuned_output: Optional[float] = Form(None),
        physicist: str = Form(""),
        notes: str = Form(""),
    ):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess, beam = get_session(sid), get_beam(bid)
        if not sess or not beam:
            raise HTTPException(404)
        try:
            from app.models import add_output_record, OutputRecord, _new_id
            from datetime import datetime
            rec = OutputRecord(
                id=_new_id("out"),
                linac_id=sess.linac_id,
                beam_id=bid,
                modality=sess.modality,
                energy=beam.nominal_energy,
                date_time=datetime.utcnow().isoformat() + "Z",
                measured_output_cGy_MU=float(measured_output),
                tuned_output_cGy_MU=float(tuned_output) if tuned_output not in (None, "") else None,
                tuning_performed=bool(tuned_output not in (None, "")),
                detector_id=getattr(sess, "detector_id", None) or "",
                k_TP=getattr(sess.corrections, "k_TP", 1.0),
                k_pol=getattr(sess.corrections, "k_pol", 1.0),
                k_s=getattr(sess.corrections, "k_s", 1.0),
                k_Q=float(getattr(beam, "k_Q", 1.0) or 1.0),
                notes=notes or "",
                physicist=physicist or getattr(user, "full_name", ""),
                nominal_output_cGy_MU=float(nominal_output or 1.0),
                status="saved",
                average_reading_nC=float(avg_charge or 0),
            )
            add_output_record(rec)
            try:
                from app import repo
                if hasattr(repo, "save_output_record"):
                    repo.save_output_record(rec)
            except Exception as e:
                print("save output supabase:", e)
            if beam.nominal_energy not in sess.completed_energies:
                sess.completed_energies.append(beam.nominal_energy)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return RedirectResponse(f"/session/{sid}/energies?msg=Save+failed:+{e}", 303)
        return RedirectResponse(f"/session/{sid}/energies?msg=Saved", 303)

    @app.get("/session-routes-ping")
    async def session_routes_ping():
        return JSONResponse({"ok": True, "stripped_paths": list(SESSION_PATHS)})

    print("session_routes: installed")
    return True
