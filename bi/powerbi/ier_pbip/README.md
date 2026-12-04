# IER dashboard: Power BI project (PBIP)

One page, built on the Phase 2 star schema:
- **Model:** 2 facts (`Inventory`, `Deliveries`), 5 dimensions (`Date`, `Warehouse`, `Medicine`, `Stock Status`, `Shipment Profile`), 8 relationships, 5 measures.
- **Page:** 5 slicers (date range, region, warehouse, disease category, storage type) + reset, 5 KPI cards, 2 line charts, 3 bar charts.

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
