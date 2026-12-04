"""Generate the SDI Power BI project (bi/powerbi/pbip): TMDL semantic model + PBIR report.

Run: python3 scripts/design/build_sdi_pbip.py  (rewrites bi/powerbi/pbip from scratch).
"""
import json, re, shutil, uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "bi" / "powerbi" / "pbip"
NS = uuid.UUID("6f1c7c52-3a8e-4f43-9a51-2b7f0b8d2c11")
T = "\t"


def gid(name):
    return str(uuid.uuid5(NS, name))


def q(name):  # TMDL object name quoting
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


# ----------------------------------------------------------------------------- semantic model
# (name, tmdl dataType, M type, summarizeBy, hidden, formatString)
I, D, S, DT, B = "int64", "double", "string", "dateTime", "boolean"
MT = {I: "Int64.Type", D: "type number", S: "type text", DT: "type datetime", B: "type logical"}

TABLES = {
    "Sales": [
        ("SalesTransactionID", S, "none", False, None), ("SalesDateKey", I, "none", True, None),
        ("MedicineKey", I, "none", True, None), ("PharmacyKey", I, "none", True, None),
        ("SalesProfileKey", I, "none", True, None), ("QuantitySoldPacks", I, "sum", False, "#,0"),
        ("ReturnedQuantityPacks", I, "sum", False, "#,0"), ("NetSalesAmountUSD", D, "sum", False, "$#,0.00"),
        ("GrossMarginUSD", D, "sum", False, "$#,0.00"), ("DiscountAmountUSD", D, "sum", False, "$#,0.00"),
        ("LoadedAtUTC", DT, "none", False, "yyyy-mm-dd hh:mm"),
    ],
    "Demand": [
        ("HospitalDemandRecordID", S, "none", False, None), ("DemandMonthKey", I, "none", True, None),
        ("HospitalKey", I, "none", True, None), ("MedicineKey", I, "none", True, None),
        ("ForecastDemandPacks", I, "sum", False, "#,0"), ("RequestedQuantityPacks", I, "sum", False, "#,0"),
        ("ReceivedQuantityPacks", I, "sum", False, "#,0"), ("ConsumedQuantityPacks", I, "sum", False, "#,0"),
        ("UnfulfilledDemandPacks", I, "sum", False, "#,0"), ("StockoutDays", I, "sum", False, "#,0"),
    ],
    "Date": [
        ("DateKey", I, "none", True, None), ("FullDate", DT, "none", False, "yyyy-mm-dd"),
        ("MonthStartDate", DT, "none", False, "yyyy-mm-dd"), ("YearMonth", S, "none", False, None),
        ("MonthNum", I, "none", False, None), ("MonthName", S, "none", False, None),
        ("YearQuarter", S, "none", False, None), ("Year", I, "none", False, "0"),
    ],
    "Medicine": [
        ("MedicineKey", I, "none", True, None), ("MedicineID", S, "none", False, None),
        ("GenericName", S, "none", False, None), ("FictionalBrandName", S, "none", False, None),
        ("TherapeuticClass", S, "none", False, None), ("DiseaseCategory", S, "none", False, None),
        ("ColdChainFlag", B, "none", False, None), ("ProductStatus", S, "none", False, None),
        ("RetailPriceUSD", D, "none", False, "$#,0.00"), ("WholesalePriceUSD", D, "none", False, "$#,0.00"),
        ("EffectiveFromDate", DT, "none", False, "yyyy-mm-dd"), ("EffectiveToDate", DT, "none", False, "yyyy-mm-dd"),
        ("IsCurrent", B, "none", False, None),
    ],
    "Pharmacy": [
        ("PharmacyKey", I, "none", True, None), ("PharmacyName", S, "none", False, None),
        ("PharmacyType", S, "none", False, None), ("City", S, "none", False, None),
        ("State", S, "none", False, None), ("Region", S, "none", False, None),
    ],
    "Hospital": [
        ("HospitalKey", I, "none", True, None), ("HospitalID", S, "none", False, None),
        ("HospitalName", S, "none", False, None), ("HospitalType", S, "none", False, None),
        ("LicensedBeds", I, "none", False, "#,0"), ("IsCurrent", B, "none", False, None),
        ("State", S, "none", False, None), ("Region", S, "none", False, None),
    ],
    "Channel": [
        ("SalesProfileKey", I, "none", True, None), ("ChannelGroup", S, "none", False, None),
        ("SalesChannel", S, "none", False, None), ("CustomerSegment", S, "none", False, None),
        ("PayerType", S, "none", False, None), ("PaymentMethod", S, "none", False, None),
        ("ReturnFlag", B, "none", False, None),
    ],
    "Region": [("Region", S, "none", False, None)],
}
VIEW_SQL = {t: f"SELECT * FROM gold.powerbi.{t}" for t in TABLES}
VIEW_SQL["Date"] = 'SELECT * FROM gold.powerbi.""Date""'  # quoted: DATE is a type name in DuckDB

