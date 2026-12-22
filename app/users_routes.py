"""User directory — edit settings at /users/{id}/update."""
from __future__ import annotations

from fastapi import Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse

from app import auth as auth_mod
from app.auth import (
    get_user_by_token, list_users,
    ROLES, SECTION_LABELS, PERM_LABELS, ALL_SECTION_PERMS,
    PERM_CALCULATE, PERM_TUNE, PERM_LIBRARY_VIEW, PERM_LIBRARY_EDIT,
    PERM_APPROVE, PERM_USER_MANAGE, PERM_DEPT_EDIT, PERM_HISTORY_VIEW,
    PERM_ADMIN_PANEL,
)

COOKIE = "dosepro_session"
TEMPLATE = "users_dir.html"

SYSTEM_PERMS = [
    PERM_CALCULATE, PERM_TUNE, PERM_LIBRARY_VIEW, PERM_LIBRARY_EDIT,
    PERM_APPROVE, PERM_USER_MANAGE, PERM_DEPT_EDIT, PERM_HISTORY_VIEW,
    PERM_ADMIN_PANEL,
]
SECTION_PERMS = list(ALL_SECTION_PERMS)
_KEEP_PATHS = {"/users-db-status", "/users/sync-to-supabase", "/users/reload-from-supabase"}


def _persist(user) -> str:
    try:
        from app.user_store import persist_user, last_save_error
        ok = persist_user(user)
        if ok:
            return "saved_to_supabase"
        err = last_save_error()
        print("users_routes _persist failed:", err)
        return "supabase_save_failed"
    except Exception as e:
        print("users_routes _persist:", e)
        return "persist_error"


def _collect_perms(form) -> set:
    """Read checkboxes named perm_<key> or multi permissions."""
    perms = set()
    try:
        items = list(form.multi_items()) if hasattr(form, "multi_items") else []
    except Exception:
        items = []
    if not items:
        try:
            items = [(k, form.get(k)) for k in form.keys()]
        except Exception:
            items = []
    for k, v in items:
        key = str(k or "")
        val = str(v or "")
        if key.startswith("perm_") and val in ("1", "on", "true", "True", "yes"):
            perms.add(key[5:])  # strip perm_
        elif key == "permissions" and val:
            perms.add(val)
    return perms


def _reload_from_supabase() -> tuple:
    try:
        from app.user_store import hydrate_auth_users, load_users_supabase
        sb = load_users_supabase()
        n = hydrate_auth_users()
        return n, "", len(sb or [])
    except Exception as e:
        print("reload_from_supabase:", e)
        return 0, str(e), 0


