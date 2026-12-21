"""Source activity calculator — isotope dropdown + calibration date mode."""
from __future__ import annotations

from datetime import date, datetime
from fastapi import Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse

COOKIE = "dosepro_session"


def _parse_date(s: str):
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError("Invalid date: %s (use YYYY-MM-DD)" % s)


def register_activity_calc_routes(app, templates):
    from app.auth import get_user_by_token
    from app.calculations.utils_extra import ISOTOPES, decay_activity

    paths = {"/activity"}
    app.router.routes[:] = [
        r for r in app.router.routes
        if getattr(r, "path", None) not in paths
    ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _tpl(request, **ctx):
        try:
            return templates.TemplateResponse(
                request=request, name="activity.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("activity.html", ctx)

    @app.get("/activity", response_class=HTMLResponse)
    async def activity_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        return _tpl(
            request,
            current_user=user,
            result=None,
            error=None,
            form={"time_mode": "dates", "calc_date": date.today().isoformat()},
            isotopes=ISOTOPES,
        )

    @app.post("/activity", response_class=HTMLResponse)
    async def activity_calc(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)

        form_data = await request.form()
        isotope = (form_data.get("isotope") or "").strip()
        unit = (form_data.get("unit") or "Ci").strip() or "Ci"
        time_mode = (form_data.get("time_mode") or "dates").strip()
        calibration_date = (form_data.get("calibration_date") or "").strip()
        calc_date = (form_data.get("calc_date") or "").strip()
        form = {
            "isotope": isotope,
            "unit": unit,
            "time_mode": time_mode,
            "calibration_date": calibration_date,
            "calc_date": calc_date or date.today().isoformat(),
            "a0": form_data.get("a0") or "",
            "half_life_days": form_data.get("half_life_days") or "",
            "elapsed_days": form_data.get("elapsed_days") or "",
        }

        error = None
        result = None
        try:
            a0 = float(form_data.get("a0") or 0)
            if a0 < 0:
                raise ValueError("Activity must be ≥ 0")

            # Half-life from isotope library when selected
            if isotope and isotope in ISOTOPES:
                hl = float(ISOTOPES[isotope]["half_life_days"])
            else:
                hl = float(form_data.get("half_life_days") or 0)
            if hl <= 0:
                raise ValueError("Half-life must be positive")
            form["half_life_days"] = hl

            elapsed = None
            if time_mode == "days":
                elapsed = float(form_data.get("elapsed_days") or 0)
                if elapsed < 0:
                    raise ValueError("Elapsed days must be ≥ 0")
            else:
                d0 = _parse_date(calibration_date)
                if not d0:
                    raise ValueError("Enter the calibration / reference date")
                d1 = _parse_date(calc_date) or date.today()
                form["calc_date"] = d1.isoformat()
                elapsed = float((d1 - d0).days)
                # allow same-day (0 days)
                form["elapsed_days"] = elapsed

            res = decay_activity(a0, hl, elapsed)
            result = {
                **res,
                "unit": unit,
                "isotope": isotope or None,
                "calibration_date": calibration_date or None,
                "calc_date": form.get("calc_date") if time_mode != "days" else None,
            }
        except Exception as e:
            error = str(e)

        return _tpl(
            request,
            current_user=user,
            result=result,
            error=error,
            form=form,
            isotopes=ISOTOPES,
        )

    print("activity_calc_routes: isotope dropdown + calibration date")
    return True
