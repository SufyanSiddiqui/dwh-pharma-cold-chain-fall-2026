"""Build SDI.Excel.xlsx (the submission workbook, repo root) from the instructor template DAWH.DWH.Template.Updated.xlsx.

The workbook describes what is ACTUALLY implemented in Gold (sql/gold/**, src/pharma_dwh/**, airflow/dags/**).
Single source of truth: the DIMS / FACTS definitions below generate OLTP.XRay, Transform.OLTP,
Dim.Tables and Fact.Table, so names and types can never disagree between sheets.
The six query files are read from sql/gold/sdi/queries so the workbook always shows the exact SQL.
Usage (from anywhere): python3 scripts/design/build_phase1_sdi_xlsx.py
"""
from copy import copy
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, PatternFill, Font
from openpyxl.drawing.image import Image as XLImage

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "DAWH.DWH.Template.Updated.xlsx"
OUT = ROOT / "SDI.Excel.xlsx"
PNG = ROOT / "docs" / "diagrams" / "phase1_sdi_star_schema.png"
QUERY_DIR = ROOT / "sql" / "gold" / "sdi" / "queries"
wb = openpyxl.load_workbook(SRC)

# ------------------------------------------------------------------ styles (taken from the workbook itself)
def st(sheet, coord):
    return copy(wb[sheet][coord]._style)

S = {
    "title": st("Dim.Tables", "A1"),
    "dimtitle": st("Dim.Tables", "A2"),
    "label": st("Dim.Tables", "A3"),
    "hdr": st("Dim.Tables", "A5"),
    "row": st("Dim.Tables", "A6"),
    "tr_hdr": st("Transform.OLTP", "B2"),
    "tr_row": st("Transform.OLTP", "B3"),
    "ox_row": st("OLTP.XRay", "A6"),
    "ox_hl": st("OLTP.XRay", "A5"),
    "ft_label": st("Fact.Table", "A3"),
    "ft_val": st("Fact.Table", "B3"),
    "ft_hdr": st("Fact.Table", "B8"),
    "ft_row": st("Fact.Table", "B9"),
    "ss_hdr": st("Star.Schema", "L5"),
}
WRAP = Alignment(wrap_text=True, vertical="top")

def put(ws, coord, value, style, wrap=True, bold=None):
    c = ws[coord]
    c.value = value
    c._style = copy(S[style])
    if wrap:
        c.alignment = WRAP
    if bold is not None:
        f = copy(c.font); f = Font(name=f.name, size=f.size, bold=bold, color=f.color); c.font = f
    return c

def reset_sheet(ws):
    for m in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(m))
    if ws.max_row:
        ws.delete_rows(1, ws.max_row + 5)

# ------------------------------------------------------------------ model definition
# attribute tuple: (name, type, scd, hierarchy, comment, source, transform)
# Names and types follow sql/gold/sdi/ddl/01_create_gold_sdi.sql (gold.duckdb, main schema, referenced as gold.<table>).
M01, S05, H06, SYS = "01_master_data", "05_pharmacy_sales_data", "06_hospital_demand_data", "System generated"

