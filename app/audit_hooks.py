"""Wrap machine save/delete to write audit log + mark sync."""

def install():
    try:
        from app import machine_store as ms
        from app.audit_log import log_action
        from app.sync_status import mark_synced

        _save_m = ms.save_machine_db
        _del_m = ms.delete_machine_db
        _save_b = ms.save_beam_db
        _del_b = ms.delete_beam_db

        def save_machine_db(m):
            ok = _save_m(m)
            try:
                log_action("system", "save" if ok else "save_failed", "machine", getattr(m, "id", ""), getattr(m, "name", ""))
                if ok:
                    mark_synced("machines")
            except Exception:
                pass
            return ok

        def delete_machine_db(mid):
            ok = _del_m(mid)
            try:
                log_action("system", "delete" if ok else "delete_failed", "machine", str(mid))
                if ok:
                    mark_synced("machines")
            except Exception:
                pass
            return ok

        def save_beam_db(b):
            ok = _save_b(b)
            try:
                log_action("system", "save" if ok else "save_failed", "beam", getattr(b, "id", ""), getattr(b, "nominal_energy", ""))
                if ok:
                    mark_synced("beams")
            except Exception:
                pass
            return ok

        def delete_beam_db(bid):
            ok = _del_b(bid)
            try:
                log_action("system", "delete" if ok else "delete_failed", "beam", str(bid))
            except Exception:
                pass
            return ok

        ms.save_machine_db = save_machine_db
        ms.delete_machine_db = delete_machine_db
        ms.save_beam_db = save_beam_db
        ms.delete_beam_db = delete_beam_db
        print("audit_hooks: machine_store wrapped")
        return True
    except Exception as e:
        print("audit_hooks:", e)
        return False
