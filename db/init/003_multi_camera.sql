-- ============================================================
-- Multi-Camera Analytics Views
-- ============================================================
-- Views:
--   camera_stats      : per-camera NG rate summary (last 24h)
--   line_camera_pivot : pivot table — NG rate by line × camera
-- ============================================================

-- Per-camera statistics (last 24 h)
CREATE OR REPLACE VIEW camera_stats AS
SELECT
    camera_id,
    line_id,
    COUNT(*)                                                  AS total_count,
    SUM(CASE WHEN result = 'NG' THEN 1 ELSE 0 END)           AS ng_count,
    ROUND(
        SUM(CASE WHEN result = 'NG' THEN 1 ELSE 0 END)::NUMERIC
        / NULLIF(COUNT(*), 0) * 100,
        2
    )                                                         AS ng_rate_pct,
    ROUND(AVG(confidence)::NUMERIC, 4)                        AS avg_confidence,
    SUM(CASE WHEN needs_review THEN 1 ELSE 0 END)             AS needs_review_count,
    MIN(timestamp_inferred)                                   AS first_inspected_at,
    MAX(timestamp_inferred)                                   AS last_inspected_at
FROM inspection_results
WHERE timestamp_inferred > NOW() - INTERVAL '24 hours'
GROUP BY camera_id, line_id
ORDER BY line_id, camera_id;

-- Per-camera defect breakdown (last 24 h)
CREATE OR REPLACE VIEW camera_defect_breakdown AS
SELECT
    camera_id,
    line_id,
    defect_class,
    COUNT(*)                                     AS count,
    ROUND(
        COUNT(*)::NUMERIC / NULLIF(
            SUM(COUNT(*)) OVER (PARTITION BY camera_id, line_id), 0
        ) * 100,
        2
    )                                            AS pct
FROM inspection_results
WHERE timestamp_inferred > NOW() - INTERVAL '24 hours'
  AND result = 'NG'
GROUP BY camera_id, line_id, defect_class
ORDER BY line_id, camera_id, count DESC;
