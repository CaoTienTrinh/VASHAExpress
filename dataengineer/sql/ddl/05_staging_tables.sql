-- ============================================================================
-- 05_staging_tables.sql — Bảng tạm (staging) cho mỗi lần nạp trước khi Upsert
-- Tạo giống cấu trúc bảng đích (không ràng buộc PK để nạp nhanh vào staging)
-- ============================================================================

CREATE TABLE IF NOT EXISTS staging.stg_delivery_data (
    LIKE source_lade.delivery_data
);

CREATE TABLE IF NOT EXISTS staging.stg_pickup_data (
    LIKE source_lade.pickup_data
);

CREATE TABLE IF NOT EXISTS staging.stg_road_network (
    LIKE source_lade.road_network
);

CREATE TABLE IF NOT EXISTS staging.stg_courier_trajectory (
    LIKE source_lade.courier_trajectory
);

CREATE TABLE IF NOT EXISTS staging.stg_geographic_data (
    LIKE source_external.geographic_data
);

CREATE TABLE IF NOT EXISTS staging.stg_weather_data (
    LIKE source_external.weather_data
);
