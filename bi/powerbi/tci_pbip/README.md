# TCI dashboard: Power BI project (PBIP)

**Business question:** where is the cold chain breaking, which lots did it touch, and which carriers miss?

Built on the Phase 3 star schema, in the same layout and format as the IER project:
- **Model:** 3 facts (`Exposure`, `Deliveries`, `Lots`), 4 shared dimensions (`Date`, `Warehouse`, `Storage Zone`, `Carrier`), 11 relationships, 7 core measures plus card text and colour measures.
- **Page 1, Overview:** 4 slicers, Reset and Lot detail buttons, 4 KPI cards (excursion rate, cold-chain lots monitored, packs sold from excursion lots, carrier OTIF), then a full-width area chart of excursion rate by zone type (last 12 months), then hours out of range by warehouse and OTIF by carrier.
- **Page 2, Lot detail:** the same slicers (synced), a 100% stacked bar of lots by monitoring status per warehouse, a scatter of carrier freight per pack vs OTIF, and two tables: lots stored during an excursion (recall check) and zones by hours out of range.
- **Colours:** charts use a cool palette; cold chain is blue, ambient cyan, excursion and below-target OTIF magenta, not monitored purple, clean light blue. Only the KPI cards use red, blue and green (see the IIC README).

Edit it in Power BI Desktop and save; it stays a PBIP. (`scripts/design/build_tci_pbip.py` built the first version and no longer overwrites it.)

## Open it (Windows)

1. **Data:** run `phase3_gold_tci` once (it runs after `phase2_gold_ier`). It writes the 7 tables as Parquet files to `warehouse/parquet/tci/` and copies them to `D:\pharma-bi\tci\`.
2. **Copy the project to D:** from Ubuntu:
   ```bash
   cp -r ~/pharma-dwh/bi/powerbi/tci_pbip /mnt/d/pharma-bi/
   ```
3. **Open** `D:\pharma-bi\tci_pbip\TCI.pbip` and click **Refresh**.
4. **Folder:** if your files aren't in `D:\pharma-bi\tci\`, go to **Home → Transform data → Edit parameters**, change **TCIFolder** (keep the trailing `\`), then refresh.
