"""Build IIC.Excel.xlsx: the Phase 4 design workbook (inventory intelligence, enterprise fact constellation, bonus phase).

Same pattern as Phase 1 to 3: the six DWH sheets come from the instructor template DAWH.DWH.Template.Updated.xlsx
and BI.Dynamics from docs/reference/DAWH.BI.Template.xlsx. The three query files are read from
sql/gold/constellation/queries. Seed numbers come from the Gold tables of the seed data (2025-12-31).

Needs: docs/diagrams/phase4_constellation.png
  python3 scripts/design/build_phase4_constellation_svg.py docs/diagrams/phase4_constellation.svg
  rsvg-convert -z 1 docs/diagrams/phase4_constellation.svg -o docs/diagrams/phase4_constellation.png
Run: python3 scripts/design/build_phase4_iic_xlsx.py
"""
import copy as cp
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from PIL import Image as PILImage, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "DAWH.DWH.Template.Updated.xlsx"
BI_TEMPLATE = ROOT / "docs" / "reference" / "DAWH.BI.Template.xlsx"
OUT = ROOT / "IIC.Excel.xlsx"
PNG = ROOT / "docs" / "diagrams" / "phase4_constellation.png"
KPI_TREE = ROOT / "docs" / "diagrams" / "iic_kpi_tree.png"
QUERY_DIR = ROOT / "sql" / "gold" / "constellation" / "queries"

wb = openpyxl.load_workbook(SRC)


def st(sheet, coord):
    return copy(wb[sheet][coord]._style)


S = {
    "title": st("Dim.Tables", "A1"), "dimtitle": st("Dim.Tables", "A2"), "label": st("Dim.Tables", "A3"),
    "hdr": st("Dim.Tables", "A5"), "row": st("Dim.Tables", "A6"),
    "tr_hdr": st("Transform.OLTP", "B2"), "tr_row": st("Transform.OLTP", "B3"),
    "ox_row": st("OLTP.XRay", "A6"), "ox_hl": st("OLTP.XRay", "A5"),
    "ft_label": st("Fact.Table", "A3"), "ft_val": st("Fact.Table", "B3"),
    "ft_hdr": st("Fact.Table", "B8"), "ft_row": st("Fact.Table", "B9"),
    "ss_hdr": st("Star.Schema", "L5"),
}
WRAP = Alignment(wrap_text=True, vertical="top")


def put(ws, coord, value, style, wrap=True, bold=None):
    c = ws[coord]
    if isinstance(value, str) and value.startswith("="):
        value = None  # openpyxl would store it as a formula and Excel drops it
    c.value = value
    c._style = copy(S[style])
    if wrap:
        c.alignment = WRAP
    if bold is not None:
        f = copy(c.font)
        c.font = Font(name=f.name, size=f.size, bold=bold, color=f.color)
    return c


def reset_sheet(ws):
    for m in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(m))
    if ws.max_row:
        ws.delete_rows(1, ws.max_row + 5)


# ------------------------------------------------------------------ model
M01, S02, S03, S04, S05, S06, S07 = ("01_master_data", "02_manufacturing_batch_data", "03_manufacturer_delivery_data", "04_warehouse_data",
                                     "05_pharmacy_sales_data", "06_hospital_demand_data", "07_iot_streaming_data")
SYS = "System generated"
GOLD = "Gold (Phase 1 to 3 tables)"
INV, MB, MD, LT = "fact_warehouse_inventory", "fact_manufacturing_batch", "fact_manufacturer_delivery", "fact_lot_trace"

# attribute: (name, type, scd, hierarchy, comment, source, transformation)
DIMS = [
    dict(name="dim_date", kind="Conformed, role-playing. Used by all 10 facts",
         pk="DateKey (INTEGER, YYYYMMDD; -1 = Unknown member)", nk="FullDate (DATE)", source=SYS,
         note="Same table as Phase 1 to 3 (gold.dim_date). New role: dim_snapshot_date on fact_inventory_position. The month level is the join for the drill-across with the monthly hospital demand.",
         attrs=[
             ("DateKey", "INTEGER", "", "", "PK. YYYYMMDD; -1 = Unknown", SYS, "As Phase 1"),
             ("FullDate", "DATE", "", "Level 4: Date", "NK. The trailing 90-day demand window is counted on it", SYS, "As Phase 1"),
             ("YearMonth / MonthStartDate", "VARCHAR / DATE", "", "Level 3: Month", "Grain of the drill-across with fact_hospital_demand and of the month-end trend", SYS, "As Phase 1"),
             ("YearQuarter / Year", "VARCHAR / SMALLINT", "", "Level 2 > 1", "", SYS, "As Phase 1"),
         ]),
    dict(name="dim_medicine", kind="Conformed with Phase 1 to 3, no change (SCD2)",
         pk="MedicineKey (INTEGER, one per version; -1 = Unknown member)", nk="MedicineID (VARCHAR)", source=M01,
         note="63 medicines. Phase 4 is the first phase that uses the planning columns of the master data: SafetyStockDays, ReorderReviewCycleDays, ManufacturingLeadTimeDays and MinimumRemainingShelfLifeDays. "
              "The position fact takes the version valid on the snapshot day, so a price change moves the stock value from that day on.",
         attrs=[
             ("MedicineKey / MedicineID", "INTEGER / VARCHAR", "", "", "Surrogate PK / NK", M01, "As Phase 1"),
             ("GenericName, TherapeuticClass, DiseaseCategory", "VARCHAR", "SCD1", "Level 3 > 2 > 1", "Product hierarchy (disease category is a slicer)", M01, "As Phase 1"),
             ("SafetyStockDays", "INTEGER", "SCD1", "", "Days of demand kept as safety stock (median 42)", M01 + ".SafetyStockDays", "As Phase 1; used for SafetyStockPacks"),
             ("ReorderReviewCycleDays", "INTEGER", "SCD1", "", "Days between two orders; sizes the order quantity", M01 + ".ReorderReviewCycleDays", "As Phase 1"),
             ("ManufacturingLeadTimeDays", "INTEGER", "SCD1", "", "Nominal lead time (median 28)", M01 + ".ManufacturingLeadTimeDays", "As Phase 1"),
             ("MinimumRemainingShelfLifeDays", "INTEGER", "SCD1", "", "Pharmacies do not take stock with less shelf life left (median 270)", M01 + ".MinimumRemainingShelfLifeDays", "As Phase 1"),
             ("UnitManufacturingCostUSD", "DECIMAL(12,2)", "SCD2", "", "Values the stock (same rule as Phase 2)", M01 + ".UnitManufacturingCostUSD", "As Phase 1"),
             ("EffectiveFromDate / EffectiveToDate / IsCurrent", "DATE / BOOLEAN", "", "", "SCD2 validity window", SYS, "As Phase 1"),
         ]),
    dict(name="dim_warehouse", kind="Conformed with Phase 2 and 3, no change",
         pk="WarehouseKey (INTEGER; -1 = Unknown member)", nk="WarehouseID (VARCHAR)", source=S04,
         note="6 warehouses. fact_sales has no warehouse column; it reaches the warehouse through WarehouseLotID (500,000 of 500,000 lines resolve). fact_hospital_demand and fact_manufacturing_batch have no warehouse at all.",
         attrs=[
             ("WarehouseKey / WarehouseID", "INTEGER / VARCHAR", "", "", "Surrogate PK / NK", S04, "As Phase 2"),
             ("WarehouseName / WarehouseTotalCapacityPacks", "VARCHAR / INTEGER", "SCD1", "Level 4: Warehouse", "", S04, "As Phase 2"),
             ("LocationKey", "INTEGER", "SCD1", "", "FK to dim_location (City > State > Region)", S03, "As Phase 2"),
         ]),
    dict(name="dim_location", kind="Outrigger, conformed, no change",
         pk="LocationKey (INTEGER; -1 = Unknown member)", nk="City + State + CountryCode", source=S03,
         note="Gives the Region slicer.",
         attrs=[("City / State / Region", "VARCHAR", "SCD1", "Level 3 > 2 > 1", "", S03, "As Phase 2")]),
]

