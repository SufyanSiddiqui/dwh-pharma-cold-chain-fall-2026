# Phase 1 design review: Mudassir's template → `SDI.Excel.xlsx`

| | |
|---|---|
| **Reviewed** | `DAWH.DWH.Template.Updated.xlsx` (commit `e60feb4`, "Phase 1 Template by Mudassir"), kept **unchanged** in the repo root |
| **Result** | `SDI.Excel.xlsx` (fixed copy) + star schema `docs/diagrams/phase1_sdi_star_schema.svg/.png` |
| **Method** | Cell-by-cell x-ray. Three independent reviewers (template/spec compliance, correctness against the real CSVs, dimensional modelling and dashboard coverage) produced 61 findings, deduplicated to the 37 gaps below. Every data claim was checked with pandas on the full source files. |
| **Date** | 2026-11-14 |

## Summary

| Severity | Gaps | Fixed | Partly fixed (team action) |
|---|---|---|---|
| Blocker | 3 | 3 | 0 |
| High | 16 | 15 | 1 |
| Medium | 14 | 13 | 1 |
| Low | 4 | 4 | 0 |
| **Total** | **37** | **35** | **2** |

**What Mudassir's version got right and was kept:**
- the business domain, business process, stakeholders and the reason for the DWH;
- two facts with the correct grains (transaction / hospital × medicine × month) and fact types (transactional / periodic snapshot);
- Dim_Location as a shared outrigger;
- the intent of SCD2 on hospital capacity;
- YYYYMMDD date keys and the three dimensions per fact.

The fixes build on that structure. They do not replace it.

**Biggest issues:**
- The Star.Schema sheet was empty.
- The fact transformation section had been overwritten.
- The two fact tables had no names.
- Most measure names did not exist in the data.
- Per-sale attributes (CustomerSegment, PaymentMethod) were placed in Dim_Pharmacy.
- Dashboard 2 (channel split) could not be built, and neither could the unfulfilled-demand dashboard: there was no channel, no UnfulfilledDemandPacks and no sales-to-hospital link.

**How the fixed workbook is built:** one definition per column generates OLTP.XRay, Transform.OLTP, Dim.Tables and Fact.Table, so names and types cannot drift between sheets again.

---

## Gap register

Location = sheet and cells in Mudassir's file. "Fixed in" = where to look in `SDI.Excel.xlsx`.

### Blockers

