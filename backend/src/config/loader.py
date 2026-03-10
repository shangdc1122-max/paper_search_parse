"""Configuration loading and validation utilities."""
import os
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from dotenv import load_dotenv
from loguru import logger
from pydantic import ValidationError

from src.config.schemas import AppConfig, SubscriptionConfig

# Load .env file before any configuration loading
_env_path = Path(__file__).parent.parent.parent / ".env"
if _env_path.exists():
    load_dotenv(_env_path)
    logger.debug(f"Loaded environment variables from {_env_path}")



def _apply_env_overrides(config: Dict[str, Any], prefix: str = "") -> None:
    """Recursively overlay environment variables onto config dict in-place."""
    for key, value in config.items():
        dotted = f"{prefix}{key}" if not prefix else f"{prefix}.{key}"
        if isinstance(value, dict):
            _apply_env_overrides(value, dotted)
        else:
            env_key = dotted.upper().replace(".", "_")
            if env_key in os.environ:
                config[key] = os.environ[env_key]


def _mask_secret(value: Optional[str]) -> str:
    """Mask sensitive string for safe logging."""
    if not value:
        return "None"
    if len(value) <= 8:
        return "****"
    return f"{value[:3]}****{value[-4:]}"


def _default_llm_providers_config() -> Dict[str, Any]:
    """Return minimal safe default llm provider config (modelscope only)."""
    return {
        "default_provider": "modelscope",
        "router": {
            "fallback_order": ["modelscope"],
            "max_retries": 1,
            "timeout_sec": 60,
            "backoff_sec": [1, 2],
            "max_concurrency": 1,
        },
        "providers": {
            "modelscope": {
                "enabled": True,
                "model": "Qwen/Qwen3.5-35B-A3B",
                "api_base": "https://api-inference.modelscope.cn/v1",
                "key_env": "MODELSCOPE_ACCESS_TOKEN",
                "api_key": os.getenv("MODELSCOPE_ACCESS_TOKEN") or os.getenv("MODELSCOPE_API_KEY"),
            }
        },
    }


def load_llm_providers_config(config_path: str = "config/llm_providers.yaml") -> dict:
    """
    Load, validate, and enrich llm providers configuration.

    Requirements implemented:
    1) Validate required schema keys.
    2) Inject API keys from environment variables.
    3) Mask sensitive keys in logs.
    4) Fallback to default (ollama only) if file not found.

    Args:
        config_path: Relative or absolute path to llm_providers.yaml

    Returns:
        Dict config ready for router/provider initialization.
    """
    config_paths = [
        Path(config_path),
        Path(__file__).parent.parent.parent / "config" / "llm_providers.yaml",
    ]

    config_file: Optional[Path] = None
    for path in config_paths:
        if path.exists():
            config_file = path
            break

    if config_file is None:
        logger.warning(
            "LLM providers config not found. Using default modelscope-only config. Searched: {}",
            [str(p) for p in config_paths],
        )
        return _default_llm_providers_config()

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

        if not isinstance(raw, dict):
            raise ValueError("llm_providers.yaml must be a mapping object")

        # Required top-level keys
        required_top = ["default_provider", "router", "providers"]
        for key in required_top:
            if key not in raw:
                raise ValueError(f"Missing required key in llm provider config: {key}")

        # Required router keys
        router_required = [
            "fallback_order",
            "max_retries",
            "timeout_sec",
            "backoff_sec",
            "max_concurrency",
        ]
        router_cfg = raw.get("router", {})
        if not isinstance(router_cfg, dict):
            raise ValueError("router must be a mapping object")
        for key in router_required:
            if key not in router_cfg:
                raise ValueError(f"Missing required router key: {key}")

        providers_cfg = raw.get("providers", {})
        if not isinstance(providers_cfg, dict) or not providers_cfg:
            raise ValueError("providers must be a non-empty mapping")

        # Validate provider-level required fields and inject env keys
        required_provider_fields = ["enabled", "model", "api_base", "key_env"]
        for provider_name, provider in providers_cfg.items():
            if not isinstance(provider, dict):
                raise ValueError(f"Provider '{provider_name}' must be a mapping")

            for field in required_provider_fields:
                if field not in provider:
                    raise ValueError(
                        f"Provider '{provider_name}' missing required field: {field}"
                    )

            key_env = provider.get("key_env")
            is_enabled = bool(provider.get("enabled", False))
            api_key = os.getenv(key_env) if (is_enabled and key_env) else None
            provider["api_key"] = api_key

            logger.debug(
                "LLM provider loaded | provider={} | enabled={} | model={} | api_base={} | key_env={} | api_key={}",
                provider_name,
                provider.get("enabled"),
                provider.get("model"),
                provider.get("api_base"),
                key_env,
                _mask_secret(api_key),
            )

        # Keep config immutable for callers by returning a copy
        cfg = deepcopy(raw)
        logger.info("Loaded LLM providers config from {}", str(config_file))
        return cfg

    except Exception as e:
        logger.error(
            "Failed loading llm providers config from {}: {}. Falling back to default modelscope-only config.",
            str(config_file),
            e,
        )
        return _default_llm_providers_config()


