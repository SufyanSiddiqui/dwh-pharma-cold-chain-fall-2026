# Airflow image with the project's Python dependencies baked in.
# Rebuild after changing requirements.txt:  docker compose build
ARG AIRFLOW_VERSION=2.10.5
FROM apache/airflow:${AIRFLOW_VERSION}-python3.11

ARG AIRFLOW_VERSION=2.10.5
COPY requirements.txt /tmp/requirements.txt

# Pinning apache-airflow in the same command stops pip from upgrading or downgrading Airflow itself.
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements.txt
RUN python -c "import duckdb, openpyxl, watchdog, pandas, psycopg2; print('airflow project packages OK')"
