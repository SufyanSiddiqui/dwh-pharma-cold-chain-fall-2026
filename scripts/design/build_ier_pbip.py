"""Generate the IER Power BI project (bi/powerbi/ier_pbip): TMDL star-schema model + one-page PBIR report.

It built the first version of bi/powerbi/ier_pbip. The project is now edited and saved in Power BI
Desktop (layout fixed by hand), so this script refuses to overwrite it. Kept as a record of the design.
The model reads the gold.powerbi.ier_* views (sql/gold/powerbi/02_ier_powerbi_views.sql) as Parquet files,
which phase2_gold_ier writes to D:\\pharma-bi\\ier (load.export_for_powerbi). Power BI does not keep
them open, so the DAG can replace them while the report is open.
"""
import json, re, shutil, uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "bi" / "powerbi" / "ier_pbip"
NS = uuid.UUID("0b3f6c1e-6a2d-4e57-9a1c-5d2f8e7b4a90")
T = "\t"


def gid(name):
    return str(uuid.uuid5(NS, name))


def q(name):  # TMDL object name quoting
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


# ----------------------------------------------------------------------------- semantic model
I, D, S, DT = "int64", "double", "string", "dateTime"
MT = {I: "Int64.Type", D: "type number", S: "type text", DT: "type datetime"}
KEY = ("none", True, None)  # surrogate keys: hidden, never summed

# Power BI table: (view, [(column, dataType, summarizeBy, hidden, formatString)])
TABLES = {
    "Inventory": ("ier_inventory", [
        ("SnapshotDateKey", I, *KEY), ("WarehouseKey", I, *KEY), ("MedicineKey", I, *KEY),
        ("InventoryStatusKey", I, *KEY), ("WarehouseLotID", S, "none", False, None),
        ("SnapshotDate", DT, "none", False, "d mmm yyyy"),
        ("ClosingPacks", I, "sum", False, "#,0"), ("ShippedPacks", I, "sum", False, "#,0"),
        ("WastagePacks", I, "sum", False, "#,0"), ("StockValueUSD", D, "sum", False, "$#,0"),
        ("WastageValueUSD", D, "sum", False, "$#,0")]),
    "Deliveries": ("ier_deliveries", [
        ("DeliveryDateKey", I, *KEY), ("WarehouseKey", I, *KEY), ("MedicineKey", I, *KEY),
        ("ShipmentProfileKey", I, *KEY),
        ("ShippedPacks", I, "sum", False, "#,0"), ("ReceivedPacks", I, "sum", False, "#,0")]),
    "Date": ("ier_date", [
        ("DateKey", I, *KEY), ("FullDate", DT, "none", False, "d mmm yyyy"),
        ("MonthStartDate", DT, "none", False, "mmm yyyy"), ("YearMonth", S, "none", False, None),
        ("MonthNum", I, "none", True, None), ("MonthName", S, "none", False, None), ("Year", I, "none", False, "0")]),
    "Warehouse": ("ier_warehouse", [
        ("WarehouseKey", I, *KEY), ("Warehouse", S, "none", False, None), ("City", S, "none", False, None),
        ("State", S, "none", False, None), ("Region", S, "none", False, None)]),
    "Medicine": ("ier_medicine", [
        ("MedicineKey", I, *KEY), ("Medicine", S, "none", False, None), ("TherapeuticClass", S, "none", False, None),
        ("DiseaseCategory", S, "none", False, None), ("StorageType", S, "none", False, None)]),
    "Stock Status": ("ier_stock_status", [
        ("InventoryStatusKey", I, *KEY), ("StockStatus", S, "none", False, None),
        ("ExpiryBucket", S, "none", False, None), ("ExpiryBucketSort", I, "none", True, None),
        ("FEFOCompliant", S, "none", False, None), ("InventoryStatus", S, "none", False, None)]),
    "Shipment Profile": ("ier_shipment_profile", [
        ("ShipmentProfileKey", I, *KEY), ("TransportMode", S, "none", False, None),
        ("OnTime", S, "none", False, None), ("InFull", S, "none", False, None), ("OTIF", S, "none", False, None)]),
}
SORT_BY = {("Date", "MonthName"): "MonthNum", ("Stock Status", "ExpiryBucket"): "ExpiryBucketSort"}

