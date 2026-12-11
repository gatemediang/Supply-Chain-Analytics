-- ============================================================================================
-- Data quality gate. Every check returns one row: check name, failing rows, PASS/FAIL.
-- In production these run before the semantic model refresh and block it on FAIL.
-- ============================================================================================
WITH checks AS (
    SELECT 'Parcel ID unique' AS check_name,
           COUNT(*) - COUNT(DISTINCT ParcelID) AS failing_rows FROM fact_parcel
    UNION ALL
    SELECT 'Orphan depot keys', COUNT(*) FROM fact_parcel p
        LEFT JOIN dim_depot d USING (DepotKey) WHERE d.DepotKey IS NULL
    UNION ALL
    SELECT 'Orphan customer keys', COUNT(*) FROM fact_parcel p
        LEFT JOIN dim_customer c USING (CustomerKey) WHERE c.CustomerKey IS NULL
    UNION ALL
    SELECT 'Orphan collection dates', COUNT(*) FROM fact_parcel p
        LEFT JOIN dim_date d ON d.DateKey = p.CollectionDateKey WHERE d.DateKey IS NULL
    UNION ALL
    SELECT 'Due date before collection', COUNT(*) FROM fact_parcel WHERE DueDateKey <= CollectionDateKey
    UNION ALL
    SELECT 'Delivered parcels missing delivery date', COUNT(*) FROM fact_parcel
        WHERE OutcomeKey IN (1, 2) AND DeliveredDateKey = 0
    UNION ALL
    SELECT 'On-time flag but delivered after due date', COUNT(*) FROM fact_parcel
        WHERE IsOnTime = 1 AND DeliveredDateKey > DueDateKey
    UNION ALL
    SELECT 'Negative money values', COUNT(*) FROM fact_parcel
        WHERE RevenueGBP < 0 OR DeliveryCostGBP < 0 OR ClaimCostGBP < 0
    UNION ALL
    SELECT 'Capacity rows: in-house parcels over capacity', COUNT(*) FROM fact_depot_capacity
        WHERE InHouseParcels > InHouseCapacity
    UNION ALL
    SELECT 'Capacity rows: split does not add up', COUNT(*) FROM fact_depot_capacity
        WHERE InHouseParcels + SubcontractParcels <> ParcelsAssigned
    UNION ALL
    SELECT 'Capacity fact reconciles to parcel fact (depot-days off)', COUNT(*) FROM (
        SELECT CollectionDateKey AS DateKey, DepotKey, COUNT(*) n FROM fact_parcel GROUP BY ALL
    ) a FULL JOIN fact_depot_capacity c USING (DateKey, DepotKey)
        WHERE a.n IS DISTINCT FROM c.ParcelsAssigned
    UNION ALL
    -- the bug in the original case study: supplier names that do not match across tables
    SELECT 'Rate cards referencing unknown carrier', COUNT(*) FROM carrier_rate_cards r
        LEFT JOIN dim_carrier c USING (CarrierKey) WHERE c.CarrierKey IS NULL
)
SELECT check_name, failing_rows, CASE WHEN failing_rows = 0 THEN 'PASS' ELSE 'FAIL' END AS result
FROM checks;