DIMS = [
    dict(name="dim_date", kind="Conformed, role-playing (see Other Dimension Types)",
         pk="DateKey (INTEGER, YYYYMMDD; -1 = Unknown member)", nk="FullDate (DATE)", source=SYS,
         note="Implemented as gold.dim_date: 2,557 generated days 2023-01-01 to 2029-12-31 + unknown member -1 (2,558 rows). Calendar is generated, not derived from the sales minimum (2023-01-30), so Jan-2023 demand rows and batch expiry dates up to 2029 resolve. Static, SCD0. Loaded with INSERT OR IGNORE, so reruns add nothing.",
         attrs=[
            ("DateKey", "INTEGER", "SCD0", "", "PK. YYYYMMDD; -1 = Unknown", SYS, "CAST(strftime(d,'%Y%m%d') AS INTEGER)"),
            ("FullDate", "DATE", "SCD0", "Level 4: Date", "NK", SYS, "Generated daily sequence range(2023-01-01, 2030-01-01, 1 day)"),
            ("DayOfMonth", "SMALLINT", "SCD0", "", "1-31", SYS, "day(d)"),
            ("DayName", "VARCHAR", "SCD0", "", "Monday ... Sunday", SYS, "dayname(d)"),
            ("DayOfWeekNum", "SMALLINT", "SCD0", "", "ISO 1 = Monday", SYS, "isodow(d)"),
            ("IsWeekend", "BOOLEAN", "SCD0", "", "Sat/Sun", SYS, "isodow(d) IN (6,7)"),
            ("WeekOfYear", "SMALLINT", "SCD0", "", "ISO week", SYS, "weekofyear(d)"),
            ("MonthNum", "SMALLINT", "SCD0", "", "1-12", SYS, "month(d)"),
            ("MonthName", "VARCHAR", "SCD0", "", "January ...", SYS, "monthname(d)"),
            ("YearMonth", "VARCHAR", "SCD0", "Level 3: Month", "e.g. 2024-03. Conformed month grain for drill-across; grain of both summary tables", SYS, "strftime(d,'%Y-%m')"),
            ("MonthStartDate", "DATE", "SCD0", "", "fact_hospital_demand joins on the month-start row", SYS, "CAST(date_trunc('month', d) AS DATE)"),
            ("QuarterNum", "SMALLINT", "SCD0", "", "1-4", SYS, "quarter(d)"),
            ("QuarterName", "VARCHAR", "SCD0", "Level 2: Quarter", "Q1 ... Q4", SYS, "'Q' || quarter(d)"),
            ("YearQuarter", "VARCHAR", "SCD0", "", "e.g. 2024-Q1; used by Q2", SYS, "year(d) || '-Q' || quarter(d)"),
            ("Year", "SMALLINT", "SCD0", "Level 1: Year", "", SYS, "year(d)"),
         ]),
    dict(name="dim_medicine", kind="Conformed, SCD2 (prices & status)",
         pk="MedicineKey (INTEGER surrogate, one per version; -1 = Unknown member). UNIQUE (MedicineID, EffectiveFromDate)", nk="MedicineID (VARCHAR)", source=M01,
         note="SCD2 implemented in sql/gold/sdi/load/01_load_dimensions.sql. silver.medicine keeps every version; a Gold version is created only when the md5 of (UnitManufacturingCostUSD, WholesalePriceUSD, RecommendedRetailPriceUSD, ProductStatus) differs from the previous version (LAG per MedicineID). Surrogate key = current max key + ROW_NUMBER, so existing keys never change. SCD1 columns are overwritten on all versions with the latest Silver values. Older versions are closed with EffectiveToDate = next EffectiveFromDate - 1 day. "
              "Real source: 63 medicines, 1 version each. The two generated periods add wholesale / retail price changes: 63 -> 68 (2026-01) -> 73 (2026-02) real versions (+ unknown member = 74 rows). Hierarchy: each GenericName has 1 TherapeuticClass (49) and 1 DiseaseCategory (7).",
         attrs=[
            ("MedicineKey", "INTEGER", "SCD0", "", "Surrogate key (per version)", SYS, "max(MedicineKey) + ROW_NUMBER() over (MedicineID, EffectiveFromDate); -1 = unknown"),
            ("MedicineID", "VARCHAR", "SCD0", "", "Natural key", M01, "Trimmed in Silver"),
            ("GTIN14", "VARCHAR", "SCD1", "", "Keep leading zeros (e.g. 09506000000015); never cast to integer", M01, "Copied from Silver"),
            ("GenericName", "VARCHAR", "SCD1", "Level 3: Medicine", "", M01, "Copied from Silver"),
            ("FictionalBrandName", "VARCHAR", "SCD1", "", "", M01, "Copied from Silver"),
            ("TherapeuticClass", "VARCHAR", "SCD1", "Level 2: TherapeuticClass", "49 classes", M01, "Copied from Silver"),
            ("DiseaseCategory", "VARCHAR", "SCD1", "Level 1: DiseaseCategory", "7 categories x 9 medicines", M01, "Copied from Silver"),
            ("ICD10Category", "VARCHAR", "SCD1", "", "1:1 with DiseaseCategory", M01, "Copied from Silver"),
            ("ATCCode", "VARCHAR", "SCD1", "", "WHO ATC classification", M01, "Copied from Silver"),
            ("DosageForm", "VARCHAR", "SCD1", "", "", M01, "Copied from Silver"),
            ("Strength", "VARCHAR", "SCD1", "", "Text, e.g. '500 mg'", M01, "Copied from Silver"),
            ("RouteOfAdministration", "VARCHAR", "SCD1", "", "", M01, "Copied from Silver"),
            ("PackSize", "SMALLINT", "SCD1", "", "Units per pack", M01, "TRY_CAST AS SMALLINT in Silver"),
            ("PrescriptionClass", "VARCHAR", "SCD1", "", "Prescription / OTC", M01, "Copied from Silver"),
            ("ControlledMedicineFlag", "BOOLEAN", "SCD1", "", "", M01, "Y/N -> TRUE/FALSE in Silver (other value = quarantine)"),
            ("ColdChainFlag", "BOOLEAN", "SCD1", "", "3 of 63 = Y. Shown in Q3 (fast/slow movers)", M01, "Y/N -> TRUE/FALSE in Silver"),
            ("UnitManufacturingCostUSD", "DECIMAL(12,2)", "SCD2", "", "List cost: an attribute, not a fact", M01, "TRY_CAST AS DECIMAL(12,2) in Silver; tracked by hash"),
            ("WholesalePriceUSD", "DECIMAL(12,2)", "SCD2", "", "Values unfulfilled demand (Q1)", M01, "TRY_CAST AS DECIMAL(12,2); tracked by hash"),
            ("RecommendedRetailPriceUSD", "DECIMAL(12,2)", "SCD2", "", "= fact_sales.UnitRetailPriceUSD on 100% of supplied sales", M01, "TRY_CAST AS DECIMAL(12,2); tracked by hash"),
            ("ProductStatus", "VARCHAR", "SCD2", "", "All 'Active' in the supplied data", M01, "Tracked by hash"),
            ("EffectiveFromDate", "DATE", "SCD2 housekeeping", "", "First version = source EffectiveFromDate (2023-01-01); later versions = date of the change", M01, "TRY_CAST AS DATE in Silver"),
            ("EffectiveToDate", "DATE", "SCD2 housekeeping", "", "9999-12-31 for the current version", SYS, "LEAD(EffectiveFromDate) - 1 day, else 9999-12-31"),
            ("IsCurrent", "BOOLEAN", "SCD2 housekeeping", "", "Exactly one TRUE per MedicineID (Gold check)", SYS, "TRUE when there is no later version"),
         ]),
    dict(name="dim_pharmacy", kind="Conformed, SCD1",
         pk="PharmacyKey (INTEGER surrogate; -1 = Unknown member). PharmacyID is UNIQUE", nk="PharmacyID (VARCHAR)", source=S05,
         note="60 pharmacies + unknown member (61 rows). New pharmacies get max key + ROW_NUMBER; descriptive columns are overwritten (SCD1) from silver.pharmacy on every run. CustomerSegment / PaymentMethod are NOT here: they vary per sale (every pharmacy has all 5 segments) and live in junk_sales_profile.",
         attrs=[
            ("PharmacyKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "max(PharmacyKey) + ROW_NUMBER() over PharmacyID"),
            ("PharmacyID", "VARCHAR", "SCD0", "", "Natural key (UNIQUE); hospital pharmacies PHR001-PHR012 = 06.HospitalPharmacyID", S05, "Trimmed in Silver"),
            ("PharmacyGLN", "VARCHAR", "SCD1", "", "Leading zeros kept", S05, "Overwrite from silver.pharmacy"),
            ("PharmacyName", "VARCHAR", "SCD1", "Level 5: Pharmacy (under dim_location)", "", S05, "Overwrite from silver.pharmacy"),
            ("PharmacyType", "VARCHAR", "SCD1", "", "Chain / Independent / Hospital Pharmacy. Facility type, NOT the sales channel", S05, "Overwrite from silver.pharmacy"),
            ("LocationKey", "INTEGER", "SCD1", "", "FK to dim_location (outrigger)", S05, "Lookup on (City, State, CountryCode); no match -> -1"),
         ]),
    dict(name="dim_hospital", kind="Conformed, SCD2 (capacity & occupancy)",
         pk="HospitalKey (INTEGER surrogate, per version; -1 = Not a hospital). UNIQUE (HospitalID, EffectiveFromDate)", nk="HospitalID (VARCHAR)", source=H06,
         note="SCD2 implemented. The source gives one observation per hospital per month (silver.hospital_observation, key HospitalID + ObservedMonth). A new Gold version starts in the first month where the md5 of (LicensedBeds, ICUBeds, AverageOccupancyRatePct) differs from the month before; EffectiveFromDate = that ObservedMonth. In the supplied and generated data these attributes have not changed yet, so there are 12 versions for 12 hospitals (+ unknown member = 13 rows); a change in a future month adds a version automatically. "
              "Member -1 'Not a hospital' (HospitalID NOT_A_HOSPITAL, valid 1900-01-01 to 9999-12-31) is used by sales of retail / e-commerce pharmacies.",
         attrs=[
            ("HospitalKey", "INTEGER", "SCD0", "", "Surrogate key (per version)", SYS, "max(HospitalKey) + ROW_NUMBER() over (HospitalID, ObservedMonth)"),
            ("HospitalID", "VARCHAR", "SCD0", "", "Natural key", H06, "Trimmed in Silver"),
            ("HospitalPharmacyID", "VARCHAR", "SCD1", "", "Its pharmacy = dim_pharmacy.PharmacyID (12/12 match)", H06, "Overwrite from latest observation"),
            ("HospitalGLN", "VARCHAR", "SCD1", "", "Leading zeros kept", H06, "Overwrite from latest observation"),
            ("HospitalName", "VARCHAR", "SCD1", "Level 5: Hospital (under dim_location)", "", H06, "Overwrite from latest observation"),
            ("HospitalType", "VARCHAR", "SCD1", "", "", H06, "Overwrite from latest observation"),
            ("TraumaLevel", "VARCHAR", "SCD1", "", "NULL for 6 of 12 hospitals in the source", H06, "NULL -> 'Not designated' in Silver"),
            ("LicensedBeds", "INTEGER", "SCD2", "", "Capacity can change; tracked by hash", H06, "TRY_CAST AS INTEGER in Silver"),
            ("ICUBeds", "INTEGER", "SCD2", "", "Capacity can change; tracked by hash", H06, "TRY_CAST AS INTEGER in Silver"),
            ("AverageOccupancyRatePct", "DECIMAL(5,2)", "SCD2", "", "Best SCD2 candidate (changes with demand); tracked by hash", H06, "TRY_CAST AS DECIMAL(5,2) in Silver"),
            ("CatchmentPopulation", "INTEGER", "SCD1", "", "", H06, "Overwrite from latest observation"),
            ("LocationKey", "INTEGER", "SCD1", "", "FK to dim_location (outrigger)", H06, "Lookup on (City, State, CountryCode); no match -> -1"),
            ("EffectiveFromDate", "DATE", "SCD2 housekeeping", "", "First version = first observed month (2023-01-01)", SYS, "ObservedMonth of the first month of the version"),
            ("EffectiveToDate", "DATE", "SCD2 housekeeping", "", "9999-12-31 for current", SYS, "LEAD(EffectiveFromDate) - 1 day, else 9999-12-31"),
            ("IsCurrent", "BOOLEAN", "SCD2 housekeeping", "", "Exactly one TRUE per HospitalID (Gold check)", SYS, "TRUE when there is no later version"),
         ]),
    dict(name="dim_location", kind="Outrigger (shared by dim_pharmacy and dim_hospital)",
         pk="LocationKey (INTEGER surrogate; -1 = Unknown member)", nk="City + State + CountryCode", source=f"{S05} + {H06}",
         note="18 locations + unknown member (19 rows): all 12 hospital cities are a subset of the 18 pharmacy cities. Built in Silver (silver.location) from the distinct union of pharmacy and hospital city/state; Gold adds unseen locations (max key + ROW_NUMBER) and updates Region if it changed. 8 of 12 hospital pharmacies sit in a different city than their hospital, so the two LocationKeys can differ.",
         attrs=[
            ("LocationKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "max(LocationKey) + ROW_NUMBER() over (CountryCode, State, City)"),
            ("City", "VARCHAR", "SCD1", "Level 4: City", "From 05.PharmacyCity and 06.City", f"{S05}.PharmacyCity / {H06}.City", "Trimmed; deduplicated across both files in Silver"),
            ("State", "VARCHAR", "SCD1", "Level 3: State", "From 05.PharmacyState and 06.State", f"{S05}.PharmacyState / {H06}.State", "Trimmed; upper-case in Silver"),
            ("CountryCode", "VARCHAR", "SCD1", "Level 1: Country", "Only 'US' today (default 'US')", f"{S05} / {H06}", "COALESCE(country_code, 'US')"),
            ("Region", "VARCHAR", "SCD1", "Level 2: Region", "US Census region (Northeast / Midwest / South / West; else 'Unknown')", SYS, "CASE on State in Silver; Gold updates the column when it differs"),
         ]),
]

OTHER_DIMS = [
    dict(name="junk_sales_profile", type="Junk", pk="SalesProfileKey (INTEGER; -1 = Unknown member). SalesProfileHash is UNIQUE",
         nk="SalesProfileHash = md5 of all attributes below",
         note="Low-cardinality per-transaction flags/codes that would otherwise bloat fact_sales or be wrongly put in dim_pharmacy. Silver computes the hash per distinct combination and Gold appends unseen hashes (existing keys never change). 4,198 distinct combinations after the two refreshes (+ unknown member = 4,199 rows); fact_sales looks the key up by hash.",
         attrs=[
            ("SalesProfileKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "max(SalesProfileKey) + ROW_NUMBER() over SalesProfileHash"),
            ("SalesProfileHash", "VARCHAR", "SCD0", "", "UNIQUE natural key of the junk row", S05, "md5(concat_ws(chr(31), all 10 attributes)) in Silver"),
            ("ChannelGroup", "VARCHAR", "SCD0", "", "DERIVED: Retail 319,659 | Hospital 114,519 | E-commerce 89,822 (of 524,000 sales)", S05, "IF SalesChannel='Ecommerce' -> 'E-commerce'; ELIF PharmacyType='Hospital Pharmacy' -> 'Hospital'; ELSE 'Retail' (Silver)"),
            ("SalesChannel", "VARCHAR", "SCD0", "", "Source has only 2 values: Physical Pharmacy / Ecommerce", S05, "NULL -> 'Unknown' in hash"),
            ("PharmacyType", "VARCHAR", "SCD0", "", "Chain / Independent / Hospital Pharmacy (input of ChannelGroup)", S05, "NULL -> 'Unknown' in hash"),
            ("CustomerSegment", "VARCHAR", "SCD0", "", "5 values; varies per sale", S05, "NULL -> 'Unknown' in hash"),
            ("PayerType", "VARCHAR", "SCD0", "", "4 values", S05, "NULL -> 'Unknown' in hash"),
            ("PaymentMethod", "VARCHAR", "SCD0", "", "4 values", S05, "NULL -> 'Unknown' in hash"),
            ("PromotionCode", "VARCHAR", "SCD0", "", "~84% of supplied sales have no promotion", S05, "NULL -> 'NONE'"),
            ("PrescriptionRequiredFlag", "BOOLEAN", "SCD0", "", "", S05, "Y/N -> TRUE/FALSE in Silver"),
            ("ReturnFlag", "BOOLEAN", "SCD0", "", "1.19% returns in the supplied data", S05, "Y/N -> TRUE/FALSE in Silver"),
            ("SaleStatus", "VARCHAR", "SCD0", "", "Completed / Partially returned", S05, "NULL -> 'Unknown' in hash"),
            ("EcommerceDeliveryStatus", "VARCHAR", "SCD0", "", "Delivered / Returned to sender / Not applicable", S05, "NULL -> 'Unknown' in hash"),
         ]),
    dict(name="junk_demand_status", type="Junk", pk="DemandStatusKey (INTEGER; -1 = Unknown member). DemandStatusHash is UNIQUE",
         nk="DemandStatusHash (MedicationRequestStatus + FormularyStatus)",
         note="Status codes of the monthly hospital record: 6 combinations + unknown member (7 rows).",
         attrs=[
            ("DemandStatusKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "max(DemandStatusKey) + ROW_NUMBER() over DemandStatusHash"),
            ("DemandStatusHash", "VARCHAR", "SCD0", "", "UNIQUE natural key", H06, "Computed in Silver"),
            ("MedicationRequestStatus", "VARCHAR", "SCD0", "", "Completed / Partially fulfilled", H06, "Trimmed in Silver"),
            ("FormularyStatus", "VARCHAR", "SCD0", "", "Formulary / Restricted / Non-formulary exception (fixed per hospital x medicine)", H06, "Trimmed in Silver"),
         ]),
    dict(name="dim_date roles", type="Role-Playing", pk="DateKey", nk="FullDate",
         note="One physical dim_date, four roles implemented as DuckDB views (CREATE OR REPLACE VIEW in the Gold DDL). Each view renames DateKey to <Role>Key and FullDate to <Role>FullDate (dim_demand_month: DemandMonthKey, DemandMonthDate); all other attributes (YearMonth, YearQuarter, ...) keep their names. Facts store only the key; the view is joined in queries (Q1 uses dim_demand_month, Q2 and Q3 use dim_sales_date).",
         attrs=[
            ("dim_sales_date", "view", "SCD0", "", "fact_sales.SalesDateKey <- SalesDate (2023-01-30 ... 2026-02-28 in the test warehouse)", S05, "SELECT DateKey AS SalesDateKey, FullDate AS SalesFullDate, * EXCLUDE (DateKey, FullDate) FROM gold.dim_date"),
            ("dim_delivery_date", "view", "SCD0", "", "fact_sales.DeliveryDateKey <- PharmacyDeliveryDate", S05, "View over dim_date (DeliveryDateKey, DeliveryFullDate)"),
            ("dim_expiry_date", "view", "SCD0", "", "fact_sales.ExpiryDateKey <- BatchExpiryDate", S05, "View over dim_date (ExpiryDateKey, ExpiryFullDate)"),
            ("dim_demand_month", "view", "SCD0", "", "fact_hospital_demand.DemandMonthKey <- DemandMonth (month-start row)", H06, "View over dim_date (DemandMonthKey, DemandMonthDate)"),
         ]),
    dict(name="dim_location (outrigger)", type="Outrigger", pk="LocationKey", nk="City + State + CountryCode",
         note="Secondary dimension referenced by dim_pharmacy and dim_hospital (not by the facts). Kept as an outrigger so both share one conformed geography. Q1 reaches Region through fact -> dim_hospital -> dim_location.",
         attrs=[]),
    dict(name="Bridge tables", type="Bridge Table (none needed)", pk="-", nk="-",
         note="No many-to-many relationship exists in Phase 1 (each sale has one medicine, one pharmacy, at most one hospital). Revisit in Phase 3 (a shipment carries several batches).",
         attrs=[]),
]

# fact column tuple: (name, type, fk, measure_type, degenerate, source, comment, transform)
FACTS = [
    dict(name="fact_sales", grain="One row per sales transaction (one medicine, one pharmacy, one timestamp), identified by SalesTransactionID",
         type="Transactional. (An accumulating snapshot of order -> delivery -> sale is not needed in Phase 1: order/delivery are carried as degenerate IDs and the delivery-date role.)",
         pk="PRIMARY KEY (SalesTransactionID) (degenerate; unique across all 524,000 rows). The FK combination is NOT unique: (PharmacyID, MedicineID, SalesDate) has duplicates in the supplied data.",
         part="DuckDB has no declarative partitions. Rows are appended ORDER BY SalesDateKey (02_load_facts.sql) so every row group covers a narrow date range and DuckDB min/max zone maps skip row groups on date filters. Loads are incremental appends (WHERE NOT EXISTS on SalesTransactionID), never full reloads. Summary table gold.agg_sales_month (YearMonth x MedicineID x ChannelGroup, 6,157 rows) serves Q2 and Q3 (sheet Summary.Tables). Not implemented: Hive-partitioned Parquet export.",
         idx="No clustered index (DuckDB is columnar). PRIMARY KEY on SalesTransactionID is an ART index that enforces uniqueness for idempotent incremental loads. No secondary indexes; no declared FK constraints (key integrity is checked by the Gold validation rules). Row counts: 500,000 (real) -> 512,000 (+2026-01) -> 524,000 (+2026-02).",
         cols=[
            ("SalesTransactionID", "VARCHAR", "N", "Non", "Y", f"{S05}.SalesTransactionID", "PK / lineage", "Trimmed in Silver; NOT NULL; duplicates quarantined"),
            ("SalesDateKey", "INTEGER", "Y", "Non", "N", f"{S05}.SalesDate", "Role: dim_sales_date", "JOIN dim_date ON FullDate = SalesDate; no match -> -1"),
            ("DeliveryDateKey", "INTEGER", "Y", "Non", "N", f"{S05}.PharmacyDeliveryDate", "Role: dim_delivery_date", "JOIN dim_date ON FullDate = PharmacyDeliveryDate; NULL/no match -> -1"),
            ("ExpiryDateKey", "INTEGER", "Y", "Non", "N", f"{S05}.BatchExpiryDate", "Role: dim_expiry_date", "JOIN dim_date ON FullDate = BatchExpiryDate; NULL/no match -> -1"),
            ("MedicineKey", "INTEGER", "Y", "Non", "N", f"{S05}.MedicineID", "SCD2 version valid on SalesDate", "JOIN dim_medicine ON MedicineID AND SalesDate BETWEEN EffectiveFromDate AND EffectiveToDate; no match -> -1"),
            ("PharmacyKey", "INTEGER", "Y", "Non", "N", f"{S05}.PharmacyID", "", "JOIN dim_pharmacy ON PharmacyID; no match -> -1"),
            ("HospitalKey", "INTEGER", "Y", "Non", "N", f"{S05}.HospitalID", "NULL HospitalID (retail / e-commerce, ~78% of sales) -> -1 'Not a hospital'", "JOIN dim_hospital ON HospitalID AND SalesDate BETWEEN EffectiveFromDate AND EffectiveToDate; no match -> -1"),
            ("SalesProfileKey", "INTEGER", "Y", "Non", "N", f"{S05}.(SalesChannel, PharmacyType, CustomerSegment, ...)", "junk_sales_profile", "JOIN junk_sales_profile ON SalesProfileHash (md5 from Silver); no match -> -1"),
            ("PharmacyOrderID", "VARCHAR", "N", "Non", "Y", f"{S05}.PharmacyOrderID", "Order number", "Copied from Silver"),
            ("PharmacyDeliveryID", "VARCHAR", "N", "Non", "Y", f"{S05}.PharmacyDeliveryID", "Replenishment delivery (traceability)", "Copied from Silver"),
            ("WarehouseLotID", "VARCHAR", "N", "Non", "Y", f"{S05}.WarehouseLotID", "Kept for Phase 3 traceability / constellation", "Copied from Silver"),
            ("ProductionBatchID", "VARCHAR", "N", "Non", "Y", f"{S05}.ProductionBatchID", "Kept for Phase 3 traceability / constellation", "Copied from Silver"),
            ("QuantitySoldPacks", "INTEGER", "N", "Fully Additive", "N", f"{S05}.QuantitySoldPacks", "Packs sold", "TRY_CAST in Silver; must be > 0 (else quarantined)"),
            ("GrossSalesAmountUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.GrossSalesAmountUSD", "= UnitRetailPrice x Qty (100% of supplied rows)", "TRY_CAST AS DECIMAL(12,2) in Silver"),
            ("DiscountAmountUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.DiscountAmountUSD", "~1.1% of gross", "TRY_CAST AS DECIMAL(12,2) in Silver"),
            ("NetSalesAmountUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.NetSalesAmountUSD", "REVENUE = Gross - Discount (warning SALES_AMOUNT_RECONCILIATION if off by > 0.01)", "TRY_CAST AS DECIMAL(12,2) in Silver"),
            ("SalesTaxUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.SalesTaxUSD", "~6% of net; excluded from revenue", "TRY_CAST AS DECIMAL(12,2) in Silver"),
            ("CostOfGoodsSoldUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.CostOfGoodsSoldUSD", "", "TRY_CAST AS DECIMAL(12,2) in Silver"),
            ("GrossMarginUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.GrossMarginUSD", "= Net - COGS (NOT Gross - COGS)", "TRY_CAST AS DECIMAL(12,2) in Silver"),
            ("ReturnedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{S05}.ReturnedQuantityPacks", "Returns are NOT netted out of NetSales in the source", "TRY_CAST in Silver; 0 when ReturnFlag = N; negative = quarantine"),
            ("UnitRetailPriceUSD", "DECIMAL(10,2)", "N", "Non-Additive", "N", f"{S05}.UnitRetailPriceUSD", "Price snapshot at sale; never SUM", "TRY_CAST in Silver; must be > 0 (else quarantined)"),
            ("DaysToExpiryAtSale", "INTEGER", "N", "Non-Additive", "N", f"{S05}.DaysToExpiryAtSale", "Use AVG/MIN", "TRY_CAST in Silver"),
            ("_loaded_at", "TIMESTAMPTZ", "N", "Non", "N", SYS, "Audit column: when Gold loaded the row", "current_timestamp at insert"),
         ],
         derived=[
            ("Gross Margin %", "SUM(GrossMarginUSD) / SUM(NetSalesAmountUSD)", "Q2 (implemented)"),
            ("Channel Revenue Share", "SUM(NetSalesAmountUSD) per ChannelGroup / total per quarter", "Q2 (implemented)"),
            ("Sales Velocity", "SUM(QuantitySoldPacks) / days in the latest 3 months", "Q3 (implemented)"),
            ("Discount Rate", "SUM(DiscountAmountUSD) / SUM(GrossSalesAmountUSD)", "Future query (columns exist in agg_sales_month)"),
            ("Return Rate", "SUM(ReturnedQuantityPacks) / SUM(QuantitySoldPacks)", "Future query (columns exist in agg_sales_month)"),
            ("Sales Growth MoM / YoY", "SUM(NetSales) by YearMonth vs LAG(1) / LAG(12)", "Future query; computable from agg_sales_month"),
         ]),
    dict(name="fact_hospital_demand", grain="One row per hospital x medicine x month (dense: 12 x 63 x months; 756 rows per month; 36 supplied months = 27,216 rows, no duplicates)",
         type="Periodic Snapshot (monthly). No factless fact needed: every hospital x medicine x month row exists, so 'no demand' is an explicit 0, not a missing row.",
         pk="PRIMARY KEY (DemandMonthKey, HospitalKey, MedicineKey). HospitalDemandRecordID is UNIQUE (degenerate lineage key).",
         part="Appended ORDER BY DemandMonthKey (zone-map pruning on month). Incremental (WHERE NOT EXISTS on HospitalDemandRecordID). Summary table gold.agg_demand_month (YearMonth x HospitalID x DiseaseCategory, 3,192 rows) serves Q1 (sheet Summary.Tables). Row counts: 27,216 (real) -> 27,972 (+2026-01) -> 28,728 (+2026-02).",
         idx="PRIMARY KEY on (DemandMonthKey, HospitalKey, MedicineKey) is an ART index that keeps one row per hospital-medicine-month; UNIQUE on HospitalDemandRecordID for idempotent loads. No clustered index in DuckDB; no declared FK constraints.",
         cols=[
            ("HospitalDemandRecordID", "VARCHAR", "N", "Non", "Y", f"{H06}.HospitalDemandRecordID", "Lineage; UNIQUE", "Copied from Silver"),
            ("DemandMonthKey", "INTEGER", "Y", "Non", "N", f"{H06}.DemandMonth", "Role: dim_demand_month (month-start row)", "JOIN dim_date ON FullDate = DemandMonth (already the 1st of the month; else quarantined)"),
            ("HospitalKey", "INTEGER", "Y", "Non", "N", f"{H06}.HospitalID", "SCD2 version valid in the month", "JOIN dim_hospital ON HospitalID AND DemandMonth BETWEEN EffectiveFromDate AND EffectiveToDate; no match -> -1"),
            ("MedicineKey", "INTEGER", "Y", "Non", "N", f"{H06}.MedicineID", "SCD2 version valid in the month", "JOIN dim_medicine ON MedicineID AND DemandMonth BETWEEN EffectiveFromDate AND EffectiveToDate; no match -> -1"),
            ("PharmacyKey", "INTEGER", "Y", "Non", "N", f"{H06}.HospitalPharmacyID", "Hospital pharmacy: conformed with fact_sales", "JOIN dim_pharmacy ON PharmacyID = HospitalPharmacyID; no match -> -1"),
            ("DemandStatusKey", "INTEGER", "Y", "Non", "N", f"{H06}.(MedicationRequestStatus, FormularyStatus)", "junk_demand_status", "JOIN junk_demand_status ON DemandStatusHash; no match -> -1"),
            ("ForecastDemandPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ForecastDemandPacks", "", "TRY_CAST in Silver; >= 0"),
            ("RequestedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.RequestedQuantityPacks", "Requested >= Forecast in 100% of supplied rows", "TRY_CAST in Silver; >= 0"),
            ("ApprovedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ApprovedQuantityPacks", "Approved <= Requested (else quarantined)", "TRY_CAST in Silver; >= 0"),
            ("ReceivedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ReceivedQuantityPacks", "Needed for Demand Fulfillment %", "TRY_CAST in Silver; >= 0"),
            ("EmergencyRequestQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.EmergencyRequestQuantityPacks", "", "TRY_CAST in Silver; >= 0"),
            ("DispensedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.DispensedQuantityPacks", "Used in the stock balance identity", "TRY_CAST in Silver; >= 0"),
            ("ConsumedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ConsumedQuantityPacks", "ACTUAL hospital consumption (Q1)", "TRY_CAST in Silver; >= 0"),
            ("WastageQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.WastageQuantityPacks", "", "TRY_CAST in Silver; >= 0"),
            ("UnfulfilledDemandPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.UnfulfilledDemandPacks", "Loaded as given (not Requested - Received). Sparse: > 0 in 83 supplied rows", "TRY_CAST in Silver; >= 0"),
            ("StockoutDays", "SMALLINT", "N", "Fully Additive", "N", f"{H06}.StockoutDays", "Days in the month: additive over time too", "TRY_CAST in Silver; 0 ... days in month (else quarantined)"),
            ("EstimatedDiseaseCases", "INTEGER", "N", "Fully Additive", "N", f"{H06}.EstimatedDiseaseCases", "Per-medicine estimate (varies within disease)", "TRY_CAST in Silver"),
            ("DiseaseRelatedAdmissions", "INTEGER", "N", "Fully Additive", "N", f"{H06}.DiseaseRelatedAdmissions", "", "TRY_CAST in Silver"),
            ("OutpatientEncounters", "INTEGER", "N", "Fully Additive", "N", f"{H06}.OutpatientEncounters", "", "TRY_CAST in Silver"),
            ("OpeningStockPacks", "INTEGER", "N", "Semi-Additive", "N", f"{H06}.OpeningStockPacks", "Sum across hospitals/medicines; take FIRST over time", "TRY_CAST in Silver; >= 0"),
            ("ClosingStockPacks", "INTEGER", "N", "Semi-Additive", "N", f"{H06}.ClosingStockPacks", "Sum across hospitals/medicines; take LAST/AVG over time. Warning HOSPITAL_STOCK_BALANCE if != Opening + Received - Dispensed - Wastage", "TRY_CAST in Silver; >= 0"),
            ("ServiceLevelPct", "DECIMAL(5,2)", "N", "Non-Additive", "N", f"{H06}.ServiceLevelPct", "Ratio: recompute or weight, never SUM", "TRY_CAST in Silver"),
            ("AverageLeadTimeDays", "DECIMAL(6,2)", "N", "Non-Additive", "N", f"{H06}.AverageLeadTimeDays", "Use AVG", "TRY_CAST in Silver"),
            ("DemandTrendIndex", "DECIMAL(6,3)", "N", "Non-Additive", "N", f"{H06}.DemandTrendIndex", "Index: use AVG", "TRY_CAST in Silver"),
            ("_loaded_at", "TIMESTAMPTZ", "N", "Non", "N", SYS, "Audit column: when Gold loaded the row", "current_timestamp at insert"),
         ],
         derived=[
            ("Forecast-to-Consumption Ratio", "SUM(ConsumedQuantityPacks) / SUM(ForecastDemandPacks)", "Q1 (implemented)"),
            ("Demand Fulfillment %", "100 x SUM(ReceivedQuantityPacks) / SUM(RequestedQuantityPacks)", "Q1 (implemented)"),
            ("Unfulfilled Demand Value (UDV)", "SUM(UnfulfilledDemandPacks x dim_medicine.WholesalePriceUSD of the version valid in the month)", "Q1 (implemented); stored pre-computed in agg_demand_month"),
            ("Forecast Accuracy (MAPE)", "AVG(|Consumed - Forecast| / Forecast) at hospital x medicine x month", "Future query (needs the fact grain)"),
            ("Stockout Rate", "SUM(StockoutDays) / SUM(days in month)", "Future query (StockoutDays is in agg_demand_month)"),
            ("Do not add", "06 consumption + 05 hospital-pharmacy sales: same hospitals -> double count. Hospital 'actual' = ConsumedQuantityPacks", "05 hospital sales cover only a fraction of hospital x medicine x month cells"),
         ]),
]

# ------------------------------------------------------------------ 1. Business.Req.XRay (values only; layout untouched)
br = wb["Business.Req.XRay"]
BR = {
    "C4": ("Demand comes from two sides. (1) Patients buy prescription and OTC medicines through physical pharmacies (chain, independent and hospital pharmacies) "
           "and the e-commerce channel; every sale is a transaction in 05 (2 source channels, derived into Retail / Hospital / E-commerce). "
           "(2) 12 hospitals plan and consume medicines monthly through their hospital pharmacies: forecast → request → approval → receipt → dispensing/consumption, "
           "with stockouts and unfulfilled demand recorded per hospital × medicine × month in 06. "
           "Phase 1 unifies both at month × medicine × hospital so planned vs actual demand and revenue/margin by channel can be analysed together."),
    "C6": ("Generic industry pattern (team to add 1–2 named, cited competitors):\n"
           "Without a DWH: sales, hospital requests and forecasts live in separate systems and spreadsheets; reports are assembled manually, arrive late, "
           "and unfulfilled hospital demand or channel margin erosion is noticed after the fact.\n"
           "With a DWH: one conformed model of sales and demand refreshed on every load (daily sales, monthly hospital snapshot); "
           "forecast-vs-consumption variance, unfulfilled demand and channel margins are visible per month, medicine, hospital and region."),
    "C7": ("Illustrative solution patterns (TEAM TODO: replace with cited case studies, source URL + year; keep only verifiable figures):\n"
           "1. Pharma manufacturer: enterprise DWH combining point-of-sale sales with inventory to shorten reporting cycles and spot regional stock imbalances.\n"
           "2. Hospital network: commercial/clinical DWH joining hospital demand forecasts with pharmacy dispensing to improve forecast accuracy and reduce unfulfilled orders.\n"
           "3. Pharma distributor: distribution DWH tracking delivery performance (OTIF) and channel profitability."),
    "C8": ("1. Hospital forecast vs actual consumption ratio and unfulfilled demand (packs and value) by month, disease category, hospital and region.  [Dashboard 1]\n"
           "2. Net revenue, gross margin and gross margin % by channel group (Retail vs Hospital vs E-commerce) over time.  [Dashboard 2]\n"
           "3. Top-10 fast- vs slow-moving medicines (sales velocity) with therapeutic class and cold-chain flag.  [Dashboard 3]\n"
           "4. Revenue, discount erosion and returns by customer segment, payer type and promotion."),
    "C9": ("1. Channel shift: month-over-month change of each channel group's revenue share.\n"
           "2. Prescription-linked sales share (PrescriptionRequiredFlag) by channel.  (A true 'prescription realization' needs prescriptions issued, which the data does not have.)\n"
           "3. Forecast accuracy (MAPE) and forecast-to-consumption ratio by disease category.\n"
           "4. Discount erosion: discount rate by promotion code and customer segment (no rebate data exists).\n"
           "5. Geographic demand concentration by region/state.\n"
           "(Safety-stock alignment moved to Phase 2: it needs warehouse inventory.)"),
    "C10": ("1. Demand Fulfillment Ratio (DFR) % = SUM(ReceivedQuantityPacks) / SUM(RequestedQuantityPacks)\n"
            "2. Unfulfilled Demand Value (UDV) = SUM(UnfulfilledDemandPacks × WholesalePriceUSD)\n"
            "3. Forecast-to-Consumption Ratio = SUM(ConsumedQuantityPacks) / SUM(ForecastDemandPacks);  Forecast Accuracy = 1 − MAPE\n"
            "4. Gross Margin % = SUM(GrossMarginUSD) / SUM(NetSalesAmountUSD)\n"
            "5. Channel Revenue Share % = channel NetSales / total NetSales\n"
            "6. Sales Growth Rate (MoM / YoY) on NetSalesAmountUSD\n"
            "7. Sales Velocity = packs sold per day (fast vs slow movers)\n"
            "8. Stockout Rate % = SUM(StockoutDays) / days in period;  Service Level % (source ServiceLevelPct)\n"
            "9. Discount Rate % and Return Rate %"),
}
for coord, text in BR.items():
    br[coord].value = text
    br[coord].alignment = WRAP
for r in range(4, 11):
    br.row_dimensions[r].height = 150

# ------------------------------------------------------------------ 2. OLTP.XRay
ox = wb["OLTP.XRay"]
ox["C2"].value = br["C11"].value
ox["C3"].value = "01_master_data, 05_pharmacy_sales_data, 06_hospital_demand_data (+ system-generated calendar)"
for m in list(ox.merged_cells.ranges):
    if m.min_row >= 5:
        ox.unmerge_cells(str(m))
ox.delete_rows(5, ox.max_row)

rows = []  # (src, target, dim_attr, fact_attr, comment)
for d in DIMS + [o for o in OTHER_DIMS if o["attrs"] and o["type"] == "Junk"]:
    for a in d["attrs"]:
        src = a[5]
        if src == SYS:
            continue
        rows.append((src.split(".")[0] if "/" not in src else src, d["name"], a[0], "", a[4] or a[6]))
for f in FACTS:
    for c in f["cols"]:
        if c[5] == SYS:
            continue
        src_file = c[5].split(".")[0]
        if c[2] == "Y" or c[4] == "Y":
            rows.append((src_file, f["name"], c[5].split(".", 1)[1] + (" → " + c[0] if c[2] == "Y" else ""), "", ("FK lookup. " if c[2] == "Y" else "Degenerate dimension. ") + c[6]))
        else:
            rows.append((src_file, f["name"], "", c[5].split(".", 1)[1], f"{c[3]}. {c[6]}"))
rows.append((SYS, "dim_date", "Calendar 2023-01-01 … 2029-12-31", "", "Generated, not derived from source minimum dates"))
EXCLUDED = [
    (M01, "— (Phase 2/3)", "InternalSKU, StorageMin/MaxTempC, MaxHumidityPct, ShelfLifeMonths, MinimumRemainingShelfLifeDays, PrimarySupplierID, PrimaryPlantID, ManufacturingLeadTimeDays, StandardBatchSizePacks, SafetyStockDays, ReorderReviewCycleDays, SourceSystem", "", "Not needed for Sales & Demand; added to dim_medicine in Phase 2/3 (inventory, cold chain)"),
    (S05, "— (excluded)", "GTIN14, GenericName, DiseaseCategory (redundant with dim_medicine); SalesTimestampUTC; PrescriptionID (not loaded in Phase 1; future phase); SourceWarehouseID, DeliveryQuantityPacks, DeliveryOTIFFlag; SourceSystem", "", "Redundant or Phase 2/3 scope (prescriptions, warehouse, delivery performance)"),
    (H06, "— (excluded)", "GTIN14, GenericName, DiseaseCategory, ICD10Category (redundant with dim_medicine); SourceSystem", "", "Redundant with conformed dim_medicine"),
]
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

tr_title("Specify Transformation actions of all Attributes to be exported into Dimension Tables")
tr_header(["Sno", "Attrb.Name", "DimTable Name", "Data.Type", "Transformation Action", "Comments (source)"])
n = 0
for d in DIMS + [o for o in OTHER_DIMS if o["type"] == "Junk"]:
    for a in d["attrs"]:
        n += 1
        tr_row([n, a[0], d["name"], a[1], a[6], a[5]])
r += 1
tr_title("Specify Transformation Actions of all Facts to be exported into the Fact Table")
tr_header(["Sno", "Attrb.Name", "FactTable name", "Data.Type", "Transformation Action", "Comments (source)"])
n = 0
for f in FACTS:
    for c in f["cols"]:
        n += 1
        tr_row([n, c[0], f["name"], c[1], c[7], c[5]])
r += 1
tr_title("Data validation rules: Silver (ODS -> Silver, sql/silver/transform/*.sql) and Gold (src/pharma_dwh/gold/sdi/load.py CHECKS)")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action on failure", "Reason code / comments"])
QUAR = "Quarantine row (silver.quarantine_rows, reason codes joined with '|')"
RULES = [
    # ---- Silver: master data
    ("MedicineID not blank", M01, "Completeness", QUAR, "MEDICINE_ID_REQUIRED"),
    ("GTIN14 at most 14 characters", M01, "Validity", QUAR, "GTIN14_INVALID_LENGTH"),
    ("Numeric / flag columns parse (PackSize, prices, temperatures, humidity, shelf life, lead time, batch size, safety stock, review cycle); Controlled and ColdChain flags are Y/N", M01, "Validity (type)", QUAR,
     "PACK_SIZE_INVALID, UNIT_COST_INVALID, WHOLESALE_PRICE_INVALID, RETAIL_PRICE_INVALID, CONTROLLED_FLAG_INVALID, COLD_CHAIN_FLAG_INVALID, STORAGE_MIN_TEMP_INVALID, STORAGE_MAX_TEMP_INVALID, MAX_HUMIDITY_INVALID, SHELF_LIFE_INVALID, MINIMUM_SHELF_LIFE_INVALID, MANUFACTURING_LEAD_TIME_INVALID, STANDARD_BATCH_SIZE_INVALID, SAFETY_STOCK_DAYS_INVALID, REORDER_REVIEW_CYCLE_INVALID"),
    ("EffectiveFromDate is a valid date", M01, "Validity", QUAR, "EFFECTIVE_FROM_DATE_INVALID"),
    ("StorageMinTempC <= StorageMaxTempC", M01, "Consistency", QUAR, "STORAGE_TEMPERATURE_RANGE_INVALID"),
    # ---- Silver: pharmacy sales
    ("SalesTransactionID, PharmacyID, MedicineID not blank; pharmacy city and state present", S05, "Completeness", QUAR,
     "SALES_TRANSACTION_ID_REQUIRED, PHARMACY_ID_REQUIRED, MEDICINE_ID_REQUIRED, PHARMACY_CITY_REQUIRED, PHARMACY_STATE_REQUIRED"),
    ("SalesDate is a valid date, >= 2023-01-01 and <= load date", S05, "Validity", QUAR, "SALES_DATE_INVALID"),
    ("MedicineID exists in silver.medicine", S05, "Referential", QUAR + "; retried automatically in later batches once the medicine is loaded", "MEDICINE_NOT_FOUND"),
    ("QuantitySoldPacks is a number and > 0", S05, "Validity", QUAR, "QUANTITY_INVALID, QUANTITY_NOT_POSITIVE"),
    ("UnitRetailPriceUSD is a number and > 0", S05, "Validity", QUAR, "UNIT_RETAIL_PRICE_INVALID, UNIT_RETAIL_PRICE_NOT_POSITIVE"),
    ("Timestamps, delivery / expiry dates, days to expiry, amounts (gross, discount, net, tax, COGS, margin) and returned quantity parse; returned quantity >= 0; Y/N flags valid", S05, "Validity (type)", QUAR,
     "SALES_TIMESTAMP_INVALID, DELIVERY_DATE_INVALID, BATCH_EXPIRY_DATE_INVALID, DAYS_TO_EXPIRY_INVALID, GROSS_SALES_INVALID, DISCOUNT_AMOUNT_INVALID, NET_SALES_INVALID, SALES_TAX_INVALID, COST_OF_GOODS_SOLD_INVALID, GROSS_MARGIN_INVALID, RETURNED_QUANTITY_INVALID, RETURNED_QUANTITY_NEGATIVE, PRESCRIPTION_FLAG_INVALID, RETURN_FLAG_INVALID"),
    ("SalesTransactionID unique within the batch and not already in silver.sales_transaction", S05, "Uniqueness", "Keep first row; quarantine the others", "DUPLICATE_SALES_TRANSACTION_IN_BATCH, DUPLICATE_SALES_TRANSACTION_ALREADY_LOADED. Makes reloading a batch harmless"),
    ("Gross - Discount = Net and Net - COGS = Margin (tolerance 0.01)", S05, "Consistency", "Warning (silver.dq_warnings), keep row", "SALES_AMOUNT_RECONCILIATION. 0 warnings in the supplied data"),
    ("ReturnFlag = N -> returned quantity 0; ReturnFlag = Y -> returned <= sold", S05, "Consistency", "Warning, keep row", "RETURN_QUANTITY_CONSISTENCY"),
    # ---- Silver: hospital demand
    ("HospitalDemandRecordID, HospitalID, HospitalPharmacyID, MedicineID not blank; hospital city and state present", H06, "Completeness", QUAR,
     "HOSPITAL_DEMAND_RECORD_ID_REQUIRED, HOSPITAL_ID_REQUIRED, HOSPITAL_PHARMACY_ID_REQUIRED, MEDICINE_ID_REQUIRED, HOSPITAL_CITY_REQUIRED, HOSPITAL_STATE_REQUIRED"),
    ("DemandMonth is a valid date on the 1st of a month", H06, "Validity", QUAR, "DEMAND_MONTH_INVALID"),
    ("MedicineID exists in silver.medicine", H06, "Referential", QUAR + "; retried in later batches", "MEDICINE_NOT_FOUND"),
    ("All 11 quantity columns are numbers and >= 0 (forecast, requested, approved, received, emergency, opening, dispensed, consumed, wastage, closing, unfulfilled)", H06, "Validity", QUAR,
     "FORECAST_DEMAND_INVALID, REQUESTED_QUANTITY_INVALID, APPROVED_QUANTITY_INVALID, RECEIVED_QUANTITY_INVALID, EMERGENCY_REQUEST_INVALID, OPENING_STOCK_INVALID, DISPENSED_QUANTITY_INVALID, CONSUMED_QUANTITY_INVALID, WASTAGE_QUANTITY_INVALID, CLOSING_STOCK_INVALID, UNFULFILLED_DEMAND_INVALID, NEGATIVE_DEMAND_QUANTITY"),
    ("ApprovedQuantityPacks <= RequestedQuantityPacks", H06, "Consistency", QUAR, "APPROVED_EXCEEDS_REQUESTED"),
    ("StockoutDays between 0 and the days of the month", H06, "Validity", QUAR, "STOCKOUT_DAYS_INVALID, STOCKOUT_DAYS_OUT_OF_RANGE"),
    ("Beds, ICU beds, occupancy, catchment, disease cases, admissions, encounters, service level, lead time, trend index parse", H06, "Validity (type)", QUAR,
     "LICENSED_BEDS_INVALID, ICU_BEDS_INVALID, OCCUPANCY_INVALID, CATCHMENT_POPULATION_INVALID, ESTIMATED_CASES_INVALID, DISEASE_ADMISSIONS_INVALID, OUTPATIENT_ENCOUNTERS_INVALID, SERVICE_LEVEL_INVALID, AVERAGE_LEAD_TIME_INVALID, DEMAND_TREND_INVALID"),
    ("(HospitalID, MedicineID, DemandMonth) unique", H06, "Uniqueness", "Keep the latest ingested row; quarantine the older ones", "DUPLICATE_HOSPITAL_DEMAND_SUPERSEDED"),
    ("Closing = Opening + Received - Dispensed - Wastage", H06, "Consistency", "Warning, keep row", "HOSPITAL_STOCK_BALANCE. 2 warnings in the generated periods"),
    # ---- Gold checks (validate_gold task: any non-zero result fails the DAG run)
    ("Gold check: fact_sales row count equals silver.sales_transaction", "gold.fact_sales", "Completeness", "Task fails (Airflow retries, then marks failed)", "'fact_sales rows missing vs Silver' = 0"),
    ("Gold check: fact_hospital_demand row count equals silver.hospital_demand", "gold.fact_hospital_demand", "Completeness", "Task fails", "'fact_hospital_demand rows missing vs Silver' = 0"),
    ("Gold check: no sales row with an unknown date, medicine, pharmacy or sales-profile key (-1)", "gold.fact_sales", "Referential", "Task fails", "'fact_sales rows with unknown date/medicine/pharmacy/profile' = 0"),
    ("Gold check: every sale with a HospitalID found a hospital version valid on the sale date", "gold.fact_sales", "Referential (SCD2)", "Task fails", "'fact_sales hospital sales without a hospital version' = 0"),
    ("Gold check: no demand row with an unknown key (-1)", "gold.fact_hospital_demand", "Referential", "Task fails", "'fact_hospital_demand rows with an unknown key' = 0"),
    ("Gold check: QuantitySoldPacks > 0 and UnitRetailPriceUSD > 0", "gold.fact_sales", "Validity", "Task fails", "'fact_sales rows with quantity or price <= 0' = 0"),
    ("Gold check: exactly one current version per MedicineID", "gold.dim_medicine", "SCD2 integrity", "Task fails", "'dim_medicine IDs without exactly one current version' = 0"),
    ("Gold check: exactly one current version per HospitalID", "gold.dim_hospital", "SCD2 integrity", "Task fails", "'dim_hospital IDs without exactly one current version' = 0"),
    ("Gold check: medicine versions of one MedicineID never overlap in time", "gold.dim_medicine", "SCD2 integrity", "Task fails", "'dim_medicine overlapping versions' = 0"),
]
for i, rule in enumerate(RULES, 1):
    tr_row([i, *rule])
r += 1
tr_title("Surrogate keys, unknown members and SCD loading rules (sql/gold/sdi/load/01_load_dimensions.sql, 02_load_facts.sql)")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action", "Comments"])
KEYS = [
    ("Integer surrogate keys = current max key + ROW_NUMBER() over the new members; natural keys kept as attributes", "All dimensions", "Keys", "Generate on insert", "Existing keys never change, so facts stay valid after every refresh"),
    ("Unknown member row with key -1 in every dimension (INSERT OR IGNORE)", "All dimensions", "Keys", "Insert on every run (no-op after the first)", "Facts never hold NULL foreign keys; Gold checks count -1 usage"),
    ("SCD2: md5 of the tracked columns compared with the previous version (LAG); a new version is inserted only when it differs; older versions are closed with EffectiveToDate = next EffectiveFromDate - 1 day and IsCurrent = FALSE", "dim_medicine (cost, wholesale, retail price, status), dim_hospital (beds, ICU beds, occupancy)", "SCD2", "Runs in build_dimensions, before fact loads", "SCD1 attributes are overwritten on all versions with the latest Silver values"),
    ("Fact FK picks the version valid on the event date (SalesDate / DemandMonth BETWEEN EffectiveFromDate AND EffectiveToDate)", "fact_sales, fact_hospital_demand", "SCD2 lookup", "LEFT JOIN + COALESCE(key, -1)", ""),
    ("05.HospitalID NULL -> HospitalKey -1 'Not a hospital'", "fact_sales", "Unknown member", "Map", "409,481 of 524,000 rows (78%)"),
    ("06.HospitalPharmacyID -> dim_pharmacy.PharmacyID", "fact_hospital_demand", "Conformance", "Lookup", "12/12 match; links both facts through dim_pharmacy"),
    ("Junk keys: Silver computes an md5 hash per attribute combination; Gold inserts unseen hashes, facts look up on the hash", "junk_sales_profile, junk_demand_status", "Junk", "Insert unseen, then lookup", ""),
    ("Date keys come from joining dim_date on FullDate (YYYYMMDD key); no match or NULL -> -1", "All date FKs", "Keys", "Lookup", ""),
    ("Incremental fact load: only rows not yet in Gold are inserted (WHERE NOT EXISTS on the fact key), ordered by date key", "fact_sales, fact_hospital_demand", "Load", "INSERT ... ORDER BY date key", "Each SQL file runs in one transaction (ROLLBACK on error), so a failed load leaves Gold unchanged"),
    ("Y/N flags -> BOOLEAN; trim all strings; NULL PromotionCode -> 'NONE'; NULL TraumaLevel -> 'Not designated'", "Silver", "Cleansing", "Transform", ""),
    ("Naming: tables lower snake case (dim_medicine, fact_sales); columns keep the source PascalCase names (no dots)", "All", "Naming", "-", "Replaces renames like 'Dosage.For' / 'Administration.Rou' (dots are invalid identifiers in DuckDB)"),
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
    dt.row_dimensions[r].height = 45; r += 1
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

put(dt, f"A{r}", "Fully Specify all attributes of all Dimension Tables", "title"); dt.merge_cells(f"A{r}:G{r}"); r += 1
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
        ft.row_dimensions[r].height = 18 if label in ("Fact Table Name", "Type:") else 34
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
ss.merge_cells("A1:O1")
put(ss, "A2", "Fact constellation for Phase 1 as implemented in gold.duckdb. Diagram source: docs/diagrams/phase1_sdi_star_schema.svg (PNG embedded below).", "row")
ss.merge_cells("A2:J2")
put(ss, "A4", "Star Schema Image", "ss_hdr"); ss.merge_cells("A4:J4")
img = XLImage(str(PNG))
ratio = img.height / img.width
img.width = 1000
img.height = int(1000 * ratio)
ss.add_image(img, "A5")
for col in "ABCDEFGHIJ":
    ss.column_dimensions[col].width = 14.5
put(ss, "L4", "3 Solvable Dimensional Queries", "ss_hdr"); ss.merge_cells("L4:O4")
for col, v in zip("LMN", ["Sno", "Query (English)", "Prove it solves the business problem"]):
    put(ss, f"{col}5", v, "ss_hdr")
ss["O5"]._style = copy(S["ss_hdr"]); ss.merge_cells("N5:O5")
QUERIES = [
    ("For each month, region and disease category: what is the hospital forecast-to-consumption ratio, the demand fulfillment %, and how much demand went unfulfilled (packs and USD value)?",
     "Q1 = Business.Req OLAP requirement 1 (Dashboard 1, KPIs DFR / UDV). fact_hospital_demand JOIN dim_demand_month (YearMonth) JOIN dim_medicine (version valid in the month: DiseaseCategory, WholesalePriceUSD) JOIN dim_hospital JOIN dim_location (Region). "
     "Measures SUM(Consumed)/SUM(Forecast), 100*SUM(Received)/SUM(Requested), SUM(Unfulfilled), SUM(Unfulfilled x WholesalePrice). Returns 1,064 rows on the test warehouse (38 months)."),
    ("What are net revenue, gross margin, gross margin % and revenue share by channel group (Retail / Hospital / E-commerce) per quarter?",
     "Q2 = requirement 2 (Dashboard 2, KPIs Gross Margin %, Channel Revenue Share). fact_sales JOIN dim_sales_date (YearQuarter) JOIN junk_sales_profile (ChannelGroup, derived in Silver from SalesChannel x PharmacyType). "
     "Revenue share uses a window SUM(SUM(net)) OVER (PARTITION BY quarter). Returns 39 rows (13 quarters x 3 channels)."),
    ("Which 10 medicines sell fastest and which 10 slowest (packs per day over the latest 3 months), with therapeutic class and cold-chain flag?",
     "Q3 = requirement 3 (Dashboard 3, KPI Sales Velocity). fact_sales JOIN dim_sales_date JOIN dim_medicine (current version for names) ; RANK() over packs sold ascending and descending; days = rows of dim_date in the 3 months. "
     "Ranking is overall (63 medicines, 49 classes), with class and ColdChainFlag as attributes. Returns 20 rows."),
]
r = 6
for i, (q, proof) in enumerate(QUERIES, 1):
    put(ss, f"L{r}", i, "row"); put(ss, f"M{r}", q, "row"); put(ss, f"N{r}", proof, "row"); ss[f"O{r}"]._style = copy(S["row"])
    ss.merge_cells(f"N{r}:O{r}"); ss.row_dimensions[r].height = 135; r += 1
r += 1
put(ss, f"L{r}", "SQL (DuckDB, gold.duckdb): exact text of sql/gold/sdi/queries/*.sql (base = star schema, summary = pre-aggregated table)", "ss_hdr"); ss.merge_cells(f"L{r}:O{r}"); r += 1
for path in sorted(QUERY_DIR.glob("*.sql")):
    sql = path.read_text().strip()
    put(ss, f"L{r}", path.name, "hdr"); ss.merge_cells(f"L{r}:O{r}"); r += 1
    put(ss, f"L{r}", sql, "row"); ss.merge_cells(f"L{r}:O{r}")
    ss[f"L{r}"].font = Font(name="Consolas", size=9)
    ss.row_dimensions[r].height = 13 * (sql.count("\n") + 1) + 4; r += 1
r += 1
put(ss, f"L{r}", "Query optimization (implemented)", "ss_hdr"); ss.merge_cells(f"L{r}:O{r}"); r += 1
OPT = [
    ("Summary tables as materialized-view substitutes", "DuckDB has no materialized views, so sql/gold/optimization/01_summary_tables.sql builds gold.agg_sales_month (YearMonth x MedicineID x ChannelGroup) and gold.agg_demand_month (YearMonth x HospitalID x DiseaseCategory) with CREATE OR REPLACE TABLE. The refresh_summary_tables task rebuilds both after every successful Gold load (about a second). Each *_summary.sql query returns exactly the same rows as its base query (1,064 / 39 / 20 rows) but reads a few thousand pre-joined, pre-summed rows instead of joining a 524,000-row fact to 3-4 dimensions."),
    ("Date-ordered inserts (zone-map pruning)", "02_load_facts.sql inserts ORDER BY the date key, so each DuckDB row group holds a narrow date range and its min/max statistics (zone maps) let date filters skip row groups. Appends are incremental, so older row groups stay ordered."),
    ("ART primary-key indexes", "PRIMARY KEY / UNIQUE constraints in the Gold DDL create ART indexes (fact_sales.SalesTransactionID; fact_hospital_demand composite key; dimension keys and natural keys). They make the incremental WHERE NOT EXISTS loads and SCD lookups fast and enforce uniqueness; analytic scans rely on columnar storage and zone maps, not on secondary indexes."),
    ("Measured timings (query-runner task, 524,000 sales rows)", "Base star-schema queries about 5-6 ms; summary-table queries about 1.3-3.7 ms (Q2 and Q3 gain most; Q1 less because agg_demand_month still has 3,192 rows to group by Region and DiseaseCategory). Every execution is logged in Postgres observability.query_log and shown on Grafana dashboard 'DE 3 - Analytical Query Layer'. Absolute times are small because the data fits in memory; the summary tables keep the dashboards flat as data grows."),
    ("Not implemented", "Hive-partitioned Parquet export, secondary indexes, incremental (delta) maintenance of the summary tables (they are fully rebuilt)."),
]
for k, v in OPT:
    put(ss, f"L{r}", "", "row"); put(ss, f"M{r}", k, "row", bold=True); put(ss, f"N{r}", v, "row"); ss[f"O{r}"]._style = copy(S["row"]); ss.merge_cells(f"N{r}:O{r}")
    ss.row_dimensions[r].height = 100; r += 1
r += 1
put(ss, f"L{r}", "Bus matrix (conformed dimensions × facts)", "ss_hdr"); ss.merge_cells(f"L{r}:O{r}"); r += 1
put(ss, f"L{r}", "", "hdr"); put(ss, f"M{r}", "Dimension", "hdr"); put(ss, f"N{r}", "fact_sales", "hdr"); put(ss, f"O{r}", "fact_hospital_demand", "hdr"); r += 1
BUS = [("dim_date", "✔ Sales, Delivery, Expiry roles", "✔ DemandMonth role"), ("dim_medicine", "✔ (SCD2 on SalesDate)", "✔ (SCD2 in month)"),
       ("dim_hospital", "✔ (-1 for non-hospital sales)", "✔"), ("dim_pharmacy", "✔", "✔ (hospital pharmacy)"),
       ("dim_location", "via dim_pharmacy (outrigger)", "via dim_hospital (outrigger)"), ("junk_sales_profile", "✔", "—"), ("junk_demand_status", "—", "✔")]
for i, (dname, a, b) in enumerate(BUS, 1):
    put(ss, f"L{r}", i, "row"); put(ss, f"M{r}", dname, "row"); put(ss, f"N{r}", a, "row"); put(ss, f"O{r}", b, "row"); r += 1
ss.column_dimensions["L"].width = 6; ss.column_dimensions["M"].width = 48; ss.column_dimensions["N"].width = 48; ss.column_dimensions["O"].width = 48


# ------------------------------------------------------------------ 7. New sheets (information the template has no place for)
def add_sheet(name, title, intro, header, rows, widths):
    """One title, one intro line, then a table. Styles are copied from Dim.Tables."""
    ws = wb.create_sheet(name)
    n = len(header)
    put(ws, "A1", title, "title"); ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=n)
    put(ws, "A2", intro, "row"); ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=n)
    ws.row_dimensions[2].height = 48
    for c, h in enumerate(header, 1):
        put(ws, f"{chr(64 + c)}4", h, "hdr")
    for i, row in enumerate(rows, 5):
        for c, v in enumerate(row, 1):
            put(ws, f"{chr(64 + c)}{i}", v, "row")
    for c, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + c)].width = w
    ws.freeze_panes = "A5"

# ---- Summary.Tables
AGG_SALES = [
    ("YearMonth", "VARCHAR", "Grain", "dim_date.YearMonth of the sales date"),
    ("YearQuarter", "VARCHAR", "Rolled-up attribute", "dim_date.YearQuarter (lets Q2 group by quarter without dim_date)"),
    ("MonthStartDate", "DATE", "Rolled-up attribute", "dim_date.MonthStartDate"),
    ("MedicineID", "VARCHAR", "Grain", "Natural key: versions of one medicine are merged"),
    ("GenericName / TherapeuticClass / DiseaseCategory / ColdChainFlag", "VARCHAR / VARCHAR / VARCHAR / BOOLEAN", "Attributes", "ANY_VALUE from the CURRENT version of dim_medicine"),
    ("ChannelGroup", "VARCHAR", "Grain", "junk_sales_profile.ChannelGroup (Retail / Hospital / E-commerce)"),
    ("Transactions", "BIGINT", "Measure", "COUNT(*)"),
    ("QuantitySoldPacks, ReturnedQuantityPacks", "HUGEINT", "Measures", "SUM over the fact rows"),
    ("GrossSalesAmountUSD, DiscountAmountUSD, NetSalesAmountUSD, CostOfGoodsSoldUSD, GrossMarginUSD", "DECIMAL(38,2)", "Measures", "SUM over the fact rows"),
]
AGG_DEMAND = [
    ("YearMonth", "VARCHAR", "Grain", "dim_date.YearMonth of the demand month"),
    ("MonthStartDate", "DATE", "Rolled-up attribute", "dim_date.MonthStartDate"),
    ("HospitalID", "VARCHAR", "Grain", "Natural key: versions of one hospital are merged"),
    ("HospitalName, Region", "VARCHAR", "Attributes", "ANY_VALUE from the CURRENT hospital version and its dim_location"),
    ("DiseaseCategory", "VARCHAR", "Grain", "dim_medicine.DiseaseCategory (version valid in the month)"),
    ("DemandRows", "BIGINT", "Measure", "COUNT(*)"),
    ("ForecastDemandPacks, RequestedQuantityPacks, ReceivedQuantityPacks, ConsumedQuantityPacks, UnfulfilledDemandPacks, StockoutDays", "HUGEINT", "Measures", "SUM over the fact rows"),
    ("UnfulfilledDemandValueUSD", "DECIMAL(38,2)", "Measure", "SUM(UnfulfilledDemandPacks x WholesalePriceUSD of the version valid in the month): pre-computed at load time, so the price version is baked in"),
]
rows = [("gold.agg_sales_month", a, b, c, d) for a, b, c, d in AGG_SALES] + [("gold.agg_demand_month", a, b, c, d) for a, b, c, d in AGG_DEMAND]
add_sheet("Summary.Tables", "Summary (aggregate) tables: materialized-view substitutes in gold.duckdb",
          "DuckDB has no materialized views, so two pre-aggregated tables are rebuilt with CREATE OR REPLACE TABLE (sql/gold/optimization/01_summary_tables.sql) after every successful Gold load. "
          "gold.agg_sales_month (grain YearMonth x MedicineID x ChannelGroup, 6,157 rows) is built from fact_sales and serves Q2 and Q3. "
          "gold.agg_demand_month (grain YearMonth x HospitalID x DiseaseCategory, 3,192 rows) is built from fact_hospital_demand and serves Q1. "
          "Only additive measures are stored; ratios are computed at query time.",
          ["Table", "Column(s)", "Data.Type", "Role", "Definition"], rows, [24, 52, 28, 22, 80])

# ---- ETL.Flow
FLOW = [
    ("1", "Generation (test periods)", "generate_batch (manual, schedule=None, param period YYYY-MM)", "generate", "src/pharma_dwh/generator/generate.py",
     "Writes one month of new 01 / 05 / 06 workbooks into data/landing/batch/. Each period runs once (rerun fails on purpose). Used for 2026-01 and 2026-02."),
    ("2", "Landing -> ODS (EL)", "no DAG: container ingestion-watcher + ingestion API", "watcher.runner -> api.app (seed.py for the supplied CSVs)", "src/pharma_dwh/ingestion/**",
     "Watches the landing folder, posts each workbook to the API, which loads Postgres ods.* tables and writes one row per batch to observability.batch_load_log (status, rows_read, rows_loaded, duration_ms). Failed files retry, then move to rejected/."),
    ("3", "ODS -> Bronze (EL)", "phase1_ods_bronze_silver (every 5 min, max_active_runs=1, retries=2, pool duckdb_writer)", "extract_ods_to_bronze", "src/pharma_dwh/bronze/extract.py -> bronze.duckdb",
     "Incremental: reads only batches marked succeeded in batch_load_log that Bronze does not have yet; copies rows as-is plus lineage columns (_source_batch_id, _source_ods_row_id, _source_file, ...)."),
    ("4", "Bronze -> Silver (T)", "phase1_ods_bronze_silver", "validate_normalize_to_silver (outlet: Asset phase1_silver_sdi)", "src/pharma_dwh/silver/transform.py runs sql/silver/transform/01_master_data, 02_pharmacy_sales, 03_hospital_demand -> silver.duckdb",
     "Types and trims, derives ChannelGroup, Region, hashes; validates every row (reason codes, see Transform.OLTP); invalid rows go to silver.quarantine_rows, soft problems to silver.dq_warnings; processed_bronze_batches makes the step idempotent. Emits the Asset that triggers Gold."),
    ("5a", "Silver -> Gold: dimensions (T)", "phase1_gold_sdi (schedule = Asset phase1_silver_sdi, i.e. after every successful Silver load; max_active_runs=1, retries=2, pool duckdb_writer)", "build_dimensions", "gold/sdi/load/01_load_dimensions.sql",
     "Unknown members, dim_date, dim_location, dim_pharmacy (SCD1), dim_medicine and dim_hospital (SCD2 by hash), junk dimensions. One transaction."),
    ("5b", "Silver -> Gold: facts (T)", "phase1_gold_sdi", "load_facts (after build_dimensions)", "gold/sdi/load/02_load_facts.sql",
     "Incremental insert of fact_sales and fact_hospital_demand (WHERE NOT EXISTS, ORDER BY date key) with SCD2 lookups and -1 fallbacks. Returns rows inserted per fact."),
    ("5c", "Gold validation", "phase1_gold_sdi", "validate_gold (after load_facts)", "gold/sdi/load.py CHECKS",
     "9 checks must return 0 bad rows (see Transform.OLTP); otherwise the task fails and the summary and metrics tasks do not run."),
    ("5d", "Query layer: summary tables", "phase1_gold_sdi", "refresh_summary_tables (after validate_gold)", "gold/optimization/01_summary_tables.sql",
     "Rebuilds agg_sales_month and agg_demand_month."),
    ("6a", "DE metric: query timings", "phase1_gold_sdi", "run_analytical_queries (after refresh_summary_tables)", "observability/metrics.py run_analytical_queries",
     "Runs the six files in sql/gold/sdi/queries (read-only), times each with perf_counter, writes observability.query_log in Postgres."),
    ("6b", "DE metric: storage snapshot", "phase1_gold_sdi", "record_storage_metrics (last task)", "observability/metrics.py record_storage_snapshot",
     "Writes one row per table and layer (ods, bronze, silver, gold) to observability.storage_snapshot: rows, size MB, first/last date, distinct months."),
    ("7", "Dashboards", "none (Grafana provisioned from JSON)", "-", "bi/grafana/dashboards/de_1_batch_ingestion.json, de_2_storage.json, de_3_query.json",
     "Grafana reads only Postgres: batch_load_log (DE 1), storage_snapshot (DE 2), query_log (DE 3), refresh every 30 s. Not implemented in Phase 1: Superset BI dashboards and the Phase 2/3 Gold DAGs (conformed, inventory, traceability, constellation folders are empty)."),
]
add_sheet("ETL.Flow", "ETL / ELT flow per layer (Airflow 3 DAGs and tasks as implemented)",
          "ODS (Postgres) -> Bronze (bronze.duckdb) -> Silver (silver.duckdb) -> Gold (gold.duckdb). Extract-load steps copy data unchanged; transformations run as SQL inside DuckDB. "
          "Every task that touches a DuckDB file uses the 1-slot Airflow pool duckdb_writer, so two tasks never hold a file lock at the same time. The Gold DAG is event-driven: it runs after each successful Silver load, not on a clock.",
          ["Step", "Layer / stage", "Airflow DAG", "Task", "Code", "What it does"], FLOW, [7, 28, 42, 36, 46, 100])

# ---- DE.Metrics
M = "Grafana panel"
METRICS = [
    ("Batch success rate (%)", "DE 1 - Batch Ingestion (ODS)", "Batch success rate (stat)", "100 x COUNT(status='succeeded') / COUNT(status IN ('succeeded','failed')) over the selected time range", "observability.batch_load_log (started_at)"),
    ("Batches attempted", "DE 1", "Batches attempted (stat)", "COUNT(*) of batch_load_log rows in the time range", "observability.batch_load_log"),
    ("Rows loaded", "DE 1", "Rows loaded (stat)", "SUM(rows_loaded) of succeeded batches", "observability.batch_load_log"),
    ("Average load duration (s)", "DE 1", "Average load duration (stat)", "AVG(duration_ms) / 1000 of succeeded batches", "observability.batch_load_log"),
    ("Load duration per file / over time by target table", "DE 1", "Load duration per file (seconds) (barchart); Load duration over time by target table (timeseries)", "duration_ms / 1000 per source_file (last 25) and per source_table over started_at", "observability.batch_load_log"),
    ("Rows read vs rows loaded per batch", "DE 1", "Rows processed per batch (barchart); Recent batches (table)", "rows_read and rows_loaded per source_file (last 25); table adds status, duration and error_message", "observability.batch_load_log"),
    ("Gold dimension + fact rows", "DE 2 - Storage & Staging", "Gold dimension + fact rows (stat)", "In the latest snapshot: SUM(row_count) for layer 'gold' and table_name LIKE dim% / fact% / junk%", "observability.storage_snapshot (written by record_storage_metrics)"),
    ("Total storage footprint (MB)", "DE 2", "Total storage footprint (stat); Storage footprint by layer (MB) (barchart)", "Latest snapshot: SUM(size_mb) of the '(database file)' rows. ODS = pg_database_size; Bronze/Silver/Gold = DuckDB file size on disk", "observability.storage_snapshot"),
    ("Date coverage (days)", "DE 2", "Date coverage (days) (stat)", "Latest snapshot, gold fact tables: MAX(max_date) - MIN(min_date); dates come from SalesDateKey / DemandMonthKey converted back to DATE", "observability.storage_snapshot"),
    ("Distinct year-months", "DE 2", "Distinct year-months (stat)", "Latest snapshot, gold fact tables: MAX(distinct_months) = COUNT(DISTINCT date_trunc('month', date))", "observability.storage_snapshot"),
    ("Storage breakdown by source domain", "DE 2", "Storage breakdown by source domain (% of rows) (piechart)", "Latest snapshot: SUM(row_count) per source_domain (01 Master data / 05 Pharmacy sales / 06 Hospital demand / Shared), excluding file totals and pipeline metadata", "observability.storage_snapshot"),
    ("Gold table row counts / per-table coverage", "DE 2", "Gold table row counts (barchart); Row counts and date coverage per table (table)", "row_count (COUNT(*)), size_mb, min_date, max_date, distinct_months per layer and table, latest snapshot", "observability.storage_snapshot"),
    ("Fact rows over time (refresh evidence)", "DE 2", "Fact rows over time (each step = a refresh) (timeseries)", "row_count of gold.fact_sales and gold.fact_hospital_demand for every snapshot over snapshot_at; each Gold DAG run adds one snapshot, so each refresh is one step", "observability.storage_snapshot"),
    ("Queries today / error rate", "DE 3 - Analytical Query Layer", "Queries today (stat); Query error rate (stat)", "COUNT(*) since midnight; 100 x COUNT(status='failed') / COUNT(*) in the time range", "observability.query_log (written by run_analytical_queries)"),
    ("Average query time: star schema vs summary", "DE 3", "Avg time - star schema (stat); Avg time - summary tables (stat); Average execution time per dashboard query (ms) (barchart)", "ROUND(AVG(duration_ms), 2) of succeeded runs, split by query_variant 'base' and 'summary' (and by query_name in the bar chart). duration_ms = time.perf_counter() around connection.execute(sql).fetchall() in DuckDB", "observability.query_log"),
    ("Query activity and latency per run", "DE 3", "Daily active query count (timeseries); Execution time per run (timeseries); Recent query executions (table)", "COUNT(*) per day and variant; duration_ms per run; table adds row_count, status and error_message", "observability.query_log"),
]
add_sheet("DE.Metrics", "Data-engineering metrics, exact computation and Grafana panel",
          "Grafana reads Postgres only, so Airflow tasks measure the DuckDB side and write the numbers to Postgres schema observability: batch_load_log (created with the ODS tables, filled by the ingestion API), query_log and storage_snapshot (sql/observability/01_create_de_metrics.sql, filled by run_analytical_queries and record_storage_snapshot). "
          "Dashboard JSON: bi/grafana/dashboards/de_1_batch_ingestion.json, de_2_storage.json, de_3_query.json.",
          ["Metric", "Grafana dashboard", "Panel (type)", "Exact computation", "Source table"], METRICS, [38, 30, 52, 100, 46])

# ---- Refresh.Evidence
add_sheet("Refresh.Evidence", "Refresh evidence: incremental loads of two generated periods",
          "Row counts of the loaded test warehouse (bronze/silver/gold.duckdb built from the real CSVs, then generate_batch periods 2026-01 and 2026-02, each followed by the ODS -> Bronze -> Silver -> Gold chain). "
          "Counts come from running the same SQL and Python as the DAGs on that warehouse (a host without Docker). Each step adds only new rows; nothing is reloaded and no surrogate key changes. "
          "Each Gold run also appends one observability.storage_snapshot row set, which the Grafana panel 'Fact rows over time' draws as one step per refresh.",
          ["Stage", "fact_sales rows", "Added", "fact_hospital_demand rows", "Added", "dim_medicine real versions", "Added"],
          [("Real data (36 months, 2023-01 to 2025-12)", "500,000", "-", "27,216", "-", "63", "-"),
           ("After generated period 2026-01", "512,000", "+12,000", "27,972", "+756", "68", "+5 (wholesale / retail price changes)"),
           ("After generated period 2026-02", "524,000", "+12,000", "28,728", "+756", "73", "+5 (wholesale / retail price changes)")],
          [44, 18, 14, 28, 12, 26, 28])
ws = wb["Refresh.Evidence"]
r0 = ws.max_row + 2
put(ws, f"A{r0}", "Gold tables after the 2 refreshes (rows include the -1 unknown member of each dimension)", "ss_hdr"); ws.merge_cells(f"A{r0}:G{r0}")
FINAL = [("dim_date", "2,558", "2,557 days + unknown"), ("dim_location", "19", "18 + unknown"), ("dim_pharmacy", "61", "60 + unknown"),
         ("dim_hospital", "13", "12 versions (no SCD2 change observed yet) + unknown"), ("dim_medicine", "74", "73 versions of 63 medicines + unknown"),
         ("junk_sales_profile", "4,199", "4,198 combinations + unknown"), ("junk_demand_status", "7", "6 + unknown"),
         ("fact_sales", "524,000", "Retail 319,659 | Hospital 114,519 | E-commerce 89,822; 0 rows with an unknown medicine, date, pharmacy or profile key"),
         ("fact_hospital_demand", "28,728", "38 months x 12 hospitals x 63 medicines"),
         ("agg_sales_month", "6,157", "summary table, rebuilt each run"), ("agg_demand_month", "3,192", "summary table, rebuilt each run (38 months x 12 hospitals x 7 disease categories)"),
         ("silver.quarantine_rows", "0", "no row rejected in the supplied or generated data"), ("silver.dq_warnings", "2", "HOSPITAL_STOCK_BALANCE (generated periods)")]
for c, h in zip("ABC", ["Table", "Rows", "Comment"]):
    put(ws, f"{c}{r0 + 1}", h, "hdr")
for i, row in enumerate(FINAL, r0 + 2):
    for c, v in zip("ABC", row):
        put(ws, f"{c}{i}", v, "row")
ws.merge_cells(f"C{r0 + 1}:G{r0 + 1}")
for i in range(r0 + 2, r0 + 2 + len(FINAL)):
    ws.merge_cells(f"C{i}:G{i}")

# ---- Assumptions
ASSUME = [
    ("Scope", "Phase 1 = Sales & Demand Intelligence star schema (two facts, shared dimensions). Phase 2/3 Gold models (inventory, traceability, constellation, conformed) and Superset dashboards are future work; their DAG folders are empty."),
    ("Source grain", "05 pharmacy sales: one row per SalesTransactionID. 06 hospital demand: one row per hospital x medicine x month, 12 hospitals x 63 medicines x 36 supplied months."),
    ("Revenue", "Revenue = NetSalesAmountUSD (Gross - Discount). Tax is excluded. Returns are not netted out of net sales in the source; ReturnedQuantityPacks is kept as its own measure."),
    ("Margin", "GrossMarginUSD = Net - COGS as supplied; it is loaded, not recomputed. Silver warns (SALES_AMOUNT_RECONCILIATION) if the identities break by more than 0.01."),
    ("Channel group", "Derived in Silver: Ecommerce sales channel -> 'E-commerce'; else Hospital Pharmacy type -> 'Hospital'; else 'Retail'."),
    ("Hospital actual demand", "Hospital 'actual' = ConsumedQuantityPacks from 06. Hospital-pharmacy sales in 05 are NOT added to it (same hospitals, would double count)."),
    ("SCD2 basis", "dim_medicine versions come from silver.medicine history (price or status change). dim_hospital versions come from monthly observations: a version starts in the first month where beds, ICU beds or occupancy change. The supplied and generated hospital data have no such change, so every hospital has one version today; the SCD2 logic is implemented but not yet exercised by data (the unit test covers the medicine price change)."),
    ("Unknown members", "Key -1 in every dimension. A fact row that finds no dimension row gets -1 and the Gold checks fail the run if that happens for date, medicine, pharmacy, profile or demand keys. HospitalKey -1 is legitimate for non-hospital sales."),
    ("Generated periods", "2026-01 and 2026-02 are synthetic (generate_batch DAG) to demonstrate incremental refresh, SCD2 price changes and the summary-table rebuild; they are not real business data."),
    ("Calendar", "dim_date is generated for 2023-01-01 to 2029-12-31 so that batch expiry dates and future generated months resolve."),
    ("Not loaded in Phase 1", "PrescriptionID (sales), warehouse / supplier / plant / storage attributes (master data), delivery OTIF and source warehouse fields. They belong to later phases."),
    ("Timings", "Query timings are from a small in-memory-friendly dataset (524,000 sales rows); they show the relative gain of summary tables, not production latency."),
    ("Time zone / currency", "All amounts are USD; dates are calendar dates (no time zone conversion); load timestamps (_loaded_at) are TIMESTAMPTZ."),
    ("Environment", "Everything runs in Docker (Airflow 3.3.2, Postgres 18, DuckDB 1.5, Grafana 13). Gold DAG tasks run with a 2 GB memory limit and 2 threads by default (DUCKDB_MEMORY_LIMIT, DUCKDB_THREADS)."),
]
add_sheet("Assumptions", "Assumptions and design decisions", "Decisions that shape the model and are not obvious from the table definitions.",
          ["Topic", "Assumption / decision"], ASSUME, [30, 160])

wb.save(OUT)
print("saved", OUT, "| OLTP.XRay rows:", last - 4, "| table ref:", ox.tables["Table223"].ref)
