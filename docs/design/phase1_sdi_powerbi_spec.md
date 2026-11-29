# Phase 1 SDI dashboard: Power BI build spec

One Power BI report on the Gold layer (`gold.duckdb`). It has one main page and four hidden detail pages. The design follows the course lecture "Designing Impactful BI Dashboards" (Lecture 11): a few KPIs at the top, a few main views, and detail one click away.

> **Only have drive C:? Use `C:\pharma-bi` instead of `D:\pharma-bi`.**
>
> The report expects its data at `D:\pharma-bi\gold.duckdb`. If you don't have a D: drive, change these four things.
>
> 1. **Make the folder** `C:\pharma-bi\`.
> 2. **Pipeline copy target.** In `.env`, set `POWERBI_DIR=/mnt/c/pharma-bi`, then run `docker compose up -d --force-recreate`. The Gold DAG will copy `gold.duckdb` there after every run. To copy by hand instead:
>    ```bash
>    cp ~/pharma-dwh/warehouse/gold.duckdb ~/pharma-dwh/bi/powerbi/sdi_theme.json /mnt/c/pharma-bi/
>    ```
> 3. **Connection string in Power BI.** The new string is:
>    ```
>    Driver={DuckDB Driver};Database=C:\pharma-bi\gold.duckdb;access_mode=READ_ONLY;
>    ```
>    Where you enter it depends on which file you open:
>    - **`.pbix` file:** go to **Home → Transform data → Data source settings**, select the ODBC source, then **Change Source…**. Replace `D:\` with `C:\` in the connection string, then **OK → Close**. If Power BI shows **Apply changes**, click it, then **Refresh**.
>    - **PBIP project (`bi/powerbi/pbip/SDI.pbip`):** go to **Home → Transform data → Edit parameters**, set **GoldConnection** to the string above, then **Refresh**.
>    - **Building from scratch:** use the string above wherever this spec says `D:\pharma-bi`.
> 4. **Theme file:** browse to `C:\pharma-bi\sdi_theme.json` instead.
>
> Nothing else changes: same queries, measures and pages.

## 1. Dashboard brief

| | |
|---|---|
| **User** | Demand planning lead (sales & demand intelligence) |
| **Decision** | Each month: where is demand not being met, and which channel or medicine needs action? |
| **Main question** | Is demand being met, and is revenue holding up? |
| **If the answer is bad** | Open *Needs attention*, find the cause on *Why did it change?*, and act on the rows in *Underlying data* (restock, check pricing or channel). |
| **Problem solved** | Dataset guide, Problem 1: sales and demand come from physical pharmacies, hospital pharmacies, e-commerce and hospital systems with no unified view. This page puts all four on one model, month and medicine. |

## 2. KPI definitions (metric contracts)

The KPI cards show the **latest month in the selected range** and compare it with the month before. Targets are our assumptions: the data has none.

| KPI | Definition | Unit and grain | Comparison | Exclusions and notes |
|---|---|---|---|---|
| Net revenue | Sum of `NetSalesAmountUSD` (gross − discount, no tax) | USD; sales transaction | vs previous month, % | Includes returns as recorded in the source |
| Gross margin % | `GrossMarginUSD` ÷ `NetSalesAmountUSD` | %; sales transaction | vs previous month, points | |
| Forecast accuracy | 1 − Σ\|forecast − consumed\| ÷ Σ consumed (1 − WAPE) | %; hospital × medicine × month | vs previous month; **target ≥ 90%** | Hospital systems only (source 06) |
| Fulfilment | Σ received ÷ Σ requested packs | %; hospital × medicine × month | vs previous month; **target ≥ 95%** | Hospital systems only (source 06) |

Refresh: one month of data per generator run. Dashboard data is refreshed by hand after the Gold DAG finishes (§9).

## 3. Connect to the Gold layer

Power BI Desktop runs on Windows. It reads a **copy** of `gold.duckdb`, so it can never lock the file the pipeline writes to.

**One-time setup**
1. Install **Power BI Desktop** from the Microsoft Store.
2. Install the **DuckDB ODBC driver** for Windows (x64) from the DuckDB website or the `duckdb/duckdb-odbc` GitHub releases. Run `odbc_install.exe` from the zip as administrator.
   - **Version:** use the release that matches the DuckDB engine in the pipeline, or newer. An older driver can't open the file.
   - **Check the engine version first:**
     ```bash
     docker compose exec -T airflow-scheduler python -c "import duckdb; print(duckdb.__version__)"
     ```
3. Make the folder `D:\pharma-bi\`. Copy `bi/powerbi/sdi_theme.json` there too. Windows can reach the repo at `\\wsl$\Ubuntu\home\<you>\pharma-dwh\`.
4. In Power BI, go to **File → Options and settings → Options → Current file → Data load** and untick **Autodetect new relationships after data is loaded**. You will create the relationships yourself in §4.
5. If you can't find the newer Card visual (the one with **Reference labels**) in §6, turn it on under **Options → Preview features**.

**Copy the Gold file (automatic)**

The last task of `phase1_gold_sdi`, `publish_for_powerbi`, copies `gold.duckdb` into the Power BI folder after every run.

One-time setup:
1. In `.env`, set `POWERBI_DIR=/mnt/d/pharma-bi`.
2. Recreate the containers so they pick up the new folder mount: `docker compose up -d --force-recreate`.

If Power BI is holding the file during a refresh, the task logs **"Power BI copy skipped"** and stays green. In that case, close Power BI and clear and re-run that task, or copy by hand as below.

**Manual copy (fallback).** Do this in Ubuntu after the `phase1_gold_sdi` DAG is green:
```bash
cd ~/pharma-dwh
ls warehouse/gold.duckdb.wal 2>/dev/null && echo "WAIT: Gold is still being written" \
  || { rm -f /mnt/d/pharma-bi/gold.duckdb.wal; cp warehouse/gold.duckdb /mnt/d/pharma-bi/gold.duckdb; }
