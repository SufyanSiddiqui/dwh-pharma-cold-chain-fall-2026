# Phase 1 Report: Sales & Demand Intelligence (SDI) Data Mart

**Course project:** Pharma Cold Chain DWH + BI Pipeline | **Scope:** Phase 1, from source files up to the query layer

## 1. Overview and architecture

We built an automated pipeline for a pharmaceutical cold supply chain. Phase 1 covers the Sales & Demand Intelligence mart. It uses three sources: master data (01), pharmacy sales (05) and hospital demand (06).

The pipeline follows the medallion pattern:

![Architecture](../diagrams/architecture.png)

| Layer | Technology | Content |
|---|---|---|
| ODS (source side) | PostgreSQL `ods` schema | Raw rows as ingested from the files, plus a batch log |
| Bronze | `bronze.duckdb` | Immutable, append-only copy of what was extracted from the ODS, tagged with batch id and extraction time |
| Silver | `silver.duckdb` | Typed, cleaned, validated data. Invalid rows go to `quarantine_rows` with a reason code |
| Gold | `gold.duckdb` | SDI star schema, summary tables, query layer |
| Observability | PostgreSQL `observability` schema | Metrics read by the Grafana DE dashboards |

Why two engines: Postgres handles many small writes (watcher, API, metrics) and Grafana reads it natively. DuckDB is columnar and fast for the large batch transformations. Each layer is its own file, so BI readers on Gold are never blocked by the frequent Bronze and Silver loads. Everything runs in Docker (Airflow 3, Postgres 18, Grafana 13, DuckDB 1.5).

## 2. Airflow pipeline design

### 2.1 Components

| Component | Trigger | Purpose |
|---|---|---|
| `generate_batch` DAG | Manual, parameter `period` (e.g. 2026-01) | Writes three `.xlsx` files for a new month into `data/landing/batch/` |
| File watcher (always on) | New file in the landing folder | Waits until the file size is stable, then posts it to the API |
| Ingestion API (FastAPI, always on) | `POST /ingest` | Validates headers, bulk loads into `ods.*`, writes `observability.batch_load_log` |
| `phase1_ods_bronze_silver` DAG | Every 5 minutes | ODS to Bronze, then Bronze to Silver |
| `phase1_gold_sdi` DAG | Airflow Asset `phase1_silver_sdi`, produced by the Silver task | Silver to Gold, checks, summary tables, query timings, storage snapshot |

The watcher and API run as services, not DAGs, because they must react the moment a file arrives. Airflow handles the work that is scheduled or depends on other tasks.

### 2.2 Data flow

1. The generator writes a workbook. The watcher posts it to the API. On success the file moves to `data/archive/`. On a validation error it moves to `data/rejected/`.
2. The API stores the SHA-256 of each file. A file already loaded successfully is answered with `skipped`, so a re-delivered file cannot create duplicates.
3. Every 5 minutes Airflow extracts new successful ODS batches into Bronze, then transforms new Bronze batches into Silver.
4. The Silver task declares the Asset as its outlet. Airflow then starts `phase1_gold_sdi` with no polling and no fixed delay.
5. Gold runs six tasks in sequence: `build_dimensions`, `load_facts`, `validate_gold`, `refresh_summary_tables`, `run_analytical_queries`, `record_storage_metrics`.

### 2.3 Design decisions

- **Incremental and idempotent.** ODS to Bronze works per successful ingestion batch id, not by timestamp. A ledger table commits in the same DuckDB transaction as the copied rows. Silver does the same with `processed_bronze_batches`. Re-running a finished batch does nothing. Gold inserts only facts that are not yet there (`SalesTransactionID` is the key) and only adds new dimension versions, so surrogate keys never change.
- **One transaction per SQL file.** Each load runs in `BEGIN ... COMMIT` and rolls back on error, so a failed task leaves no half-loaded data.
- **Single writer.** DuckDB allows one writer per file. Every task that touches a DuckDB file uses the `duckdb_writer` pool, which has one slot, so writes never collide. Each task opens its own connection and closes it at the end, which releases the file lock between tasks.
- **Why tasks are split.** Each task has one job and a clear failure point. If `validate_gold` fails, we retry only that step, not the whole load. The task graph shows where a run stopped. Python only opens connections and runs SQL files. The logic lives in `sql/`, which is easy to read and review.
- **Retries and limits.** All tasks have 2 retries, 1 minute apart, and a 30 minute timeout. `max_active_runs=1` prevents overlapping runs and `catchup=False` avoids a backlog of old runs. The watcher retries a failed post after 1, 2, 4, 8 and 16 seconds, then again after 60 seconds, and rejects a file after 10 failed rounds.
- **Gold validation gate.** Nine checks must return zero bad rows: row counts against Silver, no unknown (-1) keys, positive quantity and price, exactly one current version per medicine and hospital, and no overlapping SCD2 versions. If a check fails, the task fails and the summary tables are not refreshed.

