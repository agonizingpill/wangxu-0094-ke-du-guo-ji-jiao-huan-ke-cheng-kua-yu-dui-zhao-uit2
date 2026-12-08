-- Immutable record of the course selected for a submitted sheet together with
-- the exact match basis (hit concepts, fields, weights, scores and exclusions)
-- that the reviewer saw at submission time. Re-running comparisons never
-- rewrites this table, so a submitted sheet stays queryable by its original
-- hit evidence even if the current sheet is recomputed later.
CREATE TABLE equivalency_submission (
    request_id bigint PRIMARY KEY REFERENCES equivalency_request(id),
    course_code text NOT NULL REFERENCES partner_course(code),
    snapshot jsonb NOT NULL,
    submitted_at timestamptz NOT NULL DEFAULT now()
);
