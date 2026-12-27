# Phase 3 Report: Traceability & Cold-Chain Integrity (TCI) Data Mart and Dashboard

**Course project:** Pharma Cold Chain DWH + BI Pipeline | **Scope:** Phase 3, from the IoT source (07) up to the Power BI dashboard  
**Group:** Muhammad Sufyan Siddiqui (36389) · Muhammad Mudassir (36374)

## 1. The problem and the dashboard brief

**TCI problem (dataset guide):** products must be traceable from manufacturing through distribution, warehouse storage and final sale, and cold-chain medicines must stay within their temperature and humidity limits. Today logger files are checked by hand, if at all, and nobody can say quickly which lots sat in a zone during an excursion.

| | |
|---|---|
| **Business question** | Where is the cold chain breaking, which lots did it touch, and which carriers miss? |
| **User** | Cold-chain operations manager, with Quality Assurance and the recall coordinator |
| **Decision** | Each day: which zone to fix, which lots to quarantine or recall, which carrier to challenge |
| **Sources** | 07 IoT readings (warehouse zones and shipments), plus 02/03/04 and the master data already in Gold |

## 2. Architecture and pipeline

Phase 3 adds one source to the same pipeline (Postgres ODS → Bronze → Silver → Gold in DuckDB, Airflow in Docker).

| Component | Trigger | Phase 3 work |
|---|---|---|
| `generate_batch` DAG | Manual, with a `period` | Now also writes `07_iot_streaming_data` for the month |
| `phase1_ods_bronze_silver` DAG | Every 5 minutes | Moves IoT readings through Bronze and Silver: duplicates dropped, limits checked on each reading, late readings flagged |
| `phase3_gold_tci` DAG (new) | Airflow Asset, after `phase2_gold_ier` | Dimensions → facts → 8 Gold checks → summary tables → timed queries → storage snapshot → Power BI views and Parquet export |

The Asset chain keeps the order safe: TCI starts only after the Phase 2 facts it joins to (deliveries, lots) are complete. All DuckDB tasks share a 1-slot pool, retry twice and run each SQL file in one transaction.

## 3. Star schema

<img src="../diagrams/phase3_tci_star_schema.png" alt="TCI star schema" width="94%">

Full design and the team's hand-drawn schema: **TCI.Excel.xlsx**. Three new facts join the conformed Date, Medicine, Warehouse and Plant dimensions; the Phase 2 delivery fact is reused through the new carrier dimension. Row counts are after refresh 2 (30 Apr 2026).

| Table | Type and grain | Rows |
|---|---|---|
| `fact_iot_reading` | Transaction: one sensor reading | 309,408 |
| `fact_thermal_exposure_hourly` | Periodic snapshot: one logger and hour with readings | 274,968 |
| `fact_lot_trace` | Accumulating snapshot: one warehouse lot, dispatch → delivery → receipt → first and last sale | 1,227 |
| `fact_manufacturer_delivery` (Phase 2) | Transaction: one shipment line, now joined to `dim_carrier` | 1,128 |
| `dim_storage_zone`, `dim_device`, `dim_carrier`, `dim_time_of_day` | New dimensions (zone has `HasLogger`) | 94, 891, 5, 24 |
| `junk_reading_status`, `junk_trace_status` | Junk dimensions for the reading and lot flags | |

**Additivity.** Reading, breach and alert counts and minutes out of range are additive. Temperatures (min, average, max) are non-additive. Lot packs add up across lots, never across milestones.

## 4. Query layer

| Query | Business question | Star schema | Summary table | Speed-up |
|---|---|---|---|---|
| Q1 | Excursion rate and hours out of range by month, warehouse and zone type | ~61 ms | ~16 ms | 3.9x |
| Q2 | Carrier OTIF, freight per pack and transit shocks per quarter (drill-across: deliveries + exposure) | ~24 ms | ~5 ms | 4.7x |
| Q3 | Lots per warehouse: monitored, stored during an excursion, packs already sold (recall scope) | ~10 ms | ~6 ms | 1.8x |

Averages of the last 7 days of timed runs (Grafana DE 3, §5). Three summary tables (`agg_excursion_month`, `agg_carrier_quarter`, `agg_lot_trace_warehouse`) are rebuilt after every Gold load. Q1 gains most because it reads the largest fact; Q3 gains least because the lot fact is already small. The sensor facts are appended in date order, so date filters skip row groups.

## 5. Data-engineering dashboards (Grafana, after the April 2026 run)

The same three dashboards serve every mart. Each reads one table in the Postgres `observability` schema.

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/de1_final.png" width="100%"><br><b>DE 1, Batch ingestion:</b> 30 batches, 100% success, 491K rows, 7.0 s average load. The 07 seed file is the biggest batch (~300K rows).</td>
<td width="50%"><img src="../../bi/screenshots/report/de2_final.png" width="100%"><br><b>DE 2, Storage:</b> 1.47M Gold rows, 1.07 GB over four layers, 40 months. IoT and traceability are the largest domain: 40% of Gold rows.</td>
</tr></table>

<img src="../../bi/screenshots/report/de3_final.png" alt="DE 3" width="62%">

**DE 3, Query layer:** 861 timed queries today, 0% errors; 30.7 ms on the star schema against 12.1 ms on summary tables.

<div style="break-before: page"></div>

## 6. The dashboard

<img src="../../bi/screenshots/report/tci_p1_apr.png" alt="TCI overview" width="100%">

