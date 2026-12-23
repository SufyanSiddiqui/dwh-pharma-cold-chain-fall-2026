"""Generate the IIC Power BI project (bi/powerbi/iic_pbip): TMDL model + 2-page PBIR report.

Built in the format of the hand-tuned IER project (bi/powerbi/ier_pbip), like the TCI one: same schema
versions, report settings, theme, margins, gaps, card / slicer / chart objects and row positions. The model
reads the gold.powerbi.iic_* views (sql/gold/powerbi/04_iic_powerbi_views.sql) as Parquet files, which
phase4_master writes to D:\\pharma-bi\\iic. Once the project is edited in Power BI Desktop this script
refuses to overwrite it.

Business question: which warehouse x medicine positions need an order, a transfer or a hold today,
and how much stock is short, stuck or at risk?
"""
import json, re, shutil, uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "bi" / "powerbi" / "iic_pbip"
IER = REPO / "bi" / "powerbi" / "ier_pbip"
NS = uuid.UUID("9a4e7c21-5d3b-4b8f-a1c6-3f2e8d7b0c54")
T = "\t"


def gid(name):
    return str(uuid.uuid5(NS, name))


def q(name):  # TMDL object name quoting
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


# ----------------------------------------------------------------------------- semantic model
I, D, S, DT = "int64", "double", "string", "dateTime"
MT = {I: "Int64.Type", D: "type number", S: "type text", DT: "type datetime"}
KEY = ("none", True, None)  # surrogate keys: hidden, never summed


def num(c, fmt="#,0"):
    return (c, I, "sum", False, fmt)


def text(c):
    return (c, S, "none", False, None)


def day(c):
    return (c, DT, "none", False, "d mmm yyyy")


# Power BI table: (view, [(column, dataType, summarizeBy, hidden, formatString)])
def dbl(c, fmt="#,0.0", summ="sum"):
    return (c, D, summ, False, fmt)


# Power BI table: (view, [(column, dataType, summarizeBy, hidden, formatString)])
TABLES = {
    "Position": ("iic_position", [
        ("DateKey", I, *KEY), ("WarehouseKey", I, *KEY), ("MedicineKey", I, *KEY),
        text("Action"), ("ActionPriority", I, *KEY), text("StockBand"), text("HospitalPressure"),
        num("ClosingPacks"), num("AvailablePacks"), num("ShippedPacks"), num("ReceivedPacks"),
        dbl("AvgDailyDemandPacks", summ="none"), dbl("SalesTrendIndex", "0.00", "none"),
        dbl("ForecastDailyDemandPacks", summ="none"), num("HospitalUnfulfilledPacks"),
        dbl("DaysOfSupply", summ="none"), dbl("LeadTimeDays", summ="none"),
        num("SafetyStockPacks"), num("ReorderPointPacks"), num("RecommendedOrderPacks"),
        num("NearExpiryPacks"), num("ShortShelfLifePacks"), num("ColdChainExposedPacks"),
        dbl("StockValueUSD", "$#,0"), dbl("AtRiskValueUSD", "$#,0"), dbl("ExcessValueUSD", "$#,0"),
        ("HasDemand", I, *KEY), ("BelowReorderPoint", I, *KEY)]),
    "Demand": ("iic_demand_month", [
        ("DateKey", I, *KEY), ("MedicineKey", I, *KEY), num("OutboundPacks"), num("PharmacySoldPacks"),
        num("HospitalForecastPacks"), num("HospitalUnfulfilledPacks")]),
    "Date": ("iic_date", [
        ("DateKey", I, *KEY), day("FullDate"), ("MonthStartDate", DT, "none", False, "mmm yyyy"),
        text("YearMonth"), text("YearQuarter"), ("MonthNum", I, *KEY), text("MonthName"),
        ("Year", I, "none", False, "0"), text("IsMonthEnd")]),
    "Warehouse": ("iic_warehouse", [
        ("WarehouseKey", I, *KEY), text("Warehouse"), text("City"), text("State"), text("Region")]),
    "Medicine": ("iic_medicine", [
        ("MedicineKey", I, *KEY), text("Medicine"), text("TherapeuticClass"), text("DiseaseCategory"),
        text("StorageType"), ("SafetyStockDays", I, "none", False, "0"), ("ReorderReviewCycleDays", I, "none", False, "0")]),
}
SORT_BY = {("Date", "MonthName"): "MonthNum", ("Position", "Action"): "ActionPriority"}

