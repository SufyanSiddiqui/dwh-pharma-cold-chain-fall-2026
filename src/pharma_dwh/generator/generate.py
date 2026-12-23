"""Generate one period (one month) of new source data.

    python -m pharma_dwh.generator.generate 2026-01

Writes six .xlsx files into data/landing/batch/:
  01_master_data_<period>.xlsx      a few price changes (so Dim_Medicine can show SCD2)
  05_pharmacy_sales_data_<period>.xlsx   new sales on existing deliveries (option A: no new lots)
  06_hospital_demand_data_<period>.xlsx  the same month of 2025, scaled up a little
  02/03/04 (Phase 2)                the same month of 2025 replayed one year later (see make_phase2)

The same period and seed always give the same data.
"""
import argparse
import os

import numpy as np
import pandas as pd
from openpyxl import Workbook

from pharma_dwh.common.config import get_settings
from pharma_dwh.generator.schemas import (DELIVERY_COLUMNS, DOMAINS, HOSPITAL_COLUMNS, IOT_COLUMNS, MANUFACTURING_COLUMNS,
                                          MASTER_COLUMNS, SALES_COLUMNS, WAREHOUSE_COLUMNS)

DELIVERY_COLS = [
    "PharmacyID", "PharmacyGLN", "PharmacyName", "PharmacyType", "HospitalID", "PharmacyCity",
    "PharmacyState", "CountryCode", "PharmacyOrderID", "PharmacyDeliveryID", "PharmacyDeliveryDate",
    "DeliveryQuantityPacks", "DeliveryOTIFFlag", "WarehouseLotID", "SourceWarehouseID",
    "ProductionBatchID", "MedicineID", "GTIN14", "DiseaseCategory", "GenericName", "BatchExpiryDate",
]
PROMO_RATE = {"None": 0, "SEASON5": 0.05, "ONLINE10": 0.10, "LOYALTY5": 0.05, "WELLNESS8": 0.08}


def read_csv(name, **kwargs):
    path = get_settings().source_dir / name
    return pd.read_csv(path, dtype=str, keep_default_na=False, **kwargs)


def make_master(period, rng):
    """Return (changed master rows, all medicines with the new prices)."""
    master = read_csv("01_master_data.csv")
    changed = master.sample(5, random_state=int(rng.integers(1_000_000))).copy()
    for col in ["WholesalePriceUSD", "RecommendedRetailPriceUSD"]:
        factor = 1 + rng.uniform(0.02, 0.08, len(changed))
        changed[col] = (changed[col].astype(float) * factor).round(2)
    changed["EffectiveFromDate"] = period + "-01"
    # price lookup for the sales: original prices, overridden by the changed rows
    prices = master.set_index("MedicineID")[["WholesalePriceUSD", "RecommendedRetailPriceUSD", "PrescriptionClass"]].copy()
    price_columns = ["WholesalePriceUSD", "RecommendedRetailPriceUSD"]
    prices[price_columns] = prices[price_columns].astype(float)  # pandas 3 will not put numbers into a text column
    prices.loc[changed.MedicineID, ["WholesalePriceUSD", "RecommendedRetailPriceUSD"]] = (
        changed.set_index("MedicineID")[["WholesalePriceUSD", "RecommendedRetailPriceUSD"]]
    )
    return changed[MASTER_COLUMNS], prices


