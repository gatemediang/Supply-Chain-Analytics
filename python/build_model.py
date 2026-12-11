"""
Writes the semantic model as TMDL (Power BI Project format).

Keeping the model in a generator script means column lists, types and descriptions live in one
place and the TMDL is reproducible. Output: pbip/ParcelNetwork.SemanticModel/definition/
Run from the repo root:  python python/build_model.py
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from textwrap import dedent, indent

ROOT = Path(__file__).resolve().parents[1]
SM = ROOT / "pbip" / "ParcelNetwork.SemanticModel"
DEF = SM / "definition"

T = "\t"

# ----------------------------------------------------------------------------------------------
# Table specs: (column name, source column, M type, TMDL dataType, options)
# options: hidden, fmt, sort, desc, cat (dataCategory), summ (summarizeBy, default none), key
# ----------------------------------------------------------------------------------------------
M_TYPES = {"int64": "Int64.Type", "double": "type number", "decimal": "Currency.Type", "string": "type text",
           "dateTime": "type date", "boolean": "type logical"}


def col(name, src, dtype, **o):
    return dict(name=name, src=src, dtype=dtype, **o)


TABLES = {
    "Date": dict(file="dim_date.csv", desc="Calendar. Mon-Sat operating days, UK bank holidays closed. "
                 "Runs 9 weeks past the last parcel so the forecast has dates to land on.", cols=[
        col("Date", "Date", "dateTime", fmt="dd mmm yyyy", key=True),
        col("DateKey", "DateKey", "int64", hidden=True),
        col("Year", "Year", "int64", fmt="0"),
        col("Quarter", "Quarter", "string"),
        col("Month Number", "MonthNumber", "int64", hidden=True, fmt="0"),
        col("Month", "Month", "string", sort="Month Number"),
        col("Month Year Sort", "MonthYearSort", "int64", hidden=True, fmt="0"),
        col("Month Year", "MonthYear", "string", sort="Month Year Sort"),
        col("Month Start", "MonthStart", "dateTime", fmt="mmm yyyy"),
        col("ISO Week", "ISOWeek", "int64", fmt="0"),
        col("Week Start", "WeekStart", "dateTime", fmt="dd mmm yy",
            desc="Monday of the ISO week. Use for weekly trends."),
        col("Day of Week Number", "DayOfWeekNumber", "int64", hidden=True, fmt="0"),
        col("Day of Week", "DayOfWeek", "string", sort="Day of Week Number"),
        col("Financial Year", "FinancialYear", "string", desc="UK financial year, April to March."),
        col("Financial Year Start", "FinancialYearStart", "int64", hidden=True, fmt="0"),
        col("Is Operating Day", "IsOperatingDay", "boolean"),
        col("Is Bank Holiday", "IsBankHoliday", "boolean"),
        col("Is Peak Season", "IsPeakSeason", "boolean", desc="15 Nov to 22 Dec: Black Friday to Christmas."),
        col("Network Year", "NetworkYear", "string",
            desc="Rolling network year, Dec to Nov, so each year contains one full peak."),
    ]),
    "Region": dict(file="dim_region.csv", desc="Operating regions. Row-level security is applied here.", cols=[
        col("RegionKey", "RegionKey", "int64", hidden=True),
        col("Region", "Region", "string"),
        col("Nation", "Nation", "string"),
        col("Subcontractors Available", "SubcontractorsAvailable", "string"),
    ]),
    "Depot": dict(file="dim_depot.csv", desc="Delivery depots. Base fleet size is the van count at the start of "
                  "the period; the daily fleet actually deployed is in Depot Capacity.", cols=[
        col("DepotKey", "DepotKey", "int64", hidden=True),
        col("RegionKey", "RegionKey", "int64", hidden=True),
        col("Depot Code", "DepotCode", "string"),
        col("Depot", "Depot", "string"),
        col("Postcode Area", "PostcodeArea", "string"),
        col("Latitude", "Latitude", "double", cat="Latitude", summ="none"),
        col("Longitude", "Longitude", "double", cat="Longitude", summ="none"),
        col("Base In-House Vans", "InHouseVans", "int64", fmt="0"),
        col("Base Daily Capacity", "InHouseDailyCapacity", "int64", fmt="#,0",
            desc="Base vans x 55 stops per van-day."),
        col("Is Remote Service Area", "IsRemoteService", "int64", hidden=True, fmt="0"),
        col("Depot Manager", "DepotManager", "string"),
        col("Nation", "Nation", "string", hidden=True),
        col("Region (Depot)", "Region", "string", hidden=True),
    ]),
    "Service": dict(file="dim_service.csv", desc="Delivery products sold to business customers.", cols=[
        col("ServiceKey", "ServiceKey", "int64", hidden=True),
        col("Service", "Service", "string"),
        col("Service Family", "ServiceFamily", "string"),
        col("List Price", "BasePriceGBP", "decimal", fmt="£#,0.00"),
        col("Timed Window", "TimedWindow", "string"),
        col("Is Secure", "IsSecure", "int64", hidden=True, fmt="0"),
        col("SLA Days", "SLADays", "int64", fmt="0"),
        col("Is Timed", "IsTimed", "boolean"),
        col("Timed Surcharge", "TimedSurchargeGBP", "decimal", fmt="£#,0.00",
            desc="Refunded as an SLA credit when a timed window is missed."),
    ]),
    "Customer": dict(file="dim_customer.csv", desc="Business customer accounts.", cols=[
        col("CustomerKey", "CustomerKey", "int64", hidden=True),
        col("Customer Account", "CustomerAccount", "string"),
        col("Customer", "Customer", "string"),
        col("Sector", "Sector", "string"),
        col("Account Tier", "AccountTier", "string"),
        col("Contract Discount", "ContractDiscountPct", "double", fmt="0%"),
        col("Account Manager", "AccountManager", "string"),
        col("Onboarded Date", "OnboardedDate", "dateTime", fmt="dd mmm yyyy"),
    ]),
    "Carrier": dict(file="dim_carrier.csv", desc="Who made the final-mile delivery: in-house fleet or a subcontractor.",
                    cols=[
        col("CarrierKey", "CarrierKey", "int64", hidden=True),
        col("Carrier", "Carrier", "string"),
        col("Carrier Type", "CarrierType", "string"),
    ]),
    "Failure Reason": dict(file="dim_failure_reason.csv", desc="Reason the first delivery attempt failed.", cols=[
        col("FailureReasonKey", "FailureReasonKey", "int64", hidden=True),
        col("Failure Reason", "FailureReason", "string"),
        col("Failure Category", "FailureCategory", "string"),
        col("Is Controllable", "IsControllable", "int64", hidden=True, fmt="0",
            desc="1 = the network caused it (missort, capacity, bad address capture)."),
    ]),
    "Outcome": dict(file="dim_outcome.csv", desc="Final parcel outcome.", cols=[
        col("OutcomeKey", "OutcomeKey", "int64", hidden=True),
        col("Outcome", "Outcome", "string"),
    ]),
    "Parcels": dict(folder="parcels", desc="One row per parcel collected (grain: parcel), combined from monthly extract files. "
                    "Flags are pre-computed in the pipeline so the measures stay simple sums.", cols=[
        col("ParcelID", "ParcelID", "int64", hidden=True),
        col("CollectionDateKey", "CollectionDateKey", "int64", hidden=True),
        col("DueDateKey", "DueDateKey", "int64", hidden=True),
        col("DeliveredDateKey", "DeliveredDateKey", "int64", hidden=True),
        col("DepotKey", "DepotKey", "int64", hidden=True),
        col("CustomerKey", "CustomerKey", "int64", hidden=True),
        col("ServiceKey", "ServiceKey", "int64", hidden=True),
        col("CarrierKey", "CarrierKey", "int64", hidden=True),
        col("OutcomeKey", "OutcomeKey", "int64", hidden=True),
        col("FailureReasonKey", "FailureReasonKey", "int64", hidden=True),
        col("Attempts", "Attempts", "int64", hidden=True),
        col("Is First Attempt Success", "IsFirstAttemptSuccess", "int64", hidden=True),
        col("Is On Time", "IsOnTime", "int64", hidden=True),
        col("Is Timed Window Met", "IsTimedWindowMet", "int64", hidden=True,
            desc="1 met, 0 missed, -1 not a timed service."),
        col("Weight Kg", "WeightKg", "double", hidden=True),
        col("Declared Value", "DeclaredValueGBP", "double", hidden=True),
        col("Revenue", "RevenueGBP", "decimal", hidden=True),
        col("Delivery Cost", "DeliveryCostGBP", "decimal", hidden=True),
        col("Rework Cost", "ReworkCostGBP", "decimal", hidden=True),
        col("Claim Cost", "ClaimCostGBP", "decimal", hidden=True),
        col("SLA Credit", "SLACreditGBP", "decimal", hidden=True),
    ]),
    "Depot Capacity": dict(file="fact_depot_capacity.csv", desc="One row per depot per operating day: demand, "
                           "in-house fleet capacity and overflow sent to subcontractors.", cols=[
        col("DateKey", "DateKey", "int64", hidden=True),
        col("DepotKey", "DepotKey", "int64", hidden=True),
        col("Parcels Assigned", "ParcelsAssigned", "int64", hidden=True),
        col("In-House Vans", "InHouseVans", "int64", hidden=True),
        col("In-House Capacity", "InHouseCapacity", "int64", hidden=True),
        col("In-House Parcels", "InHouseParcels", "int64", hidden=True),
        col("Subcontract Parcels", "SubcontractParcels", "int64", hidden=True),
        col("In-House Fixed Cost", "InHouseFixedCostGBP", "decimal", hidden=True),
    ]),
    "Carrier Rate Cards": dict(file="carrier_rate_cards.csv", desc="Subcontractor quotes by region and committed "
                               "daily volume tier. The BUY side of the sourcing decision (was the Quotes table).",
                               cols=[
        col("Quote ID", "QuoteID", "string"),
        col("CarrierKey", "CarrierKey", "int64", hidden=True),
        col("RegionKey", "RegionKey", "int64", hidden=True),
        col("Min Daily Volume", "MinDailyVolume", "int64", fmt="#,0",
            desc="Committed parcels per day needed to qualify for this rate."),
        col("Rate per Drop", "RatePerDropGBP", "decimal", fmt="£#,0.000"),
        col("Onboarding Fee", "OnboardingFeeGBP", "decimal", fmt="£#,0",
            desc="One-off cost to set the carrier up (was Non_recurring_expenses)."),
        col("Valid From", "ValidFrom", "dateTime", fmt="dd mmm yyyy"),
        col("Valid To", "ValidTo", "dateTime", fmt="dd mmm yyyy"),
    ]),
    "Fleet Cost Estimates": dict(file="fleet_cost_estimates.csv", desc="In-house van economics. The MAKE side of the "
                                 "sourcing decision (was Internal_Mfg_Resource_Estimates). Use as a single-select slicer.",
                                 cols=[
        col("VanTypeKey", "VanTypeKey", "int64", hidden=True),
        col("Van Type", "VanType", "string"),
        col("Drops per Van Day", "DropsPerVanDay", "int64", fmt="0"),
        col("Variable Cost per Drop", "VariableCostPerDropGBP", "decimal", fmt="£#,0.00"),
        col("Van Day Cost", "VanDayCostGBP", "decimal", fmt="£#,0", desc="Driver plus van lease per operating day."),
        col("Onboarding Cost per Van", "OnboardingCostPerVanGBP", "decimal", fmt="£#,0",
            desc="Recruitment, training, livery and telematics per extra van."),
        col("Depot Overhead Rate", "DepotOverheadRate", "double", fmt="0%"),
        col("Is Zero Emission", "IsZeroEmission", "double", hidden=True),
    ]),
    "Volume Forecast": dict(file="fact_forecast.csv", desc="Weekly parcels by region from python/forecast.py: "
                            "Actual, 8-week Backtest and 8-week Forecast with an 80% interval.", cols=[
        col("WeekStartKey", "WeekStartKey", "int64", hidden=True),
        col("RegionKey", "RegionKey", "int64", hidden=True),
        col("Scenario", "Scenario", "string"),
        col("Weekly Parcels", "Parcels", "double", hidden=True),
        col("Lower 80", "Lower80", "double", hidden=True),
        col("Upper 80", "Upper80", "double", hidden=True),
    ]),
    "Security Region Access": dict(file="security_region_access.csv", hidden=True,
                                   desc="User-to-region mapping for dynamic row-level security. Region = ALL sees "
                                   "every region.", cols=[
        col("User Email", "UserEmail", "string"),
        col("Region", "Region", "string"),
    ]),
}

RELATIONSHIPS = [
    ("Parcels", "CollectionDateKey", "Date", "DateKey"),
    ("Parcels", "DepotKey", "Depot", "DepotKey"),
    ("Parcels", "CustomerKey", "Customer", "CustomerKey"),
    ("Parcels", "ServiceKey", "Service", "ServiceKey"),
    ("Parcels", "CarrierKey", "Carrier", "CarrierKey"),
    ("Parcels", "FailureReasonKey", "Failure Reason", "FailureReasonKey"),
    ("Parcels", "OutcomeKey", "Outcome", "OutcomeKey"),
    ("Depot", "RegionKey", "Region", "RegionKey"),
    ("Depot Capacity", "DateKey", "Date", "DateKey"),
    ("Depot Capacity", "DepotKey", "Depot", "DepotKey"),
    ("Carrier Rate Cards", "CarrierKey", "Carrier", "CarrierKey"),
    ("Carrier Rate Cards", "RegionKey", "Region", "RegionKey"),
    ("Volume Forecast", "WeekStartKey", "Date", "DateKey"),
    ("Volume Forecast", "RegionKey", "Region", "RegionKey"),
]

# ----------------------------------------------------------------------------------------------
# Measures: (folder, name, expression, format, description)
# ----------------------------------------------------------------------------------------------
PCT = "0.0%"
GBP = "£#,0"
GBP2 = "£#,0.00"
INT = "#,0"

MEASURES = [
    # ---------------- Volume
    ("1. Volume", "Parcels", "COUNTROWS ( Parcels )", INT, "Parcels collected."),
    ("1. Volume", "Operating Days", "DISTINCTCOUNT ( 'Depot Capacity'[DateKey] )", INT,
     "Operating days with activity in the current filter context."),
    ("1. Volume", "Avg Daily Parcels", "DIVIDE ( [Parcels], [Operating Days] )", INT, "Parcels per operating day."),
    ("1. Volume", "Parcels PY", "CALCULATE ( [Parcels], SAMEPERIODLASTYEAR ( 'Date'[Date] ) )", INT,
     "Parcels in the same period last year."),
    ("1. Volume", "Parcels YoY %", dedent("""\
        -- Blank when the selection spans more than a year: comparing two years with one is meaningless.
        VAR _py = [Parcels PY]
        VAR _span = DATEDIFF ( MIN ( 'Date'[Date] ), MAX ( 'Date'[Date] ), DAY )
        RETURN
            IF ( NOT ISBLANK ( _py ) && _span <= 366, DIVIDE ( [Parcels] - _py, _py ) )"""), "+0.0%;-0.0%;0.0%",
     "Year-on-year change. Blank where there is no prior-year data (Year 1)."),
    ("1. Volume", "Active Customers", "DISTINCTCOUNT ( Parcels[CustomerKey] )", INT, "Customers that sent at least one parcel."),

    # ---------------- Service quality
    ("2. Service Quality", "On-Time Parcels", "SUM ( Parcels[Is On Time] )", INT,
     "Delivered on or before the SLA due date at the first time of asking, undamaged."),
    ("2. Service Quality", "Late Parcels", "[Parcels] - [On-Time Parcels]", INT, "Parcels that missed the SLA."),
    ("2. Service Quality", "On-Time Delivery %", "DIVIDE ( [On-Time Parcels], [Parcels] )", PCT,
     "OTD: on-time parcels / parcels collected. Headline service KPI."),
    ("2. Service Quality", "OTD vs Target (pts)", "[On-Time Delivery %] - [OTD Target %]", "+0.0%;-0.0%;0.0%",
     "Gap to the 95% OTD target, in percentage points."),
    ("2. Service Quality", "First-Attempt Delivery %", "DIVIDE ( SUM ( Parcels[Is First Attempt Success] ), [Parcels] )",
     PCT, "FADR: delivered at the first attempt. The 'yield' of a delivery network."),
    ("2. Service Quality", "Failed First Attempts",
     "CALCULATE ( [Parcels], KEEPFILTERS ( Parcels[FailureReasonKey] <> 0 ) )", INT,
     "Parcels that needed more than one attempt or were not delivered."),
    ("2. Service Quality", "Controllable Failure Share %", dedent("""\
        DIVIDE (
            CALCULATE ( [Failed First Attempts], KEEPFILTERS ( 'Failure Reason'[Is Controllable] = 1 ) ),
            [Failed First Attempts]
        )"""), PCT, "Share of failures the network caused (missorts, van capacity, bad address capture)."),
    ("2. Service Quality", "Timed Window Hit %", dedent("""\
        DIVIDE (
            CALCULATE ( [Parcels], KEEPFILTERS ( Parcels[Is Timed Window Met] = 1 ) ),
            CALCULATE ( [Parcels], KEEPFILTERS ( Parcels[Is Timed Window Met] >= 0 ) )
        )"""), PCT, "Timed services (Pre-10:30, Pre-12, Saturday) delivered inside the window."),
    ("2. Service Quality", "Damaged per 10k",
     "DIVIDE ( CALCULATE ( [Parcels], KEEPFILTERS ( Parcels[OutcomeKey] = 2 ) ), [Parcels] ) * 10000", "0.0",
     "Damaged parcels per 10,000 collected."),
    ("2. Service Quality", "Lost per 10k",
     "DIVIDE ( CALCULATE ( [Parcels], KEEPFILTERS ( Parcels[OutcomeKey] = 4 ) ), [Parcels] ) * 10000", "0.0",
     "Parcels lost in the network per 10,000 collected."),
    ("2. Service Quality", "Avg Attempts", "AVERAGE ( Parcels[Attempts] )", "0.00", "Delivery attempts per parcel."),
    ("2. Service Quality", "OTD PY", "CALCULATE ( [On-Time Delivery %], SAMEPERIODLASTYEAR ( 'Date'[Date] ) )", PCT,
     "On-time delivery in the same period last year."),
    ("2. Service Quality", "OTD Status Colour", dedent("""\
        VAR _otd = [On-Time Delivery %]
        RETURN
            SWITCH (
                TRUE (),
                ISBLANK ( _otd ), BLANK (),
                _otd >= [OTD Target %], "#1B7F5B",
                _otd >= [OTD Target %] - 0.02, "#C98A00",
                "#C2410C"
            )"""), None, "RAG colour for conditional formatting: green on target, amber within 2 pts, red below."),

    ("2. Service Quality", "OTD Heat Colour", dedent("""\
        VAR _otd = [On-Time Delivery %]
        RETURN
            SWITCH (
                TRUE (),
                ISBLANK ( _otd ), BLANK (),
                _otd >= [OTD Target %] - 0.01, "#CFEBDD",
                _otd >= [OTD Target %] - 0.03, "#FCEBC2",
                _otd >= [OTD Target %] - 0.05, "#F8D2BE",
                "#EFA48A"
            )"""), None, "Background tint for OTD heatmaps: within 1 pt of target green, 3 pts amber, 5 pts orange, worse red."),

    # ---------------- Financial
    ("3. Financial", "Revenue", "SUM ( Parcels[Revenue] )", GBP, "Net revenue after contract discounts."),
    ("3. Financial", "Delivery Cost", "SUM ( Parcels[Delivery Cost] )", GBP,
     "Final-mile drop cost plus trunking, hub and IT cost per parcel."),
    ("3. Financial", "Rework Cost", "SUM ( Parcels[Rework Cost] )", GBP, "Cost of extra delivery attempts."),
    ("3. Financial", "Claims Cost", "SUM ( Parcels[Claim Cost] )", GBP, "Damage and loss claims plus return handling."),
    ("3. Financial", "SLA Credits", "SUM ( Parcels[SLA Credit] )", GBP, "Timed surcharges refunded after a missed window."),
    ("3. Financial", "Cost of Poor Quality", "[Rework Cost] + [Claims Cost] + [SLA Credits]", GBP,
     "Money spent because something went wrong: rework, claims and credits."),
    ("3. Financial", "Cost to Serve", "[Delivery Cost] + [Cost of Poor Quality]", GBP, "Total cost of serving the parcels."),
    ("3. Financial", "Contribution", "[Revenue] - [Cost to Serve]", GBP, "Revenue less cost to serve."),
    ("3. Financial", "Contribution Margin %", "DIVIDE ( [Contribution], [Revenue] )", PCT, "Contribution / revenue."),
    ("3. Financial", "Delivery Cost per Parcel", "DIVIDE ( [Delivery Cost], [Parcels] )", GBP2,
     "Headline unit cost before failures: the number a rate card is compared on."),
    ("3. Financial", "Revenue per Parcel", "DIVIDE ( [Revenue], [Parcels] )", GBP2, "Average net revenue per parcel."),
    ("3. Financial", "Cost per Parcel", "DIVIDE ( [Cost to Serve], [Parcels] )", GBP2, "Cost to serve per parcel."),
    ("3. Financial", "Cost per On-Time Delivery", "DIVIDE ( [Cost to Serve], [On-Time Parcels] )", GBP2,
     "Quality-adjusted unit cost: what each successful, on-time delivery really costs."),
    ("3. Financial", "CoPQ % of Revenue", "DIVIDE ( [Cost of Poor Quality], [Revenue] )", PCT,
     "Cost of poor quality as a share of revenue."),
    ("3. Financial", "Revenue PY", "CALCULATE ( [Revenue], SAMEPERIODLASTYEAR ( 'Date'[Date] ) )", GBP,
     "Revenue in the same period last year."),
    ("3. Financial", "Revenue YoY %", dedent("""\
        -- Blank when the selection spans more than a year: comparing two years with one is meaningless.
        VAR _py = [Revenue PY]
        VAR _span = DATEDIFF ( MIN ( 'Date'[Date] ), MAX ( 'Date'[Date] ), DAY )
        RETURN
            IF ( NOT ISBLANK ( _py ) && _span <= 366, DIVIDE ( [Revenue] - _py, _py ) )"""), "+0.0%;-0.0%;0.0%",
     "Year-on-year revenue growth."),

    # ---------------- Capacity
    ("4. Capacity", "Demand (Parcels Assigned)", "SUM ( 'Depot Capacity'[Parcels Assigned] )", INT,
     "Parcels assigned to depots for delivery."),
    ("4. Capacity", "In-House Capacity", "SUM ( 'Depot Capacity'[In-House Capacity] )", INT,
     "In-house vans x stops per van-day."),
    ("4. Capacity", "Fleet Utilisation %",
     "DIVIDE ( SUM ( 'Depot Capacity'[In-House Parcels] ), [In-House Capacity] )", PCT,
     "Share of in-house van capacity used."),
    ("4. Capacity", "Demand vs Capacity %", "DIVIDE ( [Demand (Parcels Assigned)], [In-House Capacity] )", PCT,
     "Above 100% means overflow to subcontractors."),
    ("4. Capacity", "Subcontract Share %",
     "DIVIDE ( SUM ( 'Depot Capacity'[Subcontract Parcels] ), [Demand (Parcels Assigned)] )", PCT,
     "Share of parcels delivered by subcontractors."),
    ("4. Capacity", "Overflow Depot-Days",
     "COUNTROWS ( FILTER ( 'Depot Capacity', 'Depot Capacity'[Subcontract Parcels] > 0 ) )", INT,
     "Depot-days where demand exceeded the in-house fleet."),
    ("4. Capacity", "Overflow Day Share %", "DIVIDE ( [Overflow Depot-Days], COUNTROWS ( 'Depot Capacity' ) )", PCT,
     "Share of depot-days that needed subcontract capacity."),
    ("4. Capacity", "Avg Daily Overflow",
     "DIVIDE ( SUM ( 'Depot Capacity'[Subcontract Parcels] ), [Operating Days] )", INT,
     "Parcels per day sent to subcontractors."),
    ("4. Capacity", "Avg Daily Spare Capacity", dedent("""\
        DIVIDE (
            SUMX (
                'Depot Capacity',
                'Depot Capacity'[In-House Capacity] - 'Depot Capacity'[In-House Parcels]
            ),
            [Operating Days]
        )"""), INT, "Unused in-house stops per day, summed across the depots in context."),
    ("4. Capacity", "Avg In-House Vans",
     "DIVIDE ( SUM ( 'Depot Capacity'[In-House Vans] ), [Operating Days] )", "#,0.0",
     "Average in-house vans deployed per day."),
    ("4. Capacity", "Fleet Fixed Cost", "SUM ( 'Depot Capacity'[In-House Fixed Cost] )", GBP,
     "Driver and van cost of the in-house fleet."),

    # ---------------- Carrier comparison
    ("5. Carrier", "Subcontract Parcels",
     "CALCULATE ( [Parcels], KEEPFILTERS ( Carrier[Carrier Type] = \"Subcontract\" ) )", INT,
     "Parcels delivered by subcontract carriers."),
    ("5. Carrier", "In-House OTD %",
     "CALCULATE ( [On-Time Delivery %], KEEPFILTERS ( Carrier[Carrier Type] = \"In-House\" ) )", PCT,
     "On-time delivery for the in-house fleet."),
    ("5. Carrier", "Subcontract OTD %",
     "CALCULATE ( [On-Time Delivery %], KEEPFILTERS ( Carrier[Carrier Type] = \"Subcontract\" ) )", PCT,
     "On-time delivery for subcontract carriers."),
    ("5. Carrier", "Subcontract OTD Gap (pts)", "[Subcontract OTD %] - [In-House OTD %]", "+0.0%;-0.0%;0.0%",
     "How far subcontractors trail the in-house fleet."),

    # ---------------- Customer risk
    ("6. Customer Risk", "Last Data Date", dedent("""\
        VAR _k = CALCULATE ( MAX ( Parcels[CollectionDateKey] ), REMOVEFILTERS () )
        RETURN
            DATE ( INT ( _k / 10000 ), MOD ( INT ( _k / 100 ), 100 ), MOD ( _k, 100 ) )"""), "dd mmm yyyy",
     "Most recent collection date in the data."),
    ("6. Customer Risk", "Parcels L90D", dedent("""\
        CALCULATE (
            [Parcels],
            REMOVEFILTERS ( 'Date' ),
            DATESINPERIOD ( 'Date'[Date], [Last Data Date], -90, DAY )
        )"""), INT, "Parcels in the last 90 days of data. Ignores the date slicer."),
    ("6. Customer Risk", "Parcels L90D LY", dedent("""\
        CALCULATE (
            [Parcels],
            REMOVEFILTERS ( 'Date' ),
            DATESINPERIOD ( 'Date'[Date], EDATE ( [Last Data Date], -12 ), -90, DAY )
        )"""), INT, "Same 90 days one year earlier, so seasonality cancels out."),
    ("6. Customer Risk", "Volume Change L90D YoY %", dedent("""\
        VAR _ly = [Parcels L90D LY]
        RETURN
            IF ( _ly > 0, DIVIDE ( [Parcels L90D] - _ly, _ly ) )"""), "+0.0%;-0.0%;0.0%",
     "Last-90-day volume vs the same 90 days last year."),
    ("6. Customer Risk", "OTD L90D", dedent("""\
        CALCULATE (
            [On-Time Delivery %],
            REMOVEFILTERS ( 'Date' ),
            DATESINPERIOD ( 'Date'[Date], [Last Data Date], -90, DAY )
        )"""), PCT, "On-time delivery over the last 90 days of data."),
    ("6. Customer Risk", "Revenue L12M", dedent("""\
        CALCULATE (
            [Revenue],
            REMOVEFILTERS ( 'Date' ),
            DATESINPERIOD ( 'Date'[Date], [Last Data Date], -12, MONTH )
        )"""), GBP, "Revenue over the last 12 months of data."),
    ("6. Customer Risk", "Benchmark OTD L90D",
     "CALCULATE ( [OTD L90D], REMOVEFILTERS ( Customer ) )", PCT,
     "Last-90-day OTD of all customers in the current region filter: the benchmark an account is judged against."),
    ("6. Customer Risk", "Is At Risk", dedent("""\
        -- Flag accounts big enough to matter (300+ parcels in 90 days) whose service has fallen
        -- 3 pts below the benchmark, or whose volume is down more than 10% on the same 90 days last year.
        VAR _otd = [OTD L90D]
        VAR _chg = [Volume Change L90D YoY %]
        RETURN
            IF (
                [Parcels L90D] >= 300
                    && NOT ISBLANK ( [Parcels L90D LY] )
                    && ( _otd < [Benchmark OTD L90D] - 0.03 || _chg < -0.10 ),
                1,
                0
            )"""), "0",
     "1 when an account (300+ parcels in 90 days) runs 3 pts below benchmark OTD or is down more than 10% YoY."),
    ("6. Customer Risk", "At-Risk Reason", dedent("""\
        VAR _svc = [OTD L90D] < [Benchmark OTD L90D] - 0.03
        VAR _vol = [Volume Change L90D YoY %] < -0.10
        RETURN
            SWITCH (
                TRUE (),
                [Is At Risk] = 0, BLANK (),
                _svc && _vol, "Service and volume",
                _svc, "Service below benchmark",
                "Volume falling"
            )"""), None, "Why the account is flagged."),
    ("6. Customer Risk", "At-Risk Accounts",
     "SUMX ( VALUES ( Customer[CustomerKey] ), [Is At Risk] )", INT, "Accounts flagged at risk."),
    ("6. Customer Risk", "Revenue at Risk", dedent("""\
        SUMX (
            VALUES ( Customer[CustomerKey] ),
            IF ( [Is At Risk] = 1, [Revenue L12M] )
        )"""), GBP, "Last-12-month revenue of at-risk accounts."),
    ("6. Customer Risk", "Top 10 Customer Revenue Share", dedent("""\
        VAR _top =
            TOPN ( 10, VALUES ( Customer[CustomerKey] ), [Revenue], DESC )
        RETURN
            DIVIDE ( CALCULATE ( [Revenue], KEEPFILTERS ( _top ) ), [Revenue] )"""), PCT,
     "Revenue concentration in the 10 largest accounts."),

    # ---------------- Targets and assumptions
    ("9. Targets & Assumptions", "OTD Target %", "0.95", PCT, "Network on-time delivery target."),
    ("9. Targets & Assumptions", "FADR Target %", "0.96", PCT, "First-attempt delivery target."),
    ("9. Targets & Assumptions", "Margin Target %", "0.20", PCT, "Contribution margin target."),
    ("9. Targets & Assumptions", "Redelivery Cost per Attempt", "2.10", GBP2,
     "Cost of each failed attempt (re-route, contact centre). Used in the sourcing model."),

    # ---------------- Forecast
    ("7. Forecast", "Forecast Parcels",
     "CALCULATE ( SUM ( 'Volume Forecast'[Weekly Parcels] ), KEEPFILTERS ( 'Volume Forecast'[Scenario] = \"Forecast\" ) )",
     INT, "8-week forecast, seasonal naive x trailing 13-week YoY growth."),
    ("7. Forecast", "Forecast Lower 80",
     "CALCULATE ( SUM ( 'Volume Forecast'[Lower 80] ), KEEPFILTERS ( 'Volume Forecast'[Scenario] = \"Forecast\" ) )",
     INT, "Lower bound of the 80% interval (from backtest errors)."),
    ("7. Forecast", "Forecast Upper 80",
     "CALCULATE ( SUM ( 'Volume Forecast'[Upper 80] ), KEEPFILTERS ( 'Volume Forecast'[Scenario] = \"Forecast\" ) )",
     INT, "Upper bound of the 80% interval."),
    ("7. Forecast", "Actual Weekly Parcels",
     "CALCULATE ( SUM ( 'Volume Forecast'[Weekly Parcels] ), KEEPFILTERS ( 'Volume Forecast'[Scenario] = \"Actual\" ) )",
     INT, "Actual complete-week parcels."),
    ("7. Forecast", "Backtest Parcels",
     "CALCULATE ( SUM ( 'Volume Forecast'[Weekly Parcels] ), KEEPFILTERS ( 'Volume Forecast'[Scenario] = \"Backtest\" ) )",
     INT, "What the method would have forecast for the last 8 actual weeks."),
    ("7. Forecast", "Backtest MAPE", dedent("""\
        VAR _weeks =
            CALCULATETABLE (
                VALUES ( 'Volume Forecast'[WeekStartKey] ),
                'Volume Forecast'[Scenario] = "Backtest"
            )
        RETURN
            AVERAGEX (
                _weeks,
                VAR _a = [Actual Weekly Parcels]
                VAR _f = [Backtest Parcels]
                RETURN DIVIDE ( ABS ( _f - _a ), _a )
            )"""), PCT, "Mean absolute % error of the backtest, by week, at the current region filter."),
    ("7. Forecast", "Current Daily Capacity", dedent("""\
        VAR _last = [Last Data Date]
        RETURN
            CALCULATE (
                SUM ( 'Depot Capacity'[In-House Capacity] ),
                REMOVEFILTERS ( 'Date' ),
                'Date'[Date] = _last
            )"""), INT, "In-house stops per day on the last data date."),
    ("7. Forecast", "Forecast Peak Daily Parcels", dedent("""\
        VAR _weeks =
            CALCULATETABLE (
                VALUES ( 'Volume Forecast'[WeekStartKey] ),
                'Volume Forecast'[Scenario] = "Forecast",
                REMOVEFILTERS ( 'Date' )
            )
        RETURN
            MAXX ( _weeks, CALCULATE ( [Forecast Parcels], REMOVEFILTERS ( 'Date' ) ) ) / 5.4"""), INT,
     "Busiest forecast week / 5.4 weekday-equivalent days (Saturday runs at about 40% of a weekday)."),
    ("7. Forecast", "Forecast Peak Daily Overflow",
     "MAX ( 0, [Forecast Peak Daily Parcels] - [Current Daily Capacity] )", INT,
     "Parcels per day the current fleet cannot carry in the busiest forecast week: the volume to source."),

    # ---------------- Sourcing scenario (make vs buy)
    ("8. Sourcing Scenario", "Scenario Daily Parcels",
     "SELECTEDVALUE ( 'Additional Daily Parcels'[Additional Daily Parcels], 120 )", INT,
     "What-if: extra parcels per day to source."),
    ("8. Sourcing Scenario", "Scenario Horizon Days", "SELECTEDVALUE ( 'Contract Horizon'[Operating Days], 151 )", INT,
     "Operating days the extra capacity is needed for."),
    ("8. Sourcing Scenario", "Selected Van Type Key",
     "SELECTEDVALUE ( 'Fleet Cost Estimates'[VanTypeKey], 1 )", "0",
     "Van type chosen in the slicer; defaults to the diesel van when none or several are selected."),
    ("8. Sourcing Scenario", "Van Drops per Day", dedent("""\
        VAR _k = [Selected Van Type Key]
        RETURN
            CALCULATE (
                MAX ( 'Fleet Cost Estimates'[Drops per Van Day] ),
                REMOVEFILTERS ( 'Fleet Cost Estimates' ),
                'Fleet Cost Estimates'[VanTypeKey] = _k
            )"""), "0", "Stops per van-day for the selected van type."),
    ("8. Sourcing Scenario", "Van Day Cost", dedent("""\
        VAR _k = [Selected Van Type Key]
        RETURN
            CALCULATE (
                MAX ( 'Fleet Cost Estimates'[Van Day Cost] ),
                REMOVEFILTERS ( 'Fleet Cost Estimates' ),
                'Fleet Cost Estimates'[VanTypeKey] = _k
            )"""), GBP, "Driver plus van cost per operating day for the selected van type."),
    ("8. Sourcing Scenario", "Van Onboarding Cost", dedent("""\
        VAR _k = [Selected Van Type Key]
        RETURN
            CALCULATE (
                MAX ( 'Fleet Cost Estimates'[Onboarding Cost per Van] ),
                REMOVEFILTERS ( 'Fleet Cost Estimates' ),
                'Fleet Cost Estimates'[VanTypeKey] = _k
            )"""), GBP, "One-off cost per extra van for the selected van type."),
    ("8. Sourcing Scenario", "Van Variable Cost per Drop", dedent("""\
        VAR _k = [Selected Van Type Key]
        RETURN
            CALCULATE (
                MAX ( 'Fleet Cost Estimates'[Variable Cost per Drop] ),
                REMOVEFILTERS ( 'Fleet Cost Estimates' ),
                'Fleet Cost Estimates'[VanTypeKey] = _k
            )"""), GBP2, "Fuel or energy per stop for the selected van type."),
    ("8. Sourcing Scenario", "Depot Overhead Rate", dedent("""\
        VAR _k = [Selected Van Type Key]
        RETURN
            CALCULATE (
                MAX ( 'Fleet Cost Estimates'[Depot Overhead Rate] ),
                REMOVEFILTERS ( 'Fleet Cost Estimates' ),
                'Fleet Cost Estimates'[VanTypeKey] = _k
            )"""), "0%", "Depot overhead uplift on van-day cost (the old Machine_Fixed_Overhead_Rate)."),
    ("8. Sourcing Scenario", "Scenario Volume", dedent("""\
        -- One measure serves the KPI cards and the cost curve. The original case study used two
        -- copies of the formula (one per table) that drifted apart: the curve ignored yield.
        IF (
            ISFILTERED ( 'Volume Curve'[Daily Parcels] ) && HASONEVALUE ( 'Volume Curve'[Daily Parcels] ),
            VALUES ( 'Volume Curve'[Daily Parcels] ),
            [Scenario Daily Parcels]
        )"""), INT, "Volume being evaluated: the curve point on the cost curve, the what-if value elsewhere."),
    ("8. Sourcing Scenario", "Baseline Spare Capacity", dedent("""\
        VAR _last = [Last Data Date]
        RETURN
            CALCULATE (
                [Avg Daily Spare Capacity],
                REMOVEFILTERS ( 'Date' ),
                DATESINPERIOD ( 'Date'[Date], _last, -91, DAY )
            )"""), INT, "Average spare in-house stops per day over the last 13 weeks, for the selected region."),
    ("8. Sourcing Scenario", "Baseline In-House FADR", dedent("""\
        VAR _last = [Last Data Date]
        RETURN
            CALCULATE (
                [First-Attempt Delivery %],
                REMOVEFILTERS ( 'Date' ),
                DATESINPERIOD ( 'Date'[Date], _last, -12, MONTH ),
                REMOVEFILTERS ( Carrier ),
                Carrier[Carrier Type] = "In-House"
            )"""), PCT, "In-house first-attempt rate, last 12 months, selected region."),
    ("8. Sourcing Scenario", "Extra Vans Required", dedent("""\
        VAR _vol = [Scenario Volume]
        VAR _spare = [Baseline Spare Capacity]
        VAR _drops = [Van Drops per Day]
        RETURN
            IF ( HASONEVALUE ( Region[Region] ), ROUNDUP ( DIVIDE ( MAX ( 0, _vol - _spare ), _drops ), 0 ) )"""),
     "0", "Vans to lease after using existing spare capacity."),
    ("8. Sourcing Scenario", "Make Full Cost", dedent("""\
        -- MAKE: use spare in-house capacity first, lease whole vans for the rest.
        -- Fixes vs the original: overhead rate is now applied; quality cost uses measured FADR.
        VAR _vol = [Scenario Volume]
        VAR _days = [Scenario Horizon Days]
        VAR _vans = [Extra Vans Required]
        VAR _vanDay = [Van Day Cost]
        VAR _onboard = [Van Onboarding Cost]
        VAR _var = [Van Variable Cost per Drop]
        VAR _ovh = [Depot Overhead Rate]
        VAR _fadr = [Baseline In-House FADR]
        VAR _fail = _vol * _days * ( 1 - _fadr ) * [Redelivery Cost per Attempt]
        RETURN
            IF (
                HASONEVALUE ( Region[Region] ),
                _vans * ( _vanDay * _days * ( 1 + _ovh ) + _onboard )
                    + _vol * _days * _var
                    + _fail
            )"""), GBP, "Total cost over the horizon to carry the scenario volume with in-house vans."),
    ("8. Sourcing Scenario", "Buy Full Cost", dedent("""\
        -- BUY: cheapest qualifying subcontract quote for the region, quality-adjusted by that
        -- carrier's measured first-attempt rate (the 'yield' of the original model).
        VAR _vol = [Scenario Volume]
        VAR _days = [Scenario Horizon Days]
        VAR _redeliver = [Redelivery Cost per Attempt]
        VAR _last = [Last Data Date]
        VAR _quotes =
            FILTER ( 'Carrier Rate Cards', 'Carrier Rate Cards'[Min Daily Volume] <= _vol )
        RETURN
            IF (
                HASONEVALUE ( Region[Region] ),
                MINX (
                    _quotes,
                    VAR _ck = 'Carrier Rate Cards'[CarrierKey]
                    VAR _fadr =
                        CALCULATE (
                            [First-Attempt Delivery %],
                            REMOVEFILTERS ( 'Date' ),
                            DATESINPERIOD ( 'Date'[Date], _last, -12, MONTH ),
                            REMOVEFILTERS ( Region ),
                            REMOVEFILTERS ( Carrier ),
                            Carrier[CarrierKey] = _ck
                        )
                    RETURN
                        'Carrier Rate Cards'[Onboarding Fee]
                            + _vol * _days * 'Carrier Rate Cards'[Rate per Drop]
                            + _vol * _days * ( 1 - _fadr ) * _redeliver
                )
            )"""), GBP, "Total cost over the horizon of the cheapest qualifying subcontract quote."),
    ("8. Sourcing Scenario", "Best Carrier Quote", dedent("""\
        VAR _vol = [Scenario Volume]
        VAR _days = [Scenario Horizon Days]
        VAR _best = [Buy Full Cost]
        VAR _redeliver = [Redelivery Cost per Attempt]
        VAR _last = [Last Data Date]
        VAR _scored =
            ADDCOLUMNS (
                FILTER ( 'Carrier Rate Cards', 'Carrier Rate Cards'[Min Daily Volume] <= _vol ),
                "@cost",
                    VAR _ck = 'Carrier Rate Cards'[CarrierKey]
                    VAR _fadr =
                        CALCULATE (
                            [First-Attempt Delivery %],
                            REMOVEFILTERS ( 'Date' ),
                            DATESINPERIOD ( 'Date'[Date], _last, -12, MONTH ),
                            REMOVEFILTERS ( Region ),
                            REMOVEFILTERS ( Carrier ),
                            Carrier[CarrierKey] = _ck
                        )
                    RETURN
                        'Carrier Rate Cards'[Onboarding Fee]
                            + _vol * _days * 'Carrier Rate Cards'[Rate per Drop]
                            + _vol * _days * ( 1 - _fadr ) * _redeliver
            )
        VAR _top = TOPN ( 1, _scored, [@cost], ASC )
        RETURN
            MAXX ( _top, RELATED ( Carrier[Carrier] ) & " (" & 'Carrier Rate Cards'[Quote ID] & ")" )"""), None,
     "Carrier and quote behind the Buy cost."),
    ("8. Sourcing Scenario", "Sourcing Recommendation", dedent("""\
        VAR _make = [Make Full Cost]
        VAR _buy = [Buy Full Cost]
        VAR _vans = [Extra Vans Required]
        RETURN
            SWITCH (
                TRUE (),
                NOT HASONEVALUE ( Region[Region] ), "Select one region",
                ISBLANK ( _buy ), "MAKE: no subcontract quote at this volume",
                _make <= _buy,
                    "MAKE: "
                        & IF ( _vans = 0, "use spare capacity", "lease " & _vans & IF ( _vans = 1, " van", " vans" ) ),
                "BUY: " & [Best Carrier Quote]
            )"""), None, "Cheaper sourcing option for the scenario. Ties go to MAKE (service quality is higher)."),
    ("8. Sourcing Scenario", "Cost Avoidance", "ABS ( [Make Full Cost] - [Buy Full Cost] )", GBP,
     "Saving from taking the recommended option."),
    ("8. Sourcing Scenario", "Make Cost per Parcel",
     "DIVIDE ( [Make Full Cost], [Scenario Volume] * [Scenario Horizon Days] )", GBP2, "Make cost per scenario parcel."),
    ("8. Sourcing Scenario", "Buy Cost per Parcel",
     "DIVIDE ( [Buy Full Cost], [Scenario Volume] * [Scenario Horizon Days] )", GBP2, "Buy cost per scenario parcel."),
    ("8. Sourcing Scenario", "Make Break-even Volume", dedent("""\
        -- Lowest daily volume above existing spare capacity at which leasing vans beats the best quote.
        VAR _spare = [Baseline Spare Capacity]
        RETURN
            MINX (
                FILTER (
                    ALL ( 'Volume Curve'[Daily Parcels] ),
                    'Volume Curve'[Daily Parcels] > _spare
                        && [Make Full Cost] < [Buy Full Cost]
                ),
                'Volume Curve'[Daily Parcels]
            )"""), INT, "Blank means buying stays cheaper across the whole curve."),
    ("8. Sourcing Scenario", "Scenario Summary", dedent("""\
        VAR _vol = [Scenario Daily Parcels]
        VAR _days = [Scenario Horizon Days]
        RETURN
            IF (
                HASONEVALUE ( Region[Region] ),
                FORMAT ( _vol, "#,0" ) & " extra parcels/day in " & SELECTEDVALUE ( Region[Region] )
                    & " for " & _days & " operating days ("
                    & FORMAT ( _vol * _days, "#,0" ) & " parcels)",
                "Select one region to run the scenario"
            )"""), None, "Plain-English description of the scenario."),
]

PARAM_TABLES = {
    "Additional Daily Parcels": dict(expr="GENERATESERIES ( 0, 600, 10 )", col="Additional Daily Parcels",
                                     desc="What-if parameter: extra parcels per day to source."),
    "Volume Curve": dict(expr="GENERATESERIES ( 10, 600, 10 )", col="Daily Parcels",
                         desc="Disconnected axis for the make vs buy cost curve."),
}

CALC_ITEMS = [
    ("Current", "SELECTEDMEASURE ()", None),
    ("Prior Year", "CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( 'Date'[Date] ) )", None),
    ("YoY Change", dedent("""\
        VAR _cur = SELECTEDMEASURE ()
        VAR _py = CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( 'Date'[Date] ) )
        RETURN
            IF ( NOT ISBLANK ( _py ) && NOT ISBLANK ( _cur ), _cur - _py )"""), None),
    ("YoY %", dedent("""\
        VAR _cur = SELECTEDMEASURE ()
        VAR _py = CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( 'Date'[Date] ) )
        RETURN
            IF ( NOT ISBLANK ( _py ) && NOT ISBLANK ( _cur ), DIVIDE ( _cur - _py, _py ) )"""), "\"+0.0%;-0.0%;0.0%\""),
]


# ----------------------------------------------------------------------------------------------
# TMDL writers
# ----------------------------------------------------------------------------------------------
def q(name: str) -> str:
    """Quote a TMDL object name when needed."""
    safe = name.replace("_", "").isalnum()
    return name if safe else "'" + name.replace("'", "''") + "'"


def desc_lines(text: str | None, level: int) -> str:
    if not text:
        return ""
    return "".join(f"{T * level}/// {line}\n" for line in text.splitlines())


def expr_block(expr: str, level: int) -> str:
    """Multi-line expression body, indented one level deeper than the object."""
    if "\n" not in expr:
        return f" {expr}\n"
    return "\n" + indent(expr, T * (level + 2)) + "\n"


def m_partition(name: str, spec: dict) -> str:
    types = ", ".join(f'{{"{c["src"]}", {M_TYPES[c["dtype"]]}}}' for c in spec["cols"])
    if spec.get("folder"):
        m = dedent(f"""\
            let
                Files = Folder.Files(DataFolder & "{spec['folder']}\\"),
                CsvFiles = Table.SelectRows(Files, each Text.Lower([Extension]) = ".csv"),
                Parsed = Table.AddColumn(
                    CsvFiles,
                    "Data",
                    each Table.PromoteHeaders(
                        Csv.Document([Content], [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
                        [PromoteAllScalars = true]
                    )
                ),
                Combined = Table.Combine(Parsed[Data]),
                Typed = Table.TransformColumnTypes(Combined, {{{types}}}, "en-GB")
            in
                Typed""").replace("    ", T)
        return (f"{T}partition {q(name)} = m\n{T*2}mode: import\n{T*2}source =\n"
                + indent(m, T * 4) + "\n")
    m = dedent(f"""\
        let
            Source = Csv.Document(
                File.Contents(DataFolder & "{spec['file']}"),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
            ),
            Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
            Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-GB")
        in
            Typed""").replace("    ", T)
    return (f"{T}partition {q(name)} = m\n{T*2}mode: import\n{T*2}source =\n"
            + indent(m, T * 4) + "\n")


def column_tmdl(c: dict) -> str:
    out = desc_lines(c.get("desc"), 1)
    out += f"{T}column {q(c['name'])}\n"
    out += f"{T*2}dataType: {c['dtype']}\n"
    if c.get("hidden"):
        out += f"{T*2}isHidden\n"
    if c.get("key"):
        out += f"{T*2}isKey\n"
    if c.get("fmt"):
        out += f"{T*2}formatString: {c['fmt']}\n"
    if c.get("cat"):
        out += f"{T*2}dataCategory: {c['cat']}\n"
    out += f"{T*2}summarizeBy: {c.get('summ', 'none')}\n"
    out += f"{T*2}sourceColumn: {c['src']}\n"
    if c.get("sort"):
        out += f"{T*2}sortByColumn: {q(c['sort'])}\n"
    if c["dtype"] == "dateTime":
        out += f"\n{T*2}annotation UnderlyingDateTimeDataType = Date\n"
    return out + "\n"


def measure_tmdl(folder, name, expr, fmt, desc) -> str:
    out = desc_lines(desc, 1)
    out += f"{T}measure {q(name)} ={expr_block(expr, 1)}"
    if fmt:
        out += f"{T*2}formatString: {fmt}\n"
    out += f"{T*2}displayFolder: {folder}\n\n"
    return out


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8")


def main() -> None:
    if DEF.exists():
        for f in sorted(DEF.rglob("*"), reverse=True):
            f.unlink() if f.is_file() else f.rmdir()
    tables_dir = DEF / "tables"

    # data tables
    for name, spec in TABLES.items():
        text = desc_lines(spec.get("desc"), 0) + f"table {q(name)}\n"
        if spec.get("hidden"):
            text += f"{T}isHidden\n"
        if name == "Date":
            text += f"{T}dataCategory: Time\n"
        text += "\n"
        for c in spec["cols"]:
            if spec.get("hidden"):
                c = dict(c, hidden=True)
            text += column_tmdl(c)
        text += m_partition(name, spec)
        write(tables_dir / f"{name}.tmdl", text)

    # measure table
    text = "/// Home of every explicit measure, organised in numbered display folders.\ntable KPI\n\n"
    for m in MEASURES:
        text += measure_tmdl(*m)
    text += (f"{T}column Value\n{T*2}dataType: int64\n{T*2}isHidden\n{T*2}formatString: 0\n"
             f"{T*2}summarizeBy: none\n{T*2}sourceColumn: [Value]\n\n"
             f"{T}partition KPI = calculated\n{T*2}mode: import\n{T*2}source = {{ 0 }}\n")
    write(tables_dir / "KPI.tmdl", text)

    # what-if / curve tables
    for name, p in PARAM_TABLES.items():
        text = desc_lines(p["desc"], 0) + f"table {q(name)}\n\n"
        text += (f"{T}column {q(p['col'])}\n{T*2}dataType: int64\n{T*2}formatString: #,0\n"
                 f"{T*2}summarizeBy: none\n{T*2}sourceColumn: [Value]\n\n")
        text += f"{T}partition {q(name)} = calculated\n{T*2}mode: import\n{T*2}source = {p['expr']}\n"
        write(tables_dir / f"{name}.tmdl", text)

    horizon = dedent("""\
        DATATABLE (
            "Horizon", STRING,
            "Operating Days", INTEGER,
            "Order", INTEGER,
            {
                { "Peak only (4 weeks)", 24, 1 },
                { "Quarter (13 weeks)", 76, 2 },
                { "Half year (26 weeks)", 151, 3 },
                { "Full year (52 weeks)", 302, 4 }
            }
        )""")
    text = ("/// How long the extra capacity is needed. Short horizons favour BUY (no van onboarding).\n"
            "table 'Contract Horizon'\n\n"
            f"{T}column Horizon\n{T*2}dataType: string\n{T*2}summarizeBy: none\n{T*2}sourceColumn: [Horizon]\n"
            f"{T*2}sortByColumn: Order\n\n"
            f"{T}column 'Operating Days'\n{T*2}dataType: int64\n{T*2}formatString: 0\n{T*2}summarizeBy: none\n"
            f"{T*2}sourceColumn: [Operating Days]\n\n"
            f"{T}column Order\n{T*2}dataType: int64\n{T*2}isHidden\n{T*2}formatString: 0\n{T*2}summarizeBy: none\n"
            f"{T*2}sourceColumn: [Order]\n\n"
            f"{T}partition 'Contract Horizon' = calculated\n{T*2}mode: import\n{T*2}source =\n"
            + indent(horizon, T * 4) + "\n")
    write(tables_dir / "Contract Horizon.tmdl", text)

    # calculation group
    text = ("/// Time comparisons applied to any measure: put 'Time Calculation' on matrix columns.\n"
            "table 'Time Intelligence'\n\n"
            f"{T}calculationGroup\n{T*2}precedence: 10\n\n")
    for i, (name, expr, fmt) in enumerate(CALC_ITEMS):
        text += f"{T*2}calculationItem {q(name)} ={expr_block(expr, 2)}"
        text += f"{T*3}ordinal: {i}\n"
        if fmt:
            text += f"{T*3}formatStringDefinition = {fmt}\n"
        text += "\n"
    text += (f"{T}column 'Time Calculation'\n{T*2}dataType: string\n{T*2}summarizeBy: none\n{T*2}sourceColumn: Name\n"
             f"{T*2}sortByColumn: Ordinal\n\n"
             f"{T}column Ordinal\n{T*2}dataType: int64\n{T*2}isHidden\n{T*2}formatString: 0\n{T*2}summarizeBy: sum\n"
             f"{T*2}sourceColumn: Ordinal\n")
    write(tables_dir / "Time Intelligence.tmdl", text)

    # relationships
    rel = ""
    for ft, fc, tt, tc in RELATIONSHIPS:
        rid = uuid.uuid5(uuid.NAMESPACE_DNS, f"{ft}.{fc}->{tt}.{tc}")
        rel += f"relationship {rid}\n{T}fromColumn: {q(ft)}.{q(fc)}\n{T}toColumn: {q(tt)}.{q(tc)}\n\n"
    write(DEF / "relationships.tmdl", rel)

    # roles (dynamic RLS)
    rls = dedent("""\
        VAR _user = USERPRINCIPALNAME ()
        VAR _allowed =
            CALCULATETABLE (
                VALUES ( 'Security Region Access'[Region] ),
                'Security Region Access'[User Email] = _user
            )
        RETURN
            "ALL" IN _allowed || Region[Region] IN _allowed""")
    role = ("/// Dynamic RLS: users see only the regions mapped to their sign-in in 'Security Region Access'.\n"
            "role 'Regional Operations'\n"
            f"{T}modelPermission: read\n\n"
            f"{T}tablePermission Region =\n" + indent(rls, T * 3) + "\n")
    write(DEF / "roles" / "Regional Operations.tmdl", role)

    # expressions (parameter)
    write(DEF / "expressions.tmdl",
          '/// Folder holding the CSV files. Must end with a backslash. Change it in Transform data > Edit parameters.\n'
          'expression DataFolder = "C:\\\\supply-chain-analytics\\\\data\\\\" meta [IsParameterQuery=true, Type="Text", '
          'IsParameterQueryRequired=true]\n')

    # model / database / culture
    order = list(TABLES) + ["KPI"] + list(PARAM_TABLES) + ["Contract Horizon", "Time Intelligence"]
    model = (f"model Model\n{T}culture: en-GB\n{T}defaultPowerBIDataSourceVersion: powerBI_V3\n"
             f"{T}discourageImplicitMeasures\n{T}sourceQueryCulture: en-GB\n{T}dataAccessOptions\n"
             f"{T*2}legacyRedirects\n{T*2}returnErrorValuesAsNull\n\n"
             'annotation PBI_QueryOrder = ' + json.dumps(list(TABLES) + ["DataFolder"]) + "\n\n"
             'annotation PBI_ProTooling = ["TMDL-Extension"]\n\n'
             + "".join(f"ref table {q(t)}\n" for t in order)
             + "\nref role 'Regional Operations'\n\nref cultureInfo en-GB\n")
    write(DEF / "model.tmdl", model)
    write(DEF / "database.tmdl", f"database\n{T}compatibilityLevel: 1601\n")
    write(DEF / "cultures" / "en-GB.tmdl", "cultureInfo en-GB\n")

    write(SM / "definition.pbism", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {"qnaEnabled": False}}, indent=2))
    write(SM / ".platform", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": "ParcelNetwork"},
        "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_DNS, "parcelnetwork.sm"))}}, indent=2))
    print(f"TMDL written: {sum(1 for _ in DEF.rglob('*.tmdl'))} files, {len(MEASURES)} measures")


if __name__ == "__main__":
    main()
