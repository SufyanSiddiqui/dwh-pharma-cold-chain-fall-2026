# Phase 4 Report: Inventory Intelligence Constellation (IIC), Fact Constellation and Dashboard

**Course project:** Pharma Cold Chain DWH + BI Pipeline | **Scope:** Phase 4 (bonus), one decision fact built from all three marts, up to the Power BI dashboard  
**Group:** Muhammad Sufyan Siddiqui (36389) · Muhammad Mudassir (36374)

## 1. The problem and the dashboard brief

**Inventory problem (dataset guide):** some warehouses run short while others hold excess or slow-moving stock. Each mart sees one part of it: Phase 1 sees demand, Phase 2 sees stock and supply, Phase 3 sees which stock was exposed. Making one decision today takes three reports.

| | |
|---|---|
| **Business question** | What should we do today with each medicine in each warehouse: order, transfer, hold, write off or leave it? |
| **User** | Supply chain planning manager, with warehouse managers, Quality Assurance (holds) and Finance (excess and write-off value) |
| **Decision** | Every morning: place orders, move stock between warehouses, hold exposed lots, book write-off risk |
| **Sources** | No new source: the Gold facts of Phases 1 to 3 |

## 2. How the three marts feed the constellation

<table><tr>
<td width="33%"><img src="../../bi/screenshots/report/sdi_p1_apr.png" width="100%"><br><b>Phase 1, SDI</b></td>
<td width="33%"><img src="../../bi/screenshots/report/ier_p1_apr.png" width="100%"><br><b>Phase 2, IER</b></td>
<td width="33%"><img src="../../bi/screenshots/report/tci_p1_apr.png" width="100%"><br><b>Phase 3, TCI</b></td>
</tr></table>

| Mart | What it gives `fact_inventory_position` |
|---|---|
| Phase 1 SDI (`fact_sales`, `fact_hospital_demand`) | Sales trend per medicine (last 30 days vs the 60 before, kept between 0.8 and 1.25) scales demand; unfulfilled hospital demand last month raises safety stock by 25% |
| Phase 2 IER (`fact_warehouse_inventory`, `fact_manufacturer_delivery`, `fact_manufacturing_batch`) | Closing stock, 90-day outbound demand, shelf life left; lead time = nominal + average plant delay + transit |
| Phase 3 TCI (`fact_lot_trace`) | Lots stored during an excursion → "Hold: cold-chain check" |

**Rules.** Reorder point = demand × (lead time + safety stock days). Each position gets one action, by priority: **Hold** (exposed stock) > **Write-off risk** (under the minimum shelf life) > **Transfer in** (short, and another warehouse holds over 180 days) > **Order** (below reorder point) > **Excess** (over 180 days or no demand) > **OK**.

## 3. Pipeline: the master DAG

| Component | Trigger | Phase 4 work |
|---|---|---|
| `generate_batch` → Bronze/Silver → `phase1_gold_sdi` → `phase2_gold_ier` → `phase3_gold_tci` | Airflow Assets | Unchanged: each mart publishes an Asset when its Gold load is valid |
| `phase4_master` DAG (new) | Asset `phase3_gold_tci` | Dimensions → fact → 8 Gold checks → Power BI views → timed queries → storage snapshot → Parquet export |

**Reliability.** 2 retries per task, a 20-minute timeout per task and a 45-minute **Deadline Alert** on the whole run; the 1-slot DuckDB pool keeps one writer. Each run deletes and rebuilds only the last 30 loaded days and newer days (about 4,000 rows), so late inventory rows and new excursions are folded in without reloading history. Checks include: closing stock on the last day equals `fact_warehouse_inventory`, the reorder point is never below safety stock, and at-risk value never exceeds stock value.

## 4. Fact constellation

<img src="../diagrams/phase4_constellation.png" alt="IIC fact constellation" width="94%">

Full design, bus matrix and the team's hand-drawn constellation: **IIC.Excel.xlsx**. One new fact sits on top of nine facts from Phases 1 to 3, all sharing `dim_date`, `dim_medicine` and `dim_warehouse`.

