"""Force-fix /session/{sid}/corrections so M_plus/M1/V1 are never required.

Parses the form body manually to avoid FastAPI Form(...) validation from older
route registrations still present on the app.
"""
from __future__ import annotations

from fastapi import Request, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse

from app.auth import get_user_by_token, PERM_CALCULATE
from app.models import get_linac, list_detectors
from app.session import get_session, SessionCorrectionFactors
from app.calculations.photon import calculate_k_TP, calculate_k_pol, calculate_k_s_two_voltage

COOKIE = "dosepro_session"
PATH = "/session/{sid}/corrections"


def _strip(app):
    removed = 0
    for r in list(app.router.routes):
        if getattr(r, "path", None) == PATH:
            try:
                app.router.routes.remove(r)
                removed += 1
            except ValueError:
                pass
    return removed


def _f(form, *names, default=None):
    for n in names:
        if n in form:
            v = form.get(n)
            if v is None or str(v).strip() == "":
                continue
            return v
    return default


def _float(val, default=1.0):
    try:
        if val is None or str(val).strip() == "":
            return default
        return float(val)
    except Exception:
        return default


def install(app, templates=None):
    removed = _strip(app)
    print("corrections_fix: stripped %d old route(s)" % removed)

    def _user(request: Request):
        try:
            return get_user_by_token(request.cookies.get(COOKIE))
        except Exception:
            return None

    @app.get(PATH, response_class=HTMLResponse)
    async def corrections_get(request: Request, sid: str):
        user = _user(request)
        if not user or not getattr(user, "has", lambda p: False)(PERM_CALCULATE):
            return RedirectResponse("/login", 303)
        sess = get_session(sid)
        if not sess:
            raise HTTPException(404, "Session not found")
        linac = get_linac(sess.linac_id)
        is_mr = bool(linac and (getattr(linac, "category", "") or "") == "mr_linac")
        if templates is None:
            from app.main import templates as templates  # type: ignore
        ctx = {
            "session": sess,
            "linac": linac,
            "modality": getattr(sess, "modality", "photon"),
            "detectors": list_detectors(),
            "current_user": user,
            "is_mr": is_mr,
        }
        try:
            return templates.TemplateResponse(
                request=request, name="session_corrections.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("session_corrections.html", ctx)

    @app.post(PATH)
    async def corrections_post(request: Request, sid: str):
        user = _user(request)
        if not user or not getattr(user, "has", lambda p: False)(PERM_CALCULATE):
            return RedirectResponse("/login", 303)
        sess = get_session(sid)
        if not sess:
            raise HTTPException(404, "Session not found")

        form = await request.form()

        temperature_C = _float(_f(form, "temperature_C", "temperature"), 20.0)
        pressure_hPa = _float(_f(form, "pressure_hPa", "pressure"), 1013.25)

        k_TP = calculate_k_TP(temperature_C, pressure_hPa)

        # Direct k_pol preferred; optional polarity readings
        k_pol_raw = _f(form, "k_pol")
        M_plus = _f(form, "M_plus")
        M_minus = _f(form, "M_minus")
        if k_pol_raw is not None:
            k_pol_val = _float(k_pol_raw, 1.0)
        elif M_plus is not None and M_minus is not None:
            try:
                k_pol_val = calculate_k_pol(_float(M_plus), _float(M_minus))
            except Exception:
                k_pol_val = 1.0
        else:
            k_pol_val = 1.0

        # Direct k_s / k_sat preferred; optional two-voltage
        k_s_raw = _f(form, "k_s", "k_sat")
        M1, M2, V1, V2 = _f(form, "M1"), _f(form, "M2"), _f(form, "V1"), _f(form, "V2")
        if k_s_raw is not None:
            k_s_val = _float(k_s_raw, 1.0)
        elif None not in (M1, M2, V1, V2):
            try:
                k_s_val = calculate_k_s_two_voltage(
                    _float(M1), _float(M2), _float(V1), _float(V2),
                )
            except Exception:
                k_s_val = 1.0
        else:
            k_s_val = 1.0

        k_B_val = _float(_f(form, "k_B", "k_magnetic"), 1.0)
        detector_id = str(_f(form, "detector_id", default="") or "")

        sess.corrections = SessionCorrectionFactors(
            k_TP=k_TP,
            k_pol=k_pol_val,
            k_s=k_s_val,
            temperature_C=temperature_C,
            pressure_hPa=pressure_hPa,
            calculated=True,
        )
        sess.k_B = k_B_val
        if detector_id:
            sess.detector_id = detector_id

        return RedirectResponse(f"/session/{sid}/energies", 303)

    @app.get("/corrections-fix-ping")
    async def corrections_fix_ping():
        return JSONResponse({
            "ok": True,
            "path": PATH,
            "accepts": ["k_pol", "k_s", "k_B", "temperature_C", "pressure_hPa"],
            "optional": ["M_plus", "M_minus", "M1", "M2", "V1", "V2"],
        })

    print("corrections_fix: POST parses form body (no required M_plus/M1/V1)")
    return True
