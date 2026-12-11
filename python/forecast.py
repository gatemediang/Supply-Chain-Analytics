"""
8-week regional volume forecast with an honest backtest.

Method: seasonal naive with a year-on-year growth adjustment.
    forecast(week w) = actual(same ISO week last year) x growth
    growth           = trailing 13-week volume / same 13 weeks last year
Two years of history is too short for a stable Holt-Winters fit with 52-week seasonality, and a
method an operations manager can check on a calculator gets used. The backtest re-runs the same
method as at 8 weeks before the end of the data and scores it against what actually happened.

Output: data/fact_forecast.csv  (WeekStart, RegionKey, Scenario, Parcels, Lower80, Upper80)
        docs/forecast_backtest.csv
Run from the repo root:  python python/forecast.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
H = 8  # weeks


def weekly(parcels: pd.DataFrame, depots: pd.DataFrame) -> pd.DataFrame:
    p = parcels.merge(depots[["DepotKey", "RegionKey"]], on="DepotKey")
    p["Date"] = pd.to_datetime(p.CollectionDateKey.astype(str), format="%Y%m%d")
    p["WeekStart"] = p.Date - pd.to_timedelta(p.Date.dt.weekday, unit="D")
    w = p.groupby(["RegionKey", "WeekStart"]).size().rename("Parcels").reset_index()
    # keep complete weeks only (the data starts on a Sunday and ends on a Monday)
    first_full = p.Date.min() + pd.Timedelta(days=(7 - p.Date.min().weekday()) % 7)
    last_full = p.Date.max() - pd.Timedelta(days=(p.Date.max().weekday() + 1) % 7 + 6)
    return w[(w.WeekStart >= first_full) & (w.WeekStart <= last_full)]


def forecast_from(w: pd.DataFrame, origin: pd.Timestamp, horizon: int) -> pd.DataFrame:
    """Forecast `horizon` weeks after `origin` (last observed WeekStart) per region."""
    out = []
    for rk, g in w[w.WeekStart <= origin].groupby("RegionKey"):
        s = g.set_index("WeekStart").Parcels
        recent = s[s.index > origin - pd.Timedelta(weeks=13)]
        ly = s.reindex(recent.index - pd.Timedelta(weeks=52)).dropna()
        growth = recent.sum() / ly.sum() if len(ly) == len(recent) and ly.sum() > 0 else 1.0
        for h in range(1, horizon + 1):
            wk = origin + pd.Timedelta(weeks=h)
            base = s.get(wk - pd.Timedelta(weeks=52), np.nan)
            out.append((wk, rk, base * growth, growth))
    return pd.DataFrame(out, columns=["WeekStart", "RegionKey", "Forecast", "Growth"])


def main() -> None:
    parcels = pd.concat(pd.read_csv(f, usecols=["CollectionDateKey", "DepotKey"])
                        for f in sorted((DATA / "parcels").glob("*.csv")))
    depots = pd.read_csv(DATA / "dim_depot.csv")
    w = weekly(parcels, depots)
    last = w.WeekStart.max()

    # --- backtest: origin 8 weeks before the end
    origin_bt = last - pd.Timedelta(weeks=H)
    bt = forecast_from(w, origin_bt, H).merge(w, on=["WeekStart", "RegionKey"])
    bt["APE"] = (bt.Forecast - bt.Parcels).abs() / bt.Parcels
    bt["LogRatio"] = np.log(bt.Parcels / bt.Forecast)
    net = bt.groupby("WeekStart")[["Forecast", "Parcels"]].sum()
    net_mape = ((net.Forecast - net.Parcels).abs() / net.Parcels).mean()
    print(f"Backtest MAPE  region-week: {bt.APE.mean():.1%}   network-week: {net_mape:.1%}")
    bt.to_csv(ROOT / "docs" / "forecast_backtest.csv", index=False)

    # 80% interval from backtest log errors (empirical, not assumed normal)
    lo, hi = np.quantile(bt.LogRatio, [0.10, 0.90])

    # --- live forecast from the last full week
    fc = forecast_from(w, last, H)
    fc["Lower80"] = fc.Forecast * np.exp(lo)
    fc["Upper80"] = fc.Forecast * np.exp(hi)

    actual = w.assign(Scenario="Actual", Lower80=np.nan, Upper80=np.nan)
    bt_out = bt[["WeekStart", "RegionKey", "Forecast"]].rename(columns={"Forecast": "Parcels"}) \
        .assign(Scenario="Backtest", Lower80=np.nan, Upper80=np.nan)
    fc_out = fc.rename(columns={"Forecast": "Parcels"})[["WeekStart", "RegionKey", "Parcels", "Lower80", "Upper80"]] \
        .assign(Scenario="Forecast")
    out = pd.concat([actual, bt_out, fc_out], ignore_index=True)
    out["Parcels"] = out.Parcels.round(0)
    out["Lower80"] = out.Lower80.round(0)
    out["Upper80"] = out.Upper80.round(0)
    out["WeekStartKey"] = out.WeekStart.dt.strftime("%Y%m%d").astype(int)
    out[["WeekStartKey", "RegionKey", "Scenario", "Parcels", "Lower80", "Upper80"]] \
        .to_csv(DATA / "fact_forecast.csv", index=False)
    print(fc.groupby("WeekStart")[["Forecast", "Lower80", "Upper80"]].sum().round(0))


if __name__ == "__main__":
    main()