# fact column -> dimension key; every slicer reaches every visual through these
RELATIONSHIPS = [
    ("Inventory", "SnapshotDateKey", "Date", "DateKey"),
    ("Inventory", "WarehouseKey", "Warehouse", "WarehouseKey"),
    ("Inventory", "MedicineKey", "Medicine", "MedicineKey"),
    ("Inventory", "InventoryStatusKey", "Stock Status", "InventoryStatusKey"),
    ("Deliveries", "DeliveryDateKey", "Date", "DateKey"),
    ("Deliveries", "WarehouseKey", "Warehouse", "WarehouseKey"),
    ("Deliveries", "MedicineKey", "Medicine", "MedicineKey"),
    ("Deliveries", "ShipmentProfileKey", "Shipment Profile", "ShipmentProfileKey"),
]

# The 5 measures. Stock is a snapshot, so the two stock measures read the LAST snapshot day in the
# selected dates (the same day for every warehouse and medicine); FEFO and OTIF add up over the period.
LATEST_DAY = "VAR d = CALCULATE ( MAX ( Inventory[SnapshotDateKey] ), REMOVEFILTERS ( Warehouse ), REMOVEFILTERS ( Medicine ), REMOVEFILTERS ( 'Stock Status' ) )"
NEAR_EXPIRY = '{ "<=30 Days Critical", "31-60 Days Warning", "61-90 Days Watch" }'
MEASURES = [
    ("Stockout Risk %",
     f"{LATEST_DAY}\n"
     "VAR positions = CALCULATETABLE (\n"
     "    SUMMARIZE ( Inventory, Inventory[WarehouseKey], Inventory[MedicineKey], 'Stock Status'[StockStatus] ),\n"
     "    Inventory[SnapshotDateKey] = d )\n"
     "RETURN DIVIDE (\n"
     "    COUNTROWS ( FILTER ( positions, 'Stock Status'[StockStatus] IN { \"Stockout\", \"Low Stock - Stockout Risk\" } ) ),\n"
     "    COUNTROWS ( positions ) )", "0.0%"),
    ("Near-Expiry Value",
     f"{LATEST_DAY}\n"
     "RETURN CALCULATE ( SUM ( Inventory[StockValueUSD] ), Inventory[SnapshotDateKey] = d,\n"
     f"    KEEPFILTERS ( 'Stock Status'[ExpiryBucket] IN {NEAR_EXPIRY} ) )", "$#,0"),
    ("FEFO Compliance %",
     "DIVIDE (\n"
     "    CALCULATE ( SUM ( Inventory[ShippedPacks] ), KEEPFILTERS ( 'Stock Status'[FEFOCompliant] = \"Yes\" ) ),\n"
     "    SUM ( Inventory[ShippedPacks] ) )", "0.0%"),
    ("Replenishment OTIF %",
     "DIVIDE (\n"
     "    CALCULATE ( COUNTROWS ( Deliveries ), KEEPFILTERS ( 'Shipment Profile'[OTIF] = \"Yes\" ) ),\n"
     "    COUNTROWS ( Deliveries ) )", "0.0%"),
    ("Top 5 Near-Expiry Value",
     "VAR v = [Near-Expiry Value]\n"
     "VAR r = RANKX ( ALLSELECTED ( Medicine[Medicine] ), [Near-Expiry Value], , DESC, Skip )\n"
     "RETURN IF ( NOT ISBLANK ( v ) && r <= 5, v )", "$#,0"),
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
            f"{T * 4}    Source = Parquet.Document(File.Contents(IERFolder & \"{view}.parquet\")),",
            f"{T * 4}    Typed = Table.TransformColumnTypes(Source, {{{types}}})",
            f"{T * 4}in",
            f"{T * 4}    Typed", ""]
    return "\n".join(out)


