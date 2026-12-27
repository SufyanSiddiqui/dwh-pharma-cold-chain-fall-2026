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
| `generate_batch` DAG | Manual, with a `period` | Now also writes 02/03/04 for the month (see §8) |
| `phase1_ods_bronze_silver` DAG | Every 5 minutes | Also moves the three Phase 2 tables through Bronze and Silver, and derives `inventory_position` |
| `phase2_gold_ier` DAG (new) | Airflow Asset, after Phase 1 Gold validates | Dimensions → facts → 10 Gold checks → summary tables and Power BI views (12 checks) → timed queries → storage snapshot → Parquet export |

**Derived in Silver.** Source 04 has no safety stock, reorder point, max stock or days of supply. Silver calculates them per warehouse × medicine × day from the 28-day average of shipped packs and the medicine's `SafetyStockDays`, lead time and review cycle, then sets the stock status (Stockout / Low stock / Normal / Overstock).

**Power BI data route.** The last Gold task writes the Power BI views as Parquet files (kept in the repo under `warehouse/parquet/ier/` and copied to the Power BI folder). Power BI does not hold Parquet files open, so the DAG can refresh the data while the dashboard is open: run the DAG, then click Refresh.

## 3. Star schema

<img src="../diagrams/phase2_ier_star_schema.png" alt="IER star schema" width="94%">

Full design and the team's hand-drawn schema: **IER.Excel.xlsx**. Three facts follow one pack from plant to warehouse and share the conformed Date, Medicine, Plant and Warehouse dimensions. Row counts are after refresh 2 (30 Apr 2026).

| Table | Type and grain | Rows |
|---|---|---|
| `fact_warehouse_inventory` | Periodic snapshot: one lot in one warehouse on one day | 129,161 |
| `fact_manufacturer_delivery` | Transaction: one plant-to-warehouse shipment line | 1,128 |
| `fact_manufacturing_batch` | Accumulating snapshot: one manufacturing order, updated as it moves from order to release | 632 |
| `dim_warehouse`, `dim_plant` | SCD1 | 6, 4 |
| `dim_medicine` (shared) | SCD2 on cost, prices and status; 12 Phase 2 columns added as SCD1 | 83 rows |
| `junk_inventory_status`, `junk_shipment_profile`, `junk_batch_quality` | Junk dimensions for the flags of each fact | 50, 16, 12 (incl. the unknown member) |

**Additivity.** Closing, available and reserved packs are semi-additive: they add up across warehouses and medicines, never across days, so the dashboard reads the last day of a period. Safety stock, max stock and days of supply are per position and non-additive.

## 4. Query layer

| Query | Business question | Star schema | Summary table | Speed-up |
|---|---|---|---|---|
| Q1 | Stockout and overstock positions per warehouse and disease category, latest day | ~21 ms | ~8 ms | 2.6x |
| Q2 | Near-expiry value by warehouse, cold chain and expiry bucket, latest day | ~12 ms | ~5 ms | 2.3x |
| Q3 | FEFO compliance and wastage per warehouse per month, with replenishment OTIF (drill-across) | ~29 ms | ~5 ms | 6.4x |

Averages of the last 7 days of timed runs, read from Grafana DE 3 (§5). Three summary tables (`agg_warehouse_daily_summary`, `agg_expiry_risk_matrix`, `agg_fefo_replenishment_month`) are rebuilt after every Gold load. Q3 gains most because its drill-across joins two facts; Q2 gains least because it already reads only the latest day. The summary tables also check the dashboard: the load fails if the views' stockout risk or near-expiry value differs from the summary tables.

## 5. Data-engineering dashboards (Grafana, after the April 2026 run)

The same three dashboards serve every mart. Each reads one table in the Postgres `observability` schema.

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/de1_final.png" width="100%"><br><b>DE 1, Batch ingestion:</b> 30 batches, 100% success, 491K rows, 7.0 s average load. Each month adds one bar per source file.</td>
<td width="50%"><img src="../../bi/screenshots/report/de2_final.png" width="100%"><br><b>DE 2, Storage:</b> 1.47M Gold rows, 1.07 GB over four layers, 40 months. Warehouse inventory is 20% of Gold rows.</td>
</tr></table>

<img src="../../bi/screenshots/report/de3_final.png" alt="DE 3" width="62%">

**DE 3, Query layer:** 861 timed queries today, 0% errors; 30.7 ms on the star schema against 12.1 ms on summary tables.

<div style="break-before: page"></div>

## 6. The dashboard

<img src="../../bi/screenshots/report/ier_p1_apr.png" alt="IER overview" width="100%">

<img src="../../bi/screenshots/report/ier_p2_apr.png" alt="IER detail page" width="100%">

**Model.** Power BI imports the star schema as it is: 2 facts (Inventory, Deliveries) and 5 dimensions (Date, Warehouse, Medicine, Stock Status, Shipment Profile), joined by 8 relationships. Every slicer filters every visual through these relationships.

