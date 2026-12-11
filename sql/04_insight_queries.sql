-- ============================================================================================
-- Insight queries behind the findings in README.md. Each block is labelled; run_sql.py splits
-- on the "-- @name" markers and writes each result to docs/insights/<name>.csv
-- ============================================================================================

-- @carrier_quality_adjusted_cost
-- Subcontractors look cheaper per drop. Do they stay cheaper once failures are paid for?
SELECT
    Carrier,
    CarrierType,
    COUNT(*)                                                   AS parcels,
    ROUND(AVG(IsOnTime), 4)                                    AS on_time_pct,
    ROUND(AVG(IsFirstAttemptSuccess), 4)                       AS first_attempt_pct,
    ROUND(AVG(DeliveryCostGBP), 2)                             AS headline_cost_per_parcel,
    ROUND(AVG(CostToServeGBP), 2)                              AS cost_to_serve_per_parcel,
    ROUND(SUM(CostToServeGBP) / NULLIF(SUM(IsOnTime), 0), 2)   AS cost_per_on_time_delivery
FROM vw_parcel
GROUP BY ALL
ORDER BY cost_per_on_time_delivery;

-- @peak_overflow_effect
-- When depots run over in-house capacity, overflow goes to subcontractors and OTD falls.
SELECT
    CASE WHEN c.ParcelsAssigned::DOUBLE / c.InHouseCapacity <= 0.9  THEN '1. <=90%'
         WHEN c.ParcelsAssigned::DOUBLE / c.InHouseCapacity <= 1.0  THEN '2. 90-100%'
         WHEN c.ParcelsAssigned::DOUBLE / c.InHouseCapacity <= 1.25 THEN '3. 100-125%'
         ELSE '4. >125%' END                                   AS demand_vs_fleet_capacity,
    COUNT(DISTINCT (p.CollectionDateKey, p.DepotKey))          AS depot_days,
    COUNT(*)                                                   AS parcels,
    ROUND(AVG(p.IsOnTime), 4)                                  AS on_time_pct,
    ROUND(AVG(CASE WHEN p.CarrierType = 'Subcontract' THEN 1.0 ELSE 0 END), 4) AS subcontract_share
FROM vw_parcel p
JOIN fact_depot_capacity c ON c.DateKey = p.CollectionDateKey AND c.DepotKey = p.DepotKey
GROUP BY 1 ORDER BY 1;

-- @depot_otd_monthly_outliers
-- Depot-months more than 2.5 standard deviations below the depot's own OTD baseline.
WITH m AS (
    SELECT Depot, CollectionDateKey // 100 AS yyyymm, AVG(IsOnTime) AS otd, COUNT(*) AS parcels
    FROM vw_parcel GROUP BY ALL
), s AS (
    SELECT *, AVG(otd) OVER (PARTITION BY Depot) AS mu, STDDEV(otd) OVER (PARTITION BY Depot) AS sd FROM m
)
SELECT Depot, yyyymm, parcels, ROUND(otd, 4) AS otd, ROUND(mu, 4) AS baseline, ROUND((otd - mu) / sd, 2) AS z
FROM s WHERE (otd - mu) / sd < -2.5 ORDER BY z;

-- @failure_reasons_controllable
SELECT f.FailureCategory, f.FailureReason, f.IsControllable,
       COUNT(*) AS failed_first_attempts,
       ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) AS pct_of_failures,
       ROUND(SUM(p.ReworkCostGBP + p.SLACreditGBP), 0)    AS rework_and_credit_gbp
FROM fact_parcel p JOIN dim_failure_reason f USING (FailureReasonKey)
WHERE p.FailureReasonKey <> 0
GROUP BY ALL ORDER BY failed_first_attempts DESC;

-- @customers_revenue_at_risk
-- Mirrors the DAX rule [Is At Risk]: accounts with 300+ parcels in the last 90 days whose OTD is
-- more than 3 pts below the all-customer benchmark, or whose volume is down more than 10% on the
-- same 90 days last year (seasonality-safe). These are this week's account-manager calls.
WITH w AS (
    SELECT Customer, AccountTier, Sector,
        SUM(CASE WHEN CollectionDate >  DATE '2026-11-30' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS vol_l90,
        SUM(CASE WHEN CollectionDate <= DATE '2025-11-30'
                  AND CollectionDate >  DATE '2025-11-30' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS vol_l90_ly,
        AVG(CASE WHEN CollectionDate > DATE '2026-11-30' - INTERVAL 90 DAY THEN IsOnTime END) AS otd_l90,
        SUM(CASE WHEN CollectionDate > DATE '2026-11-30' - INTERVAL 365 DAY THEN RevenueGBP ELSE 0 END) AS revenue_l12m
    FROM vw_parcel GROUP BY ALL
), bench AS (
    SELECT AVG(IsOnTime) AS otd_bench FROM vw_parcel WHERE CollectionDate > DATE '2026-11-30' - INTERVAL 90 DAY
)
SELECT Customer, AccountTier, Sector, vol_l90, vol_l90_ly,
       ROUND(vol_l90::DOUBLE / vol_l90_ly - 1, 3) AS volume_yoy,
       ROUND(otd_l90, 4) AS otd_l90, ROUND(otd_bench, 4) AS otd_benchmark, ROUND(revenue_l12m, 0) AS revenue_l12m
FROM w CROSS JOIN bench
WHERE vol_l90 >= 300 AND vol_l90_ly > 0
  AND (otd_l90 < otd_bench - 0.03 OR vol_l90::DOUBLE / vol_l90_ly < 0.90)
ORDER BY revenue_l12m DESC;

-- @service_margin
SELECT Service, COUNT(*) AS parcels, ROUND(SUM(RevenueGBP), 0) AS revenue,
       ROUND(1 - SUM(CostToServeGBP) / SUM(RevenueGBP), 4) AS contribution_margin_pct,
       ROUND(SUM(SLACreditGBP), 0) AS sla_credits
FROM vw_parcel GROUP BY ALL ORDER BY revenue DESC;
