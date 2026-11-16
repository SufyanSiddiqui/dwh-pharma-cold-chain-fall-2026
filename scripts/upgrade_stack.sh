#!/usr/bin/env bash
# =====================================================================
#  upgrade_stack.sh: upgrade an existing local setup to the versions in docker-compose.yml
#  (Airflow 3.3.2 · PostgreSQL 18.7 · Grafana 13.2.6 · Superset 6.1.0 · DuckDB 1.5.6)
#
#    git pull
#    bash scripts/upgrade_stack.sh            # asks before deleting anything
#    bash scripts/upgrade_stack.sh --yes      # no questions (e.g. when re-running)
#    bash scripts/upgrade_stack.sh --bi       # force-start Superset too (auto-detected otherwise)
#    bash scripts/upgrade_stack.sh --no-bi    # don't start Superset
#
#  What it does:
#    1. Backs up .env and adds any settings that are new in .env.example (random secrets generated)
#    2. Removes ALL containers and volumes of this project (pharma-dwh): Postgres 16 data cannot be
#       opened by Postgres 18, and Airflow 3 replaces the old webserver container
#    3. Removes the old locally built images, rebuilds, starts, waits until healthy
#    4. Runs scripts/doctor.sh post
#
#  Safe for project files: data/, warehouse/, dags, code, dashboard exports in bi/ are NOT touched.
#  Deleted: database contents (ODS, Airflow history/users, Grafana UI-only changes, Superset metadata).
#  Export any Grafana/Superset dashboards you built in the UI to bi/ BEFORE running (README Part E).
# =====================================================================
set -euo pipefail

cd "$(dirname "$0")/.."
PROJECT=pharma-dwh
ASSUME_YES=0
BI_MODE=auto
for arg in "$@"; do
  case "$arg" in
    --yes|-y) ASSUME_YES=1 ;;
    --bi) BI_MODE=on ;;
    --no-bi) BI_MODE=off ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg (use --help)"; exit 2 ;;
  esac
done

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$1"; }
ok()   { printf '    \033[32m✔\033[0m %s\n' "$1"; }
warn() { printf '    \033[33m!\033[0m %s\n' "$1"; }
die()  { printf '\n\033[31m✘ %s\033[0m\n' "$1"; exit 1; }

# ---------------------------------------------------------------------
step "Checking Docker"
command -v docker >/dev/null || die "docker not found. Start Docker Desktop (WSL integration ON for Ubuntu)."
docker compose version >/dev/null 2>&1 || die "'docker compose' (v2) not available. Update Docker Desktop."
docker info >/dev/null 2>&1 || die "Docker engine not running. Open Docker Desktop and wait for 'Engine running'."
ok "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null) is running"

# ---------------------------------------------------------------------
step "Updating .env with new settings"
[ -f .env.example ] || die ".env.example not found. Run this from the repo (did 'git pull' work?)."
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i.tmp "s/^AIRFLOW_UID=.*/AIRFLOW_UID=$(id -u)/" .env && rm -f .env.tmp
  warn ".env did not exist; created it from .env.example (AIRFLOW_UID=$(id -u))"
fi
sed -i.tmp 's/\r$//' .env && rm -f .env.tmp           # strip Windows line endings if any
backup=".env.backup.$(date +%Y%m%d-%H%M%S)"
cp .env "$backup"
ok "Backup saved as $backup"

gen_secret() {
  if command -v openssl >/dev/null; then openssl rand -hex 32
  else od -An -tx1 -N32 /dev/urandom | tr -d ' \n'; fi
}
added=""
[ -n "$(tail -c1 .env)" ] && echo >> .env      # make sure appended keys start on a new line
while IFS= read -r line; do
  case "$line" in ''|\#*) continue ;; esac
  key="${line%%=*}"
  if ! grep -qE "^${key}=" .env; then
    case "$key" in
      AIRFLOW_JWT_SECRET|AIRFLOW_API_SECRET_KEY|SUPERSET_SECRET_KEY) line="${key}=$(gen_secret)" ;;
    esac
    printf '%s\n' "$line" >> .env
    added="$added $key"
  fi
done < .env.example
if [ -n "$added" ]; then ok "Added to .env:$added"; else ok ".env already has every setting"; fi
set -a; . ./.env; set +a      # load settings (ports, users) for the steps below

