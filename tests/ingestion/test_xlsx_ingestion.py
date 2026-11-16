import unittest
from datetime import datetime
from io import BytesIO

from openpyxl import Workbook

from pharma_dwh.ingestion.api.app import WorkbookValidationError, _workbook_rows


def make_workbook(headers, *rows):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(headers)
    for row in rows:
        worksheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return stream


class WorkbookRowsTests(unittest.TestCase):
    def test_converts_xlsx_values_and_preserves_source_row_numbers(self):
        headers = ["GTIN14", "ColdChainFlag", "SalesDate"]
        workbook = make_workbook(
            headers,
            ["00123456789012", True, datetime(2026, 1, 1)],
            [None, None, None],
            ["00987654321098", False, datetime(2026, 1, 2)],
        )

        self.assertEqual(
            list(_workbook_rows(workbook, headers)),
            [
                (1, ("00123456789012", "Y", "2026-01-01")),
                (3, ("00987654321098", "N", "2026-01-02")),
            ],
        )

    def test_rejects_header_mismatch(self):
        workbook = make_workbook(["GTIN14", "WrongColumn"], ["00123456789012", "x"])

        with self.assertRaisesRegex(WorkbookValidationError, "header"):
            list(_workbook_rows(workbook, ["GTIN14", "ColdChainFlag"]))

    def test_rejects_numeric_identifiers_that_may_have_lost_precision(self):
        workbook = make_workbook(["GTIN14"], [12345678901234])

        with self.assertRaisesRegex(WorkbookValidationError, "stored as text"):
            list(_workbook_rows(workbook, ["GTIN14"]))


if __name__ == "__main__":
    unittest.main()
