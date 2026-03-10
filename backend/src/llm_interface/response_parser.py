"""LLM response parser for extracting JSON data from model outputs.

This module provides `ResponseParser`, which attempts to extract JSON objects
from unstructured LLM responses using multiple strategies including regex
matching, bracket-based extraction, and fallback mechanisms.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Optional


class ResponseParser:
    """Parser for extracting and validating JSON from LLM responses.

    Uses multiple extraction strategies and provides safe parsing with fallbacks.
    """

    logger = logging.getLogger(__name__)

    @staticmethod
    def extract_json(response: str) -> Optional[Dict[str, Any]]:
        """Extract JSON from LLM response using multiple strategies.

        Attempts extraction in the following order:
        1. Look for ```json...``` code block
        2. Find outermost { ... } and parse
        3. Return None if all strategies fail

        Args:
            response: LLM output text.

        Returns:
            Parsed JSON dict, or None if extraction fails.
        """
        if not isinstance(response, str):
            return None

        response = response.strip()
        if not response:
            return None

        # Strategy 1: Look for ```json ... ``` code block
        json_dict = ResponseParser._extract_from_code_block(response)
        if json_dict is not None:
            return json_dict

        # Strategy 2: Find outermost { ... } and parse
        json_dict = ResponseParser._extract_from_braces(response)
        if json_dict is not None:
            return json_dict

        # Strategy 3: Return None
        return None

    @staticmethod
    def _extract_from_code_block(response: str) -> Optional[Dict[str, Any]]:
        """Extract JSON from ```json...``` code block.

        Args:
            response: LLM output text.

        Returns:
            Parsed JSON dict, or None if not found or parsing fails.
        """
        # Match ```json\n....\n```
        pattern = r"```(?:json)?\s*\n(.*?)\n```"
        match = re.search(pattern, response, re.DOTALL | re.IGNORECASE)

        if match:
            json_str = match.group(1).strip()
            try:
                return json.loads(json_str)
            except json.JSONDecodeError as exc:
                ResponseParser.logger.debug(
                    "Failed to parse JSON from code block: %s", exc
                )

        return None

    @staticmethod
    def _extract_from_braces(response: str) -> Optional[Dict[str, Any]]:
        """Extract and parse JSON from outermost { ... } braces.

        Finds the first '{' and last '}', then attempts to parse the substring.

        Args:
            response: LLM output text.

        Returns:
            Parsed JSON dict, or None if not found or parsing fails.
        """
        start_idx = response.find("{")
        end_idx = response.rfind("}")

        if start_idx == -1 or end_idx == -1 or start_idx >= end_idx:
            return None

        json_str = response[start_idx : end_idx + 1].strip()

        try:
            return json.loads(json_str)
        except json.JSONDecodeError as exc:
            ResponseParser.logger.debug(
                "Failed to parse JSON from braces: %s", exc
            )

        return None

    @staticmethod
    def safe_parse(
        response: str, default: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Safely parse response with fallback to default value.

        Args:
            response: LLM output text.
            default: Fallback dict if extraction fails. Defaults to {}.

        Returns:
            Extracted JSON dict, or `default` if extraction fails.
        """
        if default is None:
            default = {}

        if not isinstance(response, str):
            ResponseParser.logger.debug(
                "safe_parse: response is not a string, returning default"
            )
            return default

        extracted = ResponseParser.extract_json(response)

        if extracted is not None:
            if isinstance(extracted, dict):
                return extracted
            ResponseParser.logger.debug(
                "safe_parse: extracted JSON is not a dict, returning default"
            )
            return default

        ResponseParser.logger.debug(
            "safe_parse: failed to extract JSON, returning default"
        )
        return default
