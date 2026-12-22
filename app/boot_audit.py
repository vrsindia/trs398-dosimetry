"""Install audit log routes + middleware."""

def install(app, templates=None):
    try:
        from app.main import templates as tpl
        templates = templates or tpl
    except Exception:
        pass
    from app.audit_routes import register_audit_routes
    register_audit_routes(app, templates)
    print("boot_audit: OK")
    return True
