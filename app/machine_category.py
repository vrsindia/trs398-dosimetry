"""Machine category helpers for DOSE pro."""

MACHINE_CATEGORIES = (
    ("ct_linac", "CT Linac"),
    ("mr_linac", "MR Linac"),
    ("brachy", "Brachytherapy"),
)

CATEGORY_LABELS = dict(MACHINE_CATEGORIES)

_ALIASES = {
    "ct_linac": "ct_linac",
    "ct-linac": "ct_linac",
    "ctlinac": "ct_linac",
    "ct linac": "ct_linac",
    "linac": "ct_linac",
    "c-arm": "ct_linac",
    "mr_linac": "mr_linac",
    "mr-linac": "mr_linac",
    "mrlinac": "mr_linac",
    "mr linac": "mr_linac",
    "mri linac": "mr_linac",
    "mri_linac": "mr_linac",
    "mr": "mr_linac",
    "brachy": "brachy",
    "brachytherapy": "brachy",
    "hdr": "brachy",
}


def normalize_category(value: str | None) -> str:
    if value is None:
        return "ct_linac"
    raw = str(value).strip()
    if not raw:
        return "ct_linac"
    if raw in CATEGORY_LABELS:
        return raw
    key = raw.lower().replace("–", "-").replace("—", "-")
    if key in _ALIASES:
        return _ALIASES[key]
    # label match
    for code, label in MACHINE_CATEGORIES:
        if key == label.lower():
            return code
    return "ct_linac"


def is_brachy(category: str | None) -> bool:
    return normalize_category(category) == "brachy"


def is_linac(category: str | None) -> bool:
    return normalize_category(category) in ("ct_linac", "mr_linac")


def category_label(category: str | None) -> str:
    return CATEGORY_LABELS.get(normalize_category(category), "CT Linac")


def embed_category_in_notes(notes: str, category: str) -> str:
    """If DB has no category column, keep category in notes as [[cat:mr_linac]]."""
    cat = normalize_category(category)
    base = (notes or "").strip()
    import re
    base = re.sub(r"\s*\[\[cat:[^\]]+\]\]\s*", " ", base).strip()
    tag = "[[cat:%s]]" % cat
    return (base + " " + tag).strip() if base else tag


def extract_category_from_notes(notes: str | None) -> str | None:
    import re
    m = re.search(r"\[\[cat:([^\]]+)\]\]", notes or "")
    if not m:
        return None
    return normalize_category(m.group(1))
