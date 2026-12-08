"""Persistence and read-back of comparison sheets (course_match hit rows).

A sheet switch is an atomic delete-and-insert inside the worker transaction:
the new ranked hit set replaces the old one only when the whole calculation
and write succeed. If the switch fails the transaction rolls back and the
previous sheet version remains exactly as it was. Re-running a comparison
therefore never appends duplicate hit rows.

The read-back exposes at most REVIEW_LIMIT review slots and only the rows
that the comparison stored, which are the complete-coverage candidates;
when fewer qualify the list simply contains fewer rows.
"""
from psycopg.types.json import Jsonb

REVIEW_LIMIT = 12

_INSERT = (
    "INSERT INTO course_match(request_id,course_code,rank,score,evidence,exclusions) "
    "VALUES (%s,%s,%s,%s,%s,%s)"
)


def save(conn, request_id, matches):
    """Replace the sheet's hit rows with ``matches`` (ranked, dense 1..N)."""
    rows = [
        (request_id, row["course_code"], rank, row["score"], Jsonb(row["evidence"]), row["exclusions"])
        for rank, row in enumerate(matches, 1)
    ]
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM course_match WHERE request_id=%s", (request_id,))
        if rows:
            cursor.executemany(_INSERT, rows)
    return len(rows)


def for_review(conn, request_id, limit=REVIEW_LIMIT):
    return conn.execute(
        "SELECT m.course_code,m.rank,m.score,m.evidence,m.exclusions,c.title,c.locale,c.semester,c.credits "
        "FROM course_match m JOIN partner_course c ON c.code=m.course_code "
        "WHERE m.request_id=%s ORDER BY m.rank LIMIT %s",
        (request_id, limit),
    ).fetchall()


def all_rows(conn, request_id):
    """Every stored hit basis row for a sheet, in rank order (submission snapshot)."""
    return conn.execute(
        "SELECT course_code,rank,score,evidence,exclusions "
        "FROM course_match WHERE request_id=%s ORDER BY rank",
        (request_id,),
    ).fetchall()


def count(conn, request_id):
    return conn.execute(
        "SELECT count(*) AS n FROM course_match WHERE request_id=%s", (request_id,)
    ).fetchone()["n"]


def has_candidate(conn, request_id, code):
    return conn.execute(
        "SELECT 1 FROM course_match WHERE request_id=%s AND course_code=%s",
        (request_id, code),
    ).fetchone() is not None
