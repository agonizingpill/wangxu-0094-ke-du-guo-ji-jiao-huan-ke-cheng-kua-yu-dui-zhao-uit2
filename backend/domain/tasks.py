from core.errors import DomainError
from domain import briefs, catalog, glossary, match_sheet, ranking


def run(conn, kind, payload):
    if kind != "compare_courses":
        raise DomainError(422, "Unknown course job")
    brief = briefs.find(conn, payload["reference"], lock=True)
    # The compare endpoint moves a draft/review sheet to queued before enqueue;
    # a direct re-run against an already-review sheet is idempotent as well.
    if brief["state"] == "queued":
        briefs.change_state(conn, brief, "queued", "review")
    elif brief["state"] != "review":
        raise DomainError(409, "Only a draft or open review sheet can be compared")

    matches = ranking.score(brief, catalog.list_courses(conn), glossary.approved(conn))
    review = ranking.review_candidates(matches)
    saved = match_sheet.save(conn, brief["id"], review)
    return {
        "reference": brief["reference"],
        "matches": saved,
        "eligible": sum(not match["exclusions"] for match in review),
    }