def load_config(config_path: str = "config/config.yaml") -> AppConfig:
    """
    Load and validate application configuration from YAML file.
    
    Args:
        config_path: Path to the configuration YAML file (relative or absolute)
        
    Returns:
        AppConfig: Validated configuration object
        
    Raises:
        FileNotFoundError: If the configuration file does not exist
        yaml.YAMLError: If the YAML file is malformed
        ValidationError: If the configuration fails validation
        
    Example:
        >>> config = load_config("config/config.yaml")
        >>> print(config.app.port)
        8000
    """
    # Try multiple paths for backward compatibility
    config_paths = [
        Path(config_path),
        Path(__file__).parent / "config.yaml",
        Path(__file__).parent.parent.parent / "config" / "config.yaml",
    ]
    
    config_file = None
    for path in config_paths:
        if path.exists():
            config_file = path
            break
    
    # Check if file exists
    if config_file is None:
        error_msg = f"Configuration file not found. Searched paths: {[str(p) for p in config_paths]}"
        logger.error(error_msg)
        raise FileNotFoundError(error_msg)
    
    try:
        # Read YAML file
        logger.info(f"Loading configuration from: {config_file}")
        with open(config_file, 'r', encoding='utf-8') as f:
            raw_config = yaml.safe_load(f)
        
        if raw_config is None:
            raise ValueError("Configuration file is empty")
        
        # Apply environment variable overrides
        _apply_env_overrides(raw_config)
        
        # Validate with Pydantic model
        config = AppConfig(**raw_config)
        
        logger.success(
            f"Configuration loaded successfully: "
            f"{len(config.subscriptions)} subscriptions, "
            f"{len(config.arxiv.keywords)} default keywords"
        )
        
        return config
        
    except yaml.YAMLError as e:
        error_msg = f"Failed to parse YAML configuration: {e}"
        logger.error(error_msg)
        raise yaml.YAMLError(error_msg) from e
        
    except ValidationError as e:
        logger.error("Configuration validation failed:")
        
        # Print detailed validation errors
        for error in e.errors():
            field_path = " -> ".join(str(loc) for loc in error['loc'])
            error_type = error['type']
            error_msg = error['msg']
            logger.error(f"  • {field_path}: {error_msg} (type: {error_type})")
        
        # Re-raise with context
        raise ValidationError.from_exception_data(
            title="Configuration Validation Error",
            line_errors=e.errors()
        ) from e
        
    except Exception as e:
        logger.error(f"Unexpected error loading configuration: {e}")
        raise


def get_subscription(subscription_id: str) -> Optional[SubscriptionConfig]:
    """
    Retrieve a subscription configuration by ID from the global CONFIG.
    
    Args:
        subscription_id: Unique identifier of the subscription (e.g., "rag-research")
        
    Returns:
        SubscriptionConfig if found, None otherwise
        
    Example:
        >>> subscription = get_subscription("rag-research")
        >>> if subscription:
        ...     print(subscription.name)
        RAG Research
    """
    if not hasattr(CONFIG, 'subscriptions'):
        logger.warning("Global CONFIG not initialized or has no subscriptions")
        return None
    
    for subscription in CONFIG.subscriptions:
        if subscription.id == subscription_id:
            logger.debug(f"Found subscription: {subscription_id}")
            return subscription
    
    logger.debug(f"Subscription not found: {subscription_id}")
    return None


