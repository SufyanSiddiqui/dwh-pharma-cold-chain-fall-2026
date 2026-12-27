# IIC dashboard: Power BI project (PBIP)

**Business question:** which warehouse x medicine positions need an order, a transfer or a hold today, and how much stock is short, stuck or at risk?

Built on the Phase 4 fact constellation, in the same layout and format as the IER and TCI projects:
- **Model:** 2 facts (`Position`, `Demand`), 3 conformed dimensions (`Date`, `Warehouse`, `Medicine`), 5 relationships, 15 core measures plus card text and colour measures. Stock measures read the last day in the date range (stock is not added over time).
- **Page 1, Overview:** 4 slicers, Reset and Worklist buttons, 4 KPI cards (positions below reorder point, days of supply, stock at risk, excess stock value), then a full-width ribbon chart of month-end stock value by action (latest 5 months), then a 100% stacked bar of the action mix by warehouse and the 5 disease categories with the fewest days of supply.
- **Page 2, Worklist:** the same slicers (synced), an area chart of outbound vs hospital forecast vs pharmacy sales (last 12 months, drill-across), and two tables: order or transfer in (by packs to order), and hold, write-off risk or excess (by stock value).
- **Page 3, Warehouse Network:** a map of the warehouses (bubble = positions, slices = action) and a table of warehouses ranked by stock at risk. The map uses `Warehouse[Location]` (city, state); if Desktop says map visuals are disabled, turn them on in File → Options → Security.
- **Colours:** charts use a cool palette (blue, cyan, purple, magenta, pink); magenta marks the worst case. Actions: Hold magenta, Write-off purple, Transfer cyan, Order blue, Excess pink, OK light grey. Only the KPI cards use red (misses target), blue (within 10% of it) and green (beats it); the change line is green when improving and red when worsening.

Edit it in Power BI Desktop and save; it stays a PBIP. (`scripts/design/build_iic_pbip.py` built the first version and no longer overwrites it.)

## Open it (Windows)

1. **Data:** `phase4_master` runs after `phase3_gold_tci`. It writes the 5 tables as Parquet files to `warehouse/parquet/iic/` and copies them to `D:\pharma-bi\iic\`.
2. **Copy the project to D:** from Ubuntu:
   ```bash
   cp -r ~/pharma-dwh/bi/powerbi/iic_pbip /mnt/d/pharma-bi/
   ```
3. **Open** `D:\pharma-bi\iic_pbip\IIC.pbip` and click **Refresh**.
4. **Folder:** if your files aren't in `D:\pharma-bi\iic\`, go to **Home → Transform data → Edit parameters**, change **IICFolder** (keep the trailing `\`), then refresh.
