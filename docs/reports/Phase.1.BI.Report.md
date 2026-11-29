# Phase 1 BI Report: Sales & Demand Intelligence (SDI) Dashboard

**Course project:** Pharma Cold Chain DWH + BI Pipeline | **Scope:** Phase 1, SDI mart up to the BI layer (Power BI)  
**Group:** Muhammad Sufyan Siddiqui (36389) · Muhammad Mudassir (36374)

## 1. The problem and the dashboard brief

**SDI problem (dataset guide, Problem 1):** sales and demand come from physical pharmacies, hospital pharmacies, e-commerce and hospital systems, with no unified view. Nobody can see when sales or demand dip, or why.

| | |
|---|---|
| **Business question** | When and why are my sales and demand dipping? |
| **User** | Demand planning lead (stakeholders as in the DWH: CCO, Head of Supply Chain, regional sales and hospital account managers) |
| **Decision** | Each month: where is demand not being met, and which medicine, channel, region or hospital needs action? |
| **Type and task** | Analytical, desktop. Monitor → diagnose → act. |

## 2. From sources to the dashboard

<img src="../diagrams/architecture.png" alt="Architecture" width="68%">

- **Airflow** runs the pipeline: `generate_batch` writes one new month of `.xlsx` files, a watcher loads them into the **Postgres ODS**, then `phase1_ods_bronze_silver` and `phase1_gold_sdi` build Bronze, Silver and Gold (DuckDB).
- The last Gold task, `publish_for_powerbi`, copies `gold.duckdb` to the Power BI folder. **Power BI Desktop** reads it over ODBC (read-only) through 8 `powerbi` views.
- Every step is incremental and idempotent, and nine Gold quality checks must pass before the summary tables refresh.

**Star schema used by the dashboard.** Two facts share the conformed Date, Medicine and Region dimensions. They are never joined to each other, because hospital consumption overlaps hospital-pharmacy sales.

<img src="../diagrams/phase1_sdi_star_schema.png" alt="SDI star schema" width="62%">

<div style="break-before: page"></div>

## 3. The dashboard

<img src="../../bi/powerbi/BI_SS/BI2-SS1.png" alt="SDI Overview" width="100%">

**KPIs (metric contracts).** Each card shows the latest month in the selected range against the month before. Targets are our assumptions; the data has none.

| KPI | Definition | Target / issue rule |
|---|---|---|
| Net revenue | Σ `NetSalesAmountUSD` (gross − discount, no tax) | Issue if down more than 5% vs last month |
| Gross margin % | Σ `GrossMarginUSD` ÷ Σ `NetSalesAmountUSD` | Red if lower than last month |
| Forecast accuracy | 1 − Σ\|forecast − consumed\| ÷ Σ consumed | ≥ 90% |
| Fulfilment | Σ received ÷ Σ requested packs | ≥ 95% |

**Main page (monitor).**

- **KPI cards** with ▲/▼ text, so colour is never the only signal.
- **Hospital forecast variance by month:** red bars are months more than 2,000 packs off forecast. The title states the result and updates after every refresh.
- **Revenue and margin by channel:** sorted high to low, with drill-down to class and medicine.
- **Fastest and slowest 10 medicines:** packs per day over the last 3 months; ❄ marks cold-chain.
- **Filters:** month range, region and channel. Buttons: *Show issues (n)*, *Why did it change?*, *Show data* and *Reset filters*.

<div style="break-before: page"></div>

**Detail pages (one click away).**

<table><tr>
<td width="50%"><img src="../../bi/powerbi/BI_SS/BI2-SS2.png" width="100%"><br><b>Needs attention:</b> medicines with sales down more than 5%, and hospitals below 95% fulfilment.</td>
<td width="50%"><img src="../../bi/powerbi/BI_SS/BI2-SS3.png" width="100%"><br><b>Why did it change?</b> Decomposition trees split the revenue change and the unfulfilled packs by region, channel, segment and medicine.</td>
</tr><tr>
<td><img src="../../bi/powerbi/BI_SS/BI2-SS4.png" width="100%"><br><b>Medicine detail:</b> demand from all four sources on one chart (the unified view), plus SCD2 price history.</td>
<td><img src="../../bi/powerbi/BI_SS/BI2-SS5.png" width="100%"><br><b>Underlying data:</b> the sales and hospital demand rows behind a number.</td>
</tr></table>

## 4. How it solves the SDI problem

| Question | Where it is answered |
|---|---|
| **When** did sales or demand dip? | KPI month vs previous month; variance bars by month (drill Year › Quarter › Month) |
| **Where** did it dip? | *Show issues*: 36 issues in Oct 2026, led by Gliclazide MR (−44.5%), plus 12 hospitals below 95% fulfilment |
| **Why** did it dip? | *Why did it change?*: the Oct 2026 revenue drop (−$1.7K) comes from the Northeast region (−$1.9K) |
| **What to do** | *Underlying data* shows the rows behind it, so the planner can restock, follow up with the hospital or check pricing |
| **Unified view** (Problem 1) | Retail, hospital pharmacy, e-commerce and hospital consumption on one model, date and medicine |

## 5. Refresh evidence (two refreshes)

Each `generate_batch` run adds one month: 12,000 sales, 756 hospital demand rows and 5 medicine price changes (new SCD2 versions). After the Gold DAG finishes, **Home → Refresh** in Power BI picks up the new month.

| Refresh | Data through | Gold loaded | Net revenue | Issues | Forecast acc. | Fulfilment |
|---|---|---|---|---|---|---|
| 1 | 30 Sep 2026 | 26 Nov 2026 | $125K (▲ 1.1%) | 29 | 95.1% | 93.0% |
| 2 | 31 Oct 2026 | 29 Nov 2026 | $123K (▼ 1.4%) | 36 | 94.3% | 92.4% |

<table><tr>
<td width="50%"><img src="../../bi/powerbi/BI_SS/BI-SS1.png" width="100%"><br>Refresh 1: data through Sep 2026</td>
<td width="50%"><img src="../../bi/powerbi/BI_SS/BI2-SS1.png" width="100%"><br>Refresh 2: data through Oct 2026</td>
</tr></table>

After refresh 2, the freshness line and KPI month moved to Oct 2026, revenue turned from ▲ to ▼, the issue count rose from 29 to 36, and unfulfilled packs went from 2,582 to 2,584. The demo video shows both refreshes.

## 6. Design checks (lecture rubric)

| Rubric item | How the dashboard meets it |
|---|---|
| Purpose | One user, one question: the title asks "is demand being met?" |
| Measures | Four KPIs with definitions, unit, comparison month and target (§3) |
| Visuals | Bars from zero, sorted rankings, no pies, gauges or maps |
| Hierarchy | KPIs on top, then main charts, then movers; filters and actions in the left pane |
| Interaction | 3 labelled filters, labelled buttons, Back on every detail page, Reset |
| Access and trust | ▲/▼ and ❄ symbols as well as colour; freshness line; "Unknown" kept visible |
| Action | Monitor (KPIs) → *Needs attention* → *Why did it change?* → *Underlying data* |

## 7. Assumptions

1. Targets (90% accuracy, 95% fulfilment, 5% revenue drop) are ours.
2. Only 3 of 63 medicines are cold-chain, so movers rank all medicines and mark cold-chain with ❄.
3. Hospital consumption and hospital-pharmacy sales overlap, so they are shown side by side and never added.
4. Revenue is net sales without tax. Channels (Retail, Hospital, E-commerce) are derived from sales channel and pharmacy type.