| Table | Type and grain | Rows (30 Apr 2026) |
|---|---|---|
| `fact_inventory_position` | Periodic snapshot: one day × warehouse × medicine with stock or demand in the last 90 days | 169,402 |
| `junk_replenishment_action` | Action, stock band, priority | |
| Shared with Phases 1 to 3 | `dim_date`, `dim_medicine` (SCD2), `dim_warehouse` | 1,216, 83, 6 |

**Additivity.** Packs, stock value, at-risk and excess value add up across warehouses and medicines, never across days (the dashboard reads the last day). Days of supply, lead time and the sales trend are non-additive.

## 5. Query layer

| Query | Business question | Time |
|---|---|---|
| Q1 | On the latest day: positions, packs to order, stock value and value at risk by region, warehouse and action | ~18 ms |
| Q2 | By month and disease category: warehouse outbound vs pharmacy sales vs hospital forecast (drill-across of three facts) | ~58 ms |
| Q3 | Short positions that another warehouse with over 180 days of the same medicine can fill, and how many packs can move | ~15 ms |

Averages from Grafana DE 3 (§6). No summary table is needed: the position fact is itself the pre-joined table. Building one day from the four source facts takes about 0.3 s; Q1 and Q3 read the stored result in under 20 ms. Q2 sums each fact to month × category first and then joins them, so no fact multiplies another.

## 6. Data-engineering dashboards (Grafana, after the April 2026 run)

The same three dashboards serve every mart. Each reads one table in the Postgres `observability` schema.

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/de1_final.png" width="100%"><br><b>DE 1, Batch ingestion:</b> 30 batches, 100% success, 491K rows, 7.0 s average load across all seven sources.</td>
<td width="50%"><img src="../../bi/screenshots/report/de2_final.png" width="100%"><br><b>DE 2, Storage:</b> 1.47M Gold rows, 1.07 GB over four layers, 40 months; IoT 40%, sales 38%, inventory 20% of Gold rows.</td>
</tr></table>

<img src="../../bi/screenshots/report/de3_final.png" alt="DE 3" width="62%">

**DE 3, Query layer:** 861 timed queries today across all four marts, 0% errors; 30.7 ms on the star schemas against 12.1 ms on summary tables.

<div style="break-before: page"></div>

## 7. The dashboard

<img src="../../bi/screenshots/report/iic_p1_apr.png" alt="IIC overview" width="100%">

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/iic_p2_apr.png" width="100%"><br>Page 2: replenishment worklist</td>
<td width="50%"><img src="../../bi/screenshots/report/iic_p3_apr.png" width="100%"><br>Page 3: warehouse network map</td>
</tr></table>

**Model.** 2 facts (Position, Demand) and 3 shared dimensions (Date, Warehouse, Medicine), 5 relationships. All KPIs read the last day of the selected dates; the line above each value compares this month's last day with last month's. Red = target missed, blue = within 10%, green = met. Targets are ours.

| KPI | Definition | Target |
|---|---|---|
| Positions below reorder point | Positions in stockout, below safety stock or below reorder point ÷ positions with demand | ≤ 10% |
| Days of supply | Closing packs ÷ average daily outbound of the last 90 days | 30 to 90 days |
| Stock at risk | Value of packs under the minimum shelf life or in lots stored during an excursion | ≤ $50K |
| Excess stock value | Value of positions over 180 days of supply or without demand ÷ all stock value | ≤ 20% |

**Page 1, Overview:** KPI cards, then month-end stock value by action for the latest 5 months (ribbon), then the action mix per warehouse (100% stacked) and the 5 disease categories with the lowest days of supply. **Page 2, Worklist:** outbound vs hospital forecast vs pharmacy sales over 12 months ("is the demand real?") and two tables: what to order or transfer, and what to hold, write off or treat as excess. **Page 3, Network:** a map of the six warehouses, each a pie of its actions sized by positions, next to warehouses ranked by stock at risk. Location matters here: a short warehouse near a donor can transfer in. **Filters:** date range, region, warehouse, disease category, synced on all pages, and Reset.