OTHER_DIMS = [
    dict(name="junk_replenishment_action", type="Junk", pk="ReplenishmentActionKey (INTEGER; -1 = Unknown member). (Action, StockBand) is UNIQUE",
         nk="Action + StockBand",
         note="The decision of the day for one position, and the stock band behind it: 20 combinations that the rules can produce, loaded as fixed rows. "
              "The action is chosen in priority order, so a position gets one action only.",
         attrs=[
             ("ReplenishmentActionKey", "INTEGER", "", "", "PK, fixed list 1-20, -1 = unknown", SYS, "Static INSERT OR IGNORE"),
             ("Action", "VARCHAR", "", "Level 1: Action", "1 Hold: cold-chain check, 2 Write-off risk, 3 Transfer in, 4 Order, 5 Excess, 6 OK", GOLD,
              "First match: cold-chain exposed packs > 0 -> Hold; short-shelf-life packs > 0 -> Write-off risk; short and another warehouse has the medicine over 180 days -> Transfer in; short -> Order; over 180 days or no demand with stock -> Excess; else OK"),
             ("ActionPriority", "INTEGER", "", "", "1 = most urgent; sorts the worklist", SYS, "Fixed per action"),
             ("StockBand", "VARCHAR", "", "Level 2: Band", "No demand / Stockout / Below safety stock / Below reorder point / Over 180 days / Healthy", GOLD,
              "First match: demand = 0 -> No demand; stock = 0 -> Stockout; < SafetyStockPacks; < ReorderPointPacks; DaysOfSupply > 180; else Healthy. Short = the first three"),
         ]),
    dict(name="dim_date roles (Role-Playing Views)", type="Role-Playing", pk="DateKey (INTEGER)", nk="FullDate (DATE)",
         note="One physical gold.dim_date. New in Phase 4: dim_snapshot_date for fact_inventory_position. All earlier roles stay.",
         attrs=[("dim_snapshot_date", "view", "", "", "fact_inventory_position.SnapshotDateKey", SYS, "Same columns as dim_date")]),
    dict(name="Bridge tables", type="Bridge Table (none needed)", pk="-", nk="-",
         note="Every source fact is first summed to day x warehouse x medicine, so the new fact has one row per position and no many-to-many link. "
              "Hospitals are not mapped to warehouses (06 has no warehouse), so hospital demand is compared by month and medicine only.",
         attrs=[]),
]

# column: (name, type, fk, measure, degenerate, source, comment, transformation)
N, F, SE, NO, Y = "Non", "Fully Additive", "Semi-Additive", "Non-Additive", "Y"
FACTS = [
    dict(name="fact_inventory_position",
         grain="One row per snapshot day, warehouse and medicine that has stock or outbound demand in the last 90 days. Seed data: 144,812 rows over 1,074 days; 169 positions on 2025-12-31 (6 warehouses, 61 medicines).",
         type="Periodic snapshot (daily), derived from six facts of all three marts: Phase 1 (sales trend, hospital pressure), Phase 2 (stock, outbound, lead time), Phase 3 (cold-chain exposure).",
         pk="PRIMARY KEY (SnapshotDateKey, WarehouseKey, MedicineKey).",
         part="Appended in snapshot-date order. Each run deletes and rebuilds the last 30 loaded days plus every newer day, so late inventory rows and new excursions are picked up and a re-run adds nothing. "
              "An empty table is built from the first snapshot (0.3 s for the seed data).",
         idx="ART composite PRIMARY KEY. Small (about 140 rows a day), so no extra index or summary table: it is itself the pre-joined table that saves a four-fact join on every query. Power BI reads it.",
         cols=[
             ("SnapshotDateKey", "INTEGER", "Y", N, "N", S04 + ".SnapshotDate (via " + INV + ")", "Role: dim_snapshot_date", "Distinct snapshot days of " + INV),
             ("WarehouseKey", "INTEGER", "Y", N, "N", S04 + ".WarehouseID (via " + INV + ")", "FK to dim_warehouse", "From " + INV + "; every pair from its first snapshot onwards, so days without stock are kept"),
             ("MedicineKey", "INTEGER", "Y", N, "N", M01 + ".MedicineID", "SCD2 version valid on the snapshot day", "JOIN dim_medicine ON MedicineID AND day between EffectiveFromDate and EffectiveToDate"),
             ("ReplenishmentActionKey", "INTEGER", "Y", N, "N", GOLD, "FK to junk_replenishment_action", "Rules in junk_replenishment_action; no match -> -1"),
             ("ClosingPacks / AvailablePacks", "INTEGER", "N", SE, "N", S04 + ".ClosingQuantityPacks, AvailableQuantityPacks (via " + INV + ")", "Add across warehouses and medicines, never over days", "SUM over the lots of the position; none -> 0"),
             ("ShippedPacks / ReceivedPacks", "INTEGER", "N", F, "N", S04 + ".ShippedQuantityPacks, ReceivedQuantityPacks (via " + INV + ")", "Movements of the day", "SUM over the lots"),
             ("AvgDailyDemandPacks", "DECIMAL(12,2)", "N", NO, "N", S04 + ".ShippedQuantityPacks (via " + INV + ")", "Outbound of the last 90 days / 90. The 05 sales are a 6.9% sample of outbound, so they give the trend, not the level", "SUM(ShippedPacks) OVER (... RANGE 89 DAYS PRECEDING) / 90"),
             ("SalesTrendIndex", "DECIMAL(6,3)", "N", NO, "N", S05 + ".QuantitySoldPacks (via fact_sales)", "Phase 1. Pharmacy sales of the medicine, last 30 days vs the 60 before, all warehouses. A ratio, so the 6.9% sample does not bias it. Kept between 0.8 and 1.25",
              "(SUM 30 days / 30) / (SUM previous 60 days / 60); 1.0 when the 60 days hold fewer than 30 packs"),
             ("ForecastDailyDemandPacks", "DECIMAL(12,2)", "N", NO, "N", "Derived", "Expected daily demand: outbound level x Phase 1 trend. Used for safety stock, reorder point and order size", "AvgDailyDemandPacks * SalesTrendIndex"),
             ("HospitalUnfulfilledPacks", "INTEGER", "N", NO, "N", S06 + ".UnfulfilledDemandPacks (via fact_hospital_demand)", "Phase 1. Hospital demand for the medicine not met last month (all hospitals; medicine level, so never add across warehouses)",
              "SUM(UnfulfilledDemandPacks) of the previous month (a month is known only when it ends)"),
             ("HospitalPressureFlag", "INTEGER", "N", NO, "N", "Derived", "1 when hospitals were short of the medicine last month; then safety stock x 1.25 (our assumption)", "CASE WHEN HospitalUnfulfilledPacks > 0 THEN 1 ELSE 0 END"),
             ("DaysOfSupply", "DECIMAL(10,1)", "N", NO, "N", "Derived", "NULL when there is no demand. Across positions use SUM(ClosingPacks) / SUM(AvgDailyDemandPacks)", "ClosingPacks / AvgDailyDemandPacks"),
             ("LeadTimeDays", "DECIMAL(8,1)", "N", NO, "N", M01 + ".ManufacturingLeadTimeDays, " + S02 + ".DelayDays, " + S03 + ".TransitHours", "Nominal lead time + actual delay + actual transit, as known on the day (median 30.7)",
              "ManufacturingLeadTimeDays + running AVG(DelayDays) + running AVG(TransitHours) / 24, ASOF JOIN on the date"),
             ("SafetyStockPacks", "INTEGER", "N", SE, "N", M01 + ".SafetyStockDays", "Forecast demand x safety stock days, +25% under hospital pressure", "ROUND(ForecastDailyDemandPacks * SafetyStockDays * (1.25 if HospitalPressureFlag else 1))"),
             ("ReorderPointPacks", "INTEGER", "N", SE, "N", "Derived", "Without the trend the median of the in-stock positions is 1,669 vs 1,729 in the 04 source column; with the December sales rise (trend 1.25) it is 2,007", "SafetyStockPacks + ROUND(ForecastDailyDemandPacks * LeadTimeDays)"),
             ("RecommendedOrderPacks", "INTEGER", "N", F, "N", M01 + ".ReorderReviewCycleDays", "Only for Order and Transfer in", "GREATEST(0, ReorderPointPacks + ForecastDailyDemandPacks * ReorderReviewCycleDays - ClosingPacks)"),
             ("NearExpiryPacks", "INTEGER", "N", SE, "N", S04 + ".DaysToExpiry (via " + INV + ")", "90 days or less to expiry (same bucket as Phase 2)", "SUM(ClosingPacks) FILTER (WHERE DaysToExpiry <= 90)"),
             ("ShortShelfLifePacks", "INTEGER", "N", SE, "N", S04 + ".DaysToExpiry, " + M01 + ".MinimumRemainingShelfLifeDays", "Cannot be shipped to a pharmacy any more", "SUM(ClosingPacks) FILTER (WHERE DaysToExpiry < MinimumRemainingShelfLifeDays)"),
             ("ColdChainExposedPacks", "INTEGER", "N", SE, "N", S07 + " (via " + LT + ")", "Packs of lots stored in a zone during an excursion (Phase 3)", "SUM(ClosingPacks) of lots with ExposureStatus = 'Monitored - excursion'"),
             ("StockValueUSD", "DECIMAL(14,2)", "N", SE, "N", M01 + ".UnitManufacturingCostUSD", "Same valuation as Phase 2", "ClosingPacks * UnitManufacturingCostUSD"),
             ("AtRiskValueUSD", "DECIMAL(14,2)", "N", SE, "N", "Derived", "Value that may have to be written off", "LEAST(ClosingPacks, ShortShelfLifePacks + ColdChainExposedPacks) * UnitManufacturingCostUSD"),
             ("_loaded_at", "TIMESTAMPTZ", "N", N, "N", SYS, "Audit timestamp", "current_timestamp at Gold insert"),
         ],
         derived=[
             ("Below Reorder Point %", "COUNT(*) FILTER (WHERE StockBand IN ('Stockout','Below safety stock','Below reorder point')) / COUNT(*) FILTER (WHERE StockBand <> 'No demand'), last day", "Card 1, Q1 (93 of 166 = 56.0% on 2025-12-31)"),
             ("Days of Supply", "SUM(ClosingPacks) / SUM(AvgDailyDemandPacks), last day", "Card 2 (72.8 days on 2025-12-31, 52.0 on 2025-06-30)"),
             ("Stock at Risk (USD)", "SUM(AtRiskValueUSD), last day", "Card 3 ($217,580 on 2025-12-31: 11 holds, 11 write-off risks)"),
             ("Excess Stock %", "SUM(StockValueUSD) FILTER (WHERE Action = 'Excess') / SUM(StockValueUSD), last day", "Card 4 ($759,025 of $1,485,983 = 51.1%)"),
             ("Recommended Order Packs", "SUM(RecommendedOrderPacks), last day", "Worklist, Q1 (449,239 packs: 46 orders, 34 transfers)"),
             ("Positions under Hospital Pressure", "COUNT(*) FILTER (WHERE HospitalPressureFlag = 1), last day", "Worklist column (16 on 2025-12-31; 5,953 of 144,812 rows overall)"),
         ]),
]

