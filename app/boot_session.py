"""Install signed sessions + login override early."""

def install(app, templates=None):
    try:
        from app.signed_session import install_auth_hooks
        install_auth_hooks()
    except Exception as e:
        print("boot_session hooks:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
    except Exception:
        pass
    try:
        from app.login_override import install as install_login
        install_login(app, templates)
    except Exception as e:
        print("boot_session login:", e)
    print("boot_session: OK")
    return True
