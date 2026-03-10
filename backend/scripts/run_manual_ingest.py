"""Manual trigger script for paper ingestion."""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
from src.config.loader import load_config
from src.logging.setup import configure_logging
from src.services.ingest_service import IngestService


def main():
    """Run ingestion manually."""
    load_dotenv()
    config = load_config()
    configure_logging(config)
    
    service = IngestService(config)
    stats = service.run_once()
    
    print("\n" + "="*60)
    print("📊 INGESTION STATISTICS")
    print("="*60)
    print(f"Papers scraped:      {stats['scraped']}")
    print(f"Papers validated:    {stats['validated']}")
    print(f"New in database:     {stats['new_in_db']}")
    print(f"Indexed in vectors:  {stats['indexed']}")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
