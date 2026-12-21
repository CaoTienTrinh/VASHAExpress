-- ============================================================================
-- 04_metadata_tables.sql — Bảng quản trị nguồn, batch và nhật ký nạp (AC-10)
-- Theo đúng cấu trúc docs/dataengineer-docs.md §9
-- ============================================================================

CREATE TABLE IF NOT EXISTS metadata.data_sources (
    source_name TEXT PRIMARY KEY,
    pipeline_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    description TEXT,
    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS metadata.ingestion_batches (
    batch_id        TEXT PRIMARY KEY,
    pipeline_id     TEXT      NOT NULL,
    source_name     TEXT      NOT NULL,
    dataset_group   TEXT      NOT NULL,
    raw_path        TEXT,
    checksum_sha256 TEXT,
    record_count    INTEGER   NOT NULL DEFAULT 0,
    status          TEXT      NOT NULL,
    error_message   TEXT,
    ingested_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS metadata.ingestion_logs (
    log_id        BIGSERIAL PRIMARY KEY,
    batch_id      TEXT      NOT NULL,
    stage         TEXT      NOT NULL,
    status        TEXT      NOT NULL,
    rows_in       INTEGER   NOT NULL DEFAULT 0,
    rows_out      INTEGER   NOT NULL DEFAULT 0,
    rows_rejected INTEGER   NOT NULL DEFAULT 0,
    message       TEXT,
    logged_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ingestion_logs_batch ON metadata.ingestion_logs (batch_id);