# ------------------------------------------------------------------ business text
BR = {
    "C2": "Pharmaceutical distribution: inventory management across the whole chain (plant, carrier, warehouse, pharmacy, hospital).",
    "C3": "Daily replenishment decision per medicine and warehouse, using all three marts (enterprise fact constellation, bonus phase)",
    "C4": ("Phases 1 to 3 each answer part of the inventory question: Phase 1 sees demand (pharmacy sales, hospital demand), Phase 2 sees stock, expiry and replenishment from the plants, "
           "Phase 3 sees which lots were exposed to bad temperatures. A planner has to look at all three to decide what to do with one medicine in one warehouse.\n"
           "Phase 4 joins them on the conformed dimensions (date, medicine, warehouse) into one daily position. Phase 2 gives stock, outbound and lead time; Phase 1 gives the sales trend of the medicine "
           "and whether hospitals were short of it last month; Phase 3 gives the cold-chain exposure. From these come safety stock, reorder point, "
           "and a recommended action (hold, write off, transfer, order, excess, OK) with a quantity.\n"
           "The DE side adds one master DAG that runs the marts in order, with retries, timeouts and an SLA alert, and keeps the two-refresh evidence."),
    "C5": "Supply Chain Planning Manager,\nRegional Warehouse Managers,\nHead of Quality Assurance (holds),\nSupply Chain Finance Analyst (excess and write-off value)",
    "C6": ("Without the constellation:\n- Stock, demand, lead time and cold-chain status sit in three marts and three dashboards, so one decision needs three reports.\n"
           "- The safety stock and reorder point in the warehouse file are given, not explained, and do not react to real delays.\n"
           "- One warehouse runs short while another holds a year of the same medicine.\n\n"
           "With it:\n- One row per medicine and warehouse per day says what to do and how much.\n- Lead time uses the real manufacturing delay and transit time.\n"
           "- Short positions are matched with spare stock in other warehouses before a new order is placed."),
    "C7": ("1. Kimball and Ross, The Data Warehouse Toolkit (3rd ed.), chapters 4 and 5: inventory periodic snapshots, conformed dimensions, the bus matrix and drill-across.\n"
           "2. Reorder point and safety stock: standard formula ROP = demand x lead time + safety stock (e.g. APICS / ASCM dictionary).\n"
           "3. WHO Good storage and distribution practices for medical products (TRS 1025, Annex 7, 2020): stock rotation by expiry, quarantine of stock after an excursion. "
           "https://www.who.int/publications/m/item/trs-1025-annex-7"),
    "C8": ("1. Daily position per medicine and warehouse: stock, days of supply, safety stock, reorder point and a recommended action with quantity.  [Dashboard, page 1 and worklist]\n"
           "2. Stock at risk: packs that cannot be shipped (short shelf life) or must be checked (cold-chain excursion), with their value.\n"
           "3. Rebalancing: which short positions can be filled from another warehouse with more than 180 days of the same medicine.\n"
           "4. Demand check: warehouse outbound next to pharmacy sales and the hospital forecast, by month and disease category (drill-across)."),
    "C9": ("1. Lead time from real data (manufacturing delay + transit) instead of the nominal value.\n2. Trend of excess and at-risk value by month (working capital).\n"
           "3. DE: one master DAG with retries, timeouts and an SLA alert; refresh evidence for two periods.\n"
           "Finding: the 05 sales file is a 6.9% sample of warehouse outbound (0.59M of 8.63M packs), so the demand level comes from outbound (04) and 05 gives its trend (a ratio is not biased by the sample). "
           "The 06 file has no warehouse key, so its unfulfilled demand is used per medicine."),
    "C10": ("1. Below Reorder Point % = short positions / positions with demand (last day)\n2. Days of Supply = closing packs / average daily outbound\n"
            "3. Stock at Risk (USD) = value of short-shelf-life and cold-chain-exposed packs\n4. Excess Stock % = value over 180 days of supply (or no demand) / all stock value\n"
            "5. Recommended Order Packs\n6. Lead Time Days (nominal + delay + transit)\n7. Sales Trend Index and Hospital Pressure (Phase 1 signals in the forecast)"),
    "C11": "Tell the planner, every day, what to do with each medicine in each warehouse, using one model over sales, stock, supply and cold chain.",
}