## 3. Star schema summary

Full column-level design is in **SDI.Excel.xlsx**. The diagram is `docs/diagrams/phase1_sdi_star_schema.png`.

![SDI star schema](../diagrams/phase1_sdi_star_schema.png)

| Table | Type | Grain / note | Rows (test warehouse) |
|---|---|---|---|
| `fact_sales` | Transaction fact | One row per sale | 524,000 |
| `fact_hospital_demand` | Periodic snapshot fact | Hospital x medicine x month | 28,728 |
| `dim_date` | Date dimension, SCD0 | Calendar 2023-2029 | 2,558 |
| `dim_medicine` | SCD2 | New version when price, cost or status changes | 74 versions of 64 medicines |
| `dim_hospital` | SCD2 | New version when beds, ICU beds or occupancy change | 13 |
| `dim_pharmacy` | SCD1 | Overwritten in place | 61 |
| `dim_location` | Outrigger | City / state / region | 19 |
| `junk_sales_profile` | Junk dimension | Channel group, channel, customer, payer, payment, promotion, flags, status | 4,199 |
| `junk_demand_status` | Junk dimension | Request and formulary status | 7 |

Role-playing date views: `dim_sales_date`, `dim_delivery_date`, `dim_expiry_date` (all on `fact_sales`) and `dim_demand_month`. Facts look up the dimension version valid on the sale date or demand month. Key -1 is the "Unknown" member of each dimension. Order, delivery, lot and batch ids are kept as degenerate dimensions for Phase 3 traceability.

## 4. Data-engineering dashboards (Grafana)

Grafana reads only the Postgres `observability` schema. Dashboards refresh every 30 seconds. Every number below comes from a SQL query stored in `bi/grafana/dashboards/`.

### 4.1 DE 1 - Batch Ingestion (ODS)

![DE 1 - Batch Ingestion](../../bi/screenshots/de_1_batch_ingestion.png)

Source: `observability.batch_load_log`, one row per file load, written by the ingestion API.

| Metric | Computation |
|---|---|
| Batch success rate | succeeded / (succeeded + failed) x 100. Running loads are not counted |
| Batches attempted | Count of log rows in the time range |
| Rows loaded | Sum of `rows_loaded` for succeeded loads |
| Average load duration | Average `duration_ms` / 1000 for succeeded loads |
| Load duration per file | `finished_at - started_at` per file (read, parse, insert), last 25 files |
| Rows processed per batch | `rows_read` against `rows_loaded` per file |

Panels: four stat tiles, a bar chart of load duration per file, a bar chart of rows read vs loaded, a line chart of duration over time by target table, and a table of the last 50 batches with error messages.

**Story.** When a new month is generated, three new bars appear, one per file. The sales file (12,000 rows) takes longer than the small master file. Rows read equal rows loaded for healthy loads. A gap between the two bars, or a failed row in the table, shows a rejected file and the reason. The success rate tells us whether ingestion is reliable.

### 4.2 DE 2 - Storage & Staging

![DE 2 - Storage & Staging](../../bi/screenshots/de_2_storage.png)

Source: `observability.storage_snapshot`. The Gold task `record_storage_metrics` writes one snapshot per Gold run. The tiles and charts read the latest snapshot. The time series reads all snapshots.

| Metric | Computation |
|---|---|
| Gold dimension + fact rows | Sum of `COUNT(*)` over all Gold dim, fact and junk tables |
| Total storage footprint (MB) | Postgres database size (`pg_database_size`) plus the file size of `bronze.duckdb`, `silver.duckdb` and `gold.duckdb` |
| Date coverage (days) | Latest minus earliest fact date in Gold |
| Distinct year-months | Distinct months in the Gold fact tables |
| Gold storage by source domain | Share of Gold dimension + fact rows per domain (master data, pharmacy sales, hospital demand, shared) |
| Footprint by layer | MB per layer file |
| Gold table row counts | Row count per Gold table |
| Fact rows over time | `fact_sales` and `fact_hospital_demand` row count per snapshot |

Panels: four stat tiles, a pie chart (domain share), bar charts (MB by layer, Gold rows), a line chart (fact growth) and a detail table with rows, MB and first/last date per table (DuckDB table MB = storage blocks used x 256 KB).

