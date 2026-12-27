# TCI dashboard: Power BI project (PBIP)

**Business question:** where is the cold chain breaking, which lots did it touch, and which carriers miss?

Built on the Phase 3 star schema, in the same layout and format as the IER project:
- **Model:** 3 facts (`Exposure`, `Deliveries`, `Lots`), 4 shared dimensions (`Date`, `Warehouse`, `Storage Zone`, `Carrier`), 11 relationships, 7 core measures plus card text and colour measures.
- **Page 1, Overview:** 4 slicers, Reset and Lot detail buttons, 4 KPI cards (excursion rate, cold-chain lots monitored, packs sold from excursion lots, carrier OTIF), then a full-width area chart of excursion rate by zone type (last 12 months), then hours out of range by warehouse and OTIF by carrier.
- **Page 2, Lot detail:** the same slicers (synced), a 100% stacked bar of lots by monitoring status per warehouse, a scatter of carrier freight per pack vs OTIF, and two tables: lots stored during an excursion (recall check) and zones by hours out of range.
- **Colours:** charts use a cool palette; cold chain is blue, ambient cyan, excursion and below-target OTIF magenta, not monitored purple, clean light blue. Only the KPI cards use red, blue and green (see the IIC README).

`TCI.pbip` is the project Power BI Desktop edits (text files, so Git shows every change). It opens directly from the repo; Desktop loads the data on the first Refresh. (`scripts/design/build_tci_pbip.py` built the first version and no longer overwrites it.)

## Open it (Windows)

**Without the pipeline:** open `TCI.pbip`, go to **Home → Transform data → Edit parameters**, set **TCIFolder** to the repo's `warehouse\parquet\tci\` folder (for example `C:\pharma-dwh\warehouse\parquet\tci\`, keep the trailing `\`), then **Refresh**. The committed files hold data up to 30 Jun 2026.

**With the pipeline:**
1. **Data:** `phase3_gold_tci` writes the 7 tables as Parquet files to `warehouse/parquet/tci/` and copies them to `POWERBI_DIR/tci/` (for us `D:\pharma-bi\tci\`, the default of **TCIFolder**).
2. **Copy the project to D:** from Ubuntu. Use `rsync --delete`, not `cp -r`, or deleted visuals stay behind and show under the new ones:
   ```bash
   rsync -a --delete --exclude '.pbi/' ~/pharma-dwh/bi/powerbi/tci_pbip/ /mnt/d/pharma-bi/tci_pbip/
   ```
3. **Open** `D:\pharma-bi\tci_pbip\TCI.pbip` and click **Refresh**. If it is already open, Desktop asks to load the external changes: click **OK**.

**Live refresh:** keep the report open, let the DAG finish, then click **Refresh**. Power BI does not hold the Parquet files open, so the DAG can replace them.

**Save your edits back to the repo** with `-rlt` (not `-a`, which would mark every file as executable):
```bash
rsync -rlt --delete --exclude '.pbi/' /mnt/d/pharma-bi/tci_pbip/ ~/pharma-dwh/bi/powerbi/tci_pbip/
```
