-- ============================================================================
-- 03_external_tables.sql — Các bảng nguồn ngoài (Pipeline 2) trong source_external
-- Khớp 100% với configs/schemas/openstreetmap.yaml & weather.yaml
-- ============================================================================

CREATE TABLE IF NOT EXISTS source_external.geographic_data (
    osm_type    TEXT             NOT NULL,
    osm_id      BIGINT           NOT NULL,
    city_std    TEXT             NOT NULL,
    lat         DOUBLE PRECISION NOT NULL,
    lng         DOUBLE PRECISION NOT NULL,
    place_name  TEXT,
    category    TEXT             NOT NULL,
    subcategory TEXT,
    batch_id    TEXT             NOT NULL,
    source_name TEXT             NOT NULL,
    PRIMARY KEY (osm_type, osm_id)
);

CREATE INDEX IF NOT EXISTS idx_geo_city_cat ON source_external.geographic_data (city_std, category);

CREATE TABLE IF NOT EXISTS source_external.weather_data (
    city_std         TEXT             NOT NULL,
    obs_time         TIMESTAMP        NOT NULL,
    ds               TEXT             NOT NULL,
    obs_hour         INTEGER          NOT NULL,
    temperature_c    DOUBLE PRECISION NOT NULL,
    humidity_pct     DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION NOT NULL,
    wind_speed_kmh   DOUBLE PRECISION,
    is_rainy         BOOLEAN          NOT NULL,
    batch_id         TEXT             NOT NULL,
    source_name      TEXT             NOT NULL,
    PRIMARY KEY (city_std, obs_time)
);

CREATE INDEX IF NOT EXISTS idx_weather_city_ds_hour ON source_external.weather_data (city_std, ds, obs_hour);
