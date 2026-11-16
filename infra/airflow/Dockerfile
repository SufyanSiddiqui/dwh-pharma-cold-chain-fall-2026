# Airflow 3 image with the project's Python dependencies baked in.
# Rebuild after changing requirements.txt:  docker compose build
ARG AIRFLOW_VERSION=3.3.2
FROM apache/airflow:${AIRFLOW_VERSION}-python3.11

ARG AIRFLOW_VERSION=3.3.2
COPY requirements.txt /tmp/requirements.txt
# Official constraint file for this exact Airflow + Python version (vendored for reproducible builds).
COPY constraints-3.3.2-python3.11.txt /tmp/constraints.txt

# Pinning apache-airflow in the same command stops pip from changing Airflow itself;
# the constraint file keeps shared libraries (pandas, openpyxl, psycopg2, ...) on Airflow-tested versions.
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements.txt --constraint /tmp/constraints.txt

# Fail the build loudly if anything the project imports is missing.
RUN python -c "import airflow, duckdb, openpyxl, watchdog, pandas, psycopg2; \
print('airflow', airflow.__version__, '| duckdb', duckdb.__version__, '| pandas', pandas.__version__)"
