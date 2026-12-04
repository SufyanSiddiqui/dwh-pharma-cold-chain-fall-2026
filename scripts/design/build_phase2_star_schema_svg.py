"""Generate the Phase 2 IER constellation (star schema) diagram as SVG.

Run: python3 scripts/design/build_phase2_star_schema_svg.py docs/diagrams/phase2_ier_star_schema.svg
PNG: rsvg-convert -z 2 docs/diagrams/phase2_ier_star_schema.svg -o docs/diagrams/phase2_ier_star_schema.png
Source of truth: sql/gold/inventory/ddl/01_create_gold_ier.sql (same style as the Phase 1 diagram).
"""
import sys
from xml.sax.saxutils import escape

OUT = sys.argv[1]
W, H = 2200, 1140
LINE = 17.5          # line height for attribute rows
HEAD = 40            # title bar height

THEME = {
    "fact":   ("#1E3A8A", "#EEF2FF"),
    "dim":    ("#166534", "#F0FDF4"),
    "date":   ("#B45309", "#FFFBEB"),
    "junk":   ("#6B21A8", "#FAF5FF"),
    "outrig": ("#0F766E", "#F0FDFA"),
}
TAG = {  # tag -> (label, color)
    "PK": ("PK", "#B91C1C"), "FK": ("FK", "#1D4ED8"), "DD": ("DD", "#7C3AED"),
    "NK": ("NK", "#0F766E"), "A": ("Σ", "#15803D"), "S": ("~Σ", "#B45309"),
    "N": ("ø", "#64748B"), "S2": ("2", "#BE185D"), "": ("", "#000"),
}

parts = []


def add(s):
    parts.append(s)


