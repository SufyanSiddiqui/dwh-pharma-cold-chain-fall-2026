# Pharma Cold Chain DWH + BI Pipeline

An automated data engineering pipeline that builds a data warehouse and BI dashboards for a pharmaceutical cold supply chain: three data marts, one fact constellation, Grafana dashboards for the pipeline and Power BI dashboards for the business.

- **Orchestration:** Apache Airflow 3 (Docker)
- **Source / ODS:** PostgreSQL (ingested files land here)
- **Medallion layers:** Bronze, Silver and Gold, one DuckDB file each
- **Dashboards:** Grafana (data engineering metrics) and Power BI Desktop (one dashboard per mart, reading Parquet exports of Gold)

**Group:** Muhammad Sufyan Siddiqui (36389) · Muhammad Mudassir (36374)

## Deliverables

| Phase | Report | Design workbook | Dashboard | Demo video |
|---|---|---|---|---|
| 1 Sales & Demand Intelligence (SDI) | [Phase.1.Report.pdf](docs/reports/Phase.1.Report.pdf), [Phase.1.BI.Report.pdf](docs/reports/Phase.1.BI.Report.pdf) | [SDI.Excel.xlsx](SDI.Excel.xlsx), [SDI.Excel.BI.xlsx](SDI.Excel.BI.xlsx) | [SDI_Final.pbix](bi/powerbi/pbip/SDI_Final.pbix) | [Phase 1A](https://drive.google.com/file/d/1cIvHm5eInF3dg93vvCPZ4bV8Q53eEAYK/view?usp=drive_link) · [Phase 1B](https://drive.google.com/file/d/1drRmZCwLTrksSR70z4vNc3qwUcXGQROl/view?usp=drive_link) |
| 2 Inventory, Expiry & Replenishment (IER) | [Phase.2.Report.pdf](docs/reports/Phase.2.Report.pdf) | [IER.Excel.xlsx](IER.Excel.xlsx), [IER.Excel.BI_P2.xlsx](IER.Excel.BI_P2.xlsx) | [IER.pbix](bi/powerbi/ier_pbip/IER.pbix) / [IER.pbip](bi/powerbi/ier_pbip/IER.pbip) | [Phase 2](https://drive.google.com/file/d/1c9ZcTlz49p0PQUPRk-lifRJ3d-cha49a/view?usp=drive_link) |
| 3 Traceability & Cold-Chain Integrity (TCI) | [Phase.3.Report.pdf](docs/reports/Phase.3.Report.pdf) | [TCI.Excel.xlsx](TCI.Excel.xlsx) | [TCI.pbix](bi/powerbi/tci_pbip/TCI.pbix) / [TCI.pbip](bi/powerbi/tci_pbip/TCI.pbip) | [Phase 3](https://drive.google.com/file/d/1Ro8NvLc0iXj1I5ys83GWrNGM6wDQP5iq/view?usp=drive_link) |
| 4 Bonus: Inventory Intelligence Constellation (IIC) | [Phase.4.Report.pdf](docs/reports/Phase.4.Report.pdf) | [IIC.Excel.xlsx](IIC.Excel.xlsx) | [IIC.pbix](bi/powerbi/iic_pbip/IIC.pbix) / [IIC.pbip](bi/powerbi/iic_pbip/IIC.pbip) | [Phase 4](https://drive.google.com/file/d/1TevkCGD9hKVAPT3B96bvBbad0-gaGhu0/view?usp=drive_link) |

**What each phase answers**
- **Phase 1, SDI:** is demand being met? Sales, margin by channel, hospital forecast vs consumption, fast and slow medicines.
- **Phase 2, IER:** where will we run short of stock or let it expire, and is replenishment keeping up?
- **Phase 3, TCI:** where is the cold chain breaking, which lots did it touch, and which carriers miss?
- **Phase 4, IIC (bonus):** what should we do today with each medicine in each warehouse: order, transfer, hold, write off or leave it? It combines all three marts in one fact constellation.

All demo recordings are also in one [Google Drive folder](https://drive.google.com/drive/folders/1jFb2SVAv4FxtpSqZ7ecs8f1KfpE4XqSZ). Each report's Markdown source sits next to its PDF in [docs/reports/](docs/reports/). Diagrams (architecture, star schemas, constellation, hand-drawn versions) are in [docs/diagrams/](docs/diagrams/).

More detail: [DWH Project.md](DWH%20Project.md) (requirements, source data, design decisions) · [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md) (code and data-flow map).

![Architecture](docs/diagrams/architecture.svg)

## How the pipeline works

```
generate_batch (one month) ──► .xlsx files ──► file watcher + ingestion API ──► Postgres ODS
                                                                                   │ every 5 min
                               phase1_ods_bronze_silver: ODS ──► bronze.duckdb ──► silver.duckdb
                                                                                   │ Airflow Assets
 phase1_gold_sdi ──► phase2_gold_ier ──► phase3_gold_tci ──► phase4_master (IIC constellation)
        │                  │                   │                    │
        └──────────────────┴─── gold.duckdb ───┴────────────────────┘
                                    │
             Parquet export per mart (warehouse/parquet/<mart>/) ──► Power BI
 every DAG ──► Postgres observability ──► Grafana DE 1 / DE 2 / DE 3
```

- **Incremental and idempotent:** each layer processes only new batches; re-running a batch or a month changes nothing.
- **Ordered by Airflow Assets:** each Gold DAG starts when the one before it has validated, because later marts reuse earlier dimensions and facts.
- **Safe:** every DuckDB write runs in a 1-slot pool (DuckDB allows one writer), each SQL file runs in one transaction, tasks retry twice, and Gold checks fail the run on any bad row. `phase4_master` also has task timeouts and a 45-minute Deadline Alert.
- **Live refresh:** Power BI reads Parquet files and does not lock them, so a DAG can refresh the data while a dashboard is open. Click **Refresh** to see the new month.

---

## Quick look: open the dashboards without running the pipeline

The Parquet files from our last run (data up to **30 Jun 2026**) are committed in `warehouse/parquet/`, so the dashboards open on any Windows PC with **Power BI Desktop** (free, from the Microsoft Store). Docker is not needed.

1. Get the repo: on GitHub, **Code → Download ZIP**, and extract it, for example to `C:\pharma-dwh\`. A `git clone` works too.
2. Open a dashboard file:

   | Dashboard | File | Parameter | Folder to set |
   |---|---|---|---|
   | SDI | `bi\powerbi\pbip\SDI_Final.pbix` | `SDIFolder` | `C:\pharma-dwh\warehouse\parquet\sdi\` |
   | IER | `bi\powerbi\ier_pbip\IER.pbix` (or `IER.pbip`) | `IERFolder` | `C:\pharma-dwh\warehouse\parquet\ier\` |
   | TCI | `bi\powerbi\tci_pbip\TCI.pbix` (or `TCI.pbip`) | `TCIFolder` | `C:\pharma-dwh\warehouse\parquet\tci\` |
   | IIC | `bi\powerbi\iic_pbip\IIC.pbix` (or `IIC.pbip`) | `IICFolder` | `C:\pharma-dwh\warehouse\parquet\iic\` |

3. The files point at `D:\pharma-bi\<mart>\` by default. Go to **Home → Transform data → Edit parameters**, set the folder from the table (**keep the trailing `\`**), click **OK**, then **Apply changes** or **Refresh**.
4. ✅ The "as of" card in the top right shows **30 Jun 2026**.

> The IIC map page needs map visuals turned on: **File → Options and settings → Options → Security → Map and filled map visuals**. If Power BI asks how to connect to a file, choose **Anonymous** or the default.

To watch the dashboards refresh with new data, run the full pipeline below.

---

## Run the full pipeline

### How to use this guide

This guide takes a **fresh Windows laptop** to a **running stack**. You can follow it alone, with no prior Docker experience.

- Do the parts **in order**: **A** sets up the machine (once), **B** sets up the project (once), **C** covers daily use, and **D** runs the pipeline.
- Each step ends with a **✅ Check**. Don't move on until the check matches. If it doesn't, go to **[Part F: Troubleshooting](#part-f-troubleshooting)**.
- Each code block shows **where to run it**:
  - `PowerShell (Admin)`: Windows PowerShell opened with *Run as administrator*
  - `Ubuntu`: the Ubuntu (WSL) terminal. **Almost everything runs here.**
- Replace anything in `<angle brackets>` with your own value, without the brackets.
- In the Ubuntu terminal, **paste** with `Ctrl+Shift+V` or a right-click, and **copy** with `Ctrl+Shift+C`. Plain `Ctrl+C` stops the running command.
- First-time setup takes about **60–90 minutes**, mostly downloads.

> **If an AI assistant is following this guide:** run the commands exactly as written and stop at the first ✅ Check that fails. Use Part F before improvising. Do not change pinned versions, and never commit `.env` or anything in `data/source/`.

### What you will have at the end

| Service | What it does | URL |
|---|---|---|
| Airflow | Runs the pipeline (DAGs) | <http://localhost:8080> |
| Batch ingestion | FastAPI endpoint and file watcher for generated `.xlsx` batches | Internal Compose network only |
| Grafana | Data engineering dashboards (ingestion, storage, query metrics) | <http://localhost:3000> |
| PostgreSQL | Source side: `ods` (raw ingested data) + `observability` (pipeline metrics) | `localhost:5432` |
| DuckDB | Medallion layers as files: `warehouse/bronze.duckdb`, `silver.duckdb`, `gold.duckdb` | — |
| Power BI Desktop (on Windows, not in Docker) | The four mart dashboards | — |

Superset is still in `docker-compose.yml` behind an optional profile (`--profile bi`). It was our first Phase 1 BI tool; the final dashboards are in Power BI, so you can skip it.

### Laptop requirements

| | Minimum | Recommended |
|---|---|---|
| Windows | Windows 10 version 22H2, or Windows 11 (Home edition is fine) | Windows 11 |
| RAM | 8 GB | 16 GB |
| Free disk on C: | 20 GB | 30 GB |
| CPU | 4 cores, virtualization enabled | 8 cores |

---

## Part A: One-time machine setup (Windows)

### A1. Check your Windows version, RAM and virtualization

1. Press `Win + R`, type `winver`, and press Enter. You need **Windows 11**, or **Windows 10 version 22H2** or newer.
2. Press `Ctrl + Shift + Esc` to open Task Manager, then go to the **Performance** tab:
   - **Memory**: note the total (8 GB / 16 GB / …).
   - **CPU**: the bottom right must say **Virtualization: Enabled**.

✅ **Check:** Windows version OK and *Virtualization: Enabled*.
If virtualization is **Disabled**, restart the PC and enter the BIOS/UEFI. The key is usually `F2`, `F10`, `Del` or `Esc` during startup, depending on the brand. Enable **Intel VT-x / Intel Virtualization Technology** or **AMD-V / SVM Mode**, then save and restart.

### A2. Install WSL2 and Ubuntu

WSL2 runs a real Linux (Ubuntu) inside Windows. Docker uses it to run the containers.

1. Click Start, type **PowerShell**, right-click **Windows PowerShell**, and choose **Run as administrator**.
2. Run:

   `PowerShell (Admin)`
   ```powershell
   wsl --install -d Ubuntu
   ```
3. **Restart the PC** when it tells you to.
4. After the restart, an **Ubuntu** window opens by itself. If it doesn't, open **Ubuntu** from the Start menu. Wait for the install to finish, then pick a **Linux username** (lowercase, no spaces) and a **password**.
   - The password is invisible while you type. That is normal.
   - Remember it: commands starting with `sudo` will ask for it.
5. Update Ubuntu:

   `Ubuntu`
   ```bash
   sudo apt update && sudo apt upgrade -y
   ```

✅ **Check:** run this in PowerShell (it doesn't need Admin):
```powershell
wsl -l -v
```
You should see `Ubuntu` with **VERSION 2**. If it shows `1`, run `wsl --set-version Ubuntu 2`.

### A3. Limit how much RAM WSL can use

Without a limit, WSL and Docker can take most of your RAM and slow Windows down.

1. Press `Win + R`, type `notepad %UserProfile%\.wslconfig`, and press Enter. Click **Yes** to create the file.
2. Paste the block that matches your RAM from A1, then save and close Notepad:

   For **16 GB RAM or more**:
   ```ini
   [wsl2]
   memory=8GB
   processors=4
   swap=4GB
   ```
   For **8 GB RAM**:
   ```ini
   [wsl2]
   memory=5GB
   processors=4
   swap=4GB
   ```
3. Apply it:

   `PowerShell`
   ```powershell
   wsl --shutdown
   ```
   Then reopen Ubuntu from the Start menu.

✅ **Check:** in Ubuntu, run `free -h`. The **Mem: total** should be close to the value you set.

> Notepad may save the file as `.wslconfig.txt`. If the memory doesn't change, open File Explorer, go to `C:\Users\<you>\`, turn on **View → Show → File name extensions**, and rename the file to exactly `.wslconfig`.

### A4. Install Docker Desktop

1. Download **Docker Desktop for Windows (AMD64)** from <https://www.docker.com/products/docker-desktop/>. If your laptop has a Snapdragon/ARM chip, pick the ARM64 version.
2. Run the installer. When asked, keep **"Use WSL 2 instead of Hyper-V (recommended)"** **ticked**.
3. Restart if asked, then open **Docker Desktop**. Accept the terms. Signing in is **optional**; you can choose *Continue without signing in* or *Skip*. Docker Desktop is free for personal and education use.
4. In Docker Desktop, open ⚙️ **Settings**:
   - **General**: make sure **"Use the WSL 2 based engine"** is ticked.
   - **Resources → WSL integration**: turn **Ubuntu** **ON**.
   - Click **Apply & restart**.
5. Wait until the bottom-left of Docker Desktop shows **Engine running** (green).
6. **Close every Ubuntu window and open a new one.** Windows opened before this point can't see the `docker` command yet.

✅ **Check:**

`Ubuntu`
```bash
docker --version
docker compose version
docker run --rm hello-world
```
The last command prints **"Hello from Docker!"**. You never need `sudo` for `docker` commands.

### A5. Install the tools inside Ubuntu and configure Git

`Ubuntu`
```bash
sudo apt update
sudo apt install -y git curl rsync libarchive-tools iproute2
git config --global user.name "<Your Name>"
git config --global user.email "<you@example.com>"
git config --global core.autocrlf input
git config --global init.defaultBranch main
```

`core.autocrlf input` matters. It stops Windows line endings from getting into the scripts, which would break them inside the Linux containers. `libarchive-tools` provides `bsdtar`, which extracts the dataset's `.rar` file. `rsync` copies the Power BI projects to the Windows drive (Part E).

✅ **Check:** `git --version` and `bsdtar --version` both print a version number.

### A6. (Recommended) Install VS Code with the WSL extension

1. Install VS Code from <https://code.visualstudio.com/>. On Windows, keep "Add to PATH" ticked.
2. Open VS Code, go to **Extensions** (`Ctrl+Shift+X`), and install **"WSL"** (by Microsoft).
3. Later, run `code .` from Ubuntu inside the repo folder to open the project. VS Code then edits the Linux files directly.

> **Don't edit project files with Notepad.** It can add Windows line endings that break scripts.

### A7. Install Power BI Desktop

Install **Power BI Desktop** from the Microsoft Store (free). It runs on Windows, outside Docker.

---

## Part B: One-time project setup

### B1. Clone the repository into your Ubuntu home folder

`Ubuntu`
```bash
cd ~
git clone https://github.com/SufyanSiddiqui/dwh-pharma-cold-chain-fall-2026.git pharma-dwh
cd ~/pharma-dwh
```

> ⚠️ **Always keep the project under `~` (your Ubuntu home), never under `/mnt/c/…`.** Files on the Windows drive make Docker very slow and can break file watching and DuckDB file locks.

✅ **Check:** `pwd` prints `/home/<linux-user>/pharma-dwh`, and `ls` shows `docker-compose.yml`, `README.md` and `scripts`.

### B2. Add the dataset (it is not in Git)

The source files are larger than GitHub allows, so you download them yourself.

1. In Windows, download **`Pharma.Supply.Chain.Dataset.rar`** from the course SharePoint link into your **Downloads** folder. The link and password come from the instructor; they are not in this repo.
2. Find your Windows username as Ubuntu sees it:

   `Ubuntu`
   ```bash
   ls /mnt/c/Users/
   ```
   Pick your folder name from the list (ignore `Public`, `Default`, `All Users`).
3. Confirm where the file actually is. Downloads is sometimes inside OneDrive, and browsers rename repeat downloads to `… (1).rar`:

   `Ubuntu`
   ```bash
   find /mnt/c/Users/<WindowsUser> -maxdepth 4 -name 'Pharma*.rar' 2>/dev/null
   ```
   Use the exact path it prints in the next command.
4. Extract the archive straight into the project:

   `Ubuntu`
   ```bash
   cd ~/pharma-dwh
   mkdir -p data/source
   bsdtar -xf "<path printed by find>" -C data/source --strip-components=1
   ls -lh data/source
   ```

✅ **Check:** `data/source/` contains these 9 files, directly and not inside a subfolder:
```
01_master_data.csv                  05_pharmacy_sales_data.csv (≈209 MB)
02_manufacturing_data.csv           06_hospital_demand_data.csv
03_manufacturer_delivery_data.csv   07_iot_streaming_data.csv
04_warehouse_data.csv               Pharma_Supply_Chain_Source_Data.xlsx (≈203 MB)
Pharma Supply Chain Dataset Guide and Relationship Mapping.docx
```
Step B5 verifies the exact row counts.

### B3. Create your settings file (`.env`)

`Ubuntu`
```bash
cd ~/pharma-dwh
cp .env.example .env
id -u
```

`id -u` prints your Linux user id, usually **1000**. Open `.env` with `code .env` (or `nano .env`) and check:

- `AIRFLOW_UID=` equals the number `id -u` printed.
- `POWERBI_DIR=` is the Windows folder the DAGs copy the Parquet files to, as Ubuntu sees it. We use `D:\pharma-bi`, which is `POWERBI_DIR=/mnt/d/pharma-bi`. With no D: drive, use `/mnt/c/pharma-bi` and change the folder parameters in Power BI to match (Part E).
- Optional: change the passwords. Use **letters and numbers only**, no symbols.

If you used `nano`: save with `Ctrl+O` then Enter, and exit with `Ctrl+X`.

✅ **Check:** `grep -E "AIRFLOW_UID|POWERBI_DIR" .env` shows your id and folder.

### B4. Make the scripts executable

`Ubuntu`
```bash
chmod +x scripts/*.sh infra/postgres/init/*.sh
```

✅ **Check:** `ls -l scripts/doctor.sh` starts with `-rwx`.

### B5. Run the pre-flight check

`Ubuntu`
```bash
bash scripts/doctor.sh pre
```

The script checks WSL, the repo location, Docker, memory, `.env`, line endings, the dataset row counts and free ports. Every problem comes with a hint (↳) telling you what to do.

✅ **Check:** the summary line shows **0 FAIL**.

> The port check asks both Ubuntu and Windows which ports are in use. If Windows can't be asked, you get a WARN instead. In that case, a port clash only shows up in B6; see Part F if that happens.

### B6. Build and start the stack

`Ubuntu`
```bash
docker compose up -d --build
```

The first run downloads and builds images (about 3–5 GB), which takes **10–20 minutes**. Later starts take seconds. Watch the status until everything settles (1–3 minutes):

```bash
docker compose ps -a
```

✅ **Check:**

| Service | Expected STATUS |
|---|---|
| `postgres`, `airflow-apiserver`, `airflow-scheduler`, `airflow-dag-processor`, `airflow-triggerer`, `ingestion-api`, `grafana` | `Up … (healthy)` |
| `ingestion-watcher` | `Up` |
| `airflow-init` | `Exited (0)`. It is a one-off setup job, so **exited is correct**. |

### B7. Run the post-start check

`Ubuntu`
```bash
bash scripts/doctor.sh post
```

This checks container health, the web UIs, the database schemas, Grafana's database connection, the Python packages inside Airflow, that Airflow can see the dataset, and folder permissions.

✅ **Check:** the summary shows **0 FAIL**.

### B8. Open the UIs and log in

Open these in your **Windows** browser. Usernames and passwords are the ones in your `.env`.

| Tool | URL | Login (defaults) | What you should see |
|---|---|---|---|
| Airflow | <http://localhost:8080> | `admin` / `admin123` | 7 DAGs, all paused (Part D) |
| Grafana | <http://localhost:3000> | `admin` / `admin123` | **Dashboards → Pharma DWH**: DE 1, DE 2, DE 3 |

Optional database client: **DBeaver** (<https://dbeaver.io/>) with host `localhost`, port `5432`, database `pharma_dwh`, and the user/password from `.env`. You should see schemas `ods` and `observability`.

🎉 **Setup is complete.**

---

## Part C: Daily use

All commands run in `Ubuntu`, inside `~/pharma-dwh`.

**Start working**
1. Open Docker Desktop and wait for **Engine running**.
2. Run:
```bash
cd ~/pharma-dwh
git pull                  # get the latest code
docker compose up -d
```

**After `git pull`**

| If this changed | Run |
|---|---|
| Only DAGs, Python in `src/`, or SQL in `sql/` | Nothing. Airflow picks it up within about 30 seconds. |
| `infra/airflow/requirements.txt` or a `Dockerfile` | `docker compose up -d --build` |
| `docker-compose.yml` or `.env` | `docker compose up -d` (recreates the changed services) |
| `.env.example` gained new variables | Copy the new lines into your `.env` (or run `bash scripts/upgrade_stack.sh`), then `docker compose up -d` |
| **Image versions changed** | `bash scripts/upgrade_stack.sh`. See [Part H](#part-h-upgrading-an-existing-setup) |
| `infra/postgres/init/*` | Only applies to a fresh database. See "Reset everything" in Part G. |

**Stop working** (keeps all data):
```bash
docker compose stop
```

**Useful commands**
```bash
docker compose ps -a                                   # status of all services
docker compose logs -f airflow-scheduler               # live logs of one service (Ctrl+C to stop watching)
docker compose exec airflow-scheduler bash             # shell inside the Airflow container
docker compose exec postgres psql -U pharma -d pharma_dwh   # SQL prompt (\dn lists schemas, \q quits)
bash scripts/doctor.sh post                            # health check any time
```

`.env`, the dataset, the DuckDB files and logs are git-ignored on purpose. Never force-add them.

---

## Part D: Running the pipeline

### D1. The DAGs

| DAG | Trigger | What it does |
|---|---|---|
| `seed_ods` | Manual, once | Loads the 7 historical CSVs (2023–2025) into the ODS; skips files already loaded |
| `generate_batch` | Manual, with a `period` (e.g. `2026-01`) | Writes one month of new `.xlsx` files (all 7 sources) to `data/landing/batch/`; the watcher loads them into the ODS. It replays the same month of 2025 one year later, with the year added to every ID |
| `phase1_ods_bronze_silver` | Every 5 minutes | ODS → Bronze → Silver for every source; derives stock positions (safety stock, reorder point, days of supply) |
| `phase1_gold_sdi` | Asset, after Silver | SDI star schema, 9 checks, summary tables, timed queries, storage metrics, Parquet export |
| `phase2_gold_ier` | Asset, after SDI | IER star schema, 10 + 12 checks, summary tables, timed queries, Parquet export |
| `phase3_gold_tci` | Asset, after IER | TCI star schema (IoT readings, hourly exposure, lot trace), 8 checks, summary tables, timed queries, Parquet export |
| `phase4_master` | Asset, after TCI | IIC fact constellation (one position per day × warehouse × medicine with an action), 8 checks, timed queries, Parquet export; retries, timeouts and a Deadline Alert |

**Run a DAG:** open Airflow → **DAGs**, **unpause** it with the toggle on the left, then click ▶ (**Trigger**). Click the DAG name → **Grid** to watch the tasks; click a task → **Logs** for its output. Or from the terminal:
```bash
docker compose exec airflow-scheduler airflow dags unpause <dag_id>
docker compose exec airflow-scheduler airflow dags trigger <dag_id>
```

### D2. First load (once)

1. **Unpause all seven DAGs.**
2. **Trigger `seed_ods`.** Its log lists the files it loaded.
3. Within 5 minutes `phase1_ods_bronze_silver` picks up the new batches, and the four Gold DAGs follow one after another. The first run takes the longest.

✅ **Check:** all runs are green, and Grafana DE 1 lists the 7 seed files as `succeeded` (63 medicines, 500,000 sales, 27,216 hospital rows, 561 batches, 999 shipment lines, 112,184 warehouse rows, 293,425 IoT readings). `warehouse/parquet/` and `POWERBI_DIR` each have the folders `sdi`, `ier`, `tci`, `iic`.

### D3. A refresh (one new month)

1. Trigger `generate_batch` with **Trigger DAG w/ config** and `{"period": "2026-01"}`, or:
   ```bash
   docker compose exec airflow-scheduler airflow dags trigger generate_batch -c '{"period": "2026-01"}'
   ```
2. Within a minute, the seven files move from `data/landing/batch/` to `data/archive/` (to `data/rejected/` if invalid: run `docker compose logs ingestion-watcher ingestion-api --tail 50`).
3. Wait for the chain to finish (Silver, then the four Gold DAGs), then click **Refresh** in Power BI. Grafana updates by itself every 30 seconds.

Each month can be generated once, and months go forward in order (`2026-01`, `2026-02`, …). The dashboards always show the latest month.

### D4. Undo a generated month

Pause `phase1_ods_bronze_silver` and the four Gold DAGs first (DuckDB allows one writer), then:

```bash
# newest month only: Gold, Silver and Bronze
docker compose exec airflow-scheduler python -m pharma_dwh.maintenance.purge_month 2026-04
# 2026-03 and every later month, also from the ODS, and delete their .xlsx files
docker compose exec airflow-scheduler python -m pharma_dwh.maintenance.purge_month 2026-03 --and-later --ods
```

- Without `--ods` the month is still in the ODS, so the next Silver run loads it again (useful to rebuild a month).
- With `--ods` it is gone for good, and `generate_batch` can create the month again.
- Only the newest month can be deleted on its own; for an older one add `--and-later`.
- The IIC positions are rebuilt for the last 30 loaded days on the next `phase4_master` run. Unpause the DAGs and trigger `phase1_ods_bronze_silver` afterwards.

### D5. Check the query layer

```bash
docker compose exec -T postgres psql -U pharma -d pharma_dwh -c "SELECT query_name, query_variant, round(avg(duration_ms),2) AS avg_ms, count(*) FROM observability.query_log GROUP BY 1,2 ORDER BY 1,2;"
```

The analytical queries live in `sql/gold/<mart>/queries/` (base star-schema and summary-table versions). Every Gold DAG runs and times them.

### D6. Explore Silver in a notebook (optional)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r notebooks/requirements.txt
```

Open `notebooks/eda_silver.ipynb` in VS Code with `.venv/bin/python` as the kernel. It reads `warehouse/silver.duckdb` read-only; avoid running it while a DAG writes to Silver. If `venv` says `ensurepip` is missing, run `sudo apt install python3-venv` (or the version-specific package it names).

**Where things live inside the containers**

| On your laptop | Inside Airflow |
|---|---|
| `airflow/dags/` | `/opt/airflow/dags` |
| `src/` (Python package `pharma_dwh`) | `/opt/airflow/src` (on `PYTHONPATH`) |
| `sql/` | `/opt/airflow/sql` |
| `data/` | `/opt/airflow/data` |
| `warehouse/` (DuckDB, Parquet) | `/opt/airflow/warehouse` |
| `POWERBI_DIR` from `.env` | `/opt/airflow/powerbi` |

---

## Part E: Dashboards

### Grafana (data engineering)

Three dashboards load automatically into **Dashboards → Pharma DWH**, each reading one table in the Postgres `observability` schema:

| Dashboard | Shows |
|---|---|
| DE 1, Batch Ingestion | Batch success rate, batches, rows loaded, load time per file |
| DE 2, Storage & Staging | Gold rows, MB per layer, date coverage, rows per source domain, growth per refresh |
| DE 3, Analytical Query Layer | Query count, error rate, run time per query, star schema vs summary tables |

To save a dashboard you changed in the UI: **Share → Export → Save to file**, move the `.json` into `bi/grafana/dashboards/`, and commit it.

### Power BI (business dashboards)

Each Gold DAG writes its mart's tables as Parquet files twice: to `warehouse/parquet/<mart>/` in the repo, and to `POWERBI_DIR/<mart>/` on Windows (for us `D:\pharma-bi\<mart>\`). Each dashboard has a folder parameter (`SDIFolder`, `IERFolder`, `TCIFolder`, `IICFolder`) that says where to read. The route is explained in [docs/design/powerbi_parquet_route.md](docs/design/powerbi_parquet_route.md).

| Dashboard | Pages | Files |
|---|---|---|
| SDI | Overview + 4 drill pages | `bi/powerbi/pbip/SDI_Final.pbix` ([notes](bi/powerbi/pbip/README.md)) |
| IER | Overview, Expiry & Stockout Detail | `bi/powerbi/ier_pbip/` ([notes](bi/powerbi/ier_pbip/README.md)) |
| TCI | Overview, Lot Detail | `bi/powerbi/tci_pbip/` ([notes](bi/powerbi/tci_pbip/README.md)) |
| IIC | Overview, Worklist, Warehouse Network (map) | `bi/powerbi/iic_pbip/` ([notes](bi/powerbi/iic_pbip/README.md)) |

**Open a `.pbix`:** open it from the repo or copy it anywhere on Windows, set its folder parameter (Quick look, step 3) and refresh.

**Open a `.pbip` project:** Power BI opens it best from a Windows drive, so copy it from Ubuntu first. Use `rsync --delete`, not `cp -r`: `cp` leaves deleted visuals behind and Power BI draws them under the new ones.

```bash
for p in ier_pbip tci_pbip iic_pbip; do
  rsync -a --delete --exclude '.pbi/' ~/pharma-dwh/bi/powerbi/$p/ /mnt/d/pharma-bi/$p/
done
```

Then open `D:\pharma-bi\<p>\<NAME>.pbip` and click **Refresh**. If Desktop is already open, it asks to load the external changes: click **OK**.

**Copy your Desktop edits back to the repo** (use `-rlt`, not `-a`: files coming from the Windows drive would otherwise all become executable):

```bash
for p in ier_pbip tci_pbip iic_pbip; do
  rsync -rlt --delete --exclude '.pbi/' /mnt/d/pharma-bi/$p/ ~/pharma-dwh/bi/powerbi/$p/
done
git status
```

**Power BI gotchas**
- Keep the trailing `\` on the folder parameters.
- The IIC map needs **Options → Security → Map and filled map visuals** turned on.
- Turn off **Options → Current file → Data load → Auto date/time**. It adds hidden date tables to the project for every date column.
- A visual with nothing to show says so in its title (for example "No stock expires within 90 days on 30 Apr 2026"). That is the data, not an error.

---

## Part F: Troubleshooting

First, run `bash scripts/doctor.sh post` (or `pre`) and follow its hints. Then use the table below.

| Symptom | Cause | Fix |
|---|---|---|
| `docker: command not found` in Ubuntu | Docker Desktop not running, or WSL integration off | Start Docker Desktop; **Settings → Resources → WSL integration → Ubuntu ON** → Apply & restart. Close and reopen Ubuntu. |
| `Cannot connect to the Docker daemon` | Engine not started yet | Wait for **Engine running** in Docker Desktop. |
| `wsl --install` says virtualization is not enabled | BIOS setting | Enable VT-x / AMD-V (step A1). |
| Containers restart in a loop; `Exited (137)` | Out of memory | Raise `memory=` in `.wslconfig` (A3), run `wsl --shutdown`, and close other heavy apps. |
| `generate_batch` writes one file and then hangs | Windows is short of memory (Power BI, a browser and screen sharing next to Docker) | Close Power BI and other heavy apps while generating; the DAG times out after 10 minutes and can be re-run. |
| `Bind for 0.0.0.0:5432 failed: port is already allocated` or `ports are not available` | Another program (often a Postgres installed on Windows) uses the port | Find it with `netstat -ano \| findstr :5432` in PowerShell. Then change `POSTGRES_PORT=5433` (or `AIRFLOW_PORT`, `GRAFANA_PORT`) in `.env` and run `docker compose up -d`. |
| `postgres` never becomes `healthy`; other services wait forever | The very first database start was interrupted, so `pharma_dwh` was never created | `docker compose logs postgres`, then `docker compose down -v && docker compose up -d --build` (⚠️ deletes DB data). |
| Gold task fails with `Could not set lock on file … .duckdb` | Another process has the DuckDB file open (a notebook, DBeaver, or a second DAG outside the pool) | Close it and re-run the task. |
| Dashboard still shows the old month after Refresh | The Gold chain hasn't finished, or `POWERBI_DIR` points elsewhere | Check that `phase4_master` is green and the Parquet files in `POWERBI_DIR/<mart>/` have a new time. The DAG logs a warning if the copy to Windows failed; re-run it. |
| Old charts appear behind the new ones in a `.pbip` | The project was copied with `cp -r` | Copy again with `rsync -a --delete` (Part E). |
| A table visual shows only one column | `"active": true` on table columns in a hand-edited PBIR file | Remove it; it is only for chart drill levels. |
| `bsdtar: could not chdir to 'data/source'` | The folder doesn't exist | `mkdir -p data/source`, then repeat B2 step 4. |
| `bsdtar: Error opening archive` | Wrong path or file name | Run the `find` command from B2 step 3 and use the exact path it prints, inside quotes. |
| Airflow tasks fail with `Invalid token` / `401`, or the UI logs you out | The api-server and scheduler disagree on the JWT secret, usually after `.env` was edited while running | Make sure `AIRFLOW_JWT_SECRET` is set once in `.env`, then `docker compose up -d --force-recreate` |
| `airflow-dag-processor` unhealthy; DAGs never appear | Airflow 3 parses DAGs in this separate service | `docker compose logs airflow-dag-processor`, fix the import error it shows |
| Airflow UI is missing DAGs that exist under `airflow/dags/` | Stale DAG bind mount after switching branches | `docker compose up -d --force-recreate airflow-dag-processor airflow-scheduler airflow-apiserver`, wait a minute, refresh. Check `docker compose exec airflow-scheduler airflow dags list-import-errors`. |
| Airflow shows a red "Broken DAG" banner | Python error in a DAG file | Click the banner to see the traceback, fix the file, save; it reloads automatically. |
| `airflow-init` shows `Exited (1)` | Usually the database wasn't ready, or bad `.env` values | `docker compose logs airflow-init`. Fix `.env` (letters/numbers only), then `docker compose up -d`. |
| `PermissionError` on `/opt/airflow/logs` | `AIRFLOW_UID` doesn't match your user | Set `AIRFLOW_UID=$(id -u)` in `.env`, run `sudo chown -R $(id -u):$(id -g) airflow/logs warehouse data`, then `docker compose down && docker compose up -d`. |
| `exec … no such file or directory` or `$'\r': command not found` | Windows (CRLF) line endings | `git config --global core.autocrlf input`, delete the folder, and clone again (B1). |
| Postgres schemas missing; doctor says "schemas not found" | The init script only runs on an **empty** database volume | `docker compose down -v && docker compose up -d` (⚠️ deletes database data). |
| Grafana data source test fails | `.env` Postgres credentials changed after the first start | Set the old values back, or `docker compose down -v && docker compose up -d` (⚠️ deletes DB data). |
| Very slow builds/runs | Repo under `/mnt/c/…`, or low memory | Re-clone into `~` (B1); raise memory (A3). |

**Logs for every service**
```bash
docker compose logs --tail 100 <service>
# services: postgres | airflow-init | airflow-apiserver | airflow-scheduler | airflow-dag-processor | airflow-triggerer | ingestion-api | ingestion-watcher | grafana
```

---

## Part G: Reset or uninstall

```bash
# Restart all containers (keeps data)
docker compose restart

# Rebuild images from scratch (e.g. after requirements changed and something seems stale)
docker compose build --no-cache && docker compose up -d

# ⚠️ Reset everything: deletes ALL database and Grafana data and the DuckDB files (code, dataset and committed Parquet files are kept)
docker compose down -v
rm -rf warehouse/*.duckdb warehouse/*.duckdb.wal warehouse/*.tmp
docker compose up -d --build

# Free disk space used by old images/build cache
docker system prune
```

**Uninstall completely:** run `docker compose down -v`, then uninstall Docker Desktop (Windows **Settings → Apps**). Optionally remove Ubuntu with `wsl --unregister Ubuntu` in PowerShell.

> ⚠️ `wsl --unregister Ubuntu` **deletes everything inside Ubuntu, including the repo**. Push your work first.

---

## Part H: Upgrading an existing setup

Use this when the repo moves to new versions of the stack. It is one command, and it is safe to re-run. It recreates the databases; your code, `data/` (dataset), `warehouse/` and exported dashboards are **not** touched.

`Ubuntu`
```bash
cd ~/pharma-dwh
git pull
bash scripts/upgrade_stack.sh
```

The script checks Docker, backs up `.env` (as `.env.backup.<date>`, git-ignored) and adds any new settings from `.env.example`, lists the containers and volumes it will delete and asks you to type **`yes`**, rebuilds the images, starts the stack, waits until it is healthy, and runs `scripts/doctor.sh post`. Options: `--yes` skips the question.

✅ **Check:** the script ends with **"Upgrade complete."** and the health check shows **0 FAIL**.

---

## Appendix

### Pinned versions

| Component | Version | Defined in |
|---|---|---|
| Apache Airflow | 3.3.2 (Python 3.11, LocalExecutor, FAB login) | `infra/airflow/Dockerfile`, `docker-compose.yml` |
| Airflow Python dependencies | official constraints for 3.3.2 / Python 3.11 (pandas 3.0.5, openpyxl 3.1.5, psycopg2 2.9.13) | `infra/airflow/constraints-3.3.2-python3.11.txt`, `infra/airflow/requirements.txt` |
| PostgreSQL | 18.7 | `docker-compose.yml` |
| DuckDB | 1.5.6 | `infra/airflow/requirements.txt` |
| Grafana | 13.2.6 | `docker-compose.yml` |
| Power BI Desktop | current Microsoft Store version (PBIP / PBIR format) | Windows |

### Repository layout

```
airflow/dags/     DAGs: ingestion, generation, bronze (ODS → Bronze → Silver), gold/<mart>, orchestration (phase4_master)
src/pharma_dwh/   Python package the DAGs call: generator, ingestion (API, watcher, seed), bronze, silver, gold/<mart>, observability, maintenance
sql/              SQL per layer: ods, bronze, silver, gold/<mart>/{ddl,load,queries}, gold/optimization, gold/powerbi, observability
bi/               grafana/ (DE dashboards as code), powerbi/ (the four dashboards), screenshots/ (report and refresh evidence)
warehouse/        DuckDB files (git-ignored) and parquet/<mart>/ (committed Power BI data)
docs/             reports/, diagrams/, design/ (Power BI build notes), reference/
scripts/          doctor.sh, upgrade_stack.sh, design/ (scripts that built the workbooks, diagrams and first dashboard versions)
tests/            unit tests for the generator, ingestion, SQL pipeline and Gold loads
*.xlsx            design workbooks per phase (root), course templates
```

The full map with every file is in [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md).

### macOS / Linux

Skip Part A. Install Git and Docker Desktop (macOS) or Docker Engine (Linux), clone anywhere, then follow Part B. On macOS, extract the dataset with the built-in `tar` instead of `bsdtar`. Power BI Desktop is Windows only; the dashboards need a Windows PC or VM.
