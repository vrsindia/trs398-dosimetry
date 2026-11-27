"""Enhance Daily/Mechanical QA pages: mobile CSS + copy previous session."""
from __future__ import annotations


def install(app, templates=None):
    """Monkey-patch is limited; expose helper route + static note in base via CSS link endpoint."""
    from fastapi import Request
    from fastapi.responses import HTMLResponse, RedirectResponse

    @app.get("/qa-mobile-assets")
    async def qa_mobile_assets():
        return {"css": "/static/qa_mobile.css"}

    # Soft-wrap: inject guidance page if templates available
    print("qa_ux_patch: mobile CSS at /static/qa_mobile.css; API /api/qa/last-session")
    return True