```
Close Power BI's refresh before copying (don't copy mid-refresh). Keep the file name `gold.duckdb`. DuckDB names the catalog after the file, so the queries below use `gold.<table>`.

**Fast path: load all 8 at once (recommended)**

The 8 queries in §4 also exist as views in [sql/gold/powerbi/01_create_powerbi_views.sql](../../sql/gold/powerbi/01_create_powerbi_views.sql).

1. Create them once in Ubuntu, while no DAG is running. They stay in `gold.duckdb` and read the live tables, so you never need to re-run this after a refresh.
   ```bash
   docker compose exec -T airflow-scheduler python - <<'EOF'
   import duckdb
   con = duckdb.connect('/opt/airflow/warehouse/gold.duckdb')
   con.execute(open('/opt/airflow/sql/gold/powerbi/01_create_powerbi_views.sql').read())
   print(con.sql("SELECT table_name FROM information_schema.tables WHERE table_schema = 'powerbi'").fetchall())
   con.close()
   EOF
   ```
   It should print the 8 view names.
2. Re-run the copy command above.
3. In Power BI, go to **Get data → ODBC**, set DSN to `(None)` and enter the connection string below. **Leave SQL statement empty.**
4. The Navigator opens. Expand **gold → powerbi**, tick all 8 views (`Sales`, `Demand`, `Date`, `Medicine`, `Pharmacy`, `Hospital`, `Channel`, `Region`) and click **Load**.
5. If Power BI names a query something like `powerbi.Sales`, rename it to just `Sales`.

**Slow path: one query at a time**

Go to **Get data → ODBC**. Set **Data source name (DSN)** to `(None)`, open **Advanced options** and enter:
- **Connection string:** `Driver={DuckDB Driver};Database=D:\pharma-bi\gold.duckdb;access_mode=READ_ONLY;`
- **SQL statement:** the SQL from §4

Choose **Load**, then rename the query to the name in §4. If Power BI asks for credentials, pick **Default or Custom** with nothing filled in.

**If it fails**
- If the driver rejects `access_mode`, remove it and right-click `D:\pharma-bi\gold.duckdb` → Properties → tick **Read-only**.
- If a load fails with a lock or "already open" error, go to **Options → Current file → Data load** and untick **Enable parallel loading of tables**, then refresh again.

**Check after the first load:** in Power Query, `ColdChainFlag` and `IsCurrent` should show as True/False. Dates and money columns should be date and decimal types.

## 4. Data model: 8 import queries

Money columns are cast to `DOUBLE` so ODBC doesn't return them as text.

**Sales** (fact, one row per sale)
```sql
SELECT SalesTransactionID, SalesDateKey, MedicineKey, PharmacyKey, SalesProfileKey,
       QuantitySoldPacks, ReturnedQuantityPacks,
       CAST(NetSalesAmountUSD AS DOUBLE)  AS NetSalesAmountUSD,
       CAST(GrossMarginUSD AS DOUBLE)     AS GrossMarginUSD,
       CAST(DiscountAmountUSD AS DOUBLE)  AS DiscountAmountUSD,
       timezone('UTC', _loaded_at)        AS LoadedAtUTC
FROM gold.fact_sales
```

**Demand** (periodic snapshot, hospital × medicine × month)
```sql
SELECT HospitalDemandRecordID, DemandMonthKey, HospitalKey, MedicineKey,
       ForecastDemandPacks, RequestedQuantityPacks, ReceivedQuantityPacks,
       ConsumedQuantityPacks, UnfulfilledDemandPacks, StockoutDays
