# IER dashboard: Power BI project (PBIP)

Two pages, built on the Phase 2 star schema:
- **Model:** 2 facts (`Inventory`, `Deliveries`), 5 dimensions (`Date`, `Warehouse`, `Medicine`, `Stock Status`, `Shipment Profile`), 8 relationships, 5 core measures plus display measures (card text and colour, 12-month / 5-month windows, top 5).
- **Page 1, Overview:** 5 slicers + reset, 5 KPI cards, a full-width area chart of stockout risk (last 12 months), then stockout risk and near-expiry value by days left for the top 5 warehouses.
- **Page 2, Expiry & Stockout Detail:** the same slicers (synced), a ribbon chart of near-expiry value by days left (latest 5 months), FEFO vs OTIF (last 12 months), and two tables: positions at stockout risk and near-expiry lots.
- **Colours:** charts use a cool palette (magenta = 30 days or less, purple = 31-60, lilac = 61-90). Only the KPI cards use red (misses target), blue (within 10% of it) and green (beats it).

Edit it in Power BI Desktop and save; it stays a PBIP. (`scripts/design/build_ier_pbip.py` built the first version and no longer overwrites it.) Design and definitions: [the build guide](../../../docs/design/phase2_ier_powerbi_guide.md).

## Open it (Windows)

1. **Data:** run `phase2_gold_ier` once with this branch. It writes the 7 star-schema tables as Parquet files to `warehouse/parquet/ier/` in the repo and copies them to `D:\pharma-bi\ier\`, which the report reads. No ODBC driver is needed.
2. **Copy the project to D:** from Ubuntu:
   ```bash
   cp -r ~/pharma-dwh/bi/powerbi/ier_pbip /mnt/d/pharma-bi/
   ```
3. **Open** `D:\pharma-bi\ier_pbip\IER.pbip` and click **Refresh**.
4. **Folder:** if your files aren't in `D:\pharma-bi\ier\`, go to **Home → Transform data → Edit parameters**, change **IERFolder** (keep the trailing `\`), then refresh.

**Live refresh:** keep the report open, run the DAG, then click **Refresh**. Power BI does not hold the Parquet files open, so the DAG can replace them.

Save with **File → Save**; it stays a PBIP. To commit your edits, copy the folder back into the repo.
