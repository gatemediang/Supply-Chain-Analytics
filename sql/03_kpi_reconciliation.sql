-- ============================================================================================
-- KPI reconciliation: the numbers the Power BI measures must reproduce (unfiltered, all time,
-- and Year 2 only). Paste the DAX query in docs/dax_reconciliation.dax into DAX query view and
-- compare. Any difference is a defect in the model, not "rounding".
-- ============================================================================================
SELECT
    NetworkYear,
    COUNT(*)                                                     AS parcels,
    ROUND(AVG(IsOnTime), 4)                                      AS on_time_pct,
    ROUND(AVG(IsFirstAttemptSuccess), 4)                         AS first_attempt_pct,
    ROUND(SUM(CASE WHEN OutcomeKey = 2 THEN 1 ELSE 0 END) * 10000.0 / COUNT(*), 2) AS damaged_per_10k,
    ROUND(SUM(RevenueGBP), 0)                                    AS revenue_gbp,
    ROUND(SUM(CostToServeGBP), 0)                                AS cost_to_serve_gbp,
    ROUND(1 - SUM(CostToServeGBP) / SUM(RevenueGBP), 4)          AS contribution_margin_pct,
    ROUND(AVG(CASE WHEN CarrierType = 'Subcontract' THEN 1.0 ELSE 0 END), 4) AS subcontract_share
FROM vw_parcel
GROUP BY ROLLUP (NetworkYear)
ORDER BY NetworkYear NULLS LAST;
