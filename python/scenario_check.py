"""
Python replica of the DAX sourcing engine (Make Full Cost / Buy Full Cost). Used to reconcile the
model and to choose sensible report defaults. Run from the repo root: python python/scenario_check.py
"""
import duckdb, math
con = duckdb.connect()
P = "read_csv_auto('data/parcels/*.csv')"
dep = con.sql("select * from 'data/dim_depot.csv'").df()
reg = con.sql("select * from 'data/dim_region.csv'").df()
cap = con.sql("select * from 'data/fact_depot_capacity.csv' where DateKey between 20260901 and 20261130").df()
rc = con.sql("select * from 'data/carrier_rate_cards.csv'").df()
fadr_c = dict(con.sql(f"select CarrierKey, avg(IsFirstAttemptSuccess) from {P} where CollectionDateKey between 20251201 and 20261130 group by 1").fetchall())
fadr_ih = dict(con.sql(f"""select d.RegionKey, avg(IsFirstAttemptSuccess) from {P} p join 'data/dim_depot.csv' d using (DepotKey)
    where CarrierKey=1 and CollectionDateKey between 20251201 and 20261130 group by 1""").fetchall())
VAN = dict(drops=55, vanday=208.0, onboard=3500.0, var=0.36, ovh=0.08)
RED = 2.10

def spare(rk):
    c = cap.merge(dep[["DepotKey", "RegionKey"]], on="DepotKey")
    c = c[c.RegionKey == rk]
    return (c.InHouseCapacity - c.InHouseParcels).sum() / c.DateKey.nunique()

def make(rk, vol, days, v=VAN):
    vans = math.ceil(max(0, vol - spare(rk)) / v["drops"])
    return vans * (v["vanday"] * days * (1 + v["ovh"]) + v["onboard"]) + vol * days * v["var"] + vol * days * (1 - fadr_ih[rk]) * RED, vans

def buy(rk, vol, days):
    q = rc[(rc.RegionKey == rk) & (rc.MinDailyVolume <= vol)]
    if q.empty: return None, None
    cost = q.apply(lambda r: r.OnboardingFeeGBP + vol * days * r.RatePerDropGBP + vol * days * (1 - fadr_c[r.CarrierKey]) * RED, axis=1)
    return cost.min(), q.loc[cost.idxmin(), "QuoteID"]

if __name__ == "__main__":
    for rk, rname in reg[["RegionKey", "Region"]].values:
        sp = spare(rk)
        out = []
        for days in (24, 151, 302):
            for vol in (60, 120, 240):
                m, vans = make(rk, vol, days); b, qid = buy(rk, vol, days)
                out.append(f"{days}d/{vol}: {'MAKE' if b is None or m <= b else 'BUY'} m={m:,.0f} b={(b or 0):,.0f}")
        print(f"{rname:24s} spare={sp:6.1f}  " + " | ".join(out))
