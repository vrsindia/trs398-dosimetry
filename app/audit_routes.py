"""Developer-only audit log viewer + request middleware."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

COOKIE = "dosepro_session"

# Paths we never log (noise / static)
_SKIP_PREFIXES = (
    "/static", "/favicon", "/health", "/utils-ping", "/generate-pdf-ping",
    "/users-db-status",
)


def register_audit_routes(app, templates):
    from app.auth import get_user_by_token
    from app import audit_log

    # Strip old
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
                # still log failed/anonymous POSTs to login
                if path in ("/login",) and method == "POST":
                    audit_log.log_event(
                        "login_attempt",
                        path=path,
                        method=method,
                        detail="status=%s" % getattr(response, "status_code", ""),
                        ip=_client_ip(request),
                    )
                return response
            username = getattr(user, "username", "") or ""
            role = getattr(user, "role", "") or ""
            action = "page_view" if method == "GET" else "change"
            if path == "/login" and method == "POST":
                action = "login"
            if path == "/logout":
                action = "logout"
            detail = "status=%s" % getattr(response, "status_code", "")
            audit_log.log_event(
                action,
                username=username,
                role=role,
                path=path,
                method=method,
                detail=detail,
                ip=_client_ip(request),
            )
        except Exception as e:
            print("audit_middleware:", e)
        return response

    @app.get("/audit-log", response_class=HTMLResponse)
    async def audit_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        if not _is_dev(user):
            return HTMLResponse(
                "<h1>Forbidden</h1><p>Audit log is developer only.</p><a href='/'>Home</a>",
                status_code=403,
            )
        events = audit_log.list_events(300)
        rows_html = []
        for e in events:
            rows_html.append(
                "<tr>"
                "<td class='small'>%s</td>"
                "<td>%s</td>"
                "<td class='small'>%s</td>"
                "<td><span class='badge'>%s</span></td>"
                "<td class='small'>%s %s</td>"
                "<td class='muted small'>%s</td>"
                "<td class='muted small'>%s</td>"
                "</tr>" % (
                    (e.get("created_at") or "")[:19].replace("T", " "),
                    e.get("username") or "—",
                    e.get("role") or "—",
                    e.get("action") or "—",
                    e.get("method") or "",
                    e.get("path") or "",
                    e.get("detail") or "",
                    e.get("ip") or "",
                )
            )
        body = "".join(rows_html) or "<tr><td colspan=7 class='muted'>No events yet. Run SQL app/supabase_audit_log.sql if table is missing.</td></tr>"
        err = audit_log.last_error()
        err_html = ("<div class='alert alert-warning'>%s</div>" % err) if err else ""
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Audit log — DOSE pro</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
<div class="container page-wrap">
  <div class="page-header">
    <h1>Audit log</h1>
    <p class="muted">Developer only. Logins, page visits, and form submissions (changes).</p>
  </div>
  {err_html}
  <div class="card result-card" style="overflow-x:auto">
    <table class="data-table">
      <thead>
        <tr>
          <th>Time (UTC)</th><th>User</th><th>Role</th><th>Action</th>
          <th>Path</th><th>Detail</th><th>IP</th>
        </tr>
      </thead>
      <tbody>
        {body}
      </tbody>
    </table>
  </div>
  <p style="margin-top:1rem">
    <a class="btn btn-secondary" href="/">Home</a>
    <a class="btn btn-ghost" href="/audit-log.json">JSON</a>
  </p>
</div>
</body>
</html>"""
        return HTMLResponse(html)

    @app.get("/audit-log.json")
    async def audit_json(request: Request):
        user = _user(request)
        if not user or not _is_dev(user):
            return JSONResponse({"error": "developer only"}, status_code=403)
        return JSONResponse({"events": audit_log.list_events(300), "error": audit_log.last_error()})

    print("audit_routes: /audit-log (developer only) + middleware")
    return True
