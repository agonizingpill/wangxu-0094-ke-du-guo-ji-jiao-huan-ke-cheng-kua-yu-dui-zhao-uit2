"""Cross-language relevance scoring and stable ordering for comparison sheets.

A course is a complete review candidate only when it covers *every* query
concept. Coverage is field-agnostic: an approved professional term inside a
long overview (weight 1) and a common word inside a short title (weight 3)
both establish the concept. The weighted score keeps the documented title/
overview calibration; ordering stays "submittable candidates first, then
score descending, then course code" so review slots are assigned
deterministically and reruns never reshuffle who gets a slot.
"""
from collections import defaultdict
from decimal import Decimal

from domain.catalog import exclusions
from domain.lexical import matched_concepts, occurs, units


def resolve_concepts(brief, approved_aliases):
    """Resolve the query text to concept codes using the brief's locale."""
    source_aliases = [entry for entry in approved_aliases if entry["locale"] == brief["locale"]]
    return matched_concepts(brief["search_text"], source_aliases)


def is_complete(evidence, required_concepts):
    """True when every resolved query concept has at least one field hit."""
    if required_concepts:
        return required_concepts <= set(evidence)
    # No glossary concept resolved: the same-locale full-title literal hit is
    # the only possible basis, and counts as complete on its own.
    return bool(evidence)


def score(brief, courses, approved_aliases):
    concepts = resolve_concepts(brief, approved_aliases)
    required = set(concepts)
    by_locale = defaultdict(list)
    for alias in approved_aliases:
        if alias["concept"] in concepts:
            by_locale[alias["locale"]].append((alias["concept"], alias["phrase"], units(alias["phrase"])))

    matches = []
    for course in courses:
        title, overview = units(course["title"]), units(course["overview"])
        evidence = {}
        for concept, label, phrase in by_locale[course["locale"]]:
            title_hit = occurs(title, phrase)
            weight = 3 if title_hit else 1 if occurs(overview, phrase) else 0
            if weight and (concept not in evidence or weight > evidence[concept]["weight"]):
                evidence[concept] = {
                    "source": concepts[concept], "translation": label,
                    "field": "title" if title_hit else "overview", "weight": weight,
                }
        # Same-locale titles can also match exact words outside the glossary.
        if not evidence and course["locale"] == brief["locale"]:
            query = units(brief["search_text"])
            if occurs(title, query):
                evidence["literal"] = {
                    "source": brief["search_text"], "field": "title", "weight": 1,
                }
        if evidence:
            denominator = 3 * max(len(concepts), 1)
            relevance = Decimal(sum(x["weight"] for x in evidence.values())) / Decimal(denominator)
            matches.append({
                "course_code": course["code"],
                "score": relevance.quantize(Decimal("0.001")),
                "evidence": evidence,
                "exclusions": exclusions(course, brief),
                "covered_concepts": sorted(key for key in evidence if key != "literal"),
                "complete": is_complete(evidence, required),
            })
    return sorted(matches, key=lambda row: (bool(row["exclusions"]), -row["score"], row["course_code"]))


def review_candidates(matches, limit=None):
    """Complete-coverage courses in ranked order, optionally capped at slots."""
    complete = [row for row in matches if row["complete"]]
    return complete[:limit] if limit is not None else complete
