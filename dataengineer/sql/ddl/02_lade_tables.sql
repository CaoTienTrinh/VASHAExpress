-- ============================================================================
-- 02_lade_tables.sql — 4 bảng đích cho Pipeline 1 (LaDe) trong schema source_lade
-- Khớp 100% với configs/schemas/lade_*.yaml
-- ============================================================================

CREATE TABLE IF NOT EXISTS source_lade.delivery_data (
    city_std              TEXT             NOT NULL,
    order_id              TEXT             NOT NULL,
    region_id             BIGINT           NOT NULL,
    courier_id            BIGINT           NOT NULL,
    aoi_id                BIGINT           NOT NULL,
    aoi_type              BIGINT           NOT NULL,
    lng                   DOUBLE PRECISION NOT NULL,
    lat                   DOUBLE PRECISION NOT NULL,
    accept_time_raw       TEXT             NOT NULL,
    finish_time_raw       TEXT             NOT NULL,
    accept_ts             TIMESTAMP        NOT NULL,
    finish_ts             TIMESTAMP        NOT NULL,
    accept_gps_lng        DOUBLE PRECISION,
    accept_gps_lat        DOUBLE PRECISION,
    finish_gps_lng        DOUBLE PRECISION,
    finish_gps_lat        DOUBLE PRECISION,
    ds                    TEXT             NOT NULL,
    duration_minutes      DOUBLE PRECISION NOT NULL,
    distance_km           DOUBLE PRECISION,
    gps_status            TEXT             NOT NULL,
    is_overnight_rollover BOOLEAN          NOT NULL,
    batch_id              TEXT             NOT NULL,
    source_file           TEXT             NOT NULL,
    PRIMARY KEY (city_std, order_id)
);

CREATE INDEX IF NOT EXISTS idx_delivery_shift ON source_lade.delivery_data (city_std, courier_id, ds);
CREATE INDEX IF NOT EXISTS idx_delivery_batch ON source_lade.delivery_data (batch_id);

CREATE TABLE IF NOT EXISTS source_lade.pickup_data (
    city_std              TEXT             NOT NULL,
    order_id              TEXT             NOT NULL,
    region_id             BIGINT           NOT NULL,
    courier_id            BIGINT           NOT NULL,
    aoi_id                BIGINT           NOT NULL,
    aoi_type              BIGINT           NOT NULL,
    lng                   DOUBLE PRECISION NOT NULL,
    lat                   DOUBLE PRECISION NOT NULL,
    accept_time_raw       TEXT             NOT NULL,
    finish_time_raw       TEXT             NOT NULL,
    time_window_start_raw TEXT,
    time_window_end_raw   TEXT,
    accept_ts             TIMESTAMP        NOT NULL,
    finish_ts             TIMESTAMP        NOT NULL,
    time_window_start_ts  TIMESTAMP,
    time_window_end_ts    TIMESTAMP,
    accept_gps_lng        DOUBLE PRECISION,
    accept_gps_lat        DOUBLE PRECISION,
    finish_gps_lng        DOUBLE PRECISION,
    finish_gps_lat        DOUBLE PRECISION,
    ds                    TEXT             NOT NULL,
    duration_minutes      DOUBLE PRECISION NOT NULL,
    sla_buffer_minutes    DOUBLE PRECISION,
    is_sla_breached       BOOLEAN          NOT NULL,
    distance_km           DOUBLE PRECISION,
    gps_status            TEXT             NOT NULL,
    is_overnight_rollover BOOLEAN          NOT NULL,
    batch_id              TEXT             NOT NULL,
    source_file           TEXT             NOT NULL,
    PRIMARY KEY (city_std, order_id)
);

CREATE INDEX IF NOT EXISTS idx_pickup_shift ON source_lade.pickup_data (city_std, courier_id, ds);
CREATE INDEX IF NOT EXISTS idx_pickup_batch ON source_lade.pickup_data (batch_id);

CREATE TABLE IF NOT EXISTS source_lade.road_network (
    city_std          TEXT             NOT NULL,
    osm_id            BIGINT           NOT NULL,
    code              BIGINT,
    fclass            TEXT             NOT NULL,
    has_name          BOOLEAN          NOT NULL,
    has_ref           BOOLEAN          NOT NULL,
    oneway            TEXT,
    layer             BIGINT,
    bridge            TEXT,
    tunnel            TEXT,
    assumed_speed_kmh DOUBLE PRECISION NOT NULL,
    length_m          DOUBLE PRECISION NOT NULL,
    travel_time_sec   DOUBLE PRECISION NOT NULL,
    start_lng_wgs84   DOUBLE PRECISION NOT NULL,
    start_lat_wgs84   DOUBLE PRECISION NOT NULL,
    end_lng_wgs84     DOUBLE PRECISION NOT NULL,
    end_lat_wgs84     DOUBLE PRECISION NOT NULL,
    geometry_wkt_3857 TEXT             NOT NULL,
    batch_id          TEXT             NOT NULL,
    source_file       TEXT             NOT NULL,
    PRIMARY KEY (city_std, osm_id)
);

CREATE INDEX IF NOT EXISTS idx_road_city_fclass ON source_lade.road_network (city_std, fclass);

CREATE TABLE IF NOT EXISTS source_lade.courier_trajectory (
    postman_id   TEXT             NOT NULL,
    ds           TEXT             NOT NULL,
    gps_time_raw TEXT             NOT NULL,
    gps_ts       TIMESTAMP        NOT NULL,
    x_local_m    DOUBLE PRECISION NOT NULL,
    y_local_m    DOUBLE PRECISION NOT NULL,
    batch_id     TEXT             NOT NULL,
    source_file  TEXT             NOT NULL,
    PRIMARY KEY (postman_id, ds, gps_time_raw)
);