**KPIs (metric contracts).** Stock KPIs read the last snapshot day in the selected dates; FEFO, OTIF and wastage cover the whole period. Each card shows ▲/▼ for its last month against the month before. The value is red when it misses the target, blue when it is within 10% of it, and green when it meets it. Targets are ours; the data has none.

| KPI | Definition | Target |
|---|---|---|
| Stockout risk | Warehouse × medicine positions at or below safety stock (incl. out of stock) ÷ all positions | ≤ 5% |
| Near-expiry stock | Packs in lots expiring within 90 days × unit manufacturing cost (0 when nothing is due) | ≤ $25K |
| FEFO compliance | Shipped packs that followed first-expired-first-out ÷ all shipped packs | ≥ 95% |
| Replenishment OTIF | Delivery lines on time and in full ÷ all lines | ≥ 96% |
| Wastage | (Expired + damaged packs) × unit manufacturing cost | Red if it rose vs last month |

**Page 1, Overview:** KPI cards, then stockout risk over the last 12 months (area), then stockout risk for the top 5 warehouses and near-expiry value by warehouse and days left. **Page 2, Detail** (Drill down button, filters carry over): near-expiry value by days left for the latest 5 months (ribbon), FEFO and OTIF over 12 months, and two tables: positions at stockout risk and lots about to expire. **Filters:** date range, region, warehouse, disease category, storage type, and Reset. A chart with nothing to show says so in its title (for example "No stock expires within 90 days on 30 Apr 2026").

**Colours.** Charts use one cool palette (blue, cyan, purple, magenta, pink; magenta = most urgent). Red, blue and green appear only on the KPI cards.

## 7. How it answers the business question

| Question | Where it is answered (30 Apr 2026) |
|---|---|
| **Where** will we run short? | Stockout risk is 22.0% against a 5% target, worst at New England Cold Chain Hub (33.3%), then Midwest, Northeast and Southeast (23.5% each) |
| **Is it getting better?** | ▼ 2.3 pts since 31 Mar and ▼ 8.8 pts since 28 Feb, but still four times the target |
| **What will expire?** | Nothing within 90 days (was $3.7K on 28 Feb); the ribbon shows the risk ended after February |
| **What to do first?** | The detail table lists the positions to replenish, led by New England (Bisoprolol, Naproxen, Acyclovir) |
| **Is replenishment keeping up?** | No: OTIF is 88.6% against 96% and fell 12.3 pts in April, while FEFO (96.4%) meets its target, so the gap is upstream, at the plants |

## 8. Refresh evidence

`generate_batch` replays the same month of 2025 one year later (with the year added to every ID). March added 4,366 inventory rows and 29 delivery lines; April 4,178 and 23. After the Gold DAG finishes, **Refresh** in Power BI shows the new month, with the dashboard open the whole time.

| Load | Stock as of | Inventory rows | Delivery lines | Stockout risk | Near-expiry value |
|---|---|---|---|---|---|
| Before (seed + Jan, Feb 2026) | 28 Feb 2026 | 120,617 | 1,076 | 30.8% | $3,730 |
| Refresh 1: 2026-03 | 31 Mar 2026 | 124,983 | 1,105 | 24.3% (▼ 6.5 pts) | $0 (▼ $3,730) |
| Refresh 2: 2026-04 | 30 Apr 2026 | 129,161 | 1,128 | 22.0% (▼ 2.3 pts) | $0 |

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/ier_p1_mar.png" width="100%"><br>Refresh 1: stock as of 31 Mar 2026</td>
<td width="50%"><img src="../../bi/screenshots/report/ier_p1_apr.png" width="100%"><br>Refresh 2: stock as of 30 Apr 2026</td>
</tr></table>

After refresh 2, "Stock as of" moved to 30 Apr, the trend gained a point, the top warehouses changed (Midwest entered, Western left) and OTIF turned from ▼ 1.9 to ▼ 12.3 pts. Each refresh only adds rows; re-running a month changes nothing. The demo video shows two more refreshes (May and June).

## 9. Design checks (lecture rubric)

| Rubric item | How the dashboard meets it |
|---|---|
| Purpose | One user, one question, written in the title |
| Measures | Five KPIs with definition, unit, period and target (§6) |
| Visuals | Area for the trend, sorted bars for rankings, ribbon for the expiry mix, axes from zero, no pies or gauges |
| Hierarchy | Filters → KPI cards → one trend → where and what; detail on page 2 |
| Interaction | Five labelled slicers synced across pages, cross-filtering by click, Drill down and Reset filters |
| Access and trust | ▲/▼ as well as colour; "Stock as of" date; the subtitle says which KPIs are last-day; empty charts say why |
| Action | Red card → warehouse bar → detail tables of positions and lots |

## 10. Assumptions

1. Safety stock, reorder point, max stock and days of supply are derived in Silver (§2); the source does not have them.
2. Stock is valued at the unit manufacturing cost of the medicine version valid on the snapshot day.
3. Targets (5%, $25K, 95%, 96%) are ours.
4. A lot's receipt date is its first snapshot day, and plants have no location: the source has neither.
5. Timings come from the Docker run and depend on hardware.
