# Phase 2 Report: Inventory, Expiry & Replenishment (IER) Data Mart and Dashboard

**Course project:** Pharma Cold Chain DWH + BI Pipeline | **Scope:** Phase 2, from source files 02/03/04 up to the Power BI dashboard  
**Group:** Muhammad Sufyan Siddiqui (36389) · Muhammad Mudassir (36374)

## 1. The problem and the dashboard brief

**IER problem (dataset guide):** several warehouses supply independent, chain and hospital pharmacies. Some warehouses run into stockouts while others hold excess or slow-moving stock, and stock expires before it is shipped.

| | |
|---|---|
| **Business question** | Where will we run short of stock or let it expire, and is replenishment keeping up? |
| **User** | Regional warehouse and cold-chain operations lead, with the replenishment planner |
| **Decision** | Each day or month: which warehouse to replenish, which lots to ship first or move, which plant to follow up |
| **Sources** | 02 manufacturing batches, 03 plant-to-warehouse shipments, 04 daily warehouse lot snapshots, plus the shared master data (01) |

## 2. Architecture and pipeline

<img src="../diagrams/architecture.png" alt="Architecture" width="52%">

Phase 2 reuses the Phase 1 pipeline: Postgres ODS, then Bronze, Silver and Gold in DuckDB, orchestrated by Airflow in Docker.

| Component | Trigger | Phase 2 work |
|---|---|---|
| `seed_ods` DAG (new) | Manual | Loads any seed CSV the ODS does not have yet (here 02/03/04); skips files already loaded |
| `generate_batch` DAG | Manual, with a `period` | Now also writes 02/03/04 for the month (see §7) |
| `phase1_ods_bronze_silver` DAG | Every 5 minutes | Also moves the three Phase 2 tables through Bronze and Silver, and derives `inventory_position` |
| `phase2_gold_ier` DAG (new) | Airflow Asset, after Phase 1 Gold validates | Dimensions → facts → 10 Gold checks → summary tables and Power BI views (12 checks) → timed queries → storage snapshot → Parquet export |

**Derived in Silver.** Source 04 has no safety stock, reorder point, max stock or days of supply. Silver calculates them per warehouse × medicine × day from the 28-day average of shipped packs and the medicine's `SafetyStockDays`, lead time and review cycle, then sets the stock status (Stockout / Low stock / Normal / Overstock).

**Power BI data route.** The last Gold task writes the Power BI views as Parquet files (kept in the repo under `warehouse/parquet/ier/` and copied to the Power BI folder). Power BI does not hold Parquet files open, so the DAG can refresh the data while the dashboard is open: run the DAG, then click Refresh.

## 3. Star schema

<img src="../diagrams/phase2_ier_star_schema.png" alt="IER star schema" width="94%">

Full design: **IER.Excel.xlsx**. Three facts follow one pack from plant to warehouse and share the conformed Date, Medicine, Plant and Warehouse dimensions. Date, Medicine and Location are shared with Phase 1. Row counts are after refresh 2.

| Table | Type and grain | Rows |
|---|---|---|
| `fact_warehouse_inventory` | Periodic snapshot: one lot in one warehouse on one day | 120,617 |
| `fact_manufacturer_delivery` | Transaction: one plant-to-warehouse shipment line | 1,076 |
| `fact_manufacturing_batch` | Accumulating snapshot: one manufacturing order, updated as it moves from order to release | 598 |
| `dim_warehouse`, `dim_plant` | SCD1 | 6, 4 |
| `dim_medicine` (shared) | SCD2 on cost, prices and status; 12 Phase 2 columns added as SCD1 | 73 versions of 63 medicines |
| `junk_inventory_status`, `junk_shipment_profile`, `junk_batch_quality` | Junk dimensions for the flags of each fact | 50, 16, 12 (incl. the unknown member) |

**Additivity.** Closing, available and reserved packs are semi-additive: they add up across warehouses and medicines, never across days, so the dashboard reads the last day of a period. Safety stock, max stock and days of supply are per position and non-additive.

## 4. Query layer

| Query | Business question | Star schema | Summary table | Speed-up |
|---|---|---|---|---|
| Q1 | Stockout and overstock positions per warehouse and disease category, latest day | 33.5 ms | 9.3 ms | 3.6x |
| Q2 | Near-expiry value by warehouse, cold chain and expiry bucket, latest day | 16.9 ms | 11.6 ms | 1.5x |
| Q3 | FEFO compliance and wastage per warehouse per month, with replenishment OTIF (drill-across) | 45.8 ms | 5.3 ms | 8.6x |

Averages of 24 timed runs each, recorded by Airflow in `observability.query_log` (Grafana DE 3).

Three summary tables (`agg_warehouse_daily_summary`, `agg_expiry_risk_matrix`, `agg_fefo_replenishment_month`) are rebuilt after every Gold load. Q3 gains most because its drill-across joins two facts; Q2 gains least because it already reads only the latest day. The summary tables also check the dashboard: the load fails if the views' stockout risk or near-expiry value differs from the summary tables.

