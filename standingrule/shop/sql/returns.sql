-- rule: RET-2101
CREATE VIEW open_windows AS
SELECT parcel_id, delivered_on + CASE WHEN zone = '7' THEN 16 ELSE 14 END AS closes_on
FROM parcels;
