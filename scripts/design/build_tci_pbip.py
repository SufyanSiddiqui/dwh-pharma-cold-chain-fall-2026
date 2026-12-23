"""Generate the TCI Power BI project (bi/powerbi/tci_pbip): TMDL star-schema model + 2-page PBIR report.

Built in the format of the hand-tuned IER project (bi/powerbi/ier_pbip): same schema versions, report
settings, theme, margins, gaps, card / slicer / chart objects and row positions. The model reads the
gold.powerbi.tci_* views (sql/gold/powerbi/03_tci_powerbi_views.sql) as Parquet files, which
phase3_gold_tci writes to D:\\pharma-bi\\tci. Once the project is edited in Power BI Desktop this script
refuses to overwrite it, like the IER one.

Business question: where is the cold chain breaking, which lots did it touch, and which carriers miss?
"""
import json, re, shutil, uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "bi" / "powerbi" / "tci_pbip"
IER = REPO / "bi" / "powerbi" / "ier_pbip"
NS = uuid.UUID("6c1d2f4a-3b7e-4f21-8d5a-2e9c7b1a0f63")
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
TABLES = {
    "Exposure": ("tci_exposure", [
        ("DateKey", I, *KEY), ("TimeOfDayKey", I, *KEY), ("WarehouseKey", I, *KEY),
        ("StorageZoneKey", I, *KEY), ("CarrierKey", I, *KEY), text("DeviceID"), text("AssetType"),
        text("HourLabel"), text("DayPart"), text("ShipmentID"),
        num("ReadingCount"), num("ValidReadingCount"), num("BreachReadingCount"), num("ShockEventCount"),
        num("CriticalAlertCount"), num("OutOfRangeMinutes"),
        ("AvgTempC", D, "average", False, "0.0"), ("MaxTempC", D, "max", False, "0.0")]),
    "Deliveries": ("tci_deliveries", [
        ("DateKey", I, *KEY), ("WarehouseKey", I, *KEY), ("CarrierKey", I, *KEY), text("ShipmentID"),
        text("OTIF"), num("OtifLine"), num("ShippedPacks"), ("FreightCostUSD", D, "sum", False, "$#,0"),
        ("TransitHours", D, "average", False, "0.0")]),
    "Lots": ("tci_lots", [
        ("DateKey", I, *KEY), ("WarehouseKey", I, *KEY), ("StorageZoneKey", I, *KEY), ("CarrierKey", I, *KEY),
        text("WarehouseLotID"), text("ProductionBatchID"), text("Medicine"), text("Plant"),
        text("ExposureStatus"), text("StorageClass"), day("ReceiptDate"), day("FirstSaleDate"),
        day("LastSaleDate"), day("ExpiryDate"), num("ReceivedPacks"), num("SoldPacks"),
        num("PharmaciesServed"), num("ZoneBreachReadings"), num("ZoneOutOfRangeMinutes"),
        num("TransitShockEvents")]),
    "Date": ("tci_date", [
        ("DateKey", I, *KEY), day("FullDate"), ("MonthStartDate", DT, "none", False, "mmm yyyy"),
        text("YearMonth"), text("YearQuarter"), ("MonthNum", I, *KEY), text("MonthName"),
        ("Year", I, "none", False, "0")]),
    "Warehouse": ("tci_warehouse", [
        ("WarehouseKey", I, *KEY), text("Warehouse"), text("City"), text("State"), text("Region")]),
    "Storage Zone": ("tci_zone", [
        ("StorageZoneKey", I, *KEY), text("Zone"), text("ZoneType"), text("StorageCondition"),
        text("HasLogger"), text("ZoneSource"), ("ZoneMinTempC", D, "none", False, "0.0"),
        ("ZoneMaxTempC", D, "none", False, "0.0")]),
    "Carrier": ("tci_carrier", [("CarrierKey", I, *KEY), text("Carrier"), text("TransportMode")]),
}
SORT_BY = {("Date", "MonthName"): "MonthNum"}

