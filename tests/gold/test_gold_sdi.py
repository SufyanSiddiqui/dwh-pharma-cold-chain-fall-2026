"""Gold SDI load on a tiny Silver database (no Docker, no Postgres)."""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from pharma_dwh.gold.sdi import load

REPO = Path(__file__).resolve().parents[2]
META = "1, 'b1', 'f.xlsx', 1, now()"  # _source_* lineage columns


def _make_silver(path: Path) -> None:
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{path}' AS silver_db")
    con.execute((REPO / "sql/silver/ddl/01_create_phase1_silver.sql").read_text())
    con.execute(f"""
        INSERT INTO silver_db.silver.medicine ("MedicineID", "GenericName", "TherapeuticClass", "DiseaseCategory",
            "ColdChainFlag", "WholesalePriceUSD", "RecommendedRetailPriceUSD", "ProductStatus", "EffectiveFromDate",
            _source_ods_row_id, _source_batch_id, _source_file, _source_row_number, _source_ingested_at)
        VALUES ('MED001', 'Insulin', 'Insulin', 'Diabetes', TRUE, 10.00, 12.00, 'Active', DATE '2023-01-01', {META}),
               ('MED002', 'Aspirin', 'NSAID', 'Pain', FALSE, 1.00, 2.00, 'Active', DATE '2023-01-01', {META});
        INSERT INTO silver_db.silver.location VALUES ('Austin', 'TX', 'US', 'South');
        INSERT INTO silver_db.silver.pharmacy VALUES
            ('PHR001', '1', 'Hosp Pharmacy', 'Hospital Pharmacy', 'Austin', 'TX', 'US', {META}),
            ('PHR100', '2', 'Corner Shop', 'Independent', 'Austin', 'TX', 'US', {META});
        INSERT INTO silver_db.silver.hospital_observation VALUES
            ('HOSP01', DATE '2023-01-01', 'PHR001', '3', 'General', 'Teaching', 'Level I', 300, 30, 80.0, 100000, 'Austin', 'TX', 'US', {META});
        INSERT INTO silver_db.silver.sales_profile VALUES
            ('p1', 'Retail', 'Physical Pharmacy', 'Independent', 'Adult', 'Cash', 'Card', 'NONE', FALSE, FALSE, 'Completed', 'Not applicable'),
            ('p2', 'Hospital', 'Physical Pharmacy', 'Hospital Pharmacy', 'Adult', 'Insurer', 'Card', 'NONE', TRUE, FALSE, 'Completed', 'Not applicable');
        INSERT INTO silver_db.silver.demand_status VALUES ('d1', 'Completed', 'Formulary');
    """)
    _add_sales(con, [("S1", "2023-03-01", "p1", "PHR100", None, "MED001", 2, 24.00),
                     ("S2", "2023-03-02", "p2", "PHR001", "HOSP01", "MED002", 5, 10.00)])
    con.execute(f"""INSERT INTO silver_db.silver.hospital_demand VALUES
        ('HOSP01', 'MED001', DATE '2023-03-01', 'HD1', 'PHR001', 'd1', 1, 1, 1,
         100, 110, 100, 95, 0, 10, 90, 90, 1, 15, 14, 3, 95.0, 4.0, 1.0, {META})""")
    con.close()


def _add_sales(con, rows):
    for sale_id, day, profile, pharmacy, hospital, medicine, qty, net in rows:
        con.execute(f"""INSERT INTO silver_db.silver.sales_transaction VALUES
            (?, DATE '{day}', NULL, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
             ?, ?, 0, ?, 0, ?, ?, 0, ?, {META})""",
            [sale_id, profile, pharmacy, hospital, medicine, qty, net, net, net * 0.7, net * 0.3, net / qty])


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    monkeypatch.setenv("PHARMA_DUCKDB_DIR", str(tmp_path))
    for layer in ("silver", "gold"):
        monkeypatch.delenv(f"PHARMA_DUCKDB_{layer.upper()}", raising=False)
    _make_silver(tmp_path / "silver.duckdb")
    return tmp_path


def _gold(path):
    return duckdb.connect(str(path / "gold.duckdb"), read_only=True)


def _run_all():
    load.build_dimensions()
    facts = load.load_facts()
    load.validate()
    load.refresh_summary_tables()
    return facts