# 2 facts x conformed dimensions = 5 relationships (demand has no warehouse)
RELATIONSHIPS = [
    ("Position", "DateKey", "Date", "DateKey"), ("Position", "WarehouseKey", "Warehouse", "WarehouseKey"),
    ("Position", "MedicineKey", "Medicine", "MedicineKey"),
    ("Demand", "DateKey", "Date", "DateKey"), ("Demand", "MedicineKey", "Medicine", "MedicineKey"),
]

RED, GREEN, NEUTRAL = "#B42318", "#067647", "#5B7083"
# stock is semi-additive: every stock measure reads the last snapshot day in the filter context
K = "VAR k = [Last Position Day]\n"
AT_K = "Position[DateKey] = k"
LAST_MONTH = """VAR d = [Positions As Of]
VAR m = DATE ( YEAR ( d ), MONTH ( d ), 1 )
VAR pm = EDATE ( m, -1 )
VAR lm = CALCULATE ( [{measure}], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
VAR prev = CALCULATE ( [{measure}], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = pm )"""


def change_text(measure, scale, fmt, unit):
    return (LAST_MONTH.format(measure=measure) + f"\nVAR chg = ( lm - prev ) * {scale}\n"
            f'RETURN IF ( ISBLANK ( lm ) || ISBLANK ( prev ), "No earlier month", IF ( chg < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( chg ), "{fmt}" ) & "{unit}" & " " & FORMAT ( m, "mmm" ) & " vs " & FORMAT ( pm, "mmm" ) )')


def status_color(measure, bad):
    return f'VAR v = [{measure}]\nRETURN IF ( ISBLANK ( v ), "{NEUTRAL}", IF ( {bad}, "{RED}", "{GREEN}" ) )'


def at_k(expr):
    return f"{K}RETURN CALCULATE ( {expr}, {AT_K} )"


