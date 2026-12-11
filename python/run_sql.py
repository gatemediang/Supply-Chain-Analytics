"""
Builds the DuckDB star schema, runs the data-quality gate, the KPI reconciliation and the
insight queries, and writes results to docs/. Run from the repo root:

    python python/run_sql.py
"""
from pathlib import Path
import re
import sys

import duckdb

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"
DOCS = ROOT / "docs"


def main() -> int:
    (DOCS / "insights").mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ROOT / "data" / "parcel_network.duckdb"))
    import os
    os.chdir(ROOT)
    con.execute((SQL / "01_star_schema.sql").read_text())

    dq = con.sql((SQL / "02_data_quality_checks.sql").read_text()).df()
    dq.to_csv(DOCS / "data_quality_results.csv", index=False)
    print(dq.to_string(index=False))
    if (dq.result == "FAIL").any():
        print("\nData quality gate FAILED - stop here.")
        return 1

    rec = con.sql((SQL / "03_kpi_reconciliation.sql").read_text()).df()
    rec.to_csv(DOCS / "kpi_reconciliation.csv", index=False)
    print("\n", rec.to_string(index=False))

    text = (SQL / "04_insight_queries.sql").read_text()
    for name, body in re.findall(r"-- @(\w+)\n(.*?)(?=\n-- @|\Z)", text, flags=re.S):
        df = con.sql(body.strip().rstrip(";")).df()
        df.to_csv(DOCS / "insights" / f"{name}.csv", index=False)
        print(f"\n## {name}\n", df.head(15).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
