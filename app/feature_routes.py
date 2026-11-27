"""Register dashboard, trends, health, audit, CSV export, QA enhancements."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, Response, JSONResponse

from app.auth import get_user_by_token
from app.sync_status import banner_context, mark_synced
from app.audit_log import log_action, list_audit
from app.export_csv import export_output_records, export_qa_results
from app.pdf_brand import dept_lines

COOKIE = "dosepro_session"


def register_feature_routes(app, templates):
    def _user(request: Request):
        try:
            return get_user_by_token(request.cookies.get(COOKIE))
        except Exception:
            return None

    def _tpl(request, name, **ctx):
        ctx.setdefault("current_user", _user(request))
        ctx.update(banner_context(ctx.get("sync_library") or ""))
        try:
            return templates.TemplateResponse(request=request, name=name, context=ctx)
        except TypeError:
            ctx["request"] = request
            return templates.TemplateResponse(name, ctx)

    # ---- 20 Environment health ----
    @app.get("/system-health", response_class=HTMLResponse)
    @app.get("/health-page", response_class=HTMLResponse)
    async def system_health_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        info: Dict[str, Any] = {}
        try:
            from app.db import status as db_status, use_db, sb_select
            info["db"] = db_status()
            info["tables"] = {}
            if use_db():
                for t in ("machines", "beams", "app_users", "tolerances", "detectors",
                          "qa_results", "output_records", "audit_log", "department"):
                    try:
                        rows = sb_select(t) or []
                        info["tables"][t] = {"ok": True, "count": len(rows)}
                    except Exception as e:
                        info["tables"][t] = {"ok": False, "error": str(e)[:200]}
        except Exception as e:
            info["db_error"] = str(e)
        try:
            from app.machine_store import status_dict
            info["machines"] = status_dict()
        except Exception as e:
            info["machines"] = {"error": str(e)}
        try:
            from app.models import list_linacs, list_detectors, list_tolerances
            info["memory"] = {
                "linacs": len(list_linacs() or []),
                "detectors": len(list_detectors() or []),
                "tolerances": len(list_tolerances() or []),
            }
        except Exception:
            info["memory"] = {}
        return _tpl(request, "system_health.html", health=info, sync_library="system")

    @app.get("/api/system-health")
    async def system_health_api():
        try:
            from app.db import status as db_status
            from app.machine_store import status_dict
            return JSONResponse({"db": db_status(), "machines": status_dict()})
        except Exception as e:
            return JSONResponse({"error": str(e)}, status_code=500)

    # ---- 3 Audit log ----
    @app.get("/audit-log", response_class=HTMLResponse)
    async def audit_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        role = (getattr(user, "role", "") or "").lower()
        if role not in ("developer", "admin") and not getattr(user, "has", lambda p: False)("user_manage"):
            return RedirectResponse("/?msg=Access+denied", 303)
        entity = request.query_params.get("entity") or ""
        rows = list_audit(limit=300, entity=entity)
        return _tpl(request, "audit_log.html", rows=rows, entity=entity)

    # ---- 14 Work today dashboard ----
    @app.get("/dashboard", response_class=HTMLResponse)
    @app.get("/work-today", response_class=HTMLResponse)
    async def dashboard_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        machines = []
        try:
            from app.models import list_linacs, list_detectors
            machines = list_linacs() or []
            detectors = list_detectors() or []
        except Exception:
            detectors = []
        today = datetime.utcnow().date().isoformat()
        last_outputs = []
        try:
            from app.models import list_output_records
            recs = list(list_output_records() or [])
            # newest first roughly
            for r in recs[:50]:
                last_outputs.append({
                    "machine": getattr(r, "linac_id", "") or (r.get("linac_id") if isinstance(r, dict) else ""),
                    "energy": getattr(r, "energy", "") if not isinstance(r, dict) else r.get("energy"),
                    "date": getattr(r, "date_time", "") if not isinstance(r, dict) else r.get("date_time"),
                    "output": getattr(r, "measured_output_cGy_MU", None) if not isinstance(r, dict) else r.get("measured_output_cgy_mu"),
                })
        except Exception:
            pass
        qa_today = []
        try:
            from app.qa_results_store import list_qa_results
            for kind in ("daily", "mechanical", "brachy_source"):
                for s in (list_qa_results(kind=kind) or [])[:20]:
                    pa = (s.get("performed_at") or "")[:10]
                    if pa == today or not pa:
                        qa_today.append(s)
        except Exception:
            pass
        overdue_cal = []
        for d in detectors:
            due = getattr(d, "next_due_date", None) or ""
            if due and str(due)[:10] < today:
                overdue_cal.append({"name": getattr(d, "name", ""), "due": due, "serial": getattr(d, "serial_number", "")})
        pending = []
        try:
            from app.models import list_pending
            pending = list(list_pending() or [])[:20]
        except Exception:
            try:
                from app.models import _PENDING
                pending = list(_PENDING.values())[:20]
            except Exception:
                pass
        return _tpl(
            request, "dashboard.html",
            machines=machines,
            last_outputs=last_outputs[:15],
            qa_today=qa_today[:15],
            overdue_cal=overdue_cal,
            pending=pending,
            today=today,
        )

    # ---- 6 Output trends ----
    @app.get("/trends", response_class=HTMLResponse)
    async def trends_page(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        linac_id = request.query_params.get("linac_id") or ""
        energy = request.query_params.get("energy") or ""
        machines = []
        try:
            from app.models import list_linacs, list_output_records, list_beams
            machines = list_linacs() or []
            recs = list(list_output_records(linac_id=linac_id) if linac_id else list_output_records() or [])
        except Exception:
            recs = []
        points = []
        for r in recs:
            if isinstance(r, dict):
                en = str(r.get("energy") or "")
                if energy and en != energy:
                    continue
                val = r.get("measured_output_cgy_mu") or r.get("measured_output_cGy_MU") or r.get("output")
                dt = r.get("date_time") or r.get("date") or ""
            else:
                en = str(getattr(r, "energy", "") or "")
                if energy and en != energy:
                    continue
                val = getattr(r, "measured_output_cGy_MU", None) or getattr(r, "measured_output_cgy_mu", None)
                dt = getattr(r, "date_time", "") or ""
            if val is None:
                continue
            try:
                points.append({"date": str(dt)[:16], "value": float(val), "energy": en})
            except Exception:
                continue
        points.sort(key=lambda p: p["date"])
        mean = None
        action = 2.0
        if points:
            mean = sum(p["value"] for p in points) / len(points)
        # tolerance action level if available
        try:
            from app.models import list_tolerances
            for t in list_tolerances() or []:
                if getattr(t, "parameter", "") == "output":
                    action = float(getattr(t, "action_level_percent", None) or getattr(t, "tolerance_percent", 2) or 2)
                    break
        except Exception:
            pass
        return _tpl(
            request, "trends.html",
            machines=machines, linac_id=linac_id, energy=energy,
            points=points, mean=mean, action_percent=action,
        )

    # ---- 16 CSV export ----
    @app.get("/export/history.csv")
    async def export_history_csv(request: Request):
        user = _user(request)
        if not user:
            return RedirectResponse("/login", 303)
        section = request.query_params.get("section") or "linac"
        linac_id = request.query_params.get("linac_id") or ""
        if section in ("daily_qa", "mechanical_qa", "brachy"):
            kind_map = {"daily_qa": "daily", "mechanical_qa": "mechanical", "brachy": "brachy_source"}
            try:
                from app.qa_results_store import list_qa_results
                rows = list_qa_results(kind=kind_map.get(section, section)) or []
                if linac_id:
                    rows = [r for r in rows if str(r.get("linac_id")) == linac_id]
            except Exception:
                rows = []
            data = export_qa_results(rows)
            fname = "qa_%s.csv" % section
        else:
            try:
                from app.models import list_output_records
                recs = list(list_output_records(linac_id=linac_id) if linac_id else list_output_records() or [])
            except Exception:
                recs = []
            data = export_output_records(recs)
            fname = "output_history.csv"
        return Response(
            content=data,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=%s" % fname},
        )

    # ---- 7 Copy-from-yesterday API for QA ----
    @app.get("/api/qa/last-session")
    async def qa_last_session(request: Request):
        user = _user(request)
        if not user:
            return JSONResponse({"error": "auth"}, status_code=401)
        kind = request.query_params.get("kind") or "daily"
        linac_id = request.query_params.get("linac_id") or ""
        try:
            from app.qa_results_store import list_qa_results
            rows = list_qa_results(kind=kind) or []
            if linac_id:
                rows = [r for r in rows if str(r.get("linac_id")) == linac_id]
            if not rows:
                return JSONResponse({"found": False})
            # most recent
            rows.sort(key=lambda r: r.get("performed_at") or "", reverse=True)
            return JSONResponse({"found": True, "session": rows[0]})
        except Exception as e:
            return JSONResponse({"error": str(e)}, status_code=500)

    # Helper used by library pages to mark sync
    @app.post("/api/sync-mark")
    async def sync_mark(request: Request, library: str = Form("")):
        user = _user(request)
        if not user:
            return JSONResponse({"ok": False}, status_code=401)
        mark_synced(library or "library")
        log_action(getattr(user, "username", ""), "sync", library or "library")
        return JSONResponse({"ok": True, "library": library})

    print("feature_routes: dashboard trends health audit export OK")
    return True
