# DWH Project: Pharma Cold Chain DWH + BI Pipeline

> Design and decisions document for the Data Analytics & Warehousing course project (Fall 2026, 30% + bonus).
> Spec: `Pharma_Cold_Chain_DAWH_BI_Project_Plan.docx`. Dataset guide: `data/source/Pharma Supply Chain Dataset Guide and Relationship Mapping.docx` (comes with the dataset).
> Setup and running: [README.md](README.md). Code and data-flow map: [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md).
> Last updated: 2026-12-27

---

## 1. What we built

An **Airflow-orchestrated data engineering pipeline** feeding a **data warehouse and BI dashboards** for a pharmaceutical cold supply chain.

- **Three data marts**, one per phase, each with its own Power BI dashboard: Sales & Demand Intelligence (SDI), Inventory, Expiry & Replenishment (IER), Traceability & Cold-Chain Integrity (TCI).
- A **fact constellation** (bonus phase, IIC) that uses all three marts to **solve the inventory management problem**: one daily position per warehouse × medicine with a recommended action.
- The system **looks live**: a generator adds one new month of source data per run, and the warehouse and dashboards refresh without reloading history. Each mart was refreshed at least twice (report screenshots: March and April 2026; demo videos: May and June 2026).
- The DWH is **append-only and historical**. Each layer processes only new batches; re-running changes nothing.
- **Three Grafana dashboards** monitor the pipeline: batch ingestion, storage and staging, analytical query layer.

We follow a **Medallion architecture** (Bronze → Silver → Gold) and map every spec layer onto it (§4).

---

## 2. Status

| Milestone | Deadline | Scope | Status |
|---|---|---|---|
| Phase 1, M1 | 11 Nov 2026 | SDI mart up to the query layer | Done |
| Phase 1, M2 | 25 Nov 2026 | Full SDI pipeline + BI + 2 refreshes | Done (Power BI `SDI_Final.pbix`) |
| Phase 2 | 5 Dec 2026 | IER mart + BI + 2 refreshes | Done |
| Phase 3 | 14 Dec 2026 | TCI mart + BI + 2 refreshes | Done |
| Phase 4 (bonus) | Not stated in the spec | Fact constellation + master DAG | Done |

Open: the demo videos for Phase 1 BI and Phases 2 to 4 (links go in the README).

---

## 3. Source data (verified)

All files are in `data/source/`. The same 7 tables also come as sheets inside `Pharma_Supply_Chain_Source_Data.xlsx`.

| File | Grain | PK | Key FKs | Rows | Date range (verified) |
|---|---|---|---|---|---|
| `01_master_data.csv` | 1 medicine SKU | `MedicineID` | PrimarySupplierID, PrimaryPlantID | 63 | EffectiveFromDate = 2023-01-01 (single version) |
| `02_manufacturing_data.csv` | 1 production batch / mfg order | `ManufacturingOrderID` | MedicineID, GTIN14, PlantID | 561 | Orders 2023-01-01 → 2025-12-20 (completion to 2026-01-14) |
| `03_manufacturer_delivery_data.csv` | 1 shipment line | `ShipmentID + ShipmentLineNumber` | ProductionBatchID, MedicineID, DestinationWarehouseID | 999 (897 shipments) | Dispatch 2023-01-22 → 2026-01-26; delivered up to 2026-01-27 |
| `04_warehouse_data.csv` | 1 warehouse lot per day | `InventorySnapshotID` | WarehouseLotID, InboundShipmentID+LineNumber, ProductionBatchID, MedicineID | 112,184 | 2023-01-23 → 2025-12-31 |
| `05_pharmacy_sales_data.csv` | 1 sales transaction | `SalesTransactionID` | PharmacyDeliveryID, WarehouseLotID, ProductionBatchID, MedicineID | 500,000 | 2023-01-30 → 2025-12-31 |
| `06_hospital_demand_data.csv` | 1 hospital × medicine × month | `HospitalDemandRecordID` | HospitalID, HospitalPharmacyID, MedicineID | 27,216 | 2023-01 → 2025-12 |
| `07_iot_streaming_data.csv` | 1 sensor reading | `SensorReadingID` | ShipmentID **or** WarehouseID (+StorageZoneID) | 293,425 | 2023-01-01 → 2025-12-31 23:30 UTC |