| # | Location | Gap | Evidence | Fix (in `SDI.Excel.xlsx`) | Status |
|---|---|---|---|---|---|
| G01 | Star.Schema A5:H40, L6:O8 | No star schema image and no 3 dimensional queries (the template's Step 6). | The sheet is identical to the blank template. | Embedded constellation diagram. Three queries mapped to the 3 spec dashboards, each with a proof. DuckDB SQL for each. Bus matrix. | ✅ Fixed |
| G02 | Fact.Table B2, B22 | Neither fact table has a name. | Cells empty (the label merge A2:H2 swallowed the value cell). | `Fact_Sales`, `Fact_HospitalDemand` | ✅ Fixed |
| G03 | Transform.OLTP A20:F31 | The template's **fact** transformation section was overwritten by dimension rows, so no fact transformations were specified. | The template has the "…Facts to be exported into the Fact Table" header at row 20. | Section restored, with 47 fact-column rows: source column, type, key lookups, casts, NULL handling. | ✅ Fixed |

### High

| # | Location | Gap | Evidence | Fix | Status |
|---|---|---|---|---|---|
| G04 | Fact.Table B13:B17; OLTP.XRay E30:E34 | Measures `QuantitySold, Revenue, Cost, Margin, Discount` do not exist in the CSV, and "Revenue" is ambiguous (gross or net?). | Real columns: QuantitySoldPacks, GrossSalesAmountUSD, NetSalesAmountUSD, … Verified on 500,000 rows: Gross − Discount = Net and Net − COGS = Margin (100%). Gross − COGS = Margin holds on only 84%. | Exact source names. **Revenue = NetSalesAmountUSD**, GrossMarginUSD = Net − COGS. Every column states its source (file.column). | ✅ Fixed |
| G05 | Fact.Table (Fact_Sales) | Missing measures: GrossSales, NetSales, SalesTax, ReturnedQuantityPacks. Price and days-to-expiry are not modelled. | 05 header; 5,972 partial returns. | Added, all fully additive. UnitRetailPriceUSD and DaysToExpiryAtSale added as **non-additive**. | ✅ Fixed |
| G06 | Fact.Table B9:B12 | Only 3 FKs. No HospitalKey, junk key or role-playing dates. Degenerate IDs (order, delivery, prescription, lot, batch) dropped. | Needed by dashboards 1–2 and later traceability. | Added SalesDateKey / DeliveryDateKey / ExpiryDateKey, HospitalKey, SalesProfileKey, plus 5 degenerate IDs. | ✅ Fixed |
| G07 | (absent) | `SalesChannel` is not captured anywhere, so the Retail / Hospital / E-commerce split (dashboard 2) is impossible. | SalesChannel has only **2** values (Physical 414,240 / Ecommerce 85,760). Hospital is a PharmacyType (109,192 rows). | Derived **ChannelGroup** (Retail 305,048 · Hospital 109,192 · E-commerce 85,760), with the rule documented in Transform.OLTP and Junk_SalesProfile. | ✅ Fixed |
| G08 | Dim.Tables A58:C59; Transform.OLTP B18:B19 | CustomerSegment and PaymentMethod are in **Dim_Pharmacy**, but they are per-sale attributes. PayerType is missing. | Every one of the 60 pharmacies has all 5 segments and 3–4 payment methods. | Removed from Dim_Pharmacy and moved to **Junk_SalesProfile** (2,216 observed combinations), with PayerType, PromotionCode, flags and statuses. | ✅ Fixed |
| G09 | Dim.Tables A76:G90 | "Other Dimension Types" section left blank. The spec requires junk and role-playing dimensions. | Spec: "cater for … SCD, junk dimensions, role playing dimensions, types of fact tables". | Filled: Junk_SalesProfile, Junk_DemandStatus, Dim_Date roles, Dim_Location outrigger, and Bridge = none (with a reason). | ✅ Fixed |
| G10 | Fact.Table, Dim.Tables | No role-playing date; delivery and expiry dates dropped. | 05 has PharmacyDeliveryDate and BatchExpiryDate. | Dim_Date plays 4 roles (Sales, Delivery, Expiry, DemandMonth) as views. | ✅ Fixed |
| G11 | Fact.Table B33:B37 | Fact_HospitalDemand has 5 of 16 numeric columns. **UnfulfilledDemandPacks** (dashboard 1, KPI "UDV") is missing, as are Received (needed for DFR), Dispensed, Wastage, Emergency, stock levels and service level. | 06 header. UnfulfilledDemandPacks ≠ Requested − Received (matches only 0.3%), so it must be loaded as given. | All added, with correct additivity. | ✅ Fixed |
| G12 | Fact.Table E37 | StockoutDays labelled semi-additive. It is days in a month, so it is **fully additive**. The real semi-additive measures (stock levels) are missing. | Opening(t) = Closing(t−1) and Closing = Opening + Received − Dispensed − Wastage on 100% of rows. | StockoutDays → Fully Additive. Opening/ClosingStockPacks added as **Semi-Additive**. | ✅ Fixed |
| G13 | Dim.Tables A36:A46; OLTP.XRay E17:E19 | ICD10Category dropped. Prices listed as "facts" and then lost. ColdChainFlag, PrescriptionClass, ATCCode and ProductStatus missing. No SCD2 on medicine. | Retail price = sale price on 100% of rows, 1 value per medicine, so it is an attribute. Dashboard 3 needs ColdChainFlag. | All added. Prices and status are **SCD2**, with EffectiveFrom/To/IsCurrent. | ✅ Fixed |
| G14 | Dim.Tables, Fact.Table | No link between the two facts, so forecast vs actual cannot drill across. | 06.HospitalPharmacyID = 05.PharmacyID (12/12). 05.HospitalID is set only on hospital-pharmacy rows. | HospitalKey on Fact_Sales (−1 = not a hospital). HospitalPharmacyID in Dim_Hospital. PharmacyKey on Fact_HospitalDemand. Conformed via Dim_Hospital and Dim_Pharmacy. | ✅ Fixed |
| G15 | Transform.OLTP E5:E25 vs Dim.Tables | Renames ("Med.Name", "Dosage.For", "Administration.Rou") contradict Dim.Tables. Names with dots are invalid identifiers in DuckDB, two are truncated, and PharmacyType → "Channel.Type" is misleading. | Cross-sheet comparison. | One naming convention: source names kept (PascalCase, no dots). Generated from one definition. | ✅ Fixed |
| G16 | OLTP.XRay D25:D26, D52:D53 | 05 location columns written as City/State. | 05 has PharmacyCity and PharmacyState; only 06 has City and State. | Exact names per file. | ✅ Fixed |
| G17 | Transform.OLTP E30 | "Append '-01' to DemandMonth" would produce `2023-01-01-01`. | DemandMonth is already `YYYY-MM-01` (36 values, length 10). | CAST AS DATE. | ✅ Fixed |
| G18 | OLTP.XRay F50 | The calendar was "bounded by the minimum SalesDate" (2023-01-30), so January 2023 demand rows (2023-01-01) would fail their FK. Expiry dates go to 2029. | 06 starts 2023-01-01. BatchExpiryDate max is 2029-01-05. | Generated calendar **2023-01-01 → 2029-12-31**, with an Unknown row. | ✅ Fixed |
| G19 | Business.Req.XRay C7 | Named case studies (Pfizer, Novartis, McKesson) with specific figures (25%, 99%) and no source. | Not verifiable from any source. | Rewritten as illustrative patterns with the figures removed. **TEAM TODO:** add cited case studies (URL and year). | ⚠️ Partly: needs citations |

### Medium

| # | Location | Gap | Evidence | Fix | Status |
|---|---|---|---|---|---|
| G20 | Dim.Tables C71:C72 | SCD2 declared with no EffectiveFrom/To/IsCurrent and no version-lookup rule. | Every hospital attribute has 1 value over 36 months. | Housekeeping columns, load and lookup rules added. A note says the generator must emit changes to demonstrate SCD2. | ✅ Fixed |
| G21 | Dim.Tables A65:A72, A21:A23 | Dim_Hospital lacks TraumaLevel, AverageOccupancyRatePct, CatchmentPopulation and HospitalPharmacyID. Dim_Location lacks Country and Region, although the requirements ask for "geographic regions". | 06 header. TraumaLevel is NULL for 6 hospitals. | Added (NULL → 'Not designated'). Region = US Census region, giving the hierarchy Country › Region › State › City. | ✅ Fixed |
| G22 | Dim.Tables A2:A12 | Table named "DimDate" (inconsistent). DayOfMonth missing (although Transform promises it), along with YearMonth, MonthStartDate, IsWeekend and WeekOfYear. Hierarchy written inconsistently. | Transform.OLTP E29 promises "Day". | Renamed Dim_Date, with 15 attributes. YearMonth is the conformed month grain. Hierarchy Year › Quarter › Month › Date. | ✅ Fixed |
| G23 | Fact.Table B5, B25 | Fact_Sales PK given as "composite of FKs + ID". Fact_HospitalDemand's grain key not declared. | (PharmacyID, MedicineID, SalesDate) has **237,738 duplicates**. SalesTransactionID is unique. 06 has 0 duplicates on (hospital, medicine, month). | PK = SalesTransactionID. Composite (DemandMonthKey, HospitalKey, MedicineKey). | ✅ Fixed |
| G24 | Fact.Table B6:B7, B26:B27 | "Clustered index" and "partition by" wording assumes SQL Server; DuckDB has neither. | Target engine is DuckDB (`gold.duckdb`). | Date-ordered inserts (zone maps), PK/ART index, summary tables, optional Parquet partitioning. | ✅ Fixed |
| G25 | Fact.Table B4, B24 | Fact types not justified. No warning that 05 and 06 overlap. | Hospital-pharmacy sales and 06 consumption describe the same hospitals. | Type justifications (why no accumulating or factless fact). A "do not add 05 + 06" warning. | ✅ Fixed |
| G26 | Transform.OLTP (whole) | No validation rules, although the spec's Phase 1 asks for price > 0, valid dates and non-null SKU. | Spec Phase 1 DE tasks. | 12 validation and quarantine rules (all hold on today's data). | ✅ Fixed |
| G27 | Transform.OLTP | No surrogate-key, unknown-member or NULL-HospitalID rules. | 390,808 sales rows have no HospitalID. | 10 key and SCD rules (−1 members, SCD2 load, version lookup, junk upsert). | ✅ Fixed |
| G28 | Business.Req.XRay C6 | Unsourced "2–4 weeks" statistic. "Real-time" claim, but Phase 1 is batch/monthly. No competitor named. | 06 grain is monthly. | Qualitative, matches the data grain. **TEAM TODO:** name 1–2 cited competitors. | ⚠️ Partly: needs names/citations |
| G29 | Business.Req.XRay C9 | "Prescription realization" and "rebates" can't be computed from this data. Safety stock belongs to Phase 2. | There is no prescriptions-issued or rebate column. | Rewritten as computable items. Safety stock moved to Phase 2. | ✅ Fixed |
| G30 | Business.Req.XRay C10 | "Stockout Impact Index" is undefined and not standard. No formulas. MAPE and channel share missing. | Template asks for standard KPI names. | 9 KPIs with formulas and source columns. Stockout Rate replaces the undefined index. | ✅ Fixed |
| G31 | OLTP.XRay C2 | Leftover template text ("…so that I can receive a bonus"), and it claims inventory is in scope. | Identical to the blank template. | Same reason as Business.Req C11. | ✅ Fixed |
| G35 | Fact.Table (comments) | Data caveats not recorded. | Unfulfilled demand is > 0 in only **83 rows** (2,563 packs). Hospital-pharmacy sales cover only ~22% of hospital × medicine × month cells. | Recorded in the column comments and derived-measure warnings. | ✅ Fixed |
| G36 | (absent) | "Fast vs slow mover" never defined. Top-10 *per class* is impossible. | 63 medicines across 49 classes. | Q3 defines velocity = packs per day over the last 12 months, ranked overall with class as an attribute. | ✅ Fixed |