def test_first_load_builds_star_schema(warehouse):
    facts = _run_all()
    assert facts["fact_sales_inserted"] == 2
    assert facts["fact_hospital_demand_inserted"] == 1
    with _gold(warehouse) as con:
        # retail sale has no hospital -> -1 member; hospital sale resolves to HOSP01
        keys = dict(con.execute("SELECT SalesTransactionID, HospitalKey FROM fact_sales").fetchall())
        assert keys["S1"] == -1 and keys["S2"] > 0
        assert con.execute("SELECT SalesDateKey FROM fact_sales WHERE SalesTransactionID = 'S1'").fetchone()[0] == 20230301
        assert con.execute("SELECT COUNT(*) FROM dim_date WHERE DateKey > 0").fetchone()[0] == 2557  # 2023-2029
        assert con.execute("SELECT SUM(NetSalesAmountUSD) FROM agg_sales_month").fetchone()[0] == 34


def test_rerun_inserts_nothing(warehouse):
    _run_all()
    facts = _run_all()
    assert facts["fact_sales_inserted"] == 0
    assert facts["fact_hospital_demand_inserted"] == 0


def test_price_change_creates_scd2_version(warehouse):
    _run_all()
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{warehouse / 'silver.duckdb'}' AS silver_db")
    con.execute(f"""INSERT INTO silver_db.silver.medicine ("MedicineID", "GenericName", "TherapeuticClass",
            "DiseaseCategory", "ColdChainFlag", "WholesalePriceUSD", "RecommendedRetailPriceUSD", "ProductStatus",
            "EffectiveFromDate", _source_ods_row_id, _source_batch_id, _source_file, _source_row_number, _source_ingested_at)
        VALUES ('MED001', 'Insulin', 'Insulin', 'Diabetes', TRUE, 11.00, 13.00, 'Active', DATE '2026-01-01', {META})""")
    _add_sales(con, [("S3", "2026-01-15", "p1", "PHR100", None, "MED001", 1, 13.00)])
    con.close()

    facts = _run_all()
    assert facts["fact_sales_inserted"] == 1
    with _gold(warehouse) as con:
        versions = con.execute("""SELECT MedicineKey, WholesalePriceUSD, EffectiveToDate, IsCurrent
            FROM dim_medicine WHERE MedicineID = 'MED001' ORDER BY EffectiveFromDate""").fetchall()
        assert len(versions) == 2
        old, new = versions
        assert old[2] == date(2025, 12, 31) and old[3] is False
        assert new[2] == date(9999, 12, 31) and new[3] is True
        sale_keys = dict(con.execute(
            "SELECT SalesTransactionID, MedicineKey FROM fact_sales WHERE SalesTransactionID IN ('S1', 'S3')").fetchall())
        assert sale_keys["S1"] == old[0]   # old sale keeps the old price version
        assert sale_keys["S3"] == new[0]   # new sale points at the new version


def test_queries_return_rows(warehouse):
    _run_all()
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{warehouse / 'gold.duckdb'}' AS gold (READ_ONLY)")
    for path in sorted((REPO / "sql/gold/sdi/queries").glob("*.sql")):
        assert con.execute(path.read_text()).fetchall(), path.name


def test_powerbi_parquet_export(warehouse, monkeypatch):
    monkeypatch.setenv("PHARMA_POWERBI_DIR", str(warehouse / "powerbi"))
    _run_all()  # also (re)creates the gold.powerbi views
    result = load.export_for_powerbi()
    assert result["powerbi_copy"] == "copied" and result["rows"]["Sales"] == 2
    expected = sorted(f"{v}.parquet" for v in load.POWERBI_VIEWS)
    for folder in (warehouse / "parquet" / "sdi", warehouse / "powerbi" / "sdi"):  # repo copy + Power BI copy
        assert sorted(f.name for f in folder.iterdir()) == expected
    # the quoted view name works too ("Date" is a type name in DuckDB)
    con = duckdb.connect()
    date_file = warehouse / "powerbi" / "sdi" / "Date.parquet"
    assert con.execute(f"SELECT COUNT(*) FROM '{date_file}'").fetchone()[0] == result["rows"]["Date"] > 0