EXCLUDED = [
    (S04, "- (excluded)", "SafetyStockPacks, ReorderPointPacks, DaysOfSupply (source columns)", "", "Recomputed in Gold from demand and lead time and compared with the source (medians within 10%); the source values are kept on fact_warehouse_inventory only"),
    (S05, "- (not the demand level)", "QuantitySoldPacks as a level", "", "A 6.9% sample of outbound, so only its trend is used"),
    (S06, "- (not the demand level)", "ForecastDemandPacks", "", "No warehouse key; compared by month and medicine in Q2"),
]

# OLTP rows for the one new fact: (source, target, dim attribute, fact attribute, comment)
OX_ROWS = [
    (S04, "fact_inventory_position", "SnapshotDate -> SnapshotDateKey", "", "FK lookup (via fact_warehouse_inventory)"),
    (S04, "fact_inventory_position", "WarehouseID -> WarehouseKey", "", "FK lookup (via fact_warehouse_inventory)"),
    (S04, "fact_inventory_position", "", "ClosingQuantityPacks, AvailableQuantityPacks", "Semi-additive. Summed per position"),
    (S04, "fact_inventory_position", "", "ShippedQuantityPacks, ReceivedQuantityPacks", "Additive. Outbound is the demand signal (90 days)"),
    (S04, "fact_inventory_position", "", "DaysToExpiry", "Near-expiry and short-shelf-life packs"),
    (M01, "fact_inventory_position", "MedicineID -> MedicineKey", "", "SCD2 lookup on the snapshot day"),
    (M01, "fact_inventory_position", "", "SafetyStockDays, ReorderReviewCycleDays, ManufacturingLeadTimeDays, MinimumRemainingShelfLifeDays, UnitManufacturingCostUSD", "Planning parameters (via dim_medicine)"),
    (S02, "fact_inventory_position", "", "DelayDays", "Actual manufacturing delay (via fact_manufacturing_batch)"),
    (S03, "fact_inventory_position", "", "TransitHours", "Actual transit time (via fact_manufacturer_delivery)"),
    (S07, "fact_inventory_position", "", "Breach readings (via fact_lot_trace)", "Cold-chain exposed packs"),
    (GOLD, "junk_replenishment_action", "Action, ActionPriority, StockBand", "", "Fixed rule list"),
    (S05, "fact_inventory_position", "", "QuantitySoldPacks -> SalesTrendIndex", "Phase 1 (via fact_sales). Trend of the medicine, 30 vs 60 days"),
    (S06, "fact_inventory_position", "", "UnfulfilledDemandPacks -> HospitalUnfulfilledPacks, HospitalPressureFlag", "Phase 1 (via fact_hospital_demand). Previous month, raises safety stock"),
    (S05 + " / " + S06, "drill-across (Q2)", "", "QuantitySoldPacks, ForecastDemandPacks", "By month and disease category"),
]
# ------------------------------------------------------------------ 1. Business.Req.XRay
br = wb["Business.Req.XRay"]
br["A1"].value = "X-Ray of Business Requirements to build the DWH: Phase 4, Inventory Intelligence Constellation (IIC)"
for coord, text in BR.items():
    br[coord].value = text
    br[coord].alignment = WRAP
for r in range(4, 11):
    br.row_dimensions[r].height = 190 if r in (4, 6) else 150

# ------------------------------------------------------------------ 2. OLTP.XRay
ox = wb["OLTP.XRay"]
ox["A1"].value = "X-Ray of OLTP Tables to identify data for DWH: Phase 4 (IIC)"
ox["C2"].value = BR["C11"]
ox["C3"].value = "01, 02, 03, 04, 05, 06 and 07, all through the Gold tables of Phase 1 to 3 (no new source file). Only the planning columns of 01 are new."
for m in list(ox.merged_cells.ranges):
    if m.min_row >= 5:
        ox.unmerge_cells(str(m))
ox.delete_rows(5, ox.max_row)
rows = OX_ROWS + EXCLUDED
r = 5
prev = None
for i, (src, tgt, dattr, fattr, com) in enumerate(rows, 1):
    style = "ox_hl" if (src, tgt) != prev else "ox_row"
    prev = (src, tgt)
    for col, val in zip("ABCDEF", [i, src, tgt, dattr, fattr, com]):
        put(ox, f"{col}{r}", val, style)
    r += 1
last = r - 1
ox.tables["Table223"].ref = f"A4:F{last}"

# ------------------------------------------------------------------ 3. Transform.OLTP
tr = wb["Transform.OLTP"]
reset_sheet(tr)
r = 1


def tr_title(text):
    global r
    put(tr, f"A{r}", text, "title"); tr.merge_cells(f"A{r}:F{r}"); r += 1


def tr_header(cols):
    global r
    for col, v in zip("ABCDEF", cols):
        put(tr, f"{col}{r}", v, "tr_hdr")
    r += 1


def tr_row(vals):
    global r
    for col, v in zip("ABCDEF", vals):
        put(tr, f"{col}{r}", v, "tr_row")
    r += 1


tr_title("Specify Transformation actions of all Attributes to be exported into Dimension Tables (Phase 4)")
tr_header(["Sno", "Attrb.Name", "DimTable Name", "Data.Type", "Transformation Action", "Comments (source)"])
n = 0
for d in [o for o in OTHER_DIMS if o["type"] == "Junk"]:
    for a in d["attrs"]:
        n += 1
        tr_row([n, a[0], d["name"], a[1], a[6], a[5]])
n += 1
tr_row([n, "All attributes", "dim_date, dim_medicine, dim_warehouse, dim_location", "-", "Reused from Phase 1 to 3 without change (conformed)", "See SDI, IER and TCI workbooks"])
r += 1
tr_title("Specify Transformation Actions of all Facts to be exported into the Fact Tables (Phase 4)")
tr_header(["Sno", "Attrb.Name", "FactTable name", "Data.Type", "Transformation Action", "Comments (source)"])
n = 0
for f in FACTS:
    for c in f["cols"]:
        n += 1
        tr_row([n, c[0], f["name"], c[1], c[7], c[5]])
