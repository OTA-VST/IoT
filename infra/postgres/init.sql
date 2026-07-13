-- fa データ基盤の初期スキーマ。postgres コンテナ初回起動時に自動実行される
-- (/docker-entrypoint-initdb.d/)。Spark Structured Streaming が書き込む。

-- 生テレメトリ（1タグ1行）。value は数値/真偽が混在するため2列に振り分ける。
CREATE TABLE IF NOT EXISTS telemetry (
    id          BIGSERIAL PRIMARY KEY,
    device_id   TEXT             NOT NULL,
    tag_id      TEXT             NOT NULL,
    value_num   DOUBLE PRECISION,          -- 数値タグ (Temperature 等)。真偽タグは NULL
    value_bool  BOOLEAN,                   -- 真偽タグ (Running 等)。数値タグは NULL
    quality     TEXT,
    event_time  TIMESTAMPTZ      NOT NULL, -- payload の timestampUtc
    ingested_at TIMESTAMPTZ      NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_telemetry_tag_time ON telemetry (tag_id, event_time);

-- 集計（タグ別・1分ウィンドウ）。数値タグのみ対象。
CREATE TABLE IF NOT EXISTS telemetry_agg (
    window_start TIMESTAMPTZ     NOT NULL,
    window_end   TIMESTAMPTZ     NOT NULL,
    device_id    TEXT            NOT NULL,
    tag_id       TEXT            NOT NULL,
    avg_value    DOUBLE PRECISION,
    min_value    DOUBLE PRECISION,
    max_value    DOUBLE PRECISION,
    sample_count BIGINT,
    PRIMARY KEY (window_start, device_id, tag_id)
);