# ---------------------------------------------------------------------
step "Looking at the current stack"
containers=$(docker ps -aq --filter "label=com.docker.compose.project=${PROJECT}" || true)
volumes=$(docker volume ls -q --filter "label=com.docker.compose.project=${PROJECT}" || true)
if [ "$BI_MODE" = auto ]; then
  names=$(docker ps -a --format '{{.Names}}' || true)
  if grep -qE "^${PROJECT}-superset-[0-9]+$" <<<"$names"; then BI_MODE=on; else BI_MODE=off; fi
fi
PROFILE_ARGS=()
[ "$BI_MODE" = on ] && PROFILE_ARGS=(--profile bi)

echo "    Containers to remove: $(echo "$containers" | grep -c . || true)"
docker ps -a --filter "label=com.docker.compose.project=${PROJECT}" --format '      - {{.Names}} ({{.Image}}, {{.Status}})' || true
echo "    Volumes to remove (database / Grafana / Superset data):"
for v in $volumes; do echo "      - $v"; done
[ -z "$volumes" ] && echo "      (none)"
echo "    Superset (BI profile): $([ "$BI_MODE" = on ] && echo 'will be started' || echo 'will NOT be started (use --bi to include it)')"
echo "    NOT touched: data/, warehouse/, airflow/dags, src/, sql/, bi/ exports"

if [ $ASSUME_YES -ne 1 ]; then
  printf '\n    ⚠️  This deletes the database contents and Grafana/Superset settings listed above.\n'
  read -r -p "    Type 'yes' to continue: " answer
  [ "$answer" = "yes" ] || die "Cancelled. Nothing was changed (except the .env additions above)."
fi

# ---------------------------------------------------------------------
step "Removing the old stack"
docker compose --profile bi down --remove-orphans --volumes >/dev/null 2>&1 || true
for c in $(docker ps -aq --filter "label=com.docker.compose.project=${PROJECT}"); do docker rm -f "$c" >/dev/null; done
for v in $(docker volume ls -q --filter "label=com.docker.compose.project=${PROJECT}"); do docker volume rm "$v" >/dev/null; done
for img in pharma-dwh/airflow:2.10.5 pharma-dwh/superset:4.1.1; do
  docker image rm "$img" >/dev/null 2>&1 && ok "Removed old image $img" || true
done
ok "Old containers and volumes removed"

# ---------------------------------------------------------------------
step "Building images (first time: 5–15 minutes)"
docker compose ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} build --pull
ok "Images built"

step "Starting the stack"
docker compose ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} up -d
ok "Containers started"

# ---------------------------------------------------------------------
step "Waiting until everything is healthy (up to 10 minutes)"
health_of() {
  local cid; cid=$(docker compose ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} ps -aq "$1" 2>/dev/null | head -1)
  [ -z "$cid" ] && { echo missing; return; }
  docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid"
}
services=(postgres airflow-apiserver airflow-scheduler airflow-dag-processor airflow-triggerer grafana)
[ "$BI_MODE" = on ] && services+=(superset)
deadline=$(( $(date +%s) + 600 ))
while :; do
  init_cid=$(docker compose ps -aq airflow-init | head -1)
  if [ -n "$init_cid" ] && [ "$(docker inspect -f '{{.State.Status}}' "$init_cid")" = exited ] \
     && [ "$(docker inspect -f '{{.State.ExitCode}}' "$init_cid")" != 0 ]; then
    docker compose logs --tail 40 airflow-init
    die "airflow-init failed (logs above). See README Part F."
  fi
  pending=""
  for s in "${services[@]}"; do [ "$(health_of "$s")" = healthy ] || pending="$pending $s"; done
  [ -z "$pending" ] && break
  [ "$(date +%s)" -ge "$deadline" ] && { docker compose ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} ps -a; die "Still not healthy after 10 minutes:${pending}. Check: docker compose logs <service>"; }
  printf '    waiting for:%s\n' "$pending"
  sleep 15
done
ok "All services healthy"

# ---------------------------------------------------------------------
step "Running the health check"
bash scripts/doctor.sh post || die "Health check reported problems (see above)."

superset_url=""
[ "$BI_MODE" = on ] && superset_url="  ·  Superset: http://localhost:${SUPERSET_PORT:-8088}"
printf '\n\033[1;32mUpgrade complete.\033[0m  Airflow: http://localhost:%s  ·  Grafana: http://localhost:%s%s\n' \
  "${AIRFLOW_PORT:-8080}" "${GRAFANA_PORT:-3000}" "$superset_url"