**Lineage chain (the backbone of traceability):**
`Medicine → ManufacturingOrder/ProductionBatch → ShipmentLine → WarehouseLot (daily snapshots) → PharmacyDelivery → SalesTransaction`, with IoT readings attached to either a Shipment or a Warehouse/StorageZone.

**The dataset guide's normalized OLTP model** (useful for Silver):
MEDICINE · MANUFACTURING_BATCH · SHIPMENT, SHIPMENT_LINE · WAREHOUSE, WAREHOUSE_LOT, INVENTORY_SNAPSHOT · PHARMACY, PHARMACY_DELIVERY, PHARMACY_SALE · HOSPITAL, HOSPITAL_DEMAND · IOT_READING

**Data quirks to plan for**
- The source files are **denormalized**. Warehouse, pharmacy, hospital and carrier attributes repeat on every row, so Silver must split out entities.
- IoT rows are **polymorphic**. Shipment readings have ShipmentID/SSCC18 and warehouse readings have WarehouseID/StorageZoneID; the other pair is null. The data has `LateArrivalFlag` and `DataLatencySeconds`, so late-arriving facts must be handled.
- Manufacturing and delivery dates **spill into Jan 2026**, but warehouse snapshots (04) end on 2025-12-31, so late shipments have no snapshots. Batch `ExpiryDate` runs to **2029-01-05**, so Dim_Date (with expiry as a role-playing date) must span **2023-01-01 → 2029-12-31** at minimum.
- **Scale:** 63 medicines (7 disease categories × 9), 6 regional warehouses (84 storage zones), 12 hospitals.
- **IoT zones do not conform to warehouse zones.** IoT has 24 (Warehouse, Zone) pairs, and only 14 exist in 04. The 10 `WH001–WH005-COLD-01/02` zones appear only in IoT. In 04, all 12 cold (2–8 °C) zones are in WH006. That leaves ~87.7k IoT warehouse readings orphaned at zone level. → `dim_storage_zone` = union of 04 + 07 zones with unknown-member handling, and warehouse thermal exposure joins at WarehouseID + StorageCondition, not lot level.
- **IoT thresholds are per storage condition, not per medicine.** IoT has no MedicineID/batch. `StorageMinTempC/MaxTempC` take only two pairs, (2, 8) and (15, 25). `TemperatureBreachFlag` matches "outside the row's own min/max" exactly (verified). Medicine/batch attribution is possible **only via ShipmentID → 03 lines**, and a shipment can carry several batches.
- **IoT cadence:** warehouse loggers read every **3 h**; shipment loggers every **30 or 60 min**. "Minutes out of range" is an estimate (breach readings × interval).
- **No vehicle entity anywhere.** `DeviceType`/`AssetType` map 1:1 to Shipment vs WarehouseZone. Shipment DeviceIDs are **one per shipment** (not reusable assets). 03 has only CarrierID, TransportMode (Road / Air / Refrigerated road) and SealNumber.
- **SalesChannel has only 2 values** (Physical Pharmacy 414k, Ecommerce 86k). "Hospital" is a `PharmacyType` (109k rows, the only rows with HospitalID). The 3-way Retail / Hospital / E-com split must be derived in Silver.
- **05 and 06 overlap.** All 05 hospital-pharmacy sales belong to 06's 12 hospital pharmacies, so "sales + hospital consumption" double-counts. 06 has **no warehouse or batch key**, so warehouse-level demand comes from 05 (`SourceWarehouseID`) only.
- **Precomputed flags exist** (04: StockoutFlag, NearExpiryFlag, FEFOComplianceFlag, DaysToExpiry; 06: StockoutDays, ServiceLevelPct, AverageLeadTimeDays). For each one, decide whether to use it or recompute, and test that computed values match the flag.
- **Sales dates are heavily skewed:** 82,764 rows on 2025-01-01 and 27,985 on 2024-01-01, against ~1,900 rows per day normally, and only 3 rows in January 2023. Dashboards by day will show spikes on those dates; the report should mention it.
- The master data has **one version only**. To *demonstrate* SCD Type 2 (price changes, product status), the generator must emit changed master records.
- Two Excel sheet names have **trailing spaces** (`"01_master_data "`, `"05_pharmacy_sales_data "`), so the code must strip them.
- The Excel source is huge (the sales sheet is about **920 MB of uncompressed XML**), so parsing it with pandas/openpyxl is impractical. The historical load uses the CSVs (see §5).