## 8. How it answers the business question

| Question | Where it is answered (30 Apr 2026) |
|---|---|
| **Where are we short?** | 56.5% of positions are below the reorder point against 10%: 53 need an order and 34 a transfer. New England is the worst (67.7%, 44 days of supply) |
| **Can stock be moved instead of bought?** | Yes for 34 positions: another warehouse holds over 180 days of the same medicine (Q3). Western holds 105 days on average, a natural donor |
| **What must be held or may be lost?** | $450K at risk against a $50K limit, doubled from $219K on 31 Mar: 19 positions on cold-chain hold and 11 at write-off risk, mostly at New England ($174K) and Western ($111K) |
| **Where do we hold too much?** | 34.8% of stock value is excess (▼ 3.3 pts), led by insulins and Semaglutide at New England with over 180 days |
| **Is the cover right per category?** | Overall 61 days, inside 30 to 90; the lowest are Pain and Inflammatory (46.1) and Infectious (46.2) |
| **Is the demand real?** | Warehouse outbound runs above the hospital forecast; pharmacy sales are only a 6.9% sample of outbound, so demand uses outbound and sales give the trend |

## 9. Refresh evidence

One generator batch flows through all four Gold DAGs in order; the master DAG then refreshes the Parquet files and **Refresh** in Power BI shows the new day.

| Load | Positions as of | Fact rows | Below reorder point | Days of supply | Stock at risk | Excess |
|---|---|---|---|---|---|---|
| Before (seed + Jan, Feb 2026) | 28 Feb 2026 | 157,620 | 69.9% | 68.3 | $240K | 34.5% |
| Refresh 1: 2026-03 | 31 Mar 2026 | 164,280 | 58.9% (▼ 11.0 pts) | 66.7 | $218K (26 positions) | 50.9% (▲ 16.4 pts) |
| Refresh 2: 2026-04 | 30 Apr 2026 | 169,402 | 56.5% (▼ 3.6 pts) | 61.0 | $450K (30 positions) | 34.8% (▼ 3.3 pts) |

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/iic_p1_mar.png" width="100%"><br>Refresh 1: positions as of 31 Mar 2026</td>
<td width="50%"><img src="../../bi/screenshots/report/iic_p1_apr.png" width="100%"><br>Refresh 2: positions as of 30 Apr 2026</td>
</tr></table>

The April run rebuilt the last 30 days, so 31 Mar now reads 60.1% below reorder point, 62.9 days and 38.1% excess (late rows folded in); the April arrows compare with these rebuilt values. After refresh 2 the ribbon moves on one month, the Hold and Write-off risk bands grow, and the map shows New England as the largest problem spot.

## 10. Design checks (lecture rubric)

| Rubric item | How the dashboard meets it |
|---|---|
| Purpose | One user, one daily decision, written in the title |
| Measures | Four KPIs with definition, unit, period and target (§7) |
| Visuals | Ribbon for the action mix over time, 100% stacked for shares, sorted bars, area for the demand check, a map only where location drives the transfer decision |
| Hierarchy | Filters → KPI cards → value trend → where and what; worklist and map one click away |
| Interaction | Four labelled slicers synced across three pages, cross-filtering, Worklist and Reset filters |
| Access and trust | ▲/▼ and counts as well as colour; "Positions as of" date; the subtitle says how demand is built; empty charts say why |
| Action | Red card → warehouse → worklist row with the action and packs to order |

## 11. Assumptions

1. Demand = 90-day warehouse outbound × the pharmacy sales trend; source 05 is a 6.9% sample of outbound, so it gives the trend, not the level.
2. Hospital demand (06) has no warehouse, so it is used per medicine (pressure flag) and in the drill-across, not per warehouse.
3. A warehouse can give stock only above 180 days of its own demand.
4. Stock is valued at the unit manufacturing cost of the medicine version valid on the day.
5. Targets (10%, 30 to 90 days, $50K, 20%) are ours. Timings come from the Docker run and depend on hardware.
