"""OAR constraints library — load/edit/delete from Supabase only."""
from __future__ import annotations

from fastapi import Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

COOKIE = "dosepro_session"


def register_fix_oar(app, templates):
    from app.auth import get_user_by_token
    from app.calculations.utils_extra import constraint_from_form
    from app import oar_store

    paths = {
        "/nt-constraints", "/nt-constraints/add",
        "/nt-constraints/edit", "/nt-constraints/delete",
        "/nt-constraints-db-status",
    }
    app.router.routes[:] = [
        r for r in app.router.routes
        if getattr(r, "path", None) not in paths
    ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _is_dev(user) -> bool:
        if not user:
            return False
        return (getattr(user, "role", "") or "").lower() in ("developer", "admin")

    def _tpl(request, **ctx):
        try:
            return templates.TemplateResponse(
                request=request, name="nt_constraints.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("nt_constraints.html", ctx)

    @app.get("/nt-constraints-db-status")
    async def oar_db_status():
        return JSONResponse(oar_store.status())

    @app.get("/nt-constraints", response_class=HTMLResponse)
    async def oar_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        msg = request.query_params.get("msg") or ""
        rows = oar_store.list_constraints()
        err = oar_store.last_error()
        return _tpl(
            request,
            current_user=user,
            constraints=rows,
            can_edit=_is_dev(user),
            message=msg.replace("+", " "),
            error=err if err and not rows else None,
            supabase_ok=oar_store.supabase_configured(),
        )

    @app.post("/nt-constraints/add")
    async def oar_add(
        request: Request,
        organ: str = Form(...),
        endpoint: str = Form(""),
        metric: str = Form("Dmax"),
        conventional_gy: str = Form(""),
        fx1_gy: str = Form(""),
        fx2_gy: str = Form(""),
        fx3_gy: str = Form(""),
        fx5_gy: str = Form(""),
        notes: str = Form(""),
    ):
        user = _user(request)
        if not user or not _is_dev(user):
            raise HTTPException(403, "Developer only")
        if not oar_store.supabase_configured():
            return RedirectResponse(
                "/nt-constraints?msg=Supabase+not+configured", 303,
            )
        row = constraint_from_form(
            organ, endpoint, metric,
            conventional_gy, fx1_gy, fx2_gy, fx3_gy, fx5_gy, notes,
        )
        saved = oar_store.upsert_constraint(row)
        if not saved:
            return RedirectResponse(
                "/nt-constraints?msg=Save+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/nt-constraints?msg=Constraint+added", 303)

    @app.post("/nt-constraints/edit")
    async def oar_edit(
        request: Request,
        id: str = Form(""),
        index: str = Form(""),  # legacy ignored
        organ: str = Form(...),
        endpoint: str = Form(""),
        metric: str = Form("Dmax"),
        conventional_gy: str = Form(""),
        fx1_gy: str = Form(""),
        fx2_gy: str = Form(""),
        fx3_gy: str = Form(""),
        fx5_gy: str = Form(""),
        notes: str = Form(""),
    ):
        user = _user(request)
        if not user or not _is_dev(user):
            raise HTTPException(403, "Developer only")
        cid = (id or "").strip()
        if not cid:
            return RedirectResponse("/nt-constraints?msg=Missing+constraint+id", 303)
        row = constraint_from_form(
            organ, endpoint, metric,
            conventional_gy, fx1_gy, fx2_gy, fx3_gy, fx5_gy, notes,
            id=cid,
        )
        saved = oar_store.upsert_constraint(row)
        if not saved:
            return RedirectResponse(
                "/nt-constraints?msg=Update+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/nt-constraints?msg=Constraint+updated", 303)

    @app.post("/nt-constraints/delete")
    async def oar_delete(
        request: Request,
        id: str = Form(""),
        index: str = Form(""),  # legacy ignored
    ):
        user = _user(request)
        if not user or not _is_dev(user):
            raise HTTPException(403, "Developer only")
        cid = (id or "").strip()
        if not cid:
            return RedirectResponse("/nt-constraints?msg=Missing+constraint+id", 303)
        ok = oar_store.delete_constraint(cid)
        if not ok:
            return RedirectResponse(
                "/nt-constraints?msg=Delete+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/nt-constraints?msg=Constraint+deleted", 303)

    print("fix_oar: OAR constraints use Supabase only")
    return True
