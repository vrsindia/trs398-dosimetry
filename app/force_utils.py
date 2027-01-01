{% raw %}
"""Loader: reconstruct force_utils from zlib+b64 parts and register routes."""
from __future__ import annotations
import base64, zlib, sys, types
from pathlib import Path

_DIR = Path(__file__).resolve().parent


def _load():
    parts = []
    for i in range(8):
        p = _DIR / ("_fu_p%d.txt" % i)
        if not p.exists():
            break
        parts.append(p.read_text().strip())
    if not parts:
        def register_force_utils(app, templates=None):
            @app.get("/utils-ping")
            def _ping():
                return {"ok": False, "error": "force_utils parts missing"}
            _install_extras(app, templates)
            return app
        return register_force_utils
    raw = zlib.decompress(base64.b64decode("".join(parts)))
    mod = types.ModuleType("app.force_utils_impl")
    mod.__file__ = str(_DIR / "force_utils_impl.py")
    exec(compile(raw, str(_DIR / "force_utils_impl.py"), "exec"), mod.__dict__)
    sys.modules["app.force_utils_impl"] = mod
    _orig = mod.register_force_utils

    def register_force_utils(app, templates=None):
        try:
            from app.boot_session import install as install_session
            install_session(app, templates)
        except Exception as e:
            print("force_utils: boot_session:", e)
            try:
                from app.signed_session import install_auth_hooks
                install_auth_hooks()
            except Exception as e2:
                print("force_utils: signed_session:", e2)
        try:
            _orig(app, templates)
        except TypeError:
            _orig(app)
        try:
            from app.boot_session import install as install_session
            install_session(app, templates)
        except Exception as e:
            print("force_utils: boot_session rebind:", e)
        _install_extras(app, templates)
        return app

    return register_force_utils


def _install_extras(app, templates=None):
    try:
        from app.boot_static import install as install_static
        install_static(app)
    except Exception as e:
        print("force_utils: boot_static:", e)
    try:
        from app.repo_machine_patch import install as install_repo_m
        install_repo_m()
    except Exception as e:
        print("force_utils: repo_machine_patch:", e)
    try:
        from app.repo_detector_patch import install as install_repo_d
        install_repo_d()
    except Exception as e:
        print("force_utils: repo_detector_patch:", e)
    try:
        from app.user_sync_routes import register_user_sync_routes
        register_user_sync_routes(app)
        print("force_utils: user_sync_routes OK")
    except Exception as e:
        print("force_utils: user_sync_routes failed:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
        from app.users_routes import register_users_routes
        register_users_routes(app, templates)
        print("force_utils: users_routes re-registered")
    except Exception as e:
        print("force_utils: users_routes:", e)
    try:
        from app.register_brachy_qa import install as install_brachy_qa
        install_brachy_qa(app, templates)
    except Exception as e:
        print("force_utils: brachy_qa:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
        from app.tolerances_routes import register_tolerances_routes
        register_tolerances_routes(app, templates)
        print("force_utils: tolerances_routes OK")
    except Exception as e:
        print("force_utils: tolerances_routes:", e)
    try:
        from app.boot_machines import install as install_machines
        install_machines(app, templates)
    except Exception as e:
        print("force_utils: boot_machines:", e)
    try:
        from app.boot_detectors import install as install_det
        install_det(app, templates)
        print("force_utils: boot_detectors OK")
    except Exception as e:
        print("force_utils: boot_detectors:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
        from app.feature_routes import register_feature_routes
        register_feature_routes(app, templates)
        print("force_utils: feature_routes OK")
    except Exception as e:
        print("force_utils: feature_routes:", e)
    try:
        from app.qa_ux_patch import install as install_qa_ux
        install_qa_ux(app, templates)
    except Exception as e:
        print("force_utils: qa_ux_patch:", e)
    try:
        from app.boot_department import install as install_dept
        install_dept(app, templates)
    except Exception as e:
        print("force_utils: boot_department:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
        from app.corrections_fix import install as install_corr
        install_corr(app, templates)
    except Exception as e:
        print("force_utils: corrections_fix:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
        from app.brachy_merge import install as install_brachy_merge
        install_brachy_merge(app, templates)
        print("force_utils: brachy_merge OK")
    except Exception as e:
        print("force_utils: brachy_merge:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
        from app.fix_oar import register_fix_oar
        register_fix_oar(app, templates)
        print("force_utils: fix_oar OK")
    except Exception as e:
        print("force_utils: fix_oar:", e)
    try:
        from app.main import templates as tpl
        templates = templates or tpl
        from app.activity_calc_routes import register_activity_calc_routes
        register_activity_calc_routes(app, templates)
        print("force_utils: activity_calc_routes OK")
    except Exception as e:
        print("force_utils: activity_calc_routes:", e)
    try:
        from app.boot_audit import install as install_audit
        install_audit(app, templates)
        print("force_utils: boot_audit OK")
    except Exception as e:
        print("force_utils: boot_audit:", e)
    try:
        from app.boot_shielding_tmr import install as install_st
        install_st(app, templates)
        print("force_utils: shielding+tmr OK")
    except Exception as e:
        print("force_utils: shielding+tmr:", e)
    try:
        from app.boot_session import install as install_session
        install_session(app, templates)
    except Exception as e:
        print("force_utils: boot_session final:", e)


register_force_utils = _load()
{% endraw %}
