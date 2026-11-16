#!/usr/bin/env bash
# =====================================================================
#  doctor.sh: checks that this machine and the stack are set up correctly.
#
#    bash scripts/doctor.sh pre     # before starting the stack (README Part B, step B5)
#    bash scripts/doctor.sh post    # after starting the stack  (README Part B, step B7)
#
#  Prints PASS / WARN / FAIL per check, with a hint for every problem.
#  Exit code 0 = no FAIL, 1 = at least one FAIL.
# =====================================================================
set -uo pipefail

MODE="${1:-pre}"
cd "$(dirname "$0")/.." || exit 1
REPO_ROOT="$(pwd)"

PASS=0; WARN=0; FAIL=0
green() { printf '\033[32m%s\033[0m' "$1"; }
yellow() { printf '\033[33m%s\033[0m' "$1"; }
red() { printf '\033[31m%s\033[0m' "$1"; }
pass() { PASS=$((PASS+1)); echo "  [$(green PASS)] $1"; }
warn() { WARN=$((WARN+1)); echo "  [$(yellow WARN)] $1"; [ -n "${2:-}" ] && echo "         ↳ $2"; }
fail() { FAIL=$((FAIL+1)); echo "  [$(red FAIL)] $1"; [ -n "${2:-}" ] && echo "         ↳ $2"; }
section() { echo; echo "== $1"; }

