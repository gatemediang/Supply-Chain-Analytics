# Supply Chain Analytics: Parcel Network Operations Intelligence

![Landing page of the Power BI report: Year 2 KPIs and navigation to six analysis pages](docs/images/home.png)

This project analyses a UK premium parcel delivery network end to end, from raw parcel data to a published Power BI report. It models Meridian Premium Parcels, a fictional carrier with 30 depots, an in-house van fleet, and subcontract carriers that take the overflow. The data is synthetic, designed to behave like a real network, with Monday and peak-season surges, depot capacity limits, timed and secure services, and 48-hour delivery to Northern Ireland and the Highlands. Two years of history cover 1.6 million parcels.

The pipeline has three stages. SQL in DuckDB builds the analytical layer, runs twelve data-quality checks that stop the build if any fail, and reconciles every headline KPI. Python produces an eight-week regional volume forecast, which scored 2.4% MAPE when backtested. Python scripts then write the Power BI semantic model as TMDL and the report as PBIR, so the model and report live in version control and rebuild from code. Every report file is validated against Microsoft's published schemas.

The semantic model holds 97 documented measures, a time-intelligence calculation group, dynamic row-level security by region, and a make-vs-buy engine. The engine answers a real fleet question: should the network lease more vans or contract a subcontractor for extra volume? It prices both options by region, daily volume and contract length, and adjusts each carrier's cost for its measured first-attempt delivery rate.

The report opens on a landing page that links to six pages: network performance, depots and capacity, customers and services, carrier quality, fleet sourcing and peak forecast.

On-time delivery falls from about 94.5% to 90.2% when demand passes 125% of a depot's fleet capacity. Subcontractors look 11 to 16% cheaper per parcel, but once failed deliveries, claims and SLA credits are counted, most of that gap disappears. Seven accounts hold £691k of revenue at risk, and two business services run at a loss.

The project began as a manufacturing make-vs-buy case study. Rebuilding it fixed four defects in the original, including a supplier-name mismatch that silently broke one supplier's cost calculation.

Tools: Python (pandas, NumPy), SQL (DuckDB), Power BI (DAX, TMDL, PBIR).

Author: Surajudeen Tunji (Teejay) Ologun, Preston.

## What the report answers

| Page | Question |
|---|---|
| Home | Landing page: Year 2 headline KPIs and navigation tiles |
| Network Performance | Is the network hitting 95% on-time delivery? What causes the misses? |
| Depots & Capacity | Which depots run over fleet capacity, and where did service break down? |
| Customers & Services | Which accounts are at risk, and which services lose money? |
| Carrier Quality | Are subcontractors cheaper once failed deliveries are paid for? |
| Fleet Sourcing: Make vs Buy | Lease more vans or contract a carrier, by region, volume and horizon |
| Peak Forecast | What volume is coming in the next 8 weeks, and how much overflows? |

Every page has a navigation bar, and the landing page has a tile per page.

## Depots & Capacity page

![Depots and Capacity page: monthly OTD heatmap by depot, demand vs capacity scatter, depot league table and weekly demand vs in-house capacity](docs/images/depots.png)

The heatmap tints each depot-month against the 95% target, so Birmingham Central's March and April 2026 dip (89.4% and 89.3%) and the December peak stand out without a filter. The scatter shows the pattern behind most misses: the further a depot's demand runs past its own fleet capacity, the lower its on-time rate.

## Fleet Sourcing: Make vs Buy page

![Make vs Buy page: London, 120 extra parcels a day for half a year, recommendation to lease 2 vans, cost curve of MAKE against BUY across daily volumes](docs/images/make-vs-buy.png)

Pick a region, a daily volume, a horizon and a van type, and the page prices both options. For 120 extra parcels a day in London over 26 weeks, leasing 2 vans costs £83k against £91k for the best subcontract quote once its failed-delivery cost is included, a saving of £7.5k. Switch the horizon to a four-week peak and the answer flips to BUY, because van onboarding never pays back. The cost curve shows why: MAKE rises in steps as each extra van is added, BUY rises smoothly by the drop, and the two lines cross several times.

