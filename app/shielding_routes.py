"""Shielding calculator — NCRP 151 / IAEA SRS No. 47."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

COOKIE = "dosepro_session"


def register_shielding_routes(app, templates):
    from app.auth import get_user_by_token
    from app.calculations import shielding as sh

    app.router.routes[:] = [
        r for r in app.router.routes if getattr(r, "path", None) != "/shielding"
    ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _tpl(request, **ctx):
        ctx.setdefault("beams", sh.BEAMS)
        ctx.setdefault("materials", sh.MATERIALS)
        ctx.setdefault("design_goals", sh.DESIGN_GOALS)
        ctx.setdefault("tvl_library", sh.TVL1_CM)
        ctx.setdefault("occupancy_examples", sh.OCCUPANCY_EXAMPLES)
        ctx.setdefault("use_examples", sh.USE_FACTOR_EXAMPLES)
        try:
            return templates.TemplateResponse(
                request=request, name="shielding.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("shielding.html", ctx)

    def _annual_limit(form) -> float:
        preset = str(form.get("limit_preset") or "controlled")
        if preset in sh.DESIGN_GOALS and sh.DESIGN_GOALS[preset]["annual_msv"] is not None:
            if not str(form.get("annual_limit_msv") or "").strip():
                return float(sh.DESIGN_GOALS[preset]["annual_msv"])
        return float(form.get("annual_limit_msv") or 5.0)

    @app.get("/shielding", response_class=HTMLResponse)
    async def shielding_get(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/shielding", 303)
        return _tpl(request, current_user=user, result=None, form=None, error=None)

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
            W = float(form.get("workload_gy_week") or 0)
            d = float(form.get("distance_m") or 1)
            T = float(form.get("occupancy") or 1)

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
                    workload_gy_week=W,
                    distance_m=d,
                    occupancy=T,
                    annual_limit_msv=annual,
                    leakage_fraction=float(form.get("leakage_fraction") or 0.001),
                    beam=beam,
                    material=material,
                    tvl_cm=tvl,
                )
            elif mode == "scatter":
                result = sh.scatter_barrier(
                    workload_gy_week=W,
                    distance_m=d,
                    occupancy=T,
                    annual_limit_msv=annual,
                    scatter_fraction=float(form.get("scatter_fraction") or 0.001),
                    field_area_cm2=float(form.get("field_area_cm2") or 400),
                    beam=beam,
                    material=material,
                    tvl_cm=tvl,
                )
            elif mode == "secondary_combined":
                sc = sh.scatter_barrier(
                    workload_gy_week=W,
                    distance_m=float(form.get("distance_scatter_m") or d),
                    occupancy=T,
                    annual_limit_msv=annual,
                    scatter_fraction=float(form.get("scatter_fraction") or 0.001),
                    field_area_cm2=float(form.get("field_area_cm2") or 400),
                    beam=beam,
                    material=material,
                    tvl_cm=tvl,
                )
                lk = sh.leakage_barrier(
                    workload_gy_week=W,
                    distance_m=float(form.get("distance_leakage_m") or d),
                    occupancy=T,
                    annual_limit_msv=annual,
                    leakage_fraction=float(form.get("leakage_fraction") or 0.001),
                    beam=beam,
                    material=material,
                    tvl_cm=tvl,
                )
                result = sh.combine_secondary(sc, lk, beam=beam, material=material)
                extra = {"scatter": sc, "leakage": lk}
            else:
                result = sh.primary_barrier(
                    workload_gy_week=W,
                    distance_m=d,
                    use_factor=float(form.get("use_factor") or 1),
                    occupancy=T,
                    annual_limit_msv=annual,
                    beam=beam,
                    material=material,
                    tvl_cm=tvl,
                )

            form_out = {k: form.get(k) for k in form.keys()}
            return _tpl(
                request,
                current_user=user,
                result=result,
                extra=extra,
                form=form_out,
                error=None,
            )
        except Exception as e:
            form_out = {k: form.get(k) for k in form.keys()} if form else {}
            return _tpl(
                request, current_user=user, result=None, extra=None,
                form=form_out, error=str(e),
            )

    print("shielding_routes: NCRP 151 / IAEA SRS-47")
    return True
