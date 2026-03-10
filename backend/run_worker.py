"""Entry point for background ingestion tasks."""
from dotenv import load_dotenv

from src.config.loader import load_config
from src.logging.setup import configure_logging
from src.services.ingest_service import IngestService


def main() -> None:
    load_dotenv()
    config = load_config()
    configure_logging(config)
    ingest_service = IngestService(config)
    ingest_service.run_once()


if __name__ == "__main__":
    main()
