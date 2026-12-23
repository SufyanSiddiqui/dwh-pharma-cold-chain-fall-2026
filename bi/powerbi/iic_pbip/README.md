# IIC dashboard: Power BI project (PBIP)

**Business question:** which warehouse x medicine positions need an order, a transfer or a hold today, and how much stock is short, stuck or at risk?

Built on the Phase 4 fact constellation, in the same layout and format as the IER and TCI projects:
- **Model:** 2 facts (`Position`, `Demand`), 3 conformed dimensions (`Date`, `Warehouse`, `Medicine`), 5 relationships, 15 core measures plus card text and colour measures. Stock measures read the last day in the date range (stock is not added over time).
- **Page 1, Overview:**
  - 4 slicers (date range, region, warehouse, disease category), plus Reset and Worklist buttons.
  - 4 KPI cards: positions below reorder point, days of supply, stock at risk, excess stock value.
  - 4 charts: positions by warehouse and action, days of supply by disease category, month-end stock value by action, and outbound vs pharmacy sales vs hospital forecast by month (drill-across).
- **Page 2, Worklist:** the same slicers (synced) and a table of positions to hold, write off, transfer or order, sorted by packs to order.
- **Colours:** red means bad or a missed target and green means OK, on every visual. Each action keeps one colour: Hold red, Write-off orange, Transfer light blue, Order dark blue, Excess grey, OK green.

Edit it in Power BI Desktop and save; it stays a PBIP. (`scripts/design/build_iic_pbip.py` built the first version and no longer overwrites it.)

## Open it (Windows)

1. **Data:** `phase4_master` runs after `phase3_gold_tci`. It writes the 5 tables as Parquet files to `warehouse/parquet/iic/` and copies them to `D:\pharma-bi\iic\`.
2. **Copy the project to D:** from Ubuntu:
   ```bash
   cp -r ~/pharma-dwh/bi/powerbi/iic_pbip /mnt/d/pharma-bi/
   ```
3. **Open** `D:\pharma-bi\iic_pbip\IIC.pbip` and click **Refresh**.
4. **Folder:** if your files aren't in `D:\pharma-bi\iic\`, go to **Home → Transform data → Edit parameters**, change **IICFolder** (keep the trailing `\`), then refresh.
