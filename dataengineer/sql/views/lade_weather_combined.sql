-- ============================================================================
-- lade_weather_combined.sql — View kết hợp LaDe (delivery) + Open-Meteo Weather
-- Tiêu chí liên kết: cùng thành phố (city_std), cùng ngày (ds) và cùng giờ nhận đơn (obs_hour)
-- ============================================================================

CREATE OR REPLACE VIEW source_lade.v_lade_weather_combined AS
SELECT
    d.city_std,
    d.order_id,
    d.courier_id,
    d.region_id,
    d.aoi_id,
    d.ds,
    d.accept_ts,
    d.finish_ts,
    d.duration_minutes,
    d.distance_km,
    d.is_overnight_rollover,
    w.obs_time,
    w.temperature_c,
    w.humidity_pct,
    w.precipitation_mm,
    w.wind_speed_kmh,
    w.is_rainy,
    (w.obs_time IS NOT NULL) AS weather_matched
FROM source_lade.delivery_data AS d
LEFT JOIN source_external.weather_data AS w
    ON d.city_std = w.city_std
   AND d.ds = w.ds
   AND EXTRACT(HOUR FROM d.accept_ts)::INTEGER = w.obs_hour;
