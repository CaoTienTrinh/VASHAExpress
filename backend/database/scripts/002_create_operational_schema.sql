-- Tạo schema operational database
-- DBMS: PostgreSQL
-- Default target database: vashaexpress_operational

-- Quản lý các đơn hàng nhận
CREATE TABLE IF NOT EXISTS pickup_orders (
    order_id        BIGINT PRIMARY KEY,
    region_id       BIGINT,
    city            VARCHAR(100),
    courier_id      BIGINT,
    accept_time     TEXT,
    time_window_start TEXT,
    time_window_end TEXT,
    lng             DOUBLE PRECISION,
    lat             DOUBLE PRECISION,
    aoi_id          BIGINT,
    aoi_type        BIGINT,
    pickup_time     TEXT,
    pickup_gps_time TEXT,
    pickup_gps_lng  DOUBLE PRECISION,
    pickup_gps_lat  DOUBLE PRECISION,
    accept_gps_time TEXT,
    accept_gps_lng  DOUBLE PRECISION,
    accept_gps_lat  DOUBLE PRECISION,
    ds              BIGINT
);

-- Quản lý các đơn hàng giao
CREATE TABLE IF NOT EXISTS delivery_orders (
    order_id          BIGINT PRIMARY KEY,
    region_id         BIGINT,
    city              VARCHAR(100),
    courier_id        BIGINT,
    lng               DOUBLE PRECISION,
    lat               DOUBLE PRECISION,
    aoi_id            BIGINT,
    aoi_type          BIGINT,
    accept_time       TEXT,
    accept_gps_time   TEXT,
    accept_gps_lng    DOUBLE PRECISION,
    accept_gps_lat    DOUBLE PRECISION,
    delivery_time     TEXT,
    delivery_gps_time TEXT,
    delivery_gps_lng  DOUBLE PRECISION,
    delivery_gps_lat  DOUBLE PRECISION,
    ds                BIGINT
);