<img src="../../bi/screenshots/report/tci_p2_apr.png" alt="TCI lot detail" width="100%">

**Model.** 3 facts (Exposure, Deliveries, Lots) and 4 shared dimensions (Date, Warehouse, Storage Zone, Carrier), 11 relationships. `fact_iot_reading` stays in Gold; the dashboard reads the hourly fact.

**KPIs (metric contracts).** The value covers the selected dates; the line above it gives the last month against the month before, or the count behind the value. Red = target missed, blue = within 10%, green = met. Targets are ours.

| KPI | Definition | Target |
|---|---|---|
| Excursion rate | Valid warehouse-zone readings outside their limits ÷ all valid readings | ≤ 0.30% |
| Cold-chain lots monitored | Cold-chain lots stored in a zone with a logger ÷ all cold-chain lots received | 100% |
| Packs sold from excursion lots | Packs already sold from lots stored in a zone during an excursion | 0 |
| Carrier OTIF | Shipment lines on time and in full ÷ all lines (same as Phase 2) | ≥ 96% |

**Page 1, Overview:** KPI cards, then excursion rate over 12 months, cold chain vs ambient (area), then hours out of range by warehouse and OTIF by carrier (magenta = below 96%). **Page 2, Lot detail** (filters carry over): share of lots per warehouse that were clean, exposed or not monitored (100% stacked), carrier freight per pack vs OTIF (scatter), the recall table of lots stored during an excursion, and zones ranked by hours out of range. **Filters:** date range, region, warehouse, zone type, and Reset.

## 7. How it answers the business question

| Question | Where it is answered (30 Apr 2026) |
|---|---|
| **Where** is it breaking? | Excursion rate 0.37% against 0.30%. Cold-chain zones are worse than ambient in most months. Most hours out of range: New England (429 h), Western (426 h), Southeast (423 h); worst zone WH001-COLD-01 at Northeast (156 h) |
| **Is it getting better?** | April's rate (0.23%) is 0.30 pts below March (0.52%), the worst month of the year |
| **Which lots did it touch?** | 162 lots were stored during an excursion and 94K of their packs are already sold: the Lot detail table is the recall list, led by WHLOT-0000828 (Levetiracetam, Western) |
| **Can we see it at all?** | Only 5 of 31 cold-chain lots (16.1%) sat in a zone with a logger; about 80% of lots in every warehouse are not monitored, so the first fix is more loggers |
| **Which carriers miss?** | All five are below 96% and OTIF fell 12.3 pts in April. MedExpress Air Cargo is best (91.6%) but costs about $0.57 a pack, twice the others; BlueLine is the worst (85.6%) |

## 8. Refresh evidence

The generator now replays file 07 with the other files. March added 7,296 hourly rows and 29 lots; April 6,791 and 23.

| Load | Readings as of | Hourly rows | Lots | Excursion rate | Monitored | Excursion lots / packs sold |
|---|---|---|---|---|---|---|
| Before (seed + Jan, Feb 2026) | 28 Feb 2026 | 260,881 | 1,175 | no zone readings in Jan, Feb | | |
| Refresh 1: 2026-03 | 31 Mar 2026 | 268,177 | 1,204 | 0.38% (no earlier month) | 5 of 29 (17.2%) | 154 / 92K |
| Refresh 2: 2026-04 | 30 Apr 2026 | 274,968 | 1,227 | 0.37% (▼ 0.30 pts) | 5 of 31 (16.1%) | 162 / 94K |

<table><tr>
<td width="50%"><img src="../../bi/screenshots/report/tci_p1_mar.png" width="100%"><br>Refresh 1: readings as of 31 Mar 2026</td>
<td width="50%"><img src="../../bi/screenshots/report/tci_p1_apr.png" width="100%"><br>Refresh 2: readings as of 30 Apr 2026</td>
</tr></table>

January and February 2026 were generated before the generator wrote file 07, so they have no warehouse-zone readings. That is why the March card says "No earlier month" and the trend line joins December to March. After refresh 2 the card shows its first ▼, the trend gains April, and the recall table grows by 8 lots. Re-running a month changes nothing.

## 9. Design checks (lecture rubric)

| Rubric item | How the dashboard meets it |
|---|---|
| Purpose | One user, one question, written in the title |
| Measures | Four KPIs with definition, unit, period and target (§6) |
| Visuals | Area for the trend, stacked bars for where, 100% stacked for shares, scatter for cost vs reliability; axes from zero |
| Hierarchy | Filters → KPI cards → one trend → where and who; lot detail on page 2 |
| Interaction | Four labelled slicers synced across pages, cross-filtering, Lot detail and Reset filters |
| Access and trust | ▲/▼ and counts as well as colour; "Readings as of" date; the subtitle says the rate uses zone loggers and lots are dated by receipt; empty charts say why |
| Action | Red card → warehouse and zone → recall table of lots |

## 10. Assumptions

1. A lot is "exposed" if its zone had a breach reading while the lot was stored there; a lot in a zone without a logger is "not monitored".
2. Out-of-range time = breach readings × minutes between readings.
3. Transit readings have no temperature breaches in the source, only shocks, so the excursion KPIs use warehouse zones.
4. The source 03 `TemperatureExcursionFlag` is N on every line, so it is not used.
5. Targets (0.30%, 100%, 0, 96%) are ours. Timings come from the Docker run and depend on hardware.
