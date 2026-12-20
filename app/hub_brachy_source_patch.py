"""Deprecated: brachy hub is handled by app.brachy_merge."""

def register_hub_brachy_source_patch(app, templates=None):
    print("hub_brachy_source_patch: no-op (use brachy_merge)")
    return False