### Low

| # | Location | Gap | Fix | Status |
|---|---|---|---|---|
| G32 | OLTP.XRay B:C | Target table filled only on the first row of each block. Facts not mapped to a fact table. Prices in the facts column. | Every row names its source file and target table. Facts mapped. Excluded columns listed with reasons. | ✅ Fixed |
| G33 | Dim.Tables / Fact.Table types | No lengths or precision. GTIN/GLN leading zeros at risk. | VARCHAR(14) / VARCHAR(13) noted as "never cast to integer". DECIMAL precisions set. | ✅ Fixed |
| G34 | Fact.Table G9:G11 | The "OLTP Source Table" column holds dimension names. | `file.column` for every row. | ✅ Fixed |
| G37 | (data) | Sales are heavily skewed: 82,764 rows on 2025-01-01 and 27,985 on 2024-01-01, vs ~1,900 per day normally. | Recorded as a data-quality observation in `DWH Project.md` §3. | ✅ Recorded |

---

## Open items for the team

1. **G19 / G28: citations.** Replace the illustrative case studies and competitor text in Business.Req.XRay C6–C7 with real, cited examples (URL and year), or keep them explicitly labelled as illustrative.
2. **Outrigger vs flattening.** Dim_Location is kept as an outrigger (Mudassir's choice), which demonstrates the concept. Flattening City/State into Dim_Pharmacy and Dim_Hospital is the alternative if dashboard queries need fewer joins.
3. **SCD2 needs the generator.** The source has one version of every medicine and hospital. The data generator must emit price, status and capacity changes so SCD2 is visible in the demo.
4. **Sparse unfulfilled demand.** Only 83 non-zero rows exist. Dashboard 1 will look sparse unless the generator produces more stockout scenarios. That decision belongs in the oversampling report.

---

## Verification of the fixed workbook (2026-11-16)

- Every source column cited in Fact.Table and Transform.OLTP exists in the named CSV. Fact column names are identical in Fact.Table and Transform.OLTP (Fact_Sales 23, Fact_HospitalDemand 24). No leftover template text.
- Report statistics reproduced from the full data: 237,738 duplicate (PharmacyID, MedicineID, SalesDate); 390,808 NULL HospitalID; 83 unfulfilled rows / 2,563 packs; 82,764 rows on 2025-01-01.
- Excel integrity: table object `Table223` resized to `A4:F106`, with header names unchanged.
- **Not yet executed:** the Star.Schema DuckDB SQL. DuckDB wasn't available on the authoring machine, so run the queries on the laptop once Gold is built.

**Regenerating:** `python3 scripts/design/build_phase1_sdi_xlsx.py` (needs openpyxl) writes `SDI.Excel.xlsx` at the repo root. The workbook and the diagram are produced by `scripts/design/build_phase1_sdi_xlsx.py` and `scripts/design/build_phase1_star_schema_svg.py`. If you edit `SDI.Excel.xlsx` by hand, the script no longer reflects it; either keep editing by hand from then on, or change the script and rebuild.