## Findings

These come from the data. The synthetic data has known operational events built in, so the point is that the model and report surface them without being told where to look.

1. Capacity drives service. On depot-days where demand stays inside the in-house fleet, OTD is 94.3 to 94.6%. Above 125% of fleet capacity it falls to 90.2%, with 36% of parcels going to subcontractors. The network misses its 95% target mainly on Mondays and in peak, not on average days.
2. Subcontractors look cheaper but aren't. Their headline cost per parcel is £5.13 to £5.43 against £6.09 in-house. Count the cost of failed attempts, claims and SLA credits and divide by on-time deliveries, and the gap almost disappears: Northgate £6.52, UrbanDrop £6.85, in-house £6.93, Swiftline £7.01. UrbanDrop's OTD is 8 points below the in-house fleet.
3. 40% of failed first attempts are within the network's control: van capacity (16%), bad address capture (16%) and missorts (7%). Over the two years they cost about £109k in rework and credits.
4. Birmingham Central's OTD fell from about 94% to 89% in March and April 2026, its two worst months on record and more than 2.5 standard deviations below its own baseline. Missorts went from about 0.4% of parcels to 5 to 6%, consistent with a sortation system change.
5. Seven accounts carry £691k of annual revenue at risk. Marlow Health (Key Account, healthcare) is down 31% on the same 90 days last year while its service is fine, so it is moving volume elsewhere. Willow Outfitters and Yarrow Tech have OTD near 88%, driven by poor address data at source.
6. Business Consolidated Drop and Store to Store make negative contribution (about -4% and -8%) at current fleet cost. Timed and secure services earn 31 to 42%.
7. Sourcing depends on how long the volume lasts. In London, 120 extra parcels a day for six months is £7.5k cheaper with leased vans. The same volume for a four-week peak is cheaper with a subcontractor, because van onboarding never pays back. Highlands and Northern Ireland always favour MAKE: subcontract rates there carry a 22 to 32% remoteness premium.
8. The 8-week forecast has a backtest error (MAPE) of 2.4% at network level and 3.3% by region and week.

## Architecture

```
data/                     synthetic star schema (1.6M parcels, 24 monthly extract files)
python/forecast.py        8-week regional forecast + backtest
sql/01..04 (DuckDB)       star schema, data-quality gate, KPI reconciliation, insight queries
python/run_sql.py         runs the SQL, fails if any data-quality check fails
python/scenario_check.py  Python replica of the DAX make-vs-buy engine, for reconciliation
python/build_model.py     writes the semantic model as TMDL
python/build_report.py    writes the report as PBIR (7 pages, 160 visuals)
python/validate_report.py validates every report file against Microsoft's JSON schemas
pbip/                     Power BI Project: open ParcelNetwork.pbip in Power BI Desktop
```

The model and report are generated from code, so every measure, description and visual is in version control and can be rebuilt.

DuckDB was chosen so anyone can clone the repo and run the SQL with `pip install duckdb`, with no database server to set up. The SQL is standard apart from a few conveniences (`GROUP BY ALL`, `read_csv_auto`, `INTERVAL` arithmetic) and ports to SQL Server or Azure SQL with small syntax changes.

## Semantic model

Star schema. The two facts are Parcels (grain: parcel) and Depot Capacity (grain: depot per day). Dimensions are Date, Region, Depot, Customer, Service, Carrier, Failure Reason and Outcome. Supporting tables are Carrier Rate Cards, Fleet Cost Estimates and Volume Forecast. All relationships are single-direction many-to-one.

- 97 explicit measures in one KPI table, in numbered display folders (Volume, Service Quality, Financial, Capacity, Carrier, Customer Risk, Forecast, Sourcing Scenario, Targets). Each measure has a description, and implicit measures are switched off.
- Year-on-year measures return blank when the selection spans more than a year, so a cleared slicer never shows a misleading growth figure.
- A Time Intelligence calculation group (Current, Prior Year, YoY Change, YoY %). It works with any measure and keeps percentage formatting through a dynamic format string.
- Dynamic row-level security: the Regional Operations role filters Region using USERPRINCIPALNAME() against a mapping table. A row with Region = ALL sees everything.
- A marked date table with a Mon-Sat operating calendar, UK bank holidays, network year (Dec-Nov, so each year contains one peak) and UK financial year.
- One DataFolder parameter for the source path. Parcels are combined from a folder of monthly files, the way a WMS or TMS extract would land.
- Targets and cost assumptions are measures, not numbers buried in formulas.

