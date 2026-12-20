"""User DB status + force sync all users to Supabase."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, HTMLResponse

COOKIE = "dosepro_session"


def register_user_sync_routes(app, templates=None):
    from app.auth import get_user_by_token, list_users

    def _admin(request: Request):
        try:
            # Ensure users hydrated from Supabase when memory is empty
            try:
                from app.auth_supabase import hydrate_users_from_supabase
                from app.auth import list_users as _lu
                if not _lu():
                    hydrate_users_from_supabase()
            except Exception:
                pass
            user = get_user_by_token(request.cookies.get(COOKIE))
            if not user:
                return None
            role = (getattr(user, "role", "") or "").lower()
            if role in ("developer", "admin"):
                return user
            try:
                if user.has("user_manage"):
                    return user
            except Exception:
                pass
            return None
        except Exception:
            return None

    for path in ("/users-db-status", "/users/sync-to-supabase"):
        app.router.routes[:] = [
            r for r in list(app.router.routes)
            if getattr(r, "path", None) != path
        ]

    @app.get("/users-db-status")
    async def users_db_status(request: Request):
        user = _admin(request)
        if not user:
            # Friendly redirect instead of raw JSON error
            wants_json = "application/json" in (request.headers.get("accept") or "")
            if wants_json:
                return JSONResponse(
                    {"error": "login as developer/admin", "hint": "Open while signed in, same browser"},
                    status_code=401,
                )
            return RedirectResponse("/login?next=/users-db-status", 303)

        import os
        from app.user_store import load_users_supabase, load_users_json, _supabase_creds

        url, key = _supabase_creds()
        sb_rows = load_users_supabase()
        js_rows = load_users_json()
        payload = {
            "ok": True,
            "signed_in_as": getattr(user, "username", ""),
            "role": getattr(user, "role", ""),
            "supabase_url_set": bool(url),
            "supabase_key_set": bool(key),
            "key_looks_like_service_role": ("service_role" in (key or "")) or (
                (key or "").startswith("eyJ") and len(key or "") > 100
            ),
            "memory_users": [u.username for u in list_users()],
            "supabase_users": [r.get("username") for r in (sb_rows or [])],
            "json_users": [r.get("username") for r in (js_rows or [])],
            "supabase_count": len(sb_rows or []),
            "json_count": len(js_rows or []),
        }

        # Browser: readable HTML page
        accept = request.headers.get("accept") or ""
        if "text/html" in accept or "application/json" not in accept:
            rows = "".join(
                "<tr><th style='text-align:left;padding:0.35rem 0.75rem'>%s</th>"
                "<td style='padding:0.35rem 0.75rem'>%s</td></tr>"
                % (k, payload[k])
                for k in payload
            )
            html = (
                "<!DOCTYPE html><html><head><meta charset=utf-8>"
                "<title>Users Supabase status</title>"
                "<link rel=stylesheet href=/static/style.css>"
                "</head><body><div class='container page-wrap'>"
                "<div class='page-header'><h1>Users · Supabase status</h1>"
                "<p class='muted'>Signed in as %s (%s)</p></div>"
                "<div class='card'><table class='data-table'>%s</table></div>"
                "<p><a class='btn btn-secondary' href='/users'>← Users</a> "
                "<a class='btn btn-secondary' href='/'>Home</a></p>"
                "</div></body></html>"
            ) % (payload.get("signed_in_as"), payload.get("role"), rows)
            return HTMLResponse(html)

        return JSONResponse(payload)

    @app.post("/users/sync-to-supabase")
    async def users_sync(request: Request):
        if not _admin(request):
            return RedirectResponse("/login?next=/users", 303)
        from app.user_store import sync_all_memory_users_to_supabase

        result = sync_all_memory_users_to_supabase()
        msg = "Synced+%d+to+Supabase" % result.get("saved_count", 0)
        if result.get("failed_count"):
            msg += "+failed+" + "+".join(result.get("failed") or [])
        return RedirectResponse("/users?msg=" + msg, 303)

    @app.get("/users/sync-to-supabase")
    async def users_sync_get(request: Request):
        if not _admin(request):
            return RedirectResponse("/login?next=/users", 303)
        from app.user_store import sync_all_memory_users_to_supabase

        result = sync_all_memory_users_to_supabase()
        msg = "Synced+%d+to+Supabase" % result.get("saved_count", 0)
        return RedirectResponse("/users?msg=" + msg, 303)

    print("user_sync_routes: status HTML + auth redirect")
    return True
