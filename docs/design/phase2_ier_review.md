# Phase 2 (IER) design workbook: review and corrections

**Files**
- [IER.Excel.BI_P2.Original.xlsx](../../IER.Excel.BI_P2.Original.xlsx): Mudassir's workbook, unchanged.
- [IER.Excel.BI_P2.xlsx](../../IER.Excel.BI_P2.xlsx): the corrected workbook. Only cell text was changed. Sheets, formatting, merged cells and row layout are the same, so you can open both side by side.

**How it was checked:** every sheet was compared with the real source files (`data/source/01` to `04`, loaded with pandas) and with the Phase 1 Gold schema (`sql/gold/sdi/ddl/01_create_gold_sdi.sql`).

**Overall:** the design itself is good: business X-ray, three facts, conformed dimensions, KPI contracts and BI plan. The main problem was that many column names don't exist in the source files, so the SQL would not run and some KPIs could not be calculated. Those are fixed in the new workbook. If Phase 2 is already built on your laptop, check whether your Silver layer renames the source columns. If it doesn't, it will fail on the real CSVs.

## 1. Column names that do not exist in the source

These names were used across OLTP.XRay, Transform.OLTP, Fact.Table, Star.Schema and BI.Dynamics.

| File | Name in the original workbook | Real source column / fix |
|---|---|---|
| 04 | OpeningStockPacks, ClosingStockPacks | `OpeningQuantityPacks`, `ClosingQuantityPacks` |
| 04 | ReservedStockPacks, AvailableStockPacks | `ReservedQuantityPacks`, `AvailableQuantityPacks` (+ `QuarantineQuantityPacks`) |
| 04 | ReceiptsPacks, IssuesPacks | `ReceivedQuantityPacks`, `ShippedQuantityPacks` |
| 04 | AdjustmentsPacks | `AdjustmentQuantityPacks` (can be negative) |
| 04 | ExpiredQuarantinedPacks | `ExpiredQuantityPacks` + `DamagedQuantityPacks` (quarantine is a stock bucket, not a flow) |
| 04 | DaysRemainingShelfLife | `DaysToExpiry` |
| 04 | SafetyStockPacks, ReorderPointPacks, MaxStockThresholdPacks | **Not in the source.** Now derived in Silver (section 2) |
| 04 | DaysOfSupply | **Not in the source.** Now derived in Silver (section 2) |
| 04 | HoldingCostUSD | **Not in the source.** Replaced by Inventory Value at Cost = Closing × UnitManufacturingCostUSD |
| 04 | FEFOEligibleFlag, FEFOFollowedFlag | Only `FEFOComplianceFlag` (Y/N) exists |
| 04 | LotReceiptDate | Not in the source. Derived as the lot's first `SnapshotDate` (its "Receive and putaway" day) |
| 04 | WarehouseType, WarehouseCity/State | Not in 04. City/state come from 03 `DestinationCity/State`; type dropped |
| 04 | ColdStorageCapacityPallets, AmbientCapacityPallets | Not in the source. Only `WarehouseTotalCapacityPacks` exists |
| 02 | ProductionStartDate / ProductionCompletionDate | `ActualStartDate` / `ActualCompletionDate` |
| 02 | ProducedQuantityPacks, QCPassedQuantityPacks | `ActualQuantityPacks`, `ReleasedQuantityPacks` |
| 02 | QCResult | `QualityTestStatus` |
| 02 | BatchManufacturingCostUSD, UnitProductionCostUSD | `TotalManufacturingCostUSD`, `CostPerReleasedPackUSD` |
| 02 | BatchExpiryDate | `ExpiryDate` |
| 03 | LineNo | `ShipmentLineNumber` |
| 03 | ActualShipDate, ExpectedDeliveryDate | `DispatchDate`, `PromisedDeliveryDate` |
| 03 | DeliveredQuantityPacks, DamagedInTransitPacks | `ReceivedQuantityPacks`, `DamagedQuantityPacks` (+ `ShortQuantityPacks`) |
| 03 | DeliveryOTIFFlag, ColdChainCompliantFlag | `OTIFFlag`; closest is `TemperatureExcursionFlag` (inverse) |
| 03 | VehicleID, ScheduledShipDate, BatchExpiryDate | Not in 03. Dropped (expiry is reachable through `ProductionBatchID`) |
| 02/03 | FacilityName, GMPComplianceStatus, plant city/state, supplier names | Not in the source (see section 3) |

## 2. Stock thresholds and days of supply are now derived

04 has no safety stock, reorder point, max stock or days of supply, so the stockout/overstock KPIs had nothing to read. They are now calculated in Silver for each **warehouse × medicine × day** (a "position"):

- `avg` = 28-day average of the daily total `ShippedQuantityPacks` (days without rows count as 0)
- `SafetyStockPacks` = `SafetyStockDays` × avg
- `ReorderPointPacks` = avg × (`ManufacturingLeadTimeDays` + `SafetyStockDays`)
- `MaxStockPacks` = ReorderPoint + avg × `ReorderReviewCycleDays`
- `DaysOfSupply` = position closing stock ÷ avg
- `StockStatusFlag`: Stockout (closing = 0) / Low Stock - Stockout Risk (≤ safety) / Overstock (> max) / Normal

On the seed data this gives 0.6% stockout, 25.7% low stock, 57.6% overstock and 16.1% normal positions. That matches the guide's problem: some warehouses run short while others hold excess.

Because these are position-level values repeated on each lot row, they are marked **Non-Additive** (use MAX per position, never SUM). Stockout Risk % and Overstock % now count positions, not lots. The old lot-level comparison compared one lot against the whole medicine's threshold.

## 3. Model changes

