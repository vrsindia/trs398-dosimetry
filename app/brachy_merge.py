"""Merge Brachytherapy (source strength) + Brachy source QA under /brachy hub."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

QA_SECTIONS = {
    "ton_toff", "timer_error", "linearity", "decay",
    "single", "multi", "contamination", "position", "leakage", "survey",
}


def install(app, templates=None):
    if templates is None:
        try:
            from app.main import templates as templates
        except Exception:
            pass

    # Redirect old QA entry points into unified hub
    @app.get("/brachy-source-qa")
    async def brachy_qa_redirect(request: Request):
        sec = request.query_params.get("section") or "ton_toff"
        if sec not in QA_SECTIONS:
            sec = "ton_toff"
        return RedirectResponse("/brachy?section=" + sec, 303)

    # Override GET /brachy to dispatch strength vs QA
    # Strip existing GET /brachy if possible, then register dispatcher last
    for r in list(app.router.routes):
        path = getattr(r, "path", None)
        methods = getattr(r, "methods", set()) or set()
        if path == "/brachy" and "GET" in methods:
            try:
                app.router.routes.remove(r)
            except ValueError:
                pass

    @app.get("/brachy", response_class=HTMLResponse)
    async def brachy_hub(request: Request):
        from app.auth import get_user_by_token
        user = None
        try:
            user = get_user_by_token(request.cookies.get("dosepro_session"))
        except Exception:
            pass
        if not user:
            return RedirectResponse("/login", 303)

        section = (request.query_params.get("section") or "strength").strip()
        if section in QA_SECTIONS:
            # Render QA page with shared context via brachy_qa template
            try:
                from app.calculations import brachy_source_qa as bsq
                from app.brachy_qa_tolerances import ensure_brachy_tolerances
                ensure_brachy_tolerances()
                ctx = {
                    "current_user": user,
                    "section": section,
                    "result": None,
                    "error": "",
                    "message": "",
                    "saved_id": "",
                    "chart": None,
                    "can_save": False,
                    "sources": bsq.list_sources() if hasattr(bsq, "list_sources") else [],
                    "tol_display": None,
                    "images": [],
                    "unified_hub": True,
                }
                try:
                    return templates.TemplateResponse(
                        request=request, name="brachy_source_qa.html", context=ctx,
                    )
                except TypeError:
                    ctx["request"] = request
                    return templates.TemplateResponse("brachy_source_qa.html", ctx)
            except Exception as e:
                # Fallback: redirect to legacy path if QA render fails
                print("brachy_hub QA render:", e)
                return RedirectResponse("/brachy-source-qa?section=" + section + "&noredirect=1", 303)

        # Default: source strength page
        ctx = {
            "current_user": user,
            "section": "strength",
            "inputs": None,
            "result": None,
            "error": "",
            "message": "",
        }
        try:
            return templates.TemplateResponse(
                request=request, name="brachy.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("brachy.html", ctx)

    # Allow legacy QA URL with noredirect=1 to avoid loops if still needed
    @app.get("/brachy-source-qa/legacy")
    async def brachy_qa_legacy():
        return RedirectResponse("/brachy?section=ton_toff", 303)

    print("brachy_merge: unified hub at /brachy")
    return True
