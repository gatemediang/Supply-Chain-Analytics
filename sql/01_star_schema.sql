-- ============================================================================================
-- Meridian Premium Parcels (fictional) - analytical star schema
-- Engine: DuckDB (portable; the same DDL runs on Azure SQL / SQL Server with minor type changes)
-- Run from the repo root:  python python/run_sql.py
-- ============================================================================================

CREATE OR REPLACE TABLE dim_date AS
SELECT * FROM read_csv_auto('data/dim_date.csv', header = true);

CREATE OR REPLACE TABLE dim_region          AS SELECT * FROM read_csv_auto('data/dim_region.csv');
CREATE OR REPLACE TABLE dim_depot           AS SELECT * FROM read_csv_auto('data/dim_depot.csv');
CREATE OR REPLACE TABLE dim_service         AS SELECT * FROM read_csv_auto('data/dim_service.csv');
CREATE OR REPLACE TABLE dim_customer        AS SELECT * FROM read_csv_auto('data/dim_customer.csv');
CREATE OR REPLACE TABLE dim_carrier         AS SELECT * FROM read_csv_auto('data/dim_carrier.csv');
CREATE OR REPLACE TABLE dim_failure_reason  AS SELECT * FROM read_csv_auto('data/dim_failure_reason.csv');
CREATE OR REPLACE TABLE dim_outcome         AS SELECT * FROM read_csv_auto('data/dim_outcome.csv');
CREATE OR REPLACE TABLE fact_parcel         AS SELECT * FROM read_csv_auto('data/parcels/*.csv');
CREATE OR REPLACE TABLE fact_depot_capacity AS SELECT * FROM read_csv_auto('data/fact_depot_capacity.csv');
CREATE OR REPLACE TABLE carrier_rate_cards  AS SELECT * FROM read_csv_auto('data/carrier_rate_cards.csv');
CREATE OR REPLACE TABLE fleet_cost_estimates AS SELECT * FROM read_csv_auto('data/fleet_cost_estimates.csv');

-- Conformed parcel view used by the reconciliation and insight queries.
-- Total cost to serve = line-haul/hub + last-mile drop + rework + claims + SLA credits.
CREATE OR REPLACE VIEW vw_parcel AS
SELECT
    p.*,
    d.Date            AS CollectionDate,
    d.NetworkYear,
    d.IsPeakSeason,
    dp.Depot, dp.Region, dp.Nation,
    c.Carrier, c.CarrierType,
    s.Service, s.ServiceFamily,
    cu.Customer, cu.Sector, cu.AccountTier,
    p.DeliveryCostGBP + p.ReworkCostGBP + p.ClaimCostGBP + p.SLACreditGBP AS CostToServeGBP
FROM fact_parcel p
JOIN dim_date     d  ON d.DateKey      = p.CollectionDateKey
JOIN dim_depot    dp ON dp.DepotKey    = p.DepotKey
JOIN dim_carrier  c  ON c.CarrierKey   = p.CarrierKey
JOIN dim_service  s  ON s.ServiceKey   = p.ServiceKey
JOIN dim_customer cu ON cu.CustomerKey = p.CustomerKey;
