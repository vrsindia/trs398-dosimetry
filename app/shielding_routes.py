"""Shielding calculator — NCRP 151 / IAEA SRS No. 47."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

COOKIE = "dosepro_session"


def _pick(form, key_sel: str, key_custom: str, options, default: float) -> float:
    """Resolve dropdown value or custom numeric field."""
    sel = str(form.get(key_sel) or "").strip()
    for code, val, _label in options:
        if sel == code and code != "custom":
            return float(val)
    raw = str(form.get(key_custom) or "").strip()
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    if sel and sel not in ("custom", ""):
        try:
            return float(sel)
        except ValueError:
            pass
    return float(default)


def register_shielding_routes(app, templates):
    from app.auth import get_user_by_token
    from app.calculations import shielding as sh

    app.router.routes[:] = [
        r for r in app.router.routes
        if getattr(r, "path", None) not in ("/shielding", "/shielding/workload")
    ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _ctx_base():
        return {
            "beams": sh.BEAMS,
            "materials": sh.MATERIALS,
            "design_goals": sh.DESIGN_GOALS,
            "tvl_library": sh.TVL1_CM,
            "use_options": sh.USE_FACTOR_OPTIONS,
            "occupancy_options": sh.OCCUPANCY_OPTIONS,
            "scatter_options": sh.SCATTER_OPTIONS,
            "leakage_options": sh.LEAKAGE_OPTIONS,
            "field_area_options": sh.FIELD_AREA_OPTIONS,
        }

    def _tpl(request, name="shielding.html", **ctx):
        for k, v in _ctx_base().items():
            ctx.setdefault(k, v)
        try:
            return templates.TemplateResponse(
                request=request, name=name, context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse(name, ctx)

    def _annual_limit(form) -> float:
        preset = str(form.get("limit_preset") or "controlled")
        if preset in sh.DESIGN_GOALS and sh.DESIGN_GOALS[preset]["annual_msv"] is not None:
            if not str(form.get("annual_limit_msv") or "").strip():
                return float(sh.DESIGN_GOALS[preset]["annual_msv"])
        try:
            return float(form.get("annual_limit_msv") or 5.0)
        except ValueError:
            return 5.0

    @app.get("/shielding", response_class=HTMLResponse)
    async def shielding_get(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/shielding", 303)
        return _tpl(
            request, current_user=user, result=None, extra=None,
            workload_result=None, form=None, error=None,
        )

    @app.post("/shielding", response_class=HTMLResponse)
    async def shielding_post(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/shielding", 303)
        form = await request.form()
        mode = str(form.get("mode") or "primary")
        try:
            beam = str(form.get("beam") or "6 MV")
            material = str(form.get("material") or "concrete")
            tvl_raw = str(form.get("tvl_cm") or "").strip()
            tvl = float(tvl_raw) if tvl_raw else None
            annual = _annual_limit(form)

            U = _pick(form, "use_factor_sel", "use_factor", sh.USE_FACTOR_OPTIONS, 1.0)
            T = _pick(form, "occupancy_sel", "occupancy", sh.OCCUPANCY_OPTIONS, 1.0)
            a = _pick(form, "scatter_sel", "scatter_fraction", sh.SCATTER_OPTIONS, 0.001)
            f_L = _pick(form, "leakage_sel", "leakage_fraction", sh.LEAKAGE_OPTIONS, 0.001)
            F = _pick(form, "field_area_sel", "field_area_cm2", sh.FIELD_AREA_OPTIONS, 400.0)

            W = float(form.get("workload_gy_week") or 0)
            d = float(form.get("distance_m") or 1)

            result = None
            extra = None

            if mode == "transmission":
                B = float(form.get("transmission_B") or 0.01)
                result = sh.transmission_to_thickness(
                    B, beam=beam, material=material, tvl_cm=tvl,
                )
                result["mode"] = "transmission"
                result["reference"] = "NCRP 151 / IAEA SRS No. 47 (B → thickness via TVL)"
                result["formula"] = "n = −log₁₀(B);  t = n · TVL₁"
            elif mode == "leakage":
                result = sh.leakage_barrier(
                    workload_gy_week=W, distance_m=d, occupancy=T,
                    annual_limit_msv=annual, leakage_fraction=f_L,
                    beam=beam, material=material, tvl_cm=tvl,
                )
            elif mode == "scatter":
                result = sh.scatter_barrier(
                    workload_gy_week=W, distance_m=d, occupancy=T,
                    annual_limit_msv=annual, scatter_fraction=a,
                    field_area_cm2=F, beam=beam, material=material, tvl_cm=tvl,
                )
            elif mode == "secondary_combined":
                ds = float(form.get("distance_scatter_m") or d)
                dl = float(form.get("distance_leakage_m") or d)
                sc = sh.scatter_barrier(
                    workload_gy_week=W, distance_m=ds, occupancy=T,
                    annual_limit_msv=annual, scatter_fraction=a,
                    field_area_cm2=F, beam=beam, material=material, tvl_cm=tvl,
                )
                lk = sh.leakage_barrier(
                    workload_gy_week=W, distance_m=dl, occupancy=T,
                    annual_limit_msv=annual, leakage_fraction=f_L,
                    beam=beam, material=material, tvl_cm=tvl,
                )
                result = sh.combine_secondary(sc, lk, beam=beam, material=material)
                extra = {"scatter": sc, "leakage": lk}
            else:
                result = sh.primary_barrier(
                    workload_gy_week=W, distance_m=d, use_factor=U,
                    occupancy=T, annual_limit_msv=annual,
                    beam=beam, material=material, tvl_cm=tvl,
                )

            form_out = {k: form.get(k) for k in form.keys()}
            form_out["use_factor"] = U
            form_out["occupancy"] = T
            form_out["scatter_fraction"] = a
            form_out["leakage_fraction"] = f_L
            form_out["field_area_cm2"] = F
            return _tpl(
                request, current_user=user, result=result, extra=extra,
                workload_result=None, form=form_out, error=None,
            )
        except Exception as e:
            form_out = {k: form.get(k) for k in form.keys()} if form else {}
            return _tpl(
                request, current_user=user, result=None, extra=None,
                workload_result=None, form=form_out, error=str(e),
            )

    @app.post("/shielding/workload", response_class=HTMLResponse)
    async def workload_post(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/shielding", 303)
        form = await request.form()
        try:
            wr = sh.workload_gy_week(
                dose_per_fraction_gy=float(form.get("dose_per_fraction_gy") or 0),
                fractions_per_patient=float(form.get("fractions_per_patient") or 1),
                patients_per_day=float(form.get("patients_per_day") or 1),
                days_per_week=float(form.get("days_per_week") or 5),
                other_factor=float(form.get("other_factor") or 1),
            )
            form_out = {k: form.get(k) for k in form.keys()}
            form_out["workload_gy_week"] = f"{wr['workload_gy_week']:.4g}"
            return _tpl(
                request, current_user=user, result=None, extra=None,
                workload_result=wr, form=form_out, error=None,
            )
        except Exception as e:
            form_out = {k: form.get(k) for k in form.keys()} if form else {}
            return _tpl(
                request, current_user=user, result=None, extra=None,
                workload_result=None, form=form_out, error=str(e),
            )

    print("shielding_routes: dropdowns + workload OK")
    return True
