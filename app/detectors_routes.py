"""Detector library routes — Supabase only + machine assignment."""
from __future__ import annotations

from fastapi import Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

COOKIE = "dosepro_session"


def register_detectors_routes(app, templates):
    from app.auth import get_user_by_token
    from app import detector_store

    paths = {
        "/detectors", "/detectors/add",
        "/detectors-db-status",
    }
    # also clear parameterized paths by prefix filter when possible
    app.router.routes[:] = [
        r for r in app.router.routes
        if getattr(r, "path", None) not in paths
        and not (str(getattr(r, "path", "") or "").startswith("/detectors/"))
    ]

    def _user(request: Request):
        return get_user_by_token(request.cookies.get(COOKIE))

    def _can_edit(user) -> bool:
        if not user:
            return False
        role = (getattr(user, "role", "") or "").lower()
        if role in ("developer", "admin", "physicist"):
            return True
        try:
            return bool(user.has("library_edit"))
        except Exception:
            return False

    def _tpl(request, **ctx):
        try:
            return templates.TemplateResponse(
                request=request, name="detectors.html", context=ctx,
            )
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse("detectors.html", ctx)

    def _machines():
        try:
            from app.machine_store import list_machines
            return list_machines() or []
        except Exception:
            try:
                from app.repo import list_linacs
                return list_linacs() or []
            except Exception:
                return []

    @app.get("/detectors-db-status")
    async def detectors_db_status():
        return JSONResponse(detector_store.status())

    @app.get("/detectors", response_class=HTMLResponse)
    async def detectors_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        msg = (request.query_params.get("msg") or "").replace("+", " ")
        dets = detector_store.list_detectors()
        machines = _machines()
        mnames = {getattr(m, "id", None) or m.get("id"): getattr(m, "name", None) or m.get("name") for m in machines}
        # normalize machines to dicts for template
        mlist = []
        for m in machines:
            if hasattr(m, "id"):
                mlist.append({"id": m.id, "name": m.name})
            elif isinstance(m, dict):
                mlist.append({"id": m.get("id"), "name": m.get("name")})
        return _tpl(
            request,
            current_user=user,
            detectors=dets,
            machines=mlist,
            machine_names=mnames,
            can_edit=_can_edit(user),
            message=msg,
            error=detector_store.last_error() if not dets and detector_store.last_error() else None,
            supabase_ok=detector_store.supabase_configured(),
        )

    @app.post("/detectors/add")
    async def detectors_add(request: Request):
        user = _user(request)
        if not user or not _can_edit(user):
            raise HTTPException(403, "Not allowed")
        form = await request.form()
        machine_ids = form.getlist("machine_ids") if hasattr(form, "getlist") else []
        if not machine_ids:
            single = form.get("machine_ids")
            if single:
                machine_ids = [single]
        primary = (form.get("primary_machine_id") or "").strip()
        row = {
            "name": form.get("name") or "",
            "detector_type": form.get("detector_type") or "",
            "serial_number": form.get("serial_number") or "",
            "calibration_factor": form.get("calibration_factor") or 1.0,
            "calibration_quality": form.get("calibration_quality") or "Co-60",
            "calibration_date": form.get("calibration_date") or "",
            "calibration_lab": form.get("calibration_lab") or "",
            "next_due_date": form.get("next_due_date") or "",
            "notes": form.get("notes") or "",
            "unit": form.get("unit") or "Gy/nC",
            "machine_ids": list(machine_ids),
        }
        saved = detector_store.upsert_detector(row)
        if not saved:
            return RedirectResponse(
                "/detectors?msg=Save+failed:+" + (detector_store.last_error() or "error")[:60],
                303,
            )
        if machine_ids:
            detector_store.set_detector_machines(saved["id"], list(machine_ids), primary)
        return RedirectResponse("/detectors?msg=Detector+added", 303)

    @app.post("/detectors/{det_id}/edit")
    async def detectors_edit(request: Request, det_id: str):
        user = _user(request)
        if not user or not _can_edit(user):
            raise HTTPException(403, "Not allowed")
        form = await request.form()
        machine_ids = form.getlist("machine_ids") if hasattr(form, "getlist") else []
        if not machine_ids:
            # multi checkbox may still arrive as repeated keys via form multi
            try:
                machine_ids = [v for k, v in form.multi_items() if k == "machine_ids"]
            except Exception:
                single = form.get("machine_ids")
                machine_ids = [single] if single else []
        primary = (form.get("primary_machine_id") or "").strip()
        row = {
            "id": det_id,
            "name": form.get("name") or "",
            "detector_type": form.get("detector_type") or "",
            "serial_number": form.get("serial_number") or "",
            "calibration_factor": form.get("calibration_factor") or 1.0,
            "calibration_quality": form.get("calibration_quality") or "Co-60",
            "calibration_date": form.get("calibration_date") or "",
            "calibration_lab": form.get("calibration_lab") or "",
            "next_due_date": form.get("next_due_date") or "",
            "notes": form.get("notes") or "",
            "unit": form.get("unit") or "Gy/nC",
            "machine_ids": list(machine_ids),
        }
        saved = detector_store.upsert_detector(row)
        if not saved:
            return RedirectResponse(
                "/detectors?msg=Update+failed:+" + (detector_store.last_error() or "error")[:60],
                303,
            )
        detector_store.set_detector_machines(det_id, list(machine_ids), primary)
        return RedirectResponse("/detectors?msg=Detector+updated", 303)

    @app.post("/detectors/{det_id}/delete")
    async def detectors_delete(request: Request, det_id: str):
        user = _user(request)
        if not user or not _can_edit(user):
            raise HTTPException(403, "Not allowed")
        ok = detector_store.delete_detector(det_id)
        if not ok:
            return RedirectResponse(
                "/detectors?msg=Delete+failed:+" + (detector_store.last_error() or "error")[:60],
                303,
            )
        return RedirectResponse("/detectors?msg=Detector+deleted", 303)

    @app.post("/detectors/{det_id}/assign")
    async def detectors_assign(request: Request, det_id: str):
        user = _user(request)
        if not user or not _can_edit(user):
            raise HTTPException(403, "Not allowed")
        form = await request.form()
        try:
            machine_ids = [v for k, v in form.multi_items() if k == "machine_ids"]
        except Exception:
            machine_ids = form.getlist("machine_ids") if hasattr(form, "getlist") else []
        primary = (form.get("primary_machine_id") or "").strip()
        ok = detector_store.set_detector_machines(det_id, machine_ids, primary)
        if not ok:
            return RedirectResponse(
                "/detectors?msg=Assign+failed:+" + (detector_store.last_error() or "error")[:60],
                303,
            )
        return RedirectResponse("/detectors?msg=Machines+assigned", 303)

    print("detectors_routes: Supabase-only + machine assignment")
    return True