def make_sales(period, index, prices, rng, n):
    start = pd.Timestamp(period + "-01")
    days = start.days_in_month

    # pick deliveries whose batch is still in date for the whole month
    deliveries = read_csv("05_pharmacy_sales_data.csv", usecols=DELIVERY_COLS)
    deliveries = deliveries.drop_duplicates("PharmacyDeliveryID")
    still_valid = pd.to_datetime(deliveries.BatchExpiryDate) >= start + pd.Timedelta(days=days + 30)
    deliveries = deliveries[still_valid].reset_index(drop=True)
    weight = deliveries.DeliveryQuantityPacks.astype(float)
    pick = rng.choice(len(deliveries), n, p=weight / weight.sum())
    df = deliveries.iloc[pick].reset_index(drop=True)

    # when the sale happened
    sale_day = start + pd.to_timedelta(rng.integers(0, days, n), unit="D")
    stamp = sale_day + pd.to_timedelta(rng.integers(8, 21, n), unit="h")
    stamp += pd.to_timedelta(rng.integers(0, 3600, n), unit="s")
    df["SalesDate"] = sale_day.strftime("%Y-%m-%d")
    df["SalesTimestampUTC"] = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    expiry = pd.to_datetime(df.BatchExpiryDate)
    df["DaysToExpiryAtSale"] = (expiry - sale_day).dt.days

    # channel, customer, payment
    ecommerce = (df.PharmacyType != "Hospital Pharmacy") & (rng.random(n) < 0.22)
    df["SalesChannel"] = np.where(ecommerce, "Ecommerce", "Physical Pharmacy")
    df["SourceSystem"] = np.where(ecommerce, "ECOM_ORDER_PLATFORM", "PHARMACY_POS")
    df["EcommerceDeliveryStatus"] = np.where(
        ecommerce, rng.choice(["Delivered", "Returned to sender"], n, p=[0.75, 0.25]), "Not applicable"
    )
    df["CustomerSegment"] = rng.choice(
        ["General wellness", "Pediatric household", "Senior chronic care", "Adult acute care", "Adult chronic care"], n
    )
    hospital = df.PharmacyType == "Hospital Pharmacy"
    df["PayerType"] = np.where(
        hospital,
        rng.choice(["Government program", "Hospital formulary", "Insurance"], n),
        rng.choice(["Cash", "Government program", "Insurance"], n),
    )
    df["PaymentMethod"] = rng.choice(["Card", "Insurance claim", "Cash", "Digital wallet"], n, p=[0.36, 0.28, 0.28, 0.08])

    # money: gross = qty * price, net = gross - discount, tax 6% of net, cost = qty * wholesale price
    p = prices.loc[df.MedicineID]
    qty = rng.choice([1, 2, 3], n, p=[0.82, 0.17, 0.01])
    promo = rng.choice(list(PROMO_RATE), n, p=[0.84, 0.04, 0.04, 0.04, 0.04])
    price = p.RecommendedRetailPriceUSD.astype(float).to_numpy()
    gross = (qty * price).round(2)
    discount = (gross * pd.Series(promo).map(PROMO_RATE).to_numpy()).round(2)
    net = (gross - discount).round(2)
    cost = (qty * p.WholesalePriceUSD.astype(float).to_numpy()).round(2)
    df["QuantitySoldPacks"] = qty
    df["UnitRetailPriceUSD"] = price
    df["GrossSalesAmountUSD"] = gross
    df["DiscountAmountUSD"] = discount
    df["NetSalesAmountUSD"] = net
    df["SalesTaxUSD"] = (net * 0.06).round(2)
    df["CostOfGoodsSoldUSD"] = cost
    df["GrossMarginUSD"] = (net - cost).round(2)
    df["PromotionCode"] = promo

    # prescriptions and returns
    needs_rx = (p.PrescriptionClass == "Prescription").to_numpy()
    df["PrescriptionRequiredFlag"] = np.where(needs_rx, "Y", "N")
    returned = rng.random(n) < 0.012
    df["ReturnFlag"] = np.where(returned, "Y", "N")
    df["ReturnedQuantityPacks"] = returned.astype(int)
    df["SaleStatus"] = np.where(returned, "Partially returned", "Completed")

    # ids are numbered in time order; each period gets its own block of numbers
    df = df.sort_values("SalesTimestampUTC").reset_index(drop=True)
    number = (index + 1) * 1_000_000 + np.arange(1, n + 1)
    df["SalesTransactionID"] = ["SALE-%09d" % x for x in number]
    df["PrescriptionID"] = ["RX-%09d" % x if flag == "Y" else "" for x, flag in zip(number, df.PrescriptionRequiredFlag)]
    return df[SALES_COLUMNS]