# (name, DAX, formatString or None). 4 KPI measures, chart and table measures, then card text + colour.
MEASURES = [
    ("Last Position Day", "CALCULATE ( MAX ( Position[DateKey] ), REMOVEFILTERS ( Position[Action] ), REMOVEFILTERS ( Position[StockBand] ) )", "0"),
    ("Positions As Of", "CALCULATE ( MAX ( 'Date'[FullDate] ), Position )", "d mmm yyyy"),
    ("Below ROP %", f"{K}RETURN DIVIDE (\n    CALCULATE ( SUM ( Position[BelowReorderPoint] ), {AT_K} ),\n    CALCULATE ( SUM ( Position[HasDemand] ), {AT_K} ) )", "0.0%"),
    ("Days of Supply", f"{K}RETURN DIVIDE (\n    CALCULATE ( SUM ( Position[ClosingPacks] ), {AT_K} ),\n    CALCULATE ( SUM ( Position[AvgDailyDemandPacks] ), {AT_K} ) )", "0.0"),
    ("Stock at Risk", at_k("SUM ( Position[AtRiskValueUSD] )") + " + 0", "$#,0"),
    ("Excess %", f"{K}RETURN DIVIDE (\n    CALCULATE ( SUM ( Position[ExcessValueUSD] ), {AT_K} ),\n    CALCULATE ( SUM ( Position[StockValueUSD] ), {AT_K} ) )", "0.0%"),
    ("Positions", at_k("COUNTROWS ( Position )"), "#,0"),
    ("Stock Value", at_k("SUM ( Position[StockValueUSD] )"), "$#,0"),
    ("Closing Packs", at_k("SUM ( Position[ClosingPacks] )"), "#,0"),
    ("Reorder Point Packs", at_k("SUM ( Position[ReorderPointPacks] )"), "#,0"),
    ("Recommended Order Packs", at_k("SUM ( Position[RecommendedOrderPacks] )"), "#,0"),
    ("Lead Time Days", at_k("AVERAGE ( Position[LeadTimeDays] )"), "0.0"),
    ("Outbound Packs", "SUM ( Demand[OutboundPacks] )", "#,0"),
    ("Pharmacy Sold Packs", "SUM ( Demand[PharmacySoldPacks] )", "#,0"),
    ("Hospital Forecast Packs", "SUM ( Demand[HospitalForecastPacks] )", "#,0"),
    ("Below ROP Change Text", change_text("Below ROP %", 100, "0.0", " pts"), None),
    ("Days of Supply Change Text", change_text("Days of Supply", 1, "0.0", " days"), None),
    ("Stock at Risk Text", f"{K}VAR n = CALCULATE ( COUNTROWS ( Position ), {AT_K}, KEEPFILTERS ( Position[AtRiskValueUSD] > 0 ) ) + 0\n"
                           'RETURN FORMAT ( n, "#,0" ) & " positions with short-dated or exposed stock"', None),
    ("Excess Change Text", change_text("Excess %", 100, "0.0", " pts"), None),
    ("Below ROP Color", status_color("Below ROP %", "v > 0.10"), None),
    ("Days of Supply Color", status_color("Days of Supply", "v < 30 || v > 90"), None),
    ("Stock at Risk Color", status_color("Stock at Risk", "v > 50000"), None),
    ("Excess Color", status_color("Excess %", "v > 0.20"), None),
]


def table_tmdl(name, view, cols):
    out = [f"table {q(name)}", f"{T}lineageTag: {gid('t' + name)}", ""]
    for c, dt, summ, hidden, fmt in cols:
        out.append(f"{T}column {q(c)}")
        out.append(f"{T}{T}dataType: {dt}")
        if fmt:
            out.append(f"{T}{T}formatString: {fmt}")
        if hidden:
            out.append(f"{T}{T}isHidden")
        out.append(f"{T}{T}lineageTag: {gid('c' + name + c)}")
        out.append(f"{T}{T}summarizeBy: {summ}")
        out.append(f"{T}{T}sourceColumn: {c}")
        if (name, c) in SORT_BY:
            out.append(f"{T}{T}sortByColumn: {SORT_BY[(name, c)]}")
        out.append("")
    types = ", ".join(f'{{"{c}", {MT[dt]}}}' for c, dt, *_ in cols)
    out += [f"{T}partition {q(name)} = m", f"{T}{T}mode: import", f"{T}{T}source =",
            f"{T * 4}let",
            f"{T * 4}    Source = Parquet.Document(File.Contents(IICFolder & \"{view}.parquet\")),",
            f"{T * 4}    Typed = Table.TransformColumnTypes(Source, {{{types}}})",
            f"{T * 4}in",
            f"{T * 4}    Typed", ""]
    return "\n".join(out)


def measures_tmdl():
    out = ["table _Measures", f"{T}lineageTag: {gid('tMeasures')}", ""]
    for name, expr, fmt in MEASURES:
        lines = expr.split("\n")
        if len(lines) == 1:
            out.append(f"{T}measure {q(name)} = {expr}")
        else:
            out.append(f"{T}measure {q(name)} =")
            out += [T * 3 + line for line in lines]
        if fmt:
            out.append(f"{T}{T}formatString: {fmt}")
        out.append(f"{T}{T}lineageTag: {gid('m' + name)}")
        out.append("")
    out += [f"{T}column Placeholder", f"{T}{T}dataType: string", f"{T}{T}isHidden",
            f"{T}{T}lineageTag: {gid('cMeasuresPlaceholder')}", f"{T}{T}summarizeBy: none",
            f"{T}{T}sourceColumn: Placeholder", "",
            f"{T}partition _Measures = m", f"{T}{T}mode: import", f"{T}{T}source =",
            f"{T * 4}let",
            f"{T * 4}    Source = #table(type table [Placeholder = text], {{}})",
            f"{T * 4}in",
            f"{T * 4}    Source", ""]
    return "\n".join(out)


