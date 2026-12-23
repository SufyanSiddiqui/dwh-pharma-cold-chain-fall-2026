"""Generate the Phase 3 TCI (traceability and cold chain) constellation diagram as SVG.

Run: python3 scripts/design/build_phase3_star_schema_svg.py docs/diagrams/phase3_tci_star_schema.svg
PNG: rsvg-convert -z 1 docs/diagrams/phase3_tci_star_schema.svg -o docs/diagrams/phase3_tci_star_schema.png
Same style as the Phase 1 and Phase 2 diagrams. The tables are the ones in TCI.Excel.xlsx.
"""
import sys
from xml.sax.saxutils import escape

OUT = sys.argv[1]
W, H = 2300, 1330
LINE = 17.5
HEAD = 40

THEME = {
    "fact":   ("#1E3A8A", "#EEF2FF"),
    "old":    ("#475569", "#F1F5F9"),   # fact or dimension that already exists from Phase 2
    "dim":    ("#166534", "#F0FDF4"),
    "date":   ("#B45309", "#FFFBEB"),
    "junk":   ("#6B21A8", "#FAF5FF"),
    "outrig": ("#0F766E", "#F0FDFA"),
}
TAG = {
    "PK": ("PK", "#B91C1C"), "FK": ("FK", "#1D4ED8"), "DD": ("DD", "#7C3AED"),
    "NK": ("NK", "#0F766E"), "A": ("Σ", "#15803D"), "S": ("~Σ", "#B45309"),
    "N": ("ø", "#64748B"), "S2": ("2", "#BE185D"), "": ("", "#000"),
}
parts = []


def add(s):
    parts.append(s)