EXTRA = {
    "Date": [f"{T}hierarchy Calendar", f"{T}{T}level Year", f"{T}{T}{T}column: Year",
             f"{T}{T}level YearQuarter", f"{T}{T}{T}column: YearQuarter",
             f"{T}{T}level YearMonth", f"{T}{T}{T}column: YearMonth"],
    "Medicine": [f"{T}column 'Medicine Label' = Medicine[GenericName] & IF ( Medicine[ColdChainFlag], \" ❄\", \"\" )",
                 f"{T}{T}dataType: string", f"{T}{T}summarizeBy: none", "",
                 f"{T}hierarchy Product", f"{T}{T}level TherapeuticClass", f"{T}{T}{T}column: TherapeuticClass",
                 f"{T}{T}level GenericName", f"{T}{T}{T}column: GenericName"],
}
SORT_BY = {("Date", "MonthName"): "MonthNum"}

# ------------------------------------------------------------------ measures: (name, dax, formatString)
PCT, USD, NUM, TXT = "0.0%", "$#,0", "#,0", None
LM = lambda base, latest, off: (
    f"VAR m = {'EDATE ( ' + latest + ', -1 )' if off else latest}\n"
    f"RETURN CALCULATE ( {base}, REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )")
MEASURES = [
    ("Net Revenue", "SUM ( Sales[NetSalesAmountUSD] )", USD),
    ("Gross Margin", "SUM ( Sales[GrossMarginUSD] )", USD),
    ("Gross Margin %", "DIVIDE ( [Gross Margin], [Net Revenue] )", PCT),
    ("Packs Sold", "SUM ( Sales[QuantitySoldPacks] )", NUM),
    ("Forecast Packs", "SUM ( Demand[ForecastDemandPacks] )", NUM),
    ("Consumed Packs", "SUM ( Demand[ConsumedQuantityPacks] )", NUM),
    ("Requested Packs", "SUM ( Demand[RequestedQuantityPacks] )", NUM),
    ("Received Packs", "SUM ( Demand[ReceivedQuantityPacks] )", NUM),
    ("Unfulfilled Packs", "SUM ( Demand[UnfulfilledDemandPacks] )", NUM),
    ("Fulfilment %", "DIVIDE ( [Received Packs], [Requested Packs] )", PCT),
    ("Forecast Accuracy %", "VAR c = [Consumed Packs]\nRETURN IF ( c > 0,\n    1 - DIVIDE ( SUMX ( Demand, ABS ( Demand[ForecastDemandPacks] - Demand[ConsumedQuantityPacks] ) ), c ) )", PCT),
    ("Latest Month", "CALCULATE ( MAXX ( Sales, RELATED ( 'Date'[MonthStartDate] ) ),\n    REMOVEFILTERS ( Medicine ), REMOVEFILTERS ( Channel ), REMOVEFILTERS ( Pharmacy ) )", "yyyy-mm"),
    ("Latest Demand Month", "CALCULATE ( MAXX ( Demand, RELATED ( 'Date'[MonthStartDate] ) ),\n    REMOVEFILTERS ( Medicine ), REMOVEFILTERS ( Hospital ) )", "yyyy-mm"),
    ("Net Revenue LM", LM("[Net Revenue]", "[Latest Month]", False), USD),
    ("Net Revenue PM", LM("[Net Revenue]", "[Latest Month]", True), USD),
    ("Revenue Change %", "DIVIDE ( [Net Revenue LM] - [Net Revenue PM], [Net Revenue PM] )", PCT),
    ("Revenue Change USD", "[Net Revenue LM] - [Net Revenue PM]", USD),
    ("Gross Margin % LM", LM("[Gross Margin %]", "[Latest Month]", False), PCT),
    ("Gross Margin % PM", LM("[Gross Margin %]", "[Latest Month]", True), PCT),
    ("Forecast Accuracy % LM", LM("[Forecast Accuracy %]", "[Latest Demand Month]", False), PCT),
    ("Forecast Accuracy % PM", LM("[Forecast Accuracy %]", "[Latest Demand Month]", True), PCT),
    ("Fulfilment % LM", LM("[Fulfilment %]", "[Latest Demand Month]", False), PCT),
    ("Fulfilment % PM", LM("[Fulfilment %]", "[Latest Demand Month]", True), PCT),
    ("Unfulfilled Packs LM", LM("[Unfulfilled Packs]", "[Latest Demand Month]", False) + " + 0", NUM),
    ("KPI Month Label", 'FORMAT ( [Latest Month], "mmm yyyy" )', TXT),
    ("KPI Demand Month Label", 'FORMAT ( [Latest Demand Month], "mmm yyyy" )', TXT),
    ("Revenue Change Text", 'VAR c = [Revenue Change %]\nRETURN IF ( ISBLANK ( [Net Revenue PM] ), "No previous month",\n    IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0%" ) & " vs "\n        & FORMAT ( EDATE ( [Latest Month], -1 ), "mmm yyyy" ) )', TXT),
    ("Margin Change Text", 'VAR c = ( [Gross Margin % LM] - [Gross Margin % PM] ) * 100\nRETURN IF ( ISBLANK ( [Gross Margin % PM] ), "No previous month",\n    IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0" ) & " pts vs previous month" )', TXT),
    ("Accuracy Change Text", 'VAR c = ( [Forecast Accuracy % LM] - [Forecast Accuracy % PM] ) * 100\nRETURN IF ( ISBLANK ( [Forecast Accuracy % LM] ) || ISBLANK ( [Forecast Accuracy % PM] ), "No previous month",\n    IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0" ) & " pts · target 90%" )', TXT),
    ("Fulfilment Change Text", 'VAR c = ( [Fulfilment % LM] - [Fulfilment % PM] ) * 100\nRETURN IF ( ISBLANK ( [Fulfilment % LM] ) || ISBLANK ( [Fulfilment % PM] ), "No previous month",\n    IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0" ) & " pts · target 95%" )', TXT),
    ("Revenue Color", 'SWITCH ( TRUE (),\n    ISBLANK ( [Net Revenue PM] ), "#5B7083",\n    [Revenue Change %] < -0.05, "#B42318",\n    [Revenue Change %] > 0, "#067647",\n    "#5B7083" )', TXT),
    ("Margin Color", 'SWITCH ( TRUE (),\n    ISBLANK ( [Gross Margin % PM] ), "#5B7083",\n    [Gross Margin % LM] < [Gross Margin % PM], "#B42318",\n    "#067647" )', TXT),
    ("Accuracy Color", 'SWITCH ( TRUE (),\n    ISBLANK ( [Forecast Accuracy % LM] ), "#5B7083",\n    [Forecast Accuracy % LM] < 0.90, "#B42318",\n    [Forecast Accuracy % LM] > [Forecast Accuracy % PM], "#067647",\n    "#5B7083" )', TXT),
    ("Fulfilment Color", 'SWITCH ( TRUE (),\n    ISBLANK ( [Fulfilment % LM] ), "#5B7083",\n    [Fulfilment % LM] < 0.95, "#B42318",\n    [Fulfilment % LM] > [Fulfilment % PM], "#067647",\n    "#5B7083" )', TXT),
    ("Freshness Text", '"Data through " & FORMAT ( CALCULATE ( MAXX ( Sales, RELATED ( \'Date\'[FullDate] ) ), REMOVEFILTERS () ), "d mmm yyyy" )\n    & "  ·  Gold loaded " & FORMAT ( CALCULATE ( MAX ( Sales[LoadedAtUTC] ), REMOVEFILTERS () ), "d mmm yyyy hh:mm" ) & " UTC"', TXT),
    ("Title Forecast", '"Hospitals consumed " & FORMAT ( DIVIDE ( [Consumed Packs], [Forecast Packs] ), "0%" )\n    & " of forecast; " & FORMAT ( [Unfulfilled Packs], "#,0" ) & " packs went unfulfilled"', TXT),
    ("Title Channel", 'VAR topRev = MAXX ( TOPN ( 1, VALUES ( Channel[ChannelGroup] ), [Net Revenue] ), Channel[ChannelGroup] )\nVAR topMargin = MAXX ( TOPN ( 1, VALUES ( Channel[ChannelGroup] ), [Gross Margin %] ), Channel[ChannelGroup] )\nRETURN topRev & " earns the most revenue; " & topMargin & " has the best margin"', TXT),
    ("Packs Last 3M", "VAR m = [Latest Month]\nRETURN CALCULATE ( [Packs Sold], REMOVEFILTERS ( 'Date' ),\n    'Date'[MonthStartDate] >= EDATE ( m, -2 ), 'Date'[MonthStartDate] <= m ) + 0", NUM),
    ("Packs per Day (3M)", "VAR m = [Latest Month]\nVAR days = DATEDIFF ( EDATE ( m, -2 ), EOMONTH ( m, 0 ), DAY ) + 1\nRETURN DIVIDE ( [Packs Last 3M], days )", "#,0.0"),
    ("Title Movers", 'VAR t = ADDCOLUMNS ( FILTER ( VALUES ( Medicine[GenericName] ),\n        Medicine[GenericName] <> "Unknown" && [Packs Last 3M] > 0 ),\n    "@v", [Packs per Day (3M)] )\nVAR fast = MAXX ( TOPN ( 1, t, [@v], DESC ), Medicine[GenericName] )\nVAR slow = MAXX ( TOPN ( 1, t, [@v], ASC ), Medicine[GenericName] )\nRETURN IF ( ISBLANK ( fast ), "No sales in the last 3 months", "Fastest: " & fast & "  ·  Slowest: " & slow & "  (packs per day, last 3 months; ❄ = cold-chain)" )', TXT),
    ("Mover Color", 'IF ( SELECTEDVALUE ( Medicine[ColdChainFlag] ), "#2E6FB7", "#9AA8B6" )', TXT),
    ("Fast Rank", 'VAR lbl = SELECTEDVALUE ( Medicine[Medicine Label] )\nRETURN IF ( NOT ISBLANK ( lbl ) && lbl <> "Unknown" && [Packs Last 3M] > 0,\n    RANKX ( FILTER ( ALLSELECTED ( Medicine[Medicine Label] ),\n            Medicine[Medicine Label] <> "Unknown" && [Packs Last 3M] > 0 ),\n        [Packs per Day (3M)], , DESC, Skip ) )', "0"),
    ("Slow Rank", 'VAR lbl = SELECTEDVALUE ( Medicine[Medicine Label] )\nRETURN IF ( NOT ISBLANK ( lbl ) && lbl <> "Unknown" && [Packs Last 3M] > 0,\n    RANKX ( FILTER ( ALLSELECTED ( Medicine[Medicine Label] ),\n            Medicine[Medicine Label] <> "Unknown" && [Packs Last 3M] > 0 ),\n        [Packs per Day (3M)], , ASC, Skip ) )', "0"),
    ("Fastest 10", "IF ( NOT ISBLANK ( [Fast Rank] ) && [Fast Rank] <= 10, [Packs per Day (3M)] )", "#,0.0"),
    ("Slowest 10", "IF ( NOT ISBLANK ( [Slow Rank] ) && [Slow Rank] <= 10, [Packs per Day (3M)] )", "#,0.0"),
    ("Is Revenue Issue", "IF ( NOT ISBLANK ( [Net Revenue PM] ) && [Revenue Change %] < -0.05, 1, 0 )", "0"),
    ("Is Fulfilment Issue", "IF ( NOT ISBLANK ( [Fulfilment % LM] ) && [Fulfilment % LM] < 0.95, 1, 0 )", "0"),
    ("Issue Count", "SUMX ( VALUES ( Medicine[GenericName] ), [Is Revenue Issue] )\n    + SUMX ( VALUES ( Hospital[HospitalName] ), [Is Fulfilment Issue] )", "0"),
    ("Issues Button Text", '"Show issues (" & [Issue Count] & ")"', TXT),
    ("Empty State Text", 'IF ( [Issue Count] = 0,\n    "No issues this month: every medicine is within 5% of last month and every hospital is at or above 95% fulfilment.", "" )', TXT),
    ("Bar Color", 'IF ( [Is Revenue Issue] = 1, "#B42318", "#5B7083" )', TXT),
    ("Issue Revenue PM", "IF ( [Is Revenue Issue] = 1, [Net Revenue PM] )", USD),
    ("Issue Revenue LM", "IF ( [Is Revenue Issue] = 1, [Net Revenue LM] + 0 )", USD),
    ("Issue Revenue Change %", "IF ( [Is Revenue Issue] = 1, [Revenue Change %] )", PCT),
    ("Issue Fulfilment % LM", "IF ( [Is Fulfilment Issue] = 1, [Fulfilment % LM] )", PCT),
    ("Issue Unfulfilled Packs LM", "IF ( [Is Fulfilment Issue] = 1, [Unfulfilled Packs LM] )", NUM),
    ("Issue Forecast Accuracy % LM", "IF ( [Is Fulfilment Issue] = 1, [Forecast Accuracy % LM] )", PCT),
    ("Retail Packs", 'CALCULATE ( [Packs Sold], Channel[ChannelGroup] = "Retail" )', NUM),
    ("Hospital Pharmacy Packs", 'CALCULATE ( [Packs Sold], Channel[ChannelGroup] = "Hospital" )', NUM),
    ("E-commerce Packs", 'CALCULATE ( [Packs Sold], Channel[ChannelGroup] = "E-commerce" )', NUM),
    ("Hospital Consumption Packs", "[Consumed Packs]", NUM),
]
RELATIONSHIPS = [
    ("Sales", "SalesDateKey", "Date", "DateKey"), ("Demand", "DemandMonthKey", "Date", "DateKey"),
    ("Sales", "MedicineKey", "Medicine", "MedicineKey"), ("Demand", "MedicineKey", "Medicine", "MedicineKey"),
    ("Sales", "PharmacyKey", "Pharmacy", "PharmacyKey"), ("Sales", "SalesProfileKey", "Channel", "SalesProfileKey"),
    ("Demand", "HospitalKey", "Hospital", "HospitalKey"),
    ("Pharmacy", "Region", "Region", "Region"), ("Hospital", "Region", "Region", "Region"),
]


