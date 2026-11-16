import os
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import make_dsn, parse_dsn

from pharma_dwh.bronze.extract import extract_all
from pharma_dwh.ingestion.ods import connect_ods, source_columns
from pharma_dwh.silver.transform import transform_all


def _master_data() -> dict[str, str | None]:
    return {
        "MedicineID": "ETLTEST-MED",
        "InternalSKU": "ETLTEST-SKU",
        "GTIN14": "00000000000001",
        "GenericName": "Test medicine",
        "FictionalBrandName": "Test brand",
        "DiseaseCategory": "Test",
        "ICD10Category": "Z00",
        "ATCCode": "Z00AA00",
        "TherapeuticClass": "Test class",
        "DosageForm": "Tablet",
        "Strength": "1 mg",
        "RouteOfAdministration": "Oral",
        "PackSize": "1",
        "BaseUnitOfMeasure": "pack",
        "PrescriptionClass": "Prescription",
        "ControlledMedicineFlag": "N",
        "ColdChainFlag": "N",
        "StorageMinTempC": "15",
        "StorageMaxTempC": "25",
        "MaxHumidityPct": "65",
        "ShelfLifeMonths": "24",
        "MinimumRemainingShelfLifeDays": "30",
        "PrimarySupplierID": "TEST-SUPPLIER",
        "PrimaryPlantID": "TEST-PLANT",
        "ManufacturingLeadTimeDays": "10",
        "StandardBatchSizePacks": "100",
        "SafetyStockDays": "5",
        "ReorderReviewCycleDays": "7",
        "UnitManufacturingCostUSD": "1.00",
        "WholesalePriceUSD": "2.00",
        "RecommendedRetailPriceUSD": "3.00",
        "ProductStatus": "Active",
        "EffectiveFromDate": "2023-01-01",
        "SourceSystem": "TEST",
    }


def _sales_row(transaction_id: str, price: str) -> dict[str, str | None]:
    return {
        "SalesTransactionID": transaction_id,
        "SalesDate": "2023-01-30",
        "SalesTimestampUTC": "2023-01-30T12:00:00Z",
        "SalesChannel": "Physical Pharmacy",
        "PharmacyID": "ETLTEST-PHR",
        "PharmacyGLN": "0000000000001",
        "PharmacyName": "Test Pharmacy",
        "PharmacyType": "Chain Pharmacy",
        "HospitalID": None,
        "PharmacyCity": "Test City",
        "PharmacyState": "CA",
        "CountryCode": "US",
        "PharmacyOrderID": "ETLTEST-ORDER",
        "PharmacyDeliveryID": "ETLTEST-DELIVERY",
        "PharmacyDeliveryDate": "2023-01-29",
        "DeliveryQuantityPacks": "2",
        "DeliveryOTIFFlag": "Y",
        "WarehouseLotID": "ETLTEST-LOT",
        "SourceWarehouseID": "TEST-WH",
        "ProductionBatchID": "ETLTEST-BATCH",
        "MedicineID": "ETLTEST-MED",
        "GTIN14": "00000000000001",
        "DiseaseCategory": "Test",
        "GenericName": "Test medicine",
        "BatchExpiryDate": "2025-01-01",
        "DaysToExpiryAtSale": "702",
        "QuantitySoldPacks": "2",
        "UnitRetailPriceUSD": price,
        "GrossSalesAmountUSD": "10.00",
        "DiscountAmountUSD": "1.00",
        "NetSalesAmountUSD": "9.00",
        "SalesTaxUSD": "0.54",
        "CostOfGoodsSoldUSD": "5.00",
        "GrossMarginUSD": "4.00",
        "PromotionCode": None,
        "PrescriptionRequiredFlag": "Y",
        "PrescriptionID": "ETLTEST-RX",
        "CustomerSegment": "Test segment",
        "PayerType": "Cash",
        "PaymentMethod": "Cash",
        "EcommerceDeliveryStatus": "Not applicable",
        "ReturnFlag": "N",
        "ReturnedQuantityPacks": "0",
        "SaleStatus": "Completed",
        "SourceSystem": "TEST",
    }


