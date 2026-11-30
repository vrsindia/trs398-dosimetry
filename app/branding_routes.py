"""Linac list filter, MR session corrections (k_pol/k_s direct or from readings)."""

from __future__ import annotations
from typing import Optional

from fastapi import Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from app.auth import get_user_by_token, PERM_CALCULATE, PERM_LIBRARY_VIEW
from app.models import list_linacs, get_linac, list_detectors
from app.session import get_session, SessionCorrectionFactors
from app.calculations.photon import calculate_k_TP, calculate_k_pol, calculate_k_s_two_voltage

COOKIE = "dosepro_session"


def register_branding_routes(app, templates):

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _login():
        return RedirectResponse("/login", 303)

    # Override /linac to exclude brachy machines
    to_remove = [r for r in list(app.router.routes)
                 if getattr(r, "path", None) == "/linac"
                 and "GET" in (getattr(r, "methods", set()) or set())]
    for r in to_remove:
        try:
            app.router.routes.remove(r)
        except ValueError:
            pass

    @app.get("/linac", response_class=HTMLResponse)
    async def linac_select(request: Request):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        machines = []
        for l in list_linacs():
            cat = getattr(l, "category", "ct_linac") or "ct_linac"
            if cat != "brachy":
                machines.append(l)
        try:
            return templates.TemplateResponse(
                request=request, name="linac_select.html",
                context={"linacs": machines, "current_user": user},
            )
        except TypeError:
            return templates.TemplateResponse(
                "linac_select.html",
                {"request": request, "linacs": machines, "current_user": user},
            )

    # Block electron for MR
    to_remove = [r for r in list(app.router.routes)
                 if getattr(r, "path", None) == "/linac/{linac_id}/electron"
                 and "GET" in (getattr(r, "methods", set()) or set())]
    for r in to_remove:
        try:
            app.router.routes.remove(r)
        except ValueError:
            pass

    @app.get("/linac/{linac_id}/electron")
    async def start_electron_guard(request: Request, linac_id: str):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        linac = get_linac(linac_id)
        if not linac:
            raise HTTPException(404)
        cat = getattr(linac, "category", "ct_linac") or "ct_linac"
        if cat == "mr_linac":
            return RedirectResponse(
                f"/linac/{linac_id}?msg=MR+Linac+has+no+electron+beams",
                303,
            )
        return RedirectResponse(f"/linac/{linac_id}/electron/start", 303)

    # Strip and re-register session corrections GET+POST
    for path in ("/session/{sid}/corrections",):
        for r in list(app.router.routes):
            if getattr(r, "path", None) == path:
                try:
                    app.router.routes.remove(r)
                except ValueError:
                    pass

    @app.get("/session/{sid}/corrections", response_class=HTMLResponse)
    async def corr_page(request: Request, sid: str):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess = get_session(sid)
        if not sess:
            raise HTTPException(404)
        linac = get_linac(sess.linac_id)
        is_mr = False
        if linac:
            is_mr = (getattr(linac, "category", "") or "") == "mr_linac"
        ctx = {
            "session": sess, "linac": linac, "modality": sess.modality,
            "detectors": list_detectors(), "current_user": user, "is_mr": is_mr,
        }
        try:
            return templates.TemplateResponse(
                request=request, name="session_corrections.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("session_corrections.html", ctx)

    @app.post("/session/{sid}/corrections")
    async def corr_calc(
        request: Request,
        sid: str,
        temperature_C: float = Form(20.0),
        pressure_hPa: float = Form(1013.25),
        # Direct factors (preferred — matches current form)
        k_pol: Optional[float] = Form(None),
        k_s: Optional[float] = Form(None),
        # Optional polarity readings (legacy / advanced)
        M_plus: Optional[float] = Form(None),
        M_minus: Optional[float] = Form(None),
        # Optional two-voltage readings
        M1: Optional[float] = Form(None),
        M2: Optional[float] = Form(None),
        V1: Optional[float] = Form(None),
        V2: Optional[float] = Form(None),
        detector_id: str = Form(""),
        k_B: float = Form(1.0),
    ):
        user = _user(request)
        if not user or not user.has(PERM_CALCULATE):
            return _login()
        sess = get_session(sid)
        if not sess:
            raise HTTPException(404)

        try:
            k_TP = calculate_k_TP(float(temperature_C), float(pressure_hPa))
        except Exception:
            k_TP = 1.0

        # Polarity: prefer direct k_pol; else compute from readings
        k_pol_val = 1.0
        if k_pol is not None:
            try:
                k_pol_val = float(k_pol)
            except Exception:
                k_pol_val = 1.0
        elif M_plus is not None and M_minus is not None:
            try:
                k_pol_val = calculate_k_pol(float(M_plus), float(M_minus))
            except Exception:
                k_pol_val = 1.0

        # Saturation / recombination
        k_s_val = 1.0
        if k_s is not None:
            try:
                k_s_val = float(k_s)
            except Exception:
                k_s_val = 1.0
        elif None not in (M1, M2, V1, V2):
            try:
                k_s_val = calculate_k_s_two_voltage(
                    float(M1), float(M2), float(V1), float(V2),
                )
            except Exception:
                k_s_val = 1.0

        try:
            k_B_val = float(k_B)
        except Exception:
            k_B_val = 1.0

        sess.corrections = SessionCorrectionFactors(
            k_TP=k_TP,
            k_pol=k_pol_val,
            k_s=k_s_val,
            temperature_C=float(temperature_C),
            pressure_hPa=float(pressure_hPa),
            calculated=True,
        )
        sess.k_B = k_B_val
        if detector_id:
            sess.detector_id = detector_id

        return RedirectResponse(f"/session/{sid}/energies", 303)

    print("branding_routes: corrections accept k_pol/k_s directly")
    return True