## 5. The dashboard

<img src="../../bi/screenshots/report/ier_refresh2.png" alt="IER dashboard" width="100%">

**Model.** Power BI imports the star schema as it is: 2 facts (Inventory, Deliveries) and 5 dimensions (Date, Warehouse, Medicine, Stock Status, Shipment Profile), joined by 8 relationships. Every slicer filters every visual through these relationships.

**KPIs (metric contracts).** Stock KPIs read the last snapshot day in the selected dates; FEFO, OTIF and wastage cover the whole period. Each card shows ▲/▼ against the previous month and is red or green against its target. Targets are ours; the data has none.

| KPI | Definition | Target |
|---|---|---|
| Stockout risk | Warehouse × medicine positions at or below safety stock (incl. out of stock) ÷ all positions | ≤ 5% |
| Near-expiry stock | Packs in lots expiring within 90 days × unit manufacturing cost | ≤ $25K |
| FEFO compliance | Shipped packs that followed first-expired-first-out ÷ all shipped packs | ≥ 95% |
| Replenishment OTIF | Delivery lines on time and in full ÷ all lines | ≥ 96% |
| Wastage | (Expired + damaged packs) × unit manufacturing cost | Red if it rose vs last month |

**Visuals.** Stockout risk by month; FEFO and OTIF by month; stockout risk by warehouse; near-expiry value by warehouse and days left (≤ 30 / 31-60 / 61-90); top 5 medicines by near-expiry value. **Filters:** date range, region, warehouse, disease category, storage type (cold chain / ambient), and Reset.

**Measures.** 5 DAX measures give the numbers; 10 more only format the cards (change text and colour).

## 6. How it answers the business question

| Question | Where it is answered (28 Feb 2026) |
|---|---|
| **Where** will we run short? | Stockout risk is 30.8% against a 5% target, worst at Southeast (58.8%) and Northeast (39.1%) |
| **Is it getting better?** | ▼ 4.4 pts since 31 Jan, but still six times the target; the monthly line shows the trend |
| **What will expire?** | $3.7K expires within 90 days (under the $25K limit), all at Western and Midwest; Western's is due within 30 days |
| **Which medicines?** | Celecoxib ($2.3K) and Empagliflozin ($1.4K) |
| **Is replenishment keeping up?** | OTIF 88.9% against 96% (▼ 6.2 pts in Feb), while FEFO (96.4%) meets its target: the gap is upstream, at the plants |

## 7. Refresh evidence

`generate_batch` replays the same month of 2025 one year later (with the year added to every ID): January added 18 batches, 35 delivery lines and 4,357 inventory rows; February 19, 42 and 4,076. After the Gold DAG finishes, **Refresh** in Power BI shows the new month, with the dashboard open the whole time.

| Load | Stock as of | Inventory rows | Delivery lines | Stockout risk | Near-expiry value |
|---|---|---|---|---|---|
| Historical seed | 31 Dec 2025 | 112,184 | 999 | 25.0% | $12,051 |
| Refresh 1: 2026-01 | 31 Jan 2026 | 116,541 | 1,034 | 35.2% (▲ 10.2 pts) | $12,774 (▲ $723) |
| Refresh 2: 2026-02 | 28 Feb 2026 | 120,617 | 1,076 | 30.8% (▼ 4.4 pts) | $3,730 (▼ $9,044) |

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/ier_refresh1.png" width="100%"><br>Refresh 1: stock as of 31 Jan 2026</td>
<td width="50%"><img src="../../bi/screenshots/report/ier_refresh2.png" width="100%"><br>Refresh 2: stock as of 28 Feb 2026</td>
</tr></table>

After refresh 2, "Stock as of" moved to 28 Feb, stockout risk turned from ▲ to ▼, near-expiry value fell as January's lots shipped or expired, and the top medicines changed from Montelukast and Celecoxib to Celecoxib and Empagliflozin. Each refresh only adds rows; re-running a month changes nothing. The demo video shows both refreshes.

## 8. Design checks (lecture rubric)

| Rubric item | How the dashboard meets it |
|---|---|
| Purpose | One user, one question, written in the title |
| Measures | Five KPIs with definition, unit, period and target (§5) |
| Visuals | Lines for trends, sorted bars for rankings, axes from zero, no pies or gauges |
| Hierarchy | Filters → KPI cards → trends → where and what |
| Interaction | Five labelled slicers, cross-filtering by click, Reset filters |
| Access and trust | ▲/▼ as well as colour; "Stock as of" date; the subtitle says which KPIs are last-day and which cover the period |
| Action | Red card → warehouse bar → expiry bucket → top medicines |

## 9. Assumptions

1. Safety stock, reorder point, max stock and days of supply are derived in Silver (§2); the source does not have them.
2. Stock is valued at the unit manufacturing cost of the medicine version valid on the snapshot day.
3. Targets (5%, $25K, 95%, 96%) are ours.
4. A lot's receipt date is its first snapshot day, and plants have no location: the source has neither.
