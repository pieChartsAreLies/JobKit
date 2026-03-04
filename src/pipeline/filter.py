import re
from src.profile.models import Rubric

def matches_title_filter(title: str, rubric: Rubric) -> bool:
    title_lower = title.lower()

    for term in rubric.title_exclude_terms:
        if term.lower() in title_lower:
            leadership = ["director", "vp", "vice president", "head", "chief"]
            if not any(lk in title_lower for lk in leadership):
                return False

    if rubric.title_include_pattern:
        return bool(re.search(rubric.title_include_pattern, title, re.IGNORECASE))

    return True