r += 1
tr_title("Data validation rules (Phase 4 Gold checks; Silver rules of Phase 1 to 3 are unchanged)")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action on failure", "Reason code / comments"])
RULES = [
    ("Every position has a valid action (no ReplenishmentActionKey = -1)", "gold.fact_inventory_position", "Referential", "Airflow task fails and alerts", "'positions with unknown action' = 0"),
    ("(SnapshotDateKey, WarehouseKey, MedicineKey) is unique", "gold.fact_inventory_position", "Uniqueness", "Airflow task fails", "'duplicate positions' = 0 (also the PRIMARY KEY)"),
    ("SUM(ClosingPacks) per day equals SUM(ClosingQuantityPacks) of fact_warehouse_inventory", "gold.fact_inventory_position", "Reconciliation", "Airflow task fails", "'position stock vs inventory' = 0 (683,906 = 683,906 packs on 2025-12-31)"),
    ("Every snapshot day of fact_warehouse_inventory has positions", "gold.fact_inventory_position", "Completeness", "Airflow task fails", "'snapshot days without positions' = 0"),
    ("RecommendedOrderPacks > 0 only for Order and Transfer in; at-risk value <= stock value", "gold.fact_inventory_position", "Consistency", "Airflow task fails", "'order on a non-order action' = 0; 'risk above stock' = 0"),
    ("No unknown warehouse or medicine key; the medicine version is the one valid on the day", "gold.fact_inventory_position", "Referential", "Airflow task fails", "'positions with unknown key' = 0"),
    ("Upstream marts finished first: the master DAG starts Phase 4 only after the Phase 1, 2 and 3 Gold assets are updated", "phase4 master DAG", "Dependency", "Run waits; SLA alert if late", "Airflow Assets (data-aware scheduling)"),
]
for i, rule in enumerate(RULES, 1):
    tr_row([i, *rule])
r += 1
tr_title("Keys, refresh and orchestration rules (Phase 4)")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action", "Comments"])
KEYS = [
    ("No new surrogate keys: the position fact uses the conformed DateKey, WarehouseKey and MedicineKey; the junk has a fixed key list", "fact_inventory_position, junk_replenishment_action", "Keys", "-", "Keeps the constellation joinable with every earlier fact"),
    ("MedicineKey = SCD2 version valid on the snapshot day", "fact_inventory_position", "SCD2 lookup", "JOIN on MedicineID and the validity window", "Same rule as Phase 1 to 3"),
    ("Refresh window: delete and rebuild the last 30 loaded days and all newer days", "fact_inventory_position", "Load", "DELETE + INSERT in one transaction", "Late snapshots and new excursions change recent days only; a re-run adds 0 rows"),
    ("Lead time, demand, sales trend and hospital pressure use only data known on the snapshot day (running averages, trailing windows, ASOF join, previous month for 06)", "fact_inventory_position", "Time", "-", "So a past day shows the decision that could have been made then"),
    ("Master DAG phase4_master: runs when Phase 3 Gold publishes (Phase 1 -> 2 -> 3 chain through Assets), then checks, Power BI views, queries, DE metrics and the Parquet export", "Airflow", "Orchestration", "Asset-triggered, pool duckdb_writer", "Cross-mart dependencies through Assets, one DuckDB writer at a time"),
    ("Retries: 2 retries with 2-minute delay on every task; execution_timeout 20 minutes per task", "Airflow", "Reliability", "retries=2, retry_delay, execution_timeout", "Airflow 3 removed sla=; we use timeouts plus a Deadline Alert"),
    ("SLA: the Phase 4 run must finish within 45 minutes of being queued (right after Phase 3 publishes); a miss raises a Deadline Alert", "Airflow", "SLA", "DeadlineAlert on the master DAG (DAGRUN_QUEUED_AT + 45 min)", "The triggerer logs the miss; query times and storage go to Grafana"),
    ("Refresh evidence: two generator runs for two different months through the master DAG", "All marts", "Refresh", "Two runs", "Same generator as Phase 1 to 3 (replays 2025 months one year later)"),
    ("Power BI reads views only (iic_*), exported as Parquet at the end of the DAG", "gold.powerbi.iic_*", "BI", "Re-created after every load", "Same route as Phase 1 to 3"),
]
for i, k in enumerate(KEYS, 1):
    tr_row([i, *k])
for col, w in zip("ABCDEF", [6, 34, 30, 16, 60, 58]):
    tr.column_dimensions[col].width = w

# ------------------------------------------------------------------ 4. Dim.Tables
dt = wb["Dim.Tables"]
reset_sheet(dt)
r = 1


def dt_block(name, pk, nk, attrs, note, kind_label=None):
    global r
    put(dt, f"A{r}", name, "dimtitle"); dt.merge_cells(f"A{r}:G{r}"); r += 1
    put(dt, f"A{r}", "Primary/Surrogate Key:", "label"); put(dt, f"B{r}", pk, "row"); dt.merge_cells(f"B{r}:G{r}"); r += 1
    put(dt, f"A{r}", "Natural Key:", "label"); put(dt, f"B{r}", nk, "row"); dt.merge_cells(f"B{r}:G{r}"); r += 1
    if kind_label:
        put(dt, f"A{r}", "Dim Table Type:", "label"); put(dt, f"B{r}", kind_label, "row", bold=True); dt.merge_cells(f"B{r}:G{r}"); r += 1
    put(dt, f"A{r}", "Notes:", "label"); put(dt, f"B{r}", note, "row"); dt.merge_cells(f"B{r}:G{r}")
    dt.row_dimensions[r].height = 62 if len(note) > 260 else 45; r += 1
    if attrs:
        for col, v in zip("ABCFG", ["Attribute", "Data.Type", "SCD Strategy", "Hierarchy", "Comments"]):
            put(dt, f"{col}{r}", v, "hdr")
        for col in "DE":
            dt[f"{col}{r}"]._style = copy(S["hdr"])
        dt.merge_cells(f"C{r}:E{r}"); r += 1
        for a in attrs:
            for col, v in zip("ABCFG", [a[0], a[1], a[2], a[3], a[4]]):
                put(dt, f"{col}{r}", v, "row")
            for col in "DE":
                dt[f"{col}{r}"]._style = copy(S["row"])
            dt.merge_cells(f"C{r}:E{r}"); r += 1
    r += 1


put(dt, f"A{r}", "Fully Specify all attributes of all Dimension Tables (Phase 4: conformed dimensions of the constellation)", "title"); dt.merge_cells(f"A{r}:G{r}"); r += 1
for d in DIMS:
    dt_block(d["name"], d["pk"], d["nk"], d["attrs"], d["note"], d["kind"])
put(dt, f"A{r}", "Specify Other Dimension Types: Role-Playing, Outrigger, Junk, Bridge Table, Snowflaked", "title"); dt.merge_cells(f"A{r}:G{r}"); r += 1
for o in OTHER_DIMS:
    dt_block(o["name"], o["pk"], o["nk"], o["attrs"], o["note"], o["type"])
for col, w in zip("ABCDEFG", [30, 18, 12, 6, 10, 30, 70]):
    dt.column_dimensions[col].width = w

