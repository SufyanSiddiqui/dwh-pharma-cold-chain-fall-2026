import numpy as np
import pandas as pd
import pytest

from pharma_dwh.common.config import get_settings
from pharma_dwh.generator import generate as g
from pharma_dwh.generator.schemas import HOSPITAL_COLUMNS, MASTER_COLUMNS, SALES_COLUMNS

SOURCE = get_settings().source_dir
pytestmark = pytest.mark.skipif(not (SOURCE / "05_pharmacy_sales_data.csv").exists(), reason="no source data")


@pytest.fixture(scope="module")
def period_data():
    rng = np.random.default_rng([1, 0])
    master, prices = g.make_master("2026-01", rng)
    sales = g.make_sales("2026-01", 0, prices, rng, 2000)
    demand = g.make_hospital_demand("2026-01", 0, rng)
    return master, sales, demand


def test_columns_match_source_csvs():
    for file, columns in [("01_master_data.csv", MASTER_COLUMNS), ("05_pharmacy_sales_data.csv", SALES_COLUMNS),
                          ("06_hospital_demand_data.csv", HOSPITAL_COLUMNS)]:
        assert list(pd.read_csv(SOURCE / file, nrows=0).columns) == columns


def test_sales_dates_and_ids(period_data):
    _, sales, _ = period_data
    assert sales.SalesDate.between("2026-01-01", "2026-01-31").all()
    assert sales.SalesTransactionID.is_unique
    assert (sales.DaysToExpiryAtSale >= 30).all()


def test_sales_money_adds_up(period_data):
    _, sales, _ = period_data
    assert np.allclose(sales.GrossSalesAmountUSD - sales.DiscountAmountUSD, sales.NetSalesAmountUSD, atol=0.011)
    assert np.allclose(sales.NetSalesAmountUSD - sales.CostOfGoodsSoldUSD, sales.GrossMarginUSD, atol=0.011)


def test_sales_use_existing_medicines(period_data):
    _, sales, _ = period_data
    medicines = set(pd.read_csv(SOURCE / "01_master_data.csv").MedicineID)
    assert set(sales.MedicineID) <= medicines


def test_hospital_demand(period_data):
    _, _, demand = period_data
    assert len(demand) == 756
    assert (demand.DemandMonth == "2026-01-01").all()
    assert (demand.ClosingStockPacks >= 0).all()
    assert demand.HospitalDemandRecordID.is_unique


def test_master_has_five_new_versions(period_data):
    master, _, _ = period_data
    assert len(master) == 5
    assert (master.EffectiveFromDate == "2026-01-01").all()


def test_same_seed_same_data():
    a = g.make_master("2026-01", np.random.default_rng([1, 0]))[0]
    b = g.make_master("2026-01", np.random.default_rng([1, 0]))[0]
    assert a.equals(b)


def test_phase2_columns_match_source_csvs():
    from pharma_dwh.generator.schemas import DELIVERY_COLUMNS, MANUFACTURING_COLUMNS, WAREHOUSE_COLUMNS
    for file, columns in [("02_manufacturing_data.csv", MANUFACTURING_COLUMNS),
                          ("03_manufacturer_delivery_data.csv", DELIVERY_COLUMNS),
                          ("04_warehouse_data.csv", WAREHOUSE_COLUMNS)]:
        assert list(pd.read_csv(SOURCE / file, nrows=0).columns) == columns


def test_phase2_replay_is_dated_in_the_period_and_links_up():
    batches, shipments, snapshots = g.make_phase2("2026-01")
    assert snapshots.SnapshotDate.between("2026-01-01", "2026-01-31").all()
    assert shipments.ActualDeliveryDate.between("2026-01-01", "2026-01-31").all()
    assert batches.ActualCompletionDate.between("2026-01-01", "2026-01-31").all()
    assert snapshots.InventorySnapshotID.is_unique and snapshots.WarehouseLotID.str.endswith("-2026").all()
    # DaysToExpiry matches the moved dates
    days = (pd.to_datetime(snapshots.BatchExpiryDate) - pd.to_datetime(snapshots.SnapshotDate)).dt.days
    assert (days == snapshots.DaysToExpiry.astype(int)).all()
    # every tagged batch / shipment a lot points at is replayed in this file or an earlier 2026 month
    tagged = snapshots.InboundShipmentID[snapshots.InboundShipmentID.str.endswith("-2026")]
    assert set(tagged) <= set(shipments.ShipmentID)