def validate_config_file(config_path: str) -> bool:
    """
    Validate a configuration file without loading it into memory.
    
    Useful for CLI tools, pre-deployment checks, or testing.
    
    Args:
        config_path: Path to the configuration YAML file
        
    Returns:
        True if configuration is valid, False otherwise
        
    Example:
        >>> if validate_config_file("config/config.yaml"):
        ...     print("Configuration is valid")
        ... else:
        ...     print("Configuration has errors")
    """
    try:
        load_config(config_path)
        logger.info(f"Configuration validation passed: {config_path}")
        return True
        
    except (FileNotFoundError, yaml.YAMLError, ValidationError, ValueError) as e:
        logger.error(f"Configuration validation failed: {e}")
        return False
        
    except Exception as e:
        logger.error(f"Unexpected error during validation: {e}")
        return False


# ========================================
# Global Configuration Instance
# ========================================
# Automatically load configuration when this module is imported
# This provides a convenient singleton pattern for accessing config

# Support environment variable override for config path
_DEFAULT_CONFIG_PATH = os.getenv("CONFIG_PATH", "config/config.yaml")

try:
    CONFIG: AppConfig = load_config(_DEFAULT_CONFIG_PATH)
    logger.info("Global CONFIG initialized successfully")
    
except Exception as e:
    logger.critical(
        f"Failed to initialize global CONFIG from {_DEFAULT_CONFIG_PATH}. "
        f"Application may not function correctly. Error: {e}"
    )
    # Create a minimal default config to prevent import errors
    # Applications should check if CONFIG is properly initialized before use
    CONFIG = AppConfig(
        subscriptions=[]
    )
    logger.warning("Using minimal default configuration due to initialization failure")


# ========================================
# Utility Functions
# ========================================

def reload_config() -> AppConfig:
    """
    Reload configuration from disk (useful for hot-reloading in development).
    
    Returns:
        AppConfig: Newly loaded configuration
        
    Example:
        >>> from src.config.loader import reload_config
        >>> new_config = reload_config()
    """
    global CONFIG
    logger.info("Reloading configuration from disk...")
    CONFIG = load_config(_DEFAULT_CONFIG_PATH)
    logger.success("Configuration reloaded successfully")
    return CONFIG


def get_enabled_subscriptions() -> list[SubscriptionConfig]:
    """
    Get all enabled subscriptions from the global CONFIG.
    
    Returns:
        List of enabled SubscriptionConfig objects
        
    Example:
        >>> enabled = get_enabled_subscriptions()
        >>> for sub in enabled:
        ...     print(f"{sub.name} - {sub.schedule.frequency}")
    """
    if not hasattr(CONFIG, 'subscriptions'):
        logger.warning("Global CONFIG has no subscriptions")
        return []
    
    enabled = [sub for sub in CONFIG.subscriptions if sub.enabled]
    logger.debug(f"Found {len(enabled)} enabled subscriptions out of {len(CONFIG.subscriptions)} total")
    return enabled


def get_subscription_by_name(name: str) -> Optional[SubscriptionConfig]:
    """
    Retrieve a subscription configuration by name (case-insensitive).
    
    Args:
        name: Display name of the subscription
        
    Returns:
        SubscriptionConfig if found, None otherwise
        
    Example:
        >>> subscription = get_subscription_by_name("RAG Research")
        >>> if subscription:
        ...     print(subscription.id)
        rag-research
    """
    if not hasattr(CONFIG, 'subscriptions'):
        logger.warning("Global CONFIG not initialized or has no subscriptions")
        return None
    
    name_lower = name.lower()
    for subscription in CONFIG.subscriptions:
        if subscription.name.lower() == name_lower:
            logger.debug(f"Found subscription by name: {name}")
            return subscription
    
    logger.debug(f"Subscription not found by name: {name}")
    return None


