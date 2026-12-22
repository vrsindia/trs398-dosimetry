"""Persistent user store: Supabase REST + JSON backup."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Optional, Tuple

_DATA_DIRS = [
    Path(__file__).resolve().parent / "data",
    Path("/tmp/dosepro"),
]
_JSON_NAME = "app_users.json"
_LAST_SAVE_ERROR = ""


def last_save_error() -> str:
    return _LAST_SAVE_ERROR or ""


def _json_path() -> Path:
    for d in _DATA_DIRS:
        try:
            d.mkdir(parents=True, exist_ok=True)
            p = d / _JSON_NAME
            if not p.exists():
                p.write_text("[]", encoding="utf-8")
            return p
        except Exception:
            continue
    return Path("/tmp") / _JSON_NAME


def _user_to_dict(user) -> dict:
    perms = getattr(user, "permissions", set()) or set()
    if not isinstance(perms, (list, set, tuple)):
        perms = []
    return {
        "id": str(user.id),
        "username": str(user.username).strip().lower(),
        "full_name": str(getattr(user, "full_name", "") or user.username),
        "role": str(getattr(user, "role", "observer") or "observer"),
        "password_hash": str(user.password_hash),
        "salt": str(user.salt),
        "active": bool(getattr(user, "active", True)),
        "permissions": list(perms),
        "created_by": str(getattr(user, "created_by", "") or ""),
    }


def _supabase_creds() -> Tuple[str, str]:
    url = (
        os.environ.get("SUPABASE_URL")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
        or ""
    ).strip().rstrip("/")
    key = (
        os.environ.get("SUPABASE_KEY")
        or os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    return url, key


def load_users_json() -> List[dict]:
    try:
        data = json.loads(_json_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception as e:
        print("load_users_json:", e)
        return []


def save_user_json(user) -> None:
    row = _user_to_dict(user)
    rows = load_users_json()
    out = []
    replaced = False
    for r in rows:
        if r.get("id") == row["id"] or r.get("username") == row["username"]:
            out.append(row)
            replaced = True
        else:
            out.append(r)
    if not replaced:
        out.append(row)
    try:
        _json_path().write_text(json.dumps(out, indent=2), encoding="utf-8")
    except Exception as e:
        print("save_user_json:", e)


def _http_json(method: str, endpoint: str, key: str, body=None, prefer: str = ""):
    import urllib.request
    import urllib.error

    headers = {
        "apikey": key,
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return int(resp.status), raw
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", errors="replace")
        except Exception:
            raw = str(e)
        return int(e.code or 0), raw
    except Exception as e:
        return 0, str(e)


def save_user_supabase(user) -> bool:
    """Upsert into public.app_users. Tries several payloads for schema/RLS issues."""
    global _LAST_SAVE_ERROR
    _LAST_SAVE_ERROR = ""
    url, key = _supabase_creds()
    if not url or not key:
        _LAST_SAVE_ERROR = "Missing SUPABASE_URL or SUPABASE_KEY in Render env"
        print("save_user_supabase:", _LAST_SAVE_ERROR)
        return False

    row = _user_to_dict(user)
    # Minimal columns that match standard schema
    minimal = {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "password_hash": row["password_hash"],
        "salt": row["salt"],
        "active": row["active"],
    }
    full = dict(minimal)
    full["permissions"] = row.get("permissions") or []
    if row.get("created_by"):
        full["created_by"] = row["created_by"]

    attempts = []

    def attempt(label, method, endpoint, body, prefer):
        st, raw = _http_json(method, endpoint, key, body=body, prefer=prefer)
        attempts.append("%s→%s:%s" % (label, st, (raw or "")[:120]))
        return 200 <= st < 300, st, raw

    for body in (full, minimal):
        # Upsert on primary key id
        ok, st, raw = attempt(
            "POST on_conflict=id",
            "POST",
            url + "/rest/v1/app_users?on_conflict=id",
            body,
            "resolution=merge-duplicates,return=representation",
        )
        if ok:
            print("save_user_supabase OK:", row["username"])
            return True

        # Upsert on unique username
        ok, st, raw = attempt(
            "POST on_conflict=username",
            "POST",
            url + "/rest/v1/app_users?on_conflict=username",
            body,
            "resolution=merge-duplicates,return=representation",
        )
        if ok:
            print("save_user_supabase OK username:", row["username"])
            return True

        # Plain insert
        ok, st, raw = attempt(
            "POST insert",
            "POST",
            url + "/rest/v1/app_users",
            body,
            "return=representation",
        )
        if ok:
            print("save_user_supabase OK insert:", row["username"])
            return True

        # PATCH by id
        ok, st, raw = attempt(
            "PATCH id",
            "PATCH",
            url + "/rest/v1/app_users?id=eq." + body["id"],
            body,
            "return=minimal",
        )
        if ok:
            print("save_user_supabase OK patch id:", row["username"])
            return True

        # PATCH by username
        ok, st, raw = attempt(
            "PATCH username",
            "PATCH",
            url + "/rest/v1/app_users?username=eq." + body["username"],
            body,
            "return=minimal",
        )
        if ok:
            print("save_user_supabase OK patch user:", row["username"])
            return True

    # Detect RLS
    joined = " | ".join(attempts[-6:])
    if "42501" in joined or "row-level security" in joined.lower():
        _LAST_SAVE_ERROR = (
            "RLS blocked write. Run SQL policy on app_users OR set SUPABASE_KEY to service_role key. "
            + joined[:200]
        )
    else:
        _LAST_SAVE_ERROR = joined[:400] or "unknown write failure"
    print("save_user_supabase FAILED:", row["username"], _LAST_SAVE_ERROR)
    return False


def load_users_supabase() -> List[dict]:
    url, key = _supabase_creds()
    if not url or not key:
        return []
    endpoint = url + "/rest/v1/app_users?select=*&order=username.asc"
    status, raw = _http_json("GET", endpoint, key)
    if status < 200 or status >= 300:
        print("load_users_supabase:", status, (raw or "")[:300])
        return []
    try:
        data = json.loads(raw) if raw else []
        return data if isinstance(data, list) else []
    except Exception as e:
        print("load_users_supabase parse:", e)
        return []


def delete_user_supabase(user_id: str) -> bool:
    url, key = _supabase_creds()
    if not url or not key or not user_id:
        return False
    status, raw = _http_json(
        "DELETE",
        url + "/rest/v1/app_users?id=eq." + str(user_id),
        key,
        prefer="return=minimal",
    )
    return 200 <= status < 300


def persist_user(user) -> bool:
    ok = save_user_supabase(user)
    try:
        save_user_json(user)
    except Exception:
        pass
    if ok:
        print("persist_user: %s → Supabase + JSON" % user.username)
    else:
        print("persist_user: %s → JSON only (%s)" % (user.username, last_save_error()))
    return ok


def remove_user(user_id: str) -> None:
    delete_user_supabase(user_id)
    rows = [r for r in load_users_json() if str(r.get("id")) != str(user_id)]
    try:
        _json_path().write_text(json.dumps(rows, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_all_user_rows() -> List[dict]:
    """Prefer Supabase; merge any JSON-only users so local creates are not lost."""
    sb = load_users_supabase() or []
    js = load_users_json() or []
    by_user = {}
    for r in sb:
        u = (r.get("username") or "").strip().lower()
        if u:
            by_user[u] = r
    for r in js:
        u = (r.get("username") or "").strip().lower()
        if u and u not in by_user:
            by_user[u] = r  # JSON-only (not yet in Supabase)
    rows = list(by_user.values())
    print("load_all_user_rows: %d (sb=%d json=%d)" % (len(rows), len(sb), len(js)))
    return rows


def _row_to_user(r: dict):
    from app import auth
    import uuid

    perms = r.get("permissions") or []
    if isinstance(perms, str):
        try:
            perms = json.loads(perms)
        except Exception:
            perms = []
    if not isinstance(perms, (list, set, tuple)):
        perms = []

    uid = str(r.get("id") or uuid.uuid4())
    username = str(r.get("username") or "").strip().lower()
    if not username:
        raise ValueError("row missing username")

    password_hash = str(r.get("password_hash") or "!")
    salt = str(r.get("salt") or "0")

    return auth.User(
        id=uid,
        username=username,
        full_name=str(r.get("full_name") or username),
        role=str(r.get("role") or "observer"),
        password_hash=password_hash,
        salt=salt,
        active=bool(r.get("active", True)),
        permissions=set(str(p) for p in perms),
        created_at=str(r.get("created_at") or ""),
        created_by=str(r.get("created_by") or ""),
    )


def hydrate_auth_users() -> int:
    from app import auth

    rows = load_all_user_rows()
    if not rows:
        print("hydrate_auth_users: no rows")
        return 0

    auth._USERS.clear()
    auth._BY_USERNAME.clear()
    loaded = 0
    for r in rows:
        try:
            user = _row_to_user(r)
            auth._USERS[user.id] = user
            auth._BY_USERNAME[user.username] = user.id
            loaded += 1
        except Exception as e:
            print("hydrate skip:", e)
    print("hydrate_auth_users: loaded %d" % loaded)
    return loaded


def sync_all_memory_users_to_supabase() -> dict:
    """Push memory + JSON users into Supabase."""
    from app import auth

    saved = 0
    failed = []
    # Memory users
    for u in list(auth._USERS.values()):
        if persist_user(u):
            saved += 1
        else:
            failed.append(u.username + ":" + (last_save_error()[:40] or "fail"))
    # JSON-only users not in memory
    mem_names = {u.username for u in auth._USERS.values()}
    for r in load_users_json():
        un = (r.get("username") or "").strip().lower()
        if not un or un in mem_names:
            continue
        try:
            u = _row_to_user(r)
            if persist_user(u):
                saved += 1
                # also load into memory
                auth._USERS[u.id] = u
                auth._BY_USERNAME[u.username] = u.id
            else:
                failed.append(un + ":" + (last_save_error()[:40] or "fail"))
        except Exception as e:
            failed.append(un + ":" + str(e)[:40])
    return {
        "saved_count": saved,
        "failed_count": len(failed),
        "failed": failed[:8],
        "last_error": last_save_error(),
    }


def patch_auth_persistence() -> None:
    from app import auth

    if getattr(auth, "_persistence_patched", False):
        return

    _orig_create = auth.create_user
    _orig_update = auth.update_user
    _orig_delete = auth.delete_user

    def create_user(*args, **kwargs):
        u = _orig_create(*args, **kwargs)
        try:
            persist_user(u)
        except Exception as e:
            print("create_user persist:", e)
        return u

    def update_user(user_id, **kwargs):
        u = _orig_update(user_id, **kwargs)
        if u:
            try:
                persist_user(u)
            except Exception as e:
                print("update_user persist:", e)
        return u

    def delete_user(user_id):
        ok = _orig_delete(user_id)
        if ok:
            try:
                remove_user(user_id)
            except Exception as e:
                print("delete_user persist:", e)
        return ok

    auth.create_user = create_user
    auth.update_user = update_user
    auth.delete_user = delete_user
    auth._persistence_patched = True
    print("patch_auth_persistence: create/update/delete → Supabase")
