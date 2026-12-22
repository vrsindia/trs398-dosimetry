"""Render entrypoint: uvicorn app.bootstrap:app --host 0.0.0.0 --port $PORT"""
import traceback
from fastapi import Request, Form
from fastapi.responses import Response, JSONResponse

from app.main import app, templates

try:
    from app.auth_supabase import hydrate_users_from_supabase, patch_auth_for_supabase
    n = hydrate_users_from_supabase()
    if n:
        print("Loaded %d users from Supabase" % n)
    else:
        from app.auth import seed_users
        seed_users()
        print("seed_users (in-memory defaults)")
    patch_auth_for_supabase()
except Exception as e:
    print("auth_supabase:", e)
    try:
        from app.auth import seed_users
        seed_users()
    except Exception:
        pass

try:
    from app.force_utils import register_force_utils
    register_force_utils(app, templates)
    print("force_utils OK")
except Exception as e:
    print("FORCE_UTILS FAILED:", e)
    traceback.print_exc()

for _label, _mod, _fn in [
    ("extra_routes", "app.extra_routes", "register_extra_routes"),
    ("history_routes", "app.history_routes", "register_history_routes"),
    ("storage_hooks", "app.storage_hooks", "register_storage_hooks"),
    ("report_view", "app.report_view_route", "register_report_view"),
    ("linac_category", "app.linac_add_patch", "register_linac_category_routes"),
    ("branding_routes", "app.branding_routes", "register_branding_routes"),
    ("mr_energy_patch", "app.mr_energy_patch", "register_mr_energy_patch"),
    ("activity_routes", "app.activity_routes", "register_activity_routes"),
]:
    try:
        mod = __import__(_mod, fromlist=[_fn])
        getattr(mod, _fn)(app, templates)
        print(_label, "OK")
    except Exception as e:
        print(_label + ":", e)

try:
    from app.department_routes import register_department_routes
    register_department_routes(app, templates)
    print("department_routes OK")
except Exception as e:
    print("department_routes:", e)

try:
    from app.fix_utils import register_fix_utils
    register_fix_utils(app, templates)
    print("fix_utils OK")
except Exception as e:
    print("fix_utils FAILED:", e)

try:
    from app.boot_activity import install as install_activity
    install_activity(app, templates)
    print("activity_calc_routes OK (after fix_utils)")
except Exception as e:
    print("activity_calc_routes:", e)
    traceback.print_exc()

try:
    from app.fix_fractionation import register_fix_fractionation
    register_fix_fractionation(app, templates)
except Exception as e:
    print("fix_fractionation:", e)

try:
    from app.fix_oar import register_fix_oar
    register_fix_oar(app, templates)
    print("fix_oar OK")
except Exception as e:
    print("fix_oar:", e)
    traceback.print_exc()

try:
    from app.boot_detectors import install as install_detectors
    install_detectors(app, templates)
    print("detectors_routes OK")
except Exception as e:
    print("detectors_routes:", e)

try:
    from app.session_routes import install as install_session_routes
    install_session_routes(app, templates)
    print("session_routes OK")
except Exception as e:
    print("session_routes:", e)
    traceback.print_exc()

try:
    from app.corrections_fix import install as install_corrections_fix
    install_corrections_fix(app, templates)
    print("corrections_fix OK")
except Exception as e:
    print("corrections_fix:", e)

try:
    from app.brachy_merge import install as install_brachy_merge
    install_brachy_merge(app, templates)
    print("brachy_merge OK")
except Exception as e:
    print("brachy_merge:", e)

try:
    from app.boot_audit import install as install_audit
    install_audit(app, templates)
    print("audit_routes OK")
except Exception as e:
    print("audit_routes:", e)


async def _do_generate_pdf(
    request: Request,
    linac_id: str = "",
    report_date: str = "",
    notes: str = "",
    report_section: str = "linac",
):
    try:
        from app.report_generate import generate_pdf_bytes
        data = generate_pdf_bytes(
            linac_id=linac_id,
            report_date=report_date,
            notes=notes,
            section=report_section,
        )
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": "inline; filename=dosepro_report.pdf"},
        )
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.post("/generate-dosimetry-pdf")
async def generate_dosimetry_pdf(
    request: Request,
    linac_id: str = Form(""),
    report_date: str = Form(""),
    notes: str = Form(""),
    report_section: str = Form("linac"),
):
    return await _do_generate_pdf(request, linac_id, report_date, notes, report_section)


@app.post("/reports/generate")
async def reports_generate_alias(
    request: Request,
    linac_id: str = Form(""),
    report_date: str = Form(""),
    notes: str = Form(""),
    report_section: str = Form("linac"),
):
    return await _do_generate_pdf(request, linac_id, report_date, notes, report_section)


@app.post("/api/generate-pdf")
async def api_generate_pdf(
    request: Request,
    linac_id: str = Form(""),
    report_date: str = Form(""),
    notes: str = Form(""),
    report_section: str = Form("linac"),
):
    return await _do_generate_pdf(request, linac_id, report_date, notes, report_section)


@app.get("/generate-pdf-ping")
async def generate_pdf_ping():
    return JSONResponse({"ok": True, "inline": True})


@app.on_event("startup")
def _startup_rebind():
    try:
        from app.qa_mount import mount_qa
        mount_qa(app, templates)
    except Exception as e:
        print("qa_mount startup:", e)
    try:
        from app.qa_history_routes import mount_qa_history
        mount_qa_history(app, templates)
    except Exception as e:
        print("qa_history startup:", e)
    try:
        from app.unified_hub_routes import register_unified_hubs
        register_unified_hubs(app, templates)
        print("unified_hubs startup OK")
    except Exception as e:
        print("unified_hubs startup:", e)
    try:
        from app.fix_oar import register_fix_oar
        register_fix_oar(app, templates)
        print("fix_oar startup OK")
    except Exception as e:
        print("fix_oar startup:", e)
    try:
        from app.boot_detectors import install as install_detectors
        install_detectors(app, templates)
        print("detectors startup OK")
    except Exception as e:
        print("detectors startup:", e)
    try:
        from app.boot_activity import install as install_activity
        install_activity(app, templates)
        print("activity startup OK")
    except Exception as e:
        print("activity startup:", e)
    try:
        from app.session_routes import install as install_session_routes
        install_session_routes(app, templates)
        print("session_routes startup OK")
    except Exception as e:
        print("session_routes startup:", e)
        traceback.print_exc()
    try:
        from app.corrections_fix import install as install_corrections_fix
        install_corrections_fix(app, templates)
        print("corrections_fix startup OK")
    except Exception as e:
        print("corrections_fix startup:", e)
    try:
        from app.brachy_merge import install as install_brachy_merge
        install_brachy_merge(app, templates)
        print("brachy_merge startup OK")
    except Exception as e:
        print("brachy_merge startup:", e)
    try:
        from app.boot_audit import install as install_audit
        install_audit(app, templates)
        print("audit startup OK")
    except Exception as e:
        print("audit startup:", e)