def box(x, y, w, title, subtitle, rows, kind):
    dark, light = THEME[kind]
    h = HEAD + 22 + len(rows) * LINE + 12
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{light}" stroke="{dark}" stroke-width="2" filter="url(#sh)"/>')
    add(f'<path d="M{x},{y+10} a10,10 0 0 1 10,-10 h{w-20} a10,10 0 0 1 10,10 v{HEAD-10} h-{w} z" fill="{dark}"/>')
    add(f'<text x="{x+w/2}" y="{y+26}" text-anchor="middle" font-size="15" font-weight="800" fill="#fff">{escape(title)}</text>')
    add(f'<text x="{x+w/2}" y="{y+HEAD+16}" text-anchor="middle" font-size="11.5" font-style="italic" fill="{dark}">{escape(subtitle)}</text>')
    ty = y + HEAD + 22
    for tag, name in rows:
        ty += LINE
        lab, col = TAG[tag]
        if lab:
            add(f'<rect x="{x+10}" y="{ty-12.5}" width="24" height="15" rx="3" fill="#fff" stroke="{col}" stroke-width="1"/>')
            add(f'<text x="{x+22}" y="{ty-1.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{col}">{lab}</text>')
        add(f'<text x="{x+42}" y="{ty}" font-size="12.5" fill="#0F172A">{escape(name)}</text>')
    return y + h


def path(d, cls="rel", label=None, lx=None, ly=None, anchor="middle"):
    add(f'<path class="{cls}" d="{d}"/>')
    if label:
        add(f'<text x="{lx}" y="{ly}" class="lbl" text-anchor="{anchor}">{escape(label)}</text>')


add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Inter, \'Segoe UI\', Helvetica, Arial, sans-serif">')
add('<title>Phase 3 TCI: Fact Constellation</title>')
add('''<defs>
<filter id="sh" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy="1.5" stdDeviation="2" flood-color="#0f172a" flood-opacity="0.13"/></filter>
<marker id="crow" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="10" markerHeight="10" orient="auto-start-reverse"><path d="M0,6 L11,6 M11,0 L0,6 L11,12" fill="none" stroke="#334155" stroke-width="1.4"/></marker>
<style>
.rel{stroke:#334155;stroke-width:1.8;fill:none;marker-start:url(#crow)}
.out{stroke:#0F766E;stroke-width:1.8;fill:none;stroke-dasharray:6 4;marker-start:url(#crow)}
.lbl{font-size:11px;font-style:italic;fill:#475569}
</style></defs>''')
add(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')
add('<text x="40" y="44" font-size="25" font-weight="800" fill="#0F172A">Phase 3: Traceability &amp; Cold-Chain Integrity (TCI) · Fact Constellation</text>')
add('<text x="40" y="68" font-size="13.5" fill="#475569">Sensor readings are rolled up to hours, and every lot in the warehouse is traced back to its batch, plant and carrier and forward to its sales. '
    'Grey boxes already exist from Phase 2. Gold layer: gold.duckdb</text>')

FW = 400
MX, DX, IX = 40, 940, 1860       # three fact columns
GX1, GX2, GW = 520, 1440, 280    # dimension columns in the two gaps

# ---------------- row 1: junk dims above the outer facts, date in the middle
top = 95
jr_bottom = box(MX, top, FW, "junk_reading_status", "Junk dimension · max 120 combinations", [
    ("PK", "ReadingStatusKey"), ("", "AlertSeverity · ReadingQuality"),
    ("", "BreachType (None / Temperature / Humidity / Both / Shock)"), ("", "DoorOpenFlag · LateArrivalFlag"),
], "junk")
date_bottom = box(700, top, 900, "dim_date", "Conformed with Phase 1 and 2 · role-playing · one row per day", [
    ("PK", "DateKey (YYYYMMDD)"), ("NK", "FullDate"), ("", "Year › Quarter › YearMonth › Date"),
    ("", "Roles: Exposure · LotReceipt · Dispatch · Delivery · Expiry · FirstSale · LastSale"),
], "date")
jt_bottom = box(IX, top, FW, "junk_trace_status", "Junk dimension · 6 combinations", [
    ("PK", "TraceStatusKey"), ("", "ExposureStatus (Monitored - clean / - excursion / Not monitored)"),
    ("", "StorageClass (Cold chain / Ambient)"),
], "junk")

# ---------------- row 2: the three facts
fy = 340
iot_bottom = box(MX, fy, FW, "fact_iot_reading", "Transaction · 1 row = 1 sensor reading", [
    ("PK", "SensorReadingID"), ("DD", "ShipmentID · SSCC18"), ("DD", "EventTimestampUTC · IngestionTimestampUTC"),
    ("FK", "ReadingDateKey · TimeOfDayKey"), ("FK", "DeviceKey"), ("FK", "StorageZoneKey (-1 in transit)"),
    ("FK", "WarehouseKey · CarrierKey (-1 in zones)"), ("FK", "ReadingStatusKey"),
    ("N", "TemperatureC · RelativeHumidityPct · ShockG"), ("N", "Allowed min / max temperature · max humidity"),
    ("N", "TempDeviationC · HumidityOverPct *"), ("N", "Battery · Signal · DataLatencySeconds"),
    ("", "* derived in Silver from the limits on the reading"),
], "fact")
hr_bottom = box(DX, fy, FW, "fact_thermal_exposure_hourly", "Periodic snapshot · 1 row = 1 device × hour", [
    ("PK", "ExposureDateKey + TimeOfDayKey + DeviceKey"), ("DD", "ShipmentID"),
    ("FK", "StorageZoneKey (-1 in transit)"), ("FK", "WarehouseKey"), ("FK", "CarrierKey (-1 in zones)"),
    ("A", "Reading · ValidReading · LateReading counts"),
    ("A", "BreachReadingCount · TempBreach · HumidityBreach"), ("A", "ShockEventCount · Critical · Warning alerts"),
    ("A", "OutOfRangeMinutes *"), ("N", "Min / Avg / Max TempC · MaxHumidityPct"),
    ("N", "MaxTempDeviationC · MaxShockG"), ("N", "ReadingIntervalMinutes"),
    ("", "* breach readings × minutes between readings (estimate)"),
], "fact")
lot_bottom = box(IX, fy, FW, "fact_lot_trace", "Accumulating snapshot · 1 row = 1 warehouse lot", [
    ("PK", "WarehouseLotID"), ("DD", "ProductionBatchID"), ("DD", "InboundShipmentID · LineNumber"),
    ("FK", "Dispatch · Delivery · LotReceipt date keys"), ("FK", "FirstSale · LastSale · Expiry date keys"),
    ("FK", "MedicineKey · PlantKey · CarrierKey"), ("FK", "WarehouseKey · StorageZoneKey · TraceStatusKey"),
    ("A", "ReceivedPacks · SoldPacks"), ("A", "ZoneBreachReadings · ZoneOutOfRangeMinutes"),
    ("A", "TransitShockEvents"), ("N", "PharmaciesServed (distinct)"),
    ("", "Row is updated as sales and readings arrive"),
], "fact")

# ---------------- dimensions in the gaps
dev_y = 395
dev_bottom = box(GX1, dev_y, GW, "dim_device", "SCD1 · 891 loggers", [
    ("PK", "DeviceKey"), ("NK", "DeviceID"), ("", "DeviceType"), ("", "AssetType (Warehouse zone / Shipment)"),
], "dim")
tod_y = 585
tod_bottom = box(GX1, tod_y, GW, "dim_time_of_day", "24 hours + unknown", [
    ("PK", "TimeOfDayKey (0-23)"), ("", "HourOfDay · HourLabel"), ("", "DayPart (Night … Evening)"),
], "dim")
zone_y = 395
zone_bottom = box(GX2, zone_y, GW, "dim_storage_zone", "SCD1 · 04 zones + 07 loggers", [
    ("PK", "StorageZoneKey"), ("NK", "StorageZoneID"), ("FK", "WarehouseKey"),
    ("", "ZoneType (Cold chain / Ambient)"), ("", "StorageCondition (2-8 C / 15-25 C)"),
    ("", "Min / Max temperature · Max humidity"), ("", "HasLogger · ZoneSource"),
], "dim")
wh_y = 640
wh_bottom = box(GX2, wh_y, GW, "dim_warehouse", "Phase 2 · conformed · SCD1", [
    ("PK", "WarehouseKey"), ("NK", "WarehouseID"), ("", "WarehouseName · Capacity"), ("FK", "LocationKey › Region"),
], "old")
car_y = 835
car_bottom = box(GX2, car_y, GW, "dim_carrier", "SCD1 · replaces dim_vehicle", [
    ("PK", "CarrierKey"), ("NK", "CarrierID"), ("", "CarrierName"), ("", "TransportMode"),
], "dim")

# ---------------- bottom row: reused Phase 2 dimensions and the delivery fact
r3 = 905
med_bottom = box(700, r3, 330, "dim_medicine", "Phase 2 · conformed · SCD2", [
    ("PK", "MedicineKey"), ("NK", "MedicineID"), ("", "DiseaseCategory › Class › Medicine"),
    ("", "ColdChainFlag · storage limits"),
], "old")
plant_bottom = box(1070, r3, 300, "dim_plant", "Phase 2 · SCD1", [
    ("PK", "PlantKey"), ("NK", "PlantID"), ("", "PlantName · PlantGLN"),
], "old")
dly = 870
del_bottom = box(IX, dly, FW, "fact_manufacturer_delivery", "Phase 2 fact, reused · 1 row = 1 shipment line", [
    ("PK", "ShipmentID + ShipmentLineNumber"), ("DD", "CarrierID (joins dim_carrier)"),
    ("FK", "ActualDeliveryDateKey · DestinationWarehouseKey"), ("FK", "ShipmentProfileKey (OTIF)"),
    ("A", "ShippedQuantityPacks · FreightCostUSD"), ("N", "TransitHours"),
], "old")

# ---------------- relationships
mid = lambda a, b: (a + b) / 2
path(f"M{MX+200},{fy} V{jr_bottom}", label="ReadingStatusKey", lx=MX + 208, ly=mid(jr_bottom, fy) + 4, anchor="start")
path(f"M{IX+200},{fy} V{jt_bottom}", label="TraceStatusKey", lx=IX + 208, ly=mid(jt_bottom, fy) + 4, anchor="start")
path(f"M{MX+330},{fy} V{fy-25} H760 V{date_bottom}", label="ReadingDateKey", lx=MX + 338, ly=fy - 32, anchor="start")
path(f"M{DX+200},{fy} V{date_bottom}", label="ExposureDateKey", lx=DX + 208, ly=mid(date_bottom, fy) + 4, anchor="start")
path(f"M{IX+60},{fy} V{fy-25} H1540 V{date_bottom}", label="6 date roles", lx=IX + 52, ly=fy - 32, anchor="end")
dy1 = dev_y + 24
path(f"M{MX+FW},{dy1} H{GX1}", label="DeviceKey", lx=mid(MX + FW, GX1), ly=dy1 - 8)
path(f"M{DX},{dy1} H{GX1+GW}", label="DeviceKey", lx=mid(GX1 + GW, DX), ly=dy1 - 8)
ty1 = tod_y + 24
path(f"M{MX+FW},{ty1} H{GX1}", label="TimeOfDayKey", lx=mid(MX + FW, GX1), ly=ty1 - 8)
path(f"M{DX},{ty1} H{GX1+GW}", label="TimeOfDayKey", lx=mid(GX1 + GW, DX), ly=ty1 - 8)
zy = zone_y + 24
path(f"M{DX+FW},{zy} H{GX2}", label="StorageZoneKey", lx=mid(DX + FW, GX2), ly=zy - 8)
path(f"M{IX},{zy} H{GX2+GW}", label="StorageZoneKey", lx=mid(GX2 + GW, IX), ly=zy - 8)
wy = wh_y + 24
cy1 = car_y + 24
path(f"M{DX+360},{hr_bottom} V{wy} H{GX2}", label="WarehouseKey", lx=GX2 - 8, ly=wy - 8, anchor="end")
path(f"M{IX+30},{lot_bottom} V{wy} H{GX2+GW}", label="WarehouseKey", lx=GX2 + GW + 8, ly=wy - 8, anchor="start")
path(f"M{DX+280},{hr_bottom} V{cy1} H{GX2}", label="CarrierKey", lx=GX2 - 8, ly=cy1 - 8, anchor="end")
path(f"M{IX+70},{lot_bottom} V{cy1} H{GX2+GW}", label="CarrierKey", lx=GX2 + GW + 8, ly=cy1 - 8, anchor="start")
cdy = dly + 60
path(f"M{IX},{cdy} H{GX2+GW}", label="CarrierID", lx=mid(GX2 + GW, IX), ly=cdy - 8)
# outrigger: zone -> warehouse
path(f"M{GX2+GW/2},{zone_bottom} V{wh_y}", cls="out")
add(f'<text x="{GX2+GW/2+8}" y="{mid(zone_bottom, wh_y)+4}" class="lbl" fill="#0F766E">WarehouseKey</text>')
# medicine and plant -> lot fact
path(f"M{IX+300},{lot_bottom} V{r3-30} H865 V{r3}", label="MedicineKey", lx=IX + 308, ly=lot_bottom + 24, anchor="start")
path(f"M{IX+120},{lot_bottom} V{r3-60} H1220 V{r3}", label="PlantKey", lx=IX + 128, ly=lot_bottom + 24, anchor="start")

# ---------------- legend and notes (bottom)
lx, ly = 40, 1100
add(f'<rect x="{lx}" y="{ly}" width="520" height="200" rx="10" fill="#F8FAFC" stroke="#CBD5E1"/>')
add(f'<text x="{lx+16}" y="{ly+26}" font-size="13" font-weight="700" fill="#0F172A">Legend</text>')
items = [("PK", "primary key"), ("FK", "foreign key"), ("DD", "degenerate dim"), ("NK", "natural key"),
         ("A", "fully additive"), ("S", "semi-additive"), ("N", "non-additive"), ("S2", "SCD Type 2 attribute")]
for i, (t, txt) in enumerate(items):
    cx = lx + 16 + (i % 2) * 240
    cy = ly + 52 + (i // 2) * 24
    lab, col = TAG[t]
    add(f'<rect x="{cx}" y="{cy-12.5}" width="24" height="15" rx="3" fill="#fff" stroke="{col}"/>')
    add(f'<text x="{cx+12}" y="{cy-1.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{col}">{lab}</text>')
    add(f'<text x="{cx+32}" y="{cy}" font-size="12" fill="#334155">{txt}</text>')
sw = [("fact", "New fact"), ("dim", "New dim"), ("old", "From Phase 2"), ("date", "Role-play"), ("junk", "Junk")]
for i, (k, txt) in enumerate(sw):
    cx = lx + 16 + i * 98
    add(f'<rect x="{cx}" y="{ly+152}" width="14" height="14" rx="3" fill="{THEME[k][0]}"/>')
    add(f'<text x="{cx+20}" y="{ly+164}" font-size="11.5" fill="#334155">{txt}</text>')
add(f'<path class="out" d="M{lx+16},{ly+185} H{lx+60}" style="marker-start:none"/><text x="{lx+68}" y="{ly+189}" font-size="11.5" fill="#334155">outrigger link</text>')
add(f'<path class="rel" d="M{lx+220},{ly+185} H{lx+270}"/><text x="{lx+278}" y="{ly+189}" font-size="11.5" fill="#334155">many side = fact</text>')

nx, ny = 620, 1100
add(f'<rect x="{nx}" y="{ny}" width="1100" height="200" rx="10" fill="#F8FAFC" stroke="#CBD5E1"/>')
add(f'<text x="{nx+16}" y="{ny+26}" font-size="13" font-weight="700" fill="#0F172A">How to read it</text>')
notes = [
    "• One pack can be followed left to right: ProductionBatchID and WarehouseLotID are on fact_lot_trace, the shipment line (Phase 2) and the lot snapshots (Phase 2).",
    "• fact_lot_trace takes its sales from fact_sales (Phase 1) through WarehouseLotID, and its zone exposure from fact_thermal_exposure_hourly.",
    "• Zone loggers cover 24 zones, but the warehouse file has 84 zones. Lots in a zone without a logger get ExposureStatus = Not monitored (it does not mean clean).",
    "• In-transit rows have StorageZoneKey = -1 and warehouse readings have CarrierKey = -1 (unknown member). dim_carrier replaces dim_vehicle: the data has no vehicle.",
    "• fact_iot_reading stays in Gold for drill-down; Power BI reads the hourly fact, the lot fact and the Phase 2 delivery fact.",
    "• Counts and minutes add up over time and across devices; temperatures and humidity never do (use MIN, MAX or AVG).",
]
for i, t in enumerate(notes):
    add(f'<text x="{nx+16}" y="{ny+54+i*22}" font-size="12" fill="#334155" xml:space="preserve">{escape(t)}</text>')

add('</svg>')
open(OUT, "w").write("\n".join(parts))
print("wrote", OUT)
