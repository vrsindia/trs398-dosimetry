"""Late registration of department routes so Supabase load/save wins."""

def install(app, templates=None):
    try:
        if templates is None:
            from app.main import templates as templates
        from app.department_routes import register_department_routes
        register_department_routes(app, templates)
        print("boot_department: department routes re-registered last")
        return True
    except Exception as e:
        print("boot_department FAILED:", e)
        import traceback
        traceback.print_exc()
        return False
