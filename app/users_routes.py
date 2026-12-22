"""User directory — create/edit without wiping failed Supabase saves."""
from __future__ import annotations

from fastapi import Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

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
_KEEP_PATHS = {"/users-db-status", "/users/sync-to-supabase", "/users/reload-from-supabase", "/users/test-write"}


def _persist(user) -> str:
    try:
        from app.user_store import persist_user, last_save_error
        ok = persist_user(user)
        if ok:
            return "saved_to_supabase"
        return "supabase_save_failed:" + (last_save_error() or "unknown")
    except Exception as e:
        print("users_routes _persist:", e)
        return "persist_error:" + str(e)


def _collect_perms(form) -> set:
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
            perms.add(key[5:])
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

    def _ctx(user, message="", error="", do_reload=True):
        if do_reload:
            n_mem, err, n_sb = _reload_from_supabase()
            if err:
                error = (error + " | " if error else "") + err
        else:
            n_mem = len(list_users())
            n_sb = 0
        users = list_users()
        db_msg = ""
        try:
            from app.user_store import _supabase_creds, last_save_error
            url, key = _supabase_creds()
            if not url or not key:
                db_msg = " Warning: Supabase not connected."
            else:
                db_msg = " Supabase users: %d · Loaded in app: %d" % (n_sb, n_mem)
            le = last_save_error()
            if le and not error:
                error = "Last Supabase write: " + le[:240]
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
            "/users?msg=Reloaded+%d+users+(%d+in+Supabase)" % (n, n_sb), 303,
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

            uname = str(username).strip().lower()
            if not uname:
                return _tpl(request, _ctx(user, error="Username is required", do_reload=False))
            if not str(password):
                return _tpl(request, _ctx(user, error="Password is required", do_reload=False))

            # Do NOT reload before create — keeps in-memory list stable
            new_u = auth_mod.create_user(
                uname,
                str(password),
                str(full_name).strip() or uname,
                str(role).strip() or "physicist",
                created_by=getattr(user, "username", "") or "",
            )
            # create_user may already persist via patch; call again for certainty
            status = _persist(new_u)
            if status == "saved_to_supabase":
                _reload_from_supabase()
                return RedirectResponse("/users?msg=User+created+and+saved+to+Supabase", 303)

            # Keep user visible: do not reload from Supabase (would drop them)
            detail = status
            try:
                from app.user_store import last_save_error
                detail = last_save_error() or status
            except Exception:
                pass
            return _tpl(
                request,
                _ctx(
                    user,
                    message="User created in app (local). Supabase write failed — see error.",
                    error=str(detail)[:400],
                    do_reload=False,  # critical: keep new user on screen
                ),
            )
        except Exception as e:
            return _tpl(request, _ctx(user, error=str(e), do_reload=False))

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
                return _tpl(request, _ctx(user, error="User not found", do_reload=False))
            st = _persist(updated)
            if st != "saved_to_supabase":
                try:
                    from app.user_store import last_save_error
                    detail = last_save_error() or st
                except Exception:
                    detail = st
                return _tpl(
                    request,
                    _ctx(
                        user,
                        message="Settings updated in app.",
                        error="Supabase: " + str(detail)[:300],
                        do_reload=False,
                    ),
                )
            _reload_from_supabase()
            return RedirectResponse("/users?msg=User+settings+saved", 303)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return _tpl(request, _ctx(user, error=str(e), do_reload=False))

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
            return _tpl(request, _ctx(user, error=str(e), do_reload=False))

    @app.get("/users/test-write")
    async def users_test_write(request: Request):
        """Developer diagnostic: try writing a throwaway row and report the error."""
        user = _require_admin(request)
        if not user:
            return RedirectResponse("/login", 303)
        from app.user_store import save_user_supabase, last_save_error, load_users_supabase, _supabase_creds
        import uuid

        class _T:
            pass

        t = _T()
        t.id = "test-" + uuid.uuid4().hex[:8]
        t.username = "zz_test_write"
        t.full_name = "Test Write"
        t.role = "observer"
        t.password_hash = "x"
        t.salt = "y"
        t.active = True
        t.permissions = set()
        t.created_by = "test"

        ok = save_user_supabase(t)
        url, key = _supabase_creds()
        return JSONResponse({
            "write_ok": ok,
            "last_error": last_save_error(),
            "supabase_url_set": bool(url),
            "key_prefix": (key[:8] + "…") if key else "",
            "key_looks_like_service_role": "service_role" in key or (len(key) > 100),
            "supabase_count": len(load_users_supabase() or []),
            "hint": (
                "If write_ok is false: run SQL policy allow_all_app_users "
                "and/or set SUPABASE_KEY to service_role key on Render."
            ),
        })

    print("users_routes: create keeps local user + test-write")
    return True
