"""Register detector routes from force_utils / bootstrap."""

def install(app, templates=None):
    try:
        from app.main import templates as tpl
        templates = templates or tpl
    except Exception:
        pass
    from app.detectors_routes import register_detectors_routes
    register_detectors_routes(app, templates)
    print("boot_detectors: OK")
    return True