def dax_block(expr, indent):
    lines = expr.split("\n")
    if len(lines) == 1:
        return " " + lines[0], []
    return "", [indent + ln for ln in lines]


def table_tmdl(name, cols):
    out = [f"table {q(name)}", f"{T}lineageTag: {gid('t'+name)}", ""]
    for c, dt, summ, hidden, fmt in cols:
        out.append(f"{T}column {q(c)}")
        out.append(f"{T}{T}dataType: {dt}")
        if fmt:
            out.append(f"{T}{T}formatString: {fmt}")
        if hidden:
            out.append(f"{T}{T}isHidden")
        out.append(f"{T}{T}lineageTag: {gid('c'+name+c)}")
        out.append(f"{T}{T}summarizeBy: {summ}")
        out.append(f"{T}{T}sourceColumn: {c}")
        if (name, c) in SORT_BY:
            out.append(f"{T}{T}sortByColumn: {SORT_BY[(name, c)]}")
        out.append("")
    if name in EXTRA:
        out += EXTRA[name] + [""]
    types = ", ".join(f'{{"{c}", {MT[dt]}}}' for c, dt, *_ in cols)
    out += [f"{T}partition {q(name)} = m", f"{T}{T}mode: import", f"{T}{T}source =",
            f"{T*4}let",
            f"{T*4}    Source = Odbc.Query(GoldConnection, \"{VIEW_SQL[name]}\"),",
            f"{T*4}    Typed = Table.TransformColumnTypes(Source, {{{types}}})",
            f"{T*4}in",
            f"{T*4}    Typed", ""]
    return "\n".join(out)


