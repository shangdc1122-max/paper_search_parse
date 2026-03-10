"""CLI entrypoints for uv scripts."""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
import uvicorn

from src.config.loader import load_config
from src.logging.setup import configure_logging
from src.web.app import create_app
from src.services.ingest_service import IngestService
from src.database.connection import init_db


def app() -> None:
    """Start the web API server."""
    load_dotenv()
    config = load_config()
    configure_logging(config)
    application = create_app(config)
    uvicorn.run(
        application,
        host=config["app"].get("host", "0.0.0.0"),
        port=int(config["app"].get("port", 8000)),
    )


def worker() -> None:
    """Run one ingestion cycle (manual trigger)."""
    load_dotenv()
    config = load_config()
    configure_logging(config)
    ingest_service = IngestService(config)
    stats = ingest_service.run_once()
    
    # Print statistics
    print("\n" + "="*60)
    print("📊 INGESTION STATISTICS")
    print("="*60)
    print(f"Papers scraped:      {stats['scraped']}")
    print(f"Papers validated:    {stats['validated']}")
    print(f"New in database:     {stats['new_in_db']}")
    print(f"Indexed in vectors:  {stats['indexed']}")
    print("="*60 + "\n")


def init_db_cmd() -> None:
    """Initialize database tables."""
    init_db()
