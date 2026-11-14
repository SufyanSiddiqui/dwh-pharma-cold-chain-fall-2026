"""Superset configuration (mounted at /app/pythonpath/superset_config.py)."""
import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]

# Superset's own metadata (users, charts, dashboards) lives in a SQLite file on a Docker volume.
SQLALCHEMY_DATABASE_URI = "sqlite:////app/superset_home/superset.db"

# Allow dashboards to auto-refresh frequently during the live demo.
SUPERSET_DASHBOARD_PERIODICAL_REFRESH_LIMIT = 0

FEATURE_FLAGS = {
    "DASHBOARD_RBAC": False,
}