# ---------------------------------------------------------------------
check_environment() {
  section "Machine"
  if grep -qi microsoft /proc/version 2>/dev/null; then
    pass "Running inside WSL (Ubuntu on Windows)"
  elif [ "$(uname -s)" = "Darwin" ] || [ "$(uname -s)" = "Linux" ]; then
    pass "Running on $(uname -s)"
  else
    warn "Unrecognised environment: $(uname -a)" "On Windows, run this from the Ubuntu (WSL) terminal, not PowerShell."
  fi

  case "$REPO_ROOT" in
    /mnt/*) fail "Repo is on the Windows drive ($REPO_ROOT)" "Clone it inside Ubuntu instead: cd ~ && git clone ... (README step B1)." ;;
    *) pass "Repo location: $REPO_ROOT" ;;
  esac

  for tool in git curl; do
    if command -v "$tool" >/dev/null 2>&1; then pass "$tool installed"; else fail "$tool not installed" "sudo apt update && sudo apt install -y $tool"; fi
  done

  local free_gb
  free_gb=$(df -Pk . | awk 'NR==2 {print int($4/1024/1024)}')
  if [ "${free_gb:-0}" -ge 15 ]; then pass "Free disk: ${free_gb} GB"; else warn "Free disk: ${free_gb} GB (15 GB+ recommended)" "Free up space; Docker images and data need ~15 GB."; fi
}

check_docker() {
  section "Docker"
  if ! command -v docker >/dev/null 2>&1; then
    fail "docker command not found" "Start Docker Desktop and enable WSL integration for Ubuntu (README step A4)."
    return 1
  fi
  pass "docker CLI found ($(docker --version 2>/dev/null | cut -d, -f1))"

  if docker compose version >/dev/null 2>&1; then
    pass "docker compose v2 found ($(docker compose version --short 2>/dev/null))"
  else
    fail "'docker compose' not available" "Update Docker Desktop; do not use the old 'docker-compose' (with a dash)."
  fi

  if ! docker info >/dev/null 2>&1; then
    fail "Docker engine not reachable" "Open Docker Desktop and wait for 'Engine running'. Then check Settings → Resources → WSL integration → Ubuntu is ON."
    return 1
  fi
  pass "Docker engine is running"

  local mem_bytes mem_gb
  mem_bytes=$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)
  mem_gb=$(( mem_bytes / 1024 / 1024 / 1024 ))
  if [ "$mem_gb" -ge 6 ]; then pass "Memory available to Docker: ~${mem_gb} GB"
  elif [ "$mem_gb" -ge 4 ]; then warn "Memory available to Docker: ~${mem_gb} GB (6 GB+ recommended)" "Raise memory= in C:\\Users\\<you>\\.wslconfig, then run 'wsl --shutdown' in PowerShell (README step A3). Skip the BI profile for now."
  else fail "Memory available to Docker: ~${mem_gb} GB (too low)" "Set memory=6GB or more in .wslconfig (README step A3)."
  fi
}

load_env() {
  section "Configuration (.env)"
  if [ ! -f .env ]; then
    fail ".env file missing" "cp .env.example .env   (README step B3)"
    return 1
  fi
  if grep -q $'\r' .env; then
    fail ".env has Windows (CRLF) line endings" "Run: sed -i 's/\r$//' .env"
    return 1
  fi
  set -a; # shellcheck disable=SC1091
  source .env; set +a
  pass ".env found and loaded"

  if [ "${AIRFLOW_UID:-}" = "$(id -u)" ]; then
    pass "AIRFLOW_UID (${AIRFLOW_UID}) matches your user id"
  else
    fail "AIRFLOW_UID is '${AIRFLOW_UID:-unset}' but your user id is $(id -u)" "Edit .env and set AIRFLOW_UID=$(id -u)"
  fi

  local var bad=0
  for var in POSTGRES_PASSWORD AIRFLOW_ADMIN_PASSWORD GRAFANA_ADMIN_PASSWORD SUPERSET_ADMIN_PASSWORD POSTGRES_USER; do
    if [[ ! "${!var:-}" =~ ^[A-Za-z0-9]+$ ]]; then
      fail "$var is empty or has special characters" "Use letters and numbers only in .env."
      bad=1
    fi
  done
  [ $bad -eq 0 ] && pass "Users/passwords use safe characters"

  local k missing=""
  for k in $(grep -oE '^[A-Z_]+=' .env.example | tr -d '='); do
    grep -qE "^${k}=" .env || missing="$missing $k"
  done
  if [ -z "$missing" ]; then pass ".env has every setting listed in .env.example"
  else warn ".env is missing:${missing}" "Run: bash scripts/upgrade_stack.sh  (adds them), or copy those lines from .env.example"; fi
}

check_line_endings() {
  section "Line endings (CRLF breaks scripts inside Linux containers)"
  local f bad=0
  for f in docker-compose.yml infra/postgres/init/*.sh infra/airflow/Dockerfile infra/superset/Dockerfile scripts/*.sh; do
    [ -f "$f" ] || continue
    if grep -q $'\r' "$f"; then fail "$f has CRLF line endings" "git config --global core.autocrlf input, then delete and re-clone the repo (README step A5)."; bad=1; fi
  done
  [ $bad -eq 0 ] && pass "All key files use LF line endings"
}

check_dataset() {
  section "Dataset (data/source/)"
  # expected line counts = data rows + 1 header row
  local -a files=(01_master_data.csv 02_manufacturing_data.csv 03_manufacturer_delivery_data.csv 04_warehouse_data.csv 05_pharmacy_sales_data.csv 06_hospital_demand_data.csv 07_iot_streaming_data.csv)
  local -a lines=(64 562 1000 112185 500001 27217 293426)
  local i f actual
  for i in "${!files[@]}"; do
    f="data/source/${files[$i]}"
    if [ ! -f "$f" ]; then
      fail "${files[$i]} missing" "Copy the extracted dataset into data/source/ (README step B2)."
      continue
    fi
    actual=$(wc -l < "$f" | tr -d ' ')
    if [ "$actual" = "${lines[$i]}" ]; then pass "${files[$i]}: $((actual-1)) rows"
    else warn "${files[$i]}: $((actual-1)) rows (expected $((lines[$i]-1)))" "File may be incomplete or a different version. Re-extract it."
    fi
  done
}

check_leftovers() {
  section "Leftovers from the old (Airflow 2) stack"
  local old=0
  if docker ps -a --format '{{.Names}}' 2>/dev/null | grep -q 'pharma-dwh-airflow-webserver'; then
    warn "Old container 'airflow-webserver' still exists" "bash scripts/upgrade_stack.sh  (removes the old stack)"; old=1; fi
  if docker volume ls -q 2>/dev/null | grep -qx 'pharma-dwh_postgres-data'; then
    warn "Old Postgres 16 volume 'pharma-dwh_postgres-data' still exists" "bash scripts/upgrade_stack.sh  (removes it; it holds no project data yet)"; old=1; fi
  [ $old -eq 0 ] && pass "No old-stack containers or volumes"
}

check_versions() {
  section "Versions running"
  local v
  v=$(docker compose exec -T airflow-scheduler airflow version 2>/dev/null | tr -d '\r' | tail -1)
  case "$v" in 3.3.2*) pass "Airflow $v" ;; "") warn "Could not read Airflow version" ;; *) fail "Airflow is $v (expected 3.3.2)" "bash scripts/upgrade_stack.sh" ;; esac
  v=$(docker compose exec -T postgres psql -U "$POSTGRES_USER" -d postgres -tAc 'show server_version' 2>/dev/null | tr -d '[:space:]')
  case "$v" in 18.*) pass "PostgreSQL $v" ;; "") warn "Could not read PostgreSQL version" ;; *) fail "PostgreSQL is $v (expected 18.x)" "bash scripts/upgrade_stack.sh" ;; esac
  v=$(curl -fsS "http://localhost:${GRAFANA_PORT:-3000}/api/health" 2>/dev/null | grep -oE '"version": *"[^"]+"' | grep -oE '[0-9][^"]*')
  case "$v" in 13.*) pass "Grafana $v" ;; "") warn "Could not read Grafana version" ;; *) fail "Grafana is $v (expected 13.x)" "bash scripts/upgrade_stack.sh" ;; esac
  local da ds
  da=$(docker compose exec -T airflow-scheduler python -c "import duckdb; print(duckdb.__version__)" 2>/dev/null | tr -d '[:space:]')
  if [ -n "$(docker compose --profile bi ps -q superset 2>/dev/null)" ]; then
    ds=$(docker compose --profile bi exec -T superset /app/.venv/bin/python -c "import duckdb; print(duckdb.__version__)" 2>/dev/null | tr -d '[:space:]')
    if [ -n "$da" ] && [ "$da" = "$ds" ]; then pass "DuckDB $da in both Airflow and Superset"
    else fail "DuckDB differs: Airflow '${da:-?}' vs Superset '${ds:-?}'" "Pin the same duckdb version in infra/airflow/requirements.txt and infra/superset/Dockerfile, then rebuild"; fi
  elif [ -n "$da" ]; then pass "DuckDB $da in Airflow"
  else warn "Could not read DuckDB version"; fi
}

check_ports() {
  section "Ports on this machine"
  if [ -n "$(docker compose ps -q 2>/dev/null)" ]; then
    pass "Stack is already running, so skipping the free-port check"
    return 0
  fi
  # Docker Desktop publishes ports on the WINDOWS side, which 'ss' inside WSL cannot see,
  # so on WSL we also ask Windows (via powershell.exe) which ports are listening.
  local linux_ports="" windows_ports="" checked_windows=0
  if command -v ss >/dev/null 2>&1; then
    linux_ports=$(ss -ltnH 2>/dev/null | awk '{print $4}' | sed -E 's/.*[:.]([0-9]+)$/\1/')
  fi
  if grep -qi microsoft /proc/version 2>/dev/null && command -v powershell.exe >/dev/null 2>&1; then
    windows_ports=$(powershell.exe -NoProfile -Command \
      "Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort" 2>/dev/null | tr -d '\r')
    checked_windows=1
  fi
  local name port where
  for name in POSTGRES_PORT AIRFLOW_PORT GRAFANA_PORT SUPERSET_PORT; do
    port="${!name:-}"
    [ -z "$port" ] && continue
    where=""
    echo "$linux_ports" | grep -qx "$port" && where="Ubuntu"
    echo "$windows_ports" | grep -qx "$port" && where="${where:+$where and }Windows"
    if [ -n "$where" ]; then
      fail "Port $port ($name) is already in use on $where" "Stop the program using it, or change $name in .env (e.g. 5433 / 8081 / 3001 / 8089)."
    elif [ $checked_windows -eq 1 ] || ! grep -qi microsoft /proc/version 2>/dev/null; then
      pass "Port $port ($name) is free"
    else
      warn "Port $port ($name) is free inside Ubuntu; could not check Windows" "If B6 says 'port is already allocated', see README Part F."
    fi
  done
}

# ---------------------------------------------------------------------
service_health() {
  # prints: running/healthy/unhealthy/starting/exited/missing
  # --profile bi so the optional superset service is visible too (harmless for core services)
  local svc="$1" cid state health
  cid=$(docker compose --profile bi ps -aq "$svc" 2>/dev/null | head -1)
  [ -z "$cid" ] && { echo missing; return; }
  state=$(docker inspect -f '{{.State.Status}}' "$cid" 2>/dev/null)
  health=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$cid" 2>/dev/null)
  if [ "$state" = "running" ] && [ -n "$health" ]; then echo "$health"; else echo "$state"; fi
}

check_services() {
  section "Containers"
  local init_cid code
  init_cid=$(docker compose ps -aq airflow-init 2>/dev/null | head -1)
  if [ -z "$init_cid" ]; then
    fail "airflow-init never ran" "docker compose up -d --build"
  else
    code=$(docker inspect -f '{{.State.ExitCode}}' "$init_cid")
    if [ "$code" = "0" ]; then pass "airflow-init finished successfully"
    else fail "airflow-init failed (exit code $code)" "docker compose logs airflow-init   (README Part F)"
    fi
  fi

  local svc h
  for svc in postgres airflow-apiserver airflow-scheduler airflow-dag-processor airflow-triggerer ingestion-api grafana; do
    h=$(service_health "$svc")
    case "$h" in
      healthy) pass "$svc is healthy" ;;
      starting) warn "$svc is still starting" "Wait 1–2 minutes and run the check again." ;;
      *) fail "$svc is '$h'" "docker compose logs $svc   (README Part F)" ;;
    esac
  done

  h=$(service_health ingestion-watcher)
  case "$h" in
    running|healthy) pass "ingestion-watcher is running" ;;
    starting) warn "ingestion-watcher is still starting" "Wait a few seconds and run the check again." ;;
    *) fail "ingestion-watcher is '$h'" "docker compose logs ingestion-watcher   (README Part F)" ;;
  esac

  h=$(service_health superset)
  case "$h" in
    missing) echo "  [info] Superset not started (optional BI profile)" ;;
    healthy) pass "superset is healthy" ;;
    starting) warn "superset is still starting" "Wait 1–2 minutes and run the check again." ;;
    *) fail "superset is '$h'" "docker compose logs superset" ;;
  esac
}

check_endpoints() {
  section "Web UIs"
  if curl -fsS "http://localhost:${AIRFLOW_PORT:-8080}/api/v2/monitor/health" >/dev/null 2>&1; then pass "Airflow UI → http://localhost:${AIRFLOW_PORT:-8080}"
  else fail "Airflow API server not responding on port ${AIRFLOW_PORT:-8080}" "docker compose logs airflow-apiserver"; fi

  if curl -fsS "http://localhost:${GRAFANA_PORT:-3000}/api/health" >/dev/null 2>&1; then pass "Grafana UI → http://localhost:${GRAFANA_PORT:-3000}"
  else fail "Grafana not responding on port ${GRAFANA_PORT:-3000}" "docker compose logs grafana"; fi

  if [ -n "$(docker compose --profile bi ps -q superset 2>/dev/null)" ]; then
    if curl -fsS "http://localhost:${SUPERSET_PORT:-8088}/health" >/dev/null 2>&1; then pass "Superset UI → http://localhost:${SUPERSET_PORT:-8088}"
    else fail "Superset not responding on port ${SUPERSET_PORT:-8088}" "docker compose logs superset"; fi
  fi
}

check_internals() {
  section "Inside the stack"
  local schemas
  schemas=$(docker compose exec -T postgres psql -U "$POSTGRES_USER" -d pharma_dwh -tAc \
    "select string_agg(schema_name, ',' order by schema_name) from information_schema.schemata where schema_name in ('ods','observability')" 2>/dev/null | tr -d '[:space:]')
  if [ "$schemas" = "observability,ods" ]; then pass "Postgres: database pharma_dwh with schemas ods, observability"
  else fail "Postgres schemas not found (got '${schemas}')" "The init script only runs on a fresh volume: docker compose down -v && docker compose up -d   (⚠️ deletes DB data)"; fi

  local ds
  ds=$(curl -fsS -u "${GRAFANA_ADMIN_USER}:${GRAFANA_ADMIN_PASSWORD}" "http://localhost:${GRAFANA_PORT:-3000}/api/datasources/uid/pharma-pg/health" 2>/dev/null)
  if echo "$ds" | grep -q '"status":"OK"'; then pass "Grafana → Postgres data source connects"
  else fail "Grafana cannot reach Postgres (response: ${ds:-none})" "Check POSTGRES_USER/POSTGRES_PASSWORD in .env, then: docker compose restart grafana"; fi

  if docker compose exec -T airflow-scheduler python -c "import duckdb, openpyxl, watchdog, pandas, psycopg2" >/dev/null 2>&1; then
    pass "Airflow image has the project's Python packages"
  else fail "Python packages missing in Airflow image" "docker compose build --no-cache && docker compose up -d"; fi

  if docker compose exec -T airflow-scheduler test -f /opt/airflow/data/source/05_pharmacy_sales_data.csv; then
    pass "Dataset is visible inside Airflow at /opt/airflow/data/source"
  else fail "Dataset not visible inside Airflow" "Check data/source/ on the host (README step B2), then: docker compose restart"; fi

  if docker compose exec -T airflow-scheduler touch /opt/airflow/logs/.doctor_write_test 2>/dev/null \
     && docker compose exec -T airflow-scheduler touch /opt/airflow/warehouse/.doctor_write_test 2>/dev/null; then
    rm -f airflow/logs/.doctor_write_test warehouse/.doctor_write_test
    pass "Airflow can write to logs/ and warehouse/"
  else fail "Airflow cannot write to mounted folders" "AIRFLOW_UID in .env must equal 'id -u'; then: docker compose down && docker compose up -d"; fi

  if docker compose exec -T airflow-scheduler airflow pools get duckdb_writer >/dev/null 2>&1; then
    pass "Airflow pool 'duckdb_writer' exists (serialises DuckDB writes)"
  else fail "Airflow pool 'duckdb_writer' missing" "docker compose up -d airflow-init   (re-runs the setup job)"; fi

  local errs
  if ! errs=$(docker compose exec -T airflow-scheduler airflow dags list-import-errors 2>/dev/null); then
    warn "Could not ask Airflow for DAG import errors" "Scheduler may still be starting. Wait a minute and re-run."
  elif [ -z "$errs" ] || echo "$errs" | grep -qi "no data found"; then
    pass "No DAG import errors"
  else
    warn "Airflow reports DAG import errors" "See the Airflow UI banner, or: docker compose exec airflow-scheduler airflow dags list-import-errors"
  fi
}

# ---------------------------------------------------------------------
echo "Pharma DWH doctor: mode '$MODE'  (repo: $REPO_ROOT)"
case "$MODE" in
  pre)
    check_environment
    check_docker
    load_env
    check_line_endings
    check_dataset
    check_leftovers
    check_ports
    ;;
  post)
    check_docker || true
    load_env || true
    check_services
    check_endpoints
    check_versions
    check_internals
    ;;
  *)
    echo "Usage: bash scripts/doctor.sh [pre|post]"; exit 2 ;;
esac

echo
echo "Summary: $(green "$PASS PASS"), $(yellow "$WARN WARN"), $(red "$FAIL FAIL")"
if [ "$FAIL" -gt 0 ]; then
  echo "Fix the FAIL items above (each has a hint), then run the check again."
  exit 1
fi
echo "All good."
exit 0
