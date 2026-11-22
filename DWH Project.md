# DWH Project: Pharma Cold Chain DWH + BI Pipeline

> Context document for the Data Analytics & Warehousing course project (Fall 2026, 30% + bonus).
> Source of truth: `Pharma_Cold_Chain_DAWH_BI_Project_Plan.docx` (spec) and `data/source/Pharma Supply Chain Dataset Guide and Relationship Mapping.docx` (dataset guide).
> Last updated: 2026-11-22

---

## 1. What we are building

An **automated, Airflow-orchestrated data engineering pipeline** that feeds a **data warehouse plus BI** for a pharmaceutical cold supply chain. The spec calls it a "360-degree inventory intelligence platform".

- **Three data marts** are built one phase at a time (about 10 days each). Each has its own BI dashboard.
- A **Fact Constellation** (bonus phase) combines all three marts to **solve the inventory management problem**.
- The system must **look live**. A Python generator keeps adding new source data, and the DWH and dashboards must visibly refresh **at least twice per mart** in the demo.
- The DWH is **append-only and historical**. New data is added to existing data and never truncates and reloads it.
- **Four Data Engineering observability dashboards** are graded on their own: batch ingestion, streaming ingestion, storage, and query performance.

We follow a strict **Medallion architecture** (Bronze → Silver → Gold). The spec allows medallion as an option ("you can also think about implementing a data lake architecture"). We map every spec layer onto it (see §4).

---

## 2. Timeline and where we stand

| Milestone | Deadline | Scope | Status |
|---|---|---|---|
| Phase 1, M1 | **11 Nov 2026** | SDI mart up to the **Query layer** | Deadline passed; design, ODS seed, and query-layer work are now implemented. |
| Phase 1, M2 | **25 Nov 2026** | Full SDI pipeline + BI + 2 refreshes | Core implementation and BI dashboard are in place; confirm and capture the required two-refresh demo evidence. |
| Phase 2 | **5 Dec 2026** | Inventory mart + BI + 2 refreshes | Not started |
| Phase 3 | **14 Dec 2026** | Traceability/IoT mart + BI + 2 refreshes | Not started |
| Phase 4 (bonus) | **Not stated in spec** (confirm with instructor) | Fact constellation + master DAG + 24/7 sim | Not started |

> Phase 1 M2 says only "with BI and refreshing". The "≥2 refreshes" rule for Phase 1 comes from the general BI-layer rule ("refreshed at least twice in your demo"). Phases 2 and 3 state "2 times refreshing" explicitly.

**What exists today**
- ✅ Dataset is in `data/source/`; the source row counts and known data quirks are documented in §3.
- ✅ Docker stack, `.env.example`, health-check script, and Windows/WSL setup guide are in place.
- ✅ Architecture: Postgres is the source/ODS; Bronze, Silver, and Gold each use a DuckDB file (§4).
- ✅ Phase 1 design is in the root-level `SDI.Excel.xlsx`; its review and open design follow-ups are in `docs/design/phase1_sdi_review.md`.
- ✅ Historical seed loading, the incremental `.xlsx` watcher/API, and ODS → Bronze → Silver processing are implemented.
- ✅ The Phase 1 generator, Gold star schema and loads, validations, summary tables, analytical queries, and query/storage metrics are implemented.
- ✅ Grafana engineering dashboards and the published Superset **Sales and Demand Intelligence** dashboard are available. The Superset dashboard export is `bi/superset/sales_demand_intelligence.zip`; the ZIP is for export/import, not runtime.
- ⏳ Confirm and capture the required two-refresh demo evidence. Inventory, traceability/IoT, and constellation remain later-phase work.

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
- The Excel source is huge (the sales sheet is about **920 MB of uncompressed XML**), so parsing it with pandas/openpyxl is impractical (see §5.2).

---

## 4. Medallion mapping: spec layers → our layers

**Decision (2026-11-14): Postgres is the source side (ODS) only. All three Medallion layers live in DuckDB, one file per layer.**

![Architecture](docs/diagrams/architecture.svg)

*Diagram source: `docs/diagrams/architecture.svg` (hand-written SVG; edit it in any text editor or in Inkscape/draw.io). PNG export for the report/PPT: `docs/diagrams/architecture.png` (3600×2220). Keep both in sync when the architecture changes.*

