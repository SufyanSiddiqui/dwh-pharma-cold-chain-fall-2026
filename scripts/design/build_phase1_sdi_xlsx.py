"""Build docs/design/phase1_sdi.xlsx from the collaborator's workbook, fixing the reviewed gaps.

Single source of truth: the DIMS / FACTS definitions below generate OLTP.XRay, Transform.OLTP,
Dim.Tables and Fact.Table, so names and types can never disagree between sheets.
Usage: python3 -I build_phase1_xlsx.py <src.xlsx> <out.xlsx> <star_schema.png>
"""
import sys
from copy import copy
import openpyxl
from openpyxl.styles import Alignment, PatternFill, Font
from openpyxl.drawing.image import Image as XLImage

SRC, OUT, PNG = sys.argv[1], sys.argv[2], sys.argv[3]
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
M01, S05, H06, SYS = "01_master_data", "05_pharmacy_sales_data", "06_hospital_demand_data", "System generated"

DIMS = [
    dict(name="Dim_Date", kind="Conformed, role-playing (see Other Dimension Types)",
         pk="DateKey (INTEGER, YYYYMMDD; -1 = Unknown)", nk="FullDate (DATE)", source=SYS,
         note="Generated calendar 2023-01-01 → 2029-12-31 (NOT derived from the sales minimum 2023-01-30, so Jan-2023 demand rows and batch expiry dates up to 2029-01-05 resolve). Static → SCD0.",
         attrs=[
            ("DateKey", "INTEGER", "SCD0", "", "PK. CAST(strftime(FullDate,'%Y%m%d') AS INTEGER)", SYS, "Generate from FullDate"),
            ("FullDate", "DATE", "SCD0", "Level 4: Date", "NK", SYS, "Generated daily sequence 2023-01-01..2029-12-31"),
            ("DayOfMonth", "SMALLINT", "SCD0", "", "1–31", SYS, "EXTRACT(day FROM FullDate)"),
            ("DayName", "VARCHAR", "SCD0", "", "Monday … Sunday", SYS, "dayname(FullDate)"),
            ("DayOfWeekNum", "SMALLINT", "SCD0", "", "ISO 1 = Monday", SYS, "isodow(FullDate)"),
            ("IsWeekend", "BOOLEAN", "SCD0", "", "Sat/Sun", SYS, "isodow(FullDate) IN (6,7)"),
            ("WeekOfYear", "SMALLINT", "SCD0", "", "ISO week", SYS, "weekofyear(FullDate)"),
            ("MonthNum", "SMALLINT", "SCD0", "", "1–12", SYS, "month(FullDate)"),
            ("MonthName", "VARCHAR", "SCD0", "", "January …", SYS, "monthname(FullDate)"),
            ("YearMonth", "VARCHAR(7)", "SCD0", "Level 3: Month", "e.g. 2024-03. Conformed month grain for drill-across and MoM/YoY", SYS, "strftime(FullDate,'%Y-%m')"),
            ("MonthStartDate", "DATE", "SCD0", "", "Fact_HospitalDemand joins on the month-start row", SYS, "date_trunc('month', FullDate)"),
            ("QuarterNum", "SMALLINT", "SCD0", "", "1–4", SYS, "quarter(FullDate)"),
            ("QuarterName", "VARCHAR(2)", "SCD0", "Level 2: Quarter", "Q1 … Q4", SYS, "'Q' || quarter(FullDate)"),
            ("YearQuarter", "VARCHAR(7)", "SCD0", "", "e.g. 2024-Q1", SYS, "year || '-Q' || quarter"),
            ("Year", "SMALLINT", "SCD0", "Level 1: Year", "", SYS, "year(FullDate)"),
         ]),
    dict(name="Dim_Medicine", kind="Conformed, SCD2 (prices & status)",
         pk="MedicineKey (INTEGER surrogate, one per version; -1 = Unknown)", nk="MedicineID (VARCHAR)", source=M01,
         note="Source holds ONE version per medicine (EffectiveFromDate = 2023-01-01, all Active), so the generator must emit price/status changes to exercise SCD2. Hierarchy verified: each GenericName → 1 TherapeuticClass (49) → 1 DiseaseCategory (7).",
         attrs=[
            ("MedicineKey", "INTEGER", "SCD0", "", "Surrogate key (per version)", SYS, "Sequence on insert of each version"),
            ("MedicineID", "VARCHAR", "SCD0", "", "Natural key", M01, "Trim; no rename"),
            ("GTIN14", "VARCHAR(14)", "SCD1", "", "Keep leading zeros (e.g. 09506000000015); never cast to integer", M01, "No transformation"),
            ("GenericName", "VARCHAR", "SCD1", "Level 3: Medicine", "", M01, "Trim"),
            ("FictionalBrandName", "VARCHAR", "SCD1", "", "", M01, "Trim"),
            ("TherapeuticClass", "VARCHAR", "SCD1", "Level 2: TherapeuticClass", "49 classes", M01, "Trim"),
            ("DiseaseCategory", "VARCHAR", "SCD1", "Level 1: DiseaseCategory", "7 categories × 9 medicines", M01, "Trim"),
            ("ICD10Category", "VARCHAR", "SCD1", "", "1:1 with DiseaseCategory", M01, "Trim"),
            ("ATCCode", "VARCHAR", "SCD1", "", "WHO ATC classification", M01, "Trim"),
            ("DosageForm", "VARCHAR", "SCD1", "", "", M01, "Trim"),
            ("Strength", "VARCHAR", "SCD1", "", "Text, e.g. '500 mg'", M01, "Trim"),
            ("RouteOfAdministration", "VARCHAR", "SCD1", "", "", M01, "Trim"),
            ("PackSize", "SMALLINT", "SCD1", "", "Units per pack", M01, "CAST AS SMALLINT"),
            ("PrescriptionClass", "VARCHAR", "SCD1", "", "Prescription / OTC", M01, "Trim"),
            ("ControlledMedicineFlag", "BOOLEAN", "SCD1", "", "", M01, "Y/N → TRUE/FALSE"),
            ("ColdChainFlag", "BOOLEAN", "SCD1", "", "3 of 63 = Y. Needed for 'cold chain movers' dashboard", M01, "Y/N → TRUE/FALSE"),
            ("UnitManufacturingCostUSD", "DECIMAL(10,2)", "SCD2", "", "List cost: an attribute, not a fact", M01, "CAST AS DECIMAL(10,2)"),
            ("WholesalePriceUSD", "DECIMAL(10,2)", "SCD2", "", "Used to value unfulfilled demand (UDV)", M01, "CAST AS DECIMAL(10,2)"),
            ("RecommendedRetailPriceUSD", "DECIMAL(10,2)", "SCD2", "", "= Fact_Sales.UnitRetailPriceUSD on 100% of sales (verified)", M01, "CAST AS DECIMAL(10,2)"),
            ("ProductStatus", "VARCHAR", "SCD2", "", "All 'Active' in source", M01, "Trim"),
            ("EffectiveFromDate", "DATE", "SCD2 housekeeping", "", "First version = source EffectiveFromDate", M01, "CAST AS DATE; later versions = change date"),
            ("EffectiveToDate", "DATE", "SCD2 housekeeping", "", "9999-12-31 for the current version", SYS, "Set when a newer version arrives"),
            ("IsCurrent", "BOOLEAN", "SCD2 housekeeping", "", "", SYS, "TRUE for latest version"),
         ]),
    dict(name="Dim_Pharmacy", kind="Conformed, SCD1",
         pk="PharmacyKey (INTEGER surrogate; -1 = Unknown)", nk="PharmacyID (VARCHAR)", source=S05,
         note="60 pharmacies; name, GLN, type, city and state are functionally dependent on PharmacyID (verified: 1 value each). CustomerSegment / PaymentMethod were REMOVED: they vary per sale (every pharmacy has all 5 segments) → Junk_SalesProfile.",
         attrs=[
            ("PharmacyKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "Sequence"),
            ("PharmacyID", "VARCHAR", "SCD0", "", "Natural key; hospital pharmacies PHR001–PHR012 = 06.HospitalPharmacyID", S05, "Trim"),
            ("PharmacyGLN", "VARCHAR(13)", "SCD1", "", "Leading zeros kept", S05, "No transformation"),
            ("PharmacyName", "VARCHAR", "SCD1", "Level 5: Pharmacy (under Dim_Location)", "", S05, "Trim"),
            ("PharmacyType", "VARCHAR", "SCD1", "", "Chain / Independent / Hospital Pharmacy. Facility type, NOT the sales channel", S05, "Trim"),
            ("LocationKey", "INTEGER", "SCD1", "", "FK → Dim_Location (outrigger)", S05, "Lookup on (PharmacyCity, PharmacyState)"),
         ]),
    dict(name="Dim_Hospital", kind="Conformed, SCD2 (capacity & occupancy)",
         pk="HospitalKey (INTEGER surrogate, per version; -1 = Not a hospital / Unknown)", nk="HospitalID (VARCHAR)", source=H06,
         note="12 hospitals. In the supplied 36 months every attribute has exactly 1 value per hospital, so SCD2 is a no-change case today; the generator emits capacity/occupancy changes to demonstrate it. Member -1 'Not a hospital' is used by the 390,808 sales rows of retail / e-commerce pharmacies.",
         attrs=[
            ("HospitalKey", "INTEGER", "SCD0", "", "Surrogate key (per version)", SYS, "Sequence"),
            ("HospitalID", "VARCHAR", "SCD0", "", "Natural key", H06, "Trim"),
            ("HospitalPharmacyID", "VARCHAR", "SCD1", "", "Its pharmacy = Dim_Pharmacy.PharmacyID (12/12 match)", H06, "Trim"),
            ("HospitalGLN", "VARCHAR(13)", "SCD1", "", "Leading zeros kept", H06, "No transformation"),
            ("HospitalName", "VARCHAR", "SCD1", "Level 5: Hospital (under Dim_Location)", "", H06, "Trim"),
            ("HospitalType", "VARCHAR", "SCD1", "", "", H06, "Trim"),
            ("TraumaLevel", "VARCHAR", "SCD1", "", "NULL for 6 of 12 hospitals", H06, "NULL → 'Not designated'"),
            ("LicensedBeds", "INTEGER", "SCD2", "", "Capacity can change", H06, "CAST AS INTEGER"),
            ("ICUBeds", "INTEGER", "SCD2", "", "Capacity can change", H06, "CAST AS INTEGER"),
            ("AverageOccupancyRatePct", "DECIMAL(5,2)", "SCD2", "", "Best SCD2 candidate (changes with demand)", H06, "CAST AS DECIMAL(5,2)"),
            ("CatchmentPopulation", "INTEGER", "SCD1", "", "", H06, "CAST AS INTEGER"),
            ("LocationKey", "INTEGER", "SCD1", "", "FK → Dim_Location (outrigger)", H06, "Lookup on (City, State)"),
            ("EffectiveFromDate", "DATE", "SCD2 housekeeping", "", "First version = 2023-01-01", SYS, "Change date for later versions"),
            ("EffectiveToDate", "DATE", "SCD2 housekeeping", "", "9999-12-31 for current", SYS, "Set when superseded"),
            ("IsCurrent", "BOOLEAN", "SCD2 housekeeping", "", "", SYS, "TRUE for latest version"),
         ]),
    dict(name="Dim_Location", kind="Outrigger (shared by Dim_Pharmacy and Dim_Hospital)",
         pk="LocationKey (INTEGER surrogate; -1 = Unknown)", nk="City + State (+ CountryCode)", source=f"{S05} + {H06}",
         note="18 locations: all 12 hospital cities are a subset of the 18 pharmacy cities. 8 of 12 hospital pharmacies sit in a different city than their hospital, so the two LocationKeys can differ. Region added to answer 'geographic regions'.",
         attrs=[
            ("LocationKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "Sequence over the distinct union"),
            ("City", "VARCHAR", "SCD1", "Level 4: City", "From 05.PharmacyCity ∪ 06.City", f"{S05}.PharmacyCity / {H06}.City", "Trim; dedupe across both files"),
            ("State", "VARCHAR(2)", "SCD1", "Level 3: State", "From 05.PharmacyState ∪ 06.State", f"{S05}.PharmacyState / {H06}.State", "Trim; upper-case"),
            ("Region", "VARCHAR", "SCD1", "Level 2: Region", "US Census region (Northeast / Midwest / South / West)", SYS, "Derived from State via static mapping"),
            ("CountryCode", "VARCHAR(2)", "SCD1", "Level 1: Country", "Only 'US' today", f"{S05} / {H06}", "Trim; upper-case"),
         ]),
]

OTHER_DIMS = [
    dict(name="Junk_SalesProfile", type="Junk", pk="SalesProfileKey (INTEGER; -1 = Unknown)",
         nk="Combination of all attributes below",
         note="Low-cardinality per-transaction flags/codes that would otherwise bloat Fact_Sales or be wrongly put in Dim_Pharmacy. 2,216 distinct combinations observed in 500,000 sales (loaded as observed, new combos appended).",
         attrs=[
            ("SalesProfileKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "Sequence over distinct combinations"),
            ("ChannelGroup", "VARCHAR", "SCD0", "", "DERIVED: Retail 305,048 · Hospital 109,192 · E-commerce 85,760", S05, "IF SalesChannel='Ecommerce' → 'E-commerce'; ELIF PharmacyType='Hospital Pharmacy' → 'Hospital'; ELSE 'Retail'"),
            ("SalesChannel", "VARCHAR", "SCD0", "", "Source has only 2 values: Physical Pharmacy / Ecommerce", S05, "Trim"),
            ("CustomerSegment", "VARCHAR", "SCD0", "", "5 values; varies per sale", S05, "Trim"),
            ("PayerType", "VARCHAR", "SCD0", "", "4 values", S05, "Trim"),
            ("PaymentMethod", "VARCHAR", "SCD0", "", "4 values", S05, "Trim"),
            ("PromotionCode", "VARCHAR", "SCD0", "", "84% of sales have no promotion", S05, "NULL → 'NONE'"),
            ("PrescriptionRequiredFlag", "BOOLEAN", "SCD0", "", "", S05, "Y/N → TRUE/FALSE"),
            ("ReturnFlag", "BOOLEAN", "SCD0", "", "5,972 returns (1.19%)", S05, "Y/N → TRUE/FALSE"),
            ("SaleStatus", "VARCHAR", "SCD0", "", "Completed / Partially returned", S05, "Trim"),
            ("EcommerceDeliveryStatus", "VARCHAR", "SCD0", "", "Delivered / Returned to sender / Not applicable", S05, "Trim"),
         ]),
    dict(name="Junk_DemandStatus", type="Junk", pk="DemandStatusKey (INTEGER; -1 = Unknown)",
         nk="MedicationRequestStatus + FormularyStatus",
         note="Status codes of the monthly hospital record (at most 6 combinations).",
         attrs=[
            ("DemandStatusKey", "INTEGER", "SCD0", "", "Surrogate key", SYS, "Sequence over distinct combinations"),
            ("MedicationRequestStatus", "VARCHAR", "SCD0", "", "Completed / Partially fulfilled (83 rows)", H06, "Trim"),
            ("FormularyStatus", "VARCHAR", "SCD0", "", "Formulary / Restricted / Non-formulary exception (fixed per hospital × medicine)", H06, "Trim"),
         ]),
    dict(name="Dim_Date roles", type="Role-Playing", pk="DateKey", nk="FullDate",
         note="One physical Dim_Date, four roles implemented as DuckDB views. Each view renames only DateKey → <Role>DateKey and FullDate → <Role>FullDate (e.g. SalesDateKey, SalesFullDate); all other attributes (YearMonth, YearQuarter, …) keep their names.",
         attrs=[
            ("Dim_SalesDate", "view", "SCD0", "", "Fact_Sales.SalesDateKey ← SalesDate (2023-01-30 … 2025-12-31)", S05, "CREATE VIEW Dim_SalesDate AS SELECT DateKey AS SalesDateKey, FullDate AS SalesFullDate, * EXCLUDE (DateKey, FullDate) FROM Dim_Date"),
            ("Dim_DeliveryDate", "view", "SCD0", "", "Fact_Sales.DeliveryDateKey ← PharmacyDeliveryDate (2023-01-27 … 2025-12-31)", S05, "View over Dim_Date"),
            ("Dim_ExpiryDate", "view", "SCD0", "", "Fact_Sales.ExpiryDateKey ← BatchExpiryDate (2025-01-10 … 2028-12-05)", S05, "View over Dim_Date"),
            ("Dim_DemandMonth", "view", "SCD0", "", "Fact_HospitalDemand.DemandMonthKey ← DemandMonth (month-start row)", H06, "View over Dim_Date"),
         ]),
    dict(name="Dim_Location", type="Outrigger", pk="LocationKey", nk="City + State",
         note="Secondary dimension referenced by Dim_Pharmacy and Dim_Hospital (not by the facts). Kept as an outrigger so both share one conformed geography; flattening City/State into each dimension is the alternative if query joins become a concern.",
         attrs=[]),
    dict(name="Bridge tables", type="Bridge Table (none needed)", pk="—", nk="—",
         note="No many-to-many relationship exists in Phase 1 (each sale has one medicine, one pharmacy, at most one hospital). Revisit in Phase 3 (a shipment carries several batches).",
         attrs=[]),
]

# fact column tuple: (name, type, fk, measure_type, degenerate, source, comment, transform)
FACTS = [
    dict(name="Fact_Sales", grain="One row per sales transaction (one medicine, one pharmacy, one timestamp), identified by SalesTransactionID",
         type="Transactional. (An accumulating snapshot of order → delivery → sale is not needed in Phase 1: order/delivery are carried as degenerate IDs and the DeliveryDateKey role.)",
         pk="SalesTransactionID (degenerate; verified unique across 500,000 rows). The FK combination is NOT unique: (PharmacyID, MedicineID, SalesDate) has 237,738 duplicates.",
         part="DuckDB has no declarative partitions: rows are appended ORDER BY SalesDateKey so min/max zone maps prune by date. Summary table agg_sales_month (YearMonth × MedicineKey × SalesProfileKey × PharmacyKey) serves the dashboards. Optional Hive-partitioned Parquet export by Year/Month.",
         idx="No clustered index in DuckDB (that is SQL Server wording). PRIMARY KEY on SalesTransactionID (ART index) for idempotent incremental loads; date-ordered inserts give zone-map pruning.",
         cols=[
            ("SalesDateKey", "INTEGER", "Y", "Non", "N", f"{S05}.SalesDate", "Role: Dim_SalesDate", "date → YYYYMMDD; NULL → -1"),
            ("DeliveryDateKey", "INTEGER", "Y", "Non", "N", f"{S05}.PharmacyDeliveryDate", "Role: Dim_DeliveryDate", "date → YYYYMMDD; NULL → -1"),
            ("ExpiryDateKey", "INTEGER", "Y", "Non", "N", f"{S05}.BatchExpiryDate", "Role: Dim_ExpiryDate", "date → YYYYMMDD; NULL → -1"),
            ("MedicineKey", "INTEGER", "Y", "Non", "N", f"{S05}.MedicineID", "SCD2 version valid on SalesDate", "Lookup MedicineID AND SalesDate BETWEEN EffectiveFrom AND EffectiveTo"),
            ("PharmacyKey", "INTEGER", "Y", "Non", "N", f"{S05}.PharmacyID", "", "Lookup on PharmacyID"),
            ("HospitalKey", "INTEGER", "Y", "Non", "N", f"{S05}.HospitalID", "NULL on 390,808 retail/e-com rows → -1 'Not a hospital'", "Lookup HospitalID (version valid on SalesDate); NULL → -1"),
            ("SalesProfileKey", "INTEGER", "Y", "Non", "N", f"{S05}.(SalesChannel, PharmacyType, CustomerSegment, …)", "Junk_SalesProfile", "Lookup on full attribute combination"),
            ("SalesTransactionID", "VARCHAR", "N", "Non", "Y", f"{S05}.SalesTransactionID", "PK / lineage", "Trim"),
            ("PharmacyOrderID", "VARCHAR", "N", "Non", "Y", f"{S05}.PharmacyOrderID", "Order number", "Trim"),
            ("PharmacyDeliveryID", "VARCHAR", "N", "Non", "Y", f"{S05}.PharmacyDeliveryID", "Replenishment delivery (traceability)", "Trim"),
            ("PrescriptionID", "VARCHAR", "N", "Non", "Y", f"{S05}.PrescriptionID", "NULL for OTC", "Trim"),
            ("WarehouseLotID", "VARCHAR", "N", "Non", "Y", f"{S05}.WarehouseLotID", "Kept for Phase 3 traceability / constellation", "Trim"),
            ("ProductionBatchID", "VARCHAR", "N", "Non", "Y", f"{S05}.ProductionBatchID", "Kept for Phase 3 traceability / constellation", "Trim"),
            ("QuantitySoldPacks", "INTEGER", "N", "Fully Additive", "N", f"{S05}.QuantitySoldPacks", "Packs sold", "CAST AS INTEGER; must be > 0"),
            ("GrossSalesAmountUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.GrossSalesAmountUSD", "= UnitRetailPrice × Qty (100% verified)", "CAST"),
            ("DiscountAmountUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.DiscountAmountUSD", "1.11% of gross", "CAST"),
            ("NetSalesAmountUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.NetSalesAmountUSD", "REVENUE = Gross − Discount (100% verified)", "CAST"),
            ("SalesTaxUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.SalesTaxUSD", "≈6% of net; excluded from revenue", "CAST"),
            ("CostOfGoodsSoldUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.CostOfGoodsSoldUSD", "", "CAST"),
            ("GrossMarginUSD", "DECIMAL(12,2)", "N", "Fully Additive", "N", f"{S05}.GrossMarginUSD", "= Net − COGS (100% verified; NOT Gross − COGS)", "CAST"),
            ("ReturnedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{S05}.ReturnedQuantityPacks", "Returns are NOT netted out of NetSales in the source", "CAST; 0 when ReturnFlag = N"),
            ("UnitRetailPriceUSD", "DECIMAL(10,2)", "N", "Non-Additive", "N", f"{S05}.UnitRetailPriceUSD", "Price snapshot at sale; never SUM", "CAST; must be > 0"),
            ("DaysToExpiryAtSale", "INTEGER", "N", "Non-Additive", "N", f"{S05}.DaysToExpiryAtSale", "9 … 1,075 days; use AVG/MIN", "CAST"),
         ],
         derived=[
            ("Gross Margin %", "SUM(GrossMarginUSD) / SUM(NetSalesAmountUSD)", "Dashboard 2"),
            ("Channel Revenue Share", "SUM(NetSalesAmountUSD) per ChannelGroup / total", "Dashboard 2"),
            ("Discount Rate", "SUM(DiscountAmountUSD) / SUM(GrossSalesAmountUSD)", "Discount erosion"),
            ("Return Rate", "SUM(ReturnedQuantityPacks) / SUM(QuantitySoldPacks)", ""),
            ("Sales Velocity", "SUM(QuantitySoldPacks) / days in period", "Dashboard 3 fast vs slow movers"),
            ("Sales Growth MoM / YoY", "SUM(NetSales) by YearMonth vs LAG(1) / LAG(12)", "Needs Dim_Date.YearMonth"),
         ]),
    dict(name="Fact_HospitalDemand", grain="One row per hospital × medicine × month (dense: 12 × 63 × 36 = 27,216 rows, no duplicates, verified)",
         type="Periodic Snapshot (monthly). No factless fact needed: every hospital × medicine × month row exists, so 'no demand' is an explicit 0, not a missing row.",
         pk="(DemandMonthKey, HospitalKey, MedicineKey). HospitalDemandRecordID kept as a degenerate lineage key (also unique).",
         part="Appended ORDER BY DemandMonthKey (zone-map pruning). Summary table agg_demand_month_disease (YearMonth × DiseaseCategory × HospitalKey).",
         idx="PRIMARY KEY on (DemandMonthKey, HospitalKey, MedicineKey) (ART) for idempotent loads; no clustered index in DuckDB.",
         cols=[
            ("DemandMonthKey", "INTEGER", "Y", "Non", "N", f"{H06}.DemandMonth", "Role: Dim_DemandMonth (month-start row)", "Already 'YYYY-MM-01' → CAST AS DATE → YYYYMMDD (do NOT append '-01')"),
            ("HospitalKey", "INTEGER", "Y", "Non", "N", f"{H06}.HospitalID", "SCD2 version valid in the month", "Lookup HospitalID AND MonthStart BETWEEN EffectiveFrom AND EffectiveTo"),
            ("MedicineKey", "INTEGER", "Y", "Non", "N", f"{H06}.MedicineID", "SCD2 version valid in the month", "Lookup as above"),
            ("PharmacyKey", "INTEGER", "Y", "Non", "N", f"{H06}.HospitalPharmacyID", "Hospital pharmacy → conformed with Fact_Sales", "Lookup Dim_Pharmacy.PharmacyID = HospitalPharmacyID"),
            ("DemandStatusKey", "INTEGER", "Y", "Non", "N", f"{H06}.(MedicationRequestStatus, FormularyStatus)", "Junk_DemandStatus", "Lookup on combination"),
            ("HospitalDemandRecordID", "VARCHAR", "N", "Non", "Y", f"{H06}.HospitalDemandRecordID", "Lineage", "Trim"),
            ("ForecastDemandPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ForecastDemandPacks", "", "CAST; ≥ 0"),
            ("RequestedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.RequestedQuantityPacks", "Requested ≥ Forecast in 100% of rows", "CAST; ≥ 0"),
            ("ApprovedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ApprovedQuantityPacks", "Approved ≤ Requested in 100%", "CAST; ≥ 0"),
            ("ReceivedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ReceivedQuantityPacks", "Needed for Demand Fulfillment Ratio", "CAST; ≥ 0"),
            ("EmergencyRequestQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.EmergencyRequestQuantityPacks", "", "CAST; ≥ 0"),
            ("DispensedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.DispensedQuantityPacks", "Used in the stock balance identity", "CAST; ≥ 0"),
            ("ConsumedQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.ConsumedQuantityPacks", "ACTUAL hospital consumption (dashboard 1)", "CAST; ≥ 0"),
            ("WastageQuantityPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.WastageQuantityPacks", "", "CAST; ≥ 0"),
            ("UnfulfilledDemandPacks", "INTEGER", "N", "Fully Additive", "N", f"{H06}.UnfulfilledDemandPacks", "Load as given (≠ Requested − Received). Sparse: > 0 in 83 rows, 2,563 packs", "CAST; ≥ 0"),
            ("StockoutDays", "SMALLINT", "N", "Fully Additive", "N", f"{H06}.StockoutDays", "Days in the month: additive over time too (was mislabelled semi-additive)", "CAST; 0 … days in month"),
            ("EstimatedDiseaseCases", "INTEGER", "N", "Fully Additive", "N", f"{H06}.EstimatedDiseaseCases", "Per-medicine estimate (varies within disease)", "CAST"),
            ("DiseaseRelatedAdmissions", "INTEGER", "N", "Fully Additive", "N", f"{H06}.DiseaseRelatedAdmissions", "", "CAST"),
            ("OutpatientEncounters", "INTEGER", "N", "Fully Additive", "N", f"{H06}.OutpatientEncounters", "", "CAST"),
            ("OpeningStockPacks", "INTEGER", "N", "Semi-Additive", "N", f"{H06}.OpeningStockPacks", "Sum across hospitals/medicines; take FIRST over time", "CAST; = previous month closing (100% verified)"),
            ("ClosingStockPacks", "INTEGER", "N", "Semi-Additive", "N", f"{H06}.ClosingStockPacks", "Sum across hospitals/medicines; take LAST/AVG over time", "CAST; = Opening + Received − Dispensed − Wastage (100% verified)"),
            ("ServiceLevelPct", "DECIMAL(5,2)", "N", "Non-Additive", "N", f"{H06}.ServiceLevelPct", "Ratio: recompute or weight, never SUM", "CAST"),
            ("AverageLeadTimeDays", "DECIMAL(6,2)", "N", "Non-Additive", "N", f"{H06}.AverageLeadTimeDays", "Use AVG", "CAST"),
            ("DemandTrendIndex", "DECIMAL(6,3)", "N", "Non-Additive", "N", f"{H06}.DemandTrendIndex", "Index: use AVG", "CAST"),
         ],
         derived=[
            ("Forecast-to-Consumption Ratio", "SUM(ConsumedQuantityPacks) / SUM(ForecastDemandPacks)", "Dashboard 1"),
            ("Forecast Accuracy (MAPE)", "AVG(|Consumed − Forecast| / Forecast) at hospital × medicine × month", "Dashboard 1"),
            ("Demand Fulfillment Ratio (DFR)", "SUM(ReceivedQuantityPacks) / SUM(RequestedQuantityPacks)", "KPI"),
            ("Unfulfilled Demand Value (UDV)", "SUM(UnfulfilledDemandPacks × Dim_Medicine.WholesalePriceUSD of the version valid in the month)", "Dashboard 1 / KPI"),
            ("Stockout Rate", "SUM(StockoutDays) / SUM(days in month)", "Replaces the undefined 'Stockout Impact Index'"),
            ("⚠ Do not add", "06 consumption + 05 hospital-pharmacy sales: same hospitals → double count. Hospital 'actual' = ConsumedQuantityPacks", "05 hospital sales cover only ~22% of hospital × medicine × month cells"),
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
        src_file = c[5].split(".")[0]
        if c[2] == "Y" or c[4] == "Y":
            rows.append((src_file, f["name"], c[5].split(".", 1)[1] + (" → " + c[0] if c[2] == "Y" else ""), "", ("FK lookup. " if c[2] == "Y" else "Degenerate dimension. ") + c[6]))
        else:
            rows.append((src_file, f["name"], "", c[5].split(".", 1)[1], f"{c[3]}. {c[6]}"))
rows.append((SYS, "Dim_Date", "Calendar 2023-01-01 … 2029-12-31", "", "Generated, not derived from source minimum dates"))
EXCLUDED = [
    (M01, "— (Phase 2/3)", "InternalSKU, StorageMin/MaxTempC, MaxHumidityPct, ShelfLifeMonths, MinimumRemainingShelfLifeDays, PrimarySupplierID, PrimaryPlantID, ManufacturingLeadTimeDays, StandardBatchSizePacks, SafetyStockDays, ReorderReviewCycleDays, SourceSystem", "", "Not needed for Sales & Demand; added to Dim_Medicine in Phase 2/3 (inventory, cold chain)"),
    (S05, "— (excluded)", "GTIN14, GenericName, DiseaseCategory (redundant with Dim_Medicine); SalesTimestampUTC; SourceWarehouseID, DeliveryQuantityPacks, DeliveryOTIFFlag; SourceSystem", "", "Redundant or Phase 2/3 scope (warehouse, delivery performance)"),
    (H06, "— (excluded)", "GTIN14, GenericName, DiseaseCategory, ICD10Category (redundant with Dim_Medicine); SourceSystem", "", "Redundant with conformed Dim_Medicine"),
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
tr_title("Data validation & quarantine rules (applied ODS → Silver; failing rows go to silver.quarantine_* with a reason code)")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action on failure", "Comments"])
RULES = [
    ("UnitRetailPriceUSD > 0", S05, "Validity", "Quarantine row", "Spec Phase 1 rule 'price > 0'. 0 violations today"),
    ("QuantitySoldPacks > 0", S05, "Validity", "Quarantine row", "0 violations today"),
    ("SalesDate is a valid date ≥ 2023-01-01 and ≤ load date", S05, "Validity", "Quarantine row", "Spec rule 'valid dates'"),
    ("MedicineID not null AND exists in Dim_Medicine", f"{S05}, {H06}", "Referential", "Quarantine row", "Spec rule 'non-null SKU IDs'. 0 violations today"),
    ("PharmacyID not null", S05, "Completeness", "Quarantine row", ""),
    ("SalesTransactionID unique", S05, "Uniqueness", "Keep first, drop duplicates", "Protects incremental loads"),
    ("Gross − Discount = Net and Net − COGS = Margin (±0.01)", S05, "Consistency", "Flag (warn), keep row", "Holds on 100% of rows today"),
    ("ReturnedQuantityPacks ≤ QuantitySoldPacks; > 0 only if ReturnFlag = Y", S05, "Consistency", "Flag (warn)", ""),
    ("(HospitalID, MedicineID, DemandMonth) unique", H06, "Uniqueness", "Keep latest, drop duplicates", "0 duplicates today"),
    ("DemandMonth is the 1st of a month", H06, "Validity", "Quarantine row", ""),
    ("All quantities ≥ 0; Approved ≤ Requested", H06, "Validity", "Quarantine row", "Holds on 100% today"),
    ("Closing = Opening + Received − Dispensed − Wastage", H06, "Consistency", "Flag (warn)", "Holds on 100% today"),
]
for i, rule in enumerate(RULES, 1):
    tr_row([i, *rule])
r += 1
tr_title("Surrogate keys, unknown members and SCD loading rules")
tr_header(["Sno", "Rule", "Applies to", "Type", "Action", "Comments"])
KEYS = [
    ("Integer surrogate keys from a sequence; natural keys kept as attributes", "All dimensions", "Keys", "Generate on insert", ""),
    ("Unknown member row with key -1 in every dimension", "All dimensions", "Keys", "Insert once at initial load", "Facts never hold NULL foreign keys"),
    ("SCD2: compare tracked attributes by natural key; on change expire current row (EffectiveToDate = change date − 1, IsCurrent = FALSE) and insert a new version", "Dim_Medicine, Dim_Hospital", "SCD2", "Run before fact loads", "SCD1 attributes are overwritten on all versions"),
    ("Fact FK picks the version valid on the event date (SalesDate / DemandMonth BETWEEN EffectiveFromDate AND EffectiveToDate)", "Fact_Sales, Fact_HospitalDemand", "SCD2 lookup", "Lookup", ""),
    ("05.HospitalID NULL → HospitalKey -1 'Not a hospital'", "Fact_Sales", "Unknown member", "Map", "390,808 of 500,000 rows"),
    ("06.HospitalPharmacyID → Dim_Pharmacy.PharmacyID", "Fact_HospitalDemand", "Conformance", "Lookup", "12/12 match; links both facts through Dim_Pharmacy"),
    ("Junk keys: insert unseen attribute combinations, then look up on the full combination", "Junk_SalesProfile, Junk_DemandStatus", "Junk", "Upsert then lookup", ""),
    ("Date keys = CAST(strftime(date,'%Y%m%d') AS INTEGER); NULL → -1", "All date FKs", "Keys", "Compute", ""),
    ("Y/N flags → BOOLEAN; trim all strings; NULL PromotionCode → 'NONE'; NULL TraumaLevel → 'Not designated'", "Silver", "Cleansing", "Transform", ""),
    ("Column names: source names kept as-is (PascalCase, no dots)", "All", "Naming", "—", "Replaces renames like 'Dosage.For' / 'Administration.Rou' (dots are invalid identifiers in DuckDB, truncated names)"),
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
put(ss, "A2", "Fact constellation for Phase 1. Diagram source: docs/diagrams/phase1_sdi_star_schema.svg (PNG embedded below).", "row")
ss.merge_cells("A2:J2")
put(ss, "A4", "Star Schema Image", "ss_hdr"); ss.merge_cells("A4:J4")
img = XLImage(PNG)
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
    ("For each month, disease category and state: what is the hospital forecast-to-consumption ratio, and how much demand went unfulfilled (packs and USD value)?",
     "Dashboard 1 + KPIs DFR / UDV. Fact_HospitalDemand ⋈ Dim_Date (DemandMonth role) ⋈ Dim_Medicine (version valid in month: DiseaseCategory, WholesalePriceUSD) ⋈ Dim_Hospital ⋈ Dim_Location (State, Region). "
     "Measures SUM(Consumed)/SUM(Forecast), SUM(Unfulfilled), SUM(Unfulfilled × WholesalePrice). Directly answers Business.Req OLAP requirement 1."),
    ("What are net revenue, gross margin and gross margin % by channel group (Retail / Hospital / E-commerce) per quarter, and how is each channel's revenue share shifting?",
     "Dashboard 2 + KPIs Gross Margin %, Channel Revenue Share. Fact_Sales ⋈ Junk_SalesProfile (ChannelGroup, derived in Silver from SalesChannel × PharmacyType) ⋈ Dim_Date (SalesDate role: YearQuarter). "
     "Measures SUM(NetSalesAmountUSD), SUM(GrossMarginUSD), ratio at query time. Answers requirement 2."),
    ("Which 10 medicines sell fastest and which 10 slowest (packs per day) over the last 12 months, with their therapeutic class and cold-chain flag?",
     "Dashboard 3 + KPI Sales Velocity. Fact_Sales ⋈ Dim_Medicine (TherapeuticClass, DiseaseCategory, ColdChainFlag) ⋈ Dim_Date (SalesDate role). "
     "RANK() OVER (ORDER BY SUM(QuantitySoldPacks)/days). Note: 63 medicines across 49 classes, so ranking is overall with class as an attribute/filter, not per class. Answers requirement 3."),
]
r = 6
for i, (q, proof) in enumerate(QUERIES, 1):
    put(ss, f"L{r}", i, "row"); put(ss, f"M{r}", q, "row"); put(ss, f"N{r}", proof, "row"); ss[f"O{r}"]._style = copy(S["row"])
    ss.merge_cells(f"N{r}:O{r}"); ss.row_dimensions[r].height = 120; r += 1
r += 1
put(ss, f"L{r}", "SQL (DuckDB, gold.duckdb)", "ss_hdr"); ss.merge_cells(f"L{r}:O{r}"); r += 1
SQL = [
    """-- Q1 Forecast vs consumption + unfulfilled demand
SELECT d.YearMonth, m.DiseaseCategory, l.State,
       SUM(f.ConsumedQuantityPacks)::DOUBLE / NULLIF(SUM(f.ForecastDemandPacks),0) AS forecast_to_consumption,
       SUM(f.UnfulfilledDemandPacks)                       AS unfulfilled_packs,
       SUM(f.UnfulfilledDemandPacks * m.WholesalePriceUSD) AS unfulfilled_value_usd
FROM Fact_HospitalDemand f
JOIN Dim_DemandMonth d ON d.DemandMonthKey = f.DemandMonthKey
JOIN Dim_Medicine   m ON m.MedicineKey    = f.MedicineKey
JOIN Dim_Hospital   h ON h.HospitalKey    = f.HospitalKey
JOIN Dim_Location   l ON l.LocationKey    = h.LocationKey
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;""",
    """-- Q2 Channel revenue split & gross margin %
SELECT d.YearQuarter, j.ChannelGroup,
       SUM(f.NetSalesAmountUSD) AS net_revenue,
       SUM(f.GrossMarginUSD)    AS gross_margin,
       SUM(f.GrossMarginUSD) / NULLIF(SUM(f.NetSalesAmountUSD),0) AS gross_margin_pct,
       SUM(f.NetSalesAmountUSD) / SUM(SUM(f.NetSalesAmountUSD)) OVER (PARTITION BY d.YearQuarter) AS revenue_share
FROM Fact_Sales f
JOIN Junk_SalesProfile j ON j.SalesProfileKey = f.SalesProfileKey
JOIN Dim_SalesDate     d ON d.SalesDateKey    = f.SalesDateKey
GROUP BY 1, 2 ORDER BY 1, 2;""",
    """-- Q3 Top-10 fast / slow movers (last 12 months)
WITH v AS (
  SELECT m.GenericName, m.TherapeuticClass, m.ColdChainFlag,
         SUM(f.QuantitySoldPacks) / 365.0 AS packs_per_day
  FROM Fact_Sales f
  JOIN Dim_Medicine  m ON m.MedicineKey  = f.MedicineKey
  JOIN Dim_SalesDate d ON d.SalesDateKey = f.SalesDateKey
  WHERE d.SalesFullDate > (SELECT MAX(d2.SalesFullDate) FROM Fact_Sales x
                            JOIN Dim_SalesDate d2 ON d2.SalesDateKey = x.SalesDateKey) - INTERVAL 12 MONTH
  GROUP BY 1, 2, 3),
r AS (
  SELECT *, RANK() OVER (ORDER BY packs_per_day DESC) AS fast_rank,
            RANK() OVER (ORDER BY packs_per_day ASC)  AS slow_rank
  FROM v)
SELECT * FROM r WHERE fast_rank <= 10 OR slow_rank <= 10 ORDER BY fast_rank;""",
]
for sql in SQL:
    put(ss, f"L{r}", sql, "row"); ss.merge_cells(f"L{r}:O{r}")
    ss[f"L{r}"].font = Font(name="Consolas", size=9)
    ss.row_dimensions[r].height = 15 * (sql.count("\n") + 1); r += 1
r += 1
put(ss, f"L{r}", "Bus matrix (conformed dimensions × facts)", "ss_hdr"); ss.merge_cells(f"L{r}:O{r}"); r += 1
put(ss, f"L{r}", "", "hdr"); put(ss, f"M{r}", "Dimension", "hdr"); put(ss, f"N{r}", "Fact_Sales", "hdr"); put(ss, f"O{r}", "Fact_HospitalDemand", "hdr"); r += 1
BUS = [("Dim_Date", "✔ Sales, Delivery, Expiry roles", "✔ DemandMonth role"), ("Dim_Medicine", "✔ (SCD2 on SalesDate)", "✔ (SCD2 in month)"),
       ("Dim_Hospital", "✔ (-1 for non-hospital sales)", "✔"), ("Dim_Pharmacy", "✔", "✔ (hospital pharmacy)"),
       ("Dim_Location", "via Dim_Pharmacy (outrigger)", "via Dim_Hospital (outrigger)"), ("Junk_SalesProfile", "✔", "—"), ("Junk_DemandStatus", "—", "✔")]
for i, (dname, a, b) in enumerate(BUS, 1):
    put(ss, f"L{r}", i, "row"); put(ss, f"M{r}", dname, "row"); put(ss, f"N{r}", a, "row"); put(ss, f"O{r}", b, "row"); r += 1
ss.column_dimensions["L"].width = 6; ss.column_dimensions["M"].width = 48; ss.column_dimensions["N"].width = 48; ss.column_dimensions["O"].width = 48

wb.save(OUT)
print("saved", OUT, "| OLTP.XRay rows:", last - 4, "| table ref:", ox.tables["Table223"].ref)