def _demand_row(hospital_id: str, approved: str) -> dict[str, str | None]:
    return {
        "HospitalDemandRecordID": f"ETLTEST-{hospital_id}",
        "DemandMonth": "2023-01-01",
        "HospitalID": hospital_id,
        "HospitalGLN": "0000000000002",
        "HospitalName": "Test Hospital",
        "HospitalType": "Hospital",
        "HospitalPharmacyID": "ETLTEST-PHR",
        "City": "Test City",
        "State": "CA",
        "CountryCode": "US",
        "LicensedBeds": "100",
        "ICUBeds": "10",
        "AverageOccupancyRatePct": "50",
        "TraumaLevel": None,
        "CatchmentPopulation": "10000",
        "MedicineID": "ETLTEST-MED",
        "GTIN14": "00000000000001",
        "GenericName": "Test medicine",
        "DiseaseCategory": "Test",
        "ICD10Category": "Z00",
        "EstimatedDiseaseCases": "10",
        "DiseaseRelatedAdmissions": "5",
        "OutpatientEncounters": "20",
        "ForecastDemandPacks": "10",
        "RequestedQuantityPacks": "100",
        "ApprovedQuantityPacks": approved,
        "ReceivedQuantityPacks": "10",
        "EmergencyRequestQuantityPacks": "0",
        "OpeningStockPacks": "10",
        "DispensedQuantityPacks": "5",
        "ConsumedQuantityPacks": "5",
        "WastageQuantityPacks": "0",
        "ClosingStockPacks": "15",
        "UnfulfilledDemandPacks": "0",
        "StockoutDays": "0",
        "ServiceLevelPct": "100",
        "MedicationRequestStatus": "Completed",
        "FormularyStatus": "Formulary",
        "AverageLeadTimeDays": "10",
        "DemandTrendIndex": "1.0",
        "SourceSystem": "TEST",
    }


