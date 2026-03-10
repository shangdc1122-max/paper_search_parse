"""ArXiv scraping utilities using the public API.

The scraper accepts a list of keywords (categories or free text) and returns
normalized paper metadata with a simple local dedup strategy. Network and API
errors are handled defensively with logging for observability.
"""
from __future__ import annotations

import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, Iterable, List, Sequence, Set

import requests
from loguru import logger

from src.crawler.base import BaseCrawler, SourceItem

ARXIV_API_URL = "https://export.arxiv.org/api/query"
DEFAULT_USER_AGENT = os.getenv(
    "ARXIV_USER_AGENT",
    "Real-Time-Reviewer/0.1 (mailto:your-email@example.com)",
)
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
OPENSEARCH_NS = {"opensearch": "http://a9.com/-/spec/opensearch/1.1/"}


class ArxivCrawler(BaseCrawler):
    """ArXiv paper crawler implementing BaseCrawler interface."""

    def __init__(
        self,
        max_results: int = 200,
        timeout_seconds: int = 30,
        max_retries: int = 3,
        backoff_base_seconds: float = 1.0,
        min_request_interval_seconds: float = 0.5,
    ):
        """Initialize ArXiv crawler with request parameters.

        Args:
            max_results: Maximum number of results to fetch.
            timeout_seconds: HTTP timeout per request.
            max_retries: Maximum retry attempts on failure.
            backoff_base_seconds: Base seconds for exponential backoff.
            min_request_interval_seconds: Minimum interval between requests.
        """
        self.max_results = max_results
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.min_request_interval_seconds = min_request_interval_seconds
        self._last_request_time = 0.0

    def fetch(self, keywords: Sequence[str]) -> Iterable[ET.Element]:
        """Fetch raw ArXiv entry XML elements.

        Args:
            keywords: List of category codes or free-text keywords.

        Returns:
            Iterable of XML entry elements from ArXiv API.
        """
        if not keywords:
            logger.warning("No keywords provided; skipping ArXiv fetch")
            return []

        query = self._build_query(keywords)
        per_page = min(100, self.max_results) if self.max_results > 0 else 100
        start = 0
        all_entries: List[ET.Element] = []
        total_available: int | None = None

        while self.max_results <= 0 or len(all_entries) < self.max_results:
            params = {
                "search_query": query,
                "start": start,
                "max_results": per_page,
                "sortBy": "lastUpdatedDate",
                "sortOrder": "descending",
            }
            headers = {"User-Agent": DEFAULT_USER_AGENT}

            response = self._make_request(params, headers)
            if response is None or response.status_code >= 400:
                break

            try:
                entries, raw_count, total_available = self._parse_xml_response(
                    response.text, total_available
                )
            except ET.ParseError as exc:
                logger.exception("Failed to parse ArXiv response", exc_info=exc)
                break

            all_entries.extend(entries)
            if raw_count == 0:
                break

            start += raw_count
            if total_available is not None and start >= total_available:
                break

        if self.max_results > 0 and len(all_entries) > self.max_results:
            all_entries = all_entries[: self.max_results]

        logger.info(
            "ArXiv fetch completed",
            requested=self.max_results,
            received=len(all_entries),
            total_available=total_available,
        )
        return all_entries

    def parse(self, raw_data: Iterable[Any]) -> List[SourceItem]:
        """Parse ArXiv XML entries into SourceItem objects.

        Args:
            raw_data: Iterable of XML entry elements.

        Returns:
            List of normalized SourceItem objects.
        """
        items: List[SourceItem] = []
        for entry in raw_data:
            if not isinstance(entry, ET.Element):
                continue

            arxiv_id = self._extract_id(entry)
            if not arxiv_id:
                continue

            title = self._extract_text(entry, "atom:title")
            abstract = self._extract_text(entry, "atom:summary")
            authors = self._extract_authors(entry)
            published_str = self._extract_text(entry, "atom:published")
            pdf_link = self._extract_pdf_link(entry)

            # Parse published date
            try:
                published_date = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                published_date = datetime.now()

            # Extract categories for extra_metadata
            categories = []
            for cat in entry.findall("atom:category", ATOM_NS):
                term = cat.attrib.get("term")
                if term:
                    categories.append(term)

            items.append(
                SourceItem(
                    source_type="arxiv",
                    source_id=arxiv_id,
                    title=title,
                    description=abstract,
                    url=pdf_link,
                    published_date=published_date,
                    authors=authors,
                    extra_metadata={
                        "categories": categories,
                        "arxiv_id": arxiv_id,
                    },
                )
            )

        logger.info("ArXiv parse completed", parsed=len(items))
        return items

    def _make_request(
        self, params: Dict[str, Any], headers: Dict[str, str]
    ) -> requests.Response | None:
        """Make HTTP request to ArXiv API with retry logic."""
        response = None
        for attempt in range(self.max_retries + 1):
            elapsed = time.time() - self._last_request_time
            if elapsed < self.min_request_interval_seconds:
                time.sleep(self.min_request_interval_seconds - elapsed)

            try:
                response = requests.get(
                    ARXIV_API_URL,
                    params=params,
                    timeout=self.timeout_seconds,
                    headers=headers,
                )
                self._last_request_time = time.time()
            except requests.Timeout:
                logger.warning(
                    "ArXiv request timed out",
                    timeout=self.timeout_seconds,
                    attempt=attempt,
                )
            except requests.RequestException as exc:
                logger.warning("ArXiv request failed", exc_info=exc, attempt=attempt)
            else:
                if response.status_code == 429:
                    retry_after = response.headers.get("Retry-After")
                    logger.warning("ArXiv rate limit hit", retry_after=retry_after, attempt=attempt)
                    if retry_after:
                        try:
                            time.sleep(float(retry_after))
                        except ValueError:
                            pass
                elif response.status_code >= 500:
                    logger.warning("ArXiv server error", status=response.status_code, attempt=attempt)
                elif response.status_code >= 400:
                    logger.error("ArXiv client error", status=response.status_code, detail=response.text[:200])
                    response = None
                    break
                else:
                    break

            if attempt < self.max_retries:
                sleep_seconds = self.backoff_base_seconds * (2**attempt)
                time.sleep(sleep_seconds)

        return response

    @staticmethod
    def _build_query(keywords: Sequence[str]) -> str:
        """Construct an ArXiv API search query using OR semantics."""
        sanitized = [kw.strip() for kw in keywords if kw and kw.strip()]
        if not sanitized:
            return "all:*"
        clauses = []
        for kw in sanitized:
            if ":" in kw:
                clauses.append(kw)
            elif kw.replace(".", "").isalpha() and kw.islower():
                clauses.append(f"cat:{kw}")
            else:
                clauses.append(f"all:{kw}")
        return " OR ".join(clauses)

    @staticmethod
    def _parse_xml_response(
        payload: str, total_available: int | None
    ) -> tuple[List[ET.Element], int, int | None]:
        """Parse Atom XML response and extract entries."""
        root = ET.fromstring(payload)
        entries = root.findall("atom:entry", ATOM_NS)
        raw_count = len(entries)

        total_node = root.find("opensearch:totalResults", OPENSEARCH_NS)
        if total_node is not None and total_node.text:
            try:
                total_available = int(total_node.text)
            except ValueError:
                pass

        return entries, raw_count, total_available

    @staticmethod
    def _extract_id(entry: ET.Element) -> str:
        """Extract ArXiv identifier from entry."""
        arxiv_id = ArxivCrawler._extract_text(entry, "atom:id")
        if not arxiv_id:
            return ""
        return arxiv_id.rsplit("/", maxsplit=1)[-1]

    @staticmethod
    def _extract_text(entry: ET.Element, tag: str) -> str:
        """Fetch and strip text content for a namespaced tag."""
        element = entry.find(tag, ATOM_NS)
        return element.text.strip() if element is not None and element.text else ""

    @staticmethod
    def _extract_authors(entry: ET.Element) -> List[str]:
        """Collect author names from an entry."""
        authors: List[str] = []
        for author in entry.findall("atom:author", ATOM_NS):
            name = ArxivCrawler._extract_text(author, "atom:name")
            if name:
                authors.append(name)
        return authors

    @staticmethod
    def _extract_pdf_link(entry: ET.Element) -> str:
        """Extract PDF link if available, else fallback to abs page."""
        links = entry.findall("atom:link", ATOM_NS)
        pdf_href = ""
        for link in links:
            if link.attrib.get("type") == "application/pdf":
                pdf_href = link.attrib.get("href", "")
                break
        if pdf_href:
            return pdf_href
        # Fallback to the canonical abs URL.
        arxiv_id = ArxivCrawler._extract_id(entry)
        return f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else ""


# Backward compatibility function
def scrape_arxiv(
    keywords: Sequence[str],
    max_results: int = 200,
    timeout_seconds: int = 30,
    max_retries: int = 3,
    backoff_base_seconds: float = 1.0,
    min_request_interval_seconds: float = 0.5,
) -> List[Dict[str, Any]]:
    """Legacy function for backward compatibility.
    
    Use ArxivCrawler class for new code.
    
    Returns old-style dict format for compatibility.
    """
    crawler = ArxivCrawler(
        max_results=max_results,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
        backoff_base_seconds=backoff_base_seconds,
        min_request_interval_seconds=min_request_interval_seconds,
    )
    items = crawler.crawl(keywords)
    
    # Convert SourceItem to old dict format
    return [
        {
            "id": item.source_id,
            "title": item.title,
            "authors": item.authors or [],
            "abstract": item.description,
            "published_date": item.published_date.isoformat(),
            "pdf_link": item.url,
        }
        for item in items
    ]


__all__ = ["ArxivCrawler", "scrape_arxiv"]