def make_hospital_demand(period, index, rng):
    """Take the same calendar month of 2025 and scale the quantities up a little."""
    history = read_csv("06_hospital_demand_data.csv")
    df = history[history.DemandMonth == "2025-" + period[5:7] + "-01"].copy().reset_index(drop=True)
    n = len(df)
    number_cols = [c for c in HOSPITAL_COLUMNS if c in df.columns and c not in (
        "HospitalGLN", "GTIN14", "HospitalDemandRecordID")]
    for col in number_cols:
        converted = pd.to_numeric(df[col], errors="coerce")
        if converted.notna().all():
            df[col] = converted

    grow = ["EstimatedDiseaseCases", "DiseaseRelatedAdmissions", "OutpatientEncounters", "ForecastDemandPacks",
            "RequestedQuantityPacks", "ApprovedQuantityPacks", "ReceivedQuantityPacks",
            "EmergencyRequestQuantityPacks", "DispensedQuantityPacks", "ConsumedQuantityPacks"]
    factor = rng.uniform(1.0, 1.08, n)
    for col in grow:
        df[col] = (df[col] * factor).round().astype(int)

    # keep the stock rule: closing = opening + received - dispensed - wastage (never below 0)
    closing = df.OpeningStockPacks + df.ReceivedQuantityPacks - df.DispensedQuantityPacks - df.WastageQuantityPacks
    df["ClosingStockPacks"] = closing.clip(lower=0).astype(int)
    short = (-closing).clip(lower=0).astype(int)
    df["UnfulfilledDemandPacks"] = short
    df["StockoutDays"] = (short > 0).astype(int)
    df["MedicationRequestStatus"] = np.where(short > 0, "Partially fulfilled", "Completed")

    df["DemandMonth"] = period + "-01"
    df["HospitalDemandRecordID"] = ["HDEM-%08d" % x for x in (index + 1) * 100_000 + np.arange(1, n + 1)]
    return df[HOSPITAL_COLUMNS]


def make_phase2(period):
    """Replay the same calendar month of 2025, moved forward to the period's year.

    Batches completed, shipments delivered and warehouse snapshots taken in that month are copied
    with every date moved forward and the year added to their IDs (e.g. WHLOT-0000411-2026), so the
    stock, expiry and delivery patterns stay realistic and the files still link to each other.
    A reference to a batch or shipment from before 2025 keeps its original ID (it is already loaded).
    """
    year = int(period[:4])
    years = pd.DateOffset(years=year - 2025)
    tag = f"-{year}"
    source_month = "2025-" + period[5:7]
    batches = read_csv("02_manufacturing_data.csv")
    shipments = read_csv("03_manufacturer_delivery_data.csv")
    snapshots = read_csv("04_warehouse_data.csv")

    # batches and shipments from 2025 on are replayed in their own month, so references to them get the tag
    new_batch = set(batches.ProductionBatchID[batches.ActualCompletionDate >= "2025-01-01"])
    new_order = set(batches.ManufacturingOrderID[batches.ActualCompletionDate >= "2025-01-01"])
    new_shipment = set(shipments.ShipmentID[shipments.ActualDeliveryDate >= "2025-01-01"])

    def retag(df, column, new_ids):
        df[column] = [value + tag if value in new_ids else value for value in df[column]]

    def shift_dates(df, columns):
        for column in columns:
            dates = pd.to_datetime(df[column].replace("", None))
            text_format = "%Y-%m-%dT%H:%M:%SZ" if column.endswith("UTC") else "%Y-%m-%d"
            df[column] = (dates + years).dt.strftime(text_format).fillna("")

    b = batches[batches.ActualCompletionDate.str.startswith(source_month)].copy()
    retag(b, "ManufacturingOrderID", new_order)
    retag(b, "ProductionBatchID", new_batch)
    shift_dates(b, [c for c in MANUFACTURING_COLUMNS if c.endswith("Date") or c.endswith("UTC")])

    sh = shipments[shipments.ActualDeliveryDate.str.startswith(source_month)].copy()
    retag(sh, "ShipmentID", new_shipment)
    retag(sh, "ManufacturingOrderID", new_order)
    retag(sh, "ProductionBatchID", new_batch)
    shift_dates(sh, [c for c in DELIVERY_COLUMNS if c.endswith("Date")])

    w = snapshots[snapshots.SnapshotDate.str.startswith(source_month)].copy()
    w["InventorySnapshotID"] += tag
    w["WarehouseLotID"] += tag   # every replayed lot is a new lot
    retag(w, "InboundShipmentID", new_shipment)
    retag(w, "ProductionBatchID", new_batch)
    shift_dates(w, ["SnapshotDate", "BatchExpiryDate"])
    # recalculated, because a moved expiry can cross a leap day (29 Feb 2028)
    days = (pd.to_datetime(w.BatchExpiryDate) - pd.to_datetime(w.SnapshotDate)).dt.days
    w["DaysToExpiry"] = days.astype(str)
    return b[MANUFACTURING_COLUMNS], sh[DELIVERY_COLUMNS], w[WAREHOUSE_COLUMNS]