@unittest.skipUnless(
    os.environ.get("PHARMA_TEST_PG_DSN"),
    "Set PHARMA_TEST_PG_DSN to an isolated Postgres instance with CREATEDB privilege",
)
class Phase1SqlPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.test_name = f"phase1_etl_test_{uuid.uuid4().hex[:8]}"
        admin_params = parse_dsn(os.environ["PHARMA_TEST_PG_DSN"])
        admin_params["dbname"] = "postgres"
        cls.admin = psycopg2.connect(**admin_params)
        cls.admin.autocommit = True
        with cls.admin.cursor() as cursor:
            cursor.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cls.test_name))
            )

        test_params = parse_dsn(os.environ["PHARMA_TEST_PG_DSN"])
        test_params["dbname"] = cls.test_name
        cls.test_dsn = make_dsn(**test_params)
        cls.temp_dir = Path("/tmp") / cls.test_name
        cls.temp_dir.mkdir()
        cls.bronze_path = cls.temp_dir / "bronze.duckdb"
        cls.silver_path = cls.temp_dir / "silver.duckdb"
        cls.previous_env = {
            key: os.environ.get(key)
            for key in (
                "AIRFLOW_CONN_PHARMA_DWH_PG",
                "PHARMA_DUCKDB_BRONZE",
                "PHARMA_DUCKDB_SILVER",
            )
        }
        os.environ["AIRFLOW_CONN_PHARMA_DWH_PG"] = cls.test_dsn
        os.environ["PHARMA_DUCKDB_BRONZE"] = str(cls.bronze_path)
        os.environ["PHARMA_DUCKDB_SILVER"] = str(cls.silver_path)
        cls._load_fixtures()

    @classmethod
    def _load_fixtures(cls):
        connection = connect_ods("phase1-sql-pipeline-test")
        ods_ddl = Path("/opt/airflow/sql/ods/ddl/01_create_phase1_ods.sql")
        with connection.cursor() as cursor:
            cursor.execute(ods_ddl.read_text(encoding="utf-8"))
        connection.commit()

        tables = {
            "master_data": [_master_data()],
            "pharmacy_sales": [
                _sales_row("ETLTEST-SALE-VALID", "5.00"),
                _sales_row("ETLTEST-SALE-INVALID", "0.00"),
            ],
            "hospital_demand": [
                _demand_row("ETLTEST-HOSP-VALID", "80"),
                _demand_row("ETLTEST-HOSP-INVALID", "101"),
            ],
        }
        now = datetime.now(timezone.utc)
        for table_name, rows in tables.items():
            batch_id = str(uuid.uuid4())
            source_table = f"ods.{table_name}"
            filename = f"{table_name}_test.csv"
            columns = source_columns(connection.cursor(), table_name)
            insert_columns = [
                *columns,
                "_batch_id",
                "_source_file",
                "_ingested_at",
                "_source_row_number",
            ]
            statement = sql.SQL("INSERT INTO ods.{} ({}) VALUES ({})").format(
                sql.Identifier(table_name),
                sql.SQL(", ").join(map(sql.Identifier, insert_columns)),
                sql.SQL(", ").join(sql.Placeholder() for _ in insert_columns),
            )
            with connection.cursor() as cursor:
                for row_number, row in enumerate(rows, start=1):
                    cursor.execute(
                        statement,
                        (
                            *(row.get(column) for column in columns),
                            batch_id,
                            filename,
                            now,
                            row_number,
                        ),
                    )
                cursor.execute(
                    """
                    INSERT INTO observability.batch_load_log (
                        batch_id, source_table, source_file, source_sha256,
                        started_at, finished_at, duration_ms, status,
                        rows_read, rows_loaded
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, 1, 'succeeded', %s, %s)
                    """,
                    (
                        batch_id,
                        source_table,
                        filename,
                        uuid.uuid4().hex * 2,
                        now,
                        now,
                        len(rows),
                        len(rows),
                    ),
                )
            connection.commit()
        connection.close()

    @classmethod
    def tearDownClass(cls):
        for key, value in cls.previous_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        with cls.admin.cursor() as cursor:
            cursor.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(cls.test_name)
                )
            )
        cls.admin.close()
        for path in (cls.bronze_path, cls.silver_path):
            for suffix in ("", ".wal"):
                candidate = Path(f"{path}{suffix}")
                if candidate.is_file():
                    candidate.unlink()
        cls.temp_dir.rmdir()

    def test_extracts_incrementally_and_quarantines_invalid_rows(self):
        self.assertEqual(
            extract_all(),
            {"batches_extracted": 3, "rows_extracted": 5},
        )
        self.assertEqual(
            transform_all(),
            {"batches_processed": 3, "rows_valid": 3, "rows_quarantined": 2},
        )
        self.assertEqual(
            extract_all(),
            {"batches_extracted": 0, "rows_extracted": 0},
        )
        self.assertEqual(
            transform_all(),
            {"batches_processed": 0, "rows_valid": 0, "rows_quarantined": 0},
        )

        silver = duckdb.connect(":memory:")
        silver_path = str(self.silver_path).replace("'", "''")
        silver.execute(f"ATTACH '{silver_path}' AS test_silver (READ_ONLY)")
        try:
            self.assertEqual(
                silver.execute(
                    "SELECT count(*) FROM test_silver.silver.sales_transaction"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                silver.execute(
                    "SELECT count(*) FROM test_silver.silver.hospital_demand"
                ).fetchone()[0],
                1,
            )
            reasons = {
                row[0]
                for row in silver.execute(
                    "SELECT reason_codes FROM test_silver.silver.quarantine_rows"
                ).fetchall()
            }
            self.assertIn("UNIT_RETAIL_PRICE_NOT_POSITIVE", reasons)
            self.assertIn("APPROVED_EXCEEDS_REQUESTED", reasons)
        finally:
            silver.execute("DETACH test_silver")
            silver.close()


if __name__ == "__main__":
    unittest.main()