def write(path, text_):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text_, encoding="utf-8")


def write_json(path, obj):
    write(path, json.dumps(obj, indent=2, ensure_ascii=False))


def platform(kind):
    return {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": "IIC"},
            "config": {"version": "2.0", "logicalId": gid("platform" + kind)}}


def build_model(sm):
    d = sm / "definition"
    write_json(sm / ".platform", platform("SemanticModel"))
    shutil.copyfile(IER / "IER.SemanticModel" / "definition.pbism", sm / "definition.pbism")
    (sm / ".pbi").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(IER / "IER.SemanticModel" / ".pbi" / "editorSettings.json", sm / ".pbi" / "editorSettings.json")
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1606\n\n")
    names = ["_Measures", *TABLES]
    write(d / "model.tmdl", "\n".join([
        "model Model", f"{T}culture: en-US", f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
        f"{T}sourceQueryCulture: en-US", f"{T}dataAccessOptions", f"{T}{T}legacyRedirects",
        f"{T}{T}returnErrorValuesAsNull", "",
        "annotation PBI_QueryOrder = " + json.dumps([*names, "IICFolder"], separators=(",", ":")), "",
        'annotation PBI_ProTooling = ["DevMode"]', ""]
        + [f"ref table {q(t)}" for t in names] + ["", "ref cultureInfo en-US", ""]))
    write(d / "cultures" / "en-US.tmdl", "cultureInfo en-US\n\n")
    write(d / "expressions.tmdl",
          'expression IICFolder = "D:\\pharma-bi\\iic\\" '
          'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"{T}lineageTag: {gid('eIICFolder')}\n\n{T}annotation PBI_ResultType = Text\n\n")
    rels = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rels += [f"relationship {gid('r' + ft + fc)}", f"{T}fromColumn: {q(ft)}.{q(fc)}", f"{T}toColumn: {q(tt)}.{q(tc)}", ""]
    write(d / "relationships.tmdl", "\n".join(rels))
    for name, (view, cols) in TABLES.items():
        write(d / "tables" / f"{name}.tmdl", table_tmdl(name, view, cols))
    write(d / "tables" / "_Measures.tmdl", measures_tmdl())


# ----------------------------------------------------------------------------- report (PBIR), IER format
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
TEXT, MUTED, BORDER = "#1D2939", "#5B7083", "#D0D5DD"
# one meaning per colour on every visual: red = bad / act now, green = met / OK, each action keeps its colour
ACTION_COLOURS = [("Hold: cold-chain check", RED), ("Write-off risk", "#DC6803"), ("Transfer in", "#53B1FD"),
                  ("Order", "#1849A9"), ("Excess", "#98A2B3"), ("OK", GREEN)]
# demand sources: neutral hues that no action uses
DEMAND_COLOURS = [("Outbound Packs", "#1D2939"), ("Pharmacy Sold Packs", "#6941C6"), ("Hospital Forecast Packs", "#C11574")]


def lit(v):
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, (int, float)):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def meas(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}


