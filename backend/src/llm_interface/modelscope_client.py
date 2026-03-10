"""ModelScope API client wrapper for cloud LLM inference."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from dotenv import load_dotenv


class ModelScopeClient:
    """Client for interacting with ModelScope OpenAI-compatible API."""

    def __init__(
        self,
        model: str = "Qwen/Qwen3.5-35B-A3B",
        api_base: str = "https://api-inference.modelscope.cn/v1",
        api_key: Optional[str] = None,
        timeout: int = 120,
    ) -> None:
        # Load backend .env if present (same behavior as config loader)
        env_path = Path(__file__).resolve().parents[2] / ".env"
        if env_path.exists():
            load_dotenv(env_path)

        self.model = model
        self.api_base = api_base.rstrip("/")
        # Prefer MODELSCOPE_ACCESS_TOKEN naming (official style),
        # keep MODELSCOPE_API_KEY as backward-compatible alias.
        self.api_key = (
            api_key
            or os.getenv("MODELSCOPE_ACCESS_TOKEN")
            or os.getenv("MODELSCOPE_API_KEY")
        )
        self.timeout = timeout
        self.logger = logging.getLogger(__name__)

        self.logger.info(
            "Initialized ModelScopeClient with model=%s api_base=%s timeout=%s",
            self.model,
            self.api_base,
            self.timeout,
        )

    def health_check(self) -> bool:
        """Check whether ModelScope service is reachable and key is usable."""
        if not self.api_key:
            self.logger.error(
                "ModelScope health check failed: MODELSCOPE_ACCESS_TOKEN/MODELSCOPE_API_KEY not set"
            )
            return False

        try:
            result = self.generate(
                prompt="Reply with OK",
                system_prompt="You are a concise assistant.",
                temperature=0.0,
                max_tokens=8,
                stream=False,
            )
            return bool(result and not result.get("error") and result.get("response"))
        except Exception as exc:  # pragma: no cover
            self.logger.error("ModelScope health check failed: %s", exc)
            return False

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2000,
        stream: bool = False,
    ) -> Dict[str, Any]:
        """Generate text from ModelScope chat completion API."""
        start_time = time.time()

        if not self.api_key:
            return {
                "response": "",
                "tokens": 0,
                "latency_ms": 0.0,
                "model": self.model,
                "error": "MODELSCOPE_ACCESS_TOKEN (or MODELSCOPE_API_KEY) is not set",
            }

        url = f"{self.api_base}/chat/completions"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            max_attempts = 3
            response = None
            for attempt in range(1, max_attempts + 1):
                response = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
                if response.status_code != 429 or attempt == max_attempts:
                    break
                wait_s = 2 ** (attempt - 1)
                self.logger.warning(
                    "ModelScope rate-limited (429). retrying in %ss (attempt %s/%s)",
                    wait_s,
                    attempt,
                    max_attempts,
                )
                time.sleep(wait_s)

            latency_ms = (time.time() - start_time) * 1000

            if response is None or response.status_code != 200:
                try:
                    err = response.json() if response is not None else {"error": "no response"}
                except Exception:
                    err = {"error": response.text if response is not None else "no response"}
                return {
                    "response": "",
                    "tokens": 0,
                    "latency_ms": latency_ms,
                    "model": self.model,
                    "error": f"HTTP {response.status_code if response is not None else 'N/A'}: {err}",
                }

            body = response.json()
            text = ""
            tokens = 0

            if isinstance(body, dict):
                choices = body.get("choices", [])
                if choices and isinstance(choices[0], dict):
                    msg = choices[0].get("message", {})
                    if isinstance(msg, dict):
                        text = str(msg.get("content", "") or "")
                    if not text:
                        text = str(choices[0].get("text", "") or "")

                usage = body.get("usage", {})
                if isinstance(usage, dict):
                    tokens = int(usage.get("total_tokens") or 0)

            if tokens <= 0:
                tokens = max(1, len(text.split())) if text else 0

            return {
                "response": text,
                "tokens": tokens,
                "latency_ms": latency_ms,
                "model": self.model,
                "error": None,
            }

        except requests.exceptions.Timeout:
            latency_ms = (time.time() - start_time) * 1000
            return {
                "response": "",
                "tokens": 0,
                "latency_ms": latency_ms,
                "model": self.model,
                "error": f"Request timeout after {self.timeout}s",
            }
        except Exception as exc:  # pragma: no cover
            latency_ms = (time.time() - start_time) * 1000
            return {
                "response": "",
                "tokens": 0,
                "latency_ms": latency_ms,
                "model": self.model,
                "error": str(exc),
            }
