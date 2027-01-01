"""Shielding calculator routes."""
from __future__ import annotations

from fastapi import Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse

COOKIE = "dosepro_session"


def register_shielding_routes(app, templates):
    from app.auth import get_user_by_token
    from app.calculations.shielding import (
        BEAMS, MATERIALS, LIMIT_PRESETS, TVL_CM,
        primary_barrier, secondary_scatter, thickness_for_transmission,
    )

    for path in ("/shielding",):
        app.router.routes[:] = [
            r for r in app.router.routes if getattr(r, "path", None) != path
        ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _tpl(request, **ctx):
        ctx.setdefault("beams", BEAMS)
        ctx.setdefault("materials", MATERIALS)
        ctx.setdefault("limit_presets", LIMIT_PRESETS)
        ctx.setdefault("tvl_library", TVL_CM)
        try:
            return templates.TemplateResponse(
                request=request, name="shielding.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("shielding.html", ctx)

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
            tvl_raw = form.get("tvl_cm")
            tvl = float(tvl_raw) if str(tvl_raw or "").strip() else None

            if mode == "transmission":
                B = float(form.get("transmission_B") or 0.01)
                result = thickness_for_transmission(B, beam=beam, material=material, tvl_cm=tvl)
                result["mode"] = "transmission"
            elif mode == "secondary":
                result = secondary_scatter(
                    workload_gy_week=float(form.get("workload_gy_week") or 0),
                    distance_m=float(form.get("distance_m") or 1),
                    scatter_fraction=float(form.get("scatter_fraction") or 0.001),
                    occupancy=float(form.get("occupancy") or 1),
                    limit_msv_week=float(form.get("limit_msv_week") or 0.02),
                    beam=beam,
                    material=material,
                    tvl_cm=tvl,
                )
                result["mode"] = "secondary"
            else:
                limit = form.get("limit_msv_week")
                preset = str(form.get("limit_preset") or "controlled")
                if preset in LIMIT_PRESETS and LIMIT_PRESETS[preset] is not None and not str(limit or "").strip():
                    limit_v = float(LIMIT_PRESETS[preset])
                else:
                    limit_v = float(limit or 0.1)
                result = primary_barrier(
                    workload_gy_week=float(form.get("workload_gy_week") or 0),
                    distance_m=float(form.get("distance_m") or 1),
                    use_factor=float(form.get("use_factor") or 1),
                    occupancy=float(form.get("occupancy") or 1),
                    limit_msv_week=limit_v,
                    beam=beam,
                    material=material,
                    tvl_cm=tvl,
                )
                result["mode"] = "primary"

            form_out = {k: form.get(k) for k in form.keys()}
            return _tpl(
                request, current_user=user, result=result, form=form_out, error=None,
            )
        except Exception as e:
            form_out = {k: form.get(k) for k in form.keys()} if form else {}
            return _tpl(
                request, current_user=user, result=None, form=form_out, error=str(e),
            )

    print("shielding_routes: /shielding OK")
    return True
