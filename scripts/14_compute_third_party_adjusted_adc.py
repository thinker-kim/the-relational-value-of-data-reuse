#!/usr/bin/env python3
"""Third-party-adjusted ADC using original eligible citation histories.

Preserve original dyads, original index year T, and cumulative
independent citation histories through T+2.

Only retain evidence records that have at least one compatible
counterpart without a shared third-party coauthor.

Unknown authorship evidence is not treated as verified clean.
"""

import argparse
from common import P, duck, q, log, dump


ap = argparse.ArgumentParser()
ap.add_argument('--threads', type=int, default=12)
ap.add_argument('--mem', type=int, default=90)
ap.add_argument('--test', action='store_true')
args = ap.parse_args()

c = duck(args.threads, args.mem)

study = P('staging/positive_by_study.parquet')
first = P('staging/positive_first_T.parquet')
positive = P('derived/adc/positive_dyads.parquet')

for path in (study, first, positive):
    if not path.is_file():
        raise FileNotFoundError(path)

# ------------------------------------------------------------
# 1. Define compatibility between eligible evidence records.
# ------------------------------------------------------------

c.execute("""
CREATE OR REPLACE MACRO clean_pair(x, y, focal_a, focal_b) AS (
    CASE
        WHEN x.ref_id IS NULL OR y.ref_id IS NULL
            THEN NULL

        WHEN x.ref_id = y.ref_id
            THEN FALSE

        WHEN x.author_ids IS NULL
          OR y.author_ids IS NULL
          OR LEN(x.author_ids) = 0
          OR LEN(y.author_ids) = 0
            THEN NULL

        ELSE NOT LIST_HAS_ANY(
            LIST_FILTER(
                x.author_ids,
                z -> z <> focal_a AND z <> focal_b
            ),
            LIST_FILTER(
                y.author_ids,
                z -> z <> focal_a AND z <> focal_b
            )
        )
    END
)
""")

# ------------------------------------------------------------
# 2. Unit tests: verify SQL and evidence logic.
# ------------------------------------------------------------

log('Running third-party compatibility unit tests')

test = c.execute("""
WITH cases AS (
    SELECT
        STRUCT_PACK(
            ref_id := 'r1',
            author_ids := ['A', 'C']
        ) x,

        STRUCT_PACK(
            ref_id := 'r2',
            author_ids := ['B', 'D']
        ) y_clean,

        STRUCT_PACK(
            ref_id := 'r3',
            author_ids := ['B', 'C']
        ) y_shared,

        STRUCT_PACK(
            ref_id := 'r4',
            author_ids := NULL::VARCHAR[]
        ) y_unknown
)
SELECT
    clean_pair(x, y_clean, 'A', 'B'),
    clean_pair(x, y_shared, 'A', 'B'),
    clean_pair(x, y_unknown, 'A', 'B'),
    clean_pair(x, x, 'A', 'B')
FROM cases
""").fetchone()

assert test == (True, False, None, False), test

log(f'Compatibility tests passed: {test}')

# ------------------------------------------------------------
# 3. Original ADC inputs.
# ------------------------------------------------------------

c.execute(f"""
CREATE VIEW original_positive AS
SELECT
    author1_id AS a,
    author2_id AS b,
    first_data_coupling_year AS t,
    adc_min_cumulative_t2 AS original_adc
FROM read_parquet({q(positive)})
""")

c.execute(f"""
CREATE VIEW original_first AS
SELECT a,b,t
FROM read_parquet({q(first)})
""")

c.execute(f"""
CREATE VIEW original_studies AS
SELECT study_id,a,b,xa,yb,t_dataset
FROM read_parquet({q(study)})
""")

if args.test:
    c.execute("""
    CREATE VIEW eligible_studies AS
    SELECT
        s.study_id,
        s.a,
        s.b,
        s.t_dataset AS t,
        LIST_FILTER(s.xa, h -> h.yr <= s.t_dataset + 2) AS xa,
        LIST_FILTER(s.yb, h -> h.yr <= s.t_dataset + 2) AS yb
    FROM (
        SELECT *
        FROM original_studies
        LIMIT 10000
    ) s
    """)