def measures_tmdl():
    out = ["table _Measures", f"{T}lineageTag: {gid('tMeasures')}", ""]
    for name, expr, fmt in MEASURES:
        first, rest = dax_block(expr, T * 3)
        out.append(f"{T}measure {q(name)} ={first}")
        out += rest
        if fmt:
            out.append(f"{T}{T}formatString: {fmt}")
        out.append(f"{T}{T}lineageTag: {gid('m'+name)}")
        out.append("")
    out += [f"{T}column Placeholder", f"{T}{T}dataType: string", f"{T}{T}isHidden",
            f"{T}{T}lineageTag: {gid('cMeasuresPlaceholder')}", f"{T}{T}summarizeBy: none",
            f"{T}{T}sourceColumn: Placeholder", "",
            f"{T}partition _Measures = m", f"{T}{T}mode: import", f"{T}{T}source =",
            f"{T*4}let",
            f"{T*4}    Source = #table(type table [Placeholder = text], {{}})",
            f"{T*4}in",
            f"{T*4}    Source", ""]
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
    order = ["_Measures"] + list(TABLES)
    write(d / "model.tmdl", "\n".join([
        "model Model", f"{T}culture: en-US", f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
        f"{T}sourceQueryCulture: en-US", f"{T}dataAccessOptions", f"{T}{T}legacyRedirects",
        f"{T}{T}returnErrorValuesAsNull", ""] + [f"ref table {q(t)}" for t in order] + ["ref expression GoldConnection"]) + "\n")
    write(d / "expressions.tmdl",
          'expression GoldConnection = "Driver={DuckDB Driver};Database=D:\\pharma-bi\\gold.duckdb;access_mode=READ_ONLY;" '
          'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"{T}lineageTag: {gid('eGold')}\n")
    rels = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rels += [f"relationship {gid('r'+ft+fc+tt)}", f"{T}fromColumn: {q(ft)}.{q(fc)}", f"{T}toColumn: {q(tt)}.{q(tc)}", ""]
    write(d / "relationships.tmdl", "\n".join(rels))
    for name, cols in TABLES.items():
        write(d / "tables" / f"{name}.tmdl", table_tmdl(name, cols))
    write(d / "tables" / "_Measures.tmdl", measures_tmdl())


# ----------------------------------------------------------------------------- report (PBIR)
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"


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


def color(hexv):
    return {"solid": {"color": lit(hexv)}}


def color_fx(measure):
    return {"solid": {"color": {"expr": meas(measure)}}}


def proj(field, display=None):
    if "Measure" in field:
        ref = f"_Measures.{field['Measure']['Property']}"
    else:
        c = field["Column"]
        ref = f"{c['Expression']['SourceRef']['Entity']}.{c['Property']}"
    p = {"field": field, "queryRef": ref, "nativeQueryRef": ref.split(".", 1)[1]}
    if display:
        p["displayName"] = display
    return p


def props(**kw):
    return [{"properties": kw}]


class Page:
    def __init__(self, name, display, hidden=False):
        self.name, self.display, self.hidden, self.visuals, self.interactions = name, display, hidden, [], []
        self.z = 0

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
        page = {"$schema": f"{SCHEMA}/page/1.0.0/schema.json", "name": self.name, "displayName": self.display,
                "displayOption": "FitToPage", "height": 720, "width": 1280}
        if self.hidden:
            page["visibility"] = "HiddenInViewMode"
        if self.interactions:
            page["visualInteractions"] = [{"source": s, "target": t, "type": "NoFilter"} for s, t in self.interactions]
        write_json(pd / "page.json", page)
        for v in self.visuals:
            write_json(pd / "visuals" / v["name"] / "visual.json", v)


def title(text=None, fx=None, size=12):
    t = {"show": lit(True), "fontSize": lit(size)}
    t["text"] = {"expr": meas(fx)} if fx else lit(text)
    return {"title": props(**t)}


def plain_container(**extra):
    c = {"background": props(show=lit(False)), "border": props(show=lit(False)),
         "visualHeader": props(show=lit(False)), "title": props(show=lit(False))}
    c.update(extra)
    return c


def textbox(paragraphs):
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]}}