def measures_tmdl():
    out = ["table _Measures", f"{T}lineageTag: {gid('tMeasures')}", ""]
    for name, expr, fmt in MEASURES:
        out.append(f"{T}measure {q(name)} =")
        out += [T * 3 + line for line in expr.split("\n")]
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


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path, obj):
    write(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def build_model(sm):
    d = sm / "definition"
    write_json(sm / "definition.pbism", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {}})
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
    write(d / "model.tmdl", "\n".join([
        "model Model", f"{T}culture: en-US", f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
        f"{T}sourceQueryCulture: en-US", f"{T}dataAccessOptions", f"{T}{T}legacyRedirects",
        f"{T}{T}returnErrorValuesAsNull", ""]
        + [f"ref table {q(t)}" for t in ["_Measures", *TABLES]] + ["ref expression IERFolder"]) + "\n")
    write(d / "expressions.tmdl",
          'expression IERFolder = "D:\\pharma-bi\\ier\\" '
          'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"{T}lineageTag: {gid('eIERFolder')}\n")
    rels = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rels += [f"relationship {gid('r' + ft + fc)}", f"{T}fromColumn: {q(ft)}.{q(fc)}", f"{T}toColumn: {q(tt)}.{q(tc)}", ""]
    write(d / "relationships.tmdl", "\n".join(rels))
    for name, (view, cols) in TABLES.items():
        write(d / "tables" / f"{name}.tmdl", table_tmdl(name, view, cols))
    write(d / "tables" / "_Measures.tmdl", measures_tmdl())


# ----------------------------------------------------------------------------- report (PBIR)
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
RED, AMBER, GREY, TEXT, MUTED, BORDER = "#B91C1C", "#B45309", "#94A3B8", "#1D2939", "#5B7083", "#D0D5DD"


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


def agg(table, name, function):  # implicit measure: 0 = Sum, 4 = Max
    return {"Aggregation": {"Expression": col(table, name), "Function": function}}


def color(hexv):
    return {"solid": {"color": lit(hexv)}}


def proj(field, display=None):
    if "Measure" in field:
        ref = f"_Measures.{field['Measure']['Property']}"
    elif "Aggregation" in field:
        c = field["Aggregation"]["Expression"]["Column"]
        fn = {0: "Sum", 4: "Max"}[field["Aggregation"]["Function"]]
        ref = f"{fn}({c['Expression']['SourceRef']['Entity']}.{c['Property']})"
        native = f"{fn} of {c['Property']}"
    else:
        c = field["Column"]
        ref = f"{c['Expression']['SourceRef']['Entity']}.{c['Property']}"
    if "Aggregation" not in field:
        native = ref.split(".", 1)[1]
    p = {"field": field, "queryRef": ref, "nativeQueryRef": native}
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


def title(text, size=12):
    return {"title": props(show=lit(True), text=lit(text), fontSize=lit(size))}


def boxed(text):
    return dict(title(text), border=props(show=lit(True), color=color(BORDER)))


def plain():
    return {"background": props(show=lit(False)), "border": props(show=lit(False)),
            "visualHeader": props(show=lit(False)), "title": props(show=lit(False))}


def run(text, size, bold=False, colour=TEXT):
    style = {"fontSize": f"{size}pt", "color": colour}
    if bold:
        style["fontWeight"] = "bold"
    return {"textRuns": [{"value": text, "textStyle": style}]}


def textbox(paragraphs):
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]}}


def card(field, label, size=26):
    return {"visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(field, label)]}}},
            "objects": {"labels": props(fontSize=lit(size), color=color(TEXT)),
                        "categoryLabels": props(show=lit(True), fontSize=lit(10), color=color(MUTED))}}


def slicer(field, mode):
    return {"visualType": "slicer", "query": query({"Values": [proj(field)]}),
            "objects": {"data": props(mode=lit(mode))}}


def reset_button():
    # buttons need one entry with only "show" and one with selector "default" holding the values
    default = {"id": "default"}
    visual = {"visualType": "actionButton", "objects": {
        "text": [{"properties": {"show": lit(True)}},
                 {"properties": {"text": lit("Reset filters"), "fontSize": lit(10), "fontColor": color(TEXT)},
                  "selector": default}],
        "icon": [{"properties": {"show": lit(False)}}],
        "fill": [{"properties": {"show": lit(True)}}, {"properties": {"fillColor": color("#FFFFFF")}, "selector": default}],
        "outline": [{"properties": {"show": lit(True)}}, {"properties": {"lineColor": color(BORDER)}, "selector": default}]},
        "drillFilterOtherVisuals": True}
    container = {"visualLink": props(show=lit(True), type=lit("ClearAllSlicers")),
                 "background": props(show=lit(False)), "border": props(show=lit(False))}
    return visual, container


