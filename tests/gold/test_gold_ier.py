"""Gold IER (Phase 2) load on a tiny Silver database (no Docker, no Postgres)."""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from pharma_dwh.gold.inventory import load as ier
from pharma_dwh.gold.sdi import load as sdi
from pharma_dwh.silver.transform import rebuild_derived

REPO = Path(__file__).resolve().parents[2]
LINEAGE = "_source_ods_row_id, _source_batch_id, _source_file, _source_row_number, _source_ingested_at"


def _meta(batch="b1"):
    return f"1, '{batch}', 'f.xlsx', 1, now()"


def _make_silver(path: Path) -> None:
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{path}' AS silver_db")
    for name in ("01_create_phase1_silver.sql", "02_create_phase2_silver.sql"):
        con.execute((REPO / "sql/silver/ddl" / name).read_text())
    con.execute(f"""
        INSERT INTO silver_db.silver.medicine ("MedicineID", "GenericName", "TherapeuticClass", "DiseaseCategory",
            "ColdChainFlag", "UnitManufacturingCostUSD", "WholesalePriceUSD", "ProductStatus", "SafetyStockDays",
            "ManufacturingLeadTimeDays", "ReorderReviewCycleDays", "EffectiveFromDate", {LINEAGE})
        VALUES ('MED001', 'Insulin', 'Insulin', 'Diabetes', TRUE, 2.00, 5.00, 'Active', 10, 20, 7,
                DATE '2023-01-01', {_meta()});
        INSERT INTO silver_db.silver.location VALUES ('Austin', 'TX', 'US', 'South');
        INSERT INTO silver_db.silver.warehouse VALUES ('WH001', '1', 'Austin DC', 'Austin', 'TX', 'US', 1000);
        INSERT INTO silver_db.silver.plant VALUES ('PLT01', '2', 'Plant One');
        INSERT INTO silver_db.silver.batch_quality VALUES ('q1', 'Released', 'Passed', FALSE, 'Normal');
        INSERT INTO silver_db.silver.shipment_profile VALUES ('s1', 'Truck', TRUE, TRUE, TRUE, TRUE, FALSE);
        INSERT INTO silver_db.silver.manufacturing_batch ("ManufacturingOrderID", "ProductionBatchID", "MedicineID",
            "PlantID", "BatchQualityHash", "ActualCompletionDate", "ExpiryDate", "PlannedQuantityPacks",
            "ActualQuantityPacks", "ReleasedQuantityPacks", "RejectedQuantityPacks", "TotalManufacturingCostUSD", {LINEAGE})
        VALUES ('MO1', 'BATCH1', 'MED001', 'PLT01', 'q1', DATE '2024-01-01', DATE '2026-01-01',
                100, 100, 100, 0, 200.00, {_meta()});
        INSERT INTO silver_db.silver.shipment_line ("ShipmentID", "ShipmentLineNumber", "ProductionBatchID",
            "MedicineID", "OriginPlantID", "DestinationWarehouseID", "ShipmentProfileHash", "DispatchDate",
            "ActualDeliveryDate", "ShippedQuantityPacks", "ReceivedQuantityPacks", "DamagedQuantityPacks",
            "ShortQuantityPacks", {LINEAGE})
        VALUES ('SH1', 1, 'BATCH1', 'MED001', 'PLT01', 'WH001', 's1', DATE '2024-01-02', DATE '2024-01-03',
                100, 98, 2, 0, {_meta()});
    """)
    for snapshot_id, day, opening, shipped, closing in (("INV1", "2024-01-03", 0, 0, 98),
                                                         ("INV2", "2024-01-04", 98, 8, 90)):
        con.execute(f"""
            INSERT INTO silver_db.silver.warehouse_inventory BY NAME
            SELECT '{snapshot_id}' AS InventorySnapshotID, DATE '{day}' AS SnapshotDate, 'LOT1' AS WarehouseLotID,
                   'SH1' AS InboundShipmentID, 1 AS InboundShipmentLineNumber, 'BATCH1' AS ProductionBatchID,
                   'MED001' AS MedicineID, 'WH001' AS WarehouseID, DATE '2026-01-01' AS BatchExpiryDate,
                   700 AS DaysToExpiry, '>90 Days Safe' AS ExpiryRiskBucket, 'Available' AS InventoryStatus,
                   {opening} AS OpeningQuantityPacks, 0 AS ReceivedQuantityPacks, 0 AS PutawayQuantityPacks,
                   0 AS QuarantineQuantityPacks, {closing} AS AvailableQuantityPacks, 0 AS ReservedQuantityPacks,
                   0 AS PickedQuantityPacks, {shipped} AS ShippedQuantityPacks, 0 AS TransferInQuantityPacks,
                   0 AS TransferOutQuantityPacks, 0 AS DamagedQuantityPacks, 0 AS ExpiredQuantityPacks,
                   0 AS AdjustmentQuantityPacks, {closing} AS ClosingQuantityPacks, FALSE AS StockoutFlag,
                   FALSE AS NearExpiryFlag, TRUE AS FEFOComplianceFlag,
                   1 AS _source_ods_row_id, 'b1' AS _source_batch_id, 'f.xlsx' AS _source_file,
                   1 AS _source_row_number, now() AS _source_ingested_at""")
    rebuild_derived(con)
    con.close()


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    monkeypatch.setenv("PHARMA_DUCKDB_DIR", str(tmp_path))
    for layer in ("silver", "gold"):
        monkeypatch.delenv(f"PHARMA_DUCKDB_{layer.upper()}", raising=False)
    _make_silver(tmp_path / "silver.duckdb")
    return tmp_path


