# Phase 2 (IER) Power BI build guide: no DAX

Gold has **one table per visual** in the `powerbi` schema (`ier_*`). Each table is already at the grain of its visual, with final numbers, %, status text, colours, sort orders and the takeaway title as columns. You drag columns into visuals; you write **no measures**.

The tables are rebuilt and checked by `phase2_gold_ier` after every load (`sql/gold/powerbi/02_ier_powerbi_tables.sql`). If a check fails, the DAG fails, so a refreshed report is always consistent.

## 1. Load

1. Connect exactly as in Phase 1 (`phase1_sdi_powerbi_spec.md` §3: **Get data → ODBC**, DSN `(None)`, same connection string, SQL statement empty).
2. In the Navigator, open schema **powerbi** and tick the 10 `ier_` tables → **Load**.

## 2. Filters: two slicer tables, 13 relationships

A % can't be added up, so every table holds a pre-calculated row for each filter combination: `WarehouseScope` (6 warehouses + `All warehouses`) × `ColdChainScope` (`Cold chain (2-8 C)`, `Ambient`, `All medicines`). One scope is always selected, so every visual shows exactly the right row.

In **Model view**, make these relationships: many-to-one, single direction, from the filter table to the visual table. Delete any others that Power BI created.

| From (one) | To (many) |
|---|---|
| `ier_filter_warehouse[WarehouseScope]` | `ier_kpi_cards`, `ier_expiry_value_by_bucket`, `ier_fefo_wastage_trend`, `ier_top_near_expiry_medicines`, `ier_attention_positions`, `ier_attention_lots` |
| `ier_filter_cold_chain[ColdChainScope]` | the same 6 tables + `ier_stock_status_by_warehouse` |

Then set three **Sort by column** options (Column tools), one click each:
- `ier_filter_warehouse[WarehouseScope]` by `SortOrder`.
- `ier_filter_cold_chain[ColdChainScope]` by `SortOrder`.
- `ier_stock_status_by_warehouse[StockStatus]` by `StatusSort`.

**Slicers:** add one slicer on `ier_filter_warehouse[WarehouseScope]` and one on `ier_filter_cold_chain[ColdChainScope]`. In each: **Slicer settings → Selection → Single select ON**. Select `All warehouses` / `All medicines` before saving, so the report opens on the totals.

`ier_stock_status_by_warehouse` compares warehouses, so the warehouse slicer does not filter it (no relationship).

## 3. Visuals

Everywhere: **Title → fx → Field value → `Title`** (where the table has one). Text fields show as "First": that is correct because one scope is active.

| # | Visual | Table | Fields | Formatting |
|---|---|---|---|---|
| 0 | Text card (top right) | `ier_freshness` | `FreshnessText` | No title |
| 1-4 | Card (new), one per KPI | `ier_kpi_cards` | Data: `StockoutRiskText` / `NearExpiryValueText` / `FEFOComplianceText` / `ReplenishmentOTIFText`. Reference label: the matching `…Detail` | Rename the field in the visual to the card name (Stockout risk, Near-expiry value, FEFO compliance, Replenishment OTIF). Callout value **and** reference label colour: **fx → Field value →** matching `…Color` |
| 5 | 100% stacked bar | `ier_stock_status_by_warehouse` | Y: `Warehouse`; X: `Positions`; Legend: `StockStatus`; Tooltips: `SharePct`, `WarehouseStockoutRiskPct` | Sort axis by `WarehouseStockoutRiskPct` descending. Legend colours: Stockout `#7F1D1D`, Low stock `#B91C1C`, Normal `#94A3B8`, Overstock `#1E3A8A` (they are also in `StatusColor`) |
| 6 | Clustered column | `ier_expiry_value_by_bucket` | X: `ExpiryBucket`; Y: `AtRiskValueUSD`; Tooltips: `AtRiskPacks`, `Lots`, `BucketSort` | Sort axis by `BucketSort` ascending. Columns colour **fx → Field value → `BarColor`**. `AtRiskValueUSD` format: Currency. Data labels on |
| 7 | Line and clustered column | `ier_fefo_wastage_trend` | X: `MonthLabel`; Column: `WastagePacks`; Line: `FEFOCompliancePct`, `FEFOTargetPct`; Tooltips: `WastageRatePct`, `ShippedPacks` | X sorts by itself (`YYYY-MM`; `*` = month not complete). Target line dashed grey; FEFO line navy. Secondary axis "FEFO %", minimum 90 |
| 8 | Clustered bar | `ier_top_near_expiry_medicines` | Y: `Medicine`; X: `AtRiskValueUSD`; Tooltips: `Critical30ValueUSD`, `AtRiskPacks`, `Lots`, `DiseaseCategory` | Already the top 10. Sort by `AtRiskValueUSD` descending. Bars **fx → Field value → `BarColor`** (red = some of it expires within 30 days) |
| 9 | Table (page "Needs attention") | `ier_attention_positions` | `Warehouse`, `Medicine`, `StockStatus`, `ClosingPacks`, `SafetyStockPacks`, `DaysOfSupply`, `SuggestedOrderPacks` | Sort by `DaysOfSupply` ascending. **Totals off** |
| 10 | Table (page "Needs attention") | `ier_attention_lots` | `Warehouse`, `Medicine`, `WarehouseLotID`, `ProductionBatchID`, `ExpiryDate`, `DaysToExpiry`, `ClosingPacks`, `ValueAtCostUSD`, `SuggestedAction` | Sort by `DaysToExpiry` ascending. **Totals off** |

In tables 9 and 10, set every number column to **Don't summarize** (Fields pane → column → dropdown).

## 4. What each number means

| Column | Definition |
|---|---|
| Stockout risk | Share of warehouse × medicine positions on the latest snapshot day at or below safety stock (incl. stockouts). Target ≤ 5%. Compared with the same day one month earlier |
| Near-expiry value | Closing packs × unit manufacturing cost (price version valid that day) for lots expiring in 1-90 days, latest day. Red if the ≤ 30-day part is over $25K or the total grew more than 5% in a month |
| FEFO compliance | Shipped packs from FEFO-compliant picks ÷ all shipped packs, latest month. Target ≥ 95% |
| Replenishment OTIF | Plant-to-warehouse delivery lines on time and in full ÷ all lines, last 3 months (few deliveries per warehouse per month). Target ≥ 96% |
| Wastage rate | (Expired + damaged) ÷ (shipped + expired + damaged) packs |
| Suggested order | Max stock − closing stock (refill to max) |

Safety stock, reorder point, max stock and days of supply come from Silver (`docs/design/phase2_ier_review.md` §2).