def series_color(table, column, value, hexv):
    return {"properties": {"fill": color(hexv)},
            "selector": {"data": [{"scopeId": {"Comparison": {
                "ComparisonKind": 0, "Left": col(table, column), "Right": {"Literal": {"Value": f"'{value}'"}}}}}]}}


AXES = {"categoryAxis": props(fontSize=lit(10)), "valueAxis": props(fontSize=lit(10)),
        "legend": props(show=lit(True), position=lit("Top"), fontSize=lit(10))}


def line_chart(measures):
    return {"visualType": "lineChart",
            "query": query({"Category": [proj(col("Date", "MonthStartDate"), "Month")],
                            "Y": [proj(meas(m), label) for m, label in measures]},
                           sort=(col("Date", "MonthStartDate"), "Ascending")),
            "objects": dict(AXES, categoryAxis=props(axisType=lit("Scalar"), fontSize=lit(10)),
                            lineStyles=props(strokeWidth=lit(2)))}


def bar_chart(category, measure, label, series=None, colours=()):
    roles = {"Category": [proj(category)], "Y": [proj(meas(measure), label)]}
    if series:
        roles["Series"] = [proj(series)]
    objects = dict(AXES, valueAxis=props(start=lit(0), fontSize=lit(10)), labels=props(show=lit(True), fontSize=lit(9)))
    if colours:
        objects["dataPoint"] = list(colours)
    if not series:
        objects["legend"] = props(show=lit(False))
    return {"visualType": "barChart" if series else "clusteredBarChart",
            "query": query(roles, sort=(meas(measure), "Descending")), "objects": objects}


class Page:
    def __init__(self, name, display):
        self.name, self.display, self.visuals, self.z = name, display, [], 0

    def add(self, vname, x, y, w, h, visual, container=None):
        self.z += 1000
        v = {"$schema": f"{SCHEMA}/visualContainer/2.0.0/schema.json", "name": vname,
             "position": {"x": x, "y": y, "z": self.z, "width": w, "height": h, "tabOrder": self.z},
             "visual": visual}
        if container:
            v["visual"]["visualContainerObjects"] = container
        self.visuals.append(v)

    def write(self, root):
        pd = root / "pages" / self.name
        write_json(pd / "page.json", {"$schema": f"{SCHEMA}/page/1.0.0/schema.json", "name": self.name,
                                      "displayName": self.display, "displayOption": "FitToPage",
                                      "height": 720, "width": 1280})
        for v in self.visuals:
            write_json(pd / "visuals" / v["name"] / "visual.json", v)


