"""Patch auth sessions to disk so developer/admin status works across workers."""
from __future__ import annotations


def install() -> None:
    try:
        import app.auth as auth
        from app import auth_session_disk as disk
    except Exception as e:
        print("auth_session_patch import:", e)
        return

    # Restore sessions already on disk
    try:
        for token, uid in disk.load_all().items():
            auth._SESSIONS[token] = uid
    except Exception as e:
        print("auth_session_patch load_all:", e)

    _orig_create = auth.create_session_token
    _orig_get = auth.get_user_by_token
    _orig_destroy = auth.destroy_session

    def create_session_token(user_id: str) -> str:
        token = _orig_create(user_id)
        try:
            disk.save_session(token, user_id)
        except Exception as e:
            print("session save:", e)
        return token

    def get_user_by_token(token):
        if not token:
            return None
        user = _orig_get(token)
        if user:
            return user
        # Disk fallback (other worker)
        try:
            uid = disk.load_session(token)
            if uid:
                auth._SESSIONS[token] = uid
                user = auth._USERS.get(uid)
                if user:
                    return user
                # User not in memory — try hydrate from Supabase
                try:
                    from app.auth_supabase import hydrate_users_from_supabase
                    hydrate_users_from_supabase()
                except Exception:
                    pass
                return auth._USERS.get(uid)
        except Exception as e:
            print("session load:", e)
        return None

    def destroy_session(token: str) -> None:
        _orig_destroy(token)
        try:
            disk.delete_session(token)
        except Exception:
            pass

    auth.create_session_token = create_session_token
    auth.get_user_by_token = get_user_by_token
    auth.destroy_session = destroy_session
    print("auth_session_patch: disk-backed sessions ON")
