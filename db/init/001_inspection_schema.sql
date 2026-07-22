-- ============================================================
-- IoT Inspection Database Schema
-- ============================================================
-- Tables:
--   inspection_results  : individual AI inference outcomes
--   inspection_alerts   : NG-rate threshold alerts from Spark
-- Views:
--   line_stats          : per-line NG rate summary (last 24h)
-- ============================================================

CREATE TABLE IF NOT EXISTS inspection_results (
    id                  BIGSERIAL PRIMARY KEY,
    device_id           VARCHAR(64)    NOT NULL,
    camera_id           VARCHAR(64)    NOT NULL,
    line_id             VARCHAR(32)    NOT NULL,           -- extracted from device_id
    timestamp_captured  TIMESTAMPTZ,
    timestamp_inferred  TIMESTAMPTZ    NOT NULL,
    result              VARCHAR(4)     NOT NULL CHECK (result IN ('OK','NG')),
    defect_class        VARCHAR(32)    NOT NULL,
    confidence          NUMERIC(6,4)   NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    needs_review        BOOLEAN        NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ir_device_id    ON inspection_results (device_id);
CREATE INDEX IF NOT EXISTS idx_ir_line_id      ON inspection_results (line_id);
CREATE INDEX IF NOT EXISTS idx_ir_ts_inferred  ON inspection_results (timestamp_inferred DESC);
CREATE INDEX IF NOT EXISTS idx_ir_result       ON inspection_results (result);
-- Composite: review queue (most common API query pattern)
CREATE INDEX IF NOT EXISTS idx_ir_needs_review ON inspection_results (needs_review, timestamp_inferred DESC)
    WHERE needs_review = TRUE;
-- Composite: per-line NG summary (used by Spark aggregation and line_stats view)
CREATE INDEX IF NOT EXISTS idx_ir_line_result  ON inspection_results (line_id, result, timestamp_inferred DESC);

-- ============================================================

CREATE TABLE IF NOT EXISTS inspection_alerts (
    id                  BIGSERIAL PRIMARY KEY,
    alert_type          VARCHAR(64)    NOT NULL DEFAULT 'NG_RATE_EXCEEDED',
    line_id             VARCHAR(32)    NOT NULL,
    device_id           VARCHAR(64)    NOT NULL,
    window_start        TIMESTAMPTZ    NOT NULL,
    window_end          TIMESTAMPTZ    NOT NULL,
    total_count         INTEGER        NOT NULL,
    ng_count            INTEGER        NOT NULL,
    ng_rate             NUMERIC(6,4)   NOT NULL,
    ng_rate_threshold   NUMERIC(6,4)   NOT NULL,
    defect_breakdown    JSONB,
    created_at          TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ia_line_id     ON inspection_alerts (line_id);
CREATE INDEX IF NOT EXISTS idx_ia_created_at  ON inspection_alerts (created_at DESC);
-- Retrain monitor polls: count recent NG records
CREATE INDEX IF NOT EXISTS idx_ia_ng_rate     ON inspection_alerts (ng_rate, created_at DESC);

-- ============================================================
-- View: last-24h NG rate per line
-- ============================================================

CREATE OR REPLACE VIEW line_stats AS
SELECT
    line_id,
    COUNT(*)                                                AS total_count,
    SUM(CASE WHEN result = 'NG' THEN 1 ELSE 0 END)         AS ng_count,
    ROUND(
        SUM(CASE WHEN result = 'NG' THEN 1 ELSE 0 END)::NUMERIC
        / NULLIF(COUNT(*), 0) * 100,
        2
    )                                                       AS ng_rate_pct,
    MAX(timestamp_inferred)                                 AS last_inspected_at
FROM inspection_results
WHERE timestamp_inferred > NOW() - INTERVAL '24 hours'
GROUP BY line_id
ORDER BY ng_rate_pct DESC NULLS LAST;