# ------------------------------------------------------------------ 5. Fact.Table
ft = wb["Fact.Table"]
reset_sheet(ft)
r = 1
for f in FACTS:
    put(ft, f"A{r}", "Fully Specify all attributes of Fact Table", "title"); ft.merge_cells(f"A{r}:H{r}"); r += 1
    for label, val in [("Fact Table Name", f["name"]), ("Grain:", f["grain"]), ("Type:", f["type"]),
                       ("Primary/Surrogate Key", f["pk"]), ("Partitioning:", f["part"]), ("Indexing:", f["idx"])]:
        put(ft, f"A{r}", label, "ft_label")
        put(ft, f"B{r}", val, "ft_val", bold=(label == "Fact Table Name"))
        ft.merge_cells(f"B{r}:H{r}")
        ft.row_dimensions[r].height = 18 if label in ("Fact Table Name",) else (34 if len(val) < 230 else 50)
        r += 1
    for col, v in zip("ABCDEFGH", ["S.No", "Name", "Data.Type", "FK (Y/N)", "Measure Type \n(Fully, Semi, Non)", "Degenerate (Y/N)", "OLTP Source Table", "Comments"]):
        put(ft, f"{col}{r}", v, "ft_hdr")
    r += 1
    for i, c in enumerate(f["cols"], 1):
        for col, v in zip("ABCDEFGH", [i, c[0], c[1], c[2], c[3], c[4], c[5], c[6]]):
            put(ft, f"{col}{r}", v, "ft_row")
        r += 1
    r += 1
    put(ft, f"A{r}", f"Derived measures for {f['name']} (computed at query time, never stored)", "ft_label"); ft.merge_cells(f"A{r}:H{r}"); r += 1
    for col, v in zip("ABCDEFGH", ["", "Measure", "Formula", "", "", "", "", "Used by"]):
        put(ft, f"{col}{r}", v, "ft_hdr")
    ft.merge_cells(f"C{r}:G{r}"); r += 1
    for name, formula, used in f["derived"]:
        put(ft, f"A{r}", "", "ft_row"); put(ft, f"B{r}", name, "ft_row"); put(ft, f"C{r}", formula, "ft_row"); put(ft, f"H{r}", used, "ft_row")
        ft.merge_cells(f"C{r}:G{r}"); r += 1
    r += 2
put(ft, f"A{r}", "Facts of the constellation reused without change (see SDI, IER and TCI workbooks)", "ft_label"); ft.merge_cells(f"A{r}:H{r}"); r += 1
for col, v in zip("ABCDEFGH", ["", "Fact", "Mart", "", "", "", "Grain", "Role in Phase 4"]):
    put(ft, f"{col}{r}", v, "ft_hdr")
ft.merge_cells(f"C{r}:F{r}"); r += 1
REUSED = [
    ("fact_warehouse_inventory", "Phase 2", "Lot x day", "Stock, outbound demand, expiry: the base of every position"),
    ("fact_manufacturing_batch", "Phase 2", "Batch", "Actual manufacturing delay for the lead time"),
    ("fact_manufacturer_delivery", "Phase 2", "Shipment line", "Actual transit time for the lead time"),
    ("fact_lot_trace", "Phase 3", "Lot", "Which lots were stored during an excursion (hold)"),
    ("fact_sales", "Phase 1", "Sales line", "Drill-across check of demand (Q2)"),
    ("fact_hospital_demand", "Phase 1", "Hospital x medicine x month", "Drill-across check of demand (Q2)"),
    ("fact_thermal_exposure_hourly, fact_iot_reading", "Phase 3", "Device x hour / reading", "Share dim_date and dim_warehouse; not read by Phase 4"),
]
for name, mart, grain, role in REUSED:
    for col, v in zip("ABCGH", ["", name, mart, grain, role]):
        put(ft, f"{col}{r}", v, "ft_row")
    ft.merge_cells(f"C{r}:F{r}"); r += 1
for col, w in zip("ABCDEFGH", [22, 30, 15, 9, 16, 12, 44, 60]):
    ft.column_dimensions[col].width = w

# ------------------------------------------------------------------ 6. Star.Schema
ss = wb["Star.Schema"]
for m in list(ss.merged_cells.ranges):
    ss.unmerge_cells(str(m))
ss.delete_rows(2, ss.max_row)
ss["A1"].value = "Fact Constellation: Phase 4, Inventory Intelligence (IIC)"
ss.merge_cells("A1:Q1")
put(ss, "A2", "One new fact in gold.duckdb on top of nine facts from Phase 1 to 3, all sharing dim_date, dim_medicine and dim_warehouse. "
              "Diagram source: docs/diagrams/phase4_constellation.svg", "row")
ss.merge_cells("A2:J2")
put(ss, "A4", "Fact Constellation Image", "ss_hdr"); ss.merge_cells("A4:J4")
img = XLImage(str(PNG))
img.width, img.height = 1060, int(1060 * img.height / img.width)
ss.add_image(img, "A5")
put(ss, "S4", "Hand-drawn Fact Constellation (team)", "ss_hdr"); ss.merge_cells("S4:AB4")
hand = XLImage(str(ROOT / "docs" / "diagrams" / "phase4_constellation_handdrawn.png"))  # drawn by the team
hand.width, hand.height = 1060, int(1060 * hand.height / hand.width)
ss.add_image(hand, "S5")
for col in "ABCDEFGHIJ":
    ss.column_dimensions[col].width = 14.5
put(ss, "L4", "3 Solvable Dimensional Queries", "ss_hdr"); ss.merge_cells("L4:Q4")
for col, v in zip("LMN", ["Sno", "Query (English)", "Prove it solves the business problem"]):
    put(ss, f"{col}5", v, "ss_hdr")
for col in "OPQ":
    ss[f"{col}5"]._style = copy(S["ss_hdr"])
ss.merge_cells("N5:Q5")
QUERIES = [
    ("On the latest day, by region, warehouse and action: how many positions are there, how many packs should be ordered, and what is the stock value and the value at risk?",
     "Q1 = requirements 1 and 2 (cards Below Reorder Point %, Stock at Risk; worklist). fact_inventory_position JOIN dim_warehouse JOIN dim_location JOIN junk_replenishment_action. "
     "35 rows on 2025-12-31: 46 orders (260,771 packs), 34 transfers (188,468 packs), 11 holds and 11 write-off risks ($217,580 at risk)."),
    ("By month and disease category: how does warehouse outbound compare with pharmacy sales and the hospital forecast, and how much stock was left at month end?",
     "Q2 = requirement 4, the drill-across of the constellation. fact_inventory_position, fact_sales and fact_hospital_demand are each summed by YearMonth and DiseaseCategory first and then joined, "
     "so no fact multiplies another. It shows why the demand level is taken from outbound (sales are 6.9% of it) while sales give the trend."),
    ("On the latest day, which short positions can be filled from another warehouse that holds more than 180 days of the same medicine, and how many packs can move?",
     "Q3 = requirement 3 (rebalancing). Self-join of fact_inventory_position on day and medicine; the spare warehouse keeps 180 days of its own demand. 47 pairs on 2025-12-31."),
]
r = 6
for i, (q, proof) in enumerate(QUERIES, 1):
    put(ss, f"L{r}", i, "row"); put(ss, f"M{r}", q, "row"); put(ss, f"N{r}", proof, "row")
    for col in "OPQ":
        ss[f"{col}{r}"]._style = copy(S["row"])
    ss.merge_cells(f"N{r}:Q{r}"); ss.row_dimensions[r].height = 125; r += 1