def col(table, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def agg(table, name):  # implicit Sum
    return {"Aggregation": {"Expression": col(table, name), "Function": 0}}


def color(hexv):
    return {"solid": {"color": lit(hexv)}}


def mcolor(name):
    return {"solid": {"color": {"expr": meas(name)}}}


def proj(field, display=None, active=None):
    if "Measure" in field:
        ref = native = field["Measure"]["Property"]
        ref = f"_Measures.{ref}"
    elif "Aggregation" in field:
        c = field["Aggregation"]["Expression"]["Column"]
        ref = f"Sum({c['Expression']['SourceRef']['Entity']}.{c['Property']})"
        native = f"Sum of {c['Property']}"
    else:
        c = field["Column"]
        ref = f"{c['Expression']['SourceRef']['Entity']}.{c['Property']}"
        native = c["Property"]
    p = {"field": field, "queryRef": ref, "nativeQueryRef": native}
    if active:
        p["active"] = True
    if display:
        p["displayName"] = display
    return p


def props(**kw):
    return [{"properties": kw}]


def query(roles, sort=None):
    q_ = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
    if sort:
        field, direction = sort
        q_["sortDefinition"] = {"sort": [{"field": field, "direction": direction}], "isDefaultSort": True}
    return q_


BOX = {"border": props(show=lit(True), color=color(BORDER))}


def chart_box(text_):
    return {"title": props(show=lit(True), text=lit(text_), fontSize=lit(13), fontColor=color(TEXT),
                           bold=lit(True), titleWrap=lit(True)), **BOX}


def textbox(title_, subtitle):
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
        {"textRuns": [{"value": title_, "textStyle": {"fontWeight": "bold", "fontSize": "17pt", "color": "#1d2939"}}]},
        {"textRuns": [{"value": subtitle, "textStyle": {"fontSize": "10pt", "color": "#5b7083"}}]}]}}]}}


def as_of():
    v = {"visualType": "card", "query": {"queryState": {"Values": {"projections": [proj(meas("Positions As Of"), "Positions as of")]}}},
         "objects": {"labels": props(fontSize=lit(14), color=color(TEXT)),
                     "categoryLabels": props(show=lit(True), fontSize=lit(10), color=color(MUTED))}}
    c = {"background": props(show=lit(False)), "border": props(show=lit(False)),
         "visualHeader": props(show=lit(False)), "title": props(show=lit(False))}
    return v, c


def kpi(measure, label, subtitle, colour):
    v = {"visualType": "card", "query": {"queryState": {"Values": {"projections": [proj(meas(measure), label)]}}},
         "objects": {"labels": props(fontSize=lit(26), color=mcolor(colour)),
                     "categoryLabels": props(show=lit(True), fontSize=lit(10), color=color(MUTED))}}
    c = {**BOX, "title": props(show=lit(True), text={"expr": meas(subtitle)}, fontSize=lit(9),
                               fontColor=mcolor(colour), alignment=lit("center"))}
    return v, c


def slicer(field, mode, label, group):
    v = {"visualType": "slicer", "query": {"queryState": {"Values": {"projections": [proj(field, active=True)]}}},
         "objects": {"data": props(mode=lit(mode)), "general": [{"properties": {}}]},
         "syncGroup": {"groupName": group, "fieldChanges": True, "filterChanges": True}}
    return v, {"title": props(show=lit(True), text=lit(label), fontSize=lit(9))}


def button(label, link):
    default = {"id": "default"}
    v = {"visualType": "actionButton", "objects": {
        "text": [{"properties": {"show": lit(True)}},
                 {"properties": {"text": lit(label), "fontSize": lit(10), "fontColor": color(TEXT)}, "selector": default}],
        "icon": [{"properties": {"show": lit(False)}}],
        "fill": [{"properties": {"show": lit(True)}}, {"properties": {"fillColor": color("#FFFFFF")}, "selector": default}],
        "outline": [{"properties": {"show": lit(True)}}, {"properties": {"lineColor": color(BORDER)}, "selector": default}]},
        "drillFilterOtherVisuals": True}
    c = {"visualLink": props(show=lit(True), **link), "background": props(show=lit(False)), "border": props(show=lit(False))}
    return v, c


def series_color(table, column, value, hexv):
    return {"properties": {"fill": color(hexv)},
            "selector": {"data": [{"scopeId": {"Comparison": {
                "ComparisonKind": 0, "Left": col(table, column), "Right": {"Literal": {"Value": f"'{value}'"}}}}}]}}


