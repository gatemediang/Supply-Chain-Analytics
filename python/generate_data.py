"""
Synthetic data generator for the Meridian Premium Parcels network (fictional company).

Produces a star schema of CSV files modelled on a UK premium B2B parcel carrier:
30 depots, Mon-Sat next-day delivery, timed and secure services, 48-hour service to
Northern Ireland and the Highlands, an in-house van fleet topped up by subcontract carriers
when depot demand exceeds in-house capacity.

The make-vs-buy logic of the original DataCamp case study is carried over as a
fleet sourcing decision:
    Make = lease more in-house vans   (fleet_cost_estimates.csv, the old Internal_Mfg_Resource_Estimates)
    Buy  = contract a subcontractor   (carrier_rate_cards.csv, the old Quotes table)
    Yield = first-attempt delivery rate, measured from the parcel fact rather than hard-coded.

Run:  python generate_data.py --out ../data --seed 42
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

START = date(2024, 12, 1)
END = date(2026, 11, 30)

# England & Wales bank holidays (plus Scottish 2 Jan and NI St Patrick's / Twelfth are ignored for simplicity:
# the network runs a single national operating calendar).
BANK_HOLIDAYS = {
    date(2024, 12, 25), date(2024, 12, 26), date(2025, 1, 1), date(2025, 4, 18), date(2025, 4, 21),
    date(2025, 5, 5), date(2025, 5, 26), date(2025, 8, 25), date(2025, 12, 25), date(2025, 12, 26),
    date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 6), date(2026, 5, 4), date(2026, 5, 25),
    date(2026, 8, 31), date(2026, 12, 25), date(2026, 12, 28), date(2027, 1, 1),
}

# --------------------------------------------------------------------------------------------
# Reference data
# --------------------------------------------------------------------------------------------
REGIONS = [
    # region, nation, subcontractors serving it
    ("London", "England", ["Swiftline Couriers", "UrbanDrop"]),
    ("South East", "England", ["Swiftline Couriers", "UrbanDrop"]),
    ("South West", "England", ["Swiftline Couriers", "Northgate Logistics"]),
    ("Midlands", "England", ["Northgate Logistics", "Swiftline Couriers"]),
    ("East of England", "England", ["Swiftline Couriers", "Northgate Logistics"]),
    ("North West", "England", ["Northgate Logistics", "UrbanDrop"]),
    ("Yorkshire & North East", "England", ["Northgate Logistics", "Swiftline Couriers"]),
    ("Wales", "Wales", ["Northgate Logistics", "Swiftline Couriers"]),
    ("Scotland Central", "Scotland", ["Highland Express", "Northgate Logistics"]),
    ("Highlands & Islands", "Scotland", ["Highland Express"]),
    ("Northern Ireland", "Northern Ireland", ["Ulster Parcel Partners"]),
]

DEPOTS = [
    # code, name, region, postcode area, lat, lon, demand weight, in-house vans, remote (48h)
    ("LON-PR", "London Park Royal", "London", "NW", 51.53, -0.27, 1.45, 15, 0),
    ("LON-DT", "London Dartford", "London", "DA", 51.45, 0.22, 1.30, 13, 0),
    ("LON-EN", "London Enfield", "London", "EN", 51.65, -0.08, 1.10, 11, 0),
    ("SE-CR", "Crawley", "South East", "RH", 51.11, -0.19, 0.90, 9, 0),
    ("SE-RD", "Reading", "South East", "RG", 51.45, -0.98, 0.95, 10, 0),
    ("SE-SO", "Southampton", "South East", "SO", 50.91, -1.40, 0.80, 8, 0),
    ("SE-MA", "Maidstone", "South East", "ME", 51.27, 0.52, 0.70, 7, 0),
    ("SW-BR", "Bristol Avonmouth", "South West", "BS", 51.50, -2.70, 0.95, 10, 0),
    ("SW-EX", "Exeter", "South West", "EX", 50.72, -3.53, 0.55, 6, 0),
    ("MID-BC", "Birmingham Central", "Midlands", "B", 52.48, -1.89, 1.35, 14, 0),
    ("MID-CV", "Coventry", "Midlands", "CV", 52.41, -1.51, 0.80, 8, 0),
    ("MID-NT", "Nottingham", "Midlands", "NG", 52.95, -1.15, 0.85, 9, 0),
    ("MID-LE", "Leicester", "Midlands", "LE", 52.64, -1.13, 0.75, 8, 0),
    ("EE-CB", "Cambridge", "East of England", "CB", 52.21, 0.12, 0.70, 7, 0),
    ("EE-IP", "Ipswich", "East of England", "IP", 52.06, 1.16, 0.55, 6, 0),
    ("NW-MC", "Manchester Trafford", "North West", "M", 53.46, -2.32, 1.25, 13, 0),
    ("NW-LV", "Liverpool", "North West", "L", 53.41, -2.98, 0.85, 9, 0),
    ("NW-PR", "Preston", "North West", "PR", 53.76, -2.70, 0.65, 7, 0),
    ("YNE-LD", "Leeds", "Yorkshire & North East", "LS", 53.80, -1.55, 1.05, 11, 0),
    ("YNE-SH", "Sheffield", "Yorkshire & North East", "S", 53.38, -1.47, 0.75, 8, 0),
    ("YNE-NC", "Newcastle", "Yorkshire & North East", "NE", 54.98, -1.61, 0.80, 8, 0),
    ("WAL-CF", "Cardiff", "Wales", "CF", 51.48, -3.18, 0.75, 8, 0),
    ("WAL-SW", "Swansea", "Wales", "SA", 51.62, -3.94, 0.45, 5, 0),
    ("SCO-GL", "Glasgow", "Scotland Central", "G", 55.86, -4.25, 1.00, 10, 0),
    ("SCO-ED", "Edinburgh", "Scotland Central", "EH", 55.95, -3.19, 0.85, 9, 0),
    ("SCO-AB", "Aberdeen", "Highlands & Islands", "AB", 57.15, -2.09, 0.40, 5, 1),
    ("SCO-IV", "Inverness", "Highlands & Islands", "IV", 57.48, -4.22, 0.30, 4, 1),
    ("NI-BF", "Belfast", "Northern Ireland", "BT", 54.60, -5.93, 0.65, 7, 1),
    ("NI-LD", "Derry/Londonderry", "Northern Ireland", "BT", 55.00, -7.31, 0.30, 4, 1),
    ("NW-CA", "Carlisle", "North West", "CA", 54.89, -2.94, 0.35, 4, 0),
]

SERVICES = [
    # key, name, family, base price, timed window, secure, sla days, share for mainland
    (1, "Next Day", "Next Day", 7.65, None, 0, 1, 0.52),
    (2, "Next Day Pre-12", "Timed", 10.15, "12:00", 0, 1, 0.12),
    (3, "Next Day Pre-10:30", "Timed", 12.65, "10:30", 0, 1, 0.06),
    (4, "Saturday", "Next Day", 11.65, None, 0, 1, 0.00),  # only on Friday collections
    (5, "Secure (PIN / ID Verified)", "Secure", 10.95, None, 1, 1, 0.10),
    (6, "Business Consolidated Drop", "B2B", 6.55, "Business hours", 0, 1, 0.12),
    (7, "Store to Store", "B2B", 6.30, None, 0, 1, 0.08),
    (8, "48 Hour (NI & Highlands)", "48 Hour", 10.45, None, 0, 2, 0.00),
]
TIMED_SURCHARGE = {2: 2.50, 3: 5.00, 4: 4.00, 6: 0.0}

SECTORS = [
    # sector, avg parcel value, damage multiplier, weight mean kg, share of accounts
    ("Fashion & Apparel", 85, 0.6, 1.4, 0.20),
    ("Consumer Electronics", 310, 1.6, 2.6, 0.13),
    ("Healthcare & Pharmacy", 140, 1.0, 1.1, 0.10),
    ("Jewellery & Luxury", 950, 0.8, 0.6, 0.07),
    ("Home & Furniture", 120, 1.8, 7.5, 0.12),
    ("Automotive Parts", 95, 1.3, 5.8, 0.10),
    ("Office & Business Supplies", 60, 0.9, 4.2, 0.12),
    ("Online Marketplace", 70, 1.1, 2.0, 0.16),
]

CARRIERS = [
    # key, name, type, first-attempt delivery rate, timed-window hit, damage per 10k, lost per 10k
    (1, "In-House Fleet", "In-House", 0.967, 0.962, 14, 3),
    (2, "Swiftline Couriers", "Subcontract", 0.921, 0.905, 24, 7),
    (3, "Northgate Logistics", "Subcontract", 0.934, 0.915, 20, 5),
    (4, "UrbanDrop", "Subcontract", 0.902, 0.880, 31, 9),
    (5, "Highland Express", "Subcontract", 0.928, 0.900, 22, 6),
    (6, "Ulster Parcel Partners", "Subcontract", 0.931, 0.910, 21, 6),
]
SUB_COST_PER_DROP = {2: 4.25, 3: 4.10, 4: 3.95, 5: 5.10, 6: 4.85}

FAILURE_REASONS = [
    # key, reason, category, controllable
    (0, "None", "None", 0),
    (1, "Recipient not available", "Customer", 0),
    (2, "Site closed / access issue", "Customer", 0),
    (3, "Address incomplete or incorrect", "Data quality", 1),
    (4, "Missort / wrong depot", "Network", 1),
    (5, "Van capacity / not loaded", "Network", 1),
    (6, "Severe weather", "External", 0),
    (7, "ID / PIN verification failed", "Customer", 0),
]

OUTCOMES = [(1, "Delivered"), (2, "Delivered - Damaged"), (3, "Returned to Sender"), (4, "Lost in Network")]

# Operating cost assumptions (GBP)
DRIVER_DAY_COST = 152.0          # driver wage + on-costs per van-day
VAN_DAY_COST = 56.0              # lease, insurance, maintenance per diesel van-day
FUEL_PER_DROP = 0.36
NETWORK_COST_PER_PARCEL = 1.18   # trunking, hub sortation, IT per parcel
REDELIVERY_COST = 2.10           # cost of each extra attempt (re-route, contact centre)
DROPS_PER_VAN = 55              # premium stops per van-day (signature, PIN/ID checks, timed windows)

# Planted operational events (the "story" the report should surface)
EVENTS = {
    # Birmingham sortation system upgrade: missorts spike for 7 weeks
    "brum_sorter": ("MID-BC", date(2026, 3, 9), date(2026, 4, 25)),
}
STORMS = [  # (start, end, regions)
    (date(2025, 1, 23), date(2025, 1, 28), {"Scotland Central", "Highlands & Islands", "Northern Ireland"}),
    (date(2026, 1, 12), date(2026, 1, 16), {"Highlands & Islands", "Northern Ireland", "North West"}),
    (date(2026, 2, 16), date(2026, 2, 18), {"Wales", "South West"}),
]


def operating_days() -> list[date]:
    d, out = START, []
    while d <= END:
        if d.weekday() < 6 and d not in BANK_HOLIDAYS:
            out.append(d)
        d += timedelta(days=1)
    return out


def next_operating_day(d: date, n: int, ops: set[date]) -> date:
    k = 0
    while k < n:
        d += timedelta(days=1)
        if d in ops:
            k += 1
    return d


def season_factor(d: date) -> float:
    """Demand seasonality for premium B2C/B2B parcels."""
    m, day = d.month, d.day
    base = {1: 0.82, 2: 0.86, 3: 0.95, 4: 0.93, 5: 0.95, 6: 0.94, 7: 0.92,
            8: 0.90, 9: 0.98, 10: 1.02, 11: 1.12, 12: 1.18}[m]
    # Black Friday / Cyber Monday fortnight
    if m == 11 and day >= 21:
        base *= 1.38
    if m == 12 and day <= 3:
        base *= 1.35
    if m == 12 and 4 <= day <= 18:
        base *= 1.18
    if m == 12 and day > 22:
        base *= 0.55
    return base


DOW = {0: 1.22, 1: 1.08, 2: 1.02, 3: 1.00, 4: 0.96, 5: 0.38}


def make_date_dim(ops: list[date]) -> pd.DataFrame:
    # the calendar runs 9 weeks past the data so the 8-week forecast has dates to land on
    rng = pd.date_range(START, END + timedelta(days=63), freq="D")
    opset = set(ops) | {x.date() for x in pd.date_range(END + timedelta(days=1), END + timedelta(days=63))
                        if x.weekday() < 6 and x.date() not in BANK_HOLIDAYS}
    df = pd.DataFrame({"Date": rng})
    d = df["Date"]
    df["DateKey"] = d.dt.strftime("%Y%m%d").astype(int)
    df["Year"] = d.dt.year
    df["Quarter"] = "Q" + d.dt.quarter.astype(str)
    df["MonthNumber"] = d.dt.month
    df["Month"] = d.dt.strftime("%b")
    df["MonthYear"] = d.dt.strftime("%b %Y")
    df["MonthYearSort"] = d.dt.year * 100 + d.dt.month
    df["MonthStart"] = d.dt.to_period("M").dt.start_time
    iso = d.dt.isocalendar()
    df["ISOWeek"] = iso.week.astype(int)
    df["WeekStart"] = d - pd.to_timedelta(d.dt.weekday, unit="D")
    df["DayOfWeekNumber"] = d.dt.weekday + 1
    df["DayOfWeek"] = d.dt.strftime("%a")
    fy = np.where(d.dt.month >= 4, d.dt.year, d.dt.year - 1)
    df["FinancialYear"] = ["FY" + str(y)[2:] + "/" + str(y + 1)[2:] for y in fy]
    df["FinancialYearStart"] = fy
    df["IsOperatingDay"] = d.dt.date.isin(opset)
    df["IsBankHoliday"] = d.dt.date.isin(BANK_HOLIDAYS)
    df["IsPeakSeason"] = ((d.dt.month == 11) & (d.dt.day >= 15)) | ((d.dt.month == 12) & (d.dt.day <= 22))
    # Relative network year: Year 1 = Dec 2024-Nov 2025, Year 2 = Dec 2025-Nov 2026
    # dates after the data ends are labelled separately, otherwise SAMEPERIODLASTYEAR over "Year 2"
    # would reach into Dec 2025-Jan 2026 and inflate the prior year
    df["NetworkYear"] = np.select(
        [d < pd.Timestamp(2025, 12, 1), d <= pd.Timestamp(END)],
        ["Year 1 (Dec 24 - Nov 25)", "Year 2 (Dec 25 - Nov 26)"],
        "Forecast window (Dec 26 - Jan 27)")
    return df


def main(out: Path, seed: int, scale: float) -> None:
    rng = np.random.default_rng(seed)
    out.mkdir(parents=True, exist_ok=True)
    ops = operating_days()
    # lookup set runs 3 weeks past END so late parcels collected on the last days get a delivery date
    opset = set(ops) | {END + timedelta(days=k) for k in range(1, 22)
                        if (END + timedelta(days=k)).weekday() < 6 and (END + timedelta(days=k)) not in BANK_HOLIDAYS}

    # ---------------- dimensions ----------------
    region_df = pd.DataFrame(
        [(i + 1, r, n, ", ".join(s)) for i, (r, n, s) in enumerate(REGIONS)],
        columns=["RegionKey", "Region", "Nation", "SubcontractorsAvailable"],
    )
    region_key = dict(zip(region_df.Region, region_df.RegionKey))

    depot_df = pd.DataFrame(DEPOTS, columns=["DepotCode", "Depot", "Region", "PostcodeArea", "Latitude",
                                             "Longitude", "DemandWeight", "InHouseVans", "IsRemoteService"])
    depot_df.insert(0, "DepotKey", range(1, len(depot_df) + 1))
    depot_df["RegionKey"] = depot_df.Region.map(region_key)
    depot_df["Nation"] = depot_df.Region.map(dict(zip(region_df.Region, region_df.Nation)))
    # size the in-house fleet to roughly average demand, so Mondays and peak overflow to subcontractors
    avg_depot_demand = 2650 * scale * 0.96 * depot_df.DemandWeight / depot_df.DemandWeight.sum()
    fleet_ratio = rng.uniform(0.95, 1.06, len(depot_df))
    depot_df["InHouseVans"] = np.maximum(1, np.round(avg_depot_demand * fleet_ratio / DROPS_PER_VAN)).astype(int)
    depot_df["InHouseDailyCapacity"] = depot_df.InHouseVans * DROPS_PER_VAN
    depot_df["DepotManager"] = [f"Manager {c}" for c in depot_df.DepotCode]

    service_df = pd.DataFrame(SERVICES, columns=["ServiceKey", "Service", "ServiceFamily", "BasePriceGBP",
                                                 "TimedWindow", "IsSecure", "SLADays", "MainlandMix"])
    service_df["IsTimed"] = service_df.TimedWindow.notna() & (service_df.TimedWindow != "Business hours")
    service_df["TimedSurchargeGBP"] = service_df.ServiceKey.map(TIMED_SURCHARGE).fillna(0.0)
    service_df["TimedWindow"] = service_df.TimedWindow.fillna("All day")

    carrier_df = pd.DataFrame(CARRIERS, columns=["CarrierKey", "Carrier", "CarrierType", "_fadr", "_timed",
                                                 "_dmg", "_lost"])

    # customers
    n_cust = 140
    sec_names = [s[0] for s in SECTORS]
    sec_p = np.array([s[4] for s in SECTORS]); sec_p /= sec_p.sum()
    cust_sector = rng.choice(len(SECTORS), size=n_cust, p=sec_p)
    # Pareto volume weights -> a few key accounts dominate
    weights = rng.pareto(1.25, n_cust) + 0.15
    weights = np.sort(weights)[::-1]
    tiers = np.where(np.arange(n_cust) < 12, "Key Account", np.where(np.arange(n_cust) < 50, "Growth", "SME"))
    discount = np.select([tiers == "Key Account", tiers == "Growth"], [0.16, 0.08], 0.0)
    prefixes = ["Aurora", "Bramble", "Cobalt", "Dovetail", "Ember", "Fenwick", "Granite", "Harbour", "Iris",
                "Juniper", "Kestrel", "Linden", "Marlow", "Nimbus", "Oakridge", "Pembrook", "Quill", "Rowan",
                "Sable", "Thistle", "Umber", "Vesper", "Willow", "Yarrow", "Zephyr", "Alder", "Birch", "Cedar"]
    suffixes = {"Fashion & Apparel": ["Apparel", "Clothing Co", "Fashion", "Outfitters"],
                "Consumer Electronics": ["Electronics", "Tech", "Digital", "Devices"],
                "Healthcare & Pharmacy": ["Pharmacy", "Health", "Medical Supplies", "Wellbeing"],
                "Jewellery & Luxury": ["Jewellers", "Luxury", "Watches", "Goldsmiths"],
                "Home & Furniture": ["Home", "Interiors", "Furniture", "Living"],
                "Automotive Parts": ["Motor Parts", "Auto Spares", "Autocentre", "Performance"],
                "Office & Business Supplies": ["Office Supplies", "Business Direct", "Stationers", "Workplace"],
                "Online Marketplace": ["Marketplace", "Direct", "Online", "Market"]}
    names, used = [], set()
    for i in range(n_cust):
        s = sec_names[cust_sector[i]]
        while True:
            nm = f"{rng.choice(prefixes)} {rng.choice(suffixes[s])}"
            if nm not in used:
                used.add(nm); names.append(nm); break
    onboard = [START - timedelta(days=int(x)) for x in rng.integers(60, 2200, n_cust)]
    # some customers join during the window (growth story)
    late_join = rng.choice(np.arange(20, n_cust), size=18, replace=False)
    for i in late_join:
        onboard[i] = START + timedelta(days=int(rng.integers(120, 560)))
    cust_df = pd.DataFrame({
        "CustomerKey": np.arange(1, n_cust + 1),
        "CustomerAccount": [f"ACC{10000 + i:05d}" for i in range(n_cust)],
        "Customer": names,
        "Sector": [sec_names[i] for i in cust_sector],
        "AccountTier": tiers,
        "ContractDiscountPct": discount,
        "AccountManager": rng.choice(["A. Okafor", "B. Hughes", "C. Patel", "D. Morrison", "E. Walsh"], n_cust),
        "OnboardedDate": onboard,
        "_w": weights,
    })
    # address quality issue for a handful of accounts (data quality story)
    cust_df["_addr_err"] = 0.006
    bad = rng.choice(np.arange(5, 60), size=6, replace=False)
    cust_df.loc[bad, "_addr_err"] = rng.uniform(0.03, 0.06, len(bad))
    # one key account deteriorating -> churn risk story
    risk_customer = 3
    cust_df.loc[risk_customer, "_addr_err"] = 0.012

    # ---------------- daily simulation ----------------
    base_daily = 2650 * scale
    dkeys = depot_df.DepotKey.values
    dweights = depot_df.DemandWeight.values / depot_df.DemandWeight.sum()
    dcap = depot_df.InHouseDailyCapacity.values
    dregion = depot_df.Region.values
    dremote = depot_df.IsRemoteService.values.astype(bool)
    sub_by_region = {r: [c[0] for c in CARRIERS if c[1] in subs] for r, _, subs in REGIONS}

    cust_w = cust_df._w.values
    cust_on = pd.to_datetime(cust_df.OnboardedDate).dt.date.values
    cust_sec = cust_sector
    sec_val = np.array([s[1] for s in SECTORS]); sec_dmg = np.array([s[2] for s in SECTORS])
    sec_wt = np.array([s[3] for s in SECTORS])

    mainland_services = service_df[service_df.MainlandMix > 0]
    svc_keys = mainland_services.ServiceKey.values
    svc_p = mainland_services.MainlandMix.values / mainland_services.MainlandMix.sum()
    base_price = dict(zip(service_df.ServiceKey, service_df.BasePriceGBP))
    sla_days = dict(zip(service_df.ServiceKey, service_df.SLADays))

    c_fadr = dict(zip(carrier_df.CarrierKey, carrier_df._fadr))
    c_timed = dict(zip(carrier_df.CarrierKey, carrier_df._timed))
    c_dmg = dict(zip(carrier_df.CarrierKey, carrier_df._dmg / 10000))
    c_lost = dict(zip(carrier_df.CarrierKey, carrier_df._lost / 10000))

    frames, cap_rows = [], []
    pid = 1
    n_days_total = (END - START).days
    for d in ops:
        t = (d - START).days / n_days_total
        growth = 1.0 + 0.16 * t                      # ~10% volume growth across the window
        demand_total = base_daily * growth * season_factor(d) * DOW[d.weekday()] * rng.normal(1, 0.035)
        depot_noise = rng.normal(1, 0.06, len(dkeys))
        depot_demand = np.maximum(5, np.round(demand_total * dweights * depot_noise)).astype(int)
        storm_regions = set().union(*[s[2] for s in STORMS if s[0] <= d <= s[1]]) if any(
            s[0] <= d <= s[1] for s in STORMS) else set()
        active_cust = np.array([o <= d for o in cust_on])
        cw = cust_w * active_cust
        # risk customer volume drifts down in the last 5 months (they are moving volume elsewhere)
        if d >= date(2026, 7, 1):
            cw = cw.copy(); cw[risk_customer] *= 0.65
        cw = cw / cw.sum()

        for i, dk in enumerate(dkeys):
            n = depot_demand[i]
            region = dregion[i]
            cust = rng.choice(n_cust, size=n, p=cw)
            if dremote[i]:
                svc = np.where(rng.random(n) < 0.80, 8, rng.choice([5, 6, 7], size=n, p=[0.4, 0.35, 0.25]))
            else:
                svc = rng.choice(svc_keys, size=n, p=svc_p)
                if d.weekday() == 4:  # Friday collections can buy Saturday delivery
                    svc = np.where(rng.random(n) < 0.07, 4, svc)
            # --- capacity allocation: timed/secure first onto in-house vans
            vans = dcap[i] // DROPS_PER_VAN
            # Year 2: two extra vans added at the three biggest depots from Jun 2026 (fleet investment)
            if d >= date(2026, 6, 1) and depot_df.DepotCode.iloc[i] in ("LON-PR", "MID-BC", "NW-MC"):
                vans += 1
            cap = vans * DROPS_PER_VAN
            priority = np.isin(svc, [2, 3, 4, 5]).astype(int)
            order = np.lexsort((rng.random(n), -priority))
            in_house = np.zeros(n, dtype=bool)
            in_house[order[:min(cap, n)]] = True
            subs = sub_by_region[region]
            carrier = np.where(in_house, 1, rng.choice(subs, size=n))
            util = n / cap
            ih_n = int(in_house.sum()); sub_n = n - ih_n
            cap_rows.append((int(d.strftime("%Y%m%d")), dk, n, vans, cap, ih_n, sub_n))

            # --- outcome model
            fadr = np.vectorize(c_fadr.get)(carrier).astype(float)
            fadr -= cust_df._addr_err.values[cust]                    # bad addresses fail
            if util > 1.0:
                fadr -= 0.012 * min(util - 1.0, 0.6) / 0.6            # stretched network
            if d.weekday() == 5:
                fadr -= 0.01
            missort_p = 0.004
            ev = EVENTS["brum_sorter"]
            if depot_df.DepotCode.iloc[i] == ev[0] and ev[1] <= d <= ev[2]:
                missort_p = 0.075
            if region in storm_regions:
                fadr -= 0.11
            fadr = np.clip(fadr, 0.5, 0.995)
            r = rng.random(n)
            first_ok = r < fadr
            missort = rng.random(n) < missort_p
            first_ok &= ~missort

            reason = np.zeros(n, dtype=int)
            fail = ~first_ok
            if fail.any():
                k = fail.sum()
                p = np.array([0.0, 0.47, 0.15, 0.10, 0.0, 0.10, 0.0, 0.05])
                if region in storm_regions:
                    p[6] = 1.2
                if util > 1.05:
                    p[5] += 0.15
                p = p / p.sum()
                reason[fail] = rng.choice(8, size=k, p=p)
                addr_fail = fail & (rng.random(n) < cust_df._addr_err.values[cust] * 6)
                reason[addr_fail] = 3
                secure_fail = fail & (svc == 5) & (rng.random(n) < 0.35)
                reason[secure_fail] = 7
            reason[missort] = 4

            attempts = np.ones(n, dtype=int)
            extra = rng.choice([1, 2], size=n, p=[0.86, 0.14])
            attempts[fail] += extra[fail]
            returned = fail & (rng.random(n) < 0.045)
            dmg_p = np.vectorize(c_dmg.get)(carrier) * sec_dmg[cust_sec[cust]]
            damaged = (rng.random(n) < dmg_p) & ~returned
            lost = (rng.random(n) < np.vectorize(c_lost.get)(carrier)) & ~returned
            outcome = np.select([lost, returned, damaged], [4, 3, 2], 1)
            attempts[lost] = 1

            sla = np.vectorize(sla_days.get)(svc)
            # date keys: SLA offset (1 or 2 operating days) + delay (0-3 operating days)
            dkey = lambda x: int(x.strftime("%Y%m%d"))
            off = {(s, dl): dkey(next_operating_day(d, s + dl, opset)) for s in (1, 2) for dl in range(4)}
            delay = np.where(first_ok, 0, attempts - 1)
            late_net = first_ok & (rng.random(n) < (0.006 + (0.02 if util > 1.1 else 0)))
            delay = np.minimum(delay + late_net.astype(int), 3)
            due_key = np.where(sla == 1, off[(1, 0)], off[(2, 0)])
            deliv_key = np.zeros(n, dtype=np.int64)
            for s in (1, 2):
                for dl in range(4):
                    deliv_key[(sla == s) & (delay == dl)] = off[(s, dl)]
            on_time = (delay == 0) & (outcome <= 2)
            timed_svc = np.isin(svc, [2, 3, 4])
            timed_hit = np.where(timed_svc, on_time & (rng.random(n) < np.vectorize(c_timed.get)(carrier) + 0.03), True)

            # --- money
            weight = np.round(np.clip(rng.gamma(2.0, sec_wt[cust_sec[cust]] / 2.0), 0.1, 30), 2)
            value = np.round(rng.gamma(2.0, sec_val[cust_sec[cust]] / 2.0), 2)
            price = np.vectorize(base_price.get)(svc) + np.where(weight > 10, 2.40, np.where(weight > 5, 1.10, 0))
            revenue = np.round(price * (1 - cust_df.ContractDiscountPct.values[cust]), 2)
            sla_credit = np.where(timed_svc & ~timed_hit, np.vectorize(lambda s: TIMED_SURCHARGE.get(s, 0))(svc), 0.0)
            if ih_n > 0:
                ih_unit = vans * (DRIVER_DAY_COST + VAN_DAY_COST) / ih_n + FUEL_PER_DROP
            else:
                ih_unit = 0
            sub_rate = np.vectorize(lambda c: SUB_COST_PER_DROP.get(c, 0.0))(carrier)
            drop_cost = np.where(carrier == 1, ih_unit, sub_rate)
            rework = (attempts - 1) * REDELIVERY_COST
            claim = np.where(outcome == 2, np.minimum(value, 750) * 0.5, np.where(outcome == 4, np.minimum(value, 750), 0))
            claim = np.where(outcome == 3, 3.50, claim)  # return handling

            dk_int = int(d.strftime("%Y%m%d"))
            frames.append(pd.DataFrame({
                "ParcelID": np.arange(pid, pid + n),
                "CollectionDateKey": dk_int,
                "DueDateKey": due_key,
                "DeliveredDateKey": np.where(outcome <= 2, deliv_key, 0),
                "DepotKey": dk,
                "CustomerKey": cust + 1,
                "ServiceKey": svc,
                "CarrierKey": carrier,
                "OutcomeKey": outcome,
                "FailureReasonKey": reason,
                "Attempts": attempts,
                "IsFirstAttemptSuccess": first_ok.astype(int) * (outcome <= 2),
                "IsOnTime": on_time.astype(int),
                "IsTimedWindowMet": np.where(timed_svc, timed_hit.astype(int), -1),
                "WeightKg": weight,
                "DeclaredValueGBP": value,
                "RevenueGBP": revenue,
                "DeliveryCostGBP": np.round(drop_cost + NETWORK_COST_PER_PARCEL, 2),
                "ReworkCostGBP": np.round(rework, 2),
                "ClaimCostGBP": np.round(claim, 2),
                "SLACreditGBP": np.round(sla_credit, 2),
            }))
            pid += n

    parcels = pd.concat(frames, ignore_index=True)

    cap = pd.DataFrame(cap_rows, columns=["DateKey", "DepotKey", "ParcelsAssigned", "InHouseVans",
                                          "InHouseCapacity", "InHouseParcels", "SubcontractParcels"])
    cap["InHouseFixedCostGBP"] = cap.InHouseVans * (DRIVER_DAY_COST + VAN_DAY_COST)

    # ---------------- sourcing tables (make vs buy) ----------------
    tiers_v = [50, 150, 300, 600, 1000]
    rc_rows, qid = [], 1
    region_premium = {"London": 1.08, "Highlands & Islands": 1.32, "Northern Ireland": 1.22, "South East": 1.04}
    for rk, (rname, _, subs) in enumerate(REGIONS, start=1):
        for s in subs:
            ck = [c[0] for c in CARRIERS if c[1] == s][0]
            base = SUB_COST_PER_DROP[ck] * region_premium.get(rname, 1.0)
            for j, v in enumerate(tiers_v):
                rate = base * (1 - 0.045 * j) * rng.normal(1, 0.02)
                fee = (2500 + 9.5 * v) * rng.normal(1, 0.12) * (1.25 if rname in region_premium else 1)
                rc_rows.append((f"RC-{qid:04d}", ck, rk, v, round(rate, 3), round(fee, 2),
                                "2026-09-01", "2027-08-31"))
                qid += 1
    rate_cards = pd.DataFrame(rc_rows, columns=["QuoteID", "CarrierKey", "RegionKey", "MinDailyVolume",
                                                "RatePerDropGBP", "OnboardingFeeGBP", "ValidFrom", "ValidTo"])

    fleet = pd.DataFrame([
        ("Diesel LWB Van", 55, FUEL_PER_DROP, DRIVER_DAY_COST + VAN_DAY_COST, 3500.0, 0.08, 0.0),
        ("Electric eVan", 50, 0.13, DRIVER_DAY_COST + 64.0, 4200.0, 0.08, 1.0),
    ], columns=["VanType", "DropsPerVanDay", "VariableCostPerDropGBP", "VanDayCostGBP",
                "OnboardingCostPerVanGBP", "DepotOverheadRate", "IsZeroEmission"])
    fleet.insert(0, "VanTypeKey", [1, 2])

    # ---------------- RLS mapping ----------------
    security = pd.DataFrame([
        ("network.director@example.com", "ALL"),
        ("ops.london@example.com", "London"),
        ("ops.north@example.com", "North West"),
        ("ops.north@example.com", "Yorkshire & North East"),
        ("ops.scotland@example.com", "Scotland Central"),
        ("ops.scotland@example.com", "Highlands & Islands"),
        ("ops.ni@example.com", "Northern Ireland"),
    ], columns=["UserEmail", "Region"])

    # ---------------- write ----------------
    make_date_dim(ops).to_csv(out / "dim_date.csv", index=False, date_format="%Y-%m-%d")
    region_df.to_csv(out / "dim_region.csv", index=False)
    depot_df.drop(columns=["DemandWeight"]).to_csv(out / "dim_depot.csv", index=False)
    service_df.drop(columns=["MainlandMix"]).to_csv(out / "dim_service.csv", index=False)
    cust_df.drop(columns=["_w", "_addr_err"]).to_csv(out / "dim_customer.csv", index=False, date_format="%Y-%m-%d")
    carrier_df.drop(columns=[c for c in carrier_df.columns if c.startswith("_")]).to_csv(out / "dim_carrier.csv", index=False)
    pd.DataFrame(FAILURE_REASONS, columns=["FailureReasonKey", "FailureReason", "FailureCategory",
                                           "IsControllable"]).to_csv(out / "dim_failure_reason.csv", index=False)
    pd.DataFrame(OUTCOMES, columns=["OutcomeKey", "Outcome"]).to_csv(out / "dim_outcome.csv", index=False)
    # monthly extract files, the way a WMS/TMS feed would land them; Power BI combines the folder
    pdir = out / "parcels"
    pdir.mkdir(exist_ok=True)
    for old in pdir.glob("*.csv"):
        old.unlink()
    for ym, part in parcels.groupby(parcels.CollectionDateKey // 100):
        part.to_csv(pdir / f"fact_parcel_{ym}.csv", index=False)
    cap.to_csv(out / "fact_depot_capacity.csv", index=False)
    rate_cards.to_csv(out / "carrier_rate_cards.csv", index=False)
    fleet.to_csv(out / "fleet_cost_estimates.csv", index=False)
    security.to_csv(out / "security_region_access.csv", index=False)
    print(f"parcels: {len(parcels):,}  depot-days: {len(cap):,}  rate cards: {len(rate_cards)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="../data")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--scale", type=float, default=1.0, help="volume multiplier")
    a = ap.parse_args()
    main(Path(a.out), a.seed, a.scale)
