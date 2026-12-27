# Phase 2 (IER) Power BI: one page on the star schema

> **Historical:** this is the first build guide (one page). The final two-page dashboard is described in [bi/powerbi/ier_pbip/README.md](../../bi/powerbi/ier_pbip/README.md) and the Phase 2 report.

**Question:** where are we about to run short of stock or let it expire, and is replenishment keeping up?
**Audience:** supply-chain leadership. Every slicer filters every visual, through the star schema.

The project is ready to open: `bi/powerbi/ier_pbip/IER.pbip` (edited in Power BI Desktop; how to open it is in its README).

## 1. Model

Power BI imports 7 views from schema `powerbi` (`sql/gold/powerbi/02_ier_powerbi_views.sql`). They show the Gold star schema as it is, with no pre-aggregation. After every load, `phase2_gold_ier` writes them as Parquet files to `warehouse/parquet/ier/` and copies them to `D:\pharma-bi\ier\`, which the report reads ([the standard route](powerbi_parquet_route.md)).

```
                 Date ─────────┬───────────── Date
                               │
 Stock Status ── Inventory ────┼──── Deliveries ── Shipment Profile
  (junk dim)   (lot × day)     │   (shipment line)    (junk dim)
                               │
          Warehouse, Medicine ─┴─ Warehouse, Medicine   (conformed)
```

| Relationship (many → one, single direction) | |
|---|---|
| `Inventory[SnapshotDateKey]` → `Date[DateKey]` | `Deliveries[DeliveryDateKey]` → `Date[DateKey]` |
| `Inventory[WarehouseKey]` → `Warehouse[WarehouseKey]` | `Deliveries[WarehouseKey]` → `Warehouse[WarehouseKey]` |
| `Inventory[MedicineKey]` → `Medicine[MedicineKey]` | `Deliveries[MedicineKey]` → `Medicine[MedicineKey]` |
| `Inventory[InventoryStatusKey]` → `Stock Status[InventoryStatusKey]` | `Deliveries[ShipmentProfileKey]` → `Shipment Profile[ShipmentProfileKey]` |

`phase2_gold_ier` checks after every load that every fact key has its dimension row (no blank members), that dimension keys are unique, and that the views give the same stockout risk and near-expiry value as the summary tables.

## 2. The 5 measures

Stock is a snapshot, so the two stock measures read the **last snapshot day in the selected dates**. FEFO and OTIF are flows, so they cover the whole period.

| Measure | Definition | Target |
|---|---|---|
| Stockout Risk % | Share of warehouse × medicine positions at or below safety stock (incl. out of stock), last day | ≤ 5% |
| Near-Expiry Value | Stock in lots expiring within 90 days × unit manufacturing cost (version valid that day), last day | ≤ $25K |
| FEFO Compliance % | Shipped packs that followed first-expired-first-out ÷ all shipped packs | ≥ 95% |
| Replenishment OTIF % | Plant-to-warehouse delivery lines on time and in full ÷ all lines | ≥ 96% |
| Top 5 Near-Expiry Value | Near-Expiry Value for the 5 highest medicines in the current filters, blank for the rest | |

The 5th card, **Wastage** (expired + damaged, at cost), is a plain sum of `Inventory[WastageValueUSD]` and needs no measure. **Stock as of** is the latest `Inventory[SnapshotDate]`.

## 3. The page (1280 × 720)

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Inventory, Expiry & Replenishment                        Stock as of …   │
│ [Date range] [Region] [Warehouse] [Disease category] [Storage]  [Reset] │
├─────────────┬─────────────┬─────────────┬─────────────┬─────────────────┤
│ Stockout    │ Near-expiry │ FEFO        │ Replenish.  │ Wastage         │
│ risk        │ stock       │ compliance  │ OTIF        │                 │
├─────────────┴─────────────┴─┬───────────┴─────────────┴─────────────────┤
│ Line: stockout risk by month │ Line: FEFO % and OTIF % by month         │
├──────────────────────┬───────┴──────────────┬───────────────────────────┤
│ Bar: stockout risk   │ Stacked bar: near-   │ Bar: top 5 medicines by   │
│ by warehouse         │ expiry value by      │ near-expiry value         │
│                      │ warehouse × days left│                           │
└──────────────────────┴──────────────────────┴───────────────────────────┘
```

Clicking a bar (e.g. one warehouse) cross-filters the other visuals. **Reset filters** clears every slicer. Near-expiry colours: ≤ 30 days red, 31-60 amber, 61-90 grey.
