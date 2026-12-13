"""Standalone monitoring process: python -m app.worker."""

import signal
from pathlib import Path
from threading import Event

from prometheus_client import start_http_server
from sqlalchemy import text

from app.core.logging import logger
from app.db.session import engine
from app.services.scheduler_service import (
    scheduler,
    start_scheduler,
    stop_scheduler,
)

MONITORING_LOCK_KEY = 2026121301
HEARTBEAT_PATH = Path("/tmp/netpulse-worker-heartbeat")


def run_worker(stop: Event) -> None:
    """Hold one dedicated database connection for worker ownership."""
    HEARTBEAT_PATH.unlink(missing_ok=True)
    with engine.connect() as connection:
        acquired = connection.execute(
            text("SELECT pg_try_advisory_lock(:key)"),
            {"key": MONITORING_LOCK_KEY},
        ).scalar_one()
        connection.commit()

        if not acquired:
            raise RuntimeError("Another monitoring worker already owns the lock")

        try:
            start_scheduler()
            logger.info("Standalone monitoring worker started")

            while not stop.is_set():
                # Detect loss of the connection that owns the advisory lock.
                connection.execute(text("SELECT 1"))
                connection.commit()
                if not scheduler.running:
                    raise RuntimeError("Monitoring scheduler stopped unexpectedly")
                HEARTBEAT_PATH.touch()
                stop.wait(5)
        finally:
            HEARTBEAT_PATH.unlink(missing_ok=True)
            try:
                # Wait for running jobs before releasing worker ownership.
                stop_scheduler()
            finally:
                try:
                    connection.execute(
                        text("SELECT pg_advisory_unlock(:key)"),
                        {"key": MONITORING_LOCK_KEY},
                    )
                    connection.commit()
                except Exception:
                    # Never return a possibly locked connection to the pool.
                    connection.invalidate()
                    logger.exception("Worker lock connection failed during shutdown")
            logger.info("Standalone monitoring worker stopped")


def main() -> None:
    stop = Event()

    def request_stop(signum, frame):
        logger.info("Worker shutdown requested by signal %s", signum)
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    server, thread = start_http_server(9101)
    try:
        run_worker(stop)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
