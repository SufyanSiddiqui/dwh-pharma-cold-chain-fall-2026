import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

from pharma_dwh.ingestion.watcher.runner import MAX_SERVER_ERROR_CYCLES, BatchWatcher


class BatchWatcherTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.landing = self.root / "landing"
        self.archive = self.root / "archive"
        self.rejected = self.root / "rejected"
        for directory in (self.landing, self.archive, self.rejected):
            directory.mkdir()
        self.workbook = self.landing / "05_pharmacy_sales_data_2026-01.xlsx"
        self.workbook.write_bytes(b"test workbook")
        self.watcher = BatchWatcher()

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch.object(BatchWatcher, "_wait_until_stable")
    @patch("pharma_dwh.ingestion.watcher.runner.requests.post")
    def test_archives_api_success(self, post, _wait):
        post.return_value.status_code = 200
        post.return_value.text = '{"status":"succeeded"}'

        self.watcher._process(
            self.workbook,
            self.landing,
            self.archive,
            self.rejected,
            "http://ingestion-api:8000/ingest",
        )

        self.assertFalse(self.workbook.exists())
        self.assertTrue((self.archive / self.workbook.name).exists())
        post.assert_called_once()

    @patch.object(BatchWatcher, "_wait_until_stable")
    @patch("pharma_dwh.ingestion.watcher.runner.requests.post")
    def test_rejects_client_error_without_retry(self, post, _wait):
        post.return_value.status_code = 422
        post.return_value.text = '{"detail":"invalid workbook"}'

        self.watcher._process(
            self.workbook,
            self.landing,
            self.archive,
            self.rejected,
            "http://ingestion-api:8000/ingest",
        )

        self.assertFalse(self.workbook.exists())
        self.assertTrue((self.rejected / self.workbook.name).exists())
        post.assert_called_once()

    @patch.object(BatchWatcher, "_wait_until_stable")
    @patch.object(BatchWatcher, "_retry_later")
    @patch("pharma_dwh.ingestion.watcher.runner.time.sleep")
    @patch("pharma_dwh.ingestion.watcher.runner.requests.post")
    def test_keeps_file_and_schedules_retry_on_network_failure(
        self, post, sleep, retry, _wait
    ):
        post.side_effect = requests.ConnectionError("offline")

        self.watcher._process(
            self.workbook,
            self.landing,
            self.archive,
            self.rejected,
            "http://ingestion-api:8000/ingest",
        )

        self.assertTrue(self.workbook.exists())
        retry.assert_called_once_with(self.workbook)
        self.assertEqual(post.call_count, 5)
        self.assertEqual(sleep.call_count, 4)

    @patch.object(BatchWatcher, "_wait_until_stable")
    @patch.object(BatchWatcher, "_retry_later")
    @patch("pharma_dwh.ingestion.watcher.runner.time.sleep")
    @patch("pharma_dwh.ingestion.watcher.runner.requests.post")
    def test_other_client_errors_are_retried_not_rejected(
        self, post, _sleep, retry, _wait
    ):
        post.return_value.status_code = 404
        post.return_value.text = "not found"

        self.watcher._process(
            self.workbook,
            self.landing,
            self.archive,
            self.rejected,
            "http://ingestion-api:8000/ingest",
        )

        self.assertTrue(self.workbook.exists())
        retry.assert_called_once_with(self.workbook)

    @patch.object(BatchWatcher, "_wait_until_stable")
    @patch.object(BatchWatcher, "_retry_later")
    @patch("pharma_dwh.ingestion.watcher.runner.time.sleep")
    @patch("pharma_dwh.ingestion.watcher.runner.requests.post")
    def test_file_the_api_keeps_failing_on_is_rejected_after_many_rounds(
        self, post, _sleep, retry, _wait
    ):
        post.return_value.status_code = 500
        post.return_value.text = "boom"

        for _ in range(MAX_SERVER_ERROR_CYCLES):
            self.watcher._process(
                self.workbook,
                self.landing,
                self.archive,
                self.rejected,
                "http://ingestion-api:8000/ingest",
            )

        self.assertFalse(self.workbook.exists())
        self.assertTrue((self.rejected / self.workbook.name).exists())
        self.assertEqual(retry.call_count, MAX_SERVER_ERROR_CYCLES - 1)


if __name__ == "__main__":
    unittest.main()