def run(text, size, bold=False, colour="#1D2939"):
    style = {"fontSize": f"{size}pt", "color": colour}
    if bold:
        style["fontWeight"] = "bold"
    return {"textRuns": [{"value": text, "textStyle": style}]}


def card(measure, display=None, size=28, colour_fx=None, show_label=True, label_size=11):
    labels = {"fontSize": lit(size)}
    if colour_fx:
        labels["color"] = color_fx(colour_fx)
    return {"visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(meas(measure), display)]}}},
            "objects": {"labels": props(**labels),
                        "categoryLabels": props(show=lit(show_label), fontSize=lit(label_size))}}


def query(roles, sort=None):
    q_ = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
    if sort:
        field, direction = sort
        q_["sortDefinition"] = {"sort": [{"field": field, "direction": direction}], "isDefaultSort": True}
    return q_


def button(text=None, text_fx=None, link=None):
    # Buttons need two entries per object: one without selector holding only "show",
    # one with selector id "default" holding the values. One combined entry is silently ignored.
    default = {"id": "default"}
    label = {"expr": meas(text_fx)} if text_fx else lit(text)
    visual = {"visualType": "actionButton",
              "objects": {
                  "text": [{"properties": {"show": lit(True)}},
                           {"properties": {"text": label, "fontSize": lit(11), "fontColor": color("#1D2939"),
                                           "horizontalAlignment": lit("left")}, "selector": default}],
                  "icon": [{"properties": {"show": lit(False)}},
                           {"properties": {"shapeType": lit("blank"), "placement": lit("left")}, "selector": default}],
                  "fill": [{"properties": {"show": lit(True)}},
                           {"properties": {"fillColor": color("#FFFFFF")}, "selector": default}],
                  "outline": [{"properties": {"show": lit(True)}},
                              {"properties": {"lineColor": color("#D0D5DD")}, "selector": default}]},
              "drillFilterOtherVisuals": True}
    container = {"visualLink": props(show=lit(True), **link),
                 "background": props(show=lit(False)), "border": props(show=lit(False))}
    return visual, container


