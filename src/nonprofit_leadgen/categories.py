"""Source-supported categories and exact membership filtering."""
CATEGORIES = ("Aging", "Arts & Culture", "Education", "Health", "Housing", "Immigration", "Legal Services", "Youth Services")


def normalize_category(value):
    if value is None or value == "":
        return ""
    if not isinstance(value, str) or len(value) > 100:
        raise ValueError("unknown category")
    normalized = value.strip().casefold()
    if not normalized:
        return ""
    for category in CATEGORIES:
        if category.casefold() == normalized:
            return category
    raise ValueError("unknown category")


# Imported categories are stored as comma-and-space separated labels.
CATEGORY_FILTER = "instr(', ' || COALESCE(o.category, '') || ', ', ', ' || ? || ', ') > 0"
