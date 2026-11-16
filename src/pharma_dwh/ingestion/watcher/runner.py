"""Watch the batch landing folder and deliver workbooks to the ingestion API."""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
from pathlib import Path

import requests
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from pharma_dwh.ingestion.ods import PHASE1_SOURCE_PREFIXES, repository_root

LOGGER = logging.getLogger(__name__)
RETRY_DELAYS_SECONDS = (1, 2, 4, 8, 16)
RETRY_AFTER_SECONDS = 60
MAX_SERVER_ERROR_CYCLES = 10  # a file the API keeps failing on is moved to rejected/ after this many rounds
FILE_STABLE_TIMEOUT_SECONDS = 180
FILE_STABLE_INTERVAL_SECONDS = 1


class BatchWatcher(FileSystemEventHandler):
    def __init__(self) -> None:
        self._queue: queue.Queue[Path] = queue.Queue()
        self._queued: set[Path] = set()
        self._lock = threading.Lock()
        self._server_error_cycles: dict[Path, int] = {}

    def enqueue(self, path: Path) -> None:
        if path.name.startswith(".") or path.suffix.lower() == ".tmp":
            return
        resolved = path.resolve()
        with self._lock:
            if resolved in self._queued:
                return
            self._queued.add(resolved)
        self._queue.put(resolved)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.enqueue(Path(event.src_path))

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.enqueue(Path(event.dest_path))

    def run(self) -> None:
        data_dir = Path(
            os.environ.get("PHARMA_DATA_DIR", repository_root() / "data")
        )
        landing = data_dir / "landing" / "batch"
        archive = data_dir / "archive"
        rejected = data_dir / "rejected"
        for directory in (landing, archive, rejected):
            directory.mkdir(parents=True, exist_ok=True)

        observer = Observer()
        observer.schedule(self, str(landing), recursive=False)
        observer.start()
        for existing in landing.iterdir():
            if existing.is_file():
                self.enqueue(existing)

        api_url = os.environ.get(
            "PHARMA_INGEST_API_URL", "http://ingestion-api:8000/ingest"
        )
        LOGGER.info("Watching %s; posting batches to %s", landing, api_url)
        try:
            while True:
                path = self._queue.get()
                try:
                    self._process(path, landing, archive, rejected, api_url)
                finally:
                    with self._lock:
                        self._queued.discard(path)
                    self._queue.task_done()
        except KeyboardInterrupt:
            LOGGER.info("Stopping batch file watcher")
        finally:
            observer.stop()
            observer.join()

    def _process(
        self,
        path: Path,
        landing: Path,
        archive: Path,
        rejected: Path,
        api_url: str,
    ) -> None:
        if not path.is_file():
            return
        try:
            self._wait_until_stable(path)
            source = self._source_for_file(path)
        except ValueError as error:
            LOGGER.error("Rejecting %s: %s", path.name, error)
            self._move(path, rejected)
            return
        except (OSError, TimeoutError) as error:
            LOGGER.warning("Will retry %s: %s", path.name, error)
            self._retry_later(path)
            return

        got_server_error = False
        for attempt, delay in enumerate(RETRY_DELAYS_SECONDS, start=1):
            try:
                with path.open("rb") as workbook:
                    response = requests.post(
                        api_url,
                        data={"source": source},
                        files={
                            "file": (
                                path.name,
                                workbook,
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            )
                        },
                        timeout=(5, 300),
                    )
            except requests.RequestException as error:
                LOGGER.warning(
                    "API request for %s failed (attempt %s/%s): %s",
                    path.name,
                    attempt,
                    len(RETRY_DELAYS_SECONDS),
                    error,
                )
                if attempt < len(RETRY_DELAYS_SECONDS):
                    time.sleep(delay)
                continue

            if 200 <= response.status_code < 300:
                LOGGER.info(
                    "Ingested %s: %s",
                    path.name,
                    response.text[:500],
                )
                self._server_error_cycles.pop(path, None)
                self._move_or_retry(path, archive)
                return
            # Only 400/422 mean "this file is bad". Other errors (404, 408, 413, 5xx) can be our own
            # setup problem, so they are retried instead of moving good files to rejected/.
            if response.status_code in (400, 422):
                LOGGER.error(
                    "API rejected %s (%s): %s",
                    path.name,
                    response.status_code,
                    response.text[:500],
                )
                self._server_error_cycles.pop(path, None)
                self._move_or_retry(path, rejected)
                return

            got_server_error = True
            LOGGER.warning(
                "API returned %s for %s (attempt %s/%s): %s",
                response.status_code,
                path.name,
                attempt,
                len(RETRY_DELAYS_SECONDS),
                response.text[:500],
            )
            if attempt < len(RETRY_DELAYS_SECONDS):
                time.sleep(delay)

        if got_server_error:
            cycles = self._server_error_cycles.get(path, 0) + 1
            self._server_error_cycles[path] = cycles
            if cycles >= MAX_SERVER_ERROR_CYCLES:
                LOGGER.error("Giving up on %s after %s failed rounds; moving to rejected", path.name, cycles)
                self._server_error_cycles.pop(path, None)
                self._move_or_retry(path, rejected)
                return
        LOGGER.error("Leaving %s in landing after retry attempts", path.name)
        self._retry_later(path)

    @staticmethod
    def _source_for_file(path: Path) -> str:
        if path.suffix.lower() != ".xlsx":
            raise ValueError("only .xlsx workbooks are accepted")
        for source, prefix in PHASE1_SOURCE_PREFIXES.items():
            if path.name.startswith(prefix):
                return source
        raise ValueError(
            "filename must start with one of: "
            + ", ".join(PHASE1_SOURCE_PREFIXES.values())
        )

    @staticmethod
    def _wait_until_stable(path: Path) -> None:
        deadline = time.monotonic() + FILE_STABLE_TIMEOUT_SECONDS
        previous: tuple[int, int] | None = None
        while time.monotonic() < deadline:
            stat = path.stat()
            current = (stat.st_size, stat.st_mtime_ns)
            if stat.st_size > 0 and current == previous:
                return
            previous = current
            time.sleep(FILE_STABLE_INTERVAL_SECONDS)
        raise TimeoutError("file did not finish writing before timeout")

    @staticmethod
    def _move(path: Path, destination: Path) -> None:
        if not path.exists():
            return
        target = destination / path.name
        if target.exists():
            target = destination / (
                f"{path.stem}__{time.time_ns()}{path.suffix}"
            )
        path.replace(target)
        LOGGER.info("Moved %s to %s", path.name, target)

    def _move_or_retry(self, path: Path, destination: Path) -> None:
        try:
            self._move(path, destination)
        except OSError:
            LOGGER.exception("Could not move %s to %s", path, destination)
            self._retry_later(path)

    def _retry_later(self, path: Path) -> None:
        timer = threading.Timer(
            RETRY_AFTER_SECONDS,
            self.enqueue,
            args=(path,),
        )
        timer.daemon = True
        timer.start()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    BatchWatcher().run()


if __name__ == "__main__":
    main()
