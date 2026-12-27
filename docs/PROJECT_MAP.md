# Pharma DWH Project Map

Where the code lives, how one batch travels through the pipeline, and which files implement each mart. Setup and running: [README.md](../README.md). Requirements and design decisions: [DWH Project.md](../DWH%20Project.md).

## Suggested walkthrough

1. Read a design workbook (start with [`SDI.Excel.xlsx`](../SDI.Excel.xlsx)) for the source-to-target mapping, fact grains, dimensions and measures.
2. Follow the [end-to-end data path](#end-to-end-data-path) below and trace one generated month through the generator, ingestion, Bronze, Silver and Gold.
3. Compare the workbook's design with the SQL in `sql/` and the Python in `src/`. The workbook describes the model; the SQL is what the pipeline runs.
4. Finish with the outputs: the Grafana DE dashboards, the Power BI dashboards and the phase reports.

## End-to-end data path

```mermaid
flowchart LR
    SRC["data/source/*.csv<br/>historical seed (2023-2025)"]
    SEED["Airflow: seed_ods"]
    GEN["Airflow: generate_batch<br/>period e.g. 2026-05"]
    LAND["data/landing/batch/*.xlsx<br/>7 files per month"]
    WATCH["ingestion-watcher"]
    API["ingestion-api<br/>POST /ingest"]
    ODS[("Postgres<br/>schema ods")]
    OBS[("Postgres<br/>schema observability")]
    ARCH["data/archive/<br/>or data/rejected/"]
    BS["Airflow: phase1_ods_bronze_silver<br/>every 5 min"]
    BDB[("bronze.duckdb")]
    SDB[("silver.duckdb")]
    G1["phase1_gold_sdi"]
    G2["phase2_gold_ier"]
    G3["phase3_gold_tci"]
    G4["phase4_master<br/>IIC constellation"]
    GDB[("gold.duckdb")]
    PQ["warehouse/parquet/ (one folder per mart)<br/>+ copy in POWERBI_DIR"]
    PBI["Power BI<br/>SDI, IER, TCI, IIC"]
    GRAF["Grafana<br/>DE 1, DE 2, DE 3"]

    SRC --> SEED --> ODS
    GEN --> LAND --> WATCH --> API --> ODS
    WATCH --> ARCH
    API --> OBS
    ODS --> BS --> BDB --> SDB
    SDB -- "Asset phase1_silver_sdi" --> G1
    G1 -- "Asset phase1_gold_sdi" --> G2
    G2 -- "Asset phase2_gold_ier" --> G3
    G3 -- "Asset phase3_gold_tci" --> G4
    G1 & G2 & G3 & G4 --> GDB
    G1 & G2 & G3 & G4 --> PQ --> PBI
    BS & G1 & G2 & G3 & G4 --> OBS --> GRAF
```

### One generated month, step by step

1. **Generate.** `generate_batch` with a `period` calls [`generator/generate.py`](../src/pharma_dwh/generator/generate.py). It replays the same month of 2025 one year later (the year added to every ID) and writes one `.xlsx` per source (01 to 07) into `data/landing/batch/`, under a temporary name first.
2. **Ingest.** The [watcher](../src/pharma_dwh/ingestion/watcher/runner.py) posts each finished file to the [API](../src/pharma_dwh/ingestion/api/app.py), which checks the headers, appends the rows to the matching `ods` table and logs the load in `observability.batch_load_log`. The file moves to `data/archive/` (or `data/rejected/`).
3. **Bronze.** Every 5 minutes, [`phase1_ods_bronze_silver`](../airflow/dags/bronze/phase1_ods_bronze_silver.py) copies the successful, not-yet-extracted ODS batches into `bronze.duckdb` ([`bronze/extract.py`](../src/pharma_dwh/bronze/extract.py), `sql/bronze/load/`).
4. **Silver.** The same DAG types, validates, deduplicates and normalizes the rows ([`silver/transform.py`](../src/pharma_dwh/silver/transform.py), `sql/silver/transform/`). Bad rows go to `quarantine_rows`, non-blocking issues to `dq_warnings`. It then rebuilds the stock positions (`sql/silver/derive/01_inventory_position.sql`) and emits the Asset `phase1_silver_sdi`.
5. **Gold, mart by mart.** Each Gold DAG builds its dimensions and facts, runs its checks (the run fails on any bad row), refreshes its summary tables, runs and times its queries, records storage metrics, and exports its Power BI views as Parquet. It then emits an Asset that starts the next mart.
6. **Outputs.** Power BI reads the Parquet files (click **Refresh**); Grafana reads `observability` every 30 seconds.

## The marts at a glance

| | Phase 1 SDI | Phase 2 IER | Phase 3 TCI | Phase 4 IIC (bonus) |
|---|---|---|---|---|
| Sources | 01, 05, 06 | 02, 03, 04 | 07 (+ Phase 2 facts) | Gold facts of Phases 1 to 3 |
| ODS / Bronze / Silver SQL | `01_*` … `03_*` | `02_*` / `04-06_*`, `silver/derive/` | `03_*` / `07_*` | none (reads Gold only) |
| Gold SQL | `sql/gold/sdi/` | `sql/gold/inventory/` | `sql/gold/traceability/` | `sql/gold/constellation/` |
| Gold Python | `gold/sdi/load.py` | `gold/inventory/load.py` | `gold/traceability/load.py` | `gold/constellation/load.py` |
| DAG | `gold/sdi/phase1_gold_sdi.py` | `gold/inventory/phase2_gold_ier.py` | `gold/traceability/phase3_gold_tci.py` | `orchestration/phase4_master.py` |
| Started by | Asset `phase1_silver_sdi` | Asset `phase1_gold_sdi` | Asset `phase2_gold_ier` | Asset `phase3_gold_tci` |
| Summary tables | `optimization/01_summary_tables.sql` | `optimization/02_ier_summary_tables.sql` | `optimization/03_tci_summary_tables.sql` | none: the position fact is the pre-joined table |
| Power BI views | `powerbi/01_create_powerbi_views.sql` | `powerbi/02_ier_powerbi_views.sql` | `powerbi/03_tci_powerbi_views.sql` | `powerbi/04_iic_powerbi_views.sql` |
| Parquet | `warehouse/parquet/sdi/` | `warehouse/parquet/ier/` | `warehouse/parquet/tci/` | `warehouse/parquet/iic/` |
| Dashboard | `bi/powerbi/pbip/SDI_Final.pbix` | `bi/powerbi/ier_pbip/` | `bi/powerbi/tci_pbip/` | `bi/powerbi/iic_pbip/` |
| Design workbook | `SDI.Excel.xlsx` | `IER.Excel.xlsx` | `TCI.Excel.xlsx` | `IIC.Excel.xlsx` |

## Analytical queries

Every query file lives in `sql/gold/<mart>/queries/`. [`observability/metrics.py`](../src/pharma_dwh/observability/metrics.py) runs each one against `gold.duckdb`, times it and writes the result to `observability.query_log` (Grafana DE 3). Grafana never queries DuckDB itself.

| Mart | Q1 | Q2 | Q3 |
|---|---|---|---|
| SDI | `q1_forecast_vs_actual` | `q2_channel_revenue_margin` | `q3_fast_slow_movers` |
| IER | `q1_warehouse_stockout_overstock` | `q2_near_expiry_risk_matrix` | `q3_fefo_replenishment_otif` |
| TCI | `q1_zone_excursion_heatmap` | `q2_carrier_scorecard` | `q3_lot_trace_exposure` |
| IIC | `q1_replenishment_worklist` | `q2_demand_drill_across` | `q3_transfer_opportunities` |

SDI, IER and TCI queries each have a `_summary` version that reads the summary tables.

## Directory map

```text
pharma-dwh/
├── airflow/dags/
│   ├── ingestion/seed_ods_dag.py           Manual: load the seed CSVs the ODS does not have yet
│   ├── generation/generate_batch_dag.py    Manual: one month of .xlsx files (all 7 sources)
│   ├── bronze/phase1_ods_bronze_silver.py  Every 5 min: ODS → Bronze → Silver, all sources
│   ├── gold/sdi/phase1_gold_sdi.py         Asset-triggered marts …
│   ├── gold/inventory/phase2_gold_ier.py
│   ├── gold/traceability/phase3_gold_tci.py
│   └── orchestration/phase4_master.py      … and the constellation (retries, timeouts, Deadline Alert)
├── bi/
│   ├── grafana/dashboards/                 de_1_batch_ingestion.json, de_2_storage.json, de_3_query.json
│   ├── grafana/provisioning/               Postgres data source and dashboard folder
│   ├── powerbi/pbip/                       SDI: SDI_Final.pbix (final); SDI.pbip is the first generated version
│   ├── powerbi/{ier,tci,iic}_pbip/         IER, TCI, IIC Power BI projects (.pbip, and .pbix copies)
│   ├── superset/                           Phase 1 Superset export (no longer used)
│   └── screenshots/                        Refresh screenshots; report/ holds the cropped copies the reports use
├── data/                                   source/ (dataset, not in Git), landing/, archive/, rejected/
├── docs/
│   ├── PROJECT_MAP.md                      This file
│   ├── reports/                            Phase reports (.md source + .pdf) and report.css
│   ├── diagrams/                           Architecture, star schemas, constellation, KPI trees (.svg/.png, hand-drawn .png)
│   ├── design/                             Power BI build notes, Parquet route, design reviews
│   └── reference/                          DAWH BI template
├── infra/                                  Airflow and Superset Dockerfiles, Postgres init script
├── notebooks/eda_silver.ipynb              Read-only exploration of Silver
├── scripts/
│   ├── doctor.sh, upgrade_stack.sh         Health checks and stack upgrade
│   ├── check_generated.py                  Checks a generated month
│   └── design/                             Built the workbooks, diagrams and first dashboard versions (not re-run)
├── sql/
│   ├── ods/ddl/                            01-04: ODS tables per phase, extract log
│   ├── bronze/{ddl,load}/                  Raw history tables, incremental extracts 01-07
│   ├── silver/{ddl,transform,derive}/      Typing, validation, quarantine 01-07; stock positions
│   ├── gold/{sdi,inventory,traceability,constellation}/{ddl,load,queries}/
│   ├── gold/optimization/                  Summary tables per mart
│   ├── gold/powerbi/                       Power BI views per mart
│   └── observability/                      DE metrics tables (Postgres)
├── src/pharma_dwh/
│   ├── common/config.py                    Paths, connections, DuckDB caps
│   ├── generator/                          Month generator and column schemas
│   ├── ingestion/                          seed.py, ods.py, api/app.py, watcher/runner.py
│   ├── bronze/extract.py, silver/transform.py
│   ├── gold/{sdi,inventory,traceability,constellation}/load.py
│   ├── observability/                      metrics.py (queries, storage), alerts.py (Deadline Alert callback)
│   └── maintenance/purge_month.py          Delete generated month(s) from every layer
├── tests/                                  generator, ingestion, SQL pipeline, Gold SDI and IER
├── warehouse/                              *.duckdb (not in Git), parquet/<mart>/ (committed)
├── *.Excel.xlsx, *.Excel.BI*.xlsx          Design and BI workbooks per phase
├── DAWH.*.Template*.xlsx, *.docx           Course templates and project spec
├── docker-compose.yml, .env.example
├── DWH Project.md                          Requirements, source data, design decisions
└── README.md                               Deliverables, quick look, setup, running, troubleshooting
```

## Where a change usually belongs

| If you are changing… | Start here |
|---|---|
| Workbook loading into the ODS | `src/pharma_dwh/ingestion/` and `sql/ods/` |
| Bronze extraction | `src/pharma_dwh/bronze/extract.py` and `sql/bronze/` |
| Silver rules, typing or quarantine | `sql/silver/transform/` |
| A Gold model or load | `sql/gold/<mart>/` and the matching `src/pharma_dwh/gold/<mart>/load.py` |
| What Power BI receives | `sql/gold/powerbi/0N_*_powerbi_views.sql` (checks in the mart's `load.py`) |
| A dashboard page | Power BI Desktop on the `.pbip`, then copy it back (README Part E) |
| Query logic | `sql/gold/<mart>/queries/` |
| DE metric collection | `src/pharma_dwh/observability/metrics.py` and `sql/observability/` |
| DAG scheduling and order | `airflow/dags/` (Assets link the marts) |
| Grafana dashboards | `bi/grafana/dashboards/` |
| The generator | `src/pharma_dwh/generator/generate.py` |
