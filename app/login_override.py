"""Override /login POST so cookie is Path=/ Secure and uses signed session."""
from __future__ import annotations

from fastapi import Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse

COOKIE = "dosepro_session"


def install(app, templates=None):
    from app.auth import authenticate, create_session_token, destroy_session, get_user_by_token
    try:
        from app.signed_session import install_auth_hooks
        install_auth_hooks()
    except Exception as e:
        print("login_override signed_session:", e)

    # Remove existing login routes so ours win
    app.router.routes[:] = [
        r for r in app.router.routes
        if getattr(r, "path", None) not in ("/login", "/logout")
    ]

    def _tpl_login(request, error=None):
        if templates is None:
            return HTMLResponse(
                "<h1>Login</h1><p>%s</p><form method=post action=/login>"
                "<input name=username placeholder=username>"
                "<input name=password type=password placeholder=password>"
                "<button>Login</button></form>" % (error or ""),
            )
        try:
            return templates.TemplateResponse(
                request=request, name="login.html", context={"error": error},
            )
        except TypeError:
            return templates.TemplateResponse(
                "login.html", {"request": request, "error": error},
            )

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request):
        if get_user_by_token(request.cookies.get(COOKIE)):
            nxt = request.query_params.get("next") or "/"
            return RedirectResponse(nxt, 303)
        return _tpl_login(request)

    @app.post("/login", response_class=HTMLResponse)
    async def login_post(
        request: Request,
        username: str = Form(...),
        password: str = Form(...),
    ):
        user = authenticate(username, password)
        if not user:
            return _tpl_login(request, error="Invalid username or password")
        token = create_session_token(user.id)
        nxt = request.query_params.get("next") or "/"
        # only allow relative next
        if not str(nxt).startswith("/") or str(nxt).startswith("//"):
            nxt = "/"
        resp = RedirectResponse(nxt, status_code=303)
        resp.set_cookie(
            COOKIE,
            token,
            httponly=True,
            samesite="lax",
            max_age=86400 * 14,
            path="/",
            secure=True,
        )
        return resp

    @app.get("/logout")
    async def logout(request: Request):
        token = request.cookies.get(COOKIE)
        if token:
            destroy_session(token)
        resp = RedirectResponse("/login", 303)
        resp.delete_cookie(COOKIE, path="/")
        return resp

    print("login_override: /login /logout with signed cookie Path=/")
    return True