FROM gold.fact_hospital_demand
```

**Date** (calendar up to the last month that has data, so the slicer doesn't run to 2029)
```sql
SELECT DateKey, FullDate, MonthStartDate, YearMonth, MonthNum, MonthName,
       YearQuarter, Year
FROM gold.dim_date
WHERE DateKey > 0
  AND FullDate <= (SELECT MAX(FullDate) FROM gold.dim_date
                   WHERE DateKey IN (SELECT SalesDateKey FROM gold.fact_sales
                                     UNION SELECT DemandMonthKey FROM gold.fact_hospital_demand))
```

**Medicine** (SCD2: one row per price or status version)
```sql
SELECT MedicineKey, MedicineID, GenericName, FictionalBrandName, TherapeuticClass,
       DiseaseCategory, COALESCE(ColdChainFlag, FALSE) AS ColdChainFlag, ProductStatus,
       CAST(RecommendedRetailPriceUSD AS DOUBLE) AS RetailPriceUSD,
       CAST(WholesalePriceUSD AS DOUBLE)         AS WholesalePriceUSD,
       EffectiveFromDate, EffectiveToDate, IsCurrent
FROM gold.dim_medicine
```

**Pharmacy** (location outrigger flattened in)
```sql
SELECT p.PharmacyKey, p.PharmacyName, p.PharmacyType,
       COALESCE(l.City, 'Unknown') AS City, COALESCE(l.State, 'Unknown') AS State,
       COALESCE(l.Region, 'Unknown') AS Region
FROM gold.dim_pharmacy AS p
LEFT JOIN gold.dim_location AS l ON l.LocationKey = p.LocationKey
```

**Hospital** (SCD2, location flattened in)
```sql
SELECT h.HospitalKey, h.HospitalID, h.HospitalName, h.HospitalType, h.LicensedBeds,
       h.IsCurrent, COALESCE(l.State, 'Unknown') AS State,
       COALESCE(l.Region, 'Unknown') AS Region
FROM gold.dim_hospital AS h
LEFT JOIN gold.dim_location AS l ON l.LocationKey = h.LocationKey
```

**Channel** (junk dimension `junk_sales_profile`)
```sql
SELECT SalesProfileKey, ChannelGroup, SalesChannel, CustomerSegment, PayerType,
       PaymentMethod, ReturnFlag
FROM gold.junk_sales_profile
```

**Region** (conformed slicer table, so one Region slicer filters both facts)
```sql
SELECT DISTINCT COALESCE(Region, 'Unknown') AS Region FROM gold.dim_location
UNION
SELECT 'Unknown'
```

**Relationships** (Model view; all one-to-many, single direction)

After loading, open Model view and delete any relationship that is not in this table, especially any link between Sales and Demand. Check that each of the 9 shows **One to many** and **Single**.

| From (one side) | To (many side) |
|---|---|
| `Date[DateKey]` | `Sales[SalesDateKey]` |
| `Date[DateKey]` | `Demand[DemandMonthKey]` |
| `Medicine[MedicineKey]` | `Sales[MedicineKey]` |
| `Medicine[MedicineKey]` | `Demand[MedicineKey]` |
| `Pharmacy[PharmacyKey]` | `Sales[PharmacyKey]` |
| `Channel[SalesProfileKey]` | `Sales[SalesProfileKey]` |
| `Hospital[HospitalKey]` | `Demand[HospitalKey]` |
| `Region[Region]` | `Pharmacy[Region]` |
| `Region[Region]` | `Hospital[Region]` |

The facts are deliberately not linked to each other, so the model never adds hospital-pharmacy sales to hospital consumption (they overlap).

**Model housekeeping**
- `Date[MonthName]`: **Sort by column** = `MonthNum`.
- Hierarchies (right-click a field → *Create hierarchy*):
  - **Calendar** = `Year` › `YearQuarter` › `YearMonth`
  - **Product** = `TherapeuticClass` › `GenericName`
- Calculated column for the mover charts, so cold-chain is marked by a symbol and not by colour alone:
  ```DAX
  Medicine Label = Medicine[GenericName] & IF ( Medicine[ColdChainFlag], " ❄", "" )
  ```
- Hide the key and ID columns (names ending in `Key`) in Report view. **Do not hide** `Region[Region]` or `Date[MonthStartDate]`: the slicers and drill-through use them.

## 5. DAX measures

Create a table **_Measures** (*Enter data*, one blank column, then delete that column). Put every measure in it.

**Base**
```DAX
Net Revenue = SUM ( Sales[NetSalesAmountUSD] )
Gross Margin = SUM ( Sales[GrossMarginUSD] )
Gross Margin % = DIVIDE ( [Gross Margin], [Net Revenue] )
Packs Sold = SUM ( Sales[QuantitySoldPacks] )
Forecast Packs = SUM ( Demand[ForecastDemandPacks] )
Consumed Packs = SUM ( Demand[ConsumedQuantityPacks] )
Requested Packs = SUM ( Demand[RequestedQuantityPacks] )
Received Packs = SUM ( Demand[ReceivedQuantityPacks] )
Unfulfilled Packs = SUM ( Demand[UnfulfilledDemandPacks] )
Fulfilment % = DIVIDE ( [Received Packs], [Requested Packs] )
Forecast Accuracy % =
    VAR c = [Consumed Packs]
    RETURN IF ( c > 0,
        1 - DIVIDE ( SUMX ( Demand, ABS ( Demand[ForecastDemandPacks] - Demand[ConsumedQuantityPacks] ) ), c ) )
