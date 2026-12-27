# Pharma Cold Chain DWH + BI Pipeline

An automated data engineering pipeline that builds a data warehouse and BI dashboards for a pharmaceutical cold supply chain.

- **Orchestration:** Apache Airflow
- **Source / ODS:** PostgreSQL (ingested files and stream events land here)
- **Medallion layers:** Bronze, Silver and Gold, each its own DuckDB file
- **Dashboards:** Grafana (data engineering metrics) and Power BI (BI, reading Parquet exports of Gold)
- **Runtime:** everything runs in Docker

Project requirements, design and decisions: [DWH Project.md](DWH%20Project.md).
Codebase and end-to-end data-flow map: [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md).

**Group members**

| Student ID | Name |
|---|---|
| 36389 | Muhammad Sufyan Siddiqui |
| 36374 | Muhammad Mudassir |

**Phase 1 submission:** report [Phase.1.Report.pdf](docs/reports/Phase.1.Report.pdf) (source: [Phase.1.Report.md](docs/reports/Phase.1.Report.md)) · SDI design workbook [SDI.Excel.xlsx](SDI.Excel.xlsx) · [Phase 1A demo video](https://drive.google.com/file/d/1cIvHm5eInF3dg93vvCPZ4bV8Q53eEAYK/view?usp=drive_link)

**Phase 1 BI submission:** report [Phase.1.BI.Report.pdf](docs/reports/Phase.1.BI.Report.pdf) (source: [Phase.1.BI.Report.md](docs/reports/Phase.1.BI.Report.md)) · BI workbook [SDI.Excel.BI.xlsx](SDI.Excel.BI.xlsx) · Power BI dashboard [SDI_Final.pbix](bi/powerbi/pbip/SDI_Final.pbix) · Phase 1 BI demo video: TODO add link

**Phase 2 submission (Inventory, Expiry & Replenishment):** report [Phase.2.Report.pdf](docs/reports/Phase.2.Report.pdf) (source: [Phase.2.Report.md](docs/reports/Phase.2.Report.md)) · design workbook [IER.Excel.xlsx](IER.Excel.xlsx) · BI workbook [IER.Excel.BI_P2.xlsx](IER.Excel.BI_P2.xlsx) · star schema [phase2_ier_star_schema.png](docs/diagrams/phase2_ier_star_schema.png) · Power BI dashboard [IER.pbip](bi/powerbi/ier_pbip/IER.pbip) · Phase 2 demo video: TODO add link

**Phase 3 submission (Traceability & Cold-Chain Integrity):** report [Phase.3.Report.pdf](docs/reports/Phase.3.Report.pdf) (source: [Phase.3.Report.md](docs/reports/Phase.3.Report.md)) · design workbook [TCI.Excel.xlsx](TCI.Excel.xlsx) · star schema [phase3_tci_star_schema.png](docs/diagrams/phase3_tci_star_schema.png) · Power BI dashboard [TCI.pbip](bi/powerbi/tci_pbip/TCI.pbip) · Phase 3 demo video: TODO add link

**Phase 4 submission (bonus, Inventory Intelligence Constellation):** report [Phase.4.Report.pdf](docs/reports/Phase.4.Report.pdf) (source: [Phase.4.Report.md](docs/reports/Phase.4.Report.md)) · design workbook [IIC.Excel.xlsx](IIC.Excel.xlsx) · fact constellation [phase4_constellation.png](docs/diagrams/phase4_constellation.png) · Power BI dashboard [IIC.pbip](bi/powerbi/iic_pbip/IIC.pbip) · Phase 4 demo video: TODO add link

![Architecture](docs/diagrams/architecture.svg)

*Editable source: [docs/diagrams/architecture.svg](docs/diagrams/architecture.svg) · high-resolution PNG for reports and slides: [docs/diagrams/architecture.png](docs/diagrams/architecture.png)*

## Project walkthrough

For an end-to-end teammate walkthrough, use this order rather than touring every
folder:

1. Start with [SDI.Excel.xlsx](SDI.Excel.xlsx) for the Phase 1 source mapping,
   transformations, star schema, fact grains, and measures.
2. Read [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md) for the implemented data
   path and the code/SQL behind each stage.
3. Trace one batch from the generator through ingestion, ODS, Bronze, Silver,
   Gold, and the analytical queries. Compare the workbook's design with the
   executable SQL and Python; the workbook explains the model, while those
   files show what the pipeline actually runs.
4. Finish with the [Superset BI dashboard](#superset-bi-dashboards) and Grafana
   observability dashboards, and identify which future phases remain
   scaffolding.

---

> **Already set up with the old stack (you see the old Airflow 2 UI)?** Don't redo anything. Run `git pull` and then **[Part H: Upgrading an existing setup](#part-h-upgrading-an-existing-setup)**. It is one command.

## How to use this guide

This guide takes a **fresh Windows laptop** to a **running stack**. You can follow it alone, with no prior Docker experience.

- Do the parts **in order**: **A** sets up the machine (once), **B** sets up the project (once), and **C** covers daily use.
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
| Superset *(optional)* | BI dashboards for the data marts | <http://localhost:8088> |
| PostgreSQL | Source side: `ods` (raw ingested data) + `observability` (pipeline metrics) | `localhost:5432` |
| DuckDB | Medallion layers as files: `warehouse/bronze.duckdb`, `silver.duckdb`, `gold.duckdb` | — |

### Laptop requirements

| | Minimum | Recommended |
|---|---|---|
| Windows | Windows 10 version 22H2, or Windows 11 (Home edition is fine) | Windows 11 |
| RAM | 8 GB (run without Superset) | 16 GB |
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
sudo apt install -y git curl libarchive-tools iproute2
git config --global user.name "<Your Name>"
git config --global user.email "<you@example.com>"
git config --global core.autocrlf input
git config --global init.defaultBranch main
```

`core.autocrlf input` matters. It stops Windows line endings from getting into the scripts, which would break them inside the Linux containers. `libarchive-tools` provides `bsdtar`, which extracts the dataset's `.rar` file.

✅ **Check:** `git --version` and `bsdtar --version` both print a version number.

### A6. Connect Ubuntu to GitHub (SSH key)

The repository stays private until the instructor approves it, so you need to log in to clone it.

`Ubuntu`
```bash
ssh-keygen -t ed25519 -C "<you@example.com>"
```
Press **Enter** three times to accept the default location and use no passphrase. Then show the public key:

```bash
cat ~/.ssh/id_ed25519.pub
```

1. Copy the whole line it prints (`ssh-ed25519 AAAA… you@example.com`) with `Ctrl+Shift+C`.
2. On GitHub, open your profile picture → **Settings** → **SSH and GPG keys** → **New SSH key**. Paste the key, give it a title (for example "Windows laptop WSL"), and click **Add SSH key**.
3. Test it:

```bash
ssh -T git@github.com
```
Type `yes` if it asks about authenticity.

✅ **Check:** it prints **"Hi `<username>`! You've successfully authenticated…"**.

### A7. (Recommended) Install VS Code with the WSL extension

1. Install VS Code from <https://code.visualstudio.com/>. On Windows, keep "Add to PATH" ticked.
2. Open VS Code, go to **Extensions** (`Ctrl+Shift+X`), and install **"WSL"** (by Microsoft).
3. Later, run `code .` from Ubuntu inside the repo folder to open the project. VS Code then edits the Linux files directly.

> **Don't edit project files with Notepad.** It can add Windows line endings that break scripts.

✅ **Check:** after B1, running `code .` in the repo opens VS Code with **"WSL: Ubuntu"** shown in the bottom-left corner.

---

## Part B: One-time project setup

### B1. Clone the repository into your Ubuntu home folder

`Ubuntu`
```bash
cd ~
git clone git@github.com:<github-username>/<repo-name>.git pharma-dwh
cd ~/pharma-dwh
```

> ⚠️ **Always keep the project under `~` (your Ubuntu home), never under `/mnt/c/…`.** Files on the Windows drive make Docker very slow and can break file watching.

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
- Optional: change the passwords. Use **letters and numbers only**, no symbols.
- Optional: put a random value in `SUPERSET_SECRET_KEY`. Generate one with `openssl rand -hex 32`.

If you used `nano`: save with `Ctrl+O` then Enter, and exit with `Ctrl+X`.

✅ **Check:** `grep AIRFLOW_UID .env` shows your id.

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

✅ **Check:** the summary line shows **0 FAIL**. A WARN for memory is OK if you plan to skip Superset.

> The port check asks both Ubuntu and Windows which ports are in use. If Windows can't be asked, you get a WARN instead. In that case, a port clash only shows up in B6; see Part F if that happens.

### B6. Build and start the stack

Choose **one**:

`Ubuntu`
```bash
# Core stack: Postgres, Airflow, batch ingestion, Grafana (enough for most work; use this on 8 GB laptops)
docker compose up -d --build

# OR core + Superset BI (needs ~2 GB more RAM)
docker compose --profile bi up -d --build
```

The first run downloads and builds images (about 3–5 GB), which takes **10–20 minutes**. Later starts take seconds. You'll see download progress, then lines like `Container pharma-dwh-postgres-1  Healthy`.

Watch the status until everything settles. It takes 1–3 minutes after the command finishes:

```bash
docker compose --profile bi ps -a
```

✅ **Check:**

| Service | Expected STATUS |
|---|---|
| `postgres`, `airflow-apiserver`, `airflow-scheduler`, `airflow-dag-processor`, `airflow-triggerer`, `ingestion-api`, `grafana` | `Up … (healthy)` |
| `ingestion-watcher` | `Up` |
| `airflow-init` | `Exited (0)`. It is a one-off setup job, so **exited is correct**. |
| `superset-init` *(only with `--profile bi`)* | `Exited (0)` |
| `superset` *(only with `--profile bi`)* | `Up … (healthy)` |

### B7. Run the post-start check

`Ubuntu`
```bash
bash scripts/doctor.sh post
```

This checks container health, the web UIs, the database schemas, Grafana's database connection, the Python packages inside Airflow, that Airflow can see the dataset, and folder permissions.

✅ **Check:** the summary shows **0 FAIL**.

### B8. Open the UIs and log in

Open these in your **Windows** browser. `localhost` works from Windows automatically. Usernames and passwords are the ones in your `.env`.

| Tool | URL | Login (defaults) | What you should see |
|---|---|---|---|
| Airflow | <http://localhost:8080> | `admin` / `admin123` | The DAG list. It is empty until pipeline DAGs are added; see Part D. |
| Grafana | <http://localhost:3000> | `admin` / `admin123` | Home page. **Connections → Data sources** lists **PharmaDWH-Postgres**. |
| Superset | <http://localhost:8088> | `admin` / `admin123` | Home page (only if you started `--profile bi`) |

Optional database client: install **DBeaver** on Windows (<https://dbeaver.io/>) and connect with host `localhost`, port `5432`, database `pharma_dwh`, and the user/password from `.env`. You should see schemas `ods` and `observability`.

🎉 **Setup is complete.**

---

## Part C: Daily use

All commands run in `Ubuntu`, inside `~/pharma-dwh`.

**Start working**
1. Open Docker Desktop and wait for **Engine running**.
2. Run:
```bash
cd ~/pharma-dwh
git pull                                  # get the latest code
docker compose up -d                      # add --profile bi for Superset
```

**After `git pull`**

| If this changed | Run |
|---|---|
| Only DAGs, Python in `src/`, or SQL in `sql/` | Nothing. Airflow picks it up within about 30 seconds. |
| `infra/airflow/requirements.txt` or a `Dockerfile` | `docker compose up -d --build` |
| `docker-compose.yml` or `.env` | `docker compose up -d` (recreates the changed services) |
| `.env.example` gained new variables | Copy the new lines into your `.env` (or run `bash scripts/upgrade_stack.sh`), then `docker compose up -d` |
| **Image versions changed** (Airflow / Postgres / Grafana / Superset upgrade) | `bash scripts/upgrade_stack.sh`. See [Part H](#part-h-upgrading-an-existing-setup) |
| `infra/postgres/init/*` | Only applies to a fresh database. See "Reset everything" in Part G. |

**Stop working** (keeps all data):
```bash
docker compose --profile bi stop
```

**Useful commands**
```bash
docker compose --profile bi ps -a                     # status of all services
docker compose logs -f airflow-scheduler              # live logs of one service (Ctrl+C to stop watching)
docker compose exec airflow-scheduler bash            # shell inside the Airflow container
docker compose exec postgres psql -U pharma -d pharma_dwh   # SQL prompt (\dn lists schemas, \q quits)
bash scripts/doctor.sh post                           # health check any time
```

**Push your work back to GitHub** (for example after exporting dashboards, see Part E):
```bash
git status
git add <files>
git commit -m "<short description>"
git push
```
`.env`, the dataset, the DuckDB file and logs are git-ignored on purpose. Never force-add them.

---

## Part D: Running the pipeline

> **Status:** the Phase 1 SDI batch, warehouse, query, and BI path is implemented. Inventory, traceability/IoT, and constellation work remains future scope.
>
> | Phase | DAGs | Status |
> |---|---|---|
> | Phase 1: Sales & Demand mart | Generator and ingestion, Bronze/Silver, Gold star schema, query layer, Grafana observability, and the published Superset dashboard | Implemented; confirm the required two-refresh demo evidence before submission |
> | Phase 2: Inventory mart | `phase1_ods_bronze_silver` also loads 02/03/04 into Silver; `phase2_gold_ier` builds the Gold star schema | ODS → Bronze → Silver → Gold, generator and Power BI tables implemented; dashboard pending |
> | Phase 3: Traceability / IoT mart | — | not started |
> | Phase 4: Fact constellation | — | not started |

**How to run any DAG**

1. Open Airflow at <http://localhost:8080> → **DAGs**.
2. New DAGs start **paused**. Click the toggle on the left of the DAG to **unpause** it.
3. Click ▶ (**Trigger DAG**) on the right.
4. Click the DAG name → **Grid** to watch the tasks turn green. Click a task square → **Logs** to see its output.

Or from the terminal:
```bash
docker compose exec airflow-scheduler airflow dags list
docker compose exec airflow-scheduler airflow dags unpause <dag_id>
docker compose exec airflow-scheduler airflow dags trigger <dag_id>
```

The Phase 1 Bronze/Silver DAG is `phase1_ods_bronze_silver`. It runs every
5 minutes after you unpause it; it only processes successfully ingested batches
that have not already been extracted/transformed. You can also trigger it manually
with the command above.

**Phase 1: load the historical seed into the ODS**

After adding the CSVs in Part B2, trigger the **`seed_ods`** DAG in Airflow (or run the same
load from the repository root):

```bash
docker compose exec -T airflow-scheduler python -m pharma_dwh.ingestion.seed
```

The DAG's log says which files it loaded and which were already there.
`phase1_ods_bronze_silver` picks up the new batches within 5 minutes.

This creates the ODS tables and loads `01_master_data.csv`,
`05_pharmacy_sales_data.csv`, and `06_hospital_demand_data.csv` (Phase 1) plus
`02_manufacturing_data.csv`, `03_manufacturer_delivery_data.csv` and
`04_warehouse_data.csv` (Phase 2). If Phase 1 is already loaded, run it again
to add only the three Phase 2 files. Source values
are retained as text for later Silver-layer typing. Each load records row counts,
duration, status, filename, and file hash in `observability.batch_load_log`.
Running it again skips files whose content was already loaded successfully;
changed files are appended as new batches.

**Phase 1: ODS → Bronze → Silver**

The same DAG also processes the Phase 2 tables (manufacturing batches, shipment
lines, warehouse snapshots). After the seed and one DAG run, Silver should have
561 `manufacturing_batch`, 999 `shipment_line`, 112,184 `warehouse_inventory`
and 97,551 `inventory_position` rows, with nothing quarantined and 19
`BATCH_QUANTITY_VARIANCE` warnings. `inventory_position` holds the derived
safety stock, reorder point, max stock, days of supply and stock status per
warehouse x medicine x day.

The DAG runs SQL from `sql/bronze/` and `sql/silver/`; its Python tasks only
coordinate the databases and execute those scripts. Bronze copies successful
ODS ingestion batches into `warehouse/bronze.duckdb` once, recording batch
watermarks in DuckDB and an extraction status in Postgres
`observability.ods_extract_log`. Silver uses SQL `TRY_CAST` checks to type and
normalize the rows into entity and fact-like tables in `warehouse/silver.duckdb`.
Invalid rows are stored in `silver.quarantine_rows` with reason codes and
Bronze row lineage; non-blocking consistency issues are recorded in
`silver.dq_warnings`.

**Explore Silver in a notebook**

The notebook uses the Ubuntu Python already installed in WSL; it does not need
a different Python version. VS Code needs `ipykernel` in the selected interpreter
to start notebook cells. If creating a virtual environment reports that
`ensurepip` is missing, install the matching Ubuntu venv package once (for the
current Python 3.14 interpreter, `sudo apt install python3.14-venv`). Then, from
the repository root, run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r notebooks/requirements.txt
```

In VS Code, open `notebooks/eda_silver.ipynb` and select `.venv/bin/python` as
the notebook kernel. This environment uses the same Ubuntu Python version and
keeps notebook dependencies separate from system Python and Docker. The notebook
connects read-only to `warehouse/silver.duckdb` and includes table counts, null
and DQ profiles, monthly sales by channel, and hospital-demand charts. Avoid
running it while an Airflow task is writing to Silver.

**Phase 1: ingest generated batch workbooks**

The watcher monitors `data/landing/batch/`. Put one `.xlsx` source table per file
there, using the exact CSV column headers in the first worksheet and one of these
filename prefixes:

| Source | Filename prefix |
|---|---|
| Master data | `01_master_data_` |
| Pharmacy sales | `05_pharmacy_sales_data_` |
| Hospital demand | `06_hospital_demand_data_` |

For example, `05_pharmacy_sales_data_2026-01.xlsx`. Write to a temporary filename
and rename to `.xlsx` when complete so the watcher does not pick up a partial file.
On success the file moves to `data/archive/`; invalid files move to
`data/rejected/`. Transient API/database failures leave the file in the landing
folder for retry. The API is not published on a host port; the watcher calls it
over the internal Compose network.

**Phase 1: generate and load one refresh (one month of new data)**

The `generate_batch` DAG writes three `.xlsx` files for one month into `data/landing/batch/`. The watcher then loads them into the ODS. Each month can be generated once.

1. Trigger `phase1_ods_bronze_silver` once first. Both tasks must go green (Silver: 63 medicines, 500,000 sales, 27,216 hospital rows).
2. Trigger `generate_batch` with `period` = `2026-01`.
3. Within about a minute the six files (`01_master_data_2026-01.xlsx`, `05_pharmacy_sales_data_2026-01.xlsx`, `06_hospital_demand_data_2026-01.xlsx`, and for Phase 2 `02_manufacturing_data_`, `03_manufacturer_delivery_data_`, `04_warehouse_data_2026-01.xlsx`: January 2025 replayed one year later, with the year added to every ID) move from `data/landing/batch/` to `data/archive/`. If one lands in `data/rejected/`, run `docker compose logs ingestion-watcher ingestion-api --tail 50`.
4. Check the ODS: `ods.master_data` 68 rows, `ods.pharmacy_sales` 512,000, `ods.hospital_demand` 27,972, and three new `succeeded` rows in `observability.batch_load_log`.
5. Trigger `phase1_ods_bronze_silver` again. Silver should now have 68 medicine rows (5 price changes) and 512,000 sales.
6. For the second refresh, repeat steps 2 to 5 with `period` = `2026-02`.

**Delete a generated month (undo a refresh)**

Pause `phase1_ods_bronze_silver`, `phase1_gold_sdi` and `phase2_gold_ier` first (DuckDB allows one writer), then:

```bash
# newest month only: Gold, Silver and Bronze
docker compose exec airflow-scheduler python -m pharma_dwh.maintenance.purge_month 2026-12
# 2026-03 and every later month, also from the ODS, and delete their .xlsx files
docker compose exec airflow-scheduler python -m pharma_dwh.maintenance.purge_month 2026-03 --and-later --ods
```

- Without `--ods` the month is still in the ODS, so the next `phase1_ods_bronze_silver` run loads it again (useful to rebuild a month).
- With `--ods` it is gone for good, and `generate_batch` can create the month again.
- Only the newest month can be deleted on its own; for an older one add `--and-later`. Later months use the medicine price versions an older month created.
- It covers every phase: Bronze and Silver rows are found by their source file name, the Phase 2 Gold facts through those Silver rows, and the Silver stock positions are recalculated.
- The script refreshes the summary tables and copies `gold.duckdb` to the Power BI folder at the end. It is safe to run again if it stops half way.

**Phase 1: Gold star schema, query layer and DE metrics**

The `phase1_gold_sdi` DAG starts by itself every time the Silver task of
`phase1_ods_bronze_silver` succeeds (Airflow Asset `phase1_silver_sdi`); you only
need to **unpause** it once. Its six tasks run in the `duckdb_writer` pool:

| Task | What it does | SQL / code |
|---|---|---|
| `build_dimensions` | Adds new dimension members; SCD1 pharmacy, SCD2 medicine and hospital, junk dimensions, calendar 2023-2029 | `sql/gold/sdi/load/01_load_dimensions.sql` |
| `load_facts` | Appends only new rows to `fact_sales` and `fact_hospital_demand` | `sql/gold/sdi/load/02_load_facts.sql` |
| `validate_gold` | 9 checks (row counts vs Silver, no unknown keys, one current SCD2 version, ...); fails the run on any bad row | `src/pharma_dwh/gold/sdi/load.py` |
| `refresh_summary_tables` | Rebuilds `agg_sales_month` and `agg_demand_month` | `sql/gold/optimization/01_summary_tables.sql` |
| `run_analytical_queries` | Runs and times the 6 queries, logs to `observability.query_log` | `sql/gold/sdi/queries/`, `src/pharma_dwh/observability/metrics.py` |
| `record_storage_metrics` | Row counts, MB and date coverage of every layer to `observability.storage_snapshot` | `src/pharma_dwh/observability/metrics.py` |

Check it worked (tables live in `warehouse/gold.duckdb`):

```bash
docker compose exec -T postgres psql -U pharma -d pharma_dwh -c "SELECT query_name, query_variant, round(avg(duration_ms),2) AS avg_ms, count(*) FROM observability.query_log GROUP BY 1,2 ORDER BY 1,2;"
```

**Phase 2: Gold IER star schema**

The `phase2_gold_ier` DAG starts by itself after every successful `phase1_gold_sdi`
validation (Airflow Asset `phase1_gold_sdi`), because it reuses `dim_date`,
`dim_location` and `dim_medicine`. **Unpause** it once. Same task list as Phase 1:

| Task | What it does | SQL / code |
|---|---|---|
| `build_dimensions` | Adds the 12 Phase 2 columns to `dim_medicine` (SCD1); `dim_warehouse`, `dim_plant` (SCD1); junk `junk_inventory_status`, `junk_batch_quality`, `junk_shipment_profile` | `sql/gold/inventory/ddl/`, `sql/gold/inventory/load/01_load_dimensions.sql` |
| `load_facts` | Appends `fact_warehouse_inventory` (daily snapshot) and `fact_manufacturer_delivery`; upserts `fact_manufacturing_batch` (accumulating snapshot) | `sql/gold/inventory/load/02_load_facts.sql` |
| `validate_gold` | 10 checks (row counts vs Silver, no unknown keys, thresholds present, unique batch ID, ...) | `src/pharma_dwh/gold/inventory/load.py` |
| `refresh_summary_tables` | Rebuilds `agg_warehouse_daily_summary`, `agg_expiry_risk_matrix`, `agg_fefo_replenishment_month` | `sql/gold/optimization/02_ier_summary_tables.sql` |
| `run_analytical_queries` | Runs and times the 6 Phase 2 queries | `sql/gold/inventory/queries/` |

On the seed data: 112,184 inventory rows, 561 batches, 999 delivery lines, FEFO
compliance 96.4%, replenishment OTIF 89.0%, batch yield 97.3%.

Then open Grafana → **Dashboards → Pharma DWH**: **DE 1 - Batch Ingestion**,
**DE 2 - Storage & Staging**, **DE 3 - Analytical Query Layer**. They refresh
every 30 seconds, so after a `generate_batch` refresh you can watch the numbers
change. Run the Gold SQL yourself in DuckDB with the files in
`sql/gold/sdi/queries/` (tables are named `gold.<table>`).

**Where things live inside the containers**

| On your laptop | Inside Airflow |
|---|---|
| `airflow/dags/` | `/opt/airflow/dags` |
| `src/` (Python package `pharma_dwh`) | `/opt/airflow/src` (on `PYTHONPATH`) |
| `sql/` | `/opt/airflow/sql` |
| `data/` | `/opt/airflow/data` |
| `warehouse/` (DuckDB) | `/opt/airflow/warehouse` |

The Airflow connection id for the Postgres source database is **`pharma_dwh_pg`**, configured automatically. Every task that writes a DuckDB file runs in the **`duckdb_writer`** pool, which has 1 slot, so DuckDB writes happen one at a time. This pool is also created automatically.

**Implemented Phase 1 data flow:** generated `.xlsx` files go through the watcher/API into **Postgres `ods`**, then into **`bronze.duckdb`**, **`silver.duckdb`**, and **`gold.duckdb`**. Superset reads Gold; Grafana reads Postgres observability metrics. IoT streaming is future-phase scope, not part of this active batch path.

---

## Part E: Dashboards: connect, export, commit

### Grafana (data engineering dashboards)
- The Postgres data source **PharmaDWH-Postgres** is created automatically.
- Dashboards saved as JSON in `bi/grafana/dashboards/` load automatically into the **Pharma DWH** folder.
- **To save a dashboard you built in the UI back to the repo:**
  1. Open the dashboard → **Share** (or **Export**) → **Export** → **Save to file**.
  2. Move the downloaded `.json` into the repo:

     `Ubuntu`
     ```bash
     mv "/mnt/c/Users/<WindowsUser>/Downloads/<dashboard>.json" ~/pharma-dwh/bi/grafana/dashboards/
     ```
  3. Commit and push it (Part C).

### Superset BI dashboards

Superset runs with the optional `--profile bi` profile.
- The published **Sales and Demand Intelligence** dashboard contains hospital
  forecast vs. consumption, quarterly revenue/margin by channel, and fast/slow
  medicine movers. The live dashboard is stored in Superset; it queries the
  read-only Gold DuckDB connection.
- **Connect the Gold layer (DuckDB):** **Settings → Database Connections → + Database → DuckDB**. If DuckDB isn't listed, choose "Other". Use this SQLAlchemy URI:
  ```
  duckdb:////app/warehouse/gold.duckdb?access_mode=read_only
  ```
  Dashboards read **only** `gold.duckdb`. Bronze and Silver are pipeline-internal.
  The file only exists after the Gold DAGs have run once.
  Before saving, open **Advanced → Other → Engine Parameters** and enter:
  ```json
  {"poolclass": "NullPool"}
  ```
  This makes Superset close the DuckDB file after every query. Otherwise Superset keeps it open, and the pipeline's next write to the Gold layer fails with a lock error.
- **Connect Postgres (ODS / observability):**
  ```
  postgresql://<POSTGRES_USER>:<POSTGRES_PASSWORD>@postgres:5432/pharma_dwh
  ```
  Inside Docker, the host is `postgres`, not `localhost`.
- **Export/backup a dashboard:** **Dashboards** → tick the dashboard (Bulk select) → **Export**. The resulting `.zip` is a portable import/export bundle, not a file Superset uses to run the live dashboard. The current bundle is `bi/superset/sales_demand_intelligence.zip`.
- **Import on another machine:** **Dashboards** → import icon (↑) → choose the exported `.zip`. Ensure the target Superset has a compatible Gold database connection.

### Screenshots for the report
Full Grafana screenshots are in `bi/screenshots/` (`DE-1-Batch-Ingestion.png`, `DE-2-Storage-&-Staging.png`, `DE-3-Analytical-Query-Layer.png`). The report uses copies cropped to the dashboard area in `bi/screenshots/report/` (`de_1_batch_ingestion.png`, `de_2_storage.png`, `de_3_query.png`).

---

## Part F: Troubleshooting

First, run `bash scripts/doctor.sh post` (or `pre`) and follow its hints. Then use the table below.

| Symptom | Cause | Fix |
|---|---|---|
| `docker: command not found` in Ubuntu | Docker Desktop not running, or WSL integration off | Start Docker Desktop; **Settings → Resources → WSL integration → Ubuntu ON** → Apply & restart. Close and reopen Ubuntu. |
| `Cannot connect to the Docker daemon` | Engine not started yet | Wait for **Engine running** in Docker Desktop. |
| `wsl --install` says virtualization is not enabled | BIOS setting | Enable VT-x / AMD-V (step A1). |
| Containers restart in a loop; `Exited (137)` | Out of memory | Raise `memory=` in `.wslconfig` (A3), run `wsl --shutdown`, and start without `--profile bi`. |
| `Bind for 0.0.0.0:5432 failed: port is already allocated` or `ports are not available` | Another program (often a Postgres installed on Windows) uses the port | To find it, run `netstat -ano \| findstr :5432` in PowerShell. Then change `POSTGRES_PORT=5433` (or `AIRFLOW_PORT`, `GRAFANA_PORT`, `SUPERSET_PORT`) in `.env` and run `docker compose up -d`. |
| `postgres` never becomes `healthy`; other services wait forever (`Waiting` / `Created`) | The very first database start was interrupted or failed, so `pharma_dwh` was never created | `docker compose logs postgres`, then `docker compose down -v && docker compose up -d --build` (⚠️ deletes DB data). |
| Airflow Gold task fails with `Could not set lock on file … gold.duckdb` | Superset is holding the DuckDB file open | Set `{"poolclass": "NullPool"}` on the Superset DuckDB connection (Part E), or `docker compose --profile bi restart superset`, then re-run the task. |
| `bsdtar: could not chdir to 'data/source'` | The folder doesn't exist | `mkdir -p data/source`, then repeat B2 step 4. |
| Airflow still shows the **old 2.x UI** after `git pull` | The old containers and images are still running; pulling code does not rebuild them | `bash scripts/upgrade_stack.sh` ([Part H](#part-h-upgrading-an-existing-setup)) |
| Postgres logs mention `/var/lib/postgresql/data` or "database files are incompatible with server" | A Postgres 16 data volume is being opened by Postgres 18 | `bash scripts/upgrade_stack.sh` (recreates the database on a fresh Postgres 18 volume) |
| Airflow tasks fail with `Invalid token` / `401` from the execution API, or the UI logs you out | The api-server and scheduler disagree on the JWT secret, usually after `.env` was edited while running | Make sure `AIRFLOW_JWT_SECRET` is set once in `.env`, then `docker compose up -d --force-recreate` |
| `airflow-dag-processor` unhealthy; DAGs never appear | Airflow 3 parses DAGs in this separate service | `docker compose logs airflow-dag-processor`, fix the import error it shows |
| `airflow-init` shows `Exited (1)` | Usually the database wasn't ready, or bad `.env` values | `docker compose logs airflow-init`. Fix `.env` (letters/numbers only), then `docker compose up -d`. |
| `PermissionError` on `/opt/airflow/logs` | `AIRFLOW_UID` doesn't match your user | Set `AIRFLOW_UID=$(id -u)` in `.env`, run `sudo chown -R $(id -u):$(id -g) airflow/logs warehouse data`, then `docker compose down && docker compose up -d`. |
| `exec … no such file or directory` or `$'\r': command not found` | Windows (CRLF) line endings | `git config --global core.autocrlf input`, delete the folder, and clone again (B1). |
| Postgres schemas missing; doctor says "schemas not found" | The init script only runs on an **empty** database volume | `docker compose down -v && docker compose up -d` (⚠️ deletes database data). |
| Airflow UI is missing DAGs that exist under `airflow/dags/` | The Airflow containers may have a stale or empty DAG bind mount after switching branches or pulling changes | First check `docker compose exec airflow-dag-processor find /opt/airflow/dags -type f -name '*.py'` and `docker compose exec airflow-scheduler airflow dags list-import-errors`. If the host files exist but the container DAG folder is empty/stale, run `docker compose up -d --force-recreate airflow-dag-processor airflow-scheduler airflow-apiserver`, wait about a minute for parsing, then refresh the UI. |
| Airflow UI shows no DAGs and none have been added to the repo | The scheduler hasn't scanned yet, or the DAG processor encountered an import error | Wait about 30 s. Check `docker compose exec airflow-scheduler airflow dags list-import-errors` and `docker compose logs airflow-dag-processor --tail 100`. |
| Airflow shows a red "Broken DAG" banner | Python error in a DAG file | Click the banner to see the traceback, fix the file, save; it reloads automatically. |
| Superset: `IO Error: Could not set lock on file` | A pipeline task is writing to DuckDB at the same moment | Wait for the running DAG to finish, then refresh the chart. |
| Superset: DuckDB connection test fails | Gold DAGs haven't created the file yet | Run the Gold DAG first (Part D). |
| Grafana data source test fails | `.env` Postgres credentials changed after the first start | `docker compose down -v && docker compose up -d` (⚠️ deletes DB data), or set the old values back. |
| Very slow builds/runs | Repo under `/mnt/c/…`, or low memory | Re-clone into `~` (B1); raise memory (A3). |
| `bsdtar: Error opening archive` | Wrong path or file name | Run `find /mnt/c/Users/<WindowsUser> -maxdepth 4 -name 'Pharma*.rar'` and use the exact path it prints, inside quotes. |
| Laptop very slow while Docker runs | WSL using too much RAM | Lower `memory=` in `.wslconfig`, run `wsl --shutdown`, and stop the stack when you're not using it. |

**Logs for every service**
```bash
docker compose --profile bi logs --tail 100 <service>
# services: postgres | airflow-init | airflow-apiserver | airflow-scheduler | airflow-dag-processor | airflow-triggerer | grafana | superset-init | superset
```

---

## Part G: Reset or uninstall

```bash
# Restart all containers (keeps data)
docker compose --profile bi restart

# Rebuild images from scratch (e.g. after requirements changed and something seems stale)
docker compose --profile bi build --no-cache && docker compose --profile bi up -d

# ⚠️ Reset everything: deletes ALL database, Grafana and Superset data (code and dataset files are kept)
docker compose --profile bi down -v
rm -rf warehouse/*.duckdb warehouse/*.duckdb.wal warehouse/*.tmp
docker compose up -d --build

# Free disk space used by old images/build cache
docker system prune
```

**Uninstall completely:** run `docker compose --profile bi down -v`, then uninstall Docker Desktop (Windows **Settings → Apps**). Optionally remove Ubuntu with `wsl --unregister Ubuntu` in PowerShell.

> ⚠️ `wsl --unregister Ubuntu` **deletes everything inside Ubuntu, including the repo**. Push your work first.

---

## Part H: Upgrading an existing setup

Use this when the repo moves to new versions of the stack, for example the move from **Airflow 2.10 → 3.3.2, Postgres 16 → 18, Grafana 11 → 13, Superset 4 → 6, DuckDB 1.1 → 1.5**. It is one command, and it is safe to re-run.

**Before you start:** if you built any dashboard in the Grafana or Superset UI, export it to `bi/` first (Part E). The upgrade recreates the databases. Your code, `data/` (dataset), `warehouse/` and exported dashboards are **not** touched.

`Ubuntu`
```bash
cd ~/pharma-dwh
git pull
bash scripts/upgrade_stack.sh
```

The script:
1. Checks that Docker is running.
2. **Backs up `.env`** (as `.env.backup.<date>`, git-ignored) and adds any new settings from `.env.example`. For this upgrade those are `AIRFLOW_JWT_SECRET` and `AIRFLOW_API_SECRET_KEY`, filled with random values.
3. Lists the containers and volumes it will delete, and asks you to type **`yes`**.
4. Removes **everything** belonging to the old stack: containers (including the old `airflow-webserver`), volumes (including the old Postgres 16 database, which Postgres 18 cannot open), and the old locally built images.
5. Builds the new images (first time: **5–15 minutes**) and starts the stack.
6. Waits until every service is healthy (up to 10 minutes), then runs `scripts/doctor.sh post`. Its **"Versions running"** section confirms Airflow 3.3.2, PostgreSQL 18 and Grafana 13.

Options: `--yes` skips the question, `--bi` forces Superset on, and `--no-bi` leaves it off. By default Superset is started only if it was running before.

✅ **Check:** the script ends with **"Upgrade complete."** and the health check shows **0 FAIL**. Open <http://localhost:8080>: you get the **new Airflow 3 UI**. Log in with the same `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` from `.env`.

<details>
<summary>The same steps by hand (if you prefer, or if the script stops)</summary>

```bash
cd ~/pharma-dwh
git pull
cp .env .env.backup.manual
# add the two new lines from .env.example to .env, with random values:
echo "AIRFLOW_JWT_SECRET=$(openssl rand -hex 32)"     >> .env
echo "AIRFLOW_API_SECRET_KEY=$(openssl rand -hex 32)" >> .env
docker compose --profile bi down --remove-orphans --volumes       # stops and removes containers + volumes it knows
docker volume rm pharma-dwh_postgres-data 2>/dev/null || true      # the old Postgres 16 volume (name changed)
docker image rm pharma-dwh/airflow:2.10.5 pharma-dwh/superset:4.1.1 2>/dev/null || true
docker compose build --pull                                         # add --profile bi for Superset
docker compose up -d                                                # add --profile bi for Superset
docker compose ps -a                                                # wait until all show (healthy)
bash scripts/doctor.sh post
```
</details>

**What's different in Airflow 3** (for when you start writing DAGs):
- The UI is served by `airflow-apiserver`. The old `webserver` no longer exists. DAG files are parsed by a separate `airflow-dag-processor` service.
- DAG code uses `from airflow.sdk import dag, task`, `schedule=` (not `schedule_interval`) and `logical_date` (not `execution_date`).
- The `sla=` parameter is gone. SLA monitoring (Phase 4) uses Deadline Alerts, or timeouts plus failure callbacks.
- Assets (formerly Datasets) let a DAG run as soon as an upstream DAG updates its data. This is how cross-mart dependencies will be wired.

---

## Appendix

### Pinned versions

| Component | Version | Defined in |
|---|---|---|
| Apache Airflow | 3.3.2 (Python 3.11, LocalExecutor, FAB login) | `infra/airflow/Dockerfile`, `docker-compose.yml` |
| Airflow Python dependencies | official constraints for 3.3.2 / Python 3.11 (pandas 3.0.5, openpyxl 3.1.5, psycopg2 2.9.13) | `infra/airflow/constraints-3.3.2-python3.11.txt`, `infra/airflow/requirements.txt` |
| PostgreSQL | 18.7 | `docker-compose.yml` |
| DuckDB | 1.5.6 (**same version in Airflow and Superset**) | `infra/airflow/requirements.txt`, `infra/superset/Dockerfile` |
| Grafana | 13.2.6 | `docker-compose.yml` |
| Apache Superset | 6.1.0 (+ duckdb-engine 0.17.0, psycopg2-binary 2.9.13) | `infra/superset/Dockerfile` |

These were chosen on 2026-11-16 as the newest **settled** releases. The very newest (Airflow 3.4.0, DuckDB 2.0.0) were only days or weeks old, and the first run of this stack happens on a laptop that can't be tested ahead of time.

### Repository layout
See §10 of [DWH Project.md](DWH%20Project.md).

### macOS / Linux
Skip Part A. Install Git and Docker Desktop (macOS) or Docker Engine (Linux), clone anywhere, then follow Part B. On macOS, extract the dataset with the built-in `tar` instead of `bsdtar`. On Linux without Docker Desktop, give Docker at least 6 GB of RAM.