def box(x, y, w, title, subtitle, rows, kind):
    """Draw a table box; return its bottom y."""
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
add('<title>Phase 2 IER: Fact Constellation</title>')
add('''<defs>
<filter id="sh" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy="1.5" stdDeviation="2" flood-color="#0f172a" flood-opacity="0.13"/></filter>
<marker id="crow" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="10" markerHeight="10" orient="auto-start-reverse"><path d="M0,6 L11,6 M11,0 L0,6 L11,12" fill="none" stroke="#334155" stroke-width="1.4"/></marker>
<style>
.rel{stroke:#334155;stroke-width:1.8;fill:none;marker-start:url(#crow)}
.out{stroke:#0F766E;stroke-width:1.8;fill:none;stroke-dasharray:6 4;marker-start:url(#crow)}
.lbl{font-size:11px;font-style:italic;fill:#475569}
</style></defs>''')
add(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')
add('<text x="40" y="44" font-size="25" font-weight="800" fill="#0F172A">Phase 2: Inventory, Expiry &amp; Replenishment (IER) · Fact Constellation</text>')
add('<text x="40" y="68" font-size="13.5" fill="#475569">Three facts follow one pack: made in a plant → shipped to a warehouse → held as a lot, counted daily. '
    'They share Date, Medicine, Plant and Warehouse → drill-across. Gold layer: gold.duckdb</text>')

# columns: facts at x 40 / 900 / 1760 (w 380); dimensions in the two gaps, 100 px from each fact
FW, GX1, GX2, GW = 380, 520, 1380, 280
MX, DX, IX = 40, 900, 1760

# ---------------- top row: date in the middle, the junk dims of the outer facts on the sides
top = 95
jb_bottom = box(MX, top, FW, "junk_batch_quality", "Junk dimension · flags of a batch", [
    ("PK", "BatchQualityKey"), ("", "BatchStatus · QualityTestStatus"),
    ("", "DeviationFlag · ManufacturingPriority"),
], "junk")
date_bottom = box(700, top, 800, "dim_date", "Conformed with Phase 1 · role-playing · one row per day", [
    ("PK", "DateKey (YYYYMMDD)"), ("NK", "FullDate"), ("", "Year › Quarter › YearMonth › Date"),
    ("", "MonthName · MonthStartDate · WeekOfYear · DayName · IsWeekend"),
    ("", "Roles: Snapshot · LotReceipt · Expiry · Production · Dispatch · Delivery (+ order, plan, QC dates)"),
], "date")
ji_bottom = box(IX, top, FW, "junk_inventory_status", "Junk dimension · ≤ 200 combinations", [
    ("PK", "InventoryStatusKey"), ("", "StockStatusFlag (Stockout / Low / Normal / Over)"),
    ("", "ExpiryRiskBucket (Expired … >90 days)"), ("", "FEFOComplianceFlag · InventoryStatus"),
], "junk")

# ---------------- middle row: the three facts, in process order
fy = 345
mfg_bottom = box(MX, fy, FW, "fact_manufacturing_batch", "Accumulating snapshot · 1 row = 1 manufacturing order", [
    ("PK", "ManufacturingOrderID"), ("DD", "ProductionBatchID"),
    ("FK", "OrderDate · PlannedStart · PlannedCompletion keys"),
    ("FK", "ActualStart · ActualCompletion (production) keys"),
    ("FK", "QualitySample · BatchRelease · Expiry date keys"),
    ("FK", "MedicineKey"), ("FK", "PlantKey"), ("FK", "BatchQualityKey"),
    ("A", "Planned · Actual · Released · Rejected Packs"),
    ("A", "Labor · Material · Overhead Cost USD"), ("A", "TotalManufacturingCostUSD"),
    ("N", "CostPerReleasedPackUSD"), ("N", "YieldPct · DelayDays"),
    ("", "Row is replaced when a newer file updates the order"),
], "fact")
del_bottom = box(DX, fy, FW, "fact_manufacturer_delivery", "Transaction · 1 row = 1 shipment line (plant → warehouse)", [
    ("PK", "ShipmentID + ShipmentLineNumber"),
    ("DD", "ManufacturingOrderID · ProductionBatchID"), ("DD", "CarrierID · SSCC18"),
    ("FK", "Dispatch · PromisedDelivery · ActualDelivery keys"),
    ("FK", "MedicineKey"), ("FK", "OriginPlantKey"), ("FK", "DestinationWarehouseKey"), ("FK", "ShipmentProfileKey"),
    ("A", "Shipped · Received Packs"), ("A", "Damaged · Short Packs"), ("A", "FreightCostUSD"),
    ("N", "TransitHours · DistanceMiles"), ("N", "FreightCostPerPackUSD"),
    ("", "Received + Damaged + Short = Shipped (checked)"),
], "fact")
inv_bottom = box(IX, fy, FW, "fact_warehouse_inventory", "Periodic snapshot · 1 row = 1 lot × warehouse × day", [
    ("PK", "InventorySnapshotID (unique: day + lot)"),
    ("FK", "SnapshotDate · LotReceiptDate · Expiry keys"),
    ("FK", "WarehouseKey"), ("FK", "MedicineKey"), ("FK", "InventoryStatusKey"),
    ("DD", "WarehouseLotID · ProductionBatchID"), ("DD", "InboundShipmentID · LineNumber"),
    ("S", "Opening · Closing Packs"), ("S", "Available · Reserved · Quarantine Packs"),
    ("A", "Received · Shipped · TransferIn · TransferOut"), ("A", "Damaged · Expired · Adjustment Packs"),
    ("N", "SafetyStock · ReorderPoint · MaxStock *"), ("N", "DaysOfSupply * · DaysToExpiry"),
    ("", "* derived in Silver (not in the source file)"),
], "fact")

# ---------------- dimensions between the facts
plant_y = 400
plant_bottom = box(GX1, plant_y, GW, "dim_plant", "SCD1 · source has ID, name, GLN", [
    ("PK", "PlantKey"), ("NK", "PlantID"), ("", "PlantName · PlantGLN"),
], "dim")
sp_y = 590
sp_bottom = box(GX1, sp_y, GW, "junk_shipment_profile", "Junk dimension · flags of a line", [
    ("PK", "ShipmentProfileKey"), ("", "TransportMode · ColdChainRequiredFlag"),
    ("", "OnTime · InFull · OTIF flags"), ("", "TemperatureExcursionFlag"),
], "junk")
wh_y = 400
wh_bottom = box(GX2, wh_y, GW, "dim_warehouse", "SCD1 · regional distribution centre", [
    ("PK", "WarehouseKey"), ("NK", "WarehouseID"), ("", "WarehouseName · WarehouseGLN"),
    ("", "WarehouseTotalCapacityPacks"), ("FK", "LocationKey"),
], "dim")
loc_y = 640
loc_bottom = box(GX2, loc_y, GW, "dim_location", "Outrigger · shared with Phase 1", [
    ("PK", "LocationKey"), ("NK", "City + State"), ("", "Country › Region › State › City"),
], "outrig")

# ---------------- bottom row: medicine in the middle, legend and notes on the sides
med_y = 905
med_bottom = box(700, med_y, 800, "dim_medicine", "Conformed with Phase 1 · SCD2 on cost, prices, status · Phase 2 columns are SCD1", [
    ("PK", "MedicineKey (one row per version)"), ("NK", "MedicineID"),
    ("", "DiseaseCategory › TherapeuticClass › GenericName · ColdChainFlag · PackSize"),
    ("S2", "UnitManufacturingCost · WholesalePrice · RetailPrice · ProductStatus"),
    ("", "+ Phase 2: InternalSKU · storage temperature and humidity · ShelfLifeMonths"),
    ("", "+ Phase 2: PrimaryPlant / Supplier · LeadTime · SafetyStockDays · ReviewCycle"),
    ("", "EffectiveFrom · EffectiveTo · IsCurrent"),
], "dim")

# ---------------- relationships (crow's foot = many side at the fact)
mid = lambda a, b: (a + b) / 2
# junk dims on top -> outer facts
path(f"M{MX+190},{fy} V{jb_bottom}", label="BatchQualityKey", lx=MX + 198, ly=mid(jb_bottom, fy) + 4, anchor="start")
path(f"M{IX+190},{fy} V{ji_bottom}", label="InventoryStatusKey", lx=IX + 198, ly=mid(ji_bottom, fy) + 4, anchor="start")
# dim_date -> each fact (several roles each)
path(f"M{MX+330},{fy} V{fy-25} H740 V{date_bottom}", label="8 date roles", lx=MX + 338, ly=fy - 32, anchor="start")
path(f"M{DX+190},{fy} V{date_bottom}", label="3 date roles", lx=DX + 198, ly=mid(date_bottom, fy) + 4, anchor="start")
path(f"M{IX+50},{fy} V{fy-25} H1460 V{date_bottom}", label="3 date roles", lx=IX + 42, ly=fy - 32, anchor="end")
# plant -> manufacturing and delivery
py = plant_y + 70
path(f"M{MX+FW},{py} H{GX1}", label="PlantKey", lx=mid(MX + FW, GX1), ly=py - 8)
path(f"M{DX},{py} H{GX1+GW}", label="OriginPlantKey", lx=mid(GX1 + GW, DX), ly=py - 8)
# shipment profile -> delivery
sy = sp_y + 70
path(f"M{DX},{sy} H{GX1+GW}", label="ProfileKey", lx=mid(GX1 + GW, DX), ly=sy - 8)
# warehouse -> delivery and inventory
wy = wh_y + 70
path(f"M{DX+FW},{wy} H{GX2}", label="Destination", lx=mid(DX + FW, GX2), ly=wy - 8)
path(f"M{IX},{wy} H{GX2+GW}", label="WarehouseKey", lx=mid(GX2 + GW, IX), ly=wy - 8)
# outrigger: location -> warehouse
path(f"M{GX2+GW/2},{wh_bottom} V{loc_y}", cls="out")
add(f'<text x="{GX2+GW/2+8}" y="{mid(wh_bottom, loc_y)+4}" class="lbl" fill="#0F766E">LocationKey</text>')
# medicine -> each fact
path(f"M{MX+190},{mfg_bottom} V{med_y-30} H740 V{med_y}", label="MedicineKey", lx=MX + 198, ly=med_y - 38, anchor="start")
path(f"M{DX+190},{del_bottom} V{med_y}", label="MedicineKey", lx=DX + 198, ly=mid(del_bottom, med_y) + 4, anchor="start")
path(f"M{IX+190},{inv_bottom} V{med_y-30} H1460 V{med_y}", label="MedicineKey", lx=IX + 182, ly=med_y - 38, anchor="end")

# ---------------- legend (bottom left)
lx, ly = MX, 905
add(f'<rect x="{lx}" y="{ly}" width="520" height="200" rx="10" fill="#F8FAFC" stroke="#CBD5E1"/>')
add(f'<text x="{lx+16}" y="{ly+26}" font-size="13" font-weight="700" fill="#0F172A">Legend</text>')
items = [("PK", "primary key"), ("FK", "foreign key"), ("DD", "degenerate dim"), ("NK", "natural key"),
         ("A", "fully additive"), ("S", "semi-additive (not over time)"), ("N", "non-additive"), ("S2", "SCD Type 2 attribute")]
for i, (t, txt) in enumerate(items):
    cx = lx + 16 + (i % 2) * 240
    cy = ly + 52 + (i // 2) * 24
    lab, col = TAG[t]
    add(f'<rect x="{cx}" y="{cy-12.5}" width="24" height="15" rx="3" fill="#fff" stroke="{col}"/>')
    add(f'<text x="{cx+12}" y="{cy-1.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{col}">{lab}</text>')
    add(f'<text x="{cx+32}" y="{cy}" font-size="12" fill="#334155">{txt}</text>')
sw = [("fact", "Fact"), ("dim", "Dimension"), ("date", "Role-play"), ("junk", "Junk"), ("outrig", "Outrigger")]
for i, (k, txt) in enumerate(sw):
    cx = lx + 16 + i * 98
    add(f'<rect x="{cx}" y="{ly+152}" width="14" height="14" rx="3" fill="{THEME[k][0]}"/>')
    add(f'<text x="{cx+20}" y="{ly+164}" font-size="11.5" fill="#334155">{txt}</text>')
add(f'<path class="out" d="M{lx+16},{ly+185} H{lx+60}" style="marker-start:none"/><text x="{lx+68}" y="{ly+189}" font-size="11.5" fill="#334155">outrigger link</text>')
add(f'<path class="rel" d="M{lx+220},{ly+185} H{lx+270}"/><text x="{lx+278}" y="{ly+189}" font-size="11.5" fill="#334155">many side = fact</text>')

# ---------------- notes (bottom right)
nx, ny = 1640, 905
add(f'<rect x="{nx}" y="{ny}" width="520" height="200" rx="10" fill="#F8FAFC" stroke="#CBD5E1"/>')
add(f'<text x="{nx+16}" y="{ny+26}" font-size="13" font-weight="700" fill="#0F172A">How to read it</text>')
notes = [
    "• ProductionBatchID (degenerate) is on all three facts: it traces one",
    "   batch from production, through shipment, to the warehouse lot.",
    "• Closing stock is a snapshot: sum it across warehouses, never across",
    "   days. Use the last day of a period (semi-additive, ~Σ).",
    "• Unknown members (key −1) exist in every dimension; loads map",
    "   unmatched codes to −1; validation fails if a main fact key uses it.",
    "• Gold also has 3 summary tables built from these facts (agg_*).",
]
for i, t in enumerate(notes):
    add(f'<text x="{nx+16}" y="{ny+52+i*20}" font-size="12" fill="#334155" xml:space="preserve">{escape(t)}</text>')

add('</svg>')
open(OUT, "w").write("\n".join(parts))
print("wrote", OUT)
