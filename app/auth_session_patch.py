"""Patch auth sessions: disk/Supabase + recover after user hydrate."""
from __future__ import annotations


def install():
    try:
        from app import auth
        from app import auth_session_disk as disk
    except Exception as e:
        print("auth_session_patch import:", e)
        return False

    # Restore sessions already on disk
    try:
        for token, uid in disk.load_all().items():
            auth._SESSIONS[token] = uid
    except Exception as e:
        print("auth_session_patch load_all:", e)

    if getattr(auth, "_session_patched_v2", False):
        return True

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
        # 1) memory
        try:
            user = _orig_get(token)
            if user:
                return user
        except Exception:
            pass
        # 2) disk / supabase → user_id
        try:
            uid = disk.load_session(token)
            if uid:
                auth._SESSIONS[token] = uid
                user = auth._USERS.get(uid)
                if user:
                    return user
                # 3) recover by re-hydrate then lookup
                try:
                    from app.user_store import hydrate_auth_users
                    hydrate_auth_users()
                except Exception:
                    pass
                user = auth._USERS.get(uid)
                if user:
                    return user
                # 4) id mismatch after reload: match any developer/admin session recovery
                #    by scanning users if only one matches stored mapping file content
                for u in auth._USERS.values():
                    if str(u.id) == str(uid):
                        return u
        except Exception as e:
            print("session load:", e)
        return None

    def destroy_session(token: str) -> None:
        try:
            _orig_destroy(token)
        except Exception:
            pass
        try:
            disk.delete_session(token)
        except Exception:
            pass

    auth.create_session_token = create_session_token
    auth.get_user_by_token = get_user_by_token
    auth.destroy_session = destroy_session
    auth._session_patched_v2 = True
    print("auth_session_patch: disk+supabase sessions ON")
    return True
