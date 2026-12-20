"""OAR constraints — mandatory/optional doses, references; Supabase only."""
from __future__ import annotations

from fastapi import Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

COOKIE = "dosepro_session"


def _form_dict(form) -> dict:
    keys = [
        "id", "organ", "endpoint", "metric", "notes",
        "ref_title", "ref_authors", "ref_year", "ref_doi", "ref_url", "ref_citation",
    ]
    for fx in ("conventional", "fx1", "fx2", "fx3", "fx5"):
        keys.append("%s_mandatory_gy" % fx)
        keys.append("%s_optional_gy" % fx)
    out = {}
    for k in keys:
        v = form.get(k)
        out[k] = "" if v is None else str(v)
    return out


def register_fix_oar(app, templates):
    from app.auth import get_user_by_token
    from app.calculations.utils_extra import constraint_from_form
    from app import oar_store

    paths = {
        "/nt-constraints", "/nt-constraints/add",
        "/nt-constraints/edit", "/nt-constraints/delete",
        "/nt-constraints-db-status",
        "/nt-constraints/seed-iba",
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

    @app.post("/nt-constraints/seed-iba")
    @app.get("/nt-constraints/seed-iba")
    async def oar_seed_iba(request: Request):
        user = _user(request)
        if not user or not _is_dev(user):
            raise HTTPException(403, "Developer only")
        try:
            from app.oar_seed_iba import seed_iba_constraints
            result = seed_iba_constraints(replace_matching=True)
        except Exception as e:
            return RedirectResponse(
                "/nt-constraints?msg=IBA+seed+error:+" + str(e)[:80].replace(" ", "+"),
                303,
            )
        if not result.get("ok") and result.get("saved", 0) == 0:
            err = result.get("error") or result.get("last_error") or "failed"
            return RedirectResponse(
                "/nt-constraints?msg=IBA+seed+failed:+" + str(err)[:80].replace(" ", "+"),
                303,
            )
        msg = "IBA+seeded+%d+of+%d+constraints" % (
            result.get("saved", 0), result.get("total_seed", 0),
        )
        if result.get("failed_count"):
            msg += "+(%d+failed)" % result["failed_count"]
        return RedirectResponse("/nt-constraints?msg=" + msg, 303)

    @app.post("/nt-constraints/add")
    async def oar_add(request: Request):
        user = _user(request)
        if not user or not _is_dev(user):
            raise HTTPException(403, "Developer only")
        if not oar_store.supabase_configured():
            return RedirectResponse("/nt-constraints?msg=Supabase+not+configured", 303)
        form = await request.form()
        data = _form_dict(form)
        data["id"] = ""
        row = constraint_from_form(data)
        saved = oar_store.upsert_constraint(row)
        if not saved:
            return RedirectResponse(
                "/nt-constraints?msg=Save+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/nt-constraints?msg=Constraint+added", 303)

    @app.post("/nt-constraints/edit")
    async def oar_edit(request: Request):
        user = _user(request)
        if not user or not _is_dev(user):
            raise HTTPException(403, "Developer only")
        form = await request.form()
        data = _form_dict(form)
        if not (data.get("id") or "").strip():
            return RedirectResponse("/nt-constraints?msg=Missing+constraint+id", 303)
        row = constraint_from_form(data)
        saved = oar_store.upsert_constraint(row)
        if not saved:
            return RedirectResponse(
                "/nt-constraints?msg=Update+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/nt-constraints?msg=Constraint+updated", 303)

    @app.post("/nt-constraints/delete")
    async def oar_delete(request: Request, id: str = Form("")):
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

    print("fix_oar: IBA seed + mandatory/optional + references")
    return True
