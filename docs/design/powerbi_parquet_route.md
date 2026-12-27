# Power BI data route (all phases): Parquet files

Every phase's report reads **Parquet files**, never `gold.duckdb` directly.

```
Gold DAG ──> gold.powerbi views ──> warehouse/parquet/<phase>/*.parquet   (in the repo: the main copy)
                                          │ copied at the end of the DAG
                                          ▼
                                   POWERBI_DIR/<phase>/*.parquet           (Power BI reads these; for us D:\pharma-bi\<phase>\)
```

| Phase | DAG | Repo folder | Power BI folder | Parameter |
|---|---|---|---|---|
| 1 SDI | `phase1_gold_sdi` | `warehouse/parquet/sdi/` | `D:\pharma-bi\sdi\` | `SDIFolder` |
| 2 IER | `phase2_gold_ier` | `warehouse/parquet/ier/` | `D:\pharma-bi\ier\` | `IERFolder` |
| 3 TCI | `phase3_gold_tci` | `warehouse/parquet/tci/` | `D:\pharma-bi\tci\` | `TCIFolder` |
| 4 IIC | `phase4_master` | `warehouse/parquet/iic/` | `D:\pharma-bi\iic\` | `IICFolder` |

**Why:** through ODBC, Power BI keeps `gold.duckdb` open, and Windows then refuses to let the DAG replace it. Power BI reads a Parquet file and lets go of it. So the demo works with the report open: **run the DAG → click Refresh → the new numbers show.** No ODBC driver is needed either.

Every file is written under a temporary name and then swapped in, so Power BI never reads half a file. If the copy to `D:` fails, the DAG logs a warning and stays green; run it again.

## Switching `SDI_Final.pbix` (one time, ~10 minutes)

1. **Files:** pull the branch and trigger `phase1_gold_sdi` once. Check that `D:\pharma-bi\sdi\` has 8 files: `Sales`, `Demand`, `Date`, `Medicine`, `Pharmacy`, `Hospital`, `Channel`, `Region` (`.parquet`).
2. Open `SDI_Final.pbix` → **Home → Transform data** (Power Query Editor).
3. **Home → Manage Parameters → New:** Name `SDIFolder`, Type **Text**, Current value `D:\pharma-bi\sdi\` (with the trailing `\`) → OK.
4. For each of the 8 tables: select it on the left → **Home → Advanced Editor** → replace **only the Source line**. Leave the other lines as they are.
   - If it reads `Source = Odbc.Query(GoldConnection, "SELECT * FROM gold.powerbi.Sales"),`
     change it to `Source = Parquet.Document(File.Contents(SDIFolder & "Sales.parquet")),`
   - Use the table's own name each time. For **Date** it is `"Date.parquet"`, even though the old line has `""Date""`.
   - If instead it starts with `Odbc.DataSource(...)` followed by navigation steps (`… {[Name="powerbi"]}[Data]`, `{[Name="Sales"]}[Data]`): replace the `Odbc.DataSource` line with the `Parquet.Document` line above, delete the navigation lines, and make the next step refer to `Source`.
   - Click **Done**. The preview must show the data without an error.
5. **Close & Apply.** Spot-check one number on the page, e.g. a KPI card, against before.
6. Optional: delete the `GoldConnection` parameter once no query uses it (**Manage Parameters**).
7. **Save.** Then copy the `.pbix` back into the repo (`bi/powerbi/pbip/SDI_Final.pbix`) and commit it.

Column names and types are the same as before, so relationships, measures and visuals are untouched.

## A new phase

1. Create its views in `gold.powerbi` (one SQL file in `sql/gold/powerbi/`).
2. At the end of its Gold DAG, call `export_parquet_for_powerbi("<phase>", <view names>)` (`src/pharma_dwh/gold/sdi/load.py`).
3. In Power BI: a `<Phase>Folder` parameter and `Parquet.Document(File.Contents(<Phase>Folder & "<view>.parquet"))` per table.