def make_phase3(period, replayed_shipments):
    """Replay the IoT readings of the same 2025 month: zone loggers by reading month, shipment
    loggers for the shipments make_phase2 replays (a trip can start the month before)."""
    year = int(period[:4])
    years = pd.DateOffset(years=year - 2025)
    tag = f"-{year}"
    readings = read_csv("07_iot_streaming_data.csv")
    zone = (readings.AssetType == "WarehouseZone") & readings.EventTimestampUTC.str.startswith("2025-" + period[5:7])
    trip = readings.ShipmentID.isin(set(replayed_shipments))
    r = readings[zone | trip].copy()
    r["SensorReadingID"] += tag
    on_trip = r.ShipmentID != ""
    r.loc[on_trip, "ShipmentID"] += tag
    r.loc[on_trip, "DeviceID"] += tag   # one shipment logger per trip
    for column in ("EventTimestampUTC", "IngestionTimestampUTC"):
        r[column] = (pd.to_datetime(r[column]) + years).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return r[IOT_COLUMNS]


def write_xlsx(df, domain, folder, period):
    sheet, columns, numeric = DOMAINS[domain]
    final = folder / f"{sheet}_{period}.xlsx"  # e.g. 05_pharmacy_sales_data_2026-01.xlsx, the name the watcher expects
    temp = folder / f"{sheet}_{period}.xlsx.tmp"  # the watcher ignores .tmp files
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(sheet)
    ws.append(columns)
    df = df[columns].copy()
    for col in numeric:
        df[col] = pd.to_numeric(df[col])
    df = df.astype(object).where(df != "", None)  # empty text -> empty cell
    for row in df.values.tolist():
        ws.append(row)
    wb.save(temp)
    os.replace(temp, final)  # rename only when complete
    return final


def generate(period, force=False):
    s = get_settings()
    if period < s.first_period:
        raise ValueError(f"period must be {s.first_period} or later")
    index = (int(period[:4]) - int(s.first_period[:4])) * 12 + int(period[5:7]) - int(s.first_period[5:7])

    # refuse to run the same period twice
    for folder in (s.landing_batch_dir, s.archive_dir, s.rejected_dir):
        if list(folder.glob(f"*_{period}.xlsx")) and not force:
            raise FileExistsError(f"period {period} already generated (found files in {folder})")

    rng = np.random.default_rng([s.generator_seed, index])
    master_rows, prices = make_master(period, rng)
    sales = make_sales(period, index, prices, rng, s.sales_rows_per_period)
    demand = make_hospital_demand(period, index, rng)
    batches, shipments, snapshots = make_phase2(period)
    source_ids = shipments.ShipmentID.str.removesuffix(f"-{period[:4]}")
    readings = make_phase3(period, source_ids)

    s.landing_batch_dir.mkdir(parents=True, exist_ok=True)
    # parents first, so the watcher loads them before the rows that point at them
    for domain, df in [("master_data", master_rows), ("pharmacy_sales", sales), ("hospital_demand", demand),
                       ("manufacturing_batch", batches), ("shipment_line", shipments),
                       ("warehouse_inventory", snapshots), ("iot_reading", readings)]:
        path = write_xlsx(df, domain, s.landing_batch_dir, period)
        print(f"{path.name}: {len(df)} rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("period", help="month to generate, e.g. 2026-01")
    parser.add_argument("--force", action="store_true", help="generate again even if the period exists")
    args = parser.parse_args()
    generate(args.period, args.force)
