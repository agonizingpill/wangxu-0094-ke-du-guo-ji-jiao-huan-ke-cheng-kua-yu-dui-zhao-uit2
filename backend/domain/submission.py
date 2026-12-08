from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain import briefs, catalog, match_sheet


def submit(conn, reference, code):
    brief = briefs.find(conn, reference, lock=True)
    if brief["state"] != "review":
        raise DomainError(409, "Only an open review sheet can be submitted")
    if not match_sheet.has_candidate(conn, brief["id"], code):
        raise DomainError(409, "The course is absent from this comparison sheet")
    course = catalog.course_for_submission(conn, code)
    issues = catalog.exclusions(course, brief)
    if issues:
        raise DomainError(409, ", ".join(issues))

    result = conn.execute(
        "UPDATE equivalency_request SET state='submitted',selected_course=%s WHERE id=%s "
        "RETURNING reference,state,selected_course",
        (code, brief["id"]),
    ).fetchone()

    # Freeze the exact hit basis the reviewer acted on. This record is never
    # rewritten by later comparisons, so a submitted sheet remains queryable
    # by its original matching evidence and no selection record is lost.
    basis = match_sheet.all_rows(conn, brief["id"])
    snapshot = {
        "reference": reference,
        "course_code": code,
        "home_course": brief["home_course"],
        "search_text": brief["search_text"],
        "locale": brief["locale"],
        "semester": brief["semester"],
        "minimum_credits": float(brief["minimum_credits"]),
        "selected": {
            "code": course["code"],
            "title": course["title"],
            "locale": course["locale"],
            "semester": course["semester"],
            "credits": float(course["credits"]),
            "campus": course["campus"],
            "exchange_open": course["exchange_open"],
        },
        "match_basis": [
            {
                "course_code": row["course_code"],
                "rank": row["rank"],
                "score": float(row["score"]),
                "evidence": row["evidence"],
                "exclusions": row["exclusions"],
            }
            for row in basis
        ],
    }
    conn.execute(
        "INSERT INTO equivalency_submission(request_id,course_code,snapshot) "
        "VALUES (%s,%s,%s) "
        "ON CONFLICT (request_id) DO UPDATE SET "
        "course_code=EXCLUDED.course_code, snapshot=EXCLUDED.snapshot, submitted_at=now()",
        (brief["id"], code, Jsonb(snapshot)),
    )
    return result


def snapshot_for(conn, request_id):
    return conn.execute(
        "SELECT request_id,course_code,snapshot,submitted_at "
        "FROM equivalency_submission WHERE request_id=%s",
        (request_id,),
    ).fetchone()