## From the original case study

This started as DataCamp's "Supply Chain Analytics in Power BI" make-vs-buy case: 160 supplier quotes for 9 manufactured parts. I kept its decision logic and rebuilt it for a parcel network: in-house vans replace machines, subcontract carriers replace suppliers, and first-attempt delivery rate replaces yield. Reviewing the original solution turned up these defects, all fixed here:

| Original defect | Effect | Fix |
|---|---|---|
| Yield table spelled a supplier "Expelio"; quotes spelled it "Expellio" | That supplier's yield was blank, so its Buy cost divided by blank | Keys instead of names; a data-quality check for orphan carriers |
| Cost-curve measure ignored yield while the KPI card used it | Curve and card disagreed | One Scenario Volume measure serves both |
| Machine_Fixed_Overhead_Rate never used | Make cost understated | Depot overhead rate applied to van-day cost |
| Mfg_Resources sheet contradicted the estimates (£200k vs £1M) and was never loaded | Unclear source of truth | One fleet cost table |
| Yield hard-coded per supplier | No link to real performance | Measured first-attempt rate per carrier, last 12 months |
| 1:1 bi-directional relationship, auto date table, data from a public URL | Ambiguous filtering, slower model, fragile refresh | Single-direction star, marked date table, local folder parameter |

## Checking the numbers

`python python/run_sql.py` runs 12 data-quality checks (all must pass), then the KPI reconciliation and insight queries. `docs/dax_reconciliation.dax` holds the DAX to run in Power BI's DAX query view, with the expected values written next to each query. If the SQL and DAX disagree, that's a model defect.

## Run it

1. Python 3.11+: `pip install pandas numpy duckdb jsonschema referencing`
2. From the repo root: `python python/forecast.py`, then `python python/run_sql.py`. The data files are already in `data/`.
3. Open `pbip/ParcelNetwork.pbip` in Power BI Desktop (enable Power BI Project and TMDL preview features in older versions).
4. The DataFolder parameter defaults to `C:\supply-chain-analytics\data\`. Clone to that path, or change it in Transform data > Edit parameters to wherever your `data` folder is (ending in a backslash). Then click Refresh: a project file holds the model but not the data.

## Publishing to the Power BI service

1. Desktop: Home > Publish, pick a workspace on your Power BI or Fabric trial.
2. In the service, open the semantic model > Security and add users to Regional Operations. Replace the example.com emails in `data/security_region_access.csv` with real sign-ins first and refresh. Workspace Admins, Members and Contributors bypass RLS, so test with Desktop's View as or a Viewer account.
3. Share the secured report with named users or put it in an app.
4. Power BI blocks Publish to web for models with RLS, so a public link needs a second copy with the Regional Operations role removed. That is safe here because the data is synthetic and the company fictional. The secured copy keeps RLS, and the public link will be added to this README once it is published.
5. The data comes from local files, so the published model is a snapshot. Scheduled refresh would need an on-premises data gateway or a move to cloud storage.

## How this maps to a Data Analyst role in parcel operations

- Large datasets: 1.6M parcel rows, SQL data-quality gates, reconciliation between SQL and DAX.
- Python, SQL, Power BI: forecasting, pipeline automation and model build in Python; analysis in SQL; semantic model and report in Power BI.
- Business insight: cost per on-time delivery, cost of poor quality, controllable failures, revenue at risk, and a costed sourcing recommendation.
- BAU and project work: the scorecard pages are BAU reporting; the sourcing model and forecast are project analytics.
- Automation: the build, from data-quality checks to model to report, runs from scripts and is checked against Microsoft's schemas.
