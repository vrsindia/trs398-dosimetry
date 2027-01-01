"""TMR / PDD / OF interpolator routes."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

COOKIE = "dosepro_session"

SAMPLE_TMR = """# depth_cm  TMR
0 1.000
5 0.905
10 0.820
15 0.745
20 0.680
25 0.620
30 0.565"""

SAMPLE_OF = """# field_cm  OF
4 0.920
6 0.955
8 0.980
10 1.000
12 1.015
15 1.035
20 1.055"""


def register_tmr_routes(app, templates):
    from app.auth import get_user_by_token
    from app.calculations.tmr_pdd import run_query, parse_xy_table

    for path in ("/tmr-pdd", "/tmr", "/pdd-of"):
        app.router.routes[:] = [
            r for r in app.router.routes if getattr(r, "path", None) != path
        ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _tpl(request, **ctx):
        ctx.setdefault("sample_tmr", SAMPLE_TMR)
        ctx.setdefault("sample_of", SAMPLE_OF)
        try:
            return templates.TemplateResponse(
                request=request, name="tmr_pdd.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("tmr_pdd.html", ctx)

    @app.get("/tmr-pdd", response_class=HTMLResponse)
    @app.get("/tmr", response_class=HTMLResponse)
    async def tmr_get(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/tmr-pdd", 303)
        return _tpl(
            request, current_user=user, result=None, form=None, error=None,
        )

    @app.post("/tmr-pdd", response_class=HTMLResponse)
    @app.post("/tmr", response_class=HTMLResponse)
    async def tmr_post(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/tmr-pdd", 303)
        form = await request.form()
        try:
            table = str(form.get("table_text") or "")
            quantity = str(form.get("quantity") or "TMR")
            method = str(form.get("method") or "linear")
            xq = float(form.get("query_x") or 0)
            result = run_query(table, xq, method=method, quantity=quantity)
            form_out = {
                "table_text": table,
                "quantity": quantity,
                "method": method,
                "query_x": xq,
            }
            return _tpl(
                request, current_user=user, result=result, form=form_out, error=None,
            )
        except Exception as e:
            form_out = {k: form.get(k) for k in form.keys()} if form else {}
            return _tpl(
                request, current_user=user, result=None, form=form_out, error=str(e),
            )

    print("tmr_routes: /tmr-pdd OK")
    return True
