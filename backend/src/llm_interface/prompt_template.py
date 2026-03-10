"""Prompt template manager for loading YAML-based LLM prompt configurations.

This module provides `PromptTemplateManager`, which loads all YAML files from a
configuration directory and exposes utility methods to fetch prompts,
render templates, and read generation parameters.
"""

from __future__ import annotations

import logging
from importlib import import_module
from pathlib import Path
from typing import Any, Dict, Optional, Union


class PromptTemplateManager:
    """Manager for YAML prompt templates.

    Template files are loaded from `config_dir` and stored in:
    `self.templates = {domain: config_dict}`

    Where:
    - `domain` is inferred from filename stem (e.g. `rf_steganography.yaml` ->
      `rf_steganography`)
    - `config_dict` is the parsed YAML object.
    """

    def __init__(self, config_dir: Optional[str] = None) -> None:
        """Initialize manager and load all YAML templates.

        Args:
            config_dir: Directory containing YAML prompt config files.
                       If None, defaults to backend/config/prompts relative to project root.
        """
        self.logger = logging.getLogger(__name__)
        
        # Resolve path: use provided path or default to backend/config/prompts
        if config_dir:
            self.config_dir = Path(config_dir)
        else:
            # Calculate absolute path from project root
            current_file = Path(__file__).resolve()
            backend_src = current_file.parent.parent.parent  # src/llm_interface -> backend
            self.config_dir = backend_src / "config" / "prompts"
        
        self.templates: Dict[str, Dict[str, Any]] = {}

        self._yaml = self._load_yaml_module()
        self.load_all_templates()

    def _load_yaml_module(self) -> Any:
        """Load PyYAML module dynamically with clear error message.

        Returns:
            Imported `yaml` module.

        Raises:
            ModuleNotFoundError: If PyYAML is not installed.
        """
        try:
            return import_module("yaml")
        except ModuleNotFoundError as exc:
            raise ModuleNotFoundError(
                "Package 'PyYAML' is required. Install it with: pip install PyYAML"
            ) from exc

    def load_all_templates(self) -> None:
        """Load all `.yaml` / `.yml` files from `config_dir`.

        Parsed templates are saved into `self.templates` with filename stem as key.
        Existing in-memory templates are cleared before loading.
        """
        self.templates.clear()

        if not self.config_dir.exists():
            self.logger.warning("Prompt config directory not found: %s", self.config_dir)
            return

        if not self.config_dir.is_dir():
            self.logger.error("Prompt config path is not a directory: %s", self.config_dir)
            return

        yaml_files = sorted(
            [*self.config_dir.glob("*.yaml"), *self.config_dir.glob("*.yml")]
        )

        if not yaml_files:
            self.logger.warning("No YAML prompt files found in: %s", self.config_dir)
            return

        for file_path in yaml_files:
            domain = file_path.stem
            try:
                content = file_path.read_text(encoding="utf-8")
                parsed = self._yaml.safe_load(content) or {}

                if not isinstance(parsed, dict):
                    self.logger.warning(
                        "Skipped non-dict YAML root in file: %s", file_path
                    )
                    continue

                self.templates[domain] = parsed
                self.logger.info("Loaded prompt template domain: %s", domain)
            except Exception as exc:
                self.logger.exception(
                    "Failed to load prompt file %s: %s", file_path, exc
                )

    def get_system_prompt(self, domain: str = "rf_steganography") -> str:
        """Get system prompt text for a domain.

        Args:
            domain: Prompt domain key.

        Returns:
            System prompt string. Returns empty string if not found.
        """
        domain_config = self.templates.get(domain, {})
        system_prompt = domain_config.get("system_prompt", "")
        return str(system_prompt) if system_prompt is not None else ""

    def get_prompt_template(self, domain: str, task: str) -> Dict[str, Any]:
        """Get prompt template configuration for a specific task.

        Args:
            domain: Prompt domain key.
            task: Task name under `prompts`.

        Returns:
            Task config dict. Returns empty dict if not found.
        """
        domain_config = self.templates.get(domain, {})
        prompts = domain_config.get("prompts", {})
        if not isinstance(prompts, dict):
            return {}

        template_config = prompts.get(task, {})
        return template_config if isinstance(template_config, dict) else {}

    def render_prompt(self, template: str, **kwargs: Any) -> str:
        """Render prompt with `str.format()`.

        Args:
            template: Prompt template string with placeholders.
            **kwargs: Values used to render placeholders.

        Returns:
            Rendered prompt string.

        Raises:
            ValueError: If required placeholder values are missing.
        """
        try:
            return template.format(**kwargs)
        except KeyError as exc:
            missing_key = exc.args[0] if exc.args else "unknown"
            raise ValueError(
                f"Missing template variable: {missing_key}"
            ) from exc

    def get_prompt_config(self, domain: str, task: str) -> Dict[str, Any]:
        """Get generation config for a task.

        Returned keys include:
        - `temperature`
        - `max_tokens`
        - `model`

        Args:
            domain: Prompt domain key.
            task: Task name under `prompts`.

        Returns:
            A config dict with default fallbacks when fields are missing.
        """
        task_config = self.get_prompt_template(domain, task)

        return {
            "temperature": float(task_config.get("temperature", 0.3)),
            "max_tokens": int(task_config.get("max_tokens", 2000)),
            "model": str(task_config.get("model", "deepseek-r1:14b")),
        }