def build_report(rp, theme_src):
    d = rp / "definition"
    write_json(rp / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../IER.SemanticModel"}}})
    write_json(d / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    (rp / "StaticResources" / "RegisteredResources").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(theme_src, rp / "StaticResources" / "RegisteredResources" / "sdi_theme.json")
    write_json(d / "report.json", {
        "$schema": f"{SCHEMA}/report/2.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": "sdi_theme.json", "reportVersionAtImport": "5.59",
                                            "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "sdi_theme.json", "path": "sdi_theme.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}})

    p = Page("overview", "Inventory, Expiry & Replenishment")
    M, G, W = 16, 12, 1248  # margin, gap, content width

    # ---- header: title, period note, data freshness
    p.add("header", M, 6, 900, 48, textbox([
        run("Inventory, Expiry & Replenishment: where will we run short or let stock expire?", 17, bold=True),
        run("Stock cards and stock bars show the last snapshot day of the selected dates; "
            "FEFO, OTIF and wastage cover the whole period.", 10, colour=MUTED)]))
    p.add("asOf", M + W - 220, 8, 220, 46, card(agg("Inventory", "SnapshotDate", 4), "Stock as of", size=14), plain())

    # ---- slicer bar: date range + 4 dimension filters + reset
    x = M
    for vname, field, mode, label, w in [
            ("slicerDate", col("Date", "FullDate"), "Between", "Date range", 280),
            ("slicerRegion", col("Warehouse", "Region"), "Dropdown", "Region", 170),
            ("slicerWarehouse", col("Warehouse", "Warehouse"), "Dropdown", "Warehouse", 220),
            ("slicerCategory", col("Medicine", "DiseaseCategory"), "Dropdown", "Disease category", 220),
            ("slicerStorage", col("Medicine", "StorageType"), "Dropdown", "Storage type", 150)]:
        p.add(vname, x, 58, w, 62, slicer(field, mode), title(label, size=9))
        x += w + G
    v, c = reset_button()
    p.add("btnReset", M + W - 110, 78, 110, 34, v, c)

    # ---- 5 KPI cards
    kpis = [(meas("Stockout Risk %"), "Stockout risk · target ≤ 5%"),
            (meas("Near-Expiry Value"), "Near-expiry stock · limit $25K"),
            (meas("FEFO Compliance %"), "FEFO compliance · target ≥ 95%"),
            (meas("Replenishment OTIF %"), "Replenishment OTIF · target ≥ 96%"),
            (agg("Inventory", "WastageValueUSD", 0), "Wastage (expired + damaged)")]
    kw = (W - 4 * G) // 5
    for i, (field, label) in enumerate(kpis):
        p.add(f"kpi{i}", M + i * (kw + G), 128, kw, 88, card(field, label), {"border": props(show=lit(True), color=color(BORDER))})

    # ---- row 1: two trend lines
    lw = (W - G) // 2
    p.add("lineStockout", M, 228, lw, 236, line_chart([("Stockout Risk %", "Stockout risk")]),
          boxed("Stockout risk by month (last day of each month) · target 5%"))
    p.add("lineFefoOtif", M + lw + G, 228, lw, 236,
          line_chart([("FEFO Compliance %", "FEFO compliance"), ("Replenishment OTIF %", "Replenishment OTIF")]),
          boxed("FEFO compliance and replenishment OTIF by month · targets 95% / 96%"))

    # ---- row 2: three bars
    bw = (W - 2 * G) // 3
    p.add("barStockoutWarehouse", M, 476, bw, 236,
          bar_chart(col("Warehouse", "Warehouse"), "Stockout Risk %", "Stockout risk"),
          boxed("Stockout risk by warehouse"))
    buckets = [("<=30 Days Critical", RED), ("31-60 Days Warning", AMBER), ("61-90 Days Watch", GREY)]
    p.add("barExpiryWarehouse", M + bw + G, 476, bw, 236,
          bar_chart(col("Warehouse", "Warehouse"), "Near-Expiry Value", "Near-expiry value",
                    series=col("Stock Status", "ExpiryBucket"),
                    colours=[series_color("Stock Status", "ExpiryBucket", b, h) for b, h in buckets]),
          boxed("Near-expiry value by warehouse and days left"))
    p.add("barTop5Medicines", M + 2 * (bw + G), 476, bw, 236,
          bar_chart(col("Medicine", "Medicine"), "Top 5 Near-Expiry Value", "Near-expiry value"),
          boxed("Top 5 medicines by near-expiry stock value"))

    write_json(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                            "pageOrder": [p.name], "activePageName": p.name})
    p.write(d)


def main():
    if (OUT / "IER.pbip").exists():
        raise SystemExit(f"{OUT} is maintained in Power BI Desktop now; not overwriting it.")
    if OUT.exists():  # rebuild from scratch, but keep the hand-written README
        for item in OUT.iterdir():
            if item.name != "README.md":
                shutil.rmtree(item) if item.is_dir() else item.unlink()
    build_model(OUT / "IER.SemanticModel")
    build_report(OUT / "IER.Report", REPO / "bi" / "powerbi" / "sdi_theme.json")
    write_json(OUT / "IER.pbip", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
                                  "version": "1.0", "artifacts": [{"report": {"path": "IER.Report"}}],
                                  "settings": {"enableAutoRecovery": True}})
    write(OUT / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    print("tables:", len(TABLES), "relationships:", len(RELATIONSHIPS), "measures:", len(MEASURES),
          "files:", sum(1 for f in OUT.rglob("*") if f.is_file()))


main()