else:
    c.execute("""
    CREATE VIEW eligible_studies AS
    SELECT
        s.study_id,
        s.a,
        s.b,
        d.t,
        LIST_FILTER(s.xa, h -> h.yr <= d.t + 2) AS xa,
        LIST_FILTER(s.yb, h -> h.yr <= d.t + 2) AS yb
    FROM original_studies s
    JOIN original_first d USING(a,b)
    WHERE s.t_dataset <= d.t + 2
    """)

# ------------------------------------------------------------
# 4. Score original eligible histories.
#
# A record is clean-compatible if at least one eligible
# record on the opposite side is demonstrably clean.
#
# Preserve original record-level counting, rather than
# redefining ADC as a count of evidence combinations.
# ------------------------------------------------------------

score_sql = """
WITH compatible AS (
    SELECT
        study_id,
        a,
        b,
        t,

        LEN(xa) AS original_n_a,
        LEN(yb) AS original_n_b,

        LIST_FILTER(
            xa,
            x -> LEN(
                LIST_FILTER(
                    yb,
                    y -> clean_pair(x,y,a,b) IS TRUE
                )
            ) > 0
        ) AS clean_a,

        LIST_FILTER(
            yb,
            y -> LEN(
                LIST_FILTER(
                    xa,
                    x -> clean_pair(x,y,a,b) IS TRUE
                )
            ) > 0
        ) AS clean_b,

        COALESCE(
            LIST_SUM(
                LIST_TRANSFORM(
                    xa,
                    x -> LEN(
                        LIST_FILTER(
                            yb,
                            y -> clean_pair(x,y,a,b) IS NULL
                        )
                    )
                )
            ), 0
        ) AS unknown_pairs,

        COALESCE(
            LIST_SUM(
                LIST_TRANSFORM(
                    xa,
                    x -> LEN(
                        LIST_FILTER(
                            yb,
                            y -> clean_pair(x,y,a,b) IS TRUE
                        )
                    )
                )
            ), 0
        ) AS clean_pairs

    FROM eligible_studies
)

SELECT
    study_id,a,b,t,
    original_n_a,
    original_n_b,

    LEAST(original_n_a,original_n_b)
        AS original_score,

    LEN(clean_a) AS n_clean_a,
    LEN(clean_b) AS n_clean_b,

    unknown_pairs,
    clean_pairs,

    LEAST(LEN(clean_a),LEN(clean_b))
        AS score

FROM compatible
"""

# ------------------------------------------------------------
# 5. Compile full SQL and test against actual input schema.
# ------------------------------------------------------------

log('Validating third-party scoring SQL')

c.execute('EXPLAIN ' + score_sql)

if args.test:
    result = c.execute(f"""
        SELECT
            COUNT(*) AS n,
            SUM(original_score) AS original_score_sum,
            SUM(score) AS adjusted_score_sum,
            COUNT(*) FILTER (
                WHERE score < 0 OR score > original_score
            ) AS invalid_scores,
            SUM(unknown_pairs) AS unknown_pairs
        FROM ({score_sql})
    """).fetchone()

    print('TEST RESULT:', result)

    if result[0] == 0 or result[3] != 0:
        raise RuntimeError('Third-party scoring test failed')

    log('PASS: test completed without writing analysis outputs')
    c.close()
    raise SystemExit(0)

# ------------------------------------------------------------
# 6. Full study-level adjusted scores.
# ------------------------------------------------------------

out = P('robustness/thirdparty_study_contribution.parquet')
out.parent.mkdir(parents=True, exist_ok=True)

log('Computing third-party scores from original eligible histories')

c.execute(f"""
COPY ({score_sql})
TO {q(out)}
(FORMAT PARQUET, COMPRESSION ZSTD)
""")

study_qc = c.execute(f"""
SELECT
    COUNT(*) AS n,
    COUNT(*) FILTER (
        WHERE score < 0
           OR score > original_score
           OR score IS NULL
    ) AS invalid_scores
FROM read_parquet({q(out)})
""").fetchone()

if study_qc[1] != 0:
    raise RuntimeError(f'Invalid study scores: {study_qc}')

log(f'Study-level QC passed: {study_qc}')

# ------------------------------------------------------------
# 7. Aggregate by original author dyad and index year.
# ------------------------------------------------------------

res = P('robustness/thirdparty_adc_by_pair.parquet')

