"""Build TCI.Excel.xlsx: the Phase 3 design workbook (traceability and cold-chain integrity).

Same pattern as Phase 1 and 2: the six DWH sheets come from the instructor template
DAWH.DWH.Template.Updated.xlsx and BI.Dynamics from docs/reference/DAWH.BI.Template.xlsx.
One model definition (DIMS / OTHER_DIMS / FACTS below) generates OLTP.XRay, Transform.OLTP,
Dim.Tables and Fact.Table, so names and types cannot disagree between sheets.
The six query files are read from sql/gold/traceability/queries.

Needs: docs/diagrams/phase3_tci_star_schema.png
  python3 scripts/design/build_phase3_star_schema_svg.py docs/diagrams/phase3_tci_star_schema.svg
  rsvg-convert -z 1 docs/diagrams/phase3_tci_star_schema.svg -o docs/diagrams/phase3_tci_star_schema.png
Run: python3 scripts/design/build_phase3_tci_xlsx.py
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
OUT = ROOT / "TCI.Excel.xlsx"
PNG = ROOT / "docs" / "diagrams" / "phase3_tci_star_schema.png"
KPI_TREE = ROOT / "docs" / "diagrams" / "tci_kpi_tree.png"
QUERY_DIR = ROOT / "sql" / "gold" / "traceability" / "queries"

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
M01, S03, S04, S05, S07 = ("01_master_data", "03_manufacturer_delivery_data", "04_warehouse_data",
                           "05_pharmacy_sales_data", "07_iot_streaming_data")
SYS = "System generated"
GOLD = "Gold (Phase 1 and 2 tables)"

# attribute: (name, type, scd, hierarchy, comment, source, transformation)
DIMS = [
    dict(name="dim_date", kind="Conformed, role-playing (see Other Dimension Types)",
         pk="DateKey (INTEGER, YYYYMMDD; -1 = Unknown member)", nk="FullDate (DATE)", source=SYS,
         note="Same table as Phase 1 and 2 (gold.dim_date, 2,558 rows). Nothing new except three role views (below). Readings are cut by UTC day.",
         attrs=[
             ("DateKey", "INTEGER", "", "", "PK. YYYYMMDD; -1 = Unknown", SYS, "CAST(strftime(d,'%Y%m%d') AS INTEGER)"),
             ("FullDate", "DATE", "", "Level 4: Date", "NK", SYS, "Generated daily sequence"),
             ("DayOfMonth / DayName / IsWeekend", "SMALLINT / VARCHAR / BOOLEAN", "", "", "Calendar day attributes", SYS, "day(d), dayname(d), isodow(d) >= 6"),
             ("YearMonth / MonthStartDate", "VARCHAR / DATE", "", "Level 3: Month", "Month grain used for the trend and the heatmap", SYS, "strftime(d,'%Y-%m'), date_trunc('month', d)"),
             ("YearQuarter", "VARCHAR", "", "Level 2: Quarter", "Quarter grain of the carrier scorecard", SYS, "year(d)||'-Q'||quarter(d)"),
             ("Year", "SMALLINT", "", "Level 1: Year", "", SYS, "year(d)"),
         ]),
    dict(name="dim_time_of_day", kind="Standard (new)",
         pk="TimeOfDayKey (INTEGER, hour 0-23; -1 = Unknown member)", nk="HourOfDay (SMALLINT)", source=SYS,
         note="24 rows + unknown. Lets the heatmap and the hourly fact answer 'at what time of day'. Hours are UTC because the source has no local time.",
         attrs=[
             ("TimeOfDayKey", "INTEGER", "", "", "PK = the hour number", SYS, "hour(EventTimestampUTC); -1 = Unknown"),
             ("HourOfDay", "SMALLINT", "", "Level 2: Hour", "0-23", SYS, "Generated range(0, 24)"),
             ("HourLabel", "VARCHAR", "", "", "00:00 ... 23:00", SYS, "lpad(HourOfDay, 2, '0') || ':00'"),
             ("DayPart", "VARCHAR", "", "Level 1: Day part", "Night 0-5, Morning 6-11, Afternoon 12-17, Evening 18-23", SYS,
              "CASE WHEN h < 6 THEN 'Night' WHEN h < 12 THEN 'Morning' WHEN h < 18 THEN 'Afternoon' ELSE 'Evening' END"),
         ]),
    dict(name="dim_storage_zone", kind="Standard (new), outrigger to dim_warehouse",
         pk="StorageZoneKey (INTEGER; -1 = Unknown member, used by every in-transit reading). StorageZoneID is UNIQUE", nk="StorageZoneID (VARCHAR)",
         source="04_warehouse_data / 07_iot_streaming_data",
         note="Union of the zones in 04 (84, where stock is kept) and in 07 (24, where a logger is installed): 94 zones. 14 zones are in both, 70 have stock but no logger, 10 have a logger but no stock "
              "(the cold zones of WH001 to WH005). HasLogger shows which is which, so a zone without logger is never read as 'clean'.",
         attrs=[
             ("StorageZoneKey", "INTEGER", "", "", "Surrogate PK", SYS, "max(StorageZoneKey) + ROW_NUMBER() over StorageZoneID; -1 = unknown"),
             ("StorageZoneID", "VARCHAR", "", "Level 3: Zone", "NK, e.g. WH006-COLD-01", S04 + " / " + S07, "Distinct union of 04 and 07, trimmed in Silver"),
             ("WarehouseKey", "INTEGER", "SCD1", "Level 1: Warehouse", "FK to dim_warehouse (outrigger). Both files carry WarehouseID", S04 + " / " + S07, "JOIN dim_warehouse ON WarehouseID; no match -> -1"),
             ("ZoneType", "VARCHAR", "SCD1", "Level 2: Zone type", "Cold chain or Ambient", S04 + ".StorageCondition", "CASE StorageCondition WHEN '2-8 C' THEN 'Cold chain' ELSE 'Ambient' END. Logger-only zones: 'COLD' in the ID -> Cold chain"),
             ("StorageCondition", "VARCHAR", "SCD1", "", "2-8 C or 15-25 C", S04 + ".StorageCondition", "Trimmed in Silver. Logger-only zones: from the zone ID"),
             ("ZoneMinTempC / ZoneMaxTempC", "DECIMAL(5,2)", "SCD1", "", "Allowed temperature range of the zone (StorageMinTempC / StorageMaxTempC)", S07, "Constant per logger in 07. Zones without logger: 2 / 8 or 15 / 25 from StorageCondition"),
             ("ZoneMaxHumidityPct", "DECIMAL(5,2)", "SCD1", "", "75 for cold zones, 65 for ambient", S07 + ".MaxHumidityPct", "Constant per logger in 07. Zones without logger: same value by ZoneType"),
             ("HasLogger", "BOOLEAN", "SCD1", "", "TRUE when the zone appears in 07", SYS, "EXISTS (zone in silver.iot_reading)"),
             ("ZoneSource", "VARCHAR", "SCD1", "", "Warehouse + logger / Warehouse only / Logger only", SYS, "CASE on presence in 04 and 07"),
         ]),
    dict(name="dim_device", kind="Standard (new)",
         pk="DeviceKey (INTEGER; -1 = Unknown member). DeviceID is UNIQUE", nk="DeviceID (VARCHAR)", source=S07,
         note="891 loggers: 24 fixed in warehouse zones and 867 that travel with one shipment each. Used to split the page between 'Warehouse zone' and 'Shipment'. "
              "The shipment device IDs (IOT-TRN-...) are not vehicles.",
         attrs=[
             ("DeviceKey", "INTEGER", "", "", "Surrogate PK", SYS, "max(DeviceKey) + ROW_NUMBER() over DeviceID; -1 = unknown"),
             ("DeviceID", "VARCHAR", "", "Level 2: Device", "NK", S07 + ".DeviceID", "Trimmed in Silver"),
             ("DeviceType", "VARCHAR", "SCD1", "", "Temperature-humidity logger / Multi-sensor GPS logger", S07 + ".DeviceType", "Trimmed in Silver"),
             ("AssetType", "VARCHAR", "SCD1", "Level 1: Asset type", "Warehouse zone or Shipment", S07 + ".AssetType", "CASE AssetType WHEN 'WarehouseZone' THEN 'Warehouse zone' ELSE 'Shipment' END"),
         ]),
    dict(name="dim_carrier", kind="Standard (new). Replaces dim_vehicle",
         pk="CarrierKey (INTEGER; -1 = Unknown member, used by every warehouse-zone reading). CarrierID is UNIQUE", nk="CarrierID (VARCHAR)", source=S03,
         note="5 carriers, each with one transport mode (Road, Refrigerated road or Air). The project guide asks for dim_vehicle, but no file has a vehicle ID, so the carrier and its mode are the "
              "transport class. This is our assumption. In Phase 2 CarrierID was only a degenerate key on fact_manufacturer_delivery.",
         attrs=[
             ("CarrierKey", "INTEGER", "", "", "Surrogate PK", SYS, "max(CarrierKey) + ROW_NUMBER() over CarrierID; -1 = unknown"),
             ("CarrierID", "VARCHAR", "", "Level 2: Carrier", "NK (CAR01 ... CAR05)", S03 + ".CarrierID", "Trimmed in Silver"),
             ("CarrierName", "VARCHAR", "SCD1", "", "e.g. SecureCold Transport", S03 + ".CarrierName", "Trimmed; overwrite from the latest load"),
             ("TransportMode", "VARCHAR", "SCD1", "Level 1: Transport mode", "Road / Refrigerated road / Air", S03 + ".TransportMode", "Trimmed. A second mode for the same carrier raises CARRIER_MODE_CONFLICT (warning)"),
         ]),
    dict(name="dim_warehouse", kind="Conformed with Phase 2, no change",
         pk="WarehouseKey (INTEGER; -1 = Unknown member)", nk="WarehouseID (VARCHAR)", source=S04,
         note="Same table as Phase 2 (6 warehouses + unknown). Readings from a zone logger use the zone's warehouse; shipment readings use the destination warehouse of the shipment, so the region slicer also works in transit.",
         attrs=[
             ("WarehouseKey / WarehouseID", "INTEGER / VARCHAR", "", "", "Surrogate PK / NK (WH001 ... WH006)", S04, "As Phase 2"),
             ("WarehouseName / WarehouseGLN", "VARCHAR", "SCD1", "Level 5: Warehouse", "", S04, "As Phase 2"),
             ("WarehouseTotalCapacityPacks", "INTEGER", "SCD1", "", "", S04, "As Phase 2"),
             ("LocationKey", "INTEGER", "SCD1", "", "FK to dim_location (City > State > Region)", S03, "As Phase 2"),
         ]),
    dict(name="dim_plant", kind="Conformed with Phase 2, no change",
         pk="PlantKey (INTEGER; -1 = Unknown member)", nk="PlantID (VARCHAR)", source=S03,
         note="Same table as Phase 2 (4 plants). Used on fact_lot_trace to show where a lot was made.",
         attrs=[("PlantKey / PlantID", "INTEGER / VARCHAR", "", "", "Surrogate PK / NK (PLT01 ... PLT04)", S03, "As Phase 2"),
                ("PlantName / PlantGLN", "VARCHAR", "SCD1", "Level: Plant", "", S03, "As Phase 2")]),
    dict(name="dim_medicine", kind="Conformed with Phase 1 and 2, no change",
         pk="MedicineKey (INTEGER, one per version; -1 = Unknown member)", nk="MedicineID (VARCHAR)", source=M01,
         note="Same table as Phase 1 and 2 (63 medicines, SCD2 on cost, prices and status). Only 3 medicines are cold chain (MED007 to MED009, 2-8 C). Phase 3 uses ColdChainFlag and the storage limits.",
         attrs=[("MedicineKey / MedicineID", "INTEGER / VARCHAR", "", "", "Surrogate PK / NK", M01, "As Phase 2"),
                ("GenericName, TherapeuticClass, DiseaseCategory", "VARCHAR", "SCD1", "Level 3 > 2 > 1", "Product hierarchy", M01, "As Phase 2"),
                ("ColdChainFlag, StorageMinTempC, StorageMaxTempC, MaxHumidityPct", "BOOLEAN / DECIMAL(5,2)", "SCD1", "", "Storage limits of the medicine", M01, "As Phase 2"),
                ("UnitManufacturingCostUSD, WholesalePriceUSD, ProductStatus", "DECIMAL(12,2) / VARCHAR", "SCD2", "", "Tracked by the same MD5 hash as Phase 1", M01, "As Phase 2"),
                ("EffectiveFromDate / EffectiveToDate / IsCurrent", "DATE / BOOLEAN", "", "", "SCD2 validity window", SYS, "As Phase 2")]),
    dict(name="dim_location", kind="Outrigger, conformed with Phase 1 and 2, no change",
         pk="LocationKey (INTEGER; -1 = Unknown member)", nk="City + State + CountryCode", source=S03,
         note="Same table as Phase 2. Gives the Region level for the warehouse slicer.",
         attrs=[("LocationKey", "INTEGER", "", "", "Surrogate PK", SYS, "As Phase 2"),
                ("City / State / CountryCode / Region", "VARCHAR", "SCD1", "Level 4 > 3 > 1, Region = 2", "", S03, "As Phase 2")]),
]

OTHER_DIMS = [
    dict(name="junk_reading_status", type="Junk", pk="ReadingStatusKey (INTEGER; -1 = Unknown member). ReadingStatusHash is UNIQUE",
         nk="ReadingStatusHash = md5(AlertSeverity, ReadingQuality, BreachType, DoorOpenFlag, LateArrivalFlag)",
         note="Low-cardinality flags of one reading: 3 x 2 x 5 x 2 x 2 = max 120 combinations. The three source breach flags (temperature, humidity, threshold) are folded into BreachType. "
              "SourceStream is left out (it repeats AssetType).",
         attrs=[
             ("ReadingStatusKey", "INTEGER", "", "", "Surrogate PK", SYS, "max(ReadingStatusKey) + ROW_NUMBER() over ReadingStatusHash; -1 = unknown"),
             ("ReadingStatusHash", "VARCHAR", "", "", "UNIQUE MD5 natural key", S07, "md5(concat_ws(chr(31), AlertSeverity, ReadingQuality, BreachType, DoorOpenFlag, LateArrivalFlag))"),
             ("AlertSeverity", "VARCHAR", "", "", "Normal / Warning / Critical", S07 + ".AlertSeverity", "Trimmed in Silver"),
             ("ReadingQuality", "VARCHAR", "", "", "Valid / Suspect", S07 + ".ReadingQuality", "Trimmed in Silver. Suspect readings are kept but not counted as breaches"),
             ("BreachType", "VARCHAR", "", "", "None / Temperature / Humidity / Temperature + humidity / Shock",
              S07 + ".TemperatureBreachFlag, HumidityBreachFlag, ThresholdBreachFlag",
              "CASE WHEN T='Y' AND H='Y' THEN 'Temperature + humidity' WHEN T='Y' THEN 'Temperature' WHEN H='Y' THEN 'Humidity' WHEN ThresholdBreachFlag='Y' THEN 'Shock' ELSE 'None' END"),
             ("DoorOpenFlag", "BOOLEAN", "", "", "Door open at the time of the reading", S07 + ".DoorOpenFlag", "Y/N -> TRUE/FALSE in Silver"),
             ("LateArrivalFlag", "BOOLEAN", "", "", "TRUE when DataLatencySeconds > 300", S07 + ".LateArrivalFlag", "Y/N -> TRUE/FALSE in Silver"),
         ]),
    dict(name="junk_trace_status", type="Junk", pk="TraceStatusKey (INTEGER; -1 = Unknown member). TraceStatusHash is UNIQUE",
         nk="TraceStatusHash = md5(ExposureStatus, StorageClass)",
         note="6 combinations. Says whether a lot could be checked at all: a lot in a zone with no logger is 'Not monitored', not 'clean'.",
         attrs=[
             ("TraceStatusKey", "INTEGER", "", "", "Surrogate PK", SYS, "max(TraceStatusKey) + ROW_NUMBER() over TraceStatusHash; -1 = unknown"),
             ("TraceStatusHash", "VARCHAR", "", "", "UNIQUE MD5 natural key", GOLD, "md5(concat_ws(chr(31), ExposureStatus, StorageClass))"),
             ("ExposureStatus", "VARCHAR", "", "", "Monitored - clean / Monitored - excursion / Not monitored", GOLD,
              "CASE WHEN NOT dim_storage_zone.HasLogger THEN 'Not monitored' WHEN ZoneBreachReadings > 0 THEN 'Monitored - excursion' ELSE 'Monitored - clean' END"),
             ("StorageClass", "VARCHAR", "", "", "Cold chain / Ambient", GOLD, "dim_storage_zone.ZoneType of the lot's zone"),
         ]),
    dict(name="dim_date roles (Role-Playing Views)", type="Role-Playing", pk="DateKey (INTEGER)", nk="FullDate (DATE)",
         note="One physical gold.dim_date. Reused from Phase 2: dim_lot_receipt_date, dim_expiry_date, dim_dispatch_date, dim_delivery_date. New in Phase 3: three views.",
         attrs=[
             ("dim_exposure_date", "view", "", "", "New: ReadingDateKey / ExposureDateKey of the sensor facts", SYS, "Same columns as dim_date"),
             ("dim_first_sale_date", "view", "", "", "New: fact_lot_trace.FirstSaleDateKey", SYS, "Same columns as dim_date"),
             ("dim_last_sale_date", "view", "", "", "New: fact_lot_trace.LastSaleDateKey", SYS, "Same columns as dim_date"),
             ("dim_lot_receipt_date, dim_expiry_date, dim_dispatch_date, dim_delivery_date", "view", "", "", "From Phase 2, reused on fact_lot_trace", SYS, "Same columns as dim_date"),
         ]),
    dict(name="Bridge tables", type="Bridge Table (none needed)", pk="-", nk="-",
         note="A lot sits in one zone for its whole life (964 of 964 lots), a lot comes from one shipment line and a reading belongs to one device, so there is no many-to-many link.",
         attrs=[]),
]

# column: (name, type, fk, measure, degenerate, source, comment, transformation)
N, F, SE, NO, Y = "Non", "Fully Additive", "Semi-Additive", "Non-Additive", "Y"
FACTS = [
    dict(name="fact_iot_reading",
         grain="One row per sensor reading. Seed data: 293,425 rows, 891 loggers (24 warehouse zones, 867 shipments), 2023-01-01 to 2025-12-31.",
         type="Transactional. Fed by the micro-batch DAG every 5 minutes.",
         pk="PRIMARY KEY (SensorReadingID). UNIQUE (DeviceKey, EventTimestampUTC)",
         part="Appended ORDER BY ReadingDateKey so DuckDB row groups align with date ranges. Incremental append (WHERE NOT EXISTS on SensorReadingID), so a micro-batch can be replayed safely.",
         idx="ART PRIMARY KEY index on SensorReadingID. Power BI does not read this table; it is kept for drill-down and for rebuilding the hourly fact.",
         cols=[
             ("SensorReadingID", "VARCHAR", "N", N, Y, S07 + ".SensorReadingID", "Primary key / lineage", "Trimmed in Silver; NOT NULL; unique (duplicates quarantined)"),
             ("ReadingDateKey", "INTEGER", "Y", N, "N", S07 + ".EventTimestampUTC", "Role: dim_exposure_date (UTC day)", "JOIN dim_date ON FullDate = CAST(EventTimestampUTC AS DATE); no match -> -1"),
             ("TimeOfDayKey", "INTEGER", "Y", N, "N", S07 + ".EventTimestampUTC", "FK to dim_time_of_day", "hour(EventTimestampUTC)"),
             ("DeviceKey", "INTEGER", "Y", N, "N", S07 + ".DeviceID", "FK to dim_device", "JOIN dim_device ON DeviceID; no match -> -1"),
             ("StorageZoneKey", "INTEGER", "Y", N, "N", S07 + ".StorageZoneID", "FK to dim_storage_zone. -1 for shipment loggers", "JOIN dim_storage_zone ON StorageZoneID; NULL -> -1"),
             ("WarehouseKey", "INTEGER", "Y", N, "N", S07 + ".WarehouseID / " + S03 + ".DestinationWarehouseID", "Zone readings: the zone's warehouse. Shipment readings: destination warehouse", "Zone: JOIN dim_warehouse ON 07.WarehouseID. Shipment: via ShipmentID -> 03 DestinationWarehouseID"),
             ("CarrierKey", "INTEGER", "Y", N, "N", S03 + ".CarrierID (via ShipmentID)", "FK to dim_carrier. -1 for zone loggers", "ShipmentID -> 03 CarrierID -> dim_carrier; NULL -> -1"),
             ("ReadingStatusKey", "INTEGER", "Y", N, "N", S07 + ".(AlertSeverity, ReadingQuality, breach and door flags, LateArrivalFlag)", "FK to junk_reading_status", "JOIN junk_reading_status ON ReadingStatusHash; no match -> -1"),
             ("ShipmentID", "VARCHAR", "N", N, Y, S07 + ".ShipmentID", "NULL for zone loggers. Joins to the shipment line (Phase 2)", "Trimmed in Silver; must exist in silver.shipment_line"),
             ("SSCC18", "VARCHAR", "N", N, Y, S07 + ".SSCC18", "Pallet code, kept as 18-character text", "Trimmed; must equal 03 SSCC18 of the shipment"),
             ("EventTimestampUTC / IngestionTimestampUTC", "TIMESTAMP", "N", N, Y, S07 + ".EventTimestampUTC, IngestionTimestampUTC", "Exact times of the reading and of its arrival", "CAST(replace(..., 'Z', '') AS TIMESTAMP); UTC"),
             ("EventSequenceNumber", "INTEGER", "N", N, Y, S07 + ".EventSequenceNumber", "Counter per device. A jump means a lost reading", "TRY_CAST AS INTEGER"),
             ("TemperatureC", "DECIMAL(5,2)", "N", NO, "N", S07 + ".TemperatureC", "Never SUM. Use MIN, MAX or AVG", "TRY_CAST AS DECIMAL(5,2); between -40 and 60 else quarantined"),
             ("RelativeHumidityPct", "DECIMAL(5,2)", "N", NO, "N", S07 + ".RelativeHumidityPct", "Never SUM", "TRY_CAST; between 0 and 100"),
             ("ShockG", "DECIMAL(6,3)", "N", NO, "N", S07 + ".ShockG", "Warehouse loggers stay under 0.12 g. Shipment loggers go up to 4.5 g", "TRY_CAST AS DECIMAL(6,3); >= 0"),
             ("AllowedMinTempC / AllowedMaxTempC / AllowedMaxHumidityPct", "DECIMAL(5,2)", "N", NO, "N", S07 + ".StorageMinTempC, StorageMaxTempC, MaxHumidityPct", "Limits carried on the reading itself (2-8 or 15-25 C; 75 or 65 %). Shipment loggers have no zone row to hold them", "TRY_CAST; Min <= Max"),
             ("TempDeviationC", "DECIMAL(5,2)", "N", NO, "N", "Derived in Silver", "Degrees outside the allowed range, 0 when inside", "GREATEST(AllowedMinTempC - TemperatureC, TemperatureC - AllowedMaxTempC, 0)"),
             ("HumidityOverPct", "DECIMAL(5,2)", "N", NO, "N", "Derived in Silver", "Points above the humidity limit, 0 when inside", "GREATEST(RelativeHumidityPct - AllowedMaxHumidityPct, 0)"),
             ("BatteryLevelPct / SignalStrengthDbm", "INTEGER", "N", NO, "N", S07 + ".BatteryLevelPct, SignalStrengthDbm", "Sensor health", "TRY_CAST AS INTEGER"),
             ("DataLatencySeconds", "INTEGER", "N", NO, "N", S07 + ".DataLatencySeconds", "Seconds between the event and its arrival (2 to 3,600 in the seed data)", "TRY_CAST AS INTEGER; = IngestionTimestampUTC - EventTimestampUTC"),
             ("_loaded_at", "TIMESTAMPTZ", "N", N, "N", SYS, "Audit timestamp", "current_timestamp at Gold insert"),
         ],
         derived=[
             ("Late Reading %", "100.0 * COUNT(*) FILTER (WHERE j.LateArrivalFlag) / NULLIF(COUNT(*), 0)", "Data freshness check (1.6% in the seed data)"),
             ("Suspect Reading %", "100.0 * COUNT(*) FILTER (WHERE j.ReadingQuality = 'Suspect') / NULLIF(COUNT(*), 0)", "Sensor health (0.7% in the seed data)"),
         ]),
    dict(name="fact_thermal_exposure_hourly",
         grain="One row per logger and hour that has at least one reading (so no empty hours). Seed data: 260,833 rows. A warehouse logger reports every 180 minutes, a shipment logger every 30 or 60.",
         type="Periodic snapshot (hourly), recalculated for the hours a micro-batch touched.",
         pk="PRIMARY KEY (ExposureDateKey, TimeOfDayKey, DeviceKey).",
         part="Appended ORDER BY ExposureDateKey. Late readings (up to 1 hour) land in an hour that already exists, so the loader deletes and rebuilds only the (date, hour, device) rows touched by the new batch (INSERT OR REPLACE).",
         idx="ART composite PRIMARY KEY on (ExposureDateKey, TimeOfDayKey, DeviceKey). Pre-aggregated gold.agg_excursion_month and agg_carrier_quarter for Dashboards 1 and 2. Power BI reads this table.",
         cols=[
             ("ExposureDateKey", "INTEGER", "Y", N, "N", "silver.iot_reading.EventTimestampUTC", "Role: dim_exposure_date (UTC day)", "JOIN dim_date ON FullDate = date of date_trunc('hour', EventTimestampUTC)"),
             ("TimeOfDayKey", "INTEGER", "Y", N, "N", "silver.iot_reading.EventTimestampUTC", "FK to dim_time_of_day", "hour(EventTimestampUTC)"),
             ("DeviceKey", "INTEGER", "Y", N, "N", "silver.iot_reading.DeviceID", "FK to dim_device", "JOIN dim_device ON DeviceID"),
             ("StorageZoneKey", "INTEGER", "Y", N, "N", "silver.iot_reading.StorageZoneID", "-1 for shipment loggers", "JOIN dim_storage_zone; NULL -> -1"),
             ("WarehouseKey", "INTEGER", "Y", N, "N", "silver.iot_reading.WarehouseID / destination warehouse", "Same rule as fact_iot_reading", "Same lookup as fact_iot_reading"),
             ("CarrierKey", "INTEGER", "Y", N, "N", "silver.iot_reading (via ShipmentID)", "-1 for zone loggers", "Same lookup as fact_iot_reading"),
             ("ShipmentID", "VARCHAR", "N", N, Y, "silver.iot_reading.ShipmentID", "NULL for zone loggers", "any_value(ShipmentID) per device-hour"),
             ("ReadingCount", "INTEGER", "N", F, "N", "silver.iot_reading", "All readings of the hour", "COUNT(*)"),
             ("ValidReadingCount", "INTEGER", "N", F, "N", "silver.iot_reading.ReadingQuality", "Denominator of the excursion rate", "COUNT(*) FILTER (WHERE ReadingQuality = 'Valid')"),
             ("BreachReadingCount", "INTEGER", "N", F, "N", "silver.iot_reading", "Valid readings with temperature or humidity outside the limits", "COUNT(*) FILTER (WHERE Valid AND (TemperatureBreachFlag OR HumidityBreachFlag))"),
             ("TempBreachCount / HumidityBreachCount", "INTEGER", "N", F, "N", "silver.iot_reading", "One reading can count in both, so the two add up to at least BreachReadingCount", "COUNT(*) FILTER (WHERE Valid AND TemperatureBreachFlag) / (... HumidityBreachFlag)"),
             ("ShockEventCount", "INTEGER", "N", F, "N", "silver.iot_reading", "Valid readings over the shock threshold with temperature and humidity fine. Only shipment loggers have them", "COUNT(*) FILTER (WHERE Valid AND ThresholdBreachFlag AND NOT TemperatureBreachFlag AND NOT HumidityBreachFlag)"),
             ("CriticalAlertCount / WarningAlertCount", "INTEGER", "N", F, "N", "silver.iot_reading.AlertSeverity", "Counted on all readings, suspect ones included", "COUNT(*) FILTER (WHERE AlertSeverity = 'Critical') / ('Warning')"),
             ("LateReadingCount", "INTEGER", "N", F, "N", "silver.iot_reading.LateArrivalFlag", "Readings that arrived more than 300 s late", "COUNT(*) FILTER (WHERE LateArrivalFlag)"),
             ("ReadingIntervalMinutes", "INTEGER", "N", NO, "N", "Derived in Silver", "Minutes each reading stands for: 180 for zone loggers, 30 or 60 for shipment loggers", "median of the gaps between consecutive readings of the device"),
             ("OutOfRangeMinutes", "INTEGER", "N", F, "N", "Derived", "Estimate: a breach reading is taken as out of range until the next reading", "BreachReadingCount * ReadingIntervalMinutes"),
             ("MinTempC / AvgTempC / MaxTempC", "DECIMAL(5,2)", "N", NO, "N", "silver.iot_reading.TemperatureC", "Use MIN of MIN, MAX of MAX; never SUM", "MIN / AVG / MAX(TemperatureC)"),
             ("MaxHumidityPct", "DECIMAL(5,2)", "N", NO, "N", "silver.iot_reading.RelativeHumidityPct", "Use MAX", "MAX(RelativeHumidityPct)"),
             ("MaxTempDeviationC", "DECIMAL(5,2)", "N", NO, "N", "silver.iot_reading.TempDeviationC", "Worst degrees outside the range in the hour", "MAX(TempDeviationC)"),
             ("MaxShockG", "DECIMAL(6,3)", "N", NO, "N", "silver.iot_reading.ShockG", "Use MAX", "MAX(ShockG)"),
             ("_loaded_at", "TIMESTAMPTZ", "N", N, "N", SYS, "Audit timestamp", "current_timestamp at Gold insert"),
         ],
         derived=[
             ("Excursion Rate %", "100.0 * SUM(BreachReadingCount) / NULLIF(SUM(ValidReadingCount), 0), on warehouse-zone loggers", "Q1 / Dashboard 1 (0.37% on the seed data: 0.46% cold, 0.28% ambient)"),
             ("Out-of-Range Hours", "SUM(OutOfRangeMinutes) / 60.0", "Q1 / Dashboard 1 (2,331 h on the seed data, zones)"),
             ("Critical Alerts", "SUM(CriticalAlertCount)", "Dashboard 1 card (204 in zones, 167 in transit)"),
             ("Shock Events per 1,000 Readings", "1000.0 * SUM(ShockEventCount) / NULLIF(SUM(ReadingCount), 0), on shipment loggers", "Q2 / Dashboard 2 (317 events; no in-transit temperature breach in the seed data)"),
         ]),
    dict(name="fact_lot_trace",
         grain="One row per warehouse lot, from the shipment line that brought it to the last sale. ",
         type="Accumulating snapshot: date milestones dispatch -> delivery -> receipt -> first sale -> last sale. The row is replaced when sales or readings add something new.",
         pk="PRIMARY KEY (WarehouseLotID). ProductionBatchID is not unique (a batch can be split over lots).",
         part="Rebuilt for the lots whose zone, sales or inventory changed since the last run (INSERT OR REPLACE on WarehouseLotID). Runs after the sales load (Phase 1) and the exposure load.",
         idx="ART PRIMARY KEY on WarehouseLotID. Small table (964 rows), no extra index. Pre-aggregated gold.agg_lot_trace_warehouse for Dashboard 3.",
         cols=[
             ("WarehouseLotID", "VARCHAR", "N", N, Y, S04 + ".WarehouseLotID", "Primary key. Same ID as fact_sales and fact_warehouse_inventory", "Trimmed in Silver; one row per lot"),
             ("ProductionBatchID", "VARCHAR", "N", N, Y, S04 + ".ProductionBatchID", "Links to fact_manufacturing_batch (Phase 2)", "From fact_warehouse_inventory"),
             ("InboundShipmentID / InboundShipmentLineNumber", "VARCHAR / INTEGER", "N", N, Y, S04 + ".InboundShipmentID, InboundShipmentLineNumber", "Links to fact_manufacturer_delivery (Phase 2)", "From fact_warehouse_inventory"),
             ("DispatchDateKey", "INTEGER", "Y", N, "N", S03 + ".DispatchDate", "Role: dim_dispatch_date", "From fact_manufacturer_delivery of the lot's shipment line"),
             ("DeliveryDateKey", "INTEGER", "Y", N, "N", S03 + ".ActualDeliveryDate", "Role: dim_delivery_date", "From fact_manufacturer_delivery"),
             ("LotReceiptDateKey", "INTEGER", "Y", N, "N", S04 + ".SnapshotDate", "Role: dim_lot_receipt_date (first snapshot of the lot)", "MIN(SnapshotDateKey) over the lot in fact_warehouse_inventory"),
             ("FirstSaleDateKey / LastSaleDateKey", "INTEGER", "Y", N, "N", S05 + ".SalesDate", "Roles: dim_first_sale_date, dim_last_sale_date. -1 while the lot has no sale (8 lots)", "MIN / MAX(SalesDateKey) of fact_sales for the lot; none -> -1"),
             ("ExpiryDateKey", "INTEGER", "Y", N, "N", S04 + ".BatchExpiryDate", "Role: dim_expiry_date", "From fact_warehouse_inventory"),
             ("MedicineKey", "INTEGER", "Y", N, "N", S04 + ".MedicineID", "SCD2 version valid on the receipt date", "JOIN dim_medicine ON MedicineID AND receipt date BETWEEN EffectiveFromDate AND EffectiveToDate"),
             ("PlantKey", "INTEGER", "Y", N, "N", S03 + ".OriginPlantID", "FK to dim_plant", "OriginPlantKey of the shipment line"),
             ("CarrierKey", "INTEGER", "Y", N, "N", S03 + ".CarrierID", "FK to dim_carrier", "JOIN dim_carrier ON CarrierID of the shipment line"),
             ("WarehouseKey", "INTEGER", "Y", N, "N", S04 + ".WarehouseID", "FK to dim_warehouse", "From fact_warehouse_inventory"),
             ("StorageZoneKey", "INTEGER", "Y", N, "N", S04 + ".StorageZoneID", "FK to dim_storage_zone. A lot never changes zone in the seed data", "JOIN dim_storage_zone ON StorageZoneID"),
             ("TraceStatusKey", "INTEGER", "Y", N, "N", GOLD, "FK to junk_trace_status", "From HasLogger of the zone and ZoneBreachReadings; see junk_trace_status"),
             ("ReceivedPacks", "INTEGER", "N", F, "N", S04 + ".ReceivedQuantityPacks", "Packs that came into the lot", "SUM(ReceivedQuantityPacks) over the lot"),
             ("SoldPacks", "INTEGER", "N", F, "N", S05 + ".QuantitySoldPacks", "Packs sold from the lot to pharmacies (returns not netted)", "SUM(QuantitySoldPacks) of fact_sales for the lot; none -> 0"),
             ("PharmaciesServed", "INTEGER", "N", NO, "N", S05 + ".PharmacyID", "Distinct pharmacies. Cannot be added across lots", "COUNT(DISTINCT PharmacyKey) of fact_sales for the lot"),
             ("ZoneBreachReadings", "INTEGER", "N", F, "N", "fact_thermal_exposure_hourly", "Breach readings of the lot's zone on the days the lot was in stock. Zone level, not lot level", "SUM(BreachReadingCount) of the zone on the days with a snapshot of the lot"),
             ("ZoneOutOfRangeMinutes", "INTEGER", "N", F, "N", "fact_thermal_exposure_hourly", "Estimated minutes out of range in that zone while the lot was in stock", "SUM(OutOfRangeMinutes), same days"),
             ("TransitShockEvents", "INTEGER", "N", F, "N", "fact_thermal_exposure_hourly", "Shock events on the inbound shipment (shared by all lines of the shipment)", "SUM(ShockEventCount) for the lot's ShipmentID"),
             ("_loaded_at", "TIMESTAMPTZ", "N", N, "N", SYS, "Audit timestamp", "current_timestamp at Gold insert"),
         ],
         derived=[
             ("Monitoring Coverage %", "100.0 * COUNT(*) FILTER (WHERE ExposureStatus <> 'Not monitored') / COUNT(*). The cold-chain card filters StorageClass = 'Cold chain'", "Q3 / Dashboard 3 (16.6% of all lots; 4 of 24 cold-chain lots)"),
             ("Lots with Excursion", "COUNT(*) FILTER (WHERE ExposureStatus = 'Monitored - excursion')", "Q3 / Dashboard 3 (133 lots, 4 of them cold chain)"),
             ("Packs Already Sold", "SUM(SoldPacks) over the lots with an excursion", "Q3 recall scope (86,095 packs, 60 pharmacies)"),
         ]),
    dict(name="fact_manufacturer_delivery (Phase 2, reused)",
         grain="One row per shipment line from plant to warehouse (999 lines, 897 shipments). Not changed in Phase 3.",
         type="Transactional (built in Phase 2).",
         pk="PRIMARY KEY (ShipmentID, ShipmentLineNumber).",
         part="As Phase 2.",
         idx="As Phase 2. Phase 3 joins dim_carrier on CarrierID, which Phase 2 already stores as a degenerate key, so the Phase 2 table needs no ALTER.",
         cols=[
             ("ShipmentID / ShipmentLineNumber", "VARCHAR / INTEGER", "N", N, Y, S03, "Composite PK. ShipmentID also joins the readings in fact_iot_reading", "As Phase 2"),
             ("CarrierID", "VARCHAR", "N", N, Y, S03 + ".CarrierID", "Looked up in dim_carrier by CarrierID (Power BI view adds CarrierKey)", "As Phase 2"),
             ("ActualDeliveryDateKey / DestinationWarehouseKey", "INTEGER", "Y", N, "N", S03, "Date and warehouse used by Dashboard 2", "As Phase 2"),
             ("ShipmentProfileKey", "INTEGER", "Y", N, "N", S03 + ".OTIFFlag ...", "junk_shipment_profile holds OTIFFlag and TransportMode", "As Phase 2"),
             ("ShippedQuantityPacks / FreightCostUSD", "INTEGER / DECIMAL(12,2)", "N", F, "N", S03, "Freight cost per pack = sum of cost / sum of packs", "As Phase 2"),
             ("TransitHours", "DECIMAL(8,2)", "N", NO, "N", S03 + ".TransitHours", "Use AVG", "As Phase 2"),
         ],
         derived=[
             ("Carrier OTIF %", "100.0 * COUNT(*) FILTER (WHERE j.OTIFFlag) / NULLIF(COUNT(*), 0), by CarrierID", "Q2 / Dashboard 2 (89.0% overall, 86.5% to 91.0% by carrier)"),
             ("Freight Cost per Pack (USD)", "SUM(FreightCostUSD) / NULLIF(SUM(ShippedQuantityPacks), 0)", "Q2 / Dashboard 2 (0.286 overall; air carrier 0.559, others 0.16 to 0.27)"),
         ]),
]
FACTS[2]["grain"] = ("One row per warehouse lot, from the shipment line that brought it to its last sale. Seed data: 964 lots from 538 batches. "
                     "Every lot resolves to its shipment line, batch and carrier (964 of 964).")

# ------------------------------------------------------------------ business text
BR = {
    "C2": "Pharmaceutical cold-chain distribution: product traceability and storage conditions.",
    "C3": "Batch traceability and cold-chain condition monitoring (plant -> carrier -> warehouse zone -> pharmacy)",
    "C4": ("A batch is made in one of 4 plants (02) and sent to a regional warehouse in a shipment of one or more lines (03). Shipments that carry a logger report temperature, "
           "humidity and shock every 30 or 60 minutes while on the road (07). At the warehouse the batch becomes a lot (04), goes into a storage zone (ambient 15-25 C or cold 2-8 C) and is "
           "counted every day. Zone loggers report every 3 hours (07). Pharmacies then buy from the lot (05, through WarehouseLotID).\n"
           "Each reading carries the limits that apply to it (2-8 or 15-25 C, humidity 75 or 65 %), so a breach is a reading outside its own limits. Readings arrive as a stream, "
           "usually within a minute but sometimes up to an hour late, so the hourly figures have to be recalculated when late readings come in.\n"
           "Phase 3 builds three things on this: (1) hourly exposure per zone and per shipment, (2) one row per lot that links batch, plant, shipment, carrier, zone, exposure and sales, "
           "so a recall can start at either end, (3) carrier OTIF and freight cost next to the alerts seen in transit."),
    "C5": ("Head of Quality Assurance and Regulatory Compliance,\nCold-Chain Operations Manager,\nRegional Warehouse Managers,\nLogistics and Carrier Manager,\n"
           "Recall Coordinator,\nSupply Chain Finance Analyst"),
    "C6": ("Without a DWH:\n- Logger files are downloaded and checked by hand after delivery, if at all, and the warehouse zone logs sit in a separate system.\n"
           "- Nobody can say quickly which lots were stored in a zone during an excursion, or who bought them.\n"
           "- Carrier cost and carrier service are looked at in different reports.\n\n"
           "With a DWH:\n- Readings are rolled up every hour and compared with their own limits, so a bad zone or carrier shows the same day.\n"
           "- Any lot or batch can be followed from the plant to the pharmacies in one query.\n"
           "- Zones with no logger are visible as a gap, not as 'no problem'."),
    "C7": ("1. Pfizer COVID-19 vaccine distribution (2020/21): every shipper carried a GPS thermal sensor and was followed from control towers 24 hours a day. "
           "Sources: Pfizer distribution fact sheet (https://health.mo.gov/living/healthcondiseases/communicable/novel-coronavirus-lpha/pdf/distribution-factsheet-pfizer.pdf) and DHL "
           "(https://www.dhl.com/global-en/delivered/innovation/ingenious-supply-chain-solutions-for-revolutionary-vaccines.html). The figures in these are reported by the companies themselves.\n"
           "2. Controlant: a real-time logger and data platform sold to drug makers and carriers, used among others for the Pfizer vaccine. Vendor page: https://www.controlant.com/pharma "
           "(marketing material, results not independently checked).\n"
           "3. US Drug Supply Chain Security Act (DSCSA): since 27 Nov 2023 trading partners must exchange lot-level product data electronically. This is the reason for lot-to-sale tracing. "
           "FDA guidance: https://www.fda.gov/regulatory-information/search-fda-guidance-documents/dscsa-standards-interoperable-exchange-information-tracing-certain-human-finished-prescription-drugs"),
    "C8": ("1. Temperature and humidity excursions by warehouse, storage zone, month and hour of day, in the warehouse zones and in transit, with the hours spent out of range.  [Dashboard 1]\n"
           "2. Carrier performance: OTIF %, freight cost per pack, transit hours and in-transit alerts by carrier and quarter.  [Dashboard 2]\n"
           "3. Lot traceability: for a lot or batch, show plant, shipment, carrier, warehouse and zone, the exposure while it was stored and how many packs were sold to which pharmacies (recall scope).  [Dashboard 3]\n"
           "4. Monitoring coverage: how many lots, cold-chain lots in particular, are stored in a zone that has a logger."),
    "C9": ("1. Data freshness: share of readings that arrive late and the delay, because an alert is only useful if it is early.\n"
           "2. Excursion duration and repeat excursions per zone (the same zone failing again and again).\n"
           "3. Door-open readings next to excursions.\n"
           "4. Sensor health: battery, signal and suspect readings.\n"
           "5. Cold-chain stock value in lots with an excursion (packs x unit cost).\n"
           "Note: the source flag TemperatureExcursionFlag in 03 is N on all 999 lines, but 07 has breaches, so we derive excursions from the readings and ignore the 03 flag."),
    "C10": ("1. Excursion Rate % = readings outside their limits / valid readings (warehouse zones)\n"
            "2. Out-of-Range Hours = breach readings x minutes between readings / 60\n"
            "3. Critical Alerts = readings with AlertSeverity = Critical\n"
            "4. Cold-Chain Monitoring Coverage % = cold-chain lots stored in a zone with a logger / all cold-chain lots\n"
            "5. Lots with Excursion and Packs Already Sold (recall scope)\n"
            "6. Carrier OTIF % = OTIF shipment lines / all lines\n"
            "7. Freight Cost per Pack (USD) = freight cost / shipped packs\n"
            "8. In-transit Shock Events per 1,000 readings\n"
            "9. Late Reading % = readings that arrive more than 300 seconds late / all readings"),
    "C11": "Show which cold-chain stock was exposed to bad conditions, where it came from and where it went, using one model for sensors, shipments, lots and sales.",
}

EXCLUDED = [
    (S07, "- (excluded)", "Latitude, Longitude, SourceStream", "", "Not on the Phase 3 page (no map). SourceStream repeats AssetType"),
    (S03, "- (excluded)", "SealNumber, ProofOfDeliveryFlag, EPCISEventType, TemperatureMonitoringRequiredFlag, TemperatureExcursionFlag, DeliveryExceptionReason, ShipmentStatus", "",
     "Constant or empty in the data (Proof of delivery is Y on all lines, EPCIS and status never change), or a copy of ColdChainRequiredFlag. TemperatureExcursionFlag is N on all lines, so we derive excursions from 07. The exception reason is a later add-on"),
    (S04, "- (excluded)", "CycleCountPerformedFlag, CycleCountVariancePacks, DockToStockHours, OrderPickingAccuracyPct, AllocatedBinCapacityPacks, WarehouseActivityStatus", "", "Operations metrics, not part of the cold-chain or trace questions"),
]

# ------------------------------------------------------------------ 1. Business.Req.XRay
br = wb["Business.Req.XRay"]
br["A1"].value = "X-Ray of Business Requirements to build the DWH: Phase 3, Traceability and Cold-Chain Integrity (TCI)"
for coord, text in BR.items():
    br[coord].value = text
    br[coord].alignment = WRAP
for r in range(4, 11):
    br.row_dimensions[r].height = 190 if r in (4, 7) else 150

# ------------------------------------------------------------------ 2. OLTP.XRay
ox = wb["OLTP.XRay"]
ox["A1"].value = "X-Ray of OLTP Tables to identify data for DWH: Phase 3 (TCI)"
ox["C2"].value = BR["C11"]
ox["C3"].value = "07_iot_streaming_data, 03_manufacturer_delivery_data, 04_warehouse_data, 05_pharmacy_sales_data, 01_master_data (+ system-generated dim_date). Gold tables of Phase 1 and 2 are reused."
for m in list(ox.merged_cells.ranges):
    if m.min_row >= 5:
        ox.unmerge_cells(str(m))
ox.delete_rows(5, ox.max_row)

rows = []  # (src, target, dim_attr, fact_attr, comment)
for d in DIMS[1:5] + [o for o in OTHER_DIMS if o["attrs"] and o["type"] == "Junk"]:
    for a in d["attrs"]:
        if a[5] in (SYS, GOLD):
            continue
        rows.append((a[5].split(".")[0] if "/" not in a[5] else a[5], d["name"], a[0], "", a[4] or a[6]))
for f in FACTS[:3]:
    for c in f["cols"]:
        if c[5] in (SYS,) or c[5].startswith(("silver.", "Derived", "fact_", "Gold")):
            continue
        src_file = c[5].split(".")[0]
        if c[2] == "Y" or c[4] == "Y":
            rows.append((src_file, f["name"], c[5].split(".", 1)[-1] + (" -> " + c[0] if c[2] == "Y" else ""), "", ("FK lookup. " if c[2] == "Y" else "Degenerate dimension. ") + c[6]))
        else:
            rows.append((src_file, f["name"], "", c[0], f"{c[3]}. {c[6]}"))
rows.append((SYS, "dim_time_of_day / dim_date", "24 hours; calendar 2023-01-01 ... 2029-12-31", "", "Generated"))
rows += EXCLUDED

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


tr_title("Specify Transformation actions of all Attributes to be exported into Dimension Tables (Phase 3)")
tr_header(["Sno", "Attrb.Name", "DimTable Name", "Data.Type", "Transformation Action", "Comments (source)"])
n = 0
for d in DIMS[:5] + [o for o in OTHER_DIMS if o["type"] == "Junk"]:
    for a in d["attrs"]:
        n += 1
        tr_row([n, a[0], d["name"], a[1], a[6], a[5]])
n += 1
tr_row([n, "All attributes", "dim_warehouse, dim_plant, dim_medicine, dim_location", "-", "Reused from Phase 2 without change", "See IER.Excel.xlsx"])
r += 1
tr_title("Specify Transformation Actions of all Facts to be exported into the Fact Tables (Phase 3)")
tr_header(["Sno", "Attrb.Name", "FactTable name", "Data.Type", "Transformation Action", "Comments (source)"])
n = 0
for f in FACTS[:3]:
    for c in f["cols"]:
        n += 1
        tr_row([n, c[0], f["name"], c[1], c[7], c[5]])
r += 1
tr_title("Data validation rules: Silver (ODS -> Silver for the readings) and Gold (Phase 3 quality checks)")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action on failure", "Reason code / comments"])
QUAR = "Quarantine row (silver.quarantine_rows)"
RULES = [
    ("SensorReadingID, DeviceID, AssetType, EventTimestampUTC not blank", S07, "Completeness", QUAR, "READING_ID_REQUIRED, DEVICE_ID_REQUIRED, ASSET_TYPE_REQUIRED, EVENT_TIME_REQUIRED"),
    ("SensorReadingID unique in the batch and not already in silver.iot_reading", S07, "Uniqueness", "Keep the first row, quarantine the others", "DUPLICATE_READING_IN_BATCH, DUPLICATE_READING_ALREADY_LOADED. Makes a replayed micro-batch harmless"),
    ("EventTimestampUTC is a valid timestamp, >= 2023-01-01 and not after IngestionTimestampUTC", S07, "Validity", QUAR, "EVENT_TIME_INVALID, EVENT_AFTER_INGESTION (0 rows in the seed data)"),
    ("TemperatureC, RelativeHumidityPct, ShockG, BatteryLevelPct, SignalStrengthDbm, DataLatencySeconds parse as numbers", S07, "Validity (type)", QUAR, "TEMPERATURE_INVALID, HUMIDITY_INVALID, SHOCK_INVALID, BATTERY_INVALID, SIGNAL_INVALID, LATENCY_INVALID"),
    ("TemperatureC between -40 and 60; humidity and battery between 0 and 100; ShockG >= 0 (sensor limits, our assumption)", S07, "Validity (range)", QUAR, "TEMPERATURE_OUT_OF_SENSOR_RANGE, HUMIDITY_OUT_OF_RANGE, BATTERY_OUT_OF_RANGE, SHOCK_NEGATIVE. Seed data range: 0.5 to 30.3 C"),
    ("Every reading has its own limits: StorageMinTempC <= StorageMaxTempC and MaxHumidityPct present", S07, "Consistency", QUAR, "READING_LIMITS_INVALID. Limits are 2-8 / 75 or 15-25 / 65 in the seed data"),
    ("Breach flags are recomputed from the limits (temperature outside min-max, humidity above max) and must match the source flags", S07, "Consistency", "Warning (silver.dq_warnings), keep the row and use our value", "BREACH_FLAG_MISMATCH (0 rows). ThresholdBreachFlag also fires on shock, so shock events are not a mismatch"),
    ("AssetType decides the keys: WarehouseZone needs WarehouseID and StorageZoneID and no ShipmentID; Shipment needs ShipmentID and SSCC18 and no zone", S07, "Consistency", QUAR, "ASSET_KEYS_INVALID (holds on 100% of the seed rows)"),
    ("ShipmentID exists in silver.shipment_line and its SSCC18 matches", S07 + " / " + S03, "Referential", QUAR + "; retried automatically once the shipment line is loaded", "SHIPMENT_NOT_FOUND, SSCC_MISMATCH. 867 of 867 shipments resolve. 30 shipments (all ambient) have no logger, which is allowed"),
    ("A reading of a shipment falls between its DispatchDate and ActualDeliveryDate", S07 + " / " + S03, "Consistency", "Warning, keep the row", "READING_OUTSIDE_TRANSIT (0 rows)"),
    ("WarehouseID exists in silver.warehouse. A new StorageZoneID is added to dim_storage_zone, not rejected", S07, "Referential", QUAR, "WAREHOUSE_NOT_FOUND. Zones are open: the logger file already has 10 zones that 04 never mentions"),
    ("Cold-chain shipments (ColdChainRequiredFlag = Y) carry the 2-8 C limits, the others 15-25 C", S07 + " / " + S03, "Consistency", "Warning, keep the row", "COLD_CHAIN_LIMITS_MISMATCH (0 rows; 24 of 24 cold-chain shipments have a logger)"),
    ("EventSequenceNumber goes up by 1 per device", S07, "Consistency", "Warning, keep the row", "SEQUENCE_GAP (0 gaps in the seed data). A gap would mean a lost reading"),
    ("ReadingQuality is Valid or Suspect; LateArrivalFlag = Y exactly when DataLatencySeconds > 300", S07, "Validity", "Suspect rows are kept but not counted as breaches; flag mismatch is a warning", "READING_QUALITY_INVALID, LATE_FLAG_MISMATCH. 1,997 suspect readings (0.7%)"),
    ("Carrier has one TransportMode", S03, "Consistency", "Warning, keep the latest", "CARRIER_MODE_CONFLICT (0)"),
    ("Gold check: fact_iot_reading row count equals silver.iot_reading", "gold.fact_iot_reading", "Completeness", "Airflow task fails and alerts", "'fact_iot_reading missing rows vs Silver' = 0"),
    ("Gold check: SUM(ReadingCount) of the hourly fact equals the number of readings", "gold.fact_thermal_exposure_hourly", "Reconciliation", "Airflow task fails", "'hourly fact vs readings' = 0"),
    ("Gold check: no unknown date, time or device key; unknown zone key (-1) only on shipment loggers and unknown carrier key only on zone loggers", "gold.fact_iot_reading, gold.fact_thermal_exposure_hourly", "Referential", "Airflow task fails", "'sensor facts with unexpected unknown key' = 0"),
    ("Gold check: (ExposureDateKey, TimeOfDayKey, DeviceKey) is unique", "gold.fact_thermal_exposure_hourly", "Uniqueness", "Airflow task fails", "'duplicate device-hours' = 0"),
    ("Gold check: one row per lot of fact_warehouse_inventory; no unknown plant, carrier, zone or medicine key", "gold.fact_lot_trace", "Completeness / Referential", "Airflow task fails", "'lots missing in fact_lot_trace' = 0; 'lot rows with unknown key' = 0"),
    ("Gold check: SUM(SoldPacks) equals the packs sold in fact_sales for the same lots", "gold.fact_lot_trace", "Reconciliation", "Airflow task fails", "'lot sales vs fact_sales' = 0"),
    ("Gold check: every zone used in fact_warehouse_inventory or in a reading has a row in dim_storage_zone; ZoneType agrees with StorageCondition", "gold.dim_storage_zone", "Referential", "Airflow task fails", "'zones without dimension row' = 0"),
    ("Gold check: every CarrierID of fact_manufacturer_delivery has a row in dim_carrier", "gold.dim_carrier", "Referential", "Airflow task fails", "'deliveries without carrier' = 0"),
]
for i, rule in enumerate(RULES, 1):
    tr_row([i, *rule])
r += 1
tr_title("Surrogate keys, unknown members, late data and refresh rules (Phase 3 Gold layer)")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action", "Comments"])
KEYS = [
    ("Integer surrogate keys = current max key + ROW_NUMBER() over the new members; natural keys kept as attributes", "All new dimensions", "Keys", "Generate on insert", "Existing keys never change, so facts stay valid after every refresh"),
    ("Unknown member row with key -1 in every dimension (INSERT OR IGNORE)", "All new dimensions", "Keys", "Insert on every run", "Used on purpose: -1 zone for shipment loggers, -1 carrier for zone loggers. Checks count the -1 rows against AssetType"),
    ("All new dimensions are SCD1 (overwrite from the latest Silver row). SCD2 stays only on dim_medicine", "dim_storage_zone, dim_device, dim_carrier", "SCD1", "Overwrite", "Zone limits and carrier names do not change in the data"),
    ("Fact FK picks the dimension version valid on the event date (MedicineKey on the lot receipt date)", "fact_lot_trace", "SCD2 lookup", "LEFT JOIN + COALESCE(key, -1)", "Same rule as Phase 2"),
    ("Micro-batch: the DAG runs every 5 minutes, lands new readings in ods.iot_reading, validates them into silver.iot_reading and appends fact_iot_reading", "fact_iot_reading", "Load", "INSERT ... WHERE NOT EXISTS on SensorReadingID", "A failed run is retried; the same batch twice adds nothing"),
    ("Late data: readings arrive up to 1 hour late, so the loader rebuilds the (date, hour, device) rows touched by the batch from fact_iot_reading", "fact_thermal_exposure_hourly", "Load", "INSERT OR REPLACE on the composite key", "Open hours change until the late readings are in; figures for older hours are final"),
    ("fact_lot_trace is rebuilt for the lots whose sales, inventory or zone exposure changed since the last run", "fact_lot_trace", "Load", "INSERT OR REPLACE on WarehouseLotID", "Runs after the Phase 1 sales load and the exposure load"),
    ("Hours and days are UTC; no local time zone is modelled", "All time keys", "Time", "-", "The source only has UTC timestamps. A warehouse in another time zone sees its night in a different UTC hour"),
    ("Suspect readings are counted in ReadingCount and alerts but never as valid readings or breaches", "fact_thermal_exposure_hourly", "Quality", "Filter on ReadingQuality", "6 of the 1,100 source breaches are suspect and drop out"),
    ("Power BI reads views only: facts are flat copies of the Gold facts, dimensions are the shared dimensions, columns limited to text, integers, doubles and dates", "gold.powerbi.tci_*", "BI", "Re-created after every Gold load; Parquet export at the end of the DAG", "Same route as Phase 1 and 2"),
    ("Refresh evidence: the generator replays 2025 months one year later for 02, 03, 04 and now 07 (IDs suffixed with the year), and the 07 readings of each shipment keep their dispatch-to-delivery dates", "All Phase 3 facts", "Refresh", "Two runs in different periods", "Shipment loggers of a replayed shipment move with it, so transit rows stay consistent"),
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


put(dt, f"A{r}", "Fully Specify all attributes of all Dimension Tables (Phase 3)", "title"); dt.merge_cells(f"A{r}:G{r}"); r += 1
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
for col, w in zip("ABCDEFGH", [22, 30, 15, 9, 16, 12, 44, 60]):
    ft.column_dimensions[col].width = w

# ------------------------------------------------------------------ 6. Star.Schema
ss = wb["Star.Schema"]
for m in list(ss.merged_cells.ranges):
    ss.unmerge_cells(str(m))
ss.delete_rows(2, ss.max_row)
ss["A1"].value = "Star Schema: Phase 3, Traceability and Cold-Chain Integrity (TCI)"
ss.merge_cells("A1:Q1")
put(ss, "A2", "Three new facts in gold.duckdb, joined to the Phase 1 and 2 dimensions (date, medicine, warehouse, plant, location) and to the Phase 2 delivery fact through the carrier. "
              "Diagram source: docs/diagrams/phase3_tci_star_schema.svg", "row")
ss.merge_cells("A2:J2")
put(ss, "A4", "Star Schema Image", "ss_hdr"); ss.merge_cells("A4:J4")
img = XLImage(str(PNG))
img.width, img.height = 1060, int(1060 * img.height / img.width)
ss.add_image(img, "A5")
put(ss, "S4", "Hand-drawn Star Schema (team)", "ss_hdr"); ss.merge_cells("S4:AB4")
hand = XLImage(str(ROOT / "docs" / "diagrams" / "phase3_tci_star_schema_handdrawn.png"))  # drawn by the team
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
    ("By month, region, warehouse and zone type (cold chain or ambient): how many valid readings were taken, how many were outside their limits, what is the excursion rate % and how many hours were spent out of range?",
     "Q1 = Business.Req requirement 1 (Dashboard 1, KPIs Excursion Rate %, Out-of-Range Hours, Critical Alerts). fact_thermal_exposure_hourly JOIN dim_date (YearMonth) JOIN dim_warehouse (Region) "
     "JOIN dim_storage_zone (ZoneType) JOIN dim_device (only 'Warehouse zone' loggers). Rate = 100 * SUM(BreachReadingCount) / SUM(ValidReadingCount); hours = SUM(OutOfRangeMinutes) / 60."),
    ("For each carrier and quarter: what is the OTIF %, the freight cost per pack, the average transit time and the number of shock events per 1,000 readings on its shipments?",
     "Q2 = requirement 2 (Dashboard 2, KPIs Carrier OTIF %, Freight Cost per Pack). Drill-across: fact_manufacturer_delivery (Phase 2) and fact_thermal_exposure_hourly are summed separately by quarter and carrier "
     "and then joined on dim_carrier, so one fact does not multiply the other."),
    ("For each warehouse and storage class: how many lots are there, how many sit in a zone with a logger (monitoring coverage), how many of those had an excursion while stored, and how many of their packs were received and already sold?",
     "Q3 = requirements 3 and 4 (Dashboard 3, KPIs Monitoring Coverage %, Lots with Excursion, Packs Already Sold). fact_lot_trace JOIN dim_warehouse JOIN junk_trace_status. "
     "The lot rows already carry the batch, shipment, carrier and sales, so the same table answers 'which lots' and 'who bought them'."),
]
r = 6
for i, (q, proof) in enumerate(QUERIES, 1):
    put(ss, f"L{r}", i, "row"); put(ss, f"M{r}", q, "row"); put(ss, f"N{r}", proof, "row")
    for col in "OPQ":
        ss[f"{col}{r}"]._style = copy(S["row"])
    ss.merge_cells(f"N{r}:Q{r}"); ss.row_dimensions[r].height = 125; r += 1
r += 1
put(ss, f"L{r}", "SQL (DuckDB, gold.duckdb): exact text of sql/gold/traceability/queries/*.sql (base = star schema, summary = pre-aggregated table)", "ss_hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
for path in sorted(QUERY_DIR.glob("*.sql")):
    sql = path.read_text().strip()
    put(ss, f"L{r}", path.name, "hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
    put(ss, f"L{r}", sql, "row"); ss.merge_cells(f"L{r}:Q{r}")
    ss[f"L{r}"].font = Font(name="Consolas", size=9)
    ss.row_dimensions[r].height = 13 * (sql.count("\n") + 1) + 4; r += 1
r += 1
put(ss, f"L{r}", "Query optimization (planned)", "ss_hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
OPT = [
    ("Summary tables", "gold.agg_excursion_month (month x warehouse x zone type), agg_carrier_quarter and agg_lot_trace_warehouse, rebuilt with CREATE OR REPLACE TABLE after every Gold load. "
                       "The summary queries return the same rows as the base queries: checked on a prototype built from the seed files (432, 65 and 7 rows)."),
    ("Hourly roll-up", "The hourly fact has 260,833 rows for 293,425 readings, so the saving in rows is small. It is there for the clean device-hour grain, the estimated minutes out of range and the late-data rebuild, "
                       "not for size. Q1 and Q2 read it, never the raw readings."),
    ("Date-ordered inserts and ART keys", "Both sensor facts are appended ORDER BY the date key, so date filters skip row groups through min/max statistics. Composite PRIMARY KEY on (date, hour, device) keeps the late-data rebuild idempotent."),
    ("Power BI", "7 views: 3 facts and 4 shared dimensions, 11 relationships, text/integer/double/date columns only, exported to Parquet at the end of the Gold DAG. fact_iot_reading is not loaded into Power BI."),
]
for k, v in OPT:
    put(ss, f"L{r}", "", "row"); put(ss, f"M{r}", k, "row", bold=True); put(ss, f"N{r}", v, "row")
    for col in "OPQ":
        ss[f"{col}{r}"]._style = copy(S["row"])
    ss.merge_cells(f"N{r}:Q{r}"); ss.row_dimensions[r].height = 75; r += 1
r += 1
put(ss, f"L{r}", "Bus matrix (conformed dimensions x facts)", "ss_hdr"); ss.merge_cells(f"L{r}:Q{r}"); r += 1
for col, v in zip("LMNOPQ", ["", "Dimension", "fact_iot_reading", "fact_thermal_exposure_hourly", "fact_lot_trace", "fact_manufacturer_delivery (Phase 2)"]):
    put(ss, f"{col}{r}", v, "hdr")
r += 1
BUS = [
    ("dim_date", "Exposure role", "Exposure role", "Dispatch, delivery, receipt, sale, expiry roles", "Dispatch, delivery roles"),
    ("dim_time_of_day", "Hour", "Hour", None, None),
    ("dim_device", "Logger", "Logger", None, None),
    ("dim_storage_zone", "-1 in transit", "-1 in transit", "Zone of the lot", None),
    ("dim_warehouse", "Zone's or destination warehouse", "Zone's or destination warehouse", "Warehouse of the lot", "Destination"),
    ("dim_carrier", "-1 in zones", "-1 in zones", "Carrier of the inbound line", "Through CarrierID"),
    ("dim_plant", None, None, "Plant of the batch", "Origin"),
    ("dim_medicine", None, None, "SCD2 on receipt date", "SCD2 on dispatch date"),
    ("junk_reading_status", "Yes", None, None, None),
    ("junk_trace_status", None, None, "Yes", None),
]
for i, (dname, a, b, c, d) in enumerate(BUS, 1):
    put(ss, f"L{r}", i, "row"); put(ss, f"M{r}", dname, "row")
    for col, v in zip("NOPQ", [a, b, c, d]):
        put(ss, f"{col}{r}", v, "row")
    r += 1
ss.column_dimensions["L"].width = 6
ss.column_dimensions["M"].width = 48
for col in "NOPQ":
    ss.column_dimensions[col].width = 34

# ------------------------------------------------------------------ 7. BI.Dynamics
ANSWERS = {
    "C2": ("Same as DWH: Head of Quality Assurance and Regulatory Compliance, Cold-Chain Operations Manager, Regional Warehouse Managers, Logistics and Carrier Manager, Recall Coordinator, "
           "Supply Chain Finance Analyst.\nMain dashboard user: the Cold-Chain Operations Manager, with the Quality lead for recalls."),
    "C6": ("Find out where and when our cold chain breaks, which stock it touched and which carriers cost more without delivering better.\n"
           "Dataset guide Problem 3: products must be traceable from manufacturing through distribution, warehouse storage and final sale, and cold-chain medicines must stay inside their "
           "temperature and humidity limits. Today the sensor stream, the shipments, the lots and the sales are four separate files."),
    "C10": ("Where is the cold chain breaking, which lots did it touch, and are our carriers worth what they cost?\n"
            "Sub-questions: Which warehouses and zones go out of range, and at what time? Which cold-chain lots are not monitored at all? Which lots were stored during an excursion and how many "
            "of their packs are already sold? Which carrier is late, expensive or rough with the goods?"),
    "C14": "Similar dashboards: cold-chain temperature excursion monitor, shipment tracking and carrier scorecard. (Paste 2 or 3 screenshots here.)",
    "C18": ("Common pattern in the examples: a row of KPI cards with change vs last period, a trend of the breach rate, a heatmap of location against time, and a ranked carrier comparison. "
            "We keep that and drop maps and gauges: the data has coordinates, but a map does not answer 'when' or 'which lot'."),
    "C22": ("Prompt given to AI (Claude): our Phase 3 Gold star schema (fact_thermal_exposure_hourly, fact_lot_trace, fact_manufacturer_delivery, dim_date, dim_warehouse, dim_storage_zone, dim_carrier, "
            "junk_trace_status), the question 'Where is the cold chain breaking and which stock did it touch?', and the same guardrails as Phase 2: one 16:9 page, 3 to 4 KPI cards, 3 to 4 filters, "
            "3 to 4 charts that each use a mart dimension, detail one page away, sorted bars, red only for bad, never colour alone, show the data date.\n"
            "Result: the design in this sheet (C29 to C72), built as bi/powerbi/tci_pbip/TCI.pbip."),
    "C25": ("Facts on the page: fact_thermal_exposure_hourly (excursion rate, hours out of range, alerts), fact_manufacturer_delivery (OTIF, freight cost, from Phase 2) and fact_lot_trace "
            "(coverage, lots with excursion, packs sold). fact_iot_reading stays in Gold for drill-down.\n"
            "Dimensions: Date (Year > YearMonth > Date), Warehouse (Region > State > City > Warehouse), Storage Zone (Zone type > Zone, HasLogger) and Carrier (Transport mode > Carrier). "
            "The three facts share these four, so one slicer filters all of them. Lot details (medicine, plant, trace status) are flat columns of the lot view."),
    "C29": ("4 KPI cards: Excursion Rate %, Cold-Chain Lots Monitored %, Packs Sold from Excursion Lots and Carrier OTIF %.\n"
            "Each card is red or green against its target; the line under the value gives the change vs the previous month (excursion rate, OTIF) or the count behind it (coverage, excursion lots)."),
    "C32": ("Targets are our assumptions; the seed values are given to show which cards start red.\n"
            "1. Excursion Rate % = valid warehouse-zone readings outside their limits / all valid readings. Target <= 0.30% (seed data 0.37%: red).\n"
            "2. Cold-Chain Lots Monitored % = cold-chain lots stored in a zone with a logger / all cold-chain lots received in the period. Target 100% (seed data 4 of 24 = 16.7%: red).\n"
            "3. Packs Sold from Excursion Lots = packs already sold from lots stored in a zone during an excursion. Target 0 (seed data 86,095 packs from 133 lots: red).\n"
            "4. Carrier OTIF % = shipment lines on time and in full / all lines. Target >= 96%, same as Phase 2 (seed data 89.0%: red).\n"
            "Freight cost per pack ($0.286, target <= $0.25) is shown in the carrier chart tooltip, not as a card.\n"
            "Refresh: the micro-batch DAG adds readings every 5 minutes; the Gold DAG rebuilds the hourly and lot facts and exports the Power BI views as Parquet files. Refresh in Power BI picks them up."),
    "C38": ("Date: FullDate (range slicer), MonthStartDate (trend axis). Warehouse: Region, Warehouse. Storage Zone: ZoneType, StorageZoneID, HasLogger. Carrier: CarrierName, TransportMode. "
            "Time of day: HourOfDay and DayPart in the hourly view. Lot view: WarehouseLotID, ProductionBatchID, MedicineName, PlantName, ExposureStatus."),
    "C41": ("Found while looking at the data and added to the design: HasLogger on dim_storage_zone and the trace status (only 24 of the 94 zones have a logger, so coverage had to be a KPI); "
            "OutOfRangeMinutes and ReadingIntervalMinutes (a reading has no duration in the source); ShockEventCount (the only alerts in transit are shocks: there is no temperature breach on any shipment, "
            "while the 03 flag says N everywhere); and dim_carrier, because a vehicle does not exist in the data.\n"
            "DAX: 7 measures (Excursion Rate %, Out-of-Range Hours, Cold-Chain Coverage %, Packs Sold from Excursion Lots, Carrier OTIF %, Freight per Pack, Lot Count) plus display measures for the card lines and colours. "
            "Refreshes are run through generate_batch for 07 as well as 02, 03 and 04 (two different months)."),
    "C44": "Operational with light analysis: a daily check of the cold chain and a recall tool, with slicers and cross-filtering to find the zone, carrier or lot behind a miss.",
    "C47": ("Monitor (4 cards vs targets) -> Compare (months, warehouses, zone types, carriers) -> Prioritize (warehouses with most hours out of range or excursion lots, carriers below 96%) -> "
            "Diagnose (click a bar or a line point, the whole page filters) -> Act (Lot detail page: batches to check, sorted by packs sold)."),
    "C50": ("Every day after the Gold refresh, and within minutes for a critical alert. A recall decision about a lot needs to be made on the same day, so the lot table must be one click away."),
    "C53": ("First: the 4 cards (red or green value). Action triggers: (1) excursion rate above 0.30% -> find the warehouse and zone type in the hours chart; (2) cold-chain coverage below 100% -> "
            "install a logger in that zone; (3) packs sold from excursion lots above 0 -> open Lot detail and start the recall check for the top batches; (4) carrier OTIF below 96% -> "
            "talk to that carrier, with freight per pack from the tooltip."),
    "C56": ("Titles say what the chart shows and the target; card labels carry the target (e.g. 'Excursion rate · target <= 0.30%'); the subtitle says the excursion figures count warehouse-zone loggers, "
            "lots are dated by receipt and zone type does not filter carrier deliveries; 'Readings as of' shows the latest day loaded; zones without a logger are named 'Not monitored', never shown as clean; "
            "targets are labelled as assumptions."),
    "C59": "Desktop widescreen (16:9, 1280 x 720) in Power BI Desktop.",
    "C62": ("Page 1 (Overview): 4 KPI cards, excursion rate by month (cold chain vs ambient), hours out of range by warehouse and zone type, lots by warehouse and monitoring status, and OTIF by carrier. "
            "Page 2 (Lot detail, one click away with the Lot detail button, same synced filters): a table of lots stored during an excursion with batch, medicine, plant, warehouse, zone, carrier, "
            "packs received, packs sold, pharmacies, breach readings and transit shocks, sorted by packs sold."),
    "C66": ("1. See the excursion rate, cold-chain monitoring, packs sold from excursion lots and carrier OTIF at a glance, against target.\n"
            "2. See if excursions are getting better or worse, cold chain against ambient.\n"
            "3. Find the warehouse and zone type where the hours out of range are.\n"
            "4. See which warehouses hold excursion or unmonitored lots, and list the batches to check.\n"
            "5. Compare carriers on service, with cost in the tooltip."),
    "C69": ("1 -> 4 KPI cards, red or green, with the change or count line.\n"
            "2 -> Line chart: excursion rate by month, one line per zone type (Date x Storage Zone).\n"
            "3 -> Stacked bar: hours out of range by warehouse, split by zone type (Warehouse x Storage Zone).\n"
            "4 -> Stacked bar: lots by warehouse, split by excursion / clean / not monitored (Warehouse x trace status).\n"
            "5 -> Bar: OTIF by carrier, red below 96%, freight per pack in the tooltip (Carrier).\n"
            "6 -> Table on page 2: lots stored during an excursion, sorted by packs sold."),
    "C72": ("1. Date range: the period; the change lines compare its last month with the one before.\n2. Region and 3. Warehouse: where.\n4. Zone type (Cold chain / Ambient): cold-chain lots carry the regulatory risk.\n"
            "Plus a Reset filters button. The 4 slicers are synced across both pages. Zone type does not filter the carrier chart (deliveries are not linked to zones); this is stated on the page; "
            "the carrier is picked by clicking its bar."),
    "C75": "(Paste the hand-drawn dashboard here.) Layout: title and data date, slicer bar with Lot detail and Reset buttons, 4 KPI cards, 2 x 2 charts (trend and hours on top, lots and carriers below); page 2 is the lot table.",
    "C78": ("'Where' is answered by the two warehouse charts and the Region / Warehouse slicers; 'when' by the monthly line; 'which lots' by the lot status chart and the Lot detail table; "
            "'is it getting better' by the arrows on the cards and the line; 'which carrier' by the OTIF bar chart. To be checked on the built dashboard after the two refreshes."),
    "C81": "Top to bottom: title and data date -> filters -> 4 KPI cards -> trend and hours (when and where) -> lots and carriers (what and who) -> Lot detail page (act). Most important first, detail last.",
    "C84": ("Neutral page with colour only where it means something, and the same meaning on every visual: red (#B42318) = bad or target missed, green (#067647) = target met, "
            "blue = cold chain, slate = ambient, light grey = not monitored. Card values are never colour alone: they carry the target and a change or count line. "
            "No pies, 3D or gauges; bar axes start at zero; titles state the chart and the target. Targets are labelled as assumptions."),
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
        bw, bh = (560, 70) if top else (310, 84)
        d.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], 12,
                            fill="#1D2939" if top else "#F2F4F7", outline="#5B7083", width=2)
        d.multiline_text((cx, cy), text, font=bold if top else font, fill="white" if top else "#1D2939", anchor="mm", align="center")
        return cx, cy, bh

    def link(a, b):
        d.line([a[0], a[1] + a[2] / 2, b[0], b[1] - b[2] / 2], fill="#5B7083", width=2)

    root = box(750, 50, "Is the cold chain holding, and can we trace\nwhat it touched?", top=True)
    a = box(260, 190, "Conditions\n(fact_thermal_exposure_hourly)")
    b = box(750, 190, "Traceability\n(fact_lot_trace)")
    c = box(1240, 190, "Carriers\n(fact_manufacturer_delivery)")
    for x in (a, b, c):
        link(root, x)
    leaves = [
        (a, 140, 340, "Excursion rate %\n(target <= 0.30%)"), (a, 380, 340, "Critical alerts\n(red if rising)"),
        (b, 750, 340, "Cold-chain monitoring\ncoverage % (target 100%)"),
        (c, 1110, 340, "Carrier OTIF %\n(target >= 96%)"), (c, 1360, 340, "Freight cost per pack\n(target <= $0.25)"),
    ]
    for parent, x, y, text in leaves:
        link(parent, box(x, y, text))
    bottom = [
        (140, 480, "Breach readings /\nvalid readings"), (380, 480, "Readings with\nseverity Critical"),
        (750, 480, "Lots in a zone with a\nlogger / all lots"),
        (1110, 480, "OTIF lines /\nall lines"), (1360, 480, "Freight cost /\nshipped packs"),
    ]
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
ws["B1"].value = "BI Dynamics & Interactive Dashboard Design: Phase 3, Traceability and Cold-Chain Integrity (TCI)"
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
