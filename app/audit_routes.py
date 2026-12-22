"""Developer-only audit log + request middleware."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

COOKIE = "dosepro_session"

_SKIP_PREFIXES = (
    "/static", "/favicon", "/health", "/utils-ping", "/generate-pdf-ping",
    "/users-db-status", "/audit-log",
)


def register_audit_routes(app, templates):
    from app.auth import get_user_by_token
    from app import audit_log

    # Remove prior /audit-log handlers so ours wins (developer-only, with template)
    app.router.routes[:] = [
        r for r in app.router.routes
        if getattr(r, "path", None) not in ("/audit-log", "/audit-log.json")
    ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _is_dev(user) -> bool:
        if not user:
            return False
        return (getattr(user, "role", "") or "").lower() == "developer"

    def _client_ip(request: Request) -> str:
        xf = request.headers.get("x-forwarded-for") or ""
        if xf:
            return xf.split(",")[0].strip()
        if request.client:
            return request.client.host or ""
        return ""

    def _tpl(request, **ctx):
        try:
            return templates.TemplateResponse(
                request=request, name="audit_log.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("audit_log.html", ctx)

    # Avoid double middleware if re-registered
    if not getattr(app.state, "_dosepro_audit_mw", False):
        @app.middleware("http")
        async def audit_middleware(request: Request, call_next):
            path = request.url.path or ""
            method = request.method or "GET"
            response = await call_next(request)
            try:
                if any(path.startswith(p) for p in _SKIP_PREFIXES):
                    return response
                user = _user(request)
                if not user:
                    if path in ("/login",) and method == "POST":
                        audit_log.log_event(
                            "login_attempt",
                            path=path,
                            method=method,
                            detail="status=%s" % getattr(response, "status_code", ""),
                            ip=_client_ip(request),
                            entity="login",
                        )
                    return response
                username = getattr(user, "username", "") or ""
                role = getattr(user, "role", "") or ""
                action = "page_view" if method == "GET" else "change"
                if path == "/login" and method == "POST":
                    action = "login"
                if path == "/logout":
                    action = "logout"
                audit_log.log_event(
                    action,
                    username=username,
                    role=role,
                    path=path,
                    method=method,
                    detail="status=%s" % getattr(response, "status_code", ""),
                    ip=_client_ip(request),
                    entity=action,
                )
            except Exception as e:
                print("audit_middleware:", e)
            return response

        app.state._dosepro_audit_mw = True

    @app.get("/audit-log", response_class=HTMLResponse)
    async def audit_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login?next=/audit-log", 303)
        if not _is_dev(user):
            return HTMLResponse(
                "<!DOCTYPE html><html><body style='font-family:sans-serif;padding:2rem'>"
                "<h1>Forbidden</h1><p>Audit log is <strong>developer only</strong>.</p>"
                "<p><a href='/'>Home</a></p></body></html>",
                status_code=403,
            )
        entity = request.query_params.get("entity") or ""
        rows = audit_log.list_events(300, entity=entity)
        return _tpl(
            request,
            current_user=user,
            rows=rows,
            entity=entity,
            error=audit_log.last_error() or None,
        )

    @app.get("/audit-log.json")
    async def audit_json(request: Request):
        user = _user(request)
        if not user or not _is_dev(user):
            return JSONResponse({"error": "developer only"}, status_code=403)
        return JSONResponse({
            "events": audit_log.list_events(300),
            "error": audit_log.last_error(),
        })

    print("audit_routes: /audit-log developer-only + middleware")
    return True
