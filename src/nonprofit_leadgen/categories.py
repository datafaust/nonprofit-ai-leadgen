"""Dynamic source category counts and complete-label filtering."""
from collections import Counter, defaultdict

# Keep existing nonprofit category URLs/CLI selections valid even when they have no rows.
# Dropdown options come only from the database, not this compatibility list.
CATEGORIES = ("Aging", "Arts & Culture", "Education", "Health", "Housing", "Immigration", "Legal Services", "Youth Services")
UNCATEGORIZED = "__uncategorized__"


def parse_categories(value):
    """Use the existing comma-space separator; count each label once per organization."""
    return {label for part in (value or '').split(', ') if (label := part.strip())}


def category_counts_by_type(db):
    """One grouped scan; the empty type key contains counts across all organizations."""
    counts = defaultdict(Counter)
    for kind, value, count in db.execute('''SELECT organization_type, category, COUNT(*)
        FROM organizations GROUP BY organization_type, category'''):
        labels = parse_categories(value) or {None}
        for label in labels:
            counts[''][label] += count
            counts[kind][label] += count
    return counts


def normalize_category(value, categories=()):
    if value is None or value == "":
        return ""
    if not isinstance(value, str) or len(value) > 300:
        raise ValueError("unknown category")
    value = value.strip()
    if not value:
        return ""
    if value == UNCATEGORIZED:
        return value
    available = sorted((label for label in categories if label is not None), key=lambda label: (label.casefold(), label))
    if value in available:
        return value
    for category in (*available, *CATEGORIES):
        if category.casefold() == value.casefold():
            return category
    raise ValueError("unknown category")


# Imported categories are stored as comma-and-space separated labels.
CATEGORY_FILTER = "instr(', ' || COALESCE(o.category, '') || ', ', ', ' || ? || ', ') > 0"


def category_filter(category):
    if category == UNCATEGORIZED:
        return "trim(COALESCE(o.category, ''), ' ' || char(9) || char(10) || char(11) || char(12) || char(13)) = ''", ()
    return CATEGORY_FILTER, (category,)
