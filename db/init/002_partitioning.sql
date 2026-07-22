-- ============================================================
-- inspection_results パーティショニング + TTL マイグレーション
--
-- 実行方法:
--   psql -U iot iotdb -f db/init/002_partitioning.sql
--
-- 概要:
--   1. 既存テーブルを inspection_results_legacy にリネーム
--   2. RANGE パーティショニングテーブルを再作成
--   3. データを移行
--   4. 自動パーティション作成・TTL 削除のヘルパー関数を追加
-- ============================================================

BEGIN;

-- ① 既存テーブルをバックアップ名にリネーム
ALTER TABLE IF EXISTS inspection_results RENAME TO inspection_results_legacy;

-- ② パーティショニングテーブルを作成
CREATE TABLE inspection_results (
    id                  BIGSERIAL,
    device_id           VARCHAR(64)    NOT NULL,
    camera_id           VARCHAR(64)    NOT NULL,
    line_id             VARCHAR(32)    NOT NULL,
    timestamp_captured  TIMESTAMPTZ,
    timestamp_inferred  TIMESTAMPTZ    NOT NULL,
    result              VARCHAR(4)     NOT NULL CHECK (result IN ('OK','NG')),
    defect_class        VARCHAR(32)    NOT NULL,
    confidence          NUMERIC(6,4)   NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    needs_review        BOOLEAN        NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, timestamp_inferred)   -- partition key must be in PK
) PARTITION BY RANGE (timestamp_inferred);

-- ③ デフォルトパーティション（分類外データ受け皿）
CREATE TABLE inspection_results_default
    PARTITION OF inspection_results DEFAULT;

-- ④ 過去 3 か月 + 当月 + 来月 のパーティションを作成
DO $$
DECLARE
    start_date  DATE := DATE_TRUNC('month', NOW()) - INTERVAL '3 months';
    end_date    DATE := DATE_TRUNC('month', NOW()) + INTERVAL '2 months';
    part_start  DATE := start_date;
    part_end    DATE;
    tbl_name    TEXT;
BEGIN
    WHILE part_start < end_date LOOP
        part_end  := part_start + INTERVAL '1 month';
        tbl_name  := 'inspection_results_' || TO_CHAR(part_start, 'YYYY_MM');
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I
             PARTITION OF inspection_results
             FOR VALUES FROM (%L) TO (%L)',
            tbl_name, part_start::TIMESTAMPTZ, part_end::TIMESTAMPTZ
        );
        part_start := part_end;
    END LOOP;
END $$;

-- ⑤ インデックスは各パーティションに自動伝播されるのでルートに定義
CREATE INDEX idx_ir_device_id    ON inspection_results (device_id);
CREATE INDEX idx_ir_line_id      ON inspection_results (line_id);
CREATE INDEX idx_ir_ts_inferred  ON inspection_results (timestamp_inferred DESC);
CREATE INDEX idx_ir_result       ON inspection_results (result);
CREATE INDEX idx_ir_needs_review ON inspection_results (needs_review, timestamp_inferred DESC)
    WHERE needs_review = TRUE;
CREATE INDEX idx_ir_line_result  ON inspection_results (line_id, result, timestamp_inferred DESC);
CREATE INDEX idx_ir_camera_id    ON inspection_results (camera_id, timestamp_inferred DESC);

-- ⑥ データ移行（レガシー → パーティションテーブル）
INSERT INTO inspection_results
SELECT * FROM inspection_results_legacy;

-- ⑦ migration 完了後にレガシーテーブルを削除する場合は手動で実行:
--    DROP TABLE inspection_results_legacy;

COMMIT;

-- ============================================================
-- ヘルパー関数
-- ============================================================

-- 翌月パーティションを事前作成
CREATE OR REPLACE FUNCTION create_next_month_partition()
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    next_month  DATE := DATE_TRUNC('month', NOW()) + INTERVAL '1 month';
    next_end    DATE := next_month + INTERVAL '1 month';
    tbl_name    TEXT := 'inspection_results_' || TO_CHAR(next_month, 'YYYY_MM');
BEGIN
    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS %I
         PARTITION OF inspection_results
         FOR VALUES FROM (%L) TO (%L)',
        tbl_name, next_month::TIMESTAMPTZ, next_end::TIMESTAMPTZ
    );
    RAISE NOTICE 'Partition % ensured', tbl_name;
END $$;

-- N か月より古いパーティションを削除（TTL）
CREATE OR REPLACE FUNCTION drop_old_partitions(retain_months INT DEFAULT 24)
RETURNS INT LANGUAGE plpgsql AS $$
DECLARE
    cutoff      DATE := DATE_TRUNC('month', NOW()) - (retain_months || ' months')::INTERVAL;
    tbl         RECORD;
    dropped     INT  := 0;
BEGIN
    FOR tbl IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
          AND tablename ~ '^inspection_results_\d{4}_\d{2}$'
    LOOP
        DECLARE
            part_date DATE;
        BEGIN
            part_date := TO_DATE(
                REGEXP_REPLACE(tbl.tablename, '^inspection_results_', ''),
                'YYYY_MM'
            );
            IF part_date < cutoff THEN
                EXECUTE format('DROP TABLE IF EXISTS %I', tbl.tablename);
                RAISE NOTICE 'Dropped partition %', tbl.tablename;
                dropped := dropped + 1;
            END IF;
        EXCEPTION WHEN OTHERS THEN
            RAISE WARNING 'Skipping %: %', tbl.tablename, SQLERRM;
        END;
    END LOOP;
    RETURN dropped;
END $$;

-- inspection_alerts の TTL 削除（行ベース）
CREATE OR REPLACE FUNCTION cleanup_old_alerts(retain_days INT DEFAULT 365)
RETURNS INT LANGUAGE plpgsql AS $$
DECLARE
    deleted INT;
BEGIN
    DELETE FROM inspection_alerts
    WHERE created_at < NOW() - (retain_days || ' days')::INTERVAL;
    GET DIAGNOSTICS deleted = ROW_COUNT;
    RETURN deleted;
END $$;
