"""Generate the Phase 4 enterprise fact constellation diagram as SVG.

Run: python3 scripts/design/build_phase4_constellation_svg.py docs/diagrams/phase4_constellation.svg
PNG: rsvg-convert -z 1 docs/diagrams/phase4_constellation.svg -o docs/diagrams/phase4_constellation.png
Same style as the Phase 1 to 3 diagrams. The tables are the ones in IIC.Excel.xlsx.
"""
import sys
from xml.sax.saxutils import escape

OUT = sys.argv[1]
W, H = 2300, 1340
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
add('<title>Phase 4: Enterprise Fact Constellation</title>')
add('''<defs>
<filter id="sh" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy="1.5" stdDeviation="2" flood-color="#0f172a" flood-opacity="0.13"/></filter>
<marker id="crow" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="10" markerHeight="10" orient="auto-start-reverse"><path d="M0,6 L11,6 M11,0 L0,6 L11,12" fill="none" stroke="#334155" stroke-width="1.4"/></marker>
<style>
.rel{stroke:#334155;stroke-width:1.6;fill:none;marker-start:url(#crow)}
.out{stroke:#0F766E;stroke-width:1.8;fill:none;stroke-dasharray:6 4;marker-start:url(#crow)}
.lbl{font-size:11px;font-style:italic;fill:#475569}
</style></defs>''')
add(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')
add('<text x="40" y="44" font-size="25" font-weight="800" fill="#0F172A">Phase 4: Inventory Intelligence (IIC) · Enterprise Fact Constellation</text>')
add('<text x="40" y="68" font-size="13.5" fill="#475569">Nine facts from the three marts share dim_date, dim_medicine and dim_warehouse. The new fact_inventory_position is built from six of them '
    'across all three marts and holds the replenishment decision. Grey boxes already exist. Gold layer: gold.duckdb</text>')

FW, DXL, DW = 400, 900, 500          # side fact width, dimension column x and width
LX, RX = 40, 1860                     # left and right fact columns

# ---------------- new fact and its junk dimension
junk_y = 110
junk_bottom = box(LX, junk_y, FW, "junk_replenishment_action", "Junk dimension · 20 combinations + unknown", [
    ("PK", "ReplenishmentActionKey"), ("NK", "Action + StockBand"),
    ("", "Action: Hold · Write-off risk · Transfer in · Order · Excess · OK"), ("", "ActionPriority (1 = most urgent)"),
    ("", "StockBand: Stockout … Over 180 days · No demand"),
], "junk")
nf_y = 110
nf_bottom = box(700, nf_y, 900, "fact_inventory_position", "New · periodic snapshot · 1 row = 1 day × warehouse × medicine", [
    ("PK", "SnapshotDateKey + WarehouseKey + MedicineKey"), ("FK", "ReplenishmentActionKey"),
    ("S", "ClosingPacks · AvailablePacks"), ("A", "ShippedPacks · ReceivedPacks (day)"),
    ("N", "AvgDailyDemandPacks (90 days) · DaysOfSupply · LeadTimeDays"),
    ("N", "SalesTrendIndex · ForecastDailyDemandPacks · HospitalPressureFlag"),
    ("S", "SafetyStockPacks · ReorderPointPacks · RecommendedOrderPacks"),
    ("S", "NearExpiryPacks · ShortShelfLifePacks · ColdChainExposedPacks"),
    ("S", "StockValueUSD · AtRiskValueUSD"),
    ("", "Built from Phase 1 (sales, hospital demand), Phase 2 (inventory, batch, delivery), Phase 3 (lot trace)"),
], "fact")
path(f"M700,{nf_y+90} H{LX+FW}", label="ReplenishmentActionKey", lx=570, ly=nf_y + 82)

# ---------------- conformed dimensions (centre column)
DIMS = {}
DIMS["date"] = (470, box(DXL, 470, DW, "dim_date", "Conformed · role-playing · one row per day", [
    ("PK", "DateKey (YYYYMMDD)"), ("NK", "FullDate"), ("", "Year › Quarter › YearMonth › Date"),
    ("", "Roles: Snapshot · Sales · DemandMonth · Release · Delivery · Exposure …"),
], "date"))
DIMS["med"] = (700, box(DXL, 700, DW, "dim_medicine", "Conformed · SCD2 on cost, prices and status", [
    ("PK", "MedicineKey (one per version)"), ("NK", "MedicineID"), ("", "DiseaseCategory › TherapeuticClass › Medicine"),
    ("", "SafetyStockDays · ReorderReviewCycleDays · LeadTimeDays · MinShelfLifeDays"),
], "old"))
DIMS["wh"] = (930, box(DXL, 930, DW, "dim_warehouse", "Conformed · SCD1 · outrigger dim_location", [
    ("PK", "WarehouseKey"), ("NK", "WarehouseID"), ("", "WarehouseName · Capacity"), ("FK", "LocationKey › City › State › Region"),
], "old"))

# new fact -> dims (down the inner gaps)
for k, gx, lab in [("date", 1000, "SnapshotDateKey"), ("med", 870, "MedicineKey"), ("wh", 1430, "WarehouseKey")]:
    top = DIMS[k][0]
    if k == "date":
        path(f"M{gx},{nf_bottom} V{top}", label=lab, lx=gx + 8, ly=(nf_bottom + top) / 2 + 4, anchor="start")
    elif gx < DXL:
        path(f"M{gx},{nf_bottom} V{top+40} H{DXL}", label=lab, lx=gx - 6, ly=nf_bottom + 40, anchor="end")
    else:
        path(f"M{gx},{nf_bottom} V{top+40} H{DXL+DW}", label=lab, lx=gx + 6, ly=nf_bottom + 40, anchor="start")

# ---------------- existing facts on both sides
def side_fact(x, y, title, sub, rows, dims, gx, left, slot):
    bottom = box(x, y, FW, title, sub, rows, "old")
    cy = y + 30
    edge = x + FW if left else x
    for k in dims:
        top = DIMS[k][0]
        ey = top + 58 + slot * 12
        tx = DXL if left else DXL + DW
        path(f"M{edge},{cy} H{gx} V{ey} H{tx}")
    return bottom

side_fact(LX, 400, "fact_sales", "Phase 1 · transaction · 1 row = 1 sales line", [
    ("FK", "SalesDateKey · MedicineKey · PharmacyKey"), ("DD", "WarehouseLotID (-> warehouse)"), ("A", "QuantitySoldPacks -> sales trend"),
], ["date", "med"], 560, True, 0)
side_fact(LX, 640, "fact_hospital_demand", "Phase 1 · periodic snapshot · hospital × medicine × month", [
    ("FK", "DemandMonthKey · HospitalKey · MedicineKey"), ("A", "UnfulfilledDemandPacks -> hospital pressure"), ("A", "ForecastDemandPacks (comparison)"),
], ["date", "med"], 640, True, 1)
side_fact(LX, 880, "fact_warehouse_inventory", "Phase 2 · periodic snapshot · lot × day", [
    ("FK", "SnapshotDateKey · WarehouseKey · MedicineKey"), ("S", "Closing / Available packs"), ("A", "Shipped · Received · Expired packs"),
], ["date", "med", "wh"], 720, True, 2)
side_fact(RX, 110, "fact_manufacturing_batch", "Phase 2 · accumulating snapshot · 1 row = 1 batch", [
    ("FK", "BatchReleaseDateKey · MedicineKey · PlantKey"), ("A", "ReleasedQuantityPacks"), ("N", "DelayDays (actual lead time)"),
], ["date", "med"], 1760, False, 0)
side_fact(RX, 360, "fact_manufacturer_delivery", "Phase 2 · transaction · 1 row = 1 shipment line", [
    ("FK", "ActualDeliveryDateKey · MedicineKey · Dest. WarehouseKey"), ("A", "ShippedQuantityPacks · FreightCostUSD"), ("N", "TransitHours (actual lead time)"),
], ["date", "med", "wh"], 1680, False, 1)
side_fact(RX, 620, "fact_lot_trace", "Phase 3 · accumulating snapshot · 1 row = 1 lot", [
    ("FK", "LotReceiptDateKey · MedicineKey · WarehouseKey"), ("FK", "TraceStatusKey (excursion?)"), ("A", "ReceivedPacks · SoldPacks"),
], ["date", "med", "wh"], 1600, False, 2)
side_fact(RX, 880, "fact_thermal_exposure_hourly", "Phase 3 · periodic snapshot · device × hour", [
    ("FK", "ExposureDateKey · WarehouseKey · StorageZoneKey"), ("A", "BreachReadingCount · OutOfRangeMinutes"), ("", "Shares date and warehouse only"),
], ["date", "wh"], 1520, False, 3)

# ---------------- legend and notes (bottom)
lx, ly = 40, 1120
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
sw = [("fact", "New fact"), ("old", "Existing"), ("date", "Role-play"), ("junk", "Junk")]
for i, (k, txt) in enumerate(sw):
    cx = lx + 16 + i * 120
    add(f'<rect x="{cx}" y="{ly+152}" width="14" height="14" rx="3" fill="{THEME[k][0]}"/>')
    add(f'<text x="{cx+20}" y="{ly+164}" font-size="11.5" fill="#334155">{txt}</text>')
add(f'<path class="rel" d="M{lx+16},{ly+185} H{lx+66}"/><text x="{lx+74}" y="{ly+189}" font-size="11.5" fill="#334155">many side = fact</text>')

nx, ny = 620, 1120
add(f'<rect x="{nx}" y="{ny}" width="1640" height="200" rx="10" fill="#F8FAFC" stroke="#CBD5E1"/>')
add(f'<text x="{nx+16}" y="{ny+26}" font-size="13" font-weight="700" fill="#0F172A">How to read it</text>')
notes = [
    "• A constellation is several facts sharing conformed dimensions. Any two facts here can be compared on date, medicine or warehouse by summing each one on its own first (drill-across).",
    "• Demand level = warehouse outbound (90 days). The 05 sales are a 6.9% sample of it, so they give only the trend (30 vs 60 days, 0.8 to 1.25); 06 has no warehouse, so its unfulfilled demand is a per-medicine flag (+25% safety stock).",
    "• Lead time = ManufacturingLeadTimeDays + average DelayDays (fact_manufacturing_batch) + average TransitHours / 24 (fact_manufacturer_delivery), as known on the snapshot day.",
    "• Reorder point = forecast × lead time + safety stock (forecast × SafetyStockDays). Cold-chain exposed packs come from lots with an excursion in fact_lot_trace; short-shelf-life packs are under MinimumRemainingShelfLifeDays.",
    "• fact_sales reaches the warehouse only through WarehouseLotID (500,000 of 500,000 lines resolve); fact_hospital_demand and fact_manufacturing_batch have no warehouse.",
    "• Stock, safety stock and value are semi-additive: add them across warehouses and medicines, but take one day (the last) over time. Days of supply and lead time are never added.",
]
for i, t in enumerate(notes):
    add(f'<text x="{nx+16}" y="{ny+54+i*22}" font-size="12" fill="#334155" xml:space="preserve">{escape(t)}</text>')

add('</svg>')
open(OUT, "w").write("\n".join(parts))
print("wrote", OUT)