# 3 facts x 4 shared dimensions = 11 relationships (deliveries have no zone)
RELATIONSHIPS = [
    ("Exposure", "DateKey", "Date", "DateKey"), ("Exposure", "WarehouseKey", "Warehouse", "WarehouseKey"),
    ("Exposure", "StorageZoneKey", "Storage Zone", "StorageZoneKey"), ("Exposure", "CarrierKey", "Carrier", "CarrierKey"),
    ("Deliveries", "DateKey", "Date", "DateKey"), ("Deliveries", "WarehouseKey", "Warehouse", "WarehouseKey"),
    ("Deliveries", "CarrierKey", "Carrier", "CarrierKey"),
    ("Lots", "DateKey", "Date", "DateKey"), ("Lots", "WarehouseKey", "Warehouse", "WarehouseKey"),
    ("Lots", "StorageZoneKey", "Storage Zone", "StorageZoneKey"), ("Lots", "CarrierKey", "Carrier", "CarrierKey"),
]

RED, GREEN, NEUTRAL = "#B42318", "#067647", "#5B7083"
ZONE = 'KEEPFILTERS ( Exposure[AssetType] = "Warehouse zone" )'
COLD = 'KEEPFILTERS ( Lots[StorageClass] = "Cold chain" )'
EXCURSION = 'KEEPFILTERS ( Lots[ExposureStatus] = "Monitored - excursion" )'
LAST_MONTH = """VAR d = CALCULATE ( MAX ( 'Date'[FullDate] ), {fact} )
VAR m = DATE ( YEAR ( d ), MONTH ( d ), 1 )
VAR pm = EDATE ( m, -1 )
VAR lm = CALCULATE ( [{measure}], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
VAR prev = CALCULATE ( [{measure}], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = pm )"""


def change_text(measure, fact, empty):
    return (LAST_MONTH.format(fact=fact, measure=measure) + "\nVAR chg = ( lm - prev ) * 100\n"
            f'RETURN IF ( ISBLANK ( lm ) || ISBLANK ( prev ), "{empty}", IF ( chg < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( chg ), "0.00" ) & " pts" & " " & FORMAT ( m, "mmm" ) & " vs " & FORMAT ( pm, "mmm" ) )')


def status_color(measure, bad):
    return f'VAR v = [{measure}]\nRETURN IF ( ISBLANK ( v ), "{NEUTRAL}", IF ( {bad}, "{RED}", "{GREEN}" ) )'


