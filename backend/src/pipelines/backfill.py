"""Historical backfill pipeline."""
from src.services.ingest_service import IngestService


def run(config: dict) -> None:
    """Run a one-time historical backfill."""
    IngestService(config).run_once()