| Spec layer | Our layer | Tech / location | What lives there |
|---|---|---|---|
| Data Oversampling | **Landing zone** | Python generator → `data/landing/{batch,stream}` | New batch files (`.xlsx`) and stream events |
| Data Ingestion (API + file watcher) + Storage & Staging | **Source / ODS** | FastAPI + watchdog → **Postgres** `pharma_dwh.ods` | Raw, as-is ingested rows with ingestion metadata (`_batch_id`, `_source_file`, `_ingested_at`). Append-only. This is the spec's **ODS / staging area in an RDBMS**. It plays the company's operational system. |
| (Medallion) | **Bronze** | DuckDB `warehouse/bronze.duckdb` | **Incremental, immutable history** of what was extracted from the ODS: one table per source, raw columns plus extraction metadata (`_extract_batch_id`, `_extracted_at`, `_source_table`). |
| Transformation (cleansing) | **Silver** | DuckDB `warehouse/silver.duckdb` | Cleaned, typed, validated, deduplicated, normalized entities (the guide's OLTP model) + derived attributes (e.g. the 3-way channel). Rejected rows go to `quarantine_*` tables. |
| Transformation & Dimensional Modeling | **Gold** | DuckDB `warehouse/gold.duckdb` | Conformed dimensions, star schemas per mart, fact constellation |
| Analytical Query & Optimization | **Gold (serving)** | DuckDB `gold.duckdb` | Pre-aggregated summary tables, sorted/partitioned facts, analytical query library |
| BI | **Consumption** | Superset (reads **only** `gold.duckdb`, read-only) + Grafana (Postgres `observability`) | Mart dashboards + 4 DE dashboards + final 360° dashboard |

Cross-cutting: the **`observability` schema in Postgres** stores metrics for the four DE dashboards (batch loads, stream stats, storage snapshots, query log). Postgres suits it: many small writes from every component, and Grafana reads it natively.

```
 Generator ──► data/landing/{batch,stream} ──► File watcher ──► Ingestion API ──► Postgres ods   (source / ODS)
                                                                                     │
                                                         incremental extract (watermark), Airflow
                                                                                     ▼
                                       DuckDB  bronze.duckdb ──► silver.duckdb ──► gold.duckdb ──► Superset (BI)
                                               raw history        clean/conformed   star schemas
                                                                  + quarantine      + aggregates
 every component ──► Postgres observability ──► Grafana (DE dashboards)
```

**Why this split**
- **Each engine does what it is good at.** Postgres (row-store, many writers) absorbs frequent small writes from the file watcher, the API and the 1–5 minute IoT stream. DuckDB (columnar, vectorized) runs the large batch transformations.
- **One SQL dialect for the whole Medallion pipeline**, so there's no cross-engine hop between transformation layers.
- **A realistic story**: an operational source system feeding an analytics platform, like OLTP feeding a lakehouse.
- **The spec is still met**: ingested data is stored in an RDBMS (Postgres) as the ODS, and the marts are in DuckDB.

**Mechanics and rules**
- **ODS → Bronze is incremental by successful ingestion batch** (`_batch_id`), not by a maximum row ID or timestamp. DuckDB's `metadata.extracted_batches` ledger commits with the copied rows; Postgres `observability.ods_extract_log` mirrors status and row counts. If the Postgres status write fails after the DuckDB commit, a rerun reconciles from the DuckDB ledger without duplicating rows.
- **Bronze → Silver is incremental by extracted batch.** The Silver SQL and its processed-batch ledger commit in one DuckDB transaction. Re-running a completed batch is a no-op.
- **Transformation logic is SQL-first.** Airflow/Python only opens the connections, binds batch IDs, and executes the SQL files. The same convention applies to the future Gold loads.
- **The raw data exists twice (ODS and Bronze) on purpose.** The ODS is the *operational, mutable* copy and could be purged or corrected. Bronze is the *immutable, append-only history of what the warehouse received and when*. This goes in the report's assumptions.
- **One file per layer** isolates BI from pipeline writes. Superset only locks against `gold.duckdb`, which is written only during Gold builds. Frequent Bronze loads never break dashboards, and the layers are physically visible on disk (the storage dashboard can show MB per layer with `os.path.getsize`, exactly as the spec suggests).
- **Single-writer rule:** every Airflow task that writes a DuckDB file runs in the **`duckdb_writer` pool (1 slot)**, created by `airflow-init`, so DuckDB writes never collide. A layer reads the previous one with `ATTACH '<file>' (READ_ONLY)`.
- **Resource caps:** every DuckDB connection sets `memory_limit` / `threads` from `DUCKDB_MEMORY_LIMIT` / `DUCKDB_THREADS` (default 2GB / 2) so it can't starve Postgres or Airflow. Spill files go to `warehouse/<layer>.duckdb.tmp/`, which is git-ignored.

---

## 5. Data Engineering pillars (graded across every phase)

### 5.1 Data Oversampling Layer (2%)
- A Python generator **synthesizes new records for all 7 sources**, keeping referential integrity: new batches → shipments → lots → snapshots → sales, with IoT readings on the new shipments and warehouses.
- It must produce enough data for **each mart and the constellation to refresh twice**, in **different time periods**. Our plan is to generate data *forward in time* from 2026-01 onward, one "period" per refresh.
- It is **modeled as an Airflow DAG** (`airflow/dags/generation/`).
- **Deliverable:** a 1–2 page PDF covering the methodology (why this volume) and the stats (rows per file per refresh, date spans, distributions).

### 5.2 Data Ingestion Layer: into the Postgres ODS (batch 2% + streaming 2%)
- The spec requires **an API for ingestion** and a **Python file watcher**. Design: `watchdog` watches `data/landing/batch/` → POSTs to the FastAPI `/ingest` endpoint → bulk loads into `ods.*` → moves the file to `data/archive/` (or `data/rejected/`).
- **Phase 1 batch path is implemented:** the watcher accepts `.xlsx` files named with the source prefixes `01_master_data_`, `05_pharmacy_sales_data_`, or `06_hospital_demand_data_`. The first worksheet must have the exact source CSV headers. Successful loads are appended to the matching ODS table and logged in `observability.batch_load_log`; successful files are archived, validation failures are rejected, and transient failures are retried.
- **Excel vs CSV.** The spec says "ingest the relevant Excel files". Plan:
  - **Initial historical load** from the CSVs. They hold the same data as the xlsx, and the xlsx is too large to parse in any reasonable time. We document this as an assumption.
  - **Incremental batches** from the generator are written as **`.xlsx` per domain**. That satisfies the Excel-ingestion requirement and gives the batch dashboard real per-file metrics.
- **Streaming:** IoT (and optionally sales) events are emitted continuously. A micro-batch consumer, triggered by Airflow every 1–5 min, validates rows and commits them to `ods.iot_reading`. Bronze then picks them up incrementally.
- **Batch dashboard metrics:** load duration per file (s), rows processed per batch, batch success rate %. Chart: horizontal bar of duration per source file.
- **Stream dashboard metrics:** throughput (events/s), end-to-end latency (db_insert_ts − source_event_ts), malformed/dropped count. Chart: throughput line over time.

### 5.3 Storage & Staging Layer: Postgres ODS + DuckDB layer files (2%)
- Validation rules (applied ODS → Silver, from Phase 1 tasks and extended): price > 0, valid dates, non-null SKU/IDs, FK existence, quantity ≥ 0, breach flags consistent with min/max temperatures. Failing rows go to Silver `quarantine_*` tables with a reason code.
- **Dashboard metrics:**
  - **Row counts** for the ODS tables and for each DuckDB layer's tables (dims and facts).
  - **Storage footprint (MB):** the ODS via `pg_total_relation_size` / `pg_database_size`, and each DuckDB layer via `os.path.getsize()` on `bronze|silver|gold.duckdb`, as the spec suggests.
  - **Date-coverage span** (2023–2025+).
  - Chart: donut/stacked bar of storage share by the 7 source domains and by layer.

### 5.4 Transformation & Dimensional Modeling: Gold (2.5%)
- Bronze → Silver → Gold, all in **DuckDB**, built by automated SQL inside Airflow (the spec hints at dbt; dbt-duckdb remains an option because every layer is now DuckDB). Star schemas and the constellation live in `gold.duckdb`.
- The spec requires: **Slowly Changing Dimensions, junk dimensions, role-playing dimensions, types of fact tables** ("etc."). Our interpretation adds SCD Type 1/2, the transactional / periodic / accumulating / factless fact types, and degenerate dimensions (the template's Fact.Table sheet asks for degenerate flags).

### 5.5 Analytical Query & Optimization Layer (2%)
- **Acceptance target (spec): sub-second response for complex multi-fact queries.**
- An SQL library of dimensional queries per mart, optimized with pre-aggregated summary tables, materialized aggregates, partitioning (snapshot facts by `SnapshotDate`), and sort order / zone maps (DuckDB does not use B-tree OLAP indexes the way Postgres does).
- **Dashboard metrics:** query execution time per widget (ms), daily active query count, query error rate %. Chart: column of average execution time per KPI widget.
- Instrumentation: a timing wrapper around every query execution logs to `observability.query_log`. The spec says `time.time()`; we may use `time.perf_counter()` for precision, which is a documented deviation. The template's Fact.Table "Indexing" field must still be filled in, e.g. with sort keys / zone maps / PG indexes on Silver.

### 5.6 BI Layer (10%: the largest single block)
- **Implemented for Phase 1:** the published Superset **Sales and Demand Intelligence** dashboard uses the Gold DuckDB connection and presents forecast vs. consumption, quarterly channel revenue/margin, and fast/slow movers. Its export bundle is `bi/superset/sales_demand_intelligence.zip`; Superset runs the dashboard from its own metadata database, not from the ZIP.
- **Still required for the Phase 1 demo:** show and capture the dashboard changing after two refreshes. Inventory and traceability dashboards and the final 360° dashboard belong to later phases.

---

## 6. Phases in detail

> Phase 1's implemented design is documented in `SDI.Excel.xlsx` and its review. Phase 2 and later facts and dimensions remain proposals until their designs are completed.

### Phase 1: Sales & Demand Intelligence (SDI) mart
- **Sources:** 01 master, 05 pharmacy sales, 06 hospital demand. *Inferred:* the spec gives no dataset scope for Phase 1, and these come from "sales and hospital logs" plus the template's example row. This is an assumption to state in the report.
- **Problem (guide):** sales and demand come from pharmacies, hospital pharmacies, e-commerce and hospital systems at different grains, with no unified view of demand.
- **DE tasks:** ingestion DAGs for sales and hospital logs → validation (price > 0, valid dates, non-null SKU) → staging → dimensional lookups (surrogate keys).
- **Proposed Gold model**
  - `fact_sales`: **transactional**, 1 row per sales transaction. Degenerate dims: SalesTransactionID, PharmacyOrderID, PrescriptionID. Measures: qty, gross/net sales, discount, tax, COGS, margin, returned qty.
  - `fact_hospital_demand`: **periodic snapshot (monthly)**, 1 row per hospital × medicine × month. Measures: forecast, requested, approved, received, consumed, wastage, unfulfilled, stockout days, service level.
  - Dims: `dim_date` (role-playing: sale / delivery / expiry / demand-month), `dim_medicine` (**SCD2** on prices/status), `dim_pharmacy` (keeps PharmacyType), `dim_hospital` (SCD2 on beds/occupancy), `junk_sales_profile` (derived 3-way channel, customer segment, payer type, payment method, Rx flag, return flag, sale status, e-com delivery status).
- **Dashboards:** hospital forecast vs actual consumption + unfulfilled demand · channel revenue split & gross margin (Retail / Hospital / E-com, **derived** from SalesChannel × PharmacyType) · top-10 fast vs slow movers by therapeutic class.

### Phase 2: Inventory, Expiry & Replenishment mart
- **Sources:** 02 manufacturing, 03 delivery, 04 warehouse (+ conformed `dim_medicine`).
- **Goal:** eliminate stockouts, overstock and expiry waste.
- **Problem (guide):** several warehouses supply independent, chain and hospital pharmacies. Some warehouses or pharmacies run into stockouts while others hold excess or slow-moving inventory.
- **DE tasks:** automated daily snapshot extraction; derived metrics (Stockout Risk, FEFO Compliance %, Days Remaining Shelf Life); **partition snapshot facts by SnapshotDate**.
- **Proposed Gold model**
  - `fact_inventory_snapshot`: **periodic snapshot (daily)**, warehouse-lot-day. Semi-additive quantities (opening/closing/available must not be summed over time).
  - `fact_manufacturing_batch`: **accumulating snapshot** (order → planned/actual start → completion → QC → release → expiry milestones).
  - `fact_inbound_shipment`: shipment line (shared with Phase 3 → conformed fact).
  - Dims: `dim_warehouse`, `dim_storage_zone`, `dim_batch` (lot/batch with expiry), `dim_plant`, `dim_carrier`, `junk_inventory_flags` (status, stockout, near-expiry, FEFO, cycle-count flags), `dim_date` role-playing.
- **Dashboards:** regional stockout vs overstock threshold monitor · near-expiry risk matrix (30/60/90 days × at-risk value) · FEFO compliance score per warehouse.

### Phase 3: End-to-End Traceability & Cold Chain mart
- **Sources:** 03 delivery, 04 warehouse, 07 IoT (+ `dim_medicine`, `dim_vehicle`, `dim_device`).
- **Goal:** regulatory traceability, batch cold-chain integrity, excursion alerting.
- **Problem (guide):** products must be traceable from manufacturing through distribution, warehouse storage and final sale. Cold-chain medicines must stay within approved temperature and humidity limits.
- **DE tasks:** **high-frequency micro-batch DAG (every 1–5 min)** for sensor logs; dynamic range validation (the spec says "outside medicine allowed limits"; in the data, the limits are carried **on each reading** as 2–8 or 15–25 °C, see §3); **hourly thermal-exposure aggregation**.
- **Proposed Gold model**
  - `fact_iot_reading`: transactional (sensor reading).
  - `fact_thermal_exposure_hourly`: periodic snapshot, device × hour. Measures: reading count, breach count, max/min/avg temp & humidity, *estimated* minutes out of range. Warehouse loggers read only every 3 h, so consider a 3-h/daily bucket for zones.
  - `fact_shipment_delivery`: OTIF, freight cost, transit hours (conformed with Phase 2). Medicine/batch exposure is allocated at shipment grain through 03 lines.
  - Dims: `dim_device` (shipment devices are one per shipment, effectively a "shipment logger"), `dim_vehicle` (⚠️ no vehicle entity; proposed as **Carrier × TransportMode** transport class, see §9), `dim_shipment`, `dim_time_of_day`, `dim_carrier`, `dim_warehouse`, `dim_storage_zone` (union of 04 + 07 zones).
- **Dashboards:** live temperature/humidity excursion heatmaps (zones and in-transit) · carrier OTIF & freight cost efficiency.

### Phase 4 (bonus): Enterprise Fact Constellation
- Unify all marts on the **conformed dims** (`dim_date`, `dim_medicine`, `dim_warehouse`, `dim_batch`, `dim_carrier` …).
- **The inventory management problem, concretely:** for each medicine × warehouse, compute
  - **Days of supply** = closing stock ÷ average daily demand. Warehouse-level demand comes from 05 via `SourceWarehouseID`. 06 is used for hospital-level forecast context only, and is reconciled against 05 hospital-pharmacy sales rather than added to it, to avoid double counting.
  - **Reorder point** = avg daily demand × lead time + safety stock (`SafetyStockDays` × avg demand). Lead time is both nominal (`ManufacturingLeadTimeDays`) and actual (02 `DelayDays`, 03 `TransitHours`, delivery − order dates).
  - **Excess / near-expiry exposure** and **cold-chain-compromised stock**
  - → a **replenishment recommendation** (order / transfer / hold / write-off risk). The master data already includes `SafetyStockDays`, `ReorderReviewCycleDays` and `MinimumRemainingShelfLifeDays` for this.
- **DE tasks:** master orchestration DAG, cross-mart dependency sensors, multi-fact join optimization, **SLA monitoring + retry policies** (Airflow 3 removed the `sla=` parameter: use Deadline Alerts, or `execution_timeout` + failure callbacks; cross-mart dependencies via Assets or deferrable sensors on the triggerer), and a **multi-threaded 24/7 generator** covering all five streams: manufacturing releases, shipments, warehouse snapshots, sales transactions, IoT.
- **Deliverables:** 360° Inventory Intelligence dashboard + unified DE observability dashboard.

### Conformed dimension bus matrix (draft)

| Dimension ↓ / Fact → | sales | hosp_demand | inv_snapshot | mfg_batch | shipment | iot_reading | thermal_hourly |
|---|---|---|---|---|---|---|---|
| dim_date | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| dim_medicine | ✔ | ✔ | ✔ | ✔ | ✔ | (via shipment/zone) | (via) |
| dim_batch | ✔ | | ✔ | ✔ | ✔ | | |
| dim_warehouse | ✔ (source) | ✗ (no key in 06) | ✔ | | ✔ (dest) | ✔ | ✔ |
| dim_pharmacy | ✔ | | | | | | |
| dim_hospital | ✔ | ✔ | | | | | |
| dim_plant | | | | ✔ | ✔ (origin) | | |
| dim_carrier | | | | | ✔ | (via shipment) | |
| dim_device | | | | | | ✔ | ✔ |

---

## 7. Deliverables & marks checklist

| Item | Weight | Where it lives |
|---|---|---|
| Oversampling (generator + DAG + 1–2 page PDF) | 2% | `src/pharma_dwh/generator/`, `airflow/dags/generation/`, `docs/reports/` |
| Batch ingestion dashboard | 2% | `bi/grafana/` |
| Streaming ingestion dashboard | 2% | `bi/grafana/` |
| Storage dashboard | 2% | `bi/grafana/` |
| Query performance dashboard | 2% | `bi/grafana/` |
| DAWH design Excel, Phase 1 / 2 / 3 | 2.5% × 3 | `docs/design/phase{1,2,3}_*.xlsx` (copies of `DAWH.DWH.Template.xlsx`) |
| Transformation & dimensional modeling | 2.5% | `sql/gold/`, `src/pharma_dwh/gold/` |
| BI dashboards | 10% | Superset exports in `bi/superset/`, evidence in `bi/screenshots/` |
| Bonus: constellation | 3% (spec also says 4%, see §9) | `sql/gold/constellation/` |
| PPTs | — | `docs/presentations/` |
| Project report (assumptions + every dashboard's story) | — | `docs/reports/` |

**Submission rules:** each group maintains a GitHub profile/repo with code, Excel files, PPTs, project report and demo link (made **public only after instructor approval**) · modular DAG files with clean task separation · live demo showing dashboards changing with new data · the report lists all assumptions plus each dashboard's story.

**Business.Req.XRay checklist** (easy to under-deliver): business domain & process · how the process runs · stakeholders · competitors with vs without a DWH · DWH case studies · OLAP requirements · AI-discovered unstated requirements · global-standard KPIs · reason for building the DWH. **Fact.Table** needs one spec per fact table. **Star.Schema** needs a diagram + 3 dimensional queries that *prove* they solve the business problem.

**DAWH template workflow (per phase):** Business Req X-Ray → OLTP X-Ray → Transform.OLTP (attribute and fact transformations) → Dim.Tables (SK, NK, SCD strategy, hierarchy) → Fact.Table (grain, type, partitioning, indexing, measure additivity, degenerate) → Star.Schema (diagram + 3 dimensional queries that prove they solve the problem).

---

## 8. Tech stack (proposed)

| Concern | Choice | Why |
|---|---|---|
| Orchestration | Apache Airflow **3.3.2** (Docker, LocalExecutor, FAB login; api-server + scheduler + dag-processor + triggerer) | Required |
| Source / ODS + observability | PostgreSQL **18.7** (`ods`, `observability` schemas) | Required ("ingested data … stored in RDBMS – use Postgres") |
| Medallion: Bronze / Silver / Gold | DuckDB **1.5.6** (same version in Airflow and Superset), one file per layer (`warehouse/{bronze,silver,gold}.duckdb`); the `postgres` extension extracts from the ODS | Spec suggests DuckDB for marts; columnar/OLAP-native; one SQL dialect |
| Ingestion API | FastAPI | "Must implement an API" |
| File watcher | `watchdog` | "Python-based automated file-watcher" |
| Transformations | Plain SQL files run by Python tasks (dbt-duckdb optional) | Transparent to graders |
| DE dashboards | Grafana **13.2.6** (Postgres datasource on `observability`) | Native time series, auto-refresh |
| BI dashboards | Superset **6.1.0** (duckdb-engine 0.17.0) | Selected for Gold-layer BI; Grafana serves the engineering/observability dashboards |
| Runtime | Docker Compose | One-command demo |

### Development environments (two-machine workflow)

The work Mac is managed, so no third-party tools can be installed on it. Docker, Airflow, Postgres, DuckDB, Grafana and Superset all run **only on the personal laptop**. GitHub is the bridge between the two machines.

| Work Mac (author) | Personal laptop (run) |
|---|---|
| Write all code: DAGs, Python package, SQL, docker-compose, configs | `git pull` → `docker compose up` |
| Data profiling and generator prototyping with the **already-installed** Python 3.13 + pandas + openpyxl + numpy | Run Airflow DAGs end to end, Postgres, DuckDB |
| Fill the DAWH design Excel files, write docs/report drafts | Build Grafana/Superset dashboards; export them back to `bi/` as JSON/ZIP |
| Static review of SQL/DAG logic | Take before/after refresh screenshots and record the demo |
| Commit + push | Fix runtime bugs, commit + push back |

What we **cannot** verify on the work Mac: anything that needs Postgres or DuckDB SQL dialects, Airflow parsing/imports, FastAPI, or `watchdog`. These are first exercised on the laptop, so expect a short fix-and-push loop on the first run. Setup steps for the laptop are in `README.md`.

**DuckDB single-writer rule (resolved):** only one process may write a DuckDB file at a time, and a reader can't open it while it is being written. Handled by:
- one file per layer, so BI only ever touches `gold.duckdb`;
- the 1-slot Airflow pool `duckdb_writer` for every DuckDB write task;
- Superset mounted read-only with `NullPool`, so it never holds the file open.

If dashboards still error during Gold builds, the fallback is to build into `gold_next.duckdb` and swap it into place atomically.

**DuckDB on Windows:** nothing to install. DuckDB is a Python library inside the Linux containers. The repo must live in the WSL filesystem (`~/…`), because file locks are unreliable on `/mnt/c`. Opening the files from Windows tools (DuckDB CLI / DBeaver via `\\wsl$`) must be read-only, only while no DAG runs, and with the same 1.1.x version.

---

## 9. Open questions / spec ambiguities

1. **Phase 1 M1 (11 Nov) is past.** Was anything submitted? This decides how hard we sprint toward 25 Nov.
2. **BI tool (resolved):** Grafana serves engineering/observability dashboards; Superset serves the Gold-layer mart dashboards.
3. **Bonus weight:** the marks breakdown says 3%; the Phase 4 heading says 4%.
4. **`Dim_Vehicle`** is named in Phase 3, but the data has no vehicle entity, and shipment DeviceIDs are one per shipment, so they are not vehicles either. Proposal: Carrier × TransportMode transport class, stated as an assumption.
10. **IoT ↔ warehouse zone mismatch** (§3): accept zone-level exposure only where zones conform, and report the 10 IoT-only cold zones as a data-quality finding.
11. **Phase 4 deadline** is not stated in the spec.
5. **"Excel files" vs CSVs:** proposed approach in §5.2 (CSV for the historical seed, generator emits `.xlsx` increments).
6. **Group or solo?** The spec says "each group must maintain a GitHub profile".
7. **GitHub size limits:** `05_pharmacy_sales_data.csv` (209 MB) and the source xlsx (203 MB) exceed GitHub's 100 MB file limit. They are git-ignored for now; use Git LFS or link to the dataset.
8. **Streaming transport:** a plain Python producer → Postgres micro-batch (simplest) vs a real broker (Kafka/Redpanda), which adds realism and a container.
9. **Refresh periods:** suggested 2 forward periods per mart (for example 2026-01 and 2026-02 for Phase 1, then later months for Phases 2 and 3), so history accumulates across phases.

---

## 10. Repository layout

The primary axis is **artifact type** (DAGs / Python / SQL). Each one is split by **medallion layer**, and Gold is split further **by mart**. Airflow scans a single `dags/` tree, so this keeps it Airflow-friendly while still enforcing layer separation. For the current implemented flow and actual code paths, see [`docs/PROJECT_MAP.md`](docs/PROJECT_MAP.md); this tree also shows reserved future-phase areas.

```
DWH Project/
├── DWH Project.md                 ← this file
├── .gitignore
├── data/
│   ├── source/                    original 7 CSVs + source xlsx + dataset guide (historical seed)
│   ├── landing/batch/             generator drops .xlsx/.csv batches here → file watcher
│   ├── landing/stream/            streaming event spool (IoT/sales micro-batches)
│   ├── archive/                   successfully ingested files
│   └── rejected/                  files that failed ingestion
├── airflow/
│   ├── dags/
│   │   ├── common/                default_args, callbacks, SLA/retry policies, helpers
│   │   ├── generation/            oversampling DAG(s)
│   │   ├── ingestion/             landing → Postgres ODS: seed load, batch (file watcher/API), stream micro-batch
│   │   ├── bronze/                ODS → bronze.duckdb incremental extract (watermark)
│   │   ├── silver/                bronze → silver.duckdb: validate / clean / conform / quarantine
│   │   ├── gold/{conformed,sdi,inventory,traceability,constellation}/
│   │   └── orchestration/         Phase 4 master DAG + cross-mart sensors
│   ├── plugins/                   custom operators/sensors/hooks
│   └── config/                    airflow connections/variables (non-secret)
├── src/pharma_dwh/                importable Python package (DAGs stay thin, logic lives here)
│   ├── common/                    config, PG/DuckDB connections (with memory/thread caps), logging
│   ├── generator/                 oversampling / synthetic data
│   ├── ingestion/{api,watcher,stream}/   writes to Postgres ODS
│   ├── bronze/                    ODS → Bronze extract + watermark handling
│   ├── silver/                    validation rules, cleaning, normalization
│   ├── gold/{conformed,sdi,inventory,traceability,constellation}/  SCD logic, SK lookups, loaders
│   └── observability/             metric collectors (batch/stream/storage/query)
├── sql/
│   ├── ods/ddl/                   raw ingested tables (Postgres)
│   ├── bronze/{ddl,load}/         raw history tables + incremental extract (DuckDB, bronze.duckdb)
│   ├── silver/{ddl,transform,quality}/   cleaned entities, transforms, DQ checks (DuckDB, silver.duckdb)
│   ├── gold/conformed/{ddl,load}/        shared dims (DuckDB, gold.duckdb)
│   ├── gold/{sdi,inventory,traceability,constellation}/{ddl,load,queries}/
│   ├── gold/optimization/         summary tables, aggregates, partitioning
│   └── observability/             metrics tables DDL (PG)
├── bi/
│   ├── grafana/{provisioning,dashboards}/   DE observability dashboards as code
│   ├── superset/                  BI dashboard exports
│   └── screenshots/               before/after refresh evidence
├── docs/
│   ├── design/                    filled DAWH template per phase
│   ├── reports/                   oversampling PDF, final report
│   ├── presentations/             PPTs
│   ├── diagrams/                  architecture, star schemas, constellation
│   └── reference/                 spec and reference material
├── infra/{postgres/init,airflow}/ docker-compose support files
├── tests/{generator,ingestion,bronze,silver,gold}/
└── warehouse/                     bronze.duckdb, silver.duckdb, gold.duckdb (git-ignored)
```

---

## 11. Roadmap (baby steps)

**Step 0: Foundation**
1. ✅ Git repo created and pushed to the **personal** GitHub (private), see §12. The dataset stays out of Git; the README tells people to download it.
2. ✅ `docker-compose.yml` written. Upgraded and verified live on 2026-11-16: **Airflow 3.3.2** (api-server, scheduler, dag-processor, triggerer; LocalExecutor), **PostgreSQL 18.7** (databases `airflow` + `pharma_dwh` with schemas `ods`/`observability`), **Grafana 13.2.6** (Postgres data source provisioned), **Superset 6.1.0** behind the optional `bi` profile, and **DuckDB 1.5.6**. Includes the `duckdb_writer` pool.
3. ✅ `.env.example`, Airflow/Superset Dockerfiles, Postgres init script, and `scripts/doctor.sh` (pre/post health checks).
4. ✅ `README.md`: end-to-end Windows (WSL2) setup guide that a person can follow alone.
5. ✅ Python config module (`src/pharma_dwh/common/`) is implemented as part of Phase 1.

*Version policy (2026-11-16):* pin the newest **settled** release of each component, not the newest few-weeks-old one: Airflow 3.3.2 over 3.4.0 (10 days old), DuckDB 1.5.6 over 2.0.0 (new major). The scaffold first used Airflow 2.10.5, but the 2.x line is end-of-life and no DAGs existed yet, so moving to 3.x cost almost nothing. Airflow 3 changes we design for: no `sla=` (Deadline Alerts / callbacks instead), Assets for data-aware scheduling, `airflow.sdk` DAG API, the Task Execution API (tasks never touch the metadata DB).

**Step 1: Phase 1 SDI (target 25 Nov)**
1. ✅ Fill `SDI.Excel.xlsx` (DAWH template). Two non-blocking citation follow-ups remain; see `docs/design/phase1_sdi_review.md`.
2. ✅ ODS DDL (Postgres) + seed load of 01/05/06 from CSV, with batch metrics logging. Verified counts: 63 / 500,000 / 27,216; identical files are skipped on rerun.
3. ✅ File watcher + FastAPI ingestion for `.xlsx` increments into the ODS (internal Docker services; see the README's Part D).
4. ✅ Bronze: SQL-based incremental ODS → `bronze.duckdb` extract by successful ODS batch, with atomic batch ledger.
5. ✅ Silver: SQL validation, typed/normalized entities and facts, warning records, and row-level quarantine in `silver.duckdb`.
6. ✅ Gold (`gold.duckdb`): dimensions, SCD2, junk dimensions, `fact_sales`, and `fact_hospital_demand`, with validation.
7. ✅ Query library, summary tables, query-timing wrapper, and storage metrics.
8. ✅ Generator (01/05/06) and Airflow DAG are implemented. Capture proof of the required two refreshes for the demo.
9. ✅ Published SDI Superset dashboard and Grafana batch/storage/query engineering dashboards.

**Step 2: Phase 2 Inventory (target 5 Dec):** extend the generator (02/03/04), snapshot partitioning, accumulating-snapshot batch fact, FEFO/expiry metrics, dashboards.

**Step 3: Phase 3 Traceability (target 14 Dec):** streaming IoT micro-batch DAG + stream dashboard, hourly thermal exposure, OTIF.

**Step 4: Phase 4 Bonus:** constellation, replenishment logic, master DAG with Assets/deferrable sensors and Deadline Alerts (Airflow 3 replacement for SLAs), multi-threaded 24/7 generator, 360° dashboard, final report + oversampling PDF.

---

## 12. Repository & Git setup (personal GitHub, isolated from the work account)

| | |
|---|---|
| Repo | <https://github.com/SufyanSiddiqui/dwh-pharma-cold-chain-fall-2026> |
| Visibility | **Private.** The spec says it is made public only after instructor approval. |
| Default branch | `main` |
| Clone (laptop, SSH) | `git clone git@github.com:SufyanSiddiqui/dwh-pharma-cold-chain-fall-2026.git pharma-dwh` |
| First commit | `f60a879`: `chore: scaffold medallion DWH project with Docker stack and setup guide` (2026-11-14) |

### How the work Mac keeps the personal and work GitHub accounts separate
This uses the same pattern as `~/ML-Project`. Everything is set **inside this repo only** (`.git/config`). Global git config, `~/.ssh/config` and gh's active account are **not** changed. Global identity stays the work one (`sufyansiddiqui-motive`), and gh's active account stays the work account.

```bash
# repo-local identity (personal GitHub no-reply address)
git config --local user.name  "SufyanSiddiqui"
git config --local user.email "62829563+SufyanSiddiqui@users.noreply.github.com"

# repo-local credential helper: empty entry resets inherited helpers, then the
# personal account's token is fetched from gh for every https://github.com operation
git config --local credential.https://github.com.helper ""
git config --local --add credential.https://github.com.helper \
  '!f() { test "$1" = get || exit 0; echo username=SufyanSiddiqui; echo "password=$(gh auth token -u SufyanSiddiqui)"; }; f'

# remote over HTTPS
git remote add origin https://github.com/SufyanSiddiqui/dwh-pharma-cold-chain-fall-2026.git
```

- Day to day: plain `git pull` / `git push` in this folder use the personal account automatically, with no switching.
- Any `gh` command that must act as the personal account: prefix it with `GH_TOKEN="$(gh auth token -u SufyanSiddiqui)"`. **Never** use `gh auth switch`, because it changes the active account globally.
- Prerequisite: both accounts logged in to `gh` (`gh auth status` lists both). The personal one does not need to be active.
- Verified on 2026-11-14: global git config and the gh account state were identical before and after the setup.

### What is and is not committed
- **Committed:** code scaffold, Docker stack, docs, plus the course reference files in the root (spec `.docx`, DAWH template, sample constellation `.xlsx`). Review the reference files before making the repo public.
- **Never committed (git-ignored):** `data/source/*` (the dataset), `*.rar`, `.env`, `Pharma.Dataset.Link.txt` (it contains the dataset password), `warehouse/*.duckdb`, Airflow logs, Office lock files (`~$*`). Superset dashboard export ZIPs under `bi/superset/` are intentionally allowed so the dashboard bundle can be versioned.
- Empty folders are kept with `.gitkeep`. `.gitattributes` forces LF line endings so scripts work in Linux containers when cloned on Windows.

### Commit conventions (personal repo)
Same style as the ML repo: `<type>: <imperative subject>` (feat, fix, chore, docs, refactor, test, …), with no Jira key, because this is not a Motive repo.