---


---

## 4. Architecture: spec layers → our layers

**Postgres is the source side (ODS). All three Medallion layers live in DuckDB, one file per layer. Power BI reads Parquet exports of Gold.**

![Architecture](docs/diagrams/architecture.svg)

*Diagram source: `docs/diagrams/architecture.svg` (hand-written SVG). PNG for reports and slides: `docs/diagrams/architecture.png`.*

| Spec layer | Our layer | Tech / location | What lives there |
|---|---|---|---|
| Data Oversampling | **Landing zone** | `generate_batch` DAG → `data/landing/batch/` | One `.xlsx` per source per generated month |
| Data Ingestion (API + file watcher) + Storage & Staging | **Source / ODS** | watchdog + FastAPI → **Postgres** `pharma_dwh.ods` | Raw rows as ingested, with `_batch_id`, `_source_file`, `_ingested_at`. Append-only. |
| (Medallion) | **Bronze** | DuckDB `warehouse/bronze.duckdb` | Immutable, incremental history of what was extracted from the ODS, one table per source |
| Transformation (cleansing) | **Silver** | DuckDB `warehouse/silver.duckdb` | Typed, validated, deduplicated, normalized entities; derived stock positions; rejected rows in `quarantine_rows`, warnings in `dq_warnings` |
| Transformation & Dimensional Modeling | **Gold** | DuckDB `warehouse/gold.duckdb` | Conformed dimensions, three star schemas, the fact constellation |
| Analytical Query & Optimization | **Gold (serving)** | DuckDB `gold.duckdb` | Summary tables, date-ordered facts, the query library per mart |
| BI | **Consumption** | Power BI Desktop (Parquet in `warehouse/parquet/<mart>/`) + Grafana (Postgres `observability`) | Four mart dashboards + three DE dashboards |

**Why this split**
- **Each engine does what it is good at.** Postgres (row store, many writers) absorbs small writes from the watcher and API; DuckDB (columnar) runs the large transformations.
- **One SQL dialect** for the whole Medallion pipeline.
- **A realistic story:** an operational source system feeding an analytics platform.
- **The spec is met:** ingested data is stored in an RDBMS (Postgres) as the ODS, and the marts are in DuckDB.

**Mechanics and rules**
- **ODS → Bronze is incremental by ingestion batch** (`_batch_id`). DuckDB's `metadata.extracted_batches` ledger commits with the copied rows; Postgres `observability.ods_extract_log` mirrors the status.
- **Bronze → Silver is incremental by extracted batch**, in one DuckDB transaction with its ledger. Re-running a batch is a no-op.
- **SQL first.** Python only opens connections, binds batch IDs and runs the SQL files in `sql/`.
- **The raw data exists twice (ODS and Bronze) on purpose.** The ODS is the operational, mutable copy; Bronze is the immutable record of what the warehouse received and when.
- **One file per layer** keeps BI and pipeline writes apart and makes the storage per layer visible (Grafana DE 2).
- **Single-writer rule:** every task that writes a DuckDB file runs in the **`duckdb_writer` pool (1 slot)**. A layer reads the previous one with `ATTACH … (READ_ONLY)`.
- **Resource caps:** every DuckDB connection sets `memory_limit` / `threads` from `DUCKDB_MEMORY_LIMIT` / `DUCKDB_THREADS` (default 2GB / 2).
- **Power BI never opens DuckDB.** Each Gold DAG exports its mart's views to Parquet (written under a temporary name, then swapped in). Power BI does not lock Parquet files, so the DAGs can refresh the data while a dashboard is open. Route: [docs/design/powerbi_parquet_route.md](docs/design/powerbi_parquet_route.md).

