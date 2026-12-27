"""OAR constraints — view in Utilities; add/edit only from Libraries."""
from __future__ import annotations

import json
from fastapi import Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

COOKIE = "dosepro_session"


def _form_dict(form) -> dict:
    keys = [
        "id", "organ", "endpoint", "metric", "notes",
        "references_json",
        "ref_title", "ref_authors", "ref_year", "ref_doi", "ref_url", "ref_citation",
    ]
    for fx in ("conventional", "fx1", "fx2", "fx3", "fx5"):
        keys.append("%s_mandatory_gy" % fx)
        keys.append("%s_optional_gy" % fx)
    out = {}
    for k in keys:
        v = form.get(k)
        out[k] = "" if v is None else str(v)

    refs = []
    raw = (out.get("references_json") or "").strip()
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                refs = data
        except Exception:
            refs = []

    if not refs:
        i = 0
        while i < 20:
            t = (form.get("ref_title_%d" % i) or "").strip()
            a = (form.get("ref_authors_%d" % i) or "").strip()
            y = (form.get("ref_year_%d" % i) or "").strip()
            d = (form.get("ref_doi_%d" % i) or "").strip()
            u = (form.get("ref_url_%d" % i) or "").strip()
            c = (form.get("ref_citation_%d" % i) or "").strip()
            if not any([t, a, y, d, u, c]):
                if i > 0 and i >= len(refs) + 2:
                    break
                i += 1
                continue
            refs.append({
                "title": t, "authors": a, "year": y,
                "doi": d, "url": u, "citation": c,
            })
            i += 1

    out["references"] = refs
    out["references_json"] = json.dumps(refs)
    return out


def register_fix_oar(app, templates):
    from app.auth import get_user_by_token
    from app.calculations.utils_extra import constraint_from_form
    from app import oar_store

    paths = {
        "/nt-constraints", "/nt-constraints/add",
        "/nt-constraints/edit", "/nt-constraints/delete",
        "/nt-constraints-db-status",
        "/library/oar-constraints",
        "/library/oar-constraints/add",
        "/library/oar-constraints/edit",
        "/library/oar-constraints/delete",
    }
    app.router.routes[:] = [
        r for r in app.router.routes
        if getattr(r, "path", None) not in paths
    ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _is_editor(user) -> bool:
        if not user:
            return False
        role = (getattr(user, "role", "") or "").lower()
        if role in ("developer", "admin"):
            return True
        try:
            return user.has("library_edit") or user.has("sec_nt_constraints")
        except Exception:
            return False

    def _tpl(request, name, **ctx):
        try:
            return templates.TemplateResponse(
                request=request, name=name, context=ctx,
            )
        except TypeError:
            ctx = dict(ctx)
            ctx["request"] = request
            return templates.TemplateResponse(name, ctx)

    @app.get("/nt-constraints-db-status")
    async def oar_db_status():
        return JSONResponse(oar_store.status())

    # ---- Utility: view only ----
    @app.get("/nt-constraints", response_class=HTMLResponse)
    async def oar_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/nt-constraints", 303)
        rows = oar_store.list_constraints()
        err = oar_store.last_error()
        return _tpl(
            request,
            "nt_constraints.html",
            current_user=user,
            constraints=rows,
            can_edit=False,  # never add from utility
            message=(request.query_params.get("msg") or "").replace("+", " "),
            error=err if err and not rows else None,
            supabase_ok=oar_store.supabase_configured(),
            library_url="/library/oar-constraints",
        )

    # Block old utility write URLs → redirect to library
    @app.post("/nt-constraints/add")
    @app.post("/nt-constraints/edit")
    @app.post("/nt-constraints/delete")
    async def oar_write_blocked(request: Request):
        return RedirectResponse(
            "/library/oar-constraints?msg=Add+or+edit+constraints+only+from+Libraries",
            303,
        )

    # ---- Library: add / edit / delete ----
    @app.get("/library/oar-constraints", response_class=HTMLResponse)
    async def oar_library_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/library/oar-constraints", 303)
        if not _is_editor(user):
            return RedirectResponse("/nt-constraints?msg=View+only.+Editors+use+Libraries",
                                    303)
        rows = oar_store.list_constraints()
        err = oar_store.last_error()
        msg = (request.query_params.get("msg") or "").replace("+", " ")
        return _tpl(
            request,
            "oar_library.html",
            current_user=user,
            constraints=rows,
            can_edit=True,
            message=msg,
            error=err if err and not rows else None,
            supabase_ok=oar_store.supabase_configured(),
        )

    @app.post("/library/oar-constraints/add")
    async def oar_lib_add(request: Request):
        user = _user(request)
        if not user or not _is_editor(user):
            raise HTTPException(403, "Editor only")
        if not oar_store.supabase_configured():
            return RedirectResponse("/library/oar-constraints?msg=Supabase+not+configured", 303)
        form = await request.form()
        data = _form_dict(form)
        data["id"] = ""
        row = constraint_from_form(data)
        saved = oar_store.upsert_constraint(row)
        if not saved:
            return RedirectResponse(
                "/library/oar-constraints?msg=Save+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/library/oar-constraints?msg=Constraint+added", 303)

    @app.post("/library/oar-constraints/edit")
    async def oar_lib_edit(request: Request):
        user = _user(request)
        if not user or not _is_editor(user):
            raise HTTPException(403, "Editor only")
        form = await request.form()
        data = _form_dict(form)
        if not (data.get("id") or "").strip():
            return RedirectResponse("/library/oar-constraints?msg=Missing+constraint+id", 303)
        row = constraint_from_form(data)
        saved = oar_store.upsert_constraint(row)
        if not saved:
            return RedirectResponse(
                "/library/oar-constraints?msg=Update+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/library/oar-constraints?msg=Constraint+updated", 303)

    @app.post("/library/oar-constraints/delete")
    async def oar_lib_delete(request: Request, id: str = Form("")):
        user = _user(request)
        if not user or not _is_editor(user):
            raise HTTPException(403, "Editor only")
        cid = (id or "").strip()
        if not cid:
            return RedirectResponse("/library/oar-constraints?msg=Missing+constraint+id", 303)
        ok = oar_store.delete_constraint(cid)
        if not ok:
            return RedirectResponse(
                "/library/oar-constraints?msg=Delete+failed:+" + (oar_store.last_error() or "error")[:80],
                303,
            )
        return RedirectResponse("/library/oar-constraints?msg=Constraint+deleted", 303)

    print("fix_oar: utility view-only; library add/edit")
    return True
