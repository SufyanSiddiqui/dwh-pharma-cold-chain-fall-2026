"""The seed refuses to start when a source file is missing (no Postgres needed)."""

import pytest

from pharma_dwh.ingestion.seed import run_seed


def test_missing_file_stops_the_seed_before_loading(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "01_master_data.csv").write_text("x\n")
    with pytest.raises(FileNotFoundError, match="04_warehouse_data.csv"):
        run_seed(data_dir=tmp_path)
