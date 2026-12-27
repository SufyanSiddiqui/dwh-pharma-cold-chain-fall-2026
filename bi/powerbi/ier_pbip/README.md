# IER dashboard: Power BI project (PBIP)

Two pages, built on the Phase 2 star schema:
- **Model:** 2 facts (`Inventory`, `Deliveries`), 5 dimensions (`Date`, `Warehouse`, `Medicine`, `Stock Status`, `Shipment Profile`), 8 relationships, 5 core measures plus display measures (card text and colour, 12-month / 5-month windows, top 5).
- **Page 1, Overview:** 5 slicers + reset, 5 KPI cards, a full-width area chart of stockout risk (last 12 months), then stockout risk and near-expiry value by days left for the top 5 warehouses.
- **Page 2, Expiry & Stockout Detail:** the same slicers (synced), a ribbon chart of near-expiry value by days left (latest 5 months), FEFO vs OTIF (last 12 months), and two tables: positions at stockout risk and near-expiry lots.
- **Colours:** charts use a cool palette (magenta = 30 days or less, purple = 31-60, lilac = 61-90). Only the KPI cards use red (misses target), blue (within 10% of it) and green (beats it).

`IER.pbip` is the project Power BI Desktop edits (text files, so Git shows every change); `IER.pbix` is a single-file copy of it for opening anywhere. (`scripts/design/build_ier_pbip.py` built the first version and no longer overwrites it.) Design and definitions: [the build guide](../../../docs/design/phase2_ier_powerbi_guide.md).

## Open it (Windows)

**Without the pipeline:** open `IER.pbix` (or `IER.pbip`), go to **Home → Transform data → Edit parameters**, set **IERFolder** to the repo's `warehouse\parquet\ier\` folder (for example `C:\pharma-dwh\warehouse\parquet\ier\`, keep the trailing `\`), then **Refresh**. The committed files hold data up to 30 Apr 2026.

**With the pipeline:**
1. **Data:** `phase2_gold_ier` writes the 7 tables as Parquet files to `warehouse/parquet/ier/` and copies them to `POWERBI_DIR/ier/` (for us `D:\pharma-bi\ier\`, the default of **IERFolder**).
2. **Copy the project to D:** from Ubuntu. Use `rsync --delete`, not `cp -r`, or deleted visuals stay behind and show under the new ones:
   ```bash
   rsync -a --delete --exclude '.pbi/' ~/pharma-dwh/bi/powerbi/ier_pbip/ /mnt/d/pharma-bi/ier_pbip/
   ```
3. **Open** `D:\pharma-bi\ier_pbip\IER.pbip` and click **Refresh**. If it is already open, Desktop asks to load the external changes: click **OK**.

**Live refresh:** keep the report open, let the DAG finish, then click **Refresh**. Power BI does not hold the Parquet files open, so the DAG can replace them.

**Save your edits back to the repo** with `-rlt` (not `-a`, which would mark every file as executable):
```bash
rsync -rlt --delete --exclude '.pbi/' /mnt/d/pharma-bi/ier_pbip/ ~/pharma-dwh/bi/powerbi/ier_pbip/
```