log('Aggregating study contributions by original dyad')

c.execute(f"""
COPY (
    WITH scores AS (
        SELECT
            a,b,t,

            SUM(original_score)::BIGINT
                AS reconstructed_original_adc,

            SUM(score)::BIGINT
                AS observed_adjusted_adc,

            SUM(unknown_pairs)::BIGINT
                AS unknown_evidence_pairs,

            SUM(clean_pairs)::BIGINT
                AS clean_evidence_pairs

        FROM read_parquet({q(out)})
        GROUP BY a,b,t
    )

    SELECT
        p.a AS author1_id,
        p.b AS author2_id,
        p.t AS index_year,

        p.original_adc,
        s.reconstructed_original_adc,

        CASE
            WHEN s.observed_adjusted_adc IS NULL
                THEN NULL

            WHEN s.observed_adjusted_adc = 0
             AND s.unknown_evidence_pairs > 0
                THEN NULL

            ELSE s.observed_adjusted_adc
        END AS adjusted_adc,

        s.observed_adjusted_adc AS observed_lower_bound,

        COALESCE(s.unknown_evidence_pairs,0)
            AS unknown_evidence_pairs,

        COALESCE(s.clean_evidence_pairs,0)
            AS clean_evidence_pairs

    FROM original_positive p
    LEFT JOIN scores s USING(a,b,t)
)
TO {q(res)}
(FORMAT PARQUET, COMPRESSION ZSTD)
""")

# ------------------------------------------------------------
# 8. Required validation before marking stage complete.
# ------------------------------------------------------------

qc = c.execute(f"""
SELECT
    COUNT(*) AS pairs,

    COUNT(*) FILTER (
        WHERE adjusted_adc IS NULL
    ) AS n_unknown,

    COUNT(*) FILTER (
        WHERE adjusted_adc = 0
    ) AS n_zero,

    COUNT(*) FILTER (
        WHERE adjusted_adc > 0
    ) AS n_positive,

    COUNT(*) FILTER (
        WHERE reconstructed_original_adc
            IS DISTINCT FROM original_adc
    ) AS original_mismatch,

    COUNT(*) FILTER (
        WHERE adjusted_adc < 0
           OR adjusted_adc > original_adc
    ) AS invalid_adjusted,

    COUNT(*) FILTER (
        WHERE author1_id IS NULL
           OR author2_id IS NULL
           OR index_year IS NULL
           OR author1_id >= author2_id
    ) AS invalid_keys,

    COUNT(*) FILTER (
        WHERE adjusted_adc > 0
          AND unknown_evidence_pairs > 0
    ) AS positive_with_partial_unknown,

    COUNT(*) FILTER (
        WHERE adjusted_adc = original_adc
    ) AS unchanged,

    COUNT(*) FILTER (
        WHERE adjusted_adc < original_adc
    ) AS reduced

FROM read_parquet({q(res)})
""").fetchone()

columns = [
    'pairs',
    'unknown',
    'adjusted_zero',
    'adjusted_positive',
    'original_mismatch',
    'invalid_adjusted',
    'invalid_keys',
    'positive_with_partial_unknown',
    'unchanged',
    'reduced',
]

report = dict(zip(columns,qc))

expected = c.execute("""
    SELECT COUNT(*) FROM original_positive
""").fetchone()[0]

duplicate_keys = c.execute(f"""
SELECT COUNT(*)
FROM (
    SELECT author1_id,author2_id,index_year
    FROM read_parquet({q(res)})
    GROUP BY 1,2,3
    HAVING COUNT(*) > 1
)
""").fetchone()[0]

report.update(
    expected_pairs=expected,
    duplicate_keys=duplicate_keys,
    meaning='original eligible histories; fixed original T; through T+2',
    unknown_policy='positive observed lower bound retained; zero with unknown evidence becomes NULL'
)

dump(report,'manifests/thirdparty_qc.json')

print(report,flush=True)

if (
    report['pairs'] != expected
    or report['original_mismatch'] != 0
    or report['invalid_adjusted'] != 0
    or report['invalid_keys'] != 0
    or duplicate_keys != 0
):
    raise RuntimeError(f'Third-party final QC failed: {report}')

log('PASS: third-party adjusted ADC validated')
c.close()
