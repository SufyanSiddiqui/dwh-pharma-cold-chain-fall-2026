"""Central settings for the pipeline (paths, generator knobs).

Everything is read from environment variables so the same code runs on the host
(`python -m pharma_dwh...`) and inside the Airflow containers, where docker-compose
sets PHARMA_DATA_DIR=/opt/airflow/data and friends. On the host the defaults resolve
relative to the repository root.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# src/pharma_dwh/common/config.py -> repository root is three levels up from `src`.
_REPO_ROOT = Path(__file__).resolve().parents[3]


def _env_path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, str(default)))


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    sql_dir: Path
    duckdb_dir: Path
    # generator
    generator_seed: int
    sales_rows_per_period: int
    first_period: str  # first synthetic month, YYYY-MM

    # --- derived locations -------------------------------------------------
    @property
    def source_dir(self) -> Path:
        return self.data_dir / "source"

    @property
    def landing_batch_dir(self) -> Path:
        return self.data_dir / "landing" / "batch"

    @property
    def landing_stream_dir(self) -> Path:
        return self.data_dir / "landing" / "stream"

    @property
    def archive_dir(self) -> Path:
        return self.data_dir / "archive"

    @property
    def rejected_dir(self) -> Path:
        return self.data_dir / "rejected"



def get_settings() -> Settings:
    data_dir = _env_path("PHARMA_DATA_DIR", _REPO_ROOT / "data")
    return Settings(
        data_dir=data_dir,
        sql_dir=_env_path("PHARMA_SQL_DIR", _REPO_ROOT / "sql"),
        duckdb_dir=_env_path("PHARMA_DUCKDB_DIR", _REPO_ROOT / "warehouse"),
        generator_seed=int(os.environ.get("GENERATOR_SEED", "20260101")),
        sales_rows_per_period=int(os.environ.get("GENERATOR_SALES_ROWS_PER_PERIOD", "12000")),
        first_period=os.environ.get("GENERATOR_FIRST_PERIOD", "2026-01"),
    )