# (name, DAX, formatString or None). 5 core measures, the rest are display-only (card text + colour).
MEASURES = [
    ("Excursion Rate %", f"DIVIDE (\n    CALCULATE ( SUM ( Exposure[BreachReadingCount] ), {ZONE} ),\n"
                         f"    CALCULATE ( SUM ( Exposure[ValidReadingCount] ), {ZONE} ) )", "0.00%"),
    ("Out-of-Range Hours", f"VAR m = CALCULATE ( SUM ( Exposure[OutOfRangeMinutes] ), {ZONE} )\nRETURN IF ( m > 0, m / 60 )", "#,0"),
    ("Cold-Chain Coverage %", f"DIVIDE (\n    CALCULATE ( COUNTROWS ( Lots ), {COLD}, KEEPFILTERS ( Lots[ExposureStatus] <> \"Not monitored\" ) ),\n"
                              f"    CALCULATE ( COUNTROWS ( Lots ), {COLD} ) )", "0.0%"),
    ("Packs Sold from Excursion Lots", f"CALCULATE ( SUM ( Lots[SoldPacks] ), {EXCURSION} ) + 0", "#,0"),
    ("Carrier OTIF %", "DIVIDE ( SUM ( Deliveries[OtifLine] ), COUNTROWS ( Deliveries ) )", "0.0%"),
    ("Freight per Pack", "DIVIDE ( SUM ( Deliveries[FreightCostUSD] ), SUM ( Deliveries[ShippedPacks] ) )", "$0.000"),
    ("Lot Count", "COUNTROWS ( Lots )", "#,0"),
    ("Readings As Of", "CALCULATE ( MAX ( 'Date'[FullDate] ), Exposure )", "d mmm yyyy"),
    ("Excursion Change Text", change_text("Excursion Rate %", "Exposure", "No earlier month"), None),
    ("Coverage Text", f"VAR n = CALCULATE ( COUNTROWS ( Lots ), {COLD} ) + 0\n"
                      f"VAR k = CALCULATE ( COUNTROWS ( Lots ), {COLD}, KEEPFILTERS ( Lots[ExposureStatus] <> \"Not monitored\" ) ) + 0\n"
                      'RETURN FORMAT ( k, "#,0" ) & " of " & FORMAT ( n, "#,0" ) & " cold-chain lots have a logger"', None),
    ("Excursion Lots Text", f"VAR n = CALCULATE ( COUNTROWS ( Lots ), {EXCURSION} ) + 0\n"
                            'RETURN FORMAT ( n, "#,0" ) & " lots stored during an excursion"', None),
    ("OTIF Change Text", change_text("Carrier OTIF %", "Deliveries", "No deliveries to compare"), None),
    ("Excursion Color", status_color("Excursion Rate %", "v > 0.003"), None),
    ("Coverage Color", status_color("Cold-Chain Coverage %", "v < 1"), None),
    ("Excursion Lots Color", f'IF ( [Packs Sold from Excursion Lots] > 0, "{RED}", "{GREEN}" )', None),
    ("OTIF Color", status_color("Carrier OTIF %", "v < 0.96"), None),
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
            f"{T * 4}    Source = Parquet.Document(File.Contents(TCIFolder & \"{view}.parquet\")),",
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
            "metadata": {"type": kind, "displayName": "TCI"},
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
        "annotation PBI_QueryOrder = " + json.dumps([*names, "TCIFolder"], separators=(",", ":")), "",
        'annotation PBI_ProTooling = ["DevMode"]', ""]
        + [f"ref table {q(t)}" for t in names] + ["", "ref cultureInfo en-US", ""]))
    write(d / "cultures" / "en-US.tmdl", "cultureInfo en-US\n\n")
    write(d / "expressions.tmdl",
          'expression TCIFolder = "D:\\pharma-bi\\tci\\" '
          'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"{T}lineageTag: {gid('eTCIFolder')}\n\n{T}annotation PBI_ResultType = Text\n\n")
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
# one meaning per colour on every visual: red = bad / missed target, green = met, blues = zone type
COLD_BLUE, AMBIENT_SLATE, NOT_MONITORED = "#2E6FB7", "#5B7083", "#C5CED8"
ZONE_COLOURS = [("Cold chain", COLD_BLUE), ("Ambient", AMBIENT_SLATE)]
STATUS_COLOURS = [("Monitored - excursion", RED), ("Monitored - clean", GREEN), ("Not monitored", NOT_MONITORED)]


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
    v = {"visualType": "card", "query": {"queryState": {"Values": {"projections": [proj(meas("Readings As Of"), "Readings as of")]}}},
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


def line_chart(measure, label, series, colours):
    month = col("Date", "MonthStartDate")
    return {"visualType": "lineChart",
            "query": query({"Category": [proj(month, "Month", active=True)], "Series": [proj(series)],
                            "Y": [proj(meas(measure), label)]}, sort=(month, "Ascending")),
            "objects": {"categoryAxis": props(axisType=lit("Scalar"), fontSize=lit(10)),
                        "valueAxis": props(start=lit(0), fontSize=lit(10)), "legend": LEGEND,
                        "lineStyles": props(strokeWidth=lit(2)), "dataPoint": colours}}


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
TITLE = "Cold-Chain Traceability: where is the cold chain breaking, which lots did it touch?"
SUBTITLE = ("Excursion rate and hours count warehouse-zone loggers; lots are dated by receipt. Zone type filters readings and lots, "
            "not carrier deliveries. Targets are our assumptions.")


def header(p, title_, subtitle):
    p.add("header", M, 6.362443907490507, 900.2858129099068, 71.5774939592682, textbox(title_, subtitle))
    v, c = as_of()
    p.add("asOf", 1043.4408008284431, 7.953054884363134, 221.09492578529512, 69.98688298239557, v, c)


def slicers(p):
    # IER slicer slots: date range, region, warehouse, then zone type in the disease-category slot
    for vname, field, mode, label, x, w in [
            ("slicerDate", col("Date", "FullDate"), "Between", "Date range", M, 279.9475319295823),
            ("slicerRegion", col("Warehouse", "Region"), "Dropdown", "Region", 308.5785295132896, 168.60476354849843),
            ("slicerWarehouse", col("Warehouse", "Warehouse"), "Dropdown", "Warehouse", 489.90818087676905, 219.5043148084225),
            ("slicerZoneType", col("Storage Zone", "ZoneType"), "Dropdown", "Zone type", 722.1373835001725, 219.5043148084225)]:
        v, c = slicer(field, mode, label, vname)
        p.add(vname, x, Y_SLICER, w, H_SLICER if vname != "slicerDate" else 69.98688298239557, v, c)


def build_report(rp):
    d = rp / "definition"
    write_json(rp / ".platform", platform("Report"))
    write_json(rp / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": "../TCI.SemanticModel"}}})
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(IER / "IER.Report" / "definition" / "version.json", d / "version.json")
    shutil.copyfile(IER / "IER.Report" / "definition" / "report.json", d / "report.json")  # theme + settings as tuned
    res = rp / "StaticResources" / "RegisteredResources"
    res.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(IER / "IER.Report" / "StaticResources" / "RegisteredResources" / "sdi_theme.json", res / "sdi_theme.json")

    # ---------------- page 1: monitor -> diagnose
    p = Page("overview", "Cold-Chain Traceability")
    header(p, TITLE, SUBTITLE)
    slicers(p)
    v, c = button("Lot detail →", {"type": lit("PageNavigation"), "navigationSection": lit("lots")})
    p.add("btnLots", 1005.6, 97.02726958923023, 110, 34, v, c)
    v, c = button("Reset filters", {"type": lit("ClearAllSlicers")})
    p.add("btnReset", 1127.7431826026923, 97.02726958923023, 110, 34, v, c)

    kw = (RIGHT - M - 3 * G) / 4
    for i, args in enumerate([
            ("Excursion Rate %", "Excursion rate · target ≤ 0.30%", "Excursion Change Text", "Excursion Color"),
            ("Cold-Chain Coverage %", "Cold-chain lots monitored · target 100%", "Coverage Text", "Coverage Color"),
            ("Packs Sold from Excursion Lots", "Packs sold from excursion lots · target 0", "Excursion Lots Text", "Excursion Lots Color"),
            ("Carrier OTIF %", "Carrier OTIF · target ≥ 96%", "OTIF Change Text", "OTIF Color")]):
        v, c = kpi(*args)
        p.add(f"kpi{i}", M + i * (kw + G), Y_KPI, kw, H_KPI, v, c)

    zone = col("Storage Zone", "ZoneType")
    zone_cols = [series_color("Storage Zone", "ZoneType", z, h) for z, h in ZONE_COLOURS]
    p.add("lineExcursion", M, Y_ROW1, HALF, H_ROW1,
          line_chart("Excursion Rate %", "Excursion rate", zone, zone_cols),
          chart_box("Excursion rate by month, cold chain vs ambient · target 0.30%"))
    p.add("barHoursWarehouse", X_RIGHT, Y_ROW1, HALF, H_ROW1,
          bar_chart(col("Warehouse", "Warehouse"), "Out-of-Range Hours", "Hours out of range", series=zone, colours=zone_cols),
          chart_box("Hours out of range by warehouse and zone type"))
    p.add("barLotsWarehouse", M, Y_ROW2, HALF, H_ROW2,
          bar_chart(col("Warehouse", "Warehouse"), "Lot Count", "Lots", series=col("Lots", "ExposureStatus"),
                    colours=[series_color("Lots", "ExposureStatus", s, h) for s, h in STATUS_COLOURS]),
          chart_box("Lots by warehouse: stored during an excursion, clean, or not monitored"))
    otif_fill = [{"properties": {"fill": mcolor("OTIF Color")}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
    p.add("barOtifCarrier", X_RIGHT, Y_ROW2, HALF, H_ROW2,
          bar_chart(col("Carrier", "Carrier"), "Carrier OTIF %", "Carrier OTIF", colours=otif_fill,
                    tooltip=("Freight per Pack", "Freight per pack")),
          chart_box("Carrier OTIF by carrier (red = below 96%) · freight per pack in the tooltip"))

    # ---------------- page 2: act (recall check)
    p2 = Page("lots", "Lot Detail")
    header(p2, "Lot detail: which batches were stored during an excursion and reached pharmacies?",
           "Same filters as the overview. Sorted by packs sold: start the recall check at the top.")
    slicers(p2)
    v, c = button("← Overview", {"type": lit("PageNavigation"), "navigationSection": lit("overview")})
    p2.add("btnBack", 1005.6, 97.02726958923023, 110, 34, v, c)
    v, c = button("Reset filters", {"type": lit("ClearAllSlicers")})
    p2.add("btnReset", 1127.7431826026923, 97.02726958923023, 110, 34, v, c)
    columns = [proj(col("Lots", "WarehouseLotID"), "Lot", active=True), proj(col("Lots", "ProductionBatchID"), "Batch"),
               proj(col("Lots", "Medicine")), proj(col("Lots", "Plant")), proj(col("Warehouse", "Warehouse")),
               proj(col("Storage Zone", "Zone")), proj(col("Carrier", "Carrier")),
               proj(col("Lots", "ReceiptDate"), "Received"), proj(agg("Lots", "ReceivedPacks"), "Packs received"),
               proj(agg("Lots", "SoldPacks"), "Packs sold"), proj(agg("Lots", "PharmaciesServed"), "Pharmacies"),
               proj(agg("Lots", "ZoneBreachReadings"), "Breach readings"),
               proj(agg("Lots", "TransitShockEvents"), "Transit shocks")]
    table = {"visualType": "tableEx", "query": query({"Values": columns}, sort=(agg("Lots", "SoldPacks"), "Descending")),
             "objects": {"columnHeaders": props(fontSize=lit(10), fontColor=color(TEXT), bold=lit(True)),
                         "values": props(fontSize=lit(10)), "total": props(totals=lit(True))}}
    only_excursion = {"name": "excursionLotsOnly", "field": col("Lots", "ExposureStatus"), "type": "Categorical",
                      "filter": {"Version": 2, "From": [{"Name": "l", "Entity": "Lots", "Type": 0}],
                                 "Where": [{"Condition": {"In": {
                                     "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "l"}}, "Property": "ExposureStatus"}}],
                                     "Values": [[{"Literal": {"Value": "'Monitored - excursion'"}}]]}}}]}}
    p2.add("tableLots", M, Y_KPI, RIGHT - M, 712.6 - Y_KPI, table,
           chart_box("Lots stored in a zone during an excursion, by packs already sold"), filters=[only_excursion])

    write_json(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                            "pageOrder": [p.name, p2.name], "activePageName": p.name})
    p.write(d)
    p2.write(d)


def main():
    if (OUT / "TCI.pbip").exists():
        raise SystemExit(f"{OUT} exists; once it is edited in Power BI Desktop it is maintained there. Not overwriting it.")
    build_model(OUT / "TCI.SemanticModel")
    build_report(OUT / "TCI.Report")
    write_json(OUT / "TCI.pbip", {"version": "1.0", "artifacts": [{"report": {"path": "TCI.Report"}}],
                                  "settings": {"enableAutoRecovery": True}})
    shutil.copyfile(IER / ".gitignore", OUT / ".gitignore")
    print("tables:", len(TABLES), "relationships:", len(RELATIONSHIPS), "measures:", len(MEASURES),
          "files:", sum(1 for f in OUT.rglob("*") if f.is_file()))


main()
