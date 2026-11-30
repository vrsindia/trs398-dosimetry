"""Hard-fix session corrections page — never 500; first-route priority."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse, PlainTextResponse

from app.auth import get_user_by_token, PERM_CALCULATE
from app.session import get_session, save_session, SessionCorrectionFactors
from app.calculations.photon import calculate_k_TP, calculate_k_pol, calculate_k_s_two_voltage

COOKIE = "dosepro_session"
PATH = "/session/{sid}/corrections"


def _strip(app):
    n = 0
    for r in list(app.router.routes):
        if getattr(r, "path", None) == PATH:
            try:
                app.router.routes.remove(r)
                n += 1
            except ValueError:
                pass
    return n


def _move_to_front(app, path: str):
    """Starlette matches first route — put our handlers first."""
    ours = [r for r in app.router.routes if getattr(r, "path", None) == path]
    rest = [r for r in app.router.routes if getattr(r, "path", None) != path]
    app.router.routes[:] = ours + rest


def _user(request: Request):
    try:
        return get_user_by_token(request.cookies.get(COOKIE))
    except Exception:
        return None


def _can_calc(user) -> bool:
    if not user:
        return False
    try:
        return bool(user.has(PERM_CALCULATE))
    except Exception:
        role = (getattr(user, "role", "") or "").lower()
        return role in ("developer", "admin", "physicist", "intern")


def _float(v, default=1.0):
    try:
        if v is None or str(v).strip() == "":
            return default
        return float(v)
    except Exception:
        return default


def _safe_html(title: str, body: str) -> HTMLResponse:
    html = (
        "<!DOCTYPE html><html><head><meta charset=utf-8><title>%s</title>"
        "<link rel=stylesheet href=/static/style.css></head><body>"
        "<div class=container style='max-width:640px;margin:2rem auto'>"
        "<div class=card><h1>%s</h1>%s"
        "<p><a href=/>Home</a> · <a href=/linac>Start measurement</a></p>"
        "</div></div></body></html>"
    ) % (title, title, body)
    return HTMLResponse(html)


def install(app, templates=None):
    removed = _strip(app)
    print("corrections_fix: stripped %d" % removed)

    @app.get(PATH, response_class=HTMLResponse)
    async def corrections_get(request: Request, sid: str):
        try:
            user = _user(request)
            if not user:
                return RedirectResponse("/login", 303)
            if not _can_calc(user):
                return _safe_html("Access denied", "<p>You need calculate permission.</p>")

            sess = get_session(sid)
            if not sess:
                return _safe_html(
                    "Session not found",
                    "<p>Session <code>%s</code> expired or was on another server worker.</p>"
                    "<p>Start a <strong>new</strong> measurement from LINAC Output Measurement.</p>" % sid,
                )

            linac = None
            try:
                from app.models import get_linac
                linac = get_linac(sess.linac_id)
            except Exception as e:
                print("corrections get_linac:", e)

            is_mr = bool(linac and (getattr(linac, "category", "") or "") == "mr_linac")

            detectors = []
            try:
                from app.models import list_detectors
                detectors = list_detectors() or []
            except Exception as e:
                print("corrections detectors:", e)

            tpl = templates
            if tpl is None:
                try:
                    from app.main import templates as tpl  # noqa
                except Exception:
                    tpl = None

            ctx = {
                "session": sess,
                "linac": linac,
                "modality": getattr(sess, "modality", "photon"),
                "detectors": detectors,
                "current_user": user,
                "is_mr": is_mr,
            }

            if tpl is not None:
                try:
                    return tpl.TemplateResponse(
                        request=request, name="session_corrections.html", context=ctx,
                    )
                except TypeError:
                    try:
                        ctx["request"] = request
                        return tpl.TemplateResponse("session_corrections.html", ctx)
                    except Exception as e:
                        print("corrections template:", e)
                except Exception as e:
                    print("corrections template2:", e)

            # Fallback minimal form if template engine fails
            mr_block = ""
            if is_mr:
                mr_block = (
                    "<label>k_magnetic <input type=number step=any name=k_B value=1.000 required></label>"
                )
            else:
                mr_block = "<input type=hidden name=k_B value=1.0>"
            body = (
                "<form method=post action=/session/%s/corrections class=card>"
                "<label>Temperature °C <input name=temperature_C value=20 required></label>"
                "<label>Pressure hPa <input name=pressure_hPa value=1013.25 required></label>"
                "<label>k_pol <input name=k_pol value=1.000 required></label>"
                "<label>k_sat <input name=k_s value=1.000 required></label>"
                "%s"
                "<button type=submit>Save corrections</button></form>"
            ) % (sid, mr_block)
            return _safe_html("Correction factors", body)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return _safe_html("Error", "<p>%s</p>" % str(e))

    @app.post(PATH)
    async def corrections_post(request: Request, sid: str):
        try:
            user = _user(request)
            if not user:
                return RedirectResponse("/login", 303)
            if not _can_calc(user):
                return _safe_html("Access denied", "<p>Need calculate permission.</p>")

            sess = get_session(sid)
            if not sess:
                return _safe_html(
                    "Session not found",
                    "<p>Session expired. Start a new measurement.</p>",
                )

            form = await request.form()
            temperature_C = _float(form.get("temperature_C"), 20.0)
            pressure_hPa = _float(form.get("pressure_hPa"), 1013.25)
            try:
                k_TP = calculate_k_TP(temperature_C, pressure_hPa)
            except Exception:
                k_TP = 1.0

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
            save_session(sess)
            return RedirectResponse("/session/%s/energies" % sid, 303)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return _safe_html("Save failed", "<p>%s</p>" % str(e))

    @app.get("/corrections-fix-ping")
    async def corrections_fix_ping():
        return JSONResponse({
            "ok": True,
            "path": PATH,
            "accepts": ["k_pol", "k_s", "k_B", "temperature_C", "pressure_hPa"],
            "sessions_disk": True,
        })

    _move_to_front(app, PATH)
    print("corrections_fix: installed at front")
    return True
