# Phase 2 (IER) Power BI build guide: one page, no DAX

**Question:** where are we short of stock, where is stock about to expire, and what do we do today?

Gold has **one table per visual** in the `powerbi` schema. Each table already holds the final numbers, status text, colours, sort order and the takeaway title. There are no slicers, no relationships and no measures: drag the columns into the visual and format it.

The tables are rebuilt and checked by `phase2_gold_ier` after every load (`sql/gold/powerbi/02_ier_powerbi_tables.sql`). A failed check fails the DAG, so a refresh never shows numbers that disagree with each other.

## 1. Load

1. Connect as in Phase 1 (`phase1_sdi_powerbi_spec.md` §3: **Get data → ODBC**, DSN `(None)`, same connection string, SQL statement empty).
2. In the Navigator, open schema **powerbi** and tick the 4 `ier_` tables → **Load**.
3. In Model view, delete any relationship Power BI created between them. The tables are independent.
4. Two one-click sort settings (select the column → Column tools → **Sort by column**):
   - `ier_stock_status_by_warehouse[StockStatus]` by `StatusSort`
   - `ier_expiry_value_by_warehouse[ExpiryBucket]` by `BucketSort`

## 2. The page (16:9)

```
┌──────────────────────────────────────────────────────────────┐
│ Inventory, Expiry & Replenishment          FreshnessText      │
├──────────────┬──────────────┬──────────────┬─────────────────┤
│ Stockout risk│ Near-expiry  │ FEFO         │ Replenishment   │  1
│              │ value        │ compliance   │ OTIF            │
├──────────────┴──────────────┼──────────────┴─────────────────┤
│ Stock status by warehouse   │ Near-expiry value by warehouse │  2, 3
├─────────────────────────────┴────────────────────────────────┤
│ Action list                                                   │  4
└──────────────────────────────────────────────────────────────┘
```

| # | Visual | Table | Fields | Formatting |
|---|---|---|---|---|
| Header | Card (new) | `ier_kpi_cards` | `FreshnessText` | No title, no background, small grey text |
| 1 | Card (new), 4 cards | `ier_kpi_cards` | Data: `StockoutRiskText` / `NearExpiryValueText` / `FEFOComplianceText` / `ReplenishmentOTIFText`. Reference label: the matching `…Detail` | Rename the field in the visual to the card name. Callout value **and** reference label colour: **fx → Field value →** the matching `…Color` |
| 2 | 100% stacked bar | `ier_stock_status_by_warehouse` | Y: `Warehouse`; X: `Positions`; Legend: `StockStatus`; Tooltips: `SharePct`, `WarehouseStockoutRiskPct` | Title **fx → Field value → `Title`**. Sort axis by `WarehouseStockoutRiskPct`, descending. Legend colours (from `StatusColor`): Stockout `#7F1D1D`, Low stock `#B91C1C`, Normal `#94A3B8`, Overstock `#1E3A8A` |
| 3 | Stacked bar | `ier_expiry_value_by_warehouse` | Y: `Warehouse`; X: `AtRiskValueUSD`; Legend: `ExpiryBucket`; Tooltips: `AtRiskPacks`, `WarehouseTotalUSD` | Title **fx → `Title`**. Sort axis by `WarehouseTotalUSD`, descending. Legend colours (from `BucketColor`): Within 30 days `#B91C1C`, 31-60 `#B45309`, 61-90 `#94A3B8`. `AtRiskValueUSD` format: Currency |
| 4 | Table | `ier_action_list` | `Warehouse`, `Medicine`, `Issue`, `StockPacks`, `DaysLeft`, `Action` | Title **fx → `Title`**. Sort by `Priority` (add it, then hide the column by shrinking it) or by `DaysLeft` ascending. Every number column: **Don't summarize**. Totals off |

Text fields show as "First": that is correct because each card table has one row.

## 3. What each number means

| Card / column | Definition | Target |
|---|---|---|
| Stockout risk | Share of warehouse × medicine positions on the latest snapshot day at or below safety stock (incl. out of stock). Compared with the same day a month earlier | ≤ 5% |
| Near-expiry value | Packs in lots expiring within 90 days × unit manufacturing cost (price version valid that day), latest day | ≤ $25K |
| FEFO compliance | Shipped packs that followed first-expired-first-out ÷ all shipped packs, latest month vs the month before | ≥ 95% |
| Replenishment OTIF | Plant-to-warehouse delivery lines on time and in full ÷ all lines, latest month vs the month before | ≥ 96% |
| Action list | Out of stock or below safety stock → order up to max stock (`Order N packs`, `DaysLeft` = days of supply). Lot expiring within 30 days → ship it first, or move it if cold chain (`DaysLeft` = days to expiry) | |

Safety stock and max stock come from each medicine's policy and its last 28 days of shipments (`docs/design/phase2_ier_review.md` §2).