r += 1
put(ss, f"L{r}", "SQL (DuckDB, gold.duckdb): exact text of sql/gold/constellation/queries/*.sql", "ss_hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
for path in sorted(QUERY_DIR.glob("*.sql")):
    sql = path.read_text().strip()
    put(ss, f"L{r}", path.name, "hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
    put(ss, f"L{r}", sql, "row"); ss.merge_cells(f"L{r}:Q{r}")
    ss[f"L{r}"].font = Font(name="Consolas", size=9)
    ss.row_dimensions[r].height = 13 * (sql.count("\n") + 1) + 4; r += 1
r += 1
put(ss, f"L{r}", "Multi-fact join optimization", "ss_hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
OPT = [
    ("Pre-joined fact", "Computing one day of positions from the four source facts takes about 0.3 s (trailing windows, ASOF joins). Q1 and Q3 read the stored fact in under 10 ms, so the dashboard never repeats the four-fact join."),
    ("Drill-across, not join", "Facts with different grains (day x lot, month x hospital, sales line) are summed to the shared grain first and then joined on the conformed keys. Joining them row by row would multiply the measures."),
    ("Small rebuild window", "Only the last 30 loaded days and newer days are rebuilt on each refresh (about 4,000 rows), not the 144,812-row history."),
    ("Power BI", "Views iic_*: the position fact with flattened action and band, plus the shared Date, Warehouse and Medicine dimensions and a monthly drill-across view; Parquet export at the end of the DAG."),
]
for k, v in OPT:
    put(ss, f"L{r}", "", "row"); put(ss, f"M{r}", k, "row", bold=True); put(ss, f"N{r}", v, "row")
    for col in "OPQ":
        ss[f"{col}{r}"]._style = copy(S["row"])
    ss.merge_cells(f"N{r}:Q{r}"); ss.row_dimensions[r].height = 75; r += 1
r += 1
put(ss, f"L{r}", "Bus matrix (conformed dimensions x the facts of the constellation)", "ss_hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
for col, v in zip("LMNOPQ", ["", "Fact (mart)", "dim_date", "dim_medicine", "dim_warehouse", "Other dimensions"]):
    put(ss, f"{col}{r}", v, "hdr")
r += 1
BUS = [
    ("fact_inventory_position (Phase 4)", "Snapshot", "Yes", "Yes", "junk_replenishment_action"),
    ("fact_sales (Phase 1)", "Sales", "Yes", "Via WarehouseLotID", "pharmacy, hospital, sales profile"),
    ("fact_hospital_demand (Phase 1)", "Demand month", "Yes", "No", "hospital, pharmacy, demand status"),
    ("fact_warehouse_inventory (Phase 2)", "Snapshot, receipt, expiry", "Yes", "Yes", "inventory status"),
    ("fact_manufacturing_batch (Phase 2)", "Order ... release, expiry", "Yes", "No", "plant, batch quality"),
    ("fact_manufacturer_delivery (Phase 2)", "Dispatch, delivery", "Yes", "Destination", "plant, shipment profile, carrier"),
    ("fact_lot_trace (Phase 3)", "Receipt, sale, expiry", "Yes", "Yes", "plant, carrier, zone, trace status"),
    ("fact_thermal_exposure_hourly (Phase 3)", "Exposure", "No", "Yes", "time of day, device, zone, carrier"),
    ("fact_iot_reading (Phase 3)", "Reading", "No", "Yes", "time of day, device, zone, carrier, reading status"),
]
for i, row in enumerate(BUS, 1):
    put(ss, f"L{r}", i, "row")
    for col, v in zip("MNOPQ", row):
        put(ss, f"{col}{r}", v, "row")
    r += 1
ss.column_dimensions["L"].width = 6
ss.column_dimensions["M"].width = 48
for col in "NOPQ":
    ss.column_dimensions[col].width = 34
# ------------------------------------------------------------------ 7. BI.Dynamics
ANSWERS = {
    "C2": ("Supply Chain Planning Manager (main user), Regional Warehouse Managers, Head of Quality Assurance for the holds, Supply Chain Finance Analyst for excess and write-off value."),
    "C6": ("Decide every day, for each medicine in each warehouse, whether to order, move stock from another warehouse, hold it for a cold-chain check, write it off or leave it.\n"
           "Dataset guide: the inventory management problem, solved with all three marts together (fact constellation, bonus phase)."),
    "C10": ("What should we do today with each medicine in each warehouse, and how much?\n"
            "Sub-questions: Where are we short and where do we hold too much? Can a short warehouse be filled from another one? Which stock must be held or may be lost, and what is it worth? "
            "Does warehouse outbound agree with what pharmacies sell and hospitals forecast?"),
    "C14": "Similar dashboards: inventory planning cockpit, replenishment worklist, multi-echelon stock balance. (Paste 2 or 3 screenshots here.)",
    "C18": ("Common pattern in the examples: KPI cards against targets, stock by location coloured by status, a days-of-supply view by product group, a value trend, and an action list. "
            "We keep that and leave out maps and gauges."),
    "C22": ("Prompt given to AI (Claude): our Phase 4 constellation (fact_inventory_position with junk_replenishment_action, plus fact_sales, fact_hospital_demand and the Phase 2 and 3 facts on dim_date, "
            "dim_medicine, dim_warehouse), the question 'What should we do today with each medicine in each warehouse?', and the same guardrails as Phase 2 and 3: one 16:9 page, 3 to 4 KPI cards, "
            "3 to 4 filters, 3 to 4 charts that each use a mart dimension, a second page for the detail, one meaning per colour, data date visible.\n"
            "Result: the design in this sheet (C29 to C72)."),
    "C25": ("Facts on the page: fact_inventory_position (cards, three charts and the worklist; it carries the Phase 1 trend and hospital pressure), fact_sales and fact_hospital_demand (demand chart, drill-across by month).\n"
            "Dimensions: Date (Year > YearMonth > Date), Warehouse (Region > Warehouse), Medicine (DiseaseCategory > Medicine) and the action junk (Action > StockBand). "
            "All facts share Date and Medicine, so the date and category slicers filter the whole page; Region and Warehouse do not filter hospital demand (no warehouse in 06), which is stated on the page."),
    "C29": ("4 KPI cards on the last day of the selected dates: Below Reorder Point %, Days of Supply, Stock at Risk (USD) and Excess Stock %.\n"
            "Each card is red or green against its target and shows the change vs the same day one month earlier."),
    "C32": ("Targets are our assumptions; the seed values (2025-12-31) show which cards start red.\n"
            "1. Below Reorder Point % = positions in Stockout, Below safety stock or Below reorder point / positions with demand. Target <= 10% (seed 56.0%: red). The reorder point uses the Phase 1 sales trend and hospital pressure.\n"
            "2. Days of Supply = closing packs / average daily outbound of the last 90 days. Target 30 to 90 days (seed 72.8: green).\n"
            "3. Stock at Risk (USD) = value of packs under the minimum shelf life or in lots stored during an excursion. Limit $50,000 (seed $217,580: red).\n"
            "4. Excess Stock % = value of positions over 180 days of supply or without demand / all stock value. Target <= 20% (seed 51.1%: red).\n"
            "Refresh: the master DAG runs Phase 1, 2, 3 and 4 Gold in order after each generator batch and exports the Power BI views as Parquet; Refresh in Power BI picks them up."),
    "C38": ("Date: FullDate (range slicer), MonthStartDate (trend axis). Warehouse: Region, WarehouseName. Medicine: DiseaseCategory, GenericName. Action: Action, StockBand, ActionPriority. "
            "Worklist columns: ClosingPacks, ReorderPointPacks, RecommendedOrderPacks, DaysOfSupply, LeadTimeDays, SalesTrendIndex, HospitalPressureFlag, NearExpiryPacks, AtRiskValueUSD."),
    "C41": ("Found while looking at the data and added to the design: the demand level comes from warehouse outbound, because the 05 sales are a 6.9% sample of it, and 05 gives the trend instead "
            "(December 2025 sales were 18,151 packs vs 7,000 to 11,000 a month before, so the trend is at its 1.25 cap); hospital shortfalls in 06 raise safety stock; lead time uses the real manufacturing delay "
            "and transit time; short-shelf-life stock (under MinimumRemainingShelfLifeDays) is the write-off signal, because no lot reached its expiry date in stock; a position with no stock and no demand "
            "gets no row.\nDAX: 4 measures for the cards plus Recommended Order Packs and the change and colour measures."),
    "C44": "Operational: a daily worklist for planners, with enough analysis (trend, category, drill-across) to trust the numbers.",
    "C47": ("Monitor (4 cards vs targets) -> Compare (warehouses by action, categories by days of supply) -> Prioritize (worklist sorted by action priority and value) -> "
            "Diagnose (click a warehouse or category, the page filters; demand chart shows if the signal is real) -> Act (worklist page: order, transfer, hold, write off)."),
    "C50": "Every morning after the master DAG; holds the same day, orders and transfers within the review cycle of the medicine.",
    "C53": ("First: the 4 cards. Action triggers: (1) Below Reorder Point % above 10% -> open the worklist, place the orders, check transfers first; (2) Stock at Risk above $50K -> "
            "Quality checks the held lots, Finance books the write-off risk; (3) Excess above 20% -> stop orders for those positions and offer the stock as transfers; "
            "(4) Days of Supply outside 30 to 90 -> look at the category chart."),
    "C56": ("Card labels carry the target; the subtitle says cards and bars use the last day of the selected dates and that targets are assumptions; 'Data as of' shows the last snapshot day; "
            "Region and Warehouse do not filter the hospital forecast, and this is written on the demand chart."),
    "C59": "Desktop widescreen (16:9, 1280 x 720) in Power BI Desktop.",
    "C62": ("Page 1 (Overview): 4 KPI cards, positions by warehouse and action, days of supply by disease category, month-end stock value by action, and monthly outbound vs pharmacy sales vs hospital forecast. "
            "Page 2 (Worklist, one click away with the same synced filters): one row per position that needs action, sorted by priority and value."),
    "C66": ("1. See at a glance whether we are short, over-stocked or at risk, against target and last month.\n2. See which warehouse needs which action.\n"
            "3. See which disease categories have too little or too much cover.\n4. See if excess and at-risk value are growing.\n5. Check the demand signal against sales and the forecast.\n"
            "6. Get the list of orders, transfers, holds and write-offs with quantities."),
    "C69": ("1 -> 4 KPI cards, red or green, with change vs one month earlier.\n"
            "2 -> Stacked bar: positions by warehouse, split by action (Warehouse x Action).\n"
            "3 -> Bar: days of supply by disease category, red outside 30 to 90 days (Medicine).\n"
            "4 -> Stacked column: month-end stock value by action (Date x Action).\n"
            "5 -> Line chart: monthly warehouse outbound, pharmacy sales and hospital forecast (Date, drill-across of three facts).\n"
            "6 -> Table on page 2: worklist."),
    "C72": ("1. Date range: cards and bars use its last day; trends cover the whole range.\n2. Region and 3. Warehouse: where.\n4. Disease category: what.\n"
            "Plus a Reset filters button; the 4 slicers are synced across both pages. Clicking an action in a bar filters the page to that action."),
    "C75": "(Paste the hand-drawn dashboard here.) Layout: title and data date, slicer bar with Worklist and Reset buttons, 4 KPI cards, 2 x 2 charts, page 2 worklist table.",
    "C78": ("'What to do' is answered by the action colours and the worklist; 'where' by the warehouse bar and the slicers; 'which medicines' by the category bar and the worklist; "
            "'is it getting worse' by the card arrows and the value trend; 'is the demand real' by the drill-across chart. To be checked on the built dashboard after the two refreshes."),
    "C81": "Top to bottom: title and data date -> filters -> 4 KPI cards -> where and what (warehouse, category) -> trend and demand check -> worklist page. Most important first, detail last.",
    "C84": ("Neutral page; one meaning per colour on every visual: red = bad or target missed, green = met. Actions: Hold red, Write-off risk orange, Transfer in light blue, Order dark blue, "
            "Excess grey, OK green. Card values carry the target and a change line, never colour alone. No pies, 3D or gauges; bar axes start at zero."),
}


def make_kpi_tree():
    w, h = 1500, 560
    img = PILImage.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("Arial.ttf", 21)
        bold = ImageFont.truetype("Arial Bold.ttf", 24)
    except OSError:
        font = bold = ImageFont.load_default()

    def box(cx, cy, text, top=False):
        bw, bh = (620, 70) if top else (330, 84)
        d.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], 12,
                            fill="#1D2939" if top else "#F2F4F7", outline="#5B7083", width=2)
        d.multiline_text((cx, cy), text, font=bold if top else font, fill="white" if top else "#1D2939", anchor="mm", align="center")
        return cx, cy, bh

    def link(a, b):
        d.line([a[0], a[1] + a[2] / 2, b[0], b[1] - b[2] / 2], fill="#5B7083", width=2)

    root = box(750, 50, "What do we do today with each medicine\nin each warehouse?", top=True)
    a = box(360, 190, "Service\n(enough stock?)")
    b = box(885, 190, "Risk\n(stock we may lose)")
    c = box(1290, 190, "Capital\n(too much stock?)")
    for x in (a, b, c):
        link(root, x)
    leaves = [(a, 185, 340, "Below reorder point %\n(target <= 10%)"), (a, 535, 340, "Days of supply\n(target 30 to 90)"),
              (b, 885, 340, "Stock at risk USD\n(limit $50K)"), (c, 1290, 340, "Excess stock %\n(target <= 20%)")]
    for parent, x, y, text in leaves:
        link(parent, box(x, y, text))
    bottom = [(185, 480, "Short positions /\npositions with demand"), (535, 480, "Closing packs /\navg daily outbound"),
              (885, 480, "Short shelf life +\ncold-chain exposed value"), (1290, 480, "Value over 180 days /\nall stock value")]
    for x, y, text in bottom:
        link((x, 340, 84), box(x, y, text))
    KPI_TREE.parent.mkdir(parents=True, exist_ok=True)
    img.save(KPI_TREE)


def copy_sheet(src, dst):
    for row in src.iter_rows():
        for c in row:
            n = dst.cell(row=c.row, column=c.column, value=c.value)
            if c.has_style:
                n._style = cp.copy(c._style)
    for key, dim in src.column_dimensions.items():
        dst.column_dimensions[key].width = dim.width
    for key, dim in src.row_dimensions.items():
        dst.row_dimensions[key].height = dim.height


make_kpi_tree()
if "ReadMe" in wb.sheetnames:
    del wb["ReadMe"]
ws = wb.create_sheet("BI.Dynamics")
copy_sheet(openpyxl.load_workbook(BI_TEMPLATE)["BI.Dynamics"], ws)
ws["B1"].value = "BI Dynamics & Interactive Dashboard Design: Phase 4, Inventory Intelligence Constellation (IIC)"
for ref, text in ANSWERS.items():
    ws[ref].value = text
    ws[ref].alignment = Alignment(wrap_text=True, vertical="top")
for row in range(2, 85):
    ws.cell(row=row, column=2).alignment = Alignment(wrap_text=True, vertical="top")
ws.column_dimensions["C"].width = max(ws.column_dimensions["C"].width or 0, 110)
img = XLImage(str(KPI_TREE))
img.width, img.height = 760, int(760 * img.height / img.width)
ws.add_image(img, "C36")
ws.row_dimensions[36].height = img.height * 0.75 + 6

wb.save(OUT)
print("saved", OUT, "| OLTP.XRay rows:", last - 4, "| sheets:", wb.sheetnames)