**Story.** It shows where the data lives and how it grows. Sales dominate the fact rows (about 95%). Each refresh adds a step to the fact line and one month to the coverage tiles. The layer chart shows what each stage costs in disk space, for example Postgres against the three DuckDB files. The table lets us check that Bronze, Silver and Gold row counts agree.

### 4.3 DE 3 - Analytical Query Layer

![DE 3 - Analytical Query Layer](../../bi/screenshots/de_3_query.png)

Source: `observability.query_log`. The Gold task `run_analytical_queries` runs every file in `sql/gold/sdi/queries/`, wraps each in `time.perf_counter()` and logs name, variant (`base` star schema or `summary` table), duration, row count and status.

| Metric | Computation |
|---|---|
| Queries today | Count of log rows since midnight |
| Query error rate | failed / executed x 100 |
| Avg time, star schema | Average `duration_ms` of succeeded `base` runs |
| Avg time, summary tables | Average `duration_ms` of succeeded `summary` runs |
| Execution time per query | Average ms per query, base vs summary side by side |

Panels: four stat tiles, a grouped bar chart per query, a daily query count line, a line chart of every run's duration and a table of recent executions with errors.

**Story.** For each of the three business queries, the summary-table bar is lower than the star-schema bar, which shows the effect of pre-aggregation. The error rate stays at 0 while the Gold schema is healthy. A rising line would warn that growing data is slowing a query. Section 5 gives the numbers.

## 5. Query layer and optimization

### 5.1 Business queries

| Query | Question | Output |
|---|---|---|
| Q1 `q1_forecast_vs_actual` | Does hospital consumption match the forecast, and how much demand is unfulfilled? | Per month, region and disease category: forecast, consumed, consumption/forecast ratio, fulfillment %, unfulfilled packs and value (USD at wholesale price) |
| Q2 `q2_channel_revenue_margin` | How do Retail, Hospital and E-commerce compare? | Per quarter and channel group: net revenue, gross margin, margin %, revenue share % |
| Q3 `q3_fast_slow_movers` | Which medicines move fastest and slowest? | Top 10 fast and top 10 slow by packs per day over the latest 3 months (a medicine with no sales counts as 0), with therapeutic class and cold-chain flag |

Each query has two versions: `base`, a star join on the fact table and dimensions, and `summary`, which reads a pre-aggregated table.

### 5.2 Optimization: summary tables

DuckDB has no materialized views, so two plain tables take that role. They are rebuilt after every Gold load.

| Table | Grain | Rows | Serves |
|---|---|---|---|
| `agg_sales_month` | Month x medicine x channel group | 6,157 (from 524,000 sales) | Q2, Q3 |
| `agg_demand_month` | Month x hospital x disease category | 3,192 (from 28,728 demand rows) | Q1 |

All measures in them are additive, so any coarser grouping can be computed from them without changing the result. Current medicine and hospital names are joined in when the table is built, so the queries need no joins. `agg_demand_month` also stores the unfulfilled demand value (USD), computed at build time with the medicine price version valid in each month. Ratios are not stored; the queries compute them.

### 5.3 Measured timings

Local test on 524,000 sales rows:

| Query | Base (ms) | Summary (ms) | Speed-up |
|---|---|---|---|
| Q1 forecast vs actual | 6.4 | 3.7 | 1.7x |
| Q2 channel revenue and margin | 4.8 | 1.5 | 3.2x |
| Q3 fast vs slow movers | 4.6 | 1.3 | 3.5x |

Base and summary versions return identical results for all three queries. Every version runs far below the sub-second target in the spec. The gain is small in absolute terms because DuckDB is already fast at this size. Summary tables matter more as data grows, since their size depends on months, not sales rows.

### 5.4 Findings

- **Cold chain.** All three cold-chain medicines (Insulin Glargine, Semaglutide, Insulin Aspart) are among the 10 slowest movers in the latest three months (164, 241 and 284 packs). Slow sales on products that need refrigeration means a higher risk of expiry waste. This links to the Phase 2 inventory mart.
- **Fast movers.** Levetiracetam, Duloxetine and Donepezil lead, at 11 to 21 packs per day.
- **Channels.** Retail brings about 60% of net revenue, Hospital about 23% and E-commerce about 17%. Gross margin % is almost the same in all three channels (about 23.4%), a property of the synthetic data.
- **Demand (all months).** Hospital consumption is about 1.01 times the forecast overall. About 92.7% of requested quantity is received. The unfulfilled demand is about 2,566 packs, worth roughly USD 18,000 at wholesale price.

## 6. Data refresh evidence