---

## 5. Data engineering pillars: how each is met

| Pillar (spec weight) | How we meet it | Where |
|---|---|---|
| Oversampling (2%) | `generate_batch` writes all 7 sources for one month. It replays the same month of 2025 one year later, with the year added to every ID, so referential integrity holds (batch → shipment → lot → snapshot → sale, readings on the same zones and shipments). The master file adds price changes, so SCD2 gets new versions. | `src/pharma_dwh/generator/`, `airflow/dags/generation/` |
| Batch ingestion (2%) | watchdog watches `data/landing/batch/`, posts each finished `.xlsx` to the FastAPI `/ingest` endpoint, which validates headers and appends to the ODS; files move to `data/archive/` or `data/rejected/`. Each load is logged in `observability.batch_load_log` (Grafana DE 1). The historical load uses the CSVs (`seed_ods`); the source xlsx is too large to parse. | `src/pharma_dwh/ingestion/` |
| Streaming ingestion (2%) | IoT readings (07) arrive with each month's files and are processed as micro-batches by the 5-minute `phase1_ods_bronze_silver` DAG, which handles duplicates and late readings (`LateArrivalFlag`). There is no separate message broker or streaming dashboard; DE 1 shows the IoT loads. | `sql/silver/transform/07_transform_iot_reading.sql` |
| Storage & staging (2%) | Validation rules in Silver (prices > 0, valid dates, non-null keys, FK existence, quantities ≥ 0, breach flags against the reading's own limits); failing rows go to quarantine with a reason code. Row counts, MB per layer and date coverage are recorded after every Gold run (Grafana DE 2). | `sql/silver/`, `observability.storage_snapshot` |
| Transformation & modeling (2.5%) | Three star schemas and a constellation with SCD1 and SCD2 dimensions, junk dimensions, role-playing dates, degenerate keys, and transaction, periodic-snapshot and accumulating-snapshot facts. Gold checks fail the run on any bad row. | `sql/gold/`, `src/pharma_dwh/gold/` |
| Query & optimization (2%) | Three queries per mart, each in a star-schema and a summary-table version, timed by Airflow into `observability.query_log` (Grafana DE 3). All run well under one second. Facts are appended in date order so DuckDB skips row groups. | `sql/gold/<mart>/queries/`, `sql/gold/optimization/` |
| BI (10%) | Four Power BI dashboards, each with a business question, KPI cards against targets, a trend, ranked charts and a drill-down page, refreshed twice on camera. Designed against the instructor's dashboard rubric. | `bi/powerbi/`, the phase reports |

---

## 6. The marts as built

Full designs (Business.Req.XRay → Star.Schema, BI.Dynamics) are in the root workbooks; each phase report has the schema, KPIs, dashboard, refresh evidence and assumptions.

| Phase | Business question | Facts | Main dimensions | Workbook / report |
|---|---|---|---|---|
| 1 SDI | Is demand being met, by channel and medicine? | `fact_sales` (transaction), `fact_hospital_demand` (monthly snapshot) | `dim_medicine` (SCD2), `dim_hospital` (SCD2), `dim_pharmacy`, `dim_location`, `dim_date`, `junk_sales_profile`, `junk_demand_status` | `SDI.Excel.xlsx`, Phase 1 reports |
| 2 IER | Where will we run short or let stock expire, and is replenishment keeping up? | `fact_warehouse_inventory` (daily snapshot), `fact_manufacturer_delivery` (transaction), `fact_manufacturing_batch` (accumulating) | `dim_warehouse`, `dim_plant`, shared `dim_medicine` and `dim_date`, 3 junk dimensions | `IER.Excel.xlsx`, Phase 2 report |
| 3 TCI | Where is the cold chain breaking, which lots did it touch, which carriers miss? | `fact_iot_reading` (transaction), `fact_thermal_exposure_hourly` (hourly snapshot), `fact_lot_trace` (accumulating); reuses `fact_manufacturer_delivery` | `dim_storage_zone`, `dim_device`, `dim_carrier`, `dim_time_of_day`, 2 junk dimensions | `TCI.Excel.xlsx`, Phase 3 report |
| 4 IIC | What should we do today with each medicine in each warehouse? | `fact_inventory_position` (daily snapshot built from six facts of the three marts) | `dim_date`, `dim_medicine`, `dim_warehouse`, `junk_replenishment_action` | `IIC.Excel.xlsx`, Phase 4 report |

**IIC rules.** Demand = 90-day warehouse outbound × the Phase 1 sales trend (last 30 days vs the 60 before, kept between 0.8 and 1.25). Unfulfilled hospital demand last month raises safety stock by 25%. Lead time = nominal + running average plant delay + transit. Reorder point = demand × (lead time + safety stock days). Action by priority: Hold (stock in lots stored during an excursion) > Write-off risk (under the minimum shelf life) > Transfer in (another warehouse holds over 180 days) > Order > Excess > OK. The master DAG `phase4_master` runs after TCI, with retries, task timeouts and a 45-minute Deadline Alert.

### Conformed dimension bus matrix

| Fact (mart) | dim_date | dim_medicine | dim_warehouse | Other dimensions |
|---|---|---|---|---|
| `fact_sales` (1) | Sale | Yes | Via lot | pharmacy, hospital, sales profile |
| `fact_hospital_demand` (1) | Demand month | Yes | No (no key in 06) | hospital, demand status |
| `fact_warehouse_inventory` (2) | Snapshot, receipt, expiry | Yes | Yes | inventory status |
| `fact_manufacturing_batch` (2) | Order … release, expiry | Yes | No | plant, batch quality |
| `fact_manufacturer_delivery` (2) | Dispatch, delivery | Yes | Destination | plant, shipment profile, carrier |
| `fact_lot_trace` (3) | Receipt, sale, expiry | Yes | Yes | plant, carrier, zone, trace status |
| `fact_thermal_exposure_hourly` (3) | Exposure | No | Yes | time of day, device, zone, carrier |
| `fact_iot_reading` (3) | Reading | No | Yes | time of day, device, zone, carrier, reading status |
| `fact_inventory_position` (4) | Snapshot | Yes | Yes | replenishment action |

---

## 7. Deliverables and where they live

| Item | Weight | Where |
|---|---|---|
| Oversampling (generator + DAG) | 2% | `src/pharma_dwh/generator/`, `airflow/dags/generation/` |
| DE dashboards (batch, storage, query) | 2% each | `bi/grafana/dashboards/` |
| DAWH design workbooks, Phases 1 to 3 (+ 4) | 2.5% × 3 | `SDI.Excel.xlsx`, `IER.Excel.xlsx`, `TCI.Excel.xlsx`, `IIC.Excel.xlsx`; BI workbooks `SDI.Excel.BI.xlsx`, `IER.Excel.BI_P2.xlsx` |
| Transformation & dimensional modeling | 2.5% | `sql/gold/`, `src/pharma_dwh/gold/` |
| BI dashboards | 10% | `bi/powerbi/`, evidence in `bi/screenshots/` |
| Bonus: constellation | 3% (the spec also says 4%) | `sql/gold/constellation/`, `airflow/dags/orchestration/phase4_master.py`, `bi/powerbi/iic_pbip/` |
| Reports (assumptions + every dashboard's story) | — | `docs/reports/` |
| Demo videos | — | links in the README |

---

## 8. Tech stack

| Concern | Choice | Why |
|---|---|---|
| Orchestration | Apache Airflow **3.3.2** (Docker, LocalExecutor; api-server, scheduler, dag-processor, triggerer) | Required. Assets chain the marts; Deadline Alerts replace the removed `sla=` |
| Source / ODS + observability | PostgreSQL **18.7** (`ods`, `observability` schemas) | Required ("ingested data … stored in RDBMS") |
| Medallion layers | DuckDB **1.5.6**, one file per layer; the `postgres` extension extracts from the ODS | Columnar and fast for marts, one SQL dialect |
| Ingestion API / file watcher | FastAPI / watchdog | "Must implement an API", "Python-based automated file-watcher" |
| Transformations | Plain SQL files run by Python tasks | Easy to read and grade |
| DE dashboards | Grafana **13.2.6** on Postgres `observability` | Native time series, auto-refresh |
| BI dashboards | Power BI Desktop (PBIP/PBIR projects and PBIX files) reading Parquet | Rich visuals and drill-down; Parquet avoids file locks during refresh. Superset (optional `bi` profile) was used first for Phase 1 and then dropped |
| Runtime | Docker Compose | One-command start |

The stack versions are the newest **settled** releases as of 2026-11-16 (e.g. Airflow 3.3.2 rather than the 10-day-old 3.4.0, DuckDB 1.5.6 rather than 2.0.0).

---

## 9. Decisions on spec ambiguities

1. **Phase 1 sources:** the spec names none; we use 01 master, 05 pharmacy sales and 06 hospital demand ("sales and hospital logs").
2. **Excel vs CSV:** the historical seed loads the CSVs (same data; the xlsx is too large to parse); every generated month is `.xlsx`.
3. **`Dim_Vehicle`:** the data has no vehicle entity and shipment loggers are one per shipment, so Phase 3 uses `dim_carrier` (carrier × transport mode) instead.
4. **IoT zones vs warehouse zones:** `dim_storage_zone` is the union of the 04 and 07 zones with a `HasLogger` flag; only 24 of 94 zones have a logger, which became a KPI (cold-chain lots monitored).
5. **Medicine temperature limits:** the limits are carried on each reading (2–8 °C or 15–25 °C), so breaches are checked against the reading's own limits.
6. **05 and 06 overlap:** hospital consumption comes from 06 only, so it is not added to hospital-pharmacy sales. 06 has no warehouse key, so it is used per medicine and in drill-across.
7. **Demand level for IIC:** 05 sales are a 6.9% sample of warehouse outbound, so demand uses 04 outbound and 05 gives the trend.
8. **Refresh periods:** months go forward from 2026-01, one per refresh, so history accumulates across phases.
9. **Bonus weight:** the marks breakdown says 3%, the Phase 4 heading 4%.
10. **Large files:** `05_pharmacy_sales_data.csv` and the source xlsx exceed GitHub's 100 MB limit, so the dataset is not in Git; the README says where to get it.

---

## 10. Repository layout

The primary axis is **artifact type** (DAGs / Python / SQL), each split by **Medallion layer**, with Gold split further **by mart** (`sdi`, `inventory`, `traceability`, `constellation`). The file-by-file map is in [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md).

**Not in Git:** the dataset (`data/source/*`, `*.rar`), `.env`, the dataset link file, the DuckDB files, Airflow logs and Office lock files. The Parquet exports in `warehouse/parquet/` **are** committed, so the dashboards open without running the pipeline. `.gitattributes` forces LF line endings so the scripts work in Linux containers when cloned on Windows.