LEGEND = props(show=lit(True), position=lit("Top"), fontSize=lit(10))


def bar_chart(category, measure, label, series=None, colours=None, tooltip=None):
    roles = {"Category": [proj(category, active=True)], "Y": [proj(meas(measure), label)]}
    if series:
        roles["Series"] = [proj(series)]
    if tooltip:
        roles["Tooltips"] = [proj(meas(tooltip[0]), tooltip[1])]
    return {"visualType": "barChart" if series else "clusteredBarChart",
            "query": query(roles, sort=(meas(measure), "Descending")),
            "objects": {"categoryAxis": props(fontSize=lit(10)), "valueAxis": props(start=lit(0), fontSize=lit(10)),
                        "legend": LEGEND if series else props(show=lit(False)),
                        "labels": props(show=lit(True), fontSize=lit(9)), "dataPoint": colours}}


def demand_line_chart():
    month = col("Date", "MonthStartDate")
    ys = [proj(meas(m), label) for m, label in [("Outbound Packs", "Warehouse outbound"),
                                                ("Pharmacy Sold Packs", "Pharmacy sales (sample)"),
                                                ("Hospital Forecast Packs", "Hospital forecast")]]
    colours = [{"properties": {"fill": color(h)}, "selector": {"metadata": f"_Measures.{m}"}} for m, h in DEMAND_COLOURS]
    return {"visualType": "lineChart",
            "query": query({"Category": [proj(month, "Month", active=True)], "Y": ys}, sort=(month, "Ascending")),
            "objects": {"categoryAxis": props(axisType=lit("Scalar"), fontSize=lit(10)),
                        "valueAxis": props(start=lit(0), fontSize=lit(10)), "legend": LEGEND,
                        "lineStyles": props(strokeWidth=lit(2)), "dataPoint": colours}}


def value_column_chart(action, action_cols):
    month = col("Date", "MonthStartDate")
    return {"visualType": "columnChart",
            "query": query({"Category": [proj(month, "Month", active=True)], "Series": [proj(action)],
                            "Y": [proj(meas("Stock Value"), "Stock value")]}, sort=(month, "Ascending")),
            "objects": {"categoryAxis": props(axisType=lit("Categorical"), fontSize=lit(10)),
                        "valueAxis": props(start=lit(0), fontSize=lit(10)), "legend": LEGEND, "dataPoint": action_cols}}




class Page:
    def __init__(self, name, display):
        self.name, self.display, self.visuals, self.z = name, display, [], 0

    def add(self, vname, x, y, w, h, visual, container=None, filters=None):
        self.z += 1000
        v = {"$schema": f"{SCHEMA}/visualContainer/2.15.0/schema.json", "name": vname,
             "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z},
             "visual": visual}
        if container:
            v["visual"]["visualContainerObjects"] = container
        if filters:
            v["filterConfig"] = {"filters": filters}
        self.visuals.append(v)

    def write(self, root):
        pd = root / "pages" / self.name
        write_json(pd / "page.json", {"$schema": f"{SCHEMA}/page/1.0.0/schema.json", "name": self.name,
                                      "displayName": self.display, "displayOption": "FitToPage",
                                      "height": 720, "width": 1280})
        for v in self.visuals:
            write_json(pd / "visuals" / v["name"] / "visual.json", v)



# positions as saved in the hand-tuned IER page (1280 x 720)
M = 15.906109768726267                       # left margin
RIGHT = 1264.3534691059717                   # right edge of the content
G = 12.068                                   # gap between cards and charts
Y_SLICER, H_SLICER = 77.93993786675871, 73.16810493614084
Y_KPI, H_KPI = 171.78598550224365, 87.48360372799446
Y_ROW1, H_ROW1 = 259.2695892302382, 236
Y_ROW2, H_ROW2 = 496.27062478425955, 216.32309285467724
HALF, X_RIGHT = 618, 644.1974456334138
TITLE = "Inventory Control: which positions need an order, a transfer or a hold today?"
SUBTITLE = ("Stock measures read the last day in the date range. Demand = 90-day outbound x the pharmacy sales trend. "
            "Warehouse and region do not filter the demand chart. Targets are our assumptions.")