The generator writes one month per run, using a fixed seed, so the same period always gives the same data. It reuses existing deliveries and hospitals, so referential integrity holds. We ran two periods:

| Period | New sales | New hospital-demand rows | Medicine price changes | `fact_sales` after load |
|---|---|---|---|---|
| Historical load (2023-2025) | 500,000 | n/a | n/a | 500,000 |
| 2026-01 | 12,000 | 756 | 5 | 512,000 |
| 2026-02 | 12,000 | 756 | 5 | 524,000 |

The 10 price changes created 10 new SCD2 medicine versions (`dim_medicine` has 10 non-current versions). Old sales keep the price version valid on their date. New sales use the new version. On the dashboards, each period adds three files to DE 1, a new step to the fact line and one more month to DE 2, and new query runs in DE 3.

Each refresh adds only new rows: nothing is reloaded and no surrogate key changes. No row was quarantined in Silver, either in the supplied data or in the generated data. Silver logged 2 warnings (`HOSPITAL_STOCK_BALANCE`), both from the generated periods.

## 7. Assumptions

1. **Scope.** Phase 1 uses sources 01, 05 and 06. The spec gives no dataset scope, so we inferred it from the sales and hospital topic.
2. **Initial load.** The historical load uses the CSV files, which hold the same data as the Excel files. Parsing the large Excel file is too slow. Generated incremental batches are `.xlsx`, which meets the Excel ingestion requirement.
3. **ODS and Bronze both hold the raw data.** The ODS is the operational copy and can be corrected or purged. Bronze is the immutable history of what the warehouse received and when.
4. **Streaming dashboard deferred.** The streaming ingestion dashboard is deferred to Phase 3. Phase 1 sources are batch files, and the IoT stream belongs to Phase 3.
5. **Success rate.** Batch success rate counts only attempts that reach the batch log. A file that never reaches the API, or is still being written, is not counted.
6. **Storage size.** All DuckDB tables share one file per layer, so per-table MB is estimated as the storage blocks a table uses x the 256 KB block size (small tables round up to one block). The domain breakdown uses row share; exact MB is reported per database file and per Postgres table.
7. **Query timings.** Timings come from the Airflow query runner (`perf_counter` around each query), not from Grafana's own queries against Postgres.
8. **Date coverage.** The data covers 2023-2025. Coverage extends into 2026 because of the generated periods, and each refresh adds one month.
9. **Channel group.** Retail, Hospital and E-commerce are derived from sales channel and pharmacy type, because the source has no such field.
10. **Generated data.** Generated sales reuse existing deliveries and lots, so no new warehouse lots are created in Phase 1. Margin percentages are synthetic.
11. **Environment.** Timings are from a local test machine, not the Docker stack, and will differ by hardware.
12. **Gold is append-only.** Facts are inserted once and never updated. Corrections are expected to arrive as new rows, and a generated period cannot be loaded twice. A price change that arrives after sales of the same period were already loaded would not re-point those sales to the new version (late-arriving dimension); our generator always writes the master file first, so this does not occur.
13. **Revenue and margin.** Revenue is `NetSalesAmountUSD` (gross minus discount). Sales tax is excluded. Returns are not netted out of net sales in the source, so `ReturnedQuantityPacks` is kept as its own measure. `GrossMarginUSD` (net minus COGS) is loaded as supplied, not recomputed. Silver warns if these identities are off by more than 0.01.
14. **Hospital actual demand.** Hospital actual demand is `ConsumedQuantityPacks` from source 06. Hospital-pharmacy sales from source 05 are not added to it, because both describe the same hospitals and would be counted twice.
15. **SCD2 on hospitals.** The hospital SCD2 logic is implemented, but the supplied and generated data have no change in beds, ICU beds or occupancy, so every hospital has one version today. The medicine SCD2 path is exercised by the generated price changes.
16. **Unknown members.** Every dimension has a key -1 "Unknown" row, so facts never hold NULL keys. The Gold checks fail the run if a fact gets -1 for date, medicine, pharmacy, sales profile or demand keys. Hospital key -1 is valid for non-hospital sales.
17. **Calendar.** `dim_date` is generated for 2023-01-01 to 2029-12-31, so batch expiry dates and future generated months find a date row.
18. **Columns not loaded in Phase 1.** PrescriptionID, warehouse, supplier, plant and storage attributes, and delivery OTIF fields belong to later phases.
19. **Units.** All amounts are USD. Dates are calendar dates with no time zone conversion.

## 8. Group members

| Student ID | Name |
|---|---|
| 36389 | Muhammad Sufyan Siddiqui |
| 36374 | Muhammad Mudassir |
