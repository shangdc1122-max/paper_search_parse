"""PDF-to-Markdown orchestration pipeline with download, cache, and parse support."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import requests

from .marker_adapter import MarkerPDFAdapter


class PDFToMarkdownPipeline:
    """Orchestrates PDF ingestion from local path or URL, then converts to Markdown.

    This pipeline provides:
    - Local file handling
    - URL download support
    - JSON cache read/write
    - Structured result payloads
    - Robust logging and exception handling
    """

    def __init__(self, cache_dir: str = "backend/data/pdf_cache") -> None:
        """Initialize the pipeline and ensure cache directories exist.

        Args:
            cache_dir: Directory used for downloaded PDFs and cached JSON results.
        """
        self.logger = logging.getLogger(__name__)
        self.cache_dir = Path(cache_dir)
        self.download_dir = self.cache_dir / "downloads"

        # Ensure required directories exist.
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.download_dir.mkdir(parents=True, exist_ok=True)

        self.adapter = MarkerPDFAdapter()

    def process(self, pdf_source: str, use_cache: bool = True) -> Dict[str, Any]:
        """Process a PDF source and return Markdown and metadata.

        Args:
            pdf_source: Local PDF path or HTTP/HTTPS URL.
            use_cache: Whether to use cached JSON result when available.

        Returns:
            A dict with schema:
            {
                "success": bool,
                "markdown": str | None,
                "metadata": dict | None,
                "error": str | None
            }
        """
        self.logger.info("Starting PDF processing for source: %s", pdf_source)

        try:
            pdf_path = self._resolve_pdf_source(pdf_source)
            cache_key = self._get_cache_key(pdf_source)

            if use_cache:
                cached = self._load_from_cache(cache_key)
                if cached is not None:
                    self.logger.info("Cache hit for source: %s", pdf_source)
                    return cached

            markdown_text, metadata = self.adapter.parse_pdf(str(pdf_path))

            result: Dict[str, Any] = {
                "success": True,
                "markdown": markdown_text,
                "metadata": metadata,
                "error": None,
            }

            self._save_to_cache(cache_key, result)
            self.logger.info("PDF processing completed successfully: %s", pdf_source)
            return result

        except Exception as exc:  # pylint: disable=broad-except
            error_msg = f"Failed to process PDF source '{pdf_source}': {exc}"
            self.logger.exception(error_msg)
            return {
                "success": False,
                "markdown": None,
                "metadata": None,
                "error": str(exc),
            }

    def _resolve_pdf_source(self, pdf_source: str) -> Path:
        """Resolve source to a local PDF path.

        Args:
            pdf_source: Local path or URL.

        Returns:
            A local path to a PDF file.

        Raises:
            FileNotFoundError: If local file does not exist.
            ValueError: If local file is not a PDF.
            RuntimeError: If URL download fails.
        """
        if pdf_source.startswith(("http://", "https://")):
            return self._download_pdf(pdf_source)

        local_path = Path(pdf_source).expanduser().resolve()
        if not local_path.exists():
            raise FileNotFoundError(f"Local PDF does not exist: {local_path}")
        if local_path.suffix.lower() != ".pdf":
            raise ValueError(f"Local file is not a PDF: {local_path}")

        return local_path

    def _download_pdf(self, url: str) -> Path:
        """Download a PDF from URL to cache download directory.

        Args:
            url: PDF URL.

        Returns:
            Local path of downloaded PDF.

        Raises:
            RuntimeError: If download fails or response is invalid.
        """
        filename = f"{hashlib.md5(url.encode('utf-8')).hexdigest()}.pdf"
        target_path = self.download_dir / filename

        # Reuse downloaded file if already present.
        if target_path.exists() and target_path.stat().st_size > 0:
            self.logger.info("Using previously downloaded PDF: %s", target_path)
            return target_path

        self.logger.info("Downloading PDF from URL: %s", url)

        try:
            response = requests.get(url, timeout=60)
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "")
            if "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
                self.logger.warning(
                    "Downloaded content may not be PDF. Content-Type=%s, URL=%s",
                    content_type,
                    url,
                )

            target_path.write_bytes(response.content)
            if target_path.stat().st_size == 0:
                raise RuntimeError("Downloaded PDF is empty")

            self.logger.info("PDF downloaded successfully: %s", target_path)
            return target_path

        except requests.RequestException as exc:
            raise RuntimeError(f"Failed to download PDF from URL: {url}") from exc

    @staticmethod
    def _get_cache_key(source: str) -> str:
        """Generate a deterministic cache key from input source string."""
        return hashlib.md5(source.encode("utf-8")).hexdigest()

    def _cache_file_path(self, cache_key: str) -> Path:
        """Return the JSON cache file path for a given cache key."""
        return self.cache_dir / f"{cache_key}.json"

    def _load_from_cache(self, cache_key: str) -> Optional[Dict[str, Any]]:
        """Load result JSON from cache if available and valid."""
        path = self._cache_file_path(cache_key)
        if not path.exists():
            return None

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "success" in data:
                return data
            self.logger.warning("Ignoring invalid cache file schema: %s", path)
            return None
        except json.JSONDecodeError:
            self.logger.warning("Ignoring corrupted cache file: %s", path)
            return None

    def _save_to_cache(self, cache_key: str, result: Dict[str, Any]) -> None:
        """Persist structured result to cache JSON file."""
        path = self._cache_file_path(cache_key)

        try:
            path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.logger.debug("Saved cache file: %s", path)
        except OSError as exc:
            # Cache write failure should not break main processing flow.
            self.logger.warning("Failed to write cache file %s: %s", path, exc)
