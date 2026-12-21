"""Ensure activity calculator routes are registered last (override older /activity)."""

def install(app, templates=None):
    try:
        from app.main import templates as tpl
        templates = templates or tpl
    except Exception:
        pass
    from app.activity_calc_routes import register_activity_calc_routes
    register_activity_calc_routes(app, templates)
    print("boot_activity: OK")
    return True
