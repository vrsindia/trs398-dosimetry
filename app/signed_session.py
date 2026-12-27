"""HMAC-signed session tokens: work across all Render workers without shared memory."""
from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Optional, Tuple

COOKIE = "dosepro_session"
_MAX_AGE = 86400 * 14  # 14 days


def _secret() -> bytes:
    s = (
        os.environ.get("SESSION_SECRET")
        or os.environ.get("SUPABASE_KEY")
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
        or "dosepro-dev-session-secret-change-me"
    )
    return str(s).encode("utf-8")


def make_token(user_id: str) -> str:
    """token = user_id|exp|hex_hmac"""
    uid = str(user_id).replace("|", "")
    exp = str(int(time.time()) + _MAX_AGE)
    payload = uid + "|" + exp
    sig = hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return payload + "|" + sig


def parse_token(token: str) -> Optional[str]:
    """Return user_id if signature valid and not expired."""
    if not token or token.count("|") < 2:
        return None
    try:
        parts = token.split("|")
        if len(parts) < 3:
            return None
        # user_id may not contain |; exp is second-last, sig is last
        sig = parts[-1]
        exp = parts[-2]
        uid = "|".join(parts[:-2])
        payload = uid + "|" + exp
        expect = hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expect):
            return None
        if int(exp) < int(time.time()):
            return None
        return uid
    except Exception:
        return None


def install_auth_hooks() -> bool:
    """Replace create/get/destroy session to use signed tokens."""
    try:
        from app import auth
    except Exception as e:
        print("signed_session import auth:", e)
        return False

    if getattr(auth, "_signed_session_v1", False):
        return True

    def create_session_token(user_id: str) -> str:
        token = make_token(user_id)
        # keep memory map for same-worker speed
        try:
            auth._SESSIONS[token] = str(user_id)
        except Exception:
            pass
        # best-effort disk
        try:
            from app import auth_session_disk as disk
            disk.save_session(token, str(user_id))
        except Exception:
            pass
        return token

    def get_user_by_token(token: Optional[str]):
        if not token:
            return None
        uid = None
        # 1) signed parse (works on any worker)
        uid = parse_token(token)
        # 2) memory
        if not uid:
            try:
                uid = auth._SESSIONS.get(token)
            except Exception:
                uid = None
        # 3) disk/supabase legacy tokens
        if not uid:
            try:
                from app import auth_session_disk as disk
                uid = disk.load_session(token)
            except Exception:
                uid = None
        if not uid:
            return None
        uid = str(uid)
        try:
            auth._SESSIONS[token] = uid
        except Exception:
            pass
        user = auth._USERS.get(uid)
        if user:
            return user
        # hydrate if memory empty / id missing
        try:
            from app.user_store import hydrate_auth_users
            hydrate_auth_users()
        except Exception:
            try:
                from app.auth_supabase import hydrate_users_from_supabase
                hydrate_users_from_supabase()
            except Exception:
                pass
        user = auth._USERS.get(uid)
        if user:
            return user
        # last resort: match by id string after hydrate
        for u in list(auth._USERS.values()):
            if str(getattr(u, "id", "")) == uid:
                return u
        return None

    def destroy_session(token: str) -> None:
        try:
            auth._SESSIONS.pop(token, None)
        except Exception:
            pass
        try:
            from app import auth_session_disk as disk
            disk.delete_session(token)
        except Exception:
            pass

    auth.create_session_token = create_session_token
    auth.get_user_by_token = get_user_by_token
    auth.destroy_session = destroy_session
    auth._signed_session_v1 = True
    print("signed_session: HMAC tokens ON")
    return True