def slicer(field, mode):
    return {"visualType": "slicer",
            "query": query({"Values": [proj(field)]}),
            "objects": {"data": props(mode=lit(mode))}}


def table_visual(fields, sort=None):
    return {"visualType": "tableEx", "query": query({"Values": [proj(f, d) for f, d in fields]}, sort=sort)}


def build_report(rp, theme_src):
    d = rp / "definition"
    write_json(rp / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../SDI.SemanticModel"}}})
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

    pages = []
    # ---------------- main page: filter pane on the left, content on the right
    p = Page("overview", "SDI Overview"); pages.append(p)
    L, W = 248, 1016  # content area: x from 248, 1016 wide
    p.add("pane", 0, 0, 232, 720, textbox([run(" ", 10)]),
          {"background": props(show=lit(True), color=color("#F2F4F7"), transparency=lit(0))})
    p.add("paneFilters", 16, 12, 200, 28, textbox([run("Filters", 13, bold=True)]))
    p.add("slicerMonth", 16, 44, 200, 96, slicer(col("Date", "MonthStartDate"), "Between"), title("Month range", size=10))
    p.add("slicerRegion", 16, 148, 200, 64, slicer(col("Region", "Region"), "Dropdown"), title("Region", size=10))
    p.add("slicerChannel", 16, 220, 200, 64, slicer(col("Channel", "ChannelGroup"), "Dropdown"),
          title("Channel (sales only)", size=10))
    p.add("paneActions", 16, 304, 200, 28, textbox([run("Actions", 13, bold=True)]))
    for k, (vname, kwargs) in enumerate([
            ("btnIssues", dict(text_fx="Issues Button Text", link=dict(type=lit("PageNavigation"), navigationSection=lit("needsAttention")))),
            ("btnWhy", dict(text="Why did it change?", link=dict(type=lit("PageNavigation"), navigationSection=lit("whyChange")))),
            ("btnData", dict(text="Show data", link=dict(type=lit("PageNavigation"), navigationSection=lit("underlyingData")))),
            ("btnReset", dict(text="Reset filters", link=dict(type=lit("ClearAllSlicers"))))]):
        v, c = button(**kwargs)
        p.add(vname, 16, 336 + k * 48, 200, 40, v, c)

    p.add("header", L, 6, 640, 50, textbox([
        run("Sales & Demand Intelligence: is demand being met?", 20, bold=True),
        run("For the demand planning lead: monthly view of all sales and hospital demand", 11, colour="#5B7083")]))
    p.add("freshness", L + 656, 16, W - 656, 28, card("Freshness Text", size=10, show_label=False), plain_container())
    kpis = [("Net Revenue LM", "Net revenue", "Revenue Change Text", "Revenue Color"),
            ("Gross Margin % LM", "Gross margin", "Margin Change Text", "Margin Color"),
            ("Forecast Accuracy % LM", "Forecast accuracy", "Accuracy Change Text", "Accuracy Color"),
            ("Fulfilment % LM", "Fulfilment", "Fulfilment Change Text", "Fulfilment Color")]
    kw = (W - 3 * 16) // 4
    for i, (m, label, txt, clr) in enumerate(kpis):
        x = L + i * (kw + 16)
        p.add(f"kpiValue{i}", x, 64, kw, 96, card(m, label, size=24, colour_fx=clr),
              {"border": props(show=lit(True), color=color("#D0D5DD"))})
        p.add(f"kpiChange{i}", x + 8, 126, kw - 16, 28, card(txt, size=10, colour_fx=clr, show_label=False), plain_container())
    cw = (W - 16) // 2
    axis = {"categoryAxis": props(fontSize=lit(10)), "valueAxis": props(start=lit(0), fontSize=lit(10)),
            "legend": props(show=lit(True), position=lit("Top"), fontSize=lit(10))}
    p.add("lineForecast", L, 172, cw, 250, {
        "visualType": "lineChart",
        "query": query({"Category": [proj(col("Date", "MonthStartDate"))],
                        "Y": [proj(meas("Forecast Packs"), "Forecast"), proj(meas("Consumed Packs"), "Consumed")],
                        "Tooltips": [proj(meas("Unfulfilled Packs")), proj(meas("Fulfilment %"))]},
                       sort=(col("Date", "MonthStartDate"), "Ascending")),
        "objects": dict(axis, categoryAxis=props(axisType=lit("Scalar"), fontSize=lit(10)))},
          title(fx="Title Forecast"))
    p.add("comboChannel", L + cw + 16, 172, cw, 250, {
        "visualType": "lineClusteredColumnComboChart",
        "query": query({"Category": [dict(proj(col("Channel", "ChannelGroup")), active=True), proj(col("Medicine", "TherapeuticClass")),
                                     proj(col("Medicine", "GenericName"))],
                        "Y": [proj(meas("Net Revenue"), "Net revenue")], "Y2": [proj(meas("Gross Margin %"), "Gross margin %")],
                        "Tooltips": [proj(meas("Revenue Change %"))]},
                       sort=(meas("Net Revenue"), "Descending")),
        "objects": dict(axis, labels=props(show=lit(True), fontSize=lit(10)),
                        lineStyles=props(strokeWidth=lit(0), showMarker=lit(True)),
                        valueAxis=props(start=lit(0), fontSize=lit(10), secStart=lit(0), secShowAxisTitle=lit(True),
                                        secTitleText=lit("Gross margin %")),
                        dataPoint=[{"properties": {"fill": color_fx("Bar Color")},
                                    "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}])},
          title(fx="Title Channel"))
    p.interactions += [("lineForecast", "comboChannel"), ("comboChannel", "lineForecast")]
    p.add("moversTitle", L, 432, W, 26, card("Title Movers", size=11, show_label=False), plain_container())
    for k, (vname, m, direction, label) in enumerate([("barFastest", "Fastest 10", "Descending", "Fastest 10 medicines"),
                                                     ("barSlowest", "Slowest 10", "Ascending", "Slowest 10 medicines")]):
        p.add(vname, L + k * (cw + 16), 460, cw, 250, {
            "visualType": "clusteredBarChart",
            # no tooltips: a never-blank tooltip measure would bring back every medicine as an empty row
            "query": query({"Category": [proj(col("Medicine", "Medicine Label"))], "Y": [proj(meas(m), "Packs per day")]},
                           sort=(meas(m), direction)),
            "objects": {"labels": props(show=lit(True), fontSize=lit(10)),
                        "categoryAxis": props(fontSize=lit(10)), "valueAxis": props(start=lit(0), fontSize=lit(10)),
                        "dataPoint": [{"properties": {"fill": color_fx("Mover Color")},
                                       "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]}},
              title(label))

    def back(page):
        v, c = button(text="Back", link=dict(type=lit("Back")))
        page.add("btnBack", 1132, 16, 128, 40, v, c)

    # ---------------- needs attention
    p = Page("needsAttention", "Needs attention", hidden=True); pages.append(p)
    p.add("header", 16, 8, 1000, 50, textbox([run("Needs attention: latest month vs the month before", 22, bold=True)]))
    back(p)
    p.add("tblMedicines", 16, 70, 1248, 290, table_visual([
        (col("Medicine", "GenericName"), "Medicine"), (col("Medicine", "TherapeuticClass"), "Class"),
        (meas("Issue Revenue PM"), "Revenue, previous month"), (meas("Issue Revenue LM"), "Revenue, latest month"),
        (meas("Issue Revenue Change %"), "Change")], sort=(meas("Issue Revenue Change %"), "Ascending")), title("Medicines with sales down more than 5%"))
    p.add("tblHospitals", 16, 372, 1248, 260, table_visual([
        (col("Hospital", "HospitalName"), "Hospital"), (col("Hospital", "Region"), "Region"),
        (meas("Issue Fulfilment % LM"), "Fulfilment"), (meas("Issue Unfulfilled Packs LM"), "Unfulfilled packs"),
        (meas("Issue Forecast Accuracy % LM"), "Forecast accuracy")], sort=(meas("Issue Fulfilment % LM"), "Ascending")), title("Hospitals below 95% fulfilment"))
    p.add("emptyState", 16, 640, 1248, 40, card("Empty State Text", size=12, show_label=False), plain_container())

    # ---------------- why did it change
    p = Page("whyChange", "Why did it change?", hidden=True); pages.append(p)
    p.add("header", 16, 8, 1000, 70, textbox([
        run("Why did it change?", 22, bold=True),
        run("Click + on a node and choose High value or Low value to let Power BI find the biggest driver.", 12, colour="#5B7083")]))
    back(p)
    p.add("treeRevenue", 16, 90, 1248, 300, {
        "visualType": "decompositionTreeVisual",
        "query": query({"Analyze": [proj(meas("Revenue Change USD"))],
                        "ExplainBy": [proj(col("Channel", "ChannelGroup")), proj(col("Pharmacy", "Region")),
                                      proj(col("Medicine", "TherapeuticClass")), proj(col("Medicine", "GenericName")),
                                      proj(col("Pharmacy", "PharmacyType")), proj(col("Channel", "CustomerSegment")),
                                      proj(col("Channel", "PayerType"))]})},
          title("Where did revenue change between the last two months?"))
    p.add("treeUnfulfilled", 16, 400, 1248, 300, {
        "visualType": "decompositionTreeVisual",
        "query": query({"Analyze": [proj(meas("Unfulfilled Packs"))],
                        "ExplainBy": [proj(col("Hospital", "Region")), proj(col("Hospital", "HospitalName")),
                                      proj(col("Medicine", "DiseaseCategory")), proj(col("Medicine", "GenericName"))]})},
          title("Where does unfulfilled hospital demand come from?"))

    # ---------------- medicine detail
    p = Page("medicineDetail", "Medicine detail", hidden=True); pages.append(p)
    p.add("header", 16, 8, 1000, 50, textbox([run("Medicine detail: demand from all four sources", 22, bold=True)]))
    back(p)
    p.add("lineSources", 16, 70, 1248, 320, {
        "visualType": "lineChart",
        "query": query({"Category": [proj(col("Date", "YearMonth"))],
                        "Y": [proj(meas("Retail Packs")), proj(meas("Hospital Pharmacy Packs")),
                              proj(meas("E-commerce Packs")), proj(meas("Hospital Consumption Packs"))]},
                       sort=(col("Date", "YearMonth"), "Ascending"))},
          title("Packs per month by source (hospital consumption overlaps hospital-pharmacy sales: do not add them)"))
    p.add("tblPrices", 16, 400, 900, 300, table_visual([
        (col("Medicine", "GenericName"), "Medicine"), (col("Medicine", "EffectiveFromDate"), "From"),
        (col("Medicine", "EffectiveToDate"), "To"), (col("Medicine", "RetailPriceUSD"), "Retail price"),
        (col("Medicine", "WholesalePriceUSD"), "Wholesale price"), (col("Medicine", "ProductStatus"), "Status"),
        (col("Medicine", "IsCurrent"), "Current")]), title("Price history (SCD2 versions)"))
    p.add("cardVelocity", 932, 400, 332, 140, card("Packs per Day (3M)", "Packs per day, last 3 months"),
          {"border": props(show=lit(True), color=color("#D0D5DD"))})
    p.add("cardMargin", 932, 556, 332, 140, card("Gross Margin %", "Gross margin"),
          {"border": props(show=lit(True), color=color("#D0D5DD"))})

    # ---------------- underlying data
    p = Page("underlyingData", "Underlying data", hidden=True); pages.append(p)
    p.add("header", 16, 8, 1000, 50, textbox([run("Underlying data", 22, bold=True)]))
    back(p)
    p.add("tblSales", 16, 70, 1248, 320, table_visual([
        (col("Sales", "SalesTransactionID"), "Transaction"), (col("Date", "FullDate"), "Date"),
        (col("Pharmacy", "PharmacyName"), "Pharmacy"), (col("Medicine", "GenericName"), "Medicine"),
        (col("Channel", "ChannelGroup"), "Channel"), (col("Sales", "QuantitySoldPacks"), "Packs"),
        (col("Sales", "NetSalesAmountUSD"), "Net sales"), (col("Sales", "GrossMarginUSD"), "Margin"),
        (col("Sales", "ReturnedQuantityPacks"), "Returned")]), title("Sales transactions"))
    p.add("tblDemand", 16, 400, 1248, 300, table_visual([
        (col("Demand", "HospitalDemandRecordID"), "Record"), (col("Date", "YearMonth"), "Month"),
        (col("Hospital", "HospitalName"), "Hospital"), (col("Medicine", "GenericName"), "Medicine"),
        (col("Demand", "ForecastDemandPacks"), "Forecast"), (col("Demand", "ConsumedQuantityPacks"), "Consumed"),
        (col("Demand", "RequestedQuantityPacks"), "Requested"), (col("Demand", "ReceivedQuantityPacks"), "Received"),
        (col("Demand", "UnfulfilledDemandPacks"), "Unfulfilled")]), title("Hospital demand rows"))

    write_json(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                            "pageOrder": [pg.name for pg in pages], "activePageName": "overview"})
    for pg in pages:
        pg.write(d)


def build_blank_report(rp):
    d = rp / "definition"
    write_json(rp / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../SDI.SemanticModel"}}})
    write_json(d / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write_json(d / "report.json", {"$schema": f"{SCHEMA}/report/2.0.0/schema.json",
                                   "themeCollection": {}, "settings": {}})
    write_json(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                            "pageOrder": ["page1"], "activePageName": "page1"})
    write_json(d / "pages" / "page1" / "page.json", {"$schema": f"{SCHEMA}/page/1.0.0/schema.json", "name": "page1",
                                                     "displayName": "Page 1", "displayOption": "FitToPage",
                                                     "height": 720, "width": 1280})


def main():
    if OUT.exists():  # rebuild from scratch, but keep the hand-written README and the hand-edited .pbix
        for item in OUT.iterdir():
            if item.name != "README.md" and item.suffix != ".pbix":
                shutil.rmtree(item) if item.is_dir() else item.unlink()
    build_model(OUT / "SDI.SemanticModel")
    build_report(OUT / "SDI.Report", REPO / "bi" / "powerbi" / "sdi_theme.json")
    build_blank_report(OUT / "SDI-ModelOnly.Report")
    for name, report in [("SDI.pbip", "SDI.Report"), ("SDI-ModelOnly.pbip", "SDI-ModelOnly.Report")]:
        write_json(OUT / name, {"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
                                "version": "1.0", "artifacts": [{"report": {"path": report}}],
                                "settings": {"enableAutoRecovery": True}})
    write(OUT / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    print("measures:", len(MEASURES), "files:", sum(1 for _ in OUT.rglob("*") if _.is_file()))


main()
