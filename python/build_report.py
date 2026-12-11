"""
Writes the Power BI report in PBIR format (one JSON file per page and per visual).

Output: pbip/ParcelNetwork.Report/ and pbip/ParcelNetwork.pbip
Run from the repo root:  python python/build_report.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PBIP = ROOT / "pbip"
REP = PBIP / "ParcelNetwork.Report"
DEF = REP / "definition"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VC_SCHEMA = f"{SCHEMA}/visualContainer/2.7.0/schema.json"

W, H = 1280, 720
NAVY, TEAL, AMBER, INK, MUTED, LINE, PAGE_BG = "#0B1F33", "#0F766E", "#C98A00", "#1F2A37", "#5B6B7F", "#DDE3EA", "#F3F5F8"

PAGES = [
    # id, display name, nav label
    ("home", "Home", "Home"),
    ("network", "Network Performance", "Network"),
    ("depots", "Depots & Capacity", "Depots"),
    ("customers", "Customers & Services", "Customers"),
    ("carriers", "Carrier Quality", "Carriers"),
    ("sourcing", "Fleet Sourcing: Make vs Buy", "Make vs Buy"),
    ("forecast", "Peak Forecast", "Forecast"),
]
YEAR2 = "Year 2 (Dec 25 - Nov 26)"


# ----------------------------------------------------------------------------------------------
# expression helpers
# ----------------------------------------------------------------------------------------------
def lit(v):
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, int):
        s = f"{v}L"
    elif isinstance(v, float):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def num(v):  # double literal for font sizes etc.
    return {"expr": {"Literal": {"Value": f"{v}D"}}}


def color(hex_):
    return {"solid": {"color": lit(hex_)}}


def measure(name, entity="KPI"):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": name}}


def column(entity, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": name}}


def proj(field, display=None):
    k = "Measure" if "Measure" in field else "Column"
    ent = field[k]["Expression"]["SourceRef"]["Entity"]
    prop = field[k]["Property"]
    p = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        p["displayName"] = display
    return p


def ref(field):
    k = "Measure" if "Measure" in field else "Column"
    return f'{field[k]["Expression"]["SourceRef"]["Entity"]}.{field[k]["Property"]}'


def vid(page, name):
    return hashlib.md5(f"{page}/{name}".encode()).hexdigest()[:20]


def container(title=None, bg="#FFFFFF", border=True, shadow=False, padding=8):
    o = {
        "background": [{"properties": {"show": lit(True), "color": color(bg), "transparency": num(0)}}],
        "border": [{"properties": {"show": lit(border), "color": color(LINE), "radius": num(8)}}],
        "dropShadow": [{"properties": {"show": lit(shadow)}}],
        "padding": [{"properties": {"top": num(padding), "bottom": num(padding), "left": num(padding + 2),
                                    "right": num(padding + 2)}}],
    }
    if title:
        o["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(INK),
                                      "fontSize": num(11), "fontFamily": lit("Segoe UI Semibold")}}]
    else:
        o["title"] = [{"properties": {"show": lit(False)}}]
    return o


# ----------------------------------------------------------------------------------------------
# visual builders: each returns the visual.json dict
# ----------------------------------------------------------------------------------------------
class Page:
    def __init__(self, pid, display):
        self.pid, self.display = pid, display
        self.visuals: list[dict] = []
        self.filters: list[dict] = []
        self.z = 0

    def add(self, name, vtype, x, y, w, h, query=None, objects=None, vco=None, filters=None, extra=None):
        self.z += 100
        v = {"$schema": VC_SCHEMA, "name": vid(self.pid, name),
             "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z},
             "visual": {"visualType": vtype}}
        if query:
            v["visual"]["query"] = query
        if objects:
            v["visual"]["objects"] = objects
        if vco:
            v["visual"]["visualContainerObjects"] = vco
        if extra:
            v["visual"].update(extra)
        v["visual"]["drillFilterOtherVisuals"] = True
        if filters:
            v["filterConfig"] = {"filters": filters}
        self.visuals.append(v)
        return v

    # ---- text
    def text(self, name, x, y, w, h, paragraphs, bg=None, border=False):
        """paragraphs: list of list of (text, size, colour, weight)"""
        paras = []
        for runs in paragraphs:
            tr = []
            for t, size, col, weight in runs:
                style = {"fontFamily": "Segoe UI", "fontSize": f"{size}pt", "color": col}
                if weight:
                    style["fontWeight"] = weight
                tr.append({"value": t, "textStyle": style})
            paras.append({"textRuns": tr})
        vco = container(bg=bg or "#FFFFFF", border=border, padding=4)
        if not bg:
            vco["background"] = [{"properties": {"show": lit(False)}}]
        return self.add(name, "textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]}, vco=vco)

    # ---- navigation button
    def button(self, name, x, y, w, h, label, target, fill, font, size=10, transparency=0, outline=None):
        # property layout copied from buttons saved by Power BI Desktop: "show" flags carry no
        # selector, state-specific formatting carries {"id": "default"} or {"id": "hover"}
        objects = {
            "icon": [{"properties": {"show": lit(False)}},
                     {"properties": {"shapeType": lit("blank")}, "selector": {"id": "default"}}],
            "text": [{"properties": {"show": lit(True)}},
                     {"properties": {"text": lit(label), "fontColor": color(font), "fontSize": num(size),
                                     "fontFamily": lit("Segoe UI Semibold"), "horizontalAlignment": lit("center")},
                      "selector": {"id": "default"}}],
            "fill": [{"properties": {"show": lit(True)}},
                     {"properties": {"fillColor": color(fill), "transparency": num(transparency)},
                      "selector": {"id": "default"}},
                     {"properties": {"fillColor": color(TEAL), "transparency": num(0)},
                      "selector": {"id": "hover"}}],
            "outline": [{"properties": {"show": lit(outline is not None)}}]
            + ([{"properties": {"lineColor": color(outline), "weight": num(1)}, "selector": {"id": "default"}}]
               if outline else []),
        }
        vco = {
            "title": [{"properties": {"show": lit(False)}}],
            "background": [{"properties": {"show": lit(False)}}],
            "border": [{"properties": {"show": lit(False)}}],
            "dropShadow": [{"properties": {"show": lit(False)}}],
            "visualLink": [{"properties": {"show": lit(True), "type": lit("PageNavigation"),
                                           "navigationSection": lit(target),
                                           "tooltip": lit(f"Go to {dict((p[0], p[1]) for p in PAGES)[target]}")}}],
        }
        v = self.add(name, "actionButton", x, y, w, h, objects=objects, vco=vco)
        v["howCreated"] = "InsertVisualButton"
        return v

    # ---- KPI card (classic card)
    def card(self, name, x, y, w, h, m, label=None, colour_measure=None, size=20):
        labels = {"fontSize": num(size), "fontFamily": lit("Segoe UI Semibold")}
        labels["color"] = ({"solid": {"color": {"expr": measure(colour_measure)}}} if colour_measure else color(NAVY))
        objects = {
            "labels": [{"properties": labels}],
            "categoryLabels": [{"properties": {"show": lit(True), "fontSize": num(9), "color": color(MUTED)}}],
        }
        q = {"queryState": {"Values": {"projections": [proj(measure(m), label)]}}}
        return self.add(name, "card", x, y, w, h, query=q, objects=objects, vco=container(padding=4))

    # ---- slicer
    def slicer(self, name, x, y, w, h, field, title, dropdown=True, single=False, default=None, sync=None):
        objects = {"data": [{"properties": {"mode": lit("Dropdown" if dropdown else "Basic")}}],
                   "selection": [{"properties": {"singleSelect": lit(single),
                                                 **({} if single else {"selectAllCheckboxEnabled": lit(True)})}}],
                   "header": [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(MUTED),
                                              "textSize": num(9)}}],
                   "items": [{"properties": {"textSize": num(10), "fontColor": color(INK)}}]}
        if default is not None:
            k = "Column"
            ent = field[k]["Expression"]["SourceRef"]["Entity"]
            vals = default if isinstance(default, list) else [default]
            objects["general"] = [{"properties": {"filter": {"filter": {
                "Version": 2, "From": [{"Name": "s", "Entity": ent, "Type": 0}],
                "Where": [{"Condition": {"In": {
                    "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}},
                                                "Property": field[k]["Property"]}}],
                    "Values": [[{"Literal": {"Value": v if isinstance(v, str) and v.endswith("L") and v[:-1].isdigit()
                                             else "'" + str(v).replace("'", "''") + "'"}}] for v in vals]}}}]}}}}]
        extra = {}
        if sync:
            extra["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        vco = container(padding=2)
        return self.add(name, "slicer", x, y, w, h, query={"queryState": {"Values": {"projections": [proj(field)]}}},
                        objects=objects, vco=vco, extra=extra)

    # ---- charts
    def chart(self, name, vtype, x, y, w, h, title, roles: dict, sort=None, objects=None, filters=None):
        qs = {role: {"projections": [proj(f) if not isinstance(f, tuple) else proj(*f) for f in fields]}
              for role, fields in roles.items()}
        q = {"queryState": qs}
        if sort:
            field, direction = sort
            q["sortDefinition"] = {"sort": [{"field": field, "direction": direction}], "isDefaultSort": True}
        return self.add(name, vtype, x, y, w, h, query=q, objects=objects, vco=container(title), filters=filters)


def series_colours(measures_and_colours):
    return [{"properties": {"fill": color(c)}, "selector": {"metadata": ref(measure(m))}}
            for m, c in measures_and_colours]


def line_styles(measures_and_styles):
    out = []
    for m, width, dash in measures_and_styles:
        props = {"strokeWidth": num(width)}
        if dash:
            props["strokeLineStyle"] = lit(dash)
        out.append({"properties": props, "selector": {"metadata": ref(measure(m))}})
    return out


def table_colour(metadata_field, colour_measure, prop="fontColor"):
    return {"properties": {prop: {"solid": {"color": {"expr": measure(colour_measure)}}}},
            "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": ref(metadata_field)}}


def categorical_filter(name, entity, prop, values):
    return {"name": name, "field": column(entity, prop), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "f", "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": prop}}],
                           "Values": [[{"Literal": {"Value": "'" + v + "'"}}] for v in values]}}}]},
            "howCreated": "User"}


def measure_filter(name, m, kind, value_literal):
    return {"name": name, "field": measure(m), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "k", "Entity": "KPI", "Type": 0}],
                       "Where": [{"Condition": {"Comparison": {
                           "ComparisonKind": kind,
                           "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "k"}}, "Property": m}},
                           "Right": {"Literal": {"Value": value_literal}}}}}]},
            "howCreated": "User"}


def date_filter_from(name, iso):
    return {"name": name, "field": column("Date", "Date"), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "d", "Entity": "Date", "Type": 0}],
                       "Where": [{"Condition": {"Comparison": {
                           "ComparisonKind": 2,
                           "Left": {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "Date"}},
                           "Right": {"Literal": {"Value": f"datetime'{iso}T00:00:00'"}}}}}]},
            "howCreated": "User"}


# ----------------------------------------------------------------------------------------------
# shared page furniture
# ----------------------------------------------------------------------------------------------
def header(p: Page, subtitle: str):
    p.text("hdr_band", 0, 0, W, 64, [[(" ", 6, NAVY, None)]], bg=NAVY)
    p.text("hdr_title", 16, 6, 520, 52, [
        [(p.display, 17, "#FFFFFF", "600")],
        [(subtitle, 9, "#B8C4D3", None)],
    ])
    x = 1264 - 98 * (len(PAGES))
    for pid, disp, label in PAGES:
        current = pid == p.pid
        p.button(f"nav_{pid}", x, 16, 92, 32, label, pid,
                 fill=TEAL if current else "#FFFFFF", font="#FFFFFF",
                 transparency=0 if current else 88, size=9)
        x += 98


def footer(p: Page, note: str):
    p.text("ftr", 16, 694, 1248, 22, [[(note, 8, MUTED, None)]])


def year_slicer(p, x, y, w=210):
    p.slicer("sl_year", x, y, w, 50, column("Date", "Network Year"), "Network year", single=False,
             default=YEAR2, sync="network_year")


def region_slicer(p, x, y, w=210):
    p.slicer("sl_region", x, y, w, 50, column("Region", "Region"), "Region", sync="region")


# ----------------------------------------------------------------------------------------------
# pages
# ----------------------------------------------------------------------------------------------
def page_home() -> Page:
    p = Page("home", "Home")
    p.text("hdr_band", 0, 0, W, 150, [[(" ", 6, NAVY, None)]], bg=NAVY)
    p.text("hero", 32, 18, 860, 120, [
        [("MERIDIAN PREMIUM PARCELS", 10, "#7FD1C3", "600")],
        [("Network Operations Intelligence", 26, "#FFFFFF", "600")],
        [("Service, cost, capacity and sourcing for a 30-depot UK premium parcel network. "
          "Two years of parcel-level data (1.6M parcels, Dec 2024 to Nov 2026).", 11, "#C9D3DF", None)],
    ])
    p.text("hero_tag", 930, 34, 320, 90, [
        [("Fictional company, synthetic data.", 9, "#C9D3DF", None)],
        [("Built with Python, SQL (DuckDB) and Power BI", 9, "#C9D3DF", None)],
        [("(TMDL semantic model, PBIR report).", 9, "#C9D3DF", None)],
    ])

    # KPI strip, latest network year
    kpis = [("Parcels", "Parcels (Year 2)", None), ("Parcels YoY %", "Volume growth YoY", None),
            ("On-Time Delivery %", "On-time delivery", "OTD Status Colour"),
            ("First-Attempt Delivery %", "First-attempt delivery", None),
            ("Contribution Margin %", "Contribution margin", None),
            ("Revenue at Risk", "Revenue at risk (12m)", None)]
    cw = (W - 32 - 5 * 12) / 6
    for i, (m, label, cm) in enumerate(kpis):
        p.card(f"kpi_{i}", 16 + i * (cw + 12), 166, cw, 84, m, label, colour_measure=cm, size=20)

    p.text("q_head", 16, 264, 600, 28, [[("Where do you want to go?", 13, INK, "600")]])
    tiles = [
        ("network", "Network Performance", "Is the network hitting its 95% on-time target, and what is causing the misses?"),
        ("depots", "Depots & Capacity", "Which depots run over fleet capacity, and where did service break down?"),
        ("customers", "Customers & Services", "Which accounts are at risk, and which services lose money?"),
        ("carriers", "Carrier Quality", "Are subcontractors really cheaper once failed deliveries are paid for?"),
        ("sourcing", "Fleet Sourcing: Make vs Buy", "Lease more vans or contract a carrier? A what-if cost model by region."),
        ("forecast", "Peak Forecast", "What volume is coming in the next 8 weeks, and how much will overflow?"),
    ]
    tw, th = (W - 32 - 2 * 16) / 3, 150
    for i, (pid, title, blurb) in enumerate(tiles):
        x = 16 + (i % 3) * (tw + 16)
        y = 298 + (i // 3) * (th + 16)
        p.text(f"tile_bg_{pid}", x, y, tw, th, [[(" ", 6, INK, None)]], bg="#FFFFFF", border=True)
        p.text(f"tile_txt_{pid}", x + 16, y + 12, tw - 32, 80, [
            [(title, 14, NAVY, "600")],
            [(blurb, 10, MUTED, None)],
        ])
        p.button(f"tile_btn_{pid}", x + 16, y + th - 50, 150, 36, "Open page  →", pid,
                 fill=NAVY, font="#FFFFFF", size=10)

    p.text("ftr", 16, 668, 1248, 44, [[(
        "Headline figures show Network Year 2 (Dec 2025 to Nov 2026). Revenue at risk = last-12-month revenue of "
        "accounts (300+ parcels in 90 days) running 3 pts below benchmark OTD or down more than 10% year on year. "
        "Regional managers see only their regions (dynamic row-level security).", 8, MUTED, None)]])
    p.filters.append(categorical_filter("pf_year", "Date", "Network Year", [YEAR2]))
    return p


def page_network() -> Page:
    p = Page("network", "Network Performance")
    header(p, "Service quality and volume against the 95% OTD target")
    year_slicer(p, 16, 76)
    region_slicer(p, 236, 76)
    p.slicer("sl_family", 456, 76, 210, 50, column("Service", "Service Family"), "Service family")

    kpis = [("Parcels", None, None), ("On-Time Delivery %", None, "OTD Status Colour"),
            ("OTD vs Target (pts)", "OTD vs 95% target", "OTD Status Colour"),
            ("First-Attempt Delivery %", None, None), ("Timed Window Hit %", None, None),
            ("Damaged per 10k", None, None)]
    cx, cw = 680, (W - 680 - 16 - 5 * 8) / 6
    for i, (m, label, cm) in enumerate(kpis):
        p.card(f"kpi_{i}", cx + i * (cw + 8), 76, cw, 64, m, label, colour_measure=cm, size=15)

    p.chart("otd_trend", "lineChart", 16, 150, 760, 250, "On-time delivery by week vs target",
            {"Category": [column("Date", "Week Start")],
             "Y": [measure("On-Time Delivery %"), measure("OTD Target %")]},
            objects={"dataPoint": series_colours([("On-Time Delivery %", TEAL), ("OTD Target %", AMBER)]),
                     "lineStyles": line_styles([("On-Time Delivery %", 2, None), ("OTD Target %", 1.5, "dashed")]),
                     "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p.chart("vol_sub", "lineClusteredColumnComboChart", 792, 150, 472, 250,
            "Monthly parcels and share sent to subcontractors",
            {"Category": [column("Date", "Month Year")], "Y": [measure("Parcels")],
             "Y2": [measure("Subcontract Share %")]},
            sort=(column("Date", "Month Year"), "Ascending"),
            objects={"dataPoint": series_colours([("Parcels", "#9FB3C8"), ("Subcontract Share %", "#C2410C")]),
                     "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p.chart("fail_reasons", "barChart", 16, 412, 470, 274, "Failed first attempts by reason",
            {"Category": [column("Failure Reason", "Failure Reason")], "Y": [measure("Failed First Attempts")]},
            sort=(measure("Failed First Attempts"), "Descending"),
            objects={"dataPoint": [{"properties": {"fill": color(NAVY)}}],
                     "labels": [{"properties": {"show": lit(True), "fontSize": num(8)}}]},
            filters=[{"name": "f_none", "field": column("Failure Reason", "Failure Reason"), "type": "Categorical",
                      "filter": {"Version": 2, "From": [{"Name": "f", "Entity": "Failure Reason", "Type": 0}],
                                 "Where": [{"Condition": {"Not": {"Expression": {"In": {
                                     "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}},
                                                                 "Property": "Failure Reason"}}],
                                     "Values": [[{"Literal": {"Value": "'None'"}}]]}}}}}]},
                      "howCreated": "User"}])
    p.chart("region_matrix", "pivotTable", 498, 412, 766, 274,
            "Region scorecard: this year vs last year (calculation group)",
            {"Rows": [column("Region", "Region")],
             "Columns": [column("Time Intelligence", "Time Calculation")],
             "Values": [measure("Parcels"), measure("On-Time Delivery %"), measure("Contribution Margin %")]},
            filters=[categorical_filter("f_ti", "Time Intelligence", "Time Calculation", ["Current", "YoY Change"])])
    footer(p, "OTD = delivered by the SLA due date at the first time of asking, undamaged. YoY Change on % measures is in "
              "percentage points. Year 1 has no prior year, so YoY is blank when only Year 1 is selected.")
    return p


def page_depots() -> Page:
    p = Page("depots", "Depots & Capacity")
    header(p, "In-house fleet capacity, overflow and depot-level service")
    year_slicer(p, 16, 76)
    region_slicer(p, 236, 76)
    kpis = [("Fleet Utilisation %", None), ("Demand vs Capacity %", None), ("Subcontract Share %", None),
            ("Overflow Day Share %", "Depot-days needing overflow"), ("Avg Daily Overflow", None),
            ("Avg In-House Vans", None)]
    cx, cw = 460, (W - 460 - 16 - 5 * 8) / 6
    for i, (m, label) in enumerate(kpis):
        p.card(f"kpi_{i}", cx + i * (cw + 8), 76, cw, 64, m, label, size=15)

    heat = p.chart("otd_heatmap", "pivotTable", 16, 150, 820, 300,
                   "Monthly OTD by depot (red = more than 5 pts below target)",
                   {"Rows": [column("Depot", "Depot")], "Columns": [column("Date", "Month Year")],
                    "Values": [measure("On-Time Delivery %")]})
    heat["visual"]["objects"] = {
        "values": [table_colour(measure("On-Time Delivery %"), "OTD Heat Colour", prop="backColor")],
        "columnHeaders": [{"properties": {"fontSize": num(8)}}],
        "rowHeaders": [{"properties": {"fontSize": num(8)}}],
        "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}],
    }
    p.chart("scatter", "scatterChart", 848, 150, 416, 300, "Demand vs fleet capacity drives OTD (one dot per depot)",
            {"Category": [column("Depot", "Depot")], "X": [measure("Demand vs Capacity %")],
             "Y": [measure("On-Time Delivery %")], "Size": [measure("Parcels")]},
            objects={"dataPoint": [{"properties": {"fill": color(TEAL)}}]})
    tbl = p.chart("depot_table", "tableEx", 16, 462, 820, 224, "Depot league table (worst OTD first)",
                  {"Values": [column("Depot", "Depot"), column("Region", "Region"), measure("Parcels"),
                              measure("On-Time Delivery %"), measure("First-Attempt Delivery %"),
                              measure("Demand vs Capacity %"), measure("Subcontract Share %"),
                              measure("Cost per Parcel")]},
                  sort=(measure("On-Time Delivery %"), "Ascending"))
    tbl["visual"]["objects"] = {"values": [table_colour(measure("On-Time Delivery %"), "OTD Heat Colour", "backColor")]}
    p.chart("cap_trend", "lineChart", 848, 462, 416, 224, "Weekly demand vs in-house capacity",
            {"Category": [column("Date", "Week Start")],
             "Y": [measure("Demand (Parcels Assigned)"), measure("In-House Capacity")]},
            objects={"dataPoint": series_colours([("Demand (Parcels Assigned)", "#C2410C"), ("In-House Capacity", NAVY)]),
                     "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    footer(p, "Capacity = in-house vans x 55 stops per van-day. Demand above capacity is carried by subcontractors. "
              "Birmingham Central's March-April 2026 dip lines up with a sortation upgrade (missorts rose from 0.4% to 5-6% of parcels).")
    return p


def page_customers() -> Page:
    p = Page("customers", "Customers & Services")
    header(p, "Account health, revenue concentration and service profitability")
    year_slicer(p, 16, 76)
    region_slicer(p, 236, 76)
    kpis = [("Active Customers", None), ("Revenue", None), ("Revenue YoY %", None),
            ("Top 10 Customer Revenue Share", "Top-10 revenue share"), ("At-Risk Accounts", None),
            ("Revenue at Risk", None)]
    cx, cw = 460, (W - 460 - 16 - 5 * 8) / 6
    for i, (m, label) in enumerate(kpis):
        p.card(f"kpi_{i}", cx + i * (cw + 8), 76, cw, 64, m, label, size=15)
    risk = p.chart("risk_table", "tableEx", 16, 150, 1248, 236,
                   "Accounts to call this week: last-90-day service or volume trending the wrong way",
                   {"Values": [column("Customer", "Customer"), column("Customer", "Account Tier"),
                               column("Customer", "Sector"), column("Customer", "Account Manager"),
                               measure("Revenue L12M"), measure("OTD L90D"), measure("Volume Change L90D YoY %"),
                               measure("At-Risk Reason")]},
                   sort=(measure("Revenue L12M"), "Descending"),
                   filters=[measure_filter("f_risk", "Is At Risk", 0, "1L")])
    risk["visual"]["objects"] = {"values": [table_colour(measure("OTD L90D"), "OTD Heat Colour", "backColor")]}
    p.chart("svc_margin", "barChart", 16, 398, 620, 288, "Contribution margin by service (B2B products lose money)",
            {"Category": [column("Service", "Service")], "Y": [measure("Contribution Margin %")]},
            sort=(measure("Contribution Margin %"), "Descending"),
            objects={"dataPoint": [{"properties": {"fill": color(NAVY)}}],
                     "labels": [{"properties": {"show": lit(True), "fontSize": num(8)}}]})
    p.chart("sector_rev", "clusteredColumnChart", 648, 398, 616, 288, "Revenue and revenue per parcel by sector",
            {"Category": [column("Customer", "Sector")], "Y": [measure("Revenue")]},
            sort=(measure("Revenue"), "Descending"),
            objects={"dataPoint": [{"properties": {"fill": color(TEAL)}}],
                     "labels": [{"properties": {"show": lit(True), "fontSize": num(8)}}]})
    footer(p, "Risk flags use fixed windows relative to the last data date (30 Nov 2026) and ignore the year slicer, "
              "so the list does not change when you browse history.")
    return p


def page_carriers() -> Page:
    p = Page("carriers", "Carrier Quality")
    header(p, "In-house fleet vs subcontractors: headline price vs real cost")
    year_slicer(p, 16, 76)
    region_slicer(p, 236, 76)
    kpis = [("In-House OTD %", None), ("Subcontract OTD %", None), ("Subcontract OTD Gap (pts)", "Subcontract gap"),
            ("Subcontract Parcels", None), ("Cost of Poor Quality", None), ("CoPQ % of Revenue", None)]
    cx, cw = 460, (W - 460 - 16 - 5 * 8) / 6
    for i, (m, label) in enumerate(kpis):
        p.card(f"kpi_{i}", cx + i * (cw + 8), 76, cw, 64, m, label, size=15)
    p.chart("carrier_table", "tableEx", 16, 150, 1248, 200, "Carrier scorecard",
            {"Values": [column("Carrier", "Carrier"), column("Carrier", "Carrier Type"), measure("Parcels"),
                        measure("On-Time Delivery %"), measure("First-Attempt Delivery %"), measure("Damaged per 10k"),
                        measure("Delivery Cost per Parcel"), measure("Cost per Parcel"),
                        measure("Cost per On-Time Delivery")]},
            sort=(measure("Cost per On-Time Delivery"), "Ascending"))
    p.chart("unit_cost", "clusteredBarChart", 16, 362, 620, 324,
            "Headline cost per parcel vs cost per on-time delivery",
            {"Category": [column("Carrier", "Carrier")],
             "Y": [measure("Delivery Cost per Parcel"), measure("Cost per On-Time Delivery")]},
            sort=(measure("Cost per On-Time Delivery"), "Ascending"),
            objects={"dataPoint": series_colours([("Delivery Cost per Parcel", "#9FB3C8"),
                                                  ("Cost per On-Time Delivery", NAVY)]),
                     "labels": [{"properties": {"show": lit(True), "fontSize": num(8)}}],
                     "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p.chart("otd_by_type", "lineChart", 648, 362, 616, 324, "Monthly OTD: in-house vs subcontract",
            {"Category": [column("Date", "Month Year")],
             "Y": [measure("In-House OTD %"), measure("Subcontract OTD %"), measure("OTD Target %")]},
            sort=(column("Date", "Month Year"), "Ascending"),
            objects={"dataPoint": series_colours([("In-House OTD %", TEAL), ("Subcontract OTD %", "#C2410C"),
                                                  ("OTD Target %", AMBER)]),
                     "lineStyles": line_styles([("OTD Target %", 1.5, "dashed")]),
                     "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    footer(p, "Delivery cost per parcel = drop + trunking/hub cost. Cost to serve adds rework, claims and SLA credits. "
              "Cost per on-time delivery divides cost to serve by parcels that actually met the SLA.")
    return p


def page_sourcing() -> Page:
    p = Page("sourcing", "Fleet Sourcing: Make vs Buy")
    header(p, "Lease more in-house vans (MAKE) or contract a subcontractor (BUY)?")
    p.slicer("sl_region_one", 16, 76, 230, 50, column("Region", "Region"), "Region (pick one)", single=True,
             default="London")
    p.slicer("sl_vol", 256, 76, 170, 50, column("Additional Daily Parcels", "Additional Daily Parcels"),
             "Extra parcels per day", single=True, default="120L")
    p.slicer("sl_horizon", 436, 76, 220, 50, column("Contract Horizon", "Horizon"), "Horizon", single=True,
             default="Half year (26 weeks)")
    p.slicer("sl_van", 666, 76, 190, 50, column("Fleet Cost Estimates", "Van Type"), "Van type", single=True,
             default="Diesel LWB Van")
    p.card("summary", 868, 76, 396, 50, "Scenario Summary", " ", size=10)

    p.card("reco", 16, 138, 520, 92, "Sourcing Recommendation", "Recommendation", size=18)
    kpis = [("Make Full Cost", "MAKE: total cost"), ("Buy Full Cost", "BUY: best quote, quality-adjusted"),
            ("Cost Avoidance", None), ("Extra Vans Required", None)]
    cw = (W - 548 - 16 - 3 * 8) / 4
    for i, (m, label) in enumerate(kpis):
        p.card(f"kpi_{i}", 548 + i * (cw + 8), 138, cw, 92, m, label, size=18)

    p.chart("cost_curve", "lineChart", 16, 242, 760, 300,
            "Cost curve: MAKE vs BUY across daily volumes (steps = each extra van)",
            {"Category": [column("Volume Curve", "Daily Parcels")],
             "Y": [measure("Make Full Cost"), measure("Buy Full Cost")]},
            sort=(column("Volume Curve", "Daily Parcels"), "Ascending"),
            objects={"dataPoint": series_colours([("Make Full Cost", NAVY), ("Buy Full Cost", "#C2410C")]),
                     "lineStyles": line_styles([("Make Full Cost", 2.5, None), ("Buy Full Cost", 2.5, None)]),
                     "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}],
                     "categoryAxis": [{"properties": {"axisType": lit("Categorical")}}]})
    side = [("Baseline Spare Capacity", "Spare in-house stops/day (last 13 wks)"),
            ("Make Break-even Volume", "MAKE wins from (parcels/day)"),
            ("Forecast Peak Daily Overflow", "Forecast peak overflow/day"),
            ("Baseline In-House FADR", "In-house first-attempt rate")]
    for i, (m, label) in enumerate(side):
        p.card(f"side_{i}", 788 + (i % 2) * 242, 242 + (i // 2) * 84, 234, 76, m, label, size=16)
    p.chart("quotes", "tableEx", 788, 410, 476, 132, "Subcontract quotes for the selected region",
            {"Values": [column("Carrier", "Carrier"), column("Carrier Rate Cards", "Quote ID"),
                        column("Carrier Rate Cards", "Min Daily Volume"), column("Carrier Rate Cards", "Rate per Drop"),
                        column("Carrier Rate Cards", "Onboarding Fee")]})
    p.text("method", 16, 554, 1248, 132, [
        [("How the model decides", 11, INK, "600")],
        [("MAKE uses spare in-house capacity first (marginal cost only), then leases whole vans: van-day cost x horizon "
          "x (1 + depot overhead) + onboarding per van + fuel per stop. BUY takes every subcontract quote in the region "
          "whose minimum daily volume the scenario meets and costs it as onboarding fee + rate per drop. Both sides add "
          "the cost of failed first attempts (£2.10 each) using each carrier's measured first-attempt rate over the last "
          "12 months, so a cheap but unreliable carrier is priced honestly. Short horizons favour BUY because van "
          "onboarding never pays back; year-round volume favours MAKE.", 9, MUTED, None)],
        [("Rebuilt from a manufacturing make-vs-buy case study. Defects fixed on the way: a supplier-name mismatch "
          "that blanked one supplier's yield, a cost curve that ignored yield, an unused overhead rate, and duplicated "
          "formulas that disagreed.", 9, MUTED, None)],
    ], bg="#FFFFFF", border=True)
    return p


def page_forecast() -> Page:
    p = Page("forecast", "Peak Forecast")
    header(p, "8-week volume outlook with an honest backtest")
    region_slicer(p, 16, 76)
    kpis = [("Backtest MAPE", "Backtest error (MAPE)"), ("Forecast Peak Daily Parcels", "Peak-week daily parcels"),
            ("Current Daily Capacity", "In-house capacity/day"), ("Forecast Peak Daily Overflow", "Peak overflow/day")]
    cx, cw = 240, (W - 240 - 16 - 3 * 8) / 4
    for i, (m, label) in enumerate(kpis):
        p.card(f"kpi_{i}", cx + i * (cw + 8), 76, cw, 64, m, label, size=16)
    p.chart("fc_chart", "lineChart", 16, 150, 1248, 330,
            "Weekly parcels: actual, backtest and forecast with 80% interval",
            {"Category": [column("Date", "Week Start")],
             "Y": [measure("Actual Weekly Parcels"), measure("Backtest Parcels"), measure("Forecast Parcels"),
                   measure("Forecast Lower 80"), measure("Forecast Upper 80")]},
            objects={"dataPoint": series_colours([("Actual Weekly Parcels", NAVY), ("Backtest Parcels", "#8A99AD"),
                                                  ("Forecast Parcels", TEAL), ("Forecast Lower 80", "#7FD1C3"),
                                                  ("Forecast Upper 80", "#7FD1C3")]),
                     "lineStyles": line_styles([("Actual Weekly Parcels", 2.5, None), ("Backtest Parcels", 2, "dashed"),
                                                ("Forecast Parcels", 2.5, None), ("Forecast Lower 80", 1, "dotted"),
                                                ("Forecast Upper 80", 1, "dotted")]),
                     "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]},
            filters=[date_filter_from("f_from", "2026-05-04")])
    p.chart("fc_region", "tableEx", 16, 492, 860, 194, "Where the peak will overflow",
            {"Values": [column("Region", "Region"), measure("Forecast Peak Daily Parcels"),
                        measure("Current Daily Capacity"), measure("Forecast Peak Daily Overflow"),
                        measure("Backtest MAPE")]},
            sort=(measure("Forecast Peak Daily Overflow"), "Descending"))
    p.text("fc_note", 888, 492, 376, 140, [
        [("Method", 11, INK, "600")],
        [("Seasonal naive x growth: each forecast week = the same ISO week last year x the trailing 13-week "
          "year-on-year growth. The 80% band comes from the backtest's own errors. Simple on purpose: an operations "
          "manager can check it on a calculator.", 9, MUTED, None)],
    ], bg="#FFFFFF", border=True)
    p.button("to_sourcing", 888, 642, 376, 44, "Size the overflow in Make vs Buy  →", "sourcing",
             fill=NAVY, font="#FFFFFF", size=11)
    return p


# ----------------------------------------------------------------------------------------------
# writers
# ----------------------------------------------------------------------------------------------
THEME = {
    "name": "Meridian",
    "dataColors": [NAVY, TEAL, "#C2410C", AMBER, "#5B6B7F", "#7FD1C3", "#9FB3C8", "#6D28D9"],
    "background": "#FFFFFF", "foreground": INK, "tableAccent": TEAL,
    "good": "#1B7F5B", "neutral": AMBER, "bad": "#C2410C",
    "textClasses": {
        "callout": {"fontSize": 20, "fontFace": "Segoe UI Semibold", "color": NAVY},
        "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": INK},
        "header": {"fontSize": 10, "fontFace": "Segoe UI Semibold", "color": INK},
        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": MUTED},
    },
    "visualStyles": {
        "page": {"*": {"background": [{"color": {"solid": {"color": PAGE_BG}}, "transparency": 0}],
                       "outspace": [{"color": {"solid": {"color": PAGE_BG}}}]}},
        "*": {"*": {"background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                    "border": [{"show": True, "color": {"solid": {"color": LINE}}, "radius": 8}],
                    "dropShadow": [{"show": False}],
                    "visualHeader": [{"show": False}]}},
        "tableEx": {"*": {"grid": [{"gridHorizontal": True, "gridHorizontalColor": {"solid": {"color": "#EEF1F5"}},
                                    "rowPadding": 3}],
                          "columnHeaders": [{"fontSize": 9, "fontColor": {"solid": {"color": NAVY}},
                                             "backColor": {"solid": {"color": "#EEF2F6"}}}],
                          "values": [{"fontSize": 9}]}},
        "pivotTable": {"*": {"columnHeaders": [{"fontSize": 9, "fontColor": {"solid": {"color": NAVY}},
                                                "backColor": {"solid": {"color": "#EEF2F6"}}}],
                             "values": [{"fontSize": 9}]}},
    },
}


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    if REP.exists():
        shutil.rmtree(REP)
    pages = [page_home(), page_network(), page_depots(), page_customers(), page_carriers(), page_sourcing(),
             page_forecast()]

    dump(REP / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../ParcelNetwork.SemanticModel"}}})
    dump(REP / ".platform", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": "ParcelNetwork"},
        "config": {"version": "2.0", "logicalId": "6f1d9a52-3c1e-4c55-9a43-6b0c2f5d8e21"}})
    dump(DEF / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    dump(DEF / "report.json", {
        "$schema": f"{SCHEMA}/report/3.0.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": {"visual": "1.8.95", "report": "2.0.95",
                                                                        "page": "1.3.95"}, "type": "SharedResources"},
            "customTheme": {"name": "Meridian.json", "reportVersionAtImport": {"visual": "2.1.0", "report": "2.1.0",
                                                                               "page": "2.0.0"},
                            "type": "RegisteredResources"}},
        "filterConfig": {"filters": []},
        "objects": {"outspacePane": [{"properties": {"expanded": lit(False)}}]},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "Meridian.json", "path": "Meridian.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
    base = REP / "StaticResources" / "SharedResources" / "BaseThemes"
    base.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "assets" / "CY24SU10.json", base / "CY24SU10.json")
    dump(REP / "StaticResources" / "RegisteredResources" / "Meridian.json", THEME)

    dump(DEF / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                        "pageOrder": [p.pid for p in pages], "activePageName": "home"})
    for p in pages:
        page = {"$schema": f"{SCHEMA}/page/2.0.0/schema.json", "name": p.pid, "displayName": p.display,
                "displayOption": "FitToPage", "height": H, "width": W}
        if p.filters:
            page["filterConfig"] = {"filters": p.filters}
        dump(DEF / "pages" / p.pid / "page.json", page)
        for v in p.visuals:
            dump(DEF / "pages" / p.pid / "visuals" / v["name"] / "visual.json", v)

    dump(PBIP / "ParcelNetwork.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": "ParcelNetwork.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    (PBIP / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    print(f"report written: {len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals")


if __name__ == "__main__":
    main()