def register_users_routes(app, templates):
    kept = []
    for r in list(app.router.routes):
        path = getattr(r, "path", None)
        if path in _KEEP_PATHS:
            kept.append(r)
            continue
        if path in ("/users", "/users/add") or (
            path and str(path).startswith("/users/")
        ):
            continue
        kept.append(r)
    app.router.routes[:] = kept

    def _require_admin(request: Request):
        user = get_user_by_token(request.cookies.get(COOKIE))
        if not user:
            return None
        role = (getattr(user, "role", "") or "").lower()
        if role in ("developer", "admin"):
            return user
        try:
            if user.has(PERM_USER_MANAGE):
                return user
        except Exception:
            pass
        return None

    def _ctx(user, message="", error=""):
        n_mem, err, n_sb = _reload_from_supabase()
        if err:
            error = (error + " | " if error else "") + err
        users = list_users()
        db_msg = ""
        try:
            from app.user_store import _supabase_creds
            url, key = _supabase_creds()
            if not url or not key:
                db_msg = " Warning: Supabase not connected — users may be lost on restart."
            else:
                db_msg = " Supabase users: %d · Loaded in app: %d" % (n_sb, n_mem)
        except Exception:
            pass
        return {
            "current_user": user,
            "users": users,
            "roles": list(ROLES),
            "section_labels": SECTION_LABELS,
            "perm_labels": PERM_LABELS,
            "task_labels": PERM_LABELS,
            "system_perms": SYSTEM_PERMS,
            "task_perms": SYSTEM_PERMS,
            "section_perms": SECTION_PERMS,
            "message": message,
            "error": error,
            "db_msg": db_msg,
        }

    def _tpl(request, ctx):
        try:
            return templates.TemplateResponse(
                request=request, name=TEMPLATE, context=ctx,
            )
        except TypeError:
            ctx = dict(ctx)
            ctx["request"] = request
            return templates.TemplateResponse(TEMPLATE, ctx)

    @app.get("/users", response_class=HTMLResponse)
    async def users_page(request: Request):
        user = _require_admin(request)
        if not user:
            return RedirectResponse("/login", 303)
        msg = (request.query_params.get("msg") or "").replace("+", " ")
        return _tpl(request, _ctx(user, message=msg))

    @app.post("/users/reload-from-supabase")
    @app.get("/users/reload-from-supabase")
    async def users_reload(request: Request):
        user = _require_admin(request)
        if not user:
            return RedirectResponse("/login", 303)
        n, err, n_sb = _reload_from_supabase()
        if err:
            return RedirectResponse("/users?msg=Reload+error:+" + err[:60].replace(" ", "+"), 303)
        return RedirectResponse(
            "/users?msg=Reloaded+%d+users+from+Supabase+(%d+rows)" % (n, n_sb),
            303,
        )

    @app.post("/users/add")
    async def users_add(
        request: Request,
        username: str = Form(""),
        full_name: str = Form(""),
        password: str = Form(""),
        role: str = Form("physicist"),
    ):
        user = _require_admin(request)
        if not user:
            return RedirectResponse("/login", 303)
        try:
            try:
                from app.user_store import patch_auth_persistence
                patch_auth_persistence()
            except Exception:
                pass
            _reload_from_supabase()
            new_u = auth_mod.create_user(
                str(username).strip(),
                str(password),
                str(full_name).strip() or str(username).strip(),
                str(role).strip() or "physicist",
                created_by=getattr(user, "username", "") or "",
            )
            status = _persist(new_u)
            if status in ("saved_to_supabase", "saved"):
                _reload_from_supabase()
                msg = "User+created+and+saved+to+Supabase" if status == "saved_to_supabase" else "User+created+(local)"
                return RedirectResponse("/users?msg=" + msg, 303)
            try:
                from app.user_store import last_save_error
                detail = last_save_error() or status
            except Exception:
                detail = status
            return _tpl(
                request,
                _ctx(
                    user,
                    message="User created in session but NOT saved to Supabase.",
                    error="Supabase save failed: " + str(detail)[:200],
                ),
            )
        except Exception as e:
            return _tpl(request, _ctx(user, error=str(e)))

    async def _users_update(request: Request, uid: str):
        user = _require_admin(request)
        if not user:
            return RedirectResponse("/login", 303)
        try:
            form = await request.form()
            full_name = str(form.get("full_name") or "")
            role = str(form.get("role") or "physicist")
            password = str(form.get("password") or "")
            active_raw = str(form.get("active") or "1")
            active = active_raw in ("1", "on", "true", "True", "yes")
            perms = _collect_perms(form)
            kwargs = {
                "full_name": full_name,
                "role": role,
                "active": active,
                "permissions": perms,
            }
            if password.strip():
                kwargs["password"] = password.strip()
            updated = auth_mod.update_user(uid, **kwargs)
            if not updated:
                return _tpl(request, _ctx(user, error="User not found"))
            st = _persist(updated)
            if st not in ("saved_to_supabase", "saved"):
                try:
                    from app.user_store import last_save_error
                    detail = last_save_error() or st
                except Exception:
                    detail = st
                return _tpl(
                    request,
                    _ctx(
                        user,
                        message="Settings updated in session.",
                        error="Supabase save failed: " + str(detail)[:160],
                    ),
                )
            _reload_from_supabase()
            return RedirectResponse("/users?msg=User+settings+saved", 303)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return _tpl(request, _ctx(user, error=str(e)))

    # Template posts to /update — also keep /edit alias
    @app.post("/users/{uid}/update")
    async def users_update(request: Request, uid: str):
        return await _users_update(request, uid)

    @app.post("/users/{uid}/edit")
    async def users_edit(request: Request, uid: str):
        return await _users_update(request, uid)

    @app.post("/users/{uid}/delete")
    async def users_delete(request: Request, uid: str):
        user = _require_admin(request)
        if not user:
            return RedirectResponse("/login", 303)
        try:
            auth_mod.delete_user(uid)
            try:
                from app.user_store import remove_user
                remove_user(uid)
            except Exception as e:
                print("delete persist:", e)
            _reload_from_supabase()
            return RedirectResponse("/users?msg=User+deleted", 303)
        except Exception as e:
            return _tpl(request, _ctx(user, error=str(e)))

    print("users_routes: /users/{id}/update + /edit registered")
    return True
