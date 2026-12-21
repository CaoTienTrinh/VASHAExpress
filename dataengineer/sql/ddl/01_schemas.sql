-- ============================================================================
-- 01_schemas.sql — Phân tách schema logic trong PostgreSQL Data Warehouse
-- Theo đúng cấu trúc docs/dataengineer-docs.md §9
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS source_lade;
CREATE SCHEMA IF NOT EXISTS source_external;
CREATE SCHEMA IF NOT EXISTS metadata;