def _run_all():
    sdi.build_dimensions()
    sdi.load_facts()
    sdi.validate()
    ier.build_dimensions()
    facts = ier.load_facts()
    ier.validate()
    ier.refresh_summary_tables()
    return facts


def _gold(path):
    return duckdb.connect(str(path / "gold.duckdb"), read_only=True)


def test_first_load_builds_star_schema(warehouse):
    facts = _run_all()
    assert facts["fact_warehouse_inventory_inserted"] == 2
    assert facts["fact_manufacturing_batch_inserted"] == 1
    assert facts["fact_manufacturer_delivery_inserted"] == 1
    with _gold(warehouse) as con:
        row = con.execute("""SELECT LotReceiptDateKey, SafetyStockPacks, ReorderPointPacks, MaxStockPacks, DaysOfSupply
                             FROM fact_warehouse_inventory WHERE InventorySnapshotID = 'INV2'""").fetchone()
        # lot first seen on 2024-01-03; avg demand = 8 packs over 2 days = 4/day
        assert row == (20240103, 40, 120, 148, 22.5)
        assert con.execute("SELECT SafetyStockDays FROM dim_medicine WHERE MedicineID = 'MED001'").fetchone()[0] == 10
        assert con.execute("""SELECT Region FROM dim_warehouse JOIN dim_location USING (LocationKey)
                              WHERE WarehouseID = 'WH001'""").fetchone()[0] == "South"


def test_rerun_inserts_nothing(warehouse):
    _run_all()
    facts = _run_all()
    assert all(facts[f"{t}_inserted"] == 0 for t in ier.FACTS)


def test_manufacturing_order_is_updated_by_a_newer_file(warehouse):
    _run_all()
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{warehouse / 'silver.duckdb'}' AS silver_db")
    con.execute("""UPDATE silver_db.silver.manufacturing_batch
                   SET "ReleasedQuantityPacks" = 90, "RejectedQuantityPacks" = 10, "_source_batch_id" = 'b2'""")
    con.close()
    _run_all()
    with _gold(warehouse) as con:
        assert con.execute("SELECT COUNT(*), MAX(ReleasedQuantityPacks) FROM fact_manufacturing_batch").fetchone() == (1, 90)


def test_queries_return_rows(warehouse):
    _run_all()
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{warehouse / 'gold.duckdb'}' AS gold (READ_ONLY)")
    for path in sorted((REPO / "sql/gold/inventory/queries").glob("*.sql")):
        assert con.execute(path.read_text()).fetchall(), path.name


def test_powerbi_views_form_a_star_schema(warehouse):
    _run_all()  # refresh_summary_tables also runs the Power BI checks and fails on any problem
    with _gold(warehouse) as con:
        # every fact row joins every dimension, as the Power BI relationships will
        rows = con.execute("""
            SELECT d.FullDate, w.Region, m.StorageType, s.ExpiryBucket, i.ClosingPacks, i.StockValueUSD
            FROM powerbi.ier_inventory AS i
            JOIN powerbi.ier_date AS d ON d.DateKey = i.SnapshotDateKey
            JOIN powerbi.ier_warehouse AS w USING (WarehouseKey)
            JOIN powerbi.ier_medicine AS m USING (MedicineKey)
            JOIN powerbi.ier_stock_status AS s USING (InventoryStatusKey)
            ORDER BY d.FullDate""").fetchall()
        assert [r[1:] for r in rows] == [("South", "Cold chain", ">90 Days Safe", 98, 196.0),
                                         ("South", "Cold chain", ">90 Days Safe", 90, 180.0)]
        otif = con.execute("""SELECT p.OTIF FROM powerbi.ier_deliveries
                              JOIN powerbi.ier_shipment_profile AS p USING (ShipmentProfileKey)""").fetchall()
        assert otif == [("Yes",)]
        # the date dimension covers both facts: snapshots on 3-4 Jan, delivery on 3 Jan
        assert con.execute("SELECT MIN(DateKey), MAX(DateKey) FROM powerbi.ier_date").fetchone() == (20240103, 20240104)
        # the column-type check reads duckdb_columns(), so it must see the views
        assert con.execute("""SELECT COUNT(DISTINCT table_name) FROM duckdb_columns()
                              WHERE schema_name = 'powerbi' AND starts_with(table_name, 'ier_')""").fetchone()[0] == 7


def test_powerbi_checks_pass_on_an_empty_warehouse(warehouse):
    _run_all()
    con = duckdb.connect(str(warehouse / "gold.duckdb"))
    for table in ier.FACTS:
        con.execute(f"DELETE FROM {table}")
    con.close()
    ier.refresh_summary_tables()  # raises if a check misreads "no data" as a mismatch


def test_powerbi_parquet_export(warehouse, monkeypatch):
    monkeypatch.setenv("PHARMA_POWERBI_DIR", str(warehouse / "powerbi"))
    _run_all()
    first = ier.export_for_powerbi()
    second = ier.export_for_powerbi()  # replaces the files of the first run, as a DAG rerun does
    assert first == second and first["powerbi_copy"] == "copied"
    expected = sorted(f"{v}.parquet" for v in ier.POWERBI_VIEWS)
    for folder in (warehouse / "parquet" / "ier", warehouse / "powerbi" / "ier"):  # repo copy + Power BI copy
        assert sorted(f.name for f in folder.iterdir()) == expected
    con = duckdb.connect()
    inventory = warehouse / "powerbi" / "ier" / "ier_inventory.parquet"
    assert con.execute(f"SELECT COUNT(*) FROM '{inventory}'").fetchone()[0] == 2
    # same columns and types as the view, so the Power BI model needs no change
    first_day = con.execute(f"SELECT StockValueUSD, SnapshotDate FROM '{inventory}' ORDER BY 2").fetchone()
    assert first_day == (196.0, date(2024, 1, 3))
