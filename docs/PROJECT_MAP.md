# Pharma DWH Project Map

This guide explains where the project code lives, where data travels, and which
SQL files implement the analytical queries. Phase 2 (Inventory, Expiry &
Replenishment) is covered in [Phase 2 at a glance](#phase-2-at-a-glance) and
[Phase 2 one-time setup](#phase-2-one-time-setup).

## Suggested teammate walkthrough

Use this order to understand the project without trying to read every directory:

1. Read [`SDI.Excel.xlsx`](../SDI.Excel.xlsx) for source-to-target mapping,
   transformation rules, fact grains, dimensions, and measures. The
   [design review](design/phase1_sdi_review.md) explains why key modeling
   decisions were made.
2. Use the end-to-end flow below to orient yourself, then trace one generated
   batch through the linked generator, ingestion, Airflow, and SQL components.
3. Compare the workbook's design with the executable Python and SQL. The
   workbook describes the model; the code and SQL implement the pipeline.
4. Finish with the BI and observability outputs, and distinguish implemented
   Phase 1 SDI from the future-phase scaffolding called out below.

## Analytical query location

The Gold SDI analytical queries are SQL files under
[`sql/gold/sdi/queries/`](../sql/gold/sdi/queries/):

| Question | Star-schema query | Summary-table query |
|---|---|---|
| Forecast vs. actual demand | `q1_forecast_vs_actual.sql` | `q1_forecast_vs_actual_summary.sql` |
| Revenue and margin by channel | `q2_channel_revenue_margin.sql` | `q2_channel_revenue_margin_summary.sql` |
| Fast and slow movers | `q3_fast_slow_movers.sql` | `q3_fast_slow_movers_summary.sql` |

[`src/pharma_dwh/observability/metrics.py`](../src/pharma_dwh/observability/metrics.py)
executes each SQL file against `gold.duckdb`, measures duration and result count,
and writes query-run metrics to PostgreSQL
`pharma_dwh.observability.query_log`. Grafana reads those metrics from Postgres;
Grafana does not directly query the DuckDB warehouse.

## BI and observability outputs

- **Superset** reads the Gold DuckDB file for the published **Sales and Demand
  Intelligence** dashboard: hospital forecast vs. consumption, quarterly
  channel revenue/margin, and fast/slow medicine movers. Superset keeps the
  live dashboard in its metadata database.
- [`bi/superset/sales_demand_intelligence.zip`](../bi/superset/sales_demand_intelligence.zip)
  is an export/import bundle for backup or migration. It is not used to serve
  the live dashboard.
- **Grafana** reads PostgreSQL `observability` metrics for engineering
  dashboards. It does not render the Gold analytical result sets.

## End-to-end data path

The solid path below is the implemented Phase 1 batch flow. The generator is
triggered manually for one month; the watcher and API load its files; Bronze and
Silver run on Airflow's five-minute schedule; a successful Silver update emits
an Airflow Asset that triggers Gold.

```mermaid
flowchart LR
    SRC["data/source/*.csv<br/>historical seed input"]
    SEED["seed.py<br/>initial CSV load"]
    GEN["Airflow: generate_batch<br/>period e.g. 2026-02"]
    GENPY["generator/generate.py"]
    LAND["data/landing/batch/*.xlsx"]
    WATCH["ingestion-watcher"]
    API["ingestion-api<br/>POST /ingest"]
    ODS[("Postgres pharma_dwh<br/>schema ods")]
    OBS[("Postgres pharma_dwh<br/>schema observability")]
    ARCH["data/archive/<br/>or data/rejected/"]
    BRONZE["Airflow: phase1_ods_bronze_silver<br/>ODS → Bronze task"]
    BSQL["sql/bronze/load/*.sql"]
    BDB[("warehouse/bronze.duckdb")]
    SILVER["Silver task<br/>validation + normalization"]
    SSQL["sql/silver/transform/*.sql"]
    SDB[("warehouse/silver.duckdb")]
    ASSET["Asset: phase1_silver_sdi"]
    GOLD["Airflow: phase1_gold_sdi"]
    GSQL["sql/gold/sdi/ddl + load"]
    GDB[("warehouse/gold.duckdb")]
    QSQL["sql/gold/sdi/queries/*.sql<br/>base + summary"]
    METRICS["observability/metrics.py"]
    GRAF["Grafana<br/>DE metrics dashboards"]
    SUPER["Superset<br/>BI on Gold"]
    NOTE["notebooks/eda_silver.ipynb<br/>read-only Silver EDA"]

    SRC --> SEED --> ODS
    SRC --> GENPY
    GEN --> GENPY --> LAND --> WATCH --> API --> ODS
    API --> OBS
    WATCH --> ARCH
    ODS --> BRONZE --> BSQL --> BDB
    BRONZE --> OBS
    BDB --> SILVER --> SSQL --> SDB
    SDB --> ASSET --> GOLD --> GSQL --> GDB
    GOLD --> QSQL --> METRICS
    GDB --> QSQL
    METRICS --> OBS --> GRAF
    GDB --> SUPER
    SDB --> NOTE
```

### One generated refresh, step by step

1. **Trigger generation.** In Airflow, trigger `generate_batch` and provide a
   `period` such as `2026-02`. The DAG calls
   [`src/pharma_dwh/generator/generate.py`](../src/pharma_dwh/generator/generate.py),
   which reads the historical source CSVs and writes master, pharmacy-sales,
   and hospital-demand `.xlsx` files into `data/landing/batch/`.
2. **Load ODS.** The
   [`ingestion-watcher`](../src/pharma_dwh/ingestion/watcher/runner.py) sees
   completed workbooks and posts them to the internal FastAPI endpoint in
   [`ingestion/api/app.py`](../src/pharma_dwh/ingestion/api/app.py). The API
   validates and appends their rows to PostgreSQL `ods`, records each file load
   in `observability.batch_load_log`, and responds to the watcher. The watcher
   moves successful files to `data/archive/` and invalid files to
   `data/rejected/`.
3. **Extract ODS to Bronze.** The scheduled DAG
   [`phase1_ods_bronze_silver.py`](../airflow/dags/bronze/phase1_ods_bronze_silver.py)
   calls [`bronze/extract.py`](../src/pharma_dwh/bronze/extract.py) to discover
   successful, not-yet-extracted ODS batches. SQL in `sql/bronze/load/` copies
   their raw rows into `warehouse/bronze.duckdb`. Extraction status is also
   recorded in Postgres `observability.ods_extract_log`.
4. **Validate and normalize Silver.** The next task runs
   [`silver/transform.py`](../src/pharma_dwh/silver/transform.py) and the SQL in
   `sql/silver/transform/`. Valid typed rows go into
   `warehouse/silver.duckdb`; invalid rows and their reason codes go to Silver
   quarantine, while non-blocking quality issues go to Silver warnings.
5. **Build Gold and serve analytics.** On successful Silver processing, the DAG
   emits the `phase1_silver_sdi` Asset. The
   [`phase1_gold_sdi`](../airflow/dags/gold/sdi/phase1_gold_sdi.py) DAG then
   runs Gold dimension and fact SQL, validates the star schema, refreshes the
   monthly summary tables, runs the six analytical query files, and records
   query/storage metrics. Gold tables are in `warehouse/gold.duckdb`.
6. **View the outputs.** Superset is configured to read Gold for BI dashboards.
   Grafana reads Postgres `observability` for engineering metrics (including
   query performance, not the Gold query result sets). The EDA notebook reads
   Silver locally and read-only.

The batch watcher/API and Airflow tasks have separate jobs: the watcher loads
files into ODS; the scheduled Bronze/Silver DAG moves newly ingested ODS batches
through the warehouse layers.

## Directory map

```text
pharma-dwh/
├── airflow/
│   ├── config/                         Airflow configuration mounts
│   ├── dags/
│   │   ├── ingestion/seed_ods_dag.py    Manual: load any seed CSV the ODS does not have yet
│   │   ├── generation/generate_batch_dag.py
│   │   │                                   Creates one monthly workbook batch
│   │   ├── bronze/phase1_ods_bronze_silver.py
│   │   │                                   Scheduled ODS → Bronze → Silver DAG
│   │   ├── gold/sdi/phase1_gold_sdi.py  Asset-triggered SDI Gold + query/metrics DAG
│   │   ├── gold/inventory/phase2_gold_ier.py
│   │   │                                   Asset-triggered IER Gold + Power BI tables DAG
│   │   └── common/, ingestion/, silver/,
│   │       gold/{traceability,conformed,constellation}/
│   │                                   Reserved DAG areas; currently scaffolding
│   ├── logs/                           Runtime Airflow task and scheduler logs
│   └── plugins/                        Airflow plugin mount
├── bi/
│   ├── grafana/
│   │   ├── dashboards/
│   │   │   ├── de_1_batch_ingestion.json
│   │   │   ├── de_2_storage.json
│   │   │   └── de_3_query.json
│   │   └── provisioning/
│   │       ├── dashboards/dashboards.yml
│   │       └── datasources/postgres.yml
│   ├── superset/
│   │                                   sales_demand_intelligence.zip (export/import bundle)
│   └── screenshots/                    Report/demo screenshots
├── data/
│   ├── source/                         Historical 01–07 source CSVs (local dataset)
│   ├── landing/batch/                  Generator or user-supplied .xlsx files
│   ├── landing/stream/                 Reserved for streaming event batches
│   ├── archive/                        Successfully ingested workbooks
│   └── rejected/                       Invalid workbooks
├── docs/
│   ├── PROJECT_MAP.md                  This directory and data-flow guide
│   ├── design/phase1_sdi_review.md     Workbook design review
│   ├── diagrams/
│   │   ├── architecture.svg            Editable architecture diagram
│   │   ├── phase1_sdi_star_schema.svg  Editable Phase 1 star-schema diagram
│   │   └── phase2_ier_star_schema.svg  Phase 2 star-schema diagram (+ .png)
│   ├── reference/                      Project and dataset reference material
│   ├── reports/Phase.1.Report.md       Phase 1 report
│   └── presentations/                  Presentation materials
├── infra/
│   ├── airflow/
│   │   ├── Dockerfile                  Airflow image build
│   │   ├── requirements.txt            Project packages in Airflow
│   │   └── constraints-*.txt           Airflow-compatible dependency pins
│   ├── postgres/init/                  First-start Postgres database/schema setup
│   └── superset/
│       ├── Dockerfile                  Superset plus DuckDB/Postgres drivers
│       └── superset_config.py          Superset runtime configuration
├── notebooks/
│   ├── eda_silver.ipynb                Read-only exploration of Silver
│   └── requirements.txt                Local notebook kernel packages
├── scripts/
│   ├── design/
│   │   ├── build_phase1_sdi_xlsx.py    Build the SDI design workbook
│   │   ├── build_phase1_star_schema_svg.py  Build the Phase 1 star-schema diagram
│   │   └── build_phase2_star_schema_svg.py  Build the Phase 2 star-schema diagram
│   ├── check_generated.py              Generator output validation
│   ├── doctor.sh                       Pre/post stack health checks
│   └── upgrade_stack.sh                Existing-stack upgrade helper
├── sql/
│   ├── ods/ddl/
│   │   ├── 01_create_phase1_ods.sql
│   │   └── 02_create_extract_log.sql
│   ├── bronze/
│   │   ├── ddl/01_create_phase1_bronze.sql
│   │   └── load/01-03_extract_*.sql    Incremental source extracts
│   ├── silver/
│   │   ├── ddl/01_create_phase1_silver.sql
│   │   └── transform/01-03_transform_*.sql
│   │                                   Validation, normalization, quarantine
│   ├── gold/sdi/
│   │   ├── ddl/01_create_gold_sdi.sql
│   │   ├── load/01_load_dimensions.sql
│   │   ├── load/02_load_facts.sql
│   │   └── queries/q1-q3_*.sql         Three analytical KPIs, base and summary
│   ├── gold/optimization/
│   │   └── 01_summary_tables.sql       Monthly aggregate tables
│   ├── gold/inventory/                 Phase 2 IER: ddl/, load/, queries/
│   ├── gold/powerbi/                   Power BI views (Phase 1) and tables (Phase 2)
│   ├── silver/derive/                  Derived Silver tables (stock positions)
│   ├── gold/{traceability,conformed,constellation}/
│   │                                   Future mart SQL areas; currently scaffolding
│   └── observability/01_create_de_metrics.sql
│                                       PostgreSQL engineering-metrics DDL
├── src/pharma_dwh/
│   ├── common/config.py                Shared paths and generator settings
│   ├── generator/
│   │   ├── generate.py                 Deterministic monthly workbook generation
│   │   └── schemas.py                  Workbook column/type definitions
│   ├── ingestion/
│   │   ├── seed.py                     Initial CSV → ODS load
│   │   ├── ods.py                      PostgreSQL ODS connection/schema helpers
│   │   ├── api/app.py                  Workbook validation/API → ODS
│   │   ├── watcher/runner.py           Landing-folder watcher and file lifecycle
│   │   └── stream/                     Streaming ingestion area (scaffolding)
│   ├── bronze/extract.py               Python orchestration for Bronze SQL
│   ├── silver/transform.py             Python orchestration for Silver SQL
│   ├── gold/sdi/load.py                Python orchestration and Gold validation
│   ├── gold/inventory/load.py          Phase 2 Gold, summary + Power BI tables, checks
│   ├── maintenance/purge_month.py      Delete generated month(s) from every layer
│   └── observability/metrics.py        Runs Gold queries and writes metrics to Postgres
├── tests/
│   ├── generator/test_generate.py
│   ├── ingestion/
│   │   ├── test_batch_watcher.py
│   │   └── test_xlsx_ingestion.py
│   ├── bronze/test_phase1_sql_pipeline.py
│   └── gold/test_gold_sdi.py
├── warehouse/                          Local DuckDB files; generated/runtime, not Git-tracked
├── docker-compose.yml                  Local Docker services, mounts, profiles and ports
├── .env.example                        Documented environment-variable template
├── .gitignore                          Excludes data, databases, secrets, and runtime files
├── DWH Project.md                      Course plan, requirements, decisions and status
├── README.md                           Setup, daily usage, and troubleshooting
├── SDI.Excel.xlsx                      Phase 1 SDI design workbook
└── Pharma_Cold_Chain_DAWH_BI_Project_Plan.docx
                                        Course project specification
```

Folders marked as scaffolding are reserved for later phases; their presence does
not mean those marts or streaming pipelines are implemented yet. The working
Gold scope is SDI (Phase 1) and IER (Phase 2).

## Phase 2 at a glance

Phase 2 reuses the whole Phase 1 path. There are no new services, containers or
connections; only more tables flow through the same DAG, plus one new Gold DAG.

| Step | What is new | Where |
|---|---|---|
| Source | `02_manufacturing_data`, `03_manufacturer_delivery_data`, `04_warehouse_data` | `data/source/*.csv` |
| Generator | Each period replays the same month of 2025 one year later, with the year added to every ID | `make_phase2` in `src/pharma_dwh/generator/generate.py` |
| ODS | `ods.manufacturing_batch`, `ods.shipment_line`, `ods.warehouse_inventory` (all text) | `sql/ods/ddl/03_create_phase2_ods.sql` |
| Bronze | Same three tables, same incremental pattern | `sql/bronze/ddl/02_*`, `sql/bronze/load/04-06_*` |
| Silver | Typed tables, quarantine and warnings; `plant`, `warehouse`, two junk tables | `sql/silver/ddl/02_*`, `sql/silver/transform/04-06_*` |
| Silver (derived) | `inventory_position`: safety stock, reorder point, max stock, days of supply and stock status per warehouse x medicine x day, rebuilt at the end of every Silver run | `sql/silver/derive/01_inventory_position.sql` |
| Gold | `fact_warehouse_inventory` (daily snapshot), `fact_manufacturer_delivery`, `fact_manufacturing_batch`; `dim_warehouse`, `dim_plant`, 3 junk tables; 12 new columns on the shared `dim_medicine` | `sql/gold/inventory/ddl`, `sql/gold/inventory/load`, `src/pharma_dwh/gold/inventory/load.py` |
| Gold DAG | `phase2_gold_ier`, started by the `phase1_gold_sdi` Asset after Phase 1 Gold validates | `airflow/dags/gold/inventory/phase2_gold_ier.py` |
| Queries | 3 questions, base + summary versions | `sql/gold/inventory/queries/`, `sql/gold/optimization/02_ier_summary_tables.sql` |
| Power BI | 7 star-schema views in schema `powerbi` (2 facts, 5 dimensions), exported as Parquet ([route](design/powerbi_parquet_route.md)); one-page PBIP with 8 relationships, 5 slicers and 5 measures | `sql/gold/powerbi/02_ier_powerbi_views.sql`, `bi/powerbi/ier_pbip/` (edited in Power BI Desktop), guide `design/phase2_ier_powerbi_guide.md` |
| Maintenance | `purge_month` deletes a month from every layer and phase | `src/pharma_dwh/maintenance/purge_month.py` |
| Design | Warehouse design workbook (ReadMe + 6 design sheets, like `SDI.Excel.xlsx`); BI workbook (+ BI.Dynamics, like `SDI.Excel.BI.xlsx`), original and corrected; review notes | `IER.Excel.xlsx`, `IER.Excel.BI_P2.xlsx`, `IER.Excel.BI_P2.Original.xlsx`, `design/phase2_ier_review.md` |

```text
02 batches ──> 03 shipment lines ──> 04 lots in a warehouse (daily)
                                         │
             Silver inventory_position <─┘ (thresholds per warehouse x medicine x day)
                                         │
 Gold: fact_manufacturing_batch, fact_manufacturer_delivery, fact_warehouse_inventory
                                         │
 powerbi.ier_* views (star schema) ──> warehouse/parquet/ier/*.parquet ──> D:\pharma-bi\ier ──> IER.pbip
```

## Phase 2 one-time setup

Only needed once on a stack that already runs Phase 1. No image rebuild and no
new containers: `src/`, `sql/` and `airflow/dags/` are mounted.

1. **Pause** `phase1_ods_bronze_silver` and `phase1_gold_sdi` in Airflow.
2. **Delete the old generated months** (they have no 02/03/04 files):
   `docker compose exec airflow-scheduler python -m pharma_dwh.maintenance.purge_month 2026-01 --and-later --ods`
3. **Get the code:** `git pull` on branch `phase2-ier-design` (or `main` once merged).
4. **Check the source CSVs:** `data/source/` must contain `02_manufacturing_data.csv`,
   `03_manufacturer_delivery_data.csv` and `04_warehouse_data.csv`.
5. **Seed the three new files:** trigger the `seed_ods` DAG. It creates the new ODS tables,
   loads 02/03/04 and skips the files already loaded; its log lists what it loaded.
6. **Unpause** `phase1_ods_bronze_silver`, `phase1_gold_sdi` and the new
   `phase2_gold_ier`. Trigger `phase1_ods_bronze_silver`; both Gold DAGs follow on their own.
7. **Check:** Silver has 561 `manufacturing_batch`, 999 `shipment_line`, 112,184
   `warehouse_inventory` rows and nothing quarantined; all `phase2_gold_ier` tasks are green.
8. **Refreshes:** trigger `generate_batch` with `2026-01`, wait for the six files to
   reach `data/archive/`, trigger `phase1_ods_bronze_silver`; repeat with `2026-02`.
9. **Power BI:** open `bi/powerbi/ier_pbip/IER.pbip` as its README says, then **Refresh**.

## Where a change usually belongs

| If you are changing… | Start here |
|---|---|
| Source-to-ODS workbook loading | `src/pharma_dwh/ingestion/` and `sql/ods/` |
| Bronze extraction behavior | `src/pharma_dwh/bronze/extract.py` and `sql/bronze/` |
| Silver rules, typing, normalization, or quarantine | `sql/silver/transform/` |
| Gold model or loads | `sql/gold/sdi/` or `sql/gold/inventory/`, and the matching `src/pharma_dwh/gold/*/load.py` |
| Phase 2 Power BI model or page | `sql/gold/powerbi/02_ier_powerbi_views.sql` (checks in `gold/inventory/load.py`); the page in Power BI Desktop (`bi/powerbi/ier_pbip/IER.pbip`) |
| Analytical KPI/query logic | `sql/gold/sdi/queries/` |
| Query and storage metric collection | `src/pharma_dwh/observability/metrics.py` and `sql/observability/` |
| Airflow scheduling/dependencies | `airflow/dags/` |
| Grafana dashboards | `bi/grafana/dashboards/` |
| Superset dashboards | Superset UI, then export into `bi/superset/` |
| Silver exploratory analysis | `notebooks/eda_silver.ipynb` |