```

**Latest month in the selected range.** This respects the month and Region slicers but ignores medicine, channel, pharmacy and hospital filters, so every row of a table compares the same two months.
```DAX
Latest Month =
    CALCULATE ( MAXX ( Sales, RELATED ( 'Date'[MonthStartDate] ) ),
        REMOVEFILTERS ( Medicine ), REMOVEFILTERS ( Channel ), REMOVEFILTERS ( Pharmacy ) )
Latest Demand Month =
    CALCULATE ( MAXX ( Demand, RELATED ( 'Date'[MonthStartDate] ) ),
        REMOVEFILTERS ( Medicine ), REMOVEFILTERS ( Hospital ) )
```

**Latest month (LM) vs previous month (PM)**
```DAX
Net Revenue LM =
    VAR m = [Latest Month]
    RETURN CALCULATE ( [Net Revenue], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
Net Revenue PM =
    VAR m = EDATE ( [Latest Month], -1 )
    RETURN CALCULATE ( [Net Revenue], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
Revenue Change % = DIVIDE ( [Net Revenue LM] - [Net Revenue PM], [Net Revenue PM] )
Revenue Change USD = [Net Revenue LM] - [Net Revenue PM]

Gross Margin % LM =
    VAR m = [Latest Month]
    RETURN CALCULATE ( [Gross Margin %], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
Gross Margin % PM =
    VAR m = EDATE ( [Latest Month], -1 )
    RETURN CALCULATE ( [Gross Margin %], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )

Forecast Accuracy % LM =
    VAR m = [Latest Demand Month]
    RETURN CALCULATE ( [Forecast Accuracy %], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
Forecast Accuracy % PM =
    VAR m = EDATE ( [Latest Demand Month], -1 )
    RETURN CALCULATE ( [Forecast Accuracy %], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )

Fulfilment % LM =
    VAR m = [Latest Demand Month]
    RETURN CALCULATE ( [Fulfilment %], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
Fulfilment % PM =
    VAR m = EDATE ( [Latest Demand Month], -1 )
    RETURN CALCULATE ( [Fulfilment %], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m )
Unfulfilled Packs LM =
    VAR m = [Latest Demand Month]
    RETURN CALCULATE ( [Unfulfilled Packs], REMOVEFILTERS ( 'Date' ), 'Date'[MonthStartDate] = m ) + 0
```

**KPI card labels.** Each label pairs a ▲/▼ symbol with text, so colour is never the only signal.
```DAX
KPI Month Label = FORMAT ( [Latest Month], "mmm yyyy" )
KPI Demand Month Label = FORMAT ( [Latest Demand Month], "mmm yyyy" )

Revenue Change Text =
    VAR c = [Revenue Change %]
    RETURN IF ( ISBLANK ( [Net Revenue PM] ), "No previous month",
        IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0%" ) & " vs "
            & FORMAT ( EDATE ( [Latest Month], -1 ), "mmm yyyy" ) )
Margin Change Text =
    VAR c = ( [Gross Margin % LM] - [Gross Margin % PM] ) * 100
    RETURN IF ( ISBLANK ( [Gross Margin % PM] ), "No previous month",
        IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0" ) & " pts vs previous month" )
Accuracy Change Text =
    VAR c = ( [Forecast Accuracy % LM] - [Forecast Accuracy % PM] ) * 100
    RETURN IF ( ISBLANK ( [Forecast Accuracy % LM] ) || ISBLANK ( [Forecast Accuracy % PM] ), "No previous month",
        IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0" ) & " pts · target 90%" )
Fulfilment Change Text =
    VAR c = ( [Fulfilment % LM] - [Fulfilment % PM] ) * 100
    RETURN IF ( ISBLANK ( [Fulfilment % LM] ) || ISBLANK ( [Fulfilment % PM] ), "No previous month",
        IF ( c < 0, "▼ ", "▲ " ) & FORMAT ( ABS ( c ), "0.0" ) & " pts · target 95%" )

-- Red = worse than the threshold (wins over everything); green = improved on last month; grey = flat or small fall.
-- The ▲/▼ text always shows direction, so colour is never the only signal.
Revenue Color =
    SWITCH ( TRUE (),
        ISBLANK ( [Net Revenue PM] ), "#5B7083",
        [Revenue Change %] < -0.05, "#B42318",
        [Revenue Change %] > 0, "#067647",
        "#5B7083" )
Margin Color =
    SWITCH ( TRUE (),
        ISBLANK ( [Gross Margin % PM] ), "#5B7083",
        [Gross Margin % LM] < [Gross Margin % PM], "#B42318",
        "#067647" )
Accuracy Color =
    SWITCH ( TRUE (),
        ISBLANK ( [Forecast Accuracy % LM] ), "#5B7083",
        [Forecast Accuracy % LM] < 0.90, "#B42318",
        [Forecast Accuracy % LM] > [Forecast Accuracy % PM], "#067647",
        "#5B7083" )
Fulfilment Color =
    SWITCH ( TRUE (),
        ISBLANK ( [Fulfilment % LM] ), "#5B7083",
        [Fulfilment % LM] < 0.95, "#B42318",
        [Fulfilment % LM] > [Fulfilment % PM], "#067647",
        "#5B7083" )
```

**Freshness** (header)
```DAX
Freshness Text =
    "Data through " & FORMAT ( CALCULATE ( MAXX ( Sales, RELATED ( 'Date'[FullDate] ) ), REMOVEFILTERS () ), "d mmm yyyy" )
    & "  ·  Gold loaded " & FORMAT ( CALCULATE ( MAX ( Sales[LoadedAtUTC] ), REMOVEFILTERS () ), "d mmm yyyy hh:nn" ) & " UTC"
```

**Finding titles** (chart titles that state the result and update after every refresh)
```DAX
Title Forecast =
    "Hospitals consumed " & FORMAT ( DIVIDE ( [Consumed Packs], [Forecast Packs] ), "0%" )
    & " of forecast; " & FORMAT ( [Unfulfilled Packs], "#,0" ) & " packs went unfulfilled"
Title Channel =
    VAR topRev = MAXX ( TOPN ( 1, VALUES ( Channel[ChannelGroup] ), [Net Revenue] ), Channel[ChannelGroup] )
    VAR topMargin = MAXX ( TOPN ( 1, VALUES ( Channel[ChannelGroup] ), [Gross Margin %] ), Channel[ChannelGroup] )
    RETURN topRev & " earns the most revenue; " & topMargin & " has the best margin"
Title Movers =
    VAR t = ADDCOLUMNS ( FILTER ( VALUES ( Medicine[GenericName] ),
                                  Medicine[GenericName] <> "Unknown" && [Packs Last 3M] > 0 ),
                         "@v", [Packs per Day (3M)] )
    VAR fast = MAXX ( TOPN ( 1, t, [@v], DESC ), Medicine[GenericName] )
    VAR slow = MAXX ( TOPN ( 1, t, [@v], ASC ), Medicine[GenericName] )
    RETURN "Fastest: " & fast & "  ·  Slowest: " & slow & "  (packs per day, last 3 months)"
```

**Movers** (velocity = packs per day over the latest 3 months, the same as query Q3)
```DAX
Packs Last 3M =
    VAR m = [Latest Month]
    RETURN CALCULATE ( [Packs Sold], REMOVEFILTERS ( 'Date' ),
                       'Date'[MonthStartDate] >= EDATE ( m, -2 ), 'Date'[MonthStartDate] <= m ) + 0
Packs per Day (3M) =
    VAR m = [Latest Month]
    VAR days = DATEDIFF ( EDATE ( m, -2 ), EOMONTH ( m, 0 ), DAY ) + 1
    RETURN DIVIDE ( [Packs Last 3M], days )
Mover Color = IF ( SELECTEDVALUE ( Medicine[ColdChainFlag] ), "#2E6FB7", "#9AA8B6" )
```

**Issues** (thresholds: revenue down more than 5% month on month; fulfilment below 95%)
```DAX
Is Revenue Issue = IF ( NOT ISBLANK ( [Net Revenue PM] ) && [Revenue Change %] < -0.05, 1, 0 )
Is Fulfilment Issue = IF ( NOT ISBLANK ( [Fulfilment % LM] ) && [Fulfilment % LM] < 0.95, 1, 0 )
Issue Count =
    SUMX ( VALUES ( Medicine[GenericName] ), [Is Revenue Issue] )
    + SUMX ( VALUES ( Hospital[HospitalName] ), [Is Fulfilment Issue] )
Issues Button Text = "⚠ Show issues (" & [Issue Count] & ")"
Empty State Text =
    IF ( [Issue Count] = 0,
        "No issues this month: every medicine is within 5% of last month and every hospital is at or above 95% fulfilment.", "" )
Bar Color = IF ( [Is Revenue Issue] = 1, "#B42318", "#5B7083" )
```

**Medicine detail: demand from all four sources** (the unified view; never add the hospital line to the others)
```DAX
Retail Packs = CALCULATE ( [Packs Sold], Channel[ChannelGroup] = "Retail" )
Hospital Pharmacy Packs = CALCULATE ( [Packs Sold], Channel[ChannelGroup] = "Hospital" )
E-commerce Packs = CALCULATE ( [Packs Sold], Channel[ChannelGroup] = "E-commerce" )
Hospital Consumption Packs = [Consumed Packs]
```

**Formats:** money measures `$#,0.0,,"M"` on cards and `$#,0` in tables; every `%` measure as Percentage with 1 decimal.

## 6. Main page: "SDI Overview"

Canvas 16:9 (1280 × 720). Import the theme: **View → Themes → Browse for themes →** `D:\pharma-bi\sdi_theme.json`.

```
┌───────────────────────────────────────────────────────────────────────────┐
│ Sales & Demand Intelligence: is demand being met?      [Freshness Text]   │
│ For the demand planning lead: monthly view of all sales and hospital demand│
├────────────────┬────────────────┬────────────────┬────────────────────────┤
│ Net revenue    │ Gross margin % │ Forecast acc.  │ Fulfilment             │
│ $X.XM          │ XX.X%          │ XX.X%          │ XX.X%                  │
│ ▲ x% vs Apr    │ ▼ x pts        │ ▲ x pts · 90%  │ ▼ x pts · target 95%   │
├────────────────┴────────────────┴───┬────────────┴────────────────────────┤
│ [Title Forecast]                     │ [Title Channel]                     │
│ Line: forecast vs consumed packs     │ Columns: net revenue by channel,    │
│ (drill Year › Quarter › Month)       │ high→low + margin % line (2nd axis) │
├──────────────────────────────────────┴─────────────────────────────────────┤
│ [Title Movers]                                                             │
│ Bar: fastest 10 medicines (❄ = cold-chain) │ Bar: slowest 10 medicines     │
├────────────────────────────────────────────────────────────────────────────┤
│ Month range │ Region │ Channel*   [⚠ Show issues (n)] [🔍 Why?] [📄 Show data] [↺ Reset] │
└────────────────────────────────────────────────────────────────────────────┘
  * Channel filters sales visuals only (hospital demand has no channel) - say so in the slicer subtitle.
```

| # | Visual | Fields | Settings |
|---|---|---|---|
| 1 | Text box (title, purpose line, freshness line) | `Freshness Text` added with **+ Value** as line 3 | Title 32 pt bold; purpose 14 pt grey; freshness 12 pt grey. Box height about 110. The text box wraps text; a card does not. |
| 2 | (no separate card: freshness is line 3 of the text box) | — | — |
| 3–6 | **Card** (newer card with reference labels), one per KPI | **Data** well: `Net Revenue LM` / `Gross Margin % LM` / `Forecast Accuracy % LM` / `Fulfilment % LM`. **Reference labels** well: the matching `… Change Text`. | **Labels:** double-click the field in the Data well and rename it for the visual: `Net revenue`, `Gross margin`, `Forecast accuracy`, `Fulfilment`. **Colour:** Format visual → Visual → Reference labels → Values → Color → **fx** → Format style **Field value** → the matching `… Color` measure. Do the same under Callout values → Values → Color, so the big number is coloured too. **Formats:** set `… % LM` measures to Percentage (1 decimal) and `Net Revenue LM` to Currency ($) under Measure tools → Format. **Alignment:** select all four → Format → Align top + Distribute horizontally. |
| 7 | Line chart | X: **Calendar** hierarchy; Y: `Forecast Packs`, `Consumed Packs`; tooltip: `Unfulfilled Packs`, `Fulfilment %` | Title fx = `Title Forecast`. After adding the hierarchy, click **Expand all down one level** (double down-arrow) twice so the axis shows months. Forecast line dashed grey, consumed solid blue. X axis type Categorical, sorted by `YearMonth` ascending. |
| 8 | **Line and clustered column** chart | X: `Channel[ChannelGroup]` › `Medicine[TherapeuticClass]` › `Medicine[GenericName]`; Column y-axis: `Net Revenue`; Line y-axis: `Gross Margin %`; tooltip: `Revenue Change %` | Title fx = `Title Channel`. Sort by Net Revenue **descending**. Data labels on for both. Line: markers on, line width 0 (dots only), secondary axis titled "Gross margin %" starting at 0. Column colour fx = `Bar Color`. Both axes start at 0. |
| 9 | Bar chart "Fastest 10" | Y: `Medicine[Medicine Label]`; X: `Packs per Day (3M)`; tooltip: `TherapeuticClass`, `Packs Last 3M` | Filters: `Medicine Label` Top N = 10 by `Packs per Day (3M)`; `GenericName` is not `Unknown`. Sort descending. Colour fx = `Mover Color`. |
| 10 | Bar chart "Slowest 10" | as 9 | Top N → **Bottom** 10; extra filter `Packs Last 3M` > 0 (medicines with no sales are listed on *Needs attention*). Sort ascending (slowest at the top). |
| 11 | Card **above** 9–10 | `Title Movers` | Acts as the shared title for both mover charts |
| 12 | Slicer: Month range | `Date[MonthStartDate]` | Style **Between**; default = all months |
| 13 | Slicer: Region | `Region[Region]` | Dropdown, multi-select |
| 14 | Slicer: Channel | `Channel[ChannelGroup]` | Dropdown; subtitle "Sales visuals only" |
| 15 | Button ⚠ | Text fx = `Issues Button Text` | Action: Page navigation → *Needs attention* |
| 16 | Button 🔍 Why? | — | Action: Page navigation → *Why did it change?* |
| 17 | Button 📄 Show data | — | Action: **Drill through** → *Underlying data*. Tooltip: "Select a bar or point first". |
| 18 | Button ↺ Reset | — | Action: Bookmark → *Default view* (§8) |

**Edit interactions** (Format → Edit interactions): the line chart (7) must not filter the channel bars (8), and vice versa. Different facts would only blank each other out.

## 7. Hidden detail pages

Right-click each page tab → **Hide page**. On every page, add a **Back** button (Insert → Buttons → Back). Use **View → Sync slicers** to sync Month range, Region and Channel to *Needs attention* and *Why did it change?*.

**A. Needs attention** (the "show issues" view: monitor → act)
- **Table "Medicines with falling sales":** `GenericName`, `TherapeuticClass`, `Net Revenue PM`, `Net Revenue LM`, `Revenue Change %`.
  - Visual filter: `Is Revenue Issue` = 1.
  - Sort by `Revenue Change %` ascending, so the biggest drop comes first.
  - Conditional formatting icons on `Revenue Change %`.
- **Table "Hospitals below 95% fulfilment":** `HospitalName`, `Region`, `Fulfilment % LM`, `Unfulfilled Packs LM`, `Forecast Accuracy % LM`.
  - Visual filter: `Is Fulfilment Issue` = 1.
  - Sort by `Fulfilment % LM` ascending.
- **Empty state:** a Card with `Empty State Text`, category label off. It shows the message only when nothing needs action.
- **Drill-through:**
  - Medicine rows: right-click → Drill through → *Why did it change?* or *Underlying data*.
  - Hospital rows: right-click → Drill through → *Underlying data* (§7D has `Hospital[HospitalName]` as a drill-through field).

**B. Why did it change?** (diagnose)
- **Decomposition tree 1:** Analyze `Revenue Change USD`.
  - Explain by: `Channel[ChannelGroup]`, `Pharmacy[Region]`, `Medicine[TherapeuticClass]`, `Medicine[GenericName]`, `Pharmacy[PharmacyType]`, `Channel[CustomerSegment]`, `Channel[PayerType]`.
  - Title: "Where did revenue change between the last two months?"
  - Tip text: "Click + and choose **Low value** to let Power BI find the biggest drop."
  - If **Low value** gives odd bars, the builder can expand a branch by hand: click + and pick a field.
- **Decomposition tree 2:** Analyze `Unfulfilled Packs`.
  - Explain by: `Hospital[Region]`, `Hospital[HospitalName]`, `Medicine[DiseaseCategory]`, `Medicine[GenericName]`.
- Drill-through fields: `Medicine[GenericName]`, `Channel[ChannelGroup]`, `Region[Region]`. Keep all filters on.

**C. Medicine detail** (drill-through on `Medicine[GenericName]`)
- **Line chart, "Demand from all sources":** X = `Date[YearMonth]`; Y = `Retail Packs`, `Hospital Pharmacy Packs`, `E-commerce Packs`, `Hospital Consumption Packs` (dashed). Subtitle: "Hospital consumption overlaps hospital-pharmacy sales; do not add them." This is Problem 1 answered for one medicine.
- **Table, "Price history (SCD2)":** `EffectiveFromDate`, `EffectiveToDate`, `RetailPriceUSD`, `WholesalePriceUSD`, `ProductStatus`, `IsCurrent`. It shows the new versions each refresh creates.
- **Cards:** `Packs per Day (3M)`, `Gross Margin %`.

**D. Underlying data** (act; drill-through on `Medicine[GenericName]`, `Channel[ChannelGroup]`, `Region[Region]`, `Date[YearMonth]`, `Hospital[HospitalName]`)
- **Table, sales rows:** `SalesTransactionID`, `Date[FullDate]`, `Pharmacy[PharmacyName]`, `Medicine[GenericName]`, `Channel[ChannelGroup]`, `QuantitySoldPacks`, `NetSalesAmountUSD`, `GrossMarginUSD`, `ReturnedQuantityPacks`. Sort by date, newest first.
- **Table, hospital demand rows:** `HospitalDemandRecordID`, `Date[YearMonth]`, `Hospital[HospitalName]`, `Medicine[GenericName]`, `ForecastDemandPacks`, `ConsumedQuantityPacks`, `RequestedQuantityPacks`, `ReceivedQuantityPacks`, `UnfulfilledDemandPacks`.

## 8. Reset bookmark

1. Clear all slicers on the main page.
2. **View → Bookmarks → Add**, and name it *Default view*.
3. In the bookmark's **…** menu, keep **Data** ticked.
4. Point the ↺ Reset button at this bookmark.

## 9. Refresh demo (do it twice)

1. In Airflow, trigger `generate_batch` with the next `period` (for example `2026-06`).
2. Wait for `phase1_ods_bronze_silver` and then `phase1_gold_sdi` to go green. Its last task, `publish_for_powerbi`, copies the file to `D:\pharma-bi`; check its log says "Copied".
3. Only if that task logged "skipped": run the manual copy from §3.
4. In Power BI, click **Home → Refresh**.
5. Show what changed:
   - the freshness line and the KPI month move forward;
   - the line chart gains a month;
   - the finding titles and the issue count change;
   - *Medicine detail* → price history shows the new SCD2 versions.

Take a screenshot before and after each refresh for `bi/screenshots/`.

Save the report as `D:\pharma-bi\sdi_dashboard.pbix`. To commit it, copy it into the repo from Ubuntu with `cp /mnt/d/pharma-bi/sdi_dashboard.pbix bi/powerbi/`, then commit it with the screenshots.

## 10. Check against the lecture rubric (slide 67)

| Rubric item | Where it is met |
|---|---|
| Purpose | Brief (§1) and the purpose line on the page |
| Measures | Metric contracts (§2); targets stated as assumptions |
| Visuals | Lines for trends, sorted bars for rankings, bars from zero, no pie charts or maps |
| Hierarchy | KPIs on top, the three spec questions below, filters and actions at the bottom |
| Interaction | 3 labelled slicers, labelled buttons, Back on every detail page, Reset bookmark |
| Access and trust | ▲/▼ and ❄ symbols as well as colour; freshness line; "Unknown" kept visible; caveats in §11 |
| Action | Monitor (KPIs) → *Needs attention* → *Why did it change?* → *Underlying data* |

**Usability test (5 minutes with a teammate).** Ask them to do these four tasks without help, and note where they hesitate:
1. Is fulfilment on target this month?
2. Which channel has the best margin?
3. Find the medicine whose sales fell most and open its sales rows.
4. Return to the default view.

## 11. Dashboard story (for the report)

**What it shows.** One page answers the three SDI questions on the Gold star schema.
- **Hospital forecast vs consumption.** Hospitals consume about what they forecast (consumption about 101% of forecast), but forecast accuracy at hospital × medicine level is about 94%, and fulfilment is about 93%, below the assumed 95% target. That gap is where unmet demand comes from.
- **Channel revenue and margin.** Retail, Hospital and E-commerce channels, sorted by revenue, with each channel's margin % as a dot on a second axis.
- **Fast and slow movers.** The fastest and slowest medicines by packs per day over the last three months.

**How to read it.** Red, with ▼, means a problem.
1. The ⚠ button lists the medicines and hospitals that need action.
2. *Why did it change?* splits a drop by channel, region, class and medicine.
3. *Underlying data* shows the transactions behind it.

**Refresh.** Each generator run adds a month. After the refresh, the KPI month, trend lines, finding titles and SCD2 price history all change.

**Assumptions and caveats**
- **Targets** (90% accuracy, 95% fulfilment, a 5% revenue drop) are ours; the data has none.
- **Cold-chain.** Only 3 of the 63 medicines are cold-chain, so "top 10 cold-chain movers" can't be built as written in the spec. Movers are ranked across all medicines, with cold-chain medicines marked ❄.
- **Unfulfilled demand is sparse** (83 non-zero rows in the source), so that measure is usually small.
- **Sales spike.** Source sales jump on 2025-01-01 and 2024-01-01; monthly charts smooth this, daily views would not.
- **Unknown dates.** Sales with an unknown date (date key −1) appear in totals but not in month charts. The validation checks keep these rare.
- **No double counting.** Hospital consumption (source 06) and hospital-pharmacy sales (source 05) describe overlapping demand and are never added together.
