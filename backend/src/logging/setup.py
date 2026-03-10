"""Logging configuration using loguru."""
import os
from pathlib import Path
from typing import Any, Dict, Union

from loguru import logger

from src.config.schemas import AppConfig


_DEF_FORMAT = "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}"


def configure_logging(config: Union[Dict[str, Any], AppConfig]) -> None:
    """Configure loguru sinks based on config dict or AppConfig model."""
    # Support both dict and Pydantic model
    if isinstance(config, AppConfig):
        level = config.logging.level
        json_output = config.logging.json
        log_file = config.logging.file
    else:
        logging_cfg = config.get("logging", {})
        level = logging_cfg.get("level", "INFO")
        json_output = bool(logging_cfg.get("json", False))
        log_file = logging_cfg.get("file")

    logger.remove()
    logger.add(lambda msg: print(msg, end=""), level=level, serialize=json_output, format=None if json_output else _DEF_FORMAT)

    if log_file:
        log_path = Path(log_file)
        os.makedirs(log_path.parent, exist_ok=True)
        logger.add(log_path, level=level, serialize=json_output, format=None if json_output else _DEF_FORMAT, rotation="10 MB", retention="10 days")