def header(p, title_, subtitle):
    p.add("header", M, 6.362443907490507, 900.2858129099068, 71.5774939592682, textbox(title_, subtitle))
    v, c = as_of()
    p.add("asOf", 1043.4408008284431, 7.953054884363134, 221.09492578529512, 69.98688298239557, v, c)


def slicers(p):
    # the IER slicer slots: date range, region, warehouse, disease category
    for vname, field, mode, label, x, w in [
            ("slicerDate", col("Date", "FullDate"), "Between", "Date range", M, 279.9475319295823),
            ("slicerRegion", col("Warehouse", "Region"), "Dropdown", "Region", 308.5785295132896, 168.60476354849843),
            ("slicerWarehouse", col("Warehouse", "Warehouse"), "Dropdown", "Warehouse", 489.90818087676905, 219.5043148084225),
            ("slicerCategory", col("Medicine", "DiseaseCategory"), "Dropdown", "Disease category", 722.1373835001725, 219.5043148084225)]:
        v, c = slicer(field, mode, label, vname)
        p.add(vname, x, Y_SLICER, w, H_SLICER if vname != "slicerDate" else 69.98688298239557, v, c)


def build_report(rp):
    d = rp / "definition"
    write_json(rp / ".platform", platform("Report"))
    write_json(rp / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": "../IIC.SemanticModel"}}})
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(IER / "IER.Report" / "definition" / "version.json", d / "version.json")
    shutil.copyfile(IER / "IER.Report" / "definition" / "report.json", d / "report.json")  # theme + settings as tuned
    res = rp / "StaticResources" / "RegisteredResources"
    res.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(IER / "IER.Report" / "StaticResources" / "RegisteredResources" / "sdi_theme.json", res / "sdi_theme.json")

    # ---------------- page 1: monitor -> diagnose
    p = Page("overview", "Inventory Control")
    header(p, TITLE, SUBTITLE)
    slicers(p)
    v, c = button("Worklist →", {"type": lit("PageNavigation"), "navigationSection": lit("worklist")})
    p.add("btnWorklist", 1005.6, 97.02726958923023, 110, 34, v, c)
    v, c = button("Reset filters", {"type": lit("ClearAllSlicers")})
    p.add("btnReset", 1127.7431826026923, 97.02726958923023, 110, 34, v, c)

    kw = (RIGHT - M - 3 * G) / 4
    for i, args in enumerate([
            ("Below ROP %", "Positions below reorder point · target ≤ 10%", "Below ROP Change Text", "Below ROP Color"),
            ("Days of Supply", "Days of supply · target 30 to 90", "Days of Supply Change Text", "Days of Supply Color"),
            ("Stock at Risk", "Stock at risk · limit $50K", "Stock at Risk Text", "Stock at Risk Color"),
            ("Excess %", "Excess stock value · target ≤ 20%", "Excess Change Text", "Excess Color")]):
        v, c = kpi(*args)
        p.add(f"kpi{i}", M + i * (kw + G), Y_KPI, kw, H_KPI, v, c)

    action = col("Position", "Action")
    action_cols = [series_color("Position", "Action", a, h) for a, h in ACTION_COLOURS]
    p.add("barPositionsWarehouse", M, Y_ROW1, HALF, H_ROW1,
          bar_chart(col("Warehouse", "Warehouse"), "Positions", "Positions", series=action, colours=action_cols),
          chart_box("Positions by warehouse and action, last day in range"))
    dos_fill = [{"properties": {"fill": mcolor("Days of Supply Color")}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
    p.add("barDosCategory", X_RIGHT, Y_ROW1, HALF, H_ROW1,
          bar_chart(col("Medicine", "DiseaseCategory"), "Days of Supply", "Days of supply", colours=dos_fill,
                    tooltip=("Recommended Order Packs", "Packs to order")),
          chart_box("Days of supply by disease category (red = outside 30 to 90) · packs to order in the tooltip"))
    p.add("colValueMonth", M, Y_ROW2, HALF, H_ROW2, value_column_chart(action, action_cols),
          chart_box("Month-end stock value by action: how much is excess or at risk?"))
    p.add("lineDemandMonth", X_RIGHT, Y_ROW2, HALF, H_ROW2, demand_line_chart(),
          chart_box("Is the demand real? Outbound vs pharmacy sales vs hospital forecast, packs by month"))

    # ---------------- page 2: act (today's worklist)
    p2 = Page("worklist", "Replenishment Worklist")
    header(p2, "Worklist: what to hold, write off, transfer or order on the last day in range",
           "Same filters as the overview. Sorted by packs to order; holds and write-off risks carry stock at risk.")
    slicers(p2)
    v, c = button("← Overview", {"type": lit("PageNavigation"), "navigationSection": lit("overview")})
    p2.add("btnBack", 1005.6, 97.02726958923023, 110, 34, v, c)
    v, c = button("Reset filters", {"type": lit("ClearAllSlicers")})
    p2.add("btnReset", 1127.7431826026923, 97.02726958923023, 110, 34, v, c)
    columns = [proj(col("Warehouse", "Warehouse"), active=True), proj(col("Medicine", "Medicine")),
               proj(col("Medicine", "DiseaseCategory"), "Category"), proj(action), proj(col("Position", "StockBand"), "Stock band"),
               proj(meas("Closing Packs"), "Packs on hand"), proj(meas("Days of Supply"), "Days of supply"),
               proj(meas("Reorder Point Packs"), "Reorder point"), proj(meas("Lead Time Days"), "Lead time (days)"),
               proj(meas("Recommended Order Packs"), "Packs to order"), proj(meas("Stock at Risk"), "Stock at risk")]
    table = {"visualType": "tableEx",
             "query": query({"Values": columns}, sort=(meas("Recommended Order Packs"), "Descending")),
             "objects": {"columnHeaders": props(fontSize=lit(10), fontColor=color(TEXT), bold=lit(True)),
                         "values": props(fontSize=lit(10)), "total": props(totals=lit(True))}}
    to_act = {"name": "actionsOnly", "field": action, "type": "Categorical",
              "filter": {"Version": 2, "From": [{"Name": "p", "Entity": "Position", "Type": 0}],
                         "Where": [{"Condition": {"In": {
                             "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "p"}}, "Property": "Action"}}],
                             "Values": [[{"Literal": {"Value": f"'{a}'"}}] for a, _ in ACTION_COLOURS[:4]]}}}]}}
    p2.add("tableWorklist", M, Y_KPI, RIGHT - M, 712.6 - Y_KPI, table,
           chart_box("Positions to act on: hold, write-off risk, transfer in, order"), filters=[to_act])

    write_json(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                            "pageOrder": [p.name, p2.name], "activePageName": p.name})
    p.write(d)
    p2.write(d)


def main():
    if (OUT / "IIC.pbip").exists():
        raise SystemExit(f"{OUT} exists; once it is edited in Power BI Desktop it is maintained there. Not overwriting it.")
    build_model(OUT / "IIC.SemanticModel")
    build_report(OUT / "IIC.Report")
    write_json(OUT / "IIC.pbip", {"version": "1.0", "artifacts": [{"report": {"path": "IIC.Report"}}],
                                  "settings": {"enableAutoRecovery": True}})
    shutil.copyfile(IER / ".gitignore", OUT / ".gitignore")
    print("tables:", len(TABLES), "relationships:", len(RELATIONSHIPS), "measures:", len(MEASURES),
          "files:", sum(1 for f in OUT.rglob("*") if f.is_file()))


main()
