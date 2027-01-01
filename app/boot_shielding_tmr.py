"""Register shielding + TMR/PDD routes."""

def install(app, templates=None):
    try:
        from app.main import templates as tpl
        templates = templates or tpl
    except Exception:
        pass
    try:
        from app.shielding_routes import register_shielding_routes
        register_shielding_routes(app, templates)
    except Exception as e:
        print("boot_shielding_tmr shielding:", e)
    try:
        from app.tmr_routes import register_tmr_routes
        register_tmr_routes(app, templates)
    except Exception as e:
        print("boot_shielding_tmr tmr:", e)
    print("boot_shielding_tmr: OK")
    return True
