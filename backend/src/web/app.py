"""FastAPI application factory."""
from typing import Union, Dict, Any
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from src.config.schemas import AppConfig
from src.database.connection import init_db
from src.web.routes import register_routes
from src.scheduler import GLOBAL_SCHEDULER


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown events."""
    # Startup: Start the scheduler
    logger.info("Starting paper scheduler...")
    try:
        GLOBAL_SCHEDULER.start()
        logger.success("Paper scheduler started successfully")
    except Exception as e:
        logger.error(f"Failed to start scheduler: {e}")
    
    yield
    
    # Shutdown: Stop the scheduler
    logger.info("Stopping paper scheduler...")
    try:
        GLOBAL_SCHEDULER.stop()
        logger.success("Paper scheduler stopped successfully")
    except Exception as e:
        logger.error(f"Failed to stop scheduler: {e}")


def create_app(config: Union[Dict[str, Any], AppConfig]) -> FastAPI:
    # Initialize database tables
    logger.info("Initializing database tables...")
    init_db()
    logger.info("Database tables initialized successfully")
    
    # Support both dict and Pydantic model
    if isinstance(config, AppConfig):
        title = "Real-Time-Reviewer"
    else:
        title = config.get("app", {}).get("title", "Real-Time-Reviewer")
    
    app = FastAPI(title=title, lifespan=lifespan)
    
    # Enable CORS for frontend
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",  # Vite default port
            "http://localhost:3000",  # Alternative frontend port
            "http://127.0.0.1:5173",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    register_routes(app)
    return app
