-- ============================================================================
-- lade_osm_combined.sql — View kết hợp LaDe (delivery) + OpenStreetMap POI
-- Tiêu chí liên kết: cùng city_std và POI nằm trong khung ~500m (~0.005 độ) quanh điểm giao
-- ============================================================================

CREATE OR REPLACE VIEW source_lade.v_lade_osm_combined AS
SELECT
    d.city_std,
    d.order_id,
    d.courier_id,
    d.aoi_id,
    d.aoi_type,
    d.ds,
    d.lng,
    d.lat,
    d.duration_minutes,
    COUNT(g.osm_id)                                              AS nearby_poi_count,
    COUNT(g.osm_id) FILTER (WHERE g.category = 'amenity')        AS nearby_amenity_count,
    COUNT(g.osm_id) FILTER (WHERE g.category = 'shop')           AS nearby_shop_count,
    (COUNT(g.osm_id) > 0)                                        AS osm_matched
FROM source_lade.delivery_data AS d
LEFT JOIN source_external.geographic_data AS g
    ON d.city_std = g.city_std
   AND ABS(d.lat - g.lat) <= 0.005
   AND ABS(d.lng - g.lng) <= 0.005
GROUP BY
    d.city_std,
    d.order_id,
    d.courier_id,
    d.aoi_id,
    d.aoi_type,
    d.ds,
    d.lng,
    d.lat,
    d.duration_minutes;