| Area | Original | Corrected | Why |
|---|---|---|---|
| `dim_plant_supplier` | Plants + suppliers with name, role, GMP status, location | **`dim_plant`**: PlantID, PlantName, PlantGLN (4 plants) | Only plant ID, name and GLN exist (03). Suppliers appear only as `PrimarySupplierID` on dim_medicine, which no fact uses |
| `dim_warehouse` | SCD2 on pallet capacities | **SCD1**: ID, name, GLN, LocationKey, `WarehouseTotalCapacityPacks` | The pallet columns don't exist, and capacity never changes in the source, so SCD2 would never trigger |
| `dim_medicine` | 12 new columns; SafetyStockDays/ReorderReviewCycleDays in the SCD2 hash | New columns added with `ALTER TABLE ADD COLUMN`, all **SCD1**; the SCD2 hash stays as in Phase 1 | Changing the hash would create a fake new version of every medicine on the first run |
| `junk_inventory_status` | StockStatus, ExpiryBucket, FEFOEligible, FEFOFollowed | StockStatus, ExpiryBucket, `FEFOComplianceFlag`, `InventoryStatus` (max 200 rows) | Uses real columns |
| `junk_batch_delivery_profile` | One junk shared by both facts with "Not Applicable" filler | **`junk_batch_quality`** (02) + **`junk_shipment_profile`** (03) | Each fact carries only its own flags. `ShipmentStatus` dropped because it is always "Delivered" |
| `fact_manufacturing_batch` | Transactional | **Accumulating snapshot** with order, planned/actual start, completion, QC sample, release and expiry date keys; upsert on ManufacturingOrderID | Matches the project plan (`DWH Project.md`); the milestone dates are in 02 |
| `fact_warehouse_inventory` | PK on 4 keys including WarehouseKey | PK `InventorySnapshotID`; (SnapshotDateKey, WarehouseLotID) unique; adds `InboundShipmentID/LineNumber` | A lot belongs to one warehouse and medicine; the shipment link connects lots to deliveries |
| Role-playing dates | 6 new views | Reuse Phase 1 `dim_expiry_date` and `dim_delivery_date`; add snapshot, lot receipt, production and dispatch views | Phase 1 already created two of them; three roles on the Fact sheet weren't in the view list |
| `dim_location` | Plants and warehouses | Warehouses only, from 03; same State → Region mapping as Phase 1 | The source has no plant location |

## 4. KPI and rule fixes

| Item | Original | Corrected |
|---|---|---|
| FEFO Compliance % | Uses FEFOEligible/Followed flags | Shipped packs on `FEFOComplianceFlag = Y` ÷ all shipped packs (96.4% on seed data) |
| Wastage Rate % | Expired ÷ SUM(Opening + Receipts) | (Expired + Damaged) ÷ (Shipped + Expired + Damaged). The old version added opening stock across days, which double-counts a semi-additive measure |
| Batch Yield % | Released ÷ Planned | Released ÷ Actual, same as the source `YieldPct` |
| Rule "QCPassed + Rejected = Produced" | Quarantine | **Warning only.** It fails on 19 of 561 batches (all 14 "Conditional pass" and 5 "Failed"), which are valid records |
| Rule "Delivered + Damaged ≤ Shipped" | | Received + Damaged + Short = Shipped (holds on 100% of lines) |
| Rule "Safety ≤ ReorderPoint ≤ Max" | | Replaced by Available + Reserved + Quarantine = Closing (holds on 100%); the thresholds are now true by construction |
| Stock balance rule | Opening + Receipts − Issues + Adjustments − Expired | Adds transfers in/out and damaged (holds on 100% of rows) |
| Q3 SQL | `COALESCE(OTIF, 100.0)` and alias `do` | Months with no deliveries stay NULL instead of showing a fake 100%; alias renamed (`DO` is a SQL keyword) |
| Q1 SQL | Lot-level counts | Position-level counts using `StockStatusFlag` |

## 5. Wording that couldn't be verified

- Case studies: the percentages (Cardinal Health 28%, Sanofi 35%/14%, AmerisourceBergen 99.2%) had no sources, so they were removed and the descriptions kept. **Add a source link for each before submission.**
- "As implemented in gold.duckdb", "(implemented)", "tested across two incremental refreshes" and "~8-12 ms to <3 ms" were reworded as things to confirm or measure, because nothing for Phase 2 is in the repo yet. If you have already run them, put your real numbers and evidence back.
- The example title "64% concentrated in Cold-Chain" was replaced. Only 3 of 63 medicines are cold-chain (about 3% of snapshot rows), so that number is unlikely.

## 6. Checked and correct in the original

- 63 medicines, 7 disease categories, 49 therapeutic classes, 561 batches, 897 shipments / 999 lines, 112,184 snapshots, 6 warehouses, 4 plants.
- `dim_date` 2,558 rows, and every expiry date falls inside it.
- No duplicate snapshot grain; every lot belongs to exactly one warehouse; 100% of lot → shipment → batch links resolve.
- Expiry buckets, the 4 headline KPIs, the dashboard layout and the filters are sound.

## 7. Still to do

- [ ] Paste the **star schema diagram** (Star.Schema): the workbook contains no images.
- [ ] Paste the **reference dashboards, KPI tree and hand-drawn wireframe** (BI.Dynamics).
- [ ] Add sources for the case studies.
- [ ] Extend the generator to produce 02/03/04 data for the two required refreshes (it only produces 01/05/06 today).
- [ ] Note: OTIF is 89% on the seed data against the 96% target, so that card will start red. That's intended; it is a real issue to show.

Separate fix on the same branch: the `generate_batch` DAG now fails after 10 minutes instead of hanging forever when the laptop runs out of memory.
