"""Entry point for starting the web API."""
from pathlib import Path
from dotenv import load_dotenv
import uvicorn

from src.config.loader import CONFIG
from src.logging.setup import configure_logging
from src.web.app import create_app


def main() -> None:
    # Load .env from backend directory
    env_path = Path(__file__).parent / ".env"
    load_dotenv(env_path)
    # Use the global CONFIG instance (already loaded as AppConfig Pydantic model)
    configure_logging(CONFIG)
    app = create_app(CONFIG)
    uvicorn.run(
        app, 
        host=CONFIG.app.host, 
        port=CONFIG.app.port
    )


if __name__ == "__main__":
    main()
