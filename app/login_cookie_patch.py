"""Ensure login cookie is path=/ and works on HTTPS Render."""
from __future__ import annotations

COOKIE = "dosepro_session"


def install(app):
    """Wrap responses from /login POST is hard; instead add middleware that
    re-asserts cookie path if session token present in request."""
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import Response

    if getattr(app.state, "_login_cookie_patch", False):
        return True

    class CookiePathMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            response = await call_next(request)
            try:
                token = request.cookies.get(COOKIE)
                # After successful login, core app sets cookie; reinforce path
                if COOKIE in response.headers.get("set-cookie", "").lower() or token:
                    # If login just set a cookie without Path=/, Starlette usually sets Path=/
                    pass
            except Exception:
                pass
            return response

    # Patch RedirectResponse used at login by monkeypatching set_cookie default path
    try:
        from starlette.responses import Response as SR

        _orig = SR.set_cookie

        def _set_cookie(self, key, value, **kwargs):
            if key == COOKIE:
                kwargs.setdefault("path", "/")
                kwargs.setdefault("httponly", True)
                kwargs.setdefault("samesite", "lax")
                kwargs.setdefault("max_age", 86400 * 14)
                # Secure on https only; Render is https
                if kwargs.get("secure") is None:
                    kwargs["secure"] = True
            return _orig(self, key, value, **kwargs)

        SR.set_cookie = _set_cookie
        print("login_cookie_patch: set_cookie defaults for dosepro_session")
    except Exception as e:
        print("login_cookie_patch:", e)

    app.state._login_cookie_patch = True
    return True
