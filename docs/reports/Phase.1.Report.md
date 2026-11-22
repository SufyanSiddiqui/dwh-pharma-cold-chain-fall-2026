# Phase 1 Report: Sales & Demand Intelligence (SDI) Data Mart

**Course project:** Pharma Cold Chain DWH + BI Pipeline | **Scope:** Phase 1, from source files up to the query layer

## 1. Architecture

Phase 1 builds the Sales & Demand Intelligence mart from three sources: master data (01), pharmacy sales (05) and hospital demand (06).

<img src="../diagrams/architecture.png" alt="Architecture" width="92%">

- **ODS (Postgres):** raw rows as ingested, plus a batch log.
- **Bronze, Silver, Gold (one DuckDB file each):** raw copy, then cleaned and validated data, then the star schema and summary tables.
- **Observability (Postgres):** metrics for the Grafana dashboards.

Postgres handles many small writes and Grafana reads it natively. DuckDB is fast for large batch transformations. Everything runs in Docker.

## 2. Airflow pipeline design

| Component | Trigger | Purpose |
|---|---|---|
| `generate_batch` DAG | Manual, with a `period` (e.g. 2026-01) | Writes one month of new `.xlsx` files |
| File watcher + ingestion API | New file in the landing folder | Loads the file into the ODS and logs the batch |
| `phase1_ods_bronze_silver` DAG | Every 5 minutes | ODS to Bronze, then Bronze to Silver |
| `phase1_gold_sdi` DAG | Airflow Asset, emitted when Silver finishes | Gold load, checks, summary tables, query timings, storage snapshot |

**Design choices**

- **Incremental and idempotent.** Each layer processes only new batches, so re-running a batch changes nothing.
- **Safe failures.** Each SQL file runs in one transaction; a failed task leaves no half-loaded data. Tasks retry twice.
- **One writer at a time.** DuckDB allows a single writer, so all DuckDB tasks share a 1-slot pool.
- **Small tasks.** Each task does one job, so a failure is easy to find and retry.
- **Quality gate.** Nine Gold checks (row counts, unknown keys, SCD2 versions) must pass before the summary tables refresh.

## 3. Star schema

<img src="../diagrams/phase1_sdi_star_schema.png" alt="SDI star schema" width="92%">

Full design: **SDI.Excel.xlsx**. Row counts are from the run shown in the dashboards.

| Table | Type | Rows |
|---|---|---|
| `fact_sales` | Transaction fact, one row per sale | 560,000 |
| `fact_hospital_demand` | Periodic snapshot, hospital x medicine x month | 30,996 |
| `dim_medicine`, `dim_hospital` | SCD2 | 89, 13 |
| `dim_pharmacy`, `dim_location`, `dim_date` | SCD1, outrigger, date | 61, 19, 2,558 |
| `junk_sales_profile`, `junk_demand_status` | Junk dimensions | 4.51K, 7 |

## 4. Data-engineering dashboards (Grafana)

Each dashboard reads one table in the Postgres `observability` schema and refreshes every 30 seconds.

### 4.1 DE 1 - Batch Ingestion

<img src="../../bi/screenshots/report/de_1_batch_ingestion.png" alt="DE 1 - Batch Ingestion" width="84%">

**Shows:** success rate, batches, rows loaded and load time per file (from `batch_load_log`).

**Story:** 18 batches (3 historical CSVs + 3 files for each of 5 generated months), 100% success, 591K rows. Each new month adds three bars; the sales file is the slowest.

### 4.2 DE 2 - Storage & Staging

<img src="../../bi/screenshots/report/de_2_storage.png" alt="DE 2 - Storage & Staging" width="90%">

**Shows:** Gold rows, storage per layer, date coverage and growth per refresh (from `storage_snapshot`, written after each Gold run).

**Story:** 598K Gold rows in 525 MB, covering 41 months. Sales are 94% of the rows. Each refresh adds a step to the "Fact rows over time" line.

### 4.3 DE 3 - Analytical Query Layer

<img src="../../bi/screenshots/report/de_3_query.png" alt="DE 3 - Analytical Query Layer" width="90%">

**Shows:** query count, error rate and run time, star schema vs summary tables (from `query_log`; each query is timed by Airflow).

**Story:** 594 runs, 0% errors. Summary tables average 35.6 ms against 61.6 ms on the star schema.

## 5. Query layer

| Query | Business question | Star schema | Summary table | Speed-up |
|---|---|---|---|---|
| Q1 | Hospital forecast vs consumption, unfulfilled demand | 59.7 ms | 58.2 ms | 1.0x |
| Q2 | Revenue and margin by channel per quarter | 72.9 ms | 27.1 ms | 2.7x |
| Q3 | Top 10 fast and slow moving medicines | 52.3 ms | 21.4 ms | 2.4x |

DuckDB has no materialized views, so two summary tables (`agg_sales_month`, `agg_demand_month`) are rebuilt after every Gold load. Q2 and Q3 read about 6.7K summary rows instead of 560,000 sales; Q1 gains little because its fact table is small. All queries run well under one second.

<div style="break-before: page"></div>

## 6. Refresh evidence

The generator adds one month per run (12,000 sales, 756 demand rows, 5 medicine price changes). We ran five months:

| Load | `fact_sales` after load |
|---|---|
| Historical (2023-2025) | 500,000 |
| 2026-01 / 02 / 03 / 04 / 05 | 512,000 / 524,000 / 536,000 / 548,000 / 560,000 |

Each refresh only adds rows. The 25 price changes created 25 new medicine versions (SCD2).

## 7. Assumptions

1. Phase 1 uses sources 01, 05 and 06; the spec does not name them.
2. The historical load uses the CSV files; the full Excel file is too slow to parse. Monthly batches are `.xlsx`.
3. Revenue is net sales (gross minus discount), without tax.
4. Hospital actual demand is consumption from source 06; hospital-pharmacy sales are not added, to avoid double counting.
5. Retail, Hospital and E-commerce channels are derived from sales channel and pharmacy type.
6. Timings come from the Docker run and depend on hardware.

## 8. Group members

| Student ID | Name |
|---|---|
| 36389 | Muhammad Sufyan Siddiqui |
| 36374 | Muhammad Mudassir |
