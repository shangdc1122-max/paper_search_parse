"""Semantic Scholar API crawler for academic papers.

This crawler fetches papers from the Semantic Scholar API with comprehensive
metadata including citation counts, venue information, and DOI/ArXiv identifiers.
Implements rate limiting (100 requests per 5 minutes) and exponential backoff.
"""
from __future__ import annotations

import time
from collections import deque
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence

import requests
from loguru import logger

from src.crawler.base import BaseCrawler, SourceItem

# Semantic Scholar API configuration
S2_API_BASE_URL = "https://api.semanticscholar.org/graph/v1"
S2_SEARCH_ENDPOINT = f"{S2_API_BASE_URL}/paper/search"

# Rate limiting: 100 requests per 5 minutes
RATE_LIMIT_REQUESTS = 100
RATE_LIMIT_WINDOW_SECONDS = 300  # 5 minutes

# API fields to request
S2_FIELDS = [
    "paperId",
    "title",
    "abstract",
    "authors",
    "year",
    "venue",
    "citationCount",
    "influentialCitationCount",
    "externalIds",
    "openAccessPdf",
    "url",
    "publicationDate",
    "fieldsOfStudy",
]


class SemanticScholarCrawler(BaseCrawler):
    """Semantic Scholar paper crawler implementing BaseCrawler interface."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        max_results: int = 100,
        timeout_seconds: int = 30,
        max_retries: int = 3,
        backoff_base_seconds: float = 2.0,
        year_range: Optional[tuple[int, int]] = None,
        min_citation_count: int = 0,
    ):
        """Initialize Semantic Scholar crawler.

        Args:
            api_key: Optional S2 API key for higher rate limits.
            max_results: Maximum number of results to fetch per keyword.
            timeout_seconds: HTTP timeout per request.
            max_retries: Maximum retry attempts on failure.
            backoff_base_seconds: Base seconds for exponential backoff.
            year_range: Optional (start_year, end_year) tuple for filtering.
            min_citation_count: Minimum citation count filter.
        """
        self.api_key = api_key
        self.max_results = max_results
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.year_range = year_range
        self.min_citation_count = min_citation_count

        # Rate limiting: track request timestamps in a sliding window
        self._request_timestamps: deque[float] = deque()

    def fetch(self, keywords: Sequence[str]) -> Iterable[Dict[str, Any]]:
        """Fetch raw paper data from Semantic Scholar API.

        Args:
            keywords: List of search terms/topics.

        Returns:
            Iterable of raw API response dictionaries (papers).
        """
        if not keywords:
            logger.warning("No keywords provided; skipping S2 fetch")
            return []

        all_papers: List[Dict[str, Any]] = []
        
        for keyword in keywords:
            logger.info(f"Fetching papers for keyword: '{keyword}'")
            papers = self._search_papers(keyword)
            all_papers.extend(papers)
            logger.info(f"Fetched {len(papers)} papers for '{keyword}'")

        logger.info(f"Total papers fetched: {len(all_papers)}")
        return all_papers

    def parse(self, raw_data: Iterable[Dict[str, Any]]) -> List[SourceItem]:
        """Parse raw S2 API responses into normalized SourceItem objects.

        Args:
            raw_data: Iterable of raw API response dictionaries.

        Returns:
            List of normalized SourceItem entries.
        """
        items: List[SourceItem] = []

        for paper in raw_data:
            try:
                item = self._parse_paper(paper)
                if item:
                    items.append(item)
            except Exception as e:
                logger.error(f"Failed to parse paper {paper.get('paperId', 'unknown')}: {e}")
                continue

        logger.info(f"Successfully parsed {len(items)} papers")
        return items

    def _search_papers(self, query: str) -> List[Dict[str, Any]]:
        """Search papers using S2 API with pagination.

        Args:
            query: Search query string.

        Returns:
            List of paper dictionaries from API.
        """
        papers: List[Dict[str, Any]] = []
        offset = 0
        limit = min(100, self.max_results)  # S2 max limit per request is 100

        while len(papers) < self.max_results:
            # Check and enforce rate limiting
            self._enforce_rate_limit()

            # Build request parameters
            params = {
                "query": query,
                "limit": limit,
                "offset": offset,
                "fields": ",".join(S2_FIELDS),
            }

            # Add optional filters
            if self.year_range:
                params["year"] = f"{self.year_range[0]}-{self.year_range[1]}"

            # Build headers
            headers = {"Accept": "application/json"}
            if self.api_key:
                headers["x-api-key"] = self.api_key

            # Make request with retries
            response_data = self._make_request_with_retry(
                S2_SEARCH_ENDPOINT,
                params=params,
                headers=headers,
            )

            if not response_data:
                break

            # Extract papers from response
            batch_papers = response_data.get("data", [])
            if not batch_papers:
                logger.info(f"No more papers found for query: '{query}'")
                break

            # Filter by citation count if specified
            if self.min_citation_count > 0:
                filtered_papers = [
                    p for p in batch_papers
                    if p.get("citationCount", 0) >= self.min_citation_count
                ]
                papers.extend(filtered_papers)
            else:
                papers.extend(batch_papers)
            logger.debug(f"Fetched batch: {len(batch_papers)} papers (offset={offset})")

            # Check if we have more results
            total_results = response_data.get("total", 0)
            if offset + len(batch_papers) >= total_results:
                logger.info(f"Reached end of results (total={total_results})")
                break

            # Move to next page
            offset += limit

            # Avoid fetching more than max_results
            if len(papers) >= self.max_results:
                papers = papers[: self.max_results]
                break

        return papers

    def _make_request_with_retry(
        self,
        url: str,
        params: Dict[str, Any],
        headers: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """Make HTTP request with exponential backoff retry logic.

        Args:
            url: API endpoint URL.
            params: Query parameters.
            headers: Request headers.

        Returns:
            Response JSON data or None on failure.
        """
        for attempt in range(self.max_retries):
            try:
                response = requests.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.timeout_seconds,
                )

                # Record successful request timestamp
                self._record_request()

                # Handle rate limiting (429)
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", 60))
                    logger.warning(f"Rate limited (429). Waiting {retry_after}s before retry...")
                    time.sleep(retry_after)
                    continue

                # Handle client errors (400, 404)
                if response.status_code in (400, 404):
                    logger.warning(f"Client error {response.status_code}: {response.text}")
                    return None

                # Raise for other HTTP errors
                response.raise_for_status()

                return response.json()

            except requests.exceptions.Timeout:
                logger.warning(f"Request timeout (attempt {attempt + 1}/{self.max_retries})")
                if attempt < self.max_retries - 1:
                    backoff_time = self.backoff_base_seconds * (2 ** attempt)
                    logger.info(f"Retrying in {backoff_time}s...")
                    time.sleep(backoff_time)
                continue

            except requests.exceptions.RequestException as e:
                logger.error(f"Request failed (attempt {attempt + 1}/{self.max_retries}): {e}")
                if attempt < self.max_retries - 1:
                    backoff_time = self.backoff_base_seconds * (2 ** attempt)
                    time.sleep(backoff_time)
                continue

        logger.error(f"All {self.max_retries} retry attempts failed")
        return None

    def _parse_paper(self, paper: Dict[str, Any]) -> Optional[SourceItem]:
        """Parse a single paper dictionary into SourceItem.

        Args:
            paper: Raw paper data from S2 API.

        Returns:
            SourceItem or None if parsing fails.
        """
        # Required fields
        paper_id = paper.get("paperId")
        title = paper.get("title")
        
        if not paper_id or not title:
            logger.warning(f"Missing required fields: paperId={paper_id}, title={title}")
            return None

        # Extract authors
        authors_data = paper.get("authors", [])
        authors = [author.get("name") for author in authors_data if author.get("name")]

        # Extract abstract (description)
        abstract = paper.get("abstract") or "No abstract available"

        # Extract external IDs
        external_ids = paper.get("externalIds") or {}
        doi = external_ids.get("DOI")
        arxiv_id = external_ids.get("ArXiv")

        # Extract PDF URL
        open_access_pdf = paper.get("openAccessPdf") or {}
        pdf_url = open_access_pdf.get("url") if isinstance(open_access_pdf, dict) else None

        # Extract paper URL (prefer S2 URL)
        paper_url = paper.get("url") or f"https://www.semanticscholar.org/paper/{paper_id}"

        # Parse publication date
        published_date = self._parse_date(paper.get("publicationDate"), paper.get("year"))

        # Build extra metadata
        extra_metadata = {
            "year": paper.get("year"),
            "venue": paper.get("venue"),
            "citation_count": paper.get("citationCount", 0),
            "influential_citation_count": paper.get("influentialCitationCount", 0),
            "fields_of_study": paper.get("fieldsOfStudy", []),
        }

        # Add DOI and ArXiv ID if available
        if doi:
            extra_metadata["doi"] = doi
        if arxiv_id:
            extra_metadata["arxiv_id"] = arxiv_id
        if pdf_url:
            extra_metadata["pdf_url"] = pdf_url

        return SourceItem(
            source_type="semantic_scholar",
            source_id=paper_id,
            title=title,
            description=abstract,
            url=paper_url,
            published_date=published_date,
            authors=authors if authors else None,
            extra_metadata=extra_metadata,
        )

    def _parse_date(self, date_str: Optional[str], year: Optional[int]) -> datetime:
        """Parse publication date from string or year.

        Args:
            date_str: ISO format date string (e.g., "2024-01-15").
            year: Publication year as fallback.

        Returns:
            Parsed datetime object (defaults to Jan 1 if only year is available).
        """
        if date_str:
            try:
                # Try parsing ISO format: YYYY-MM-DD
                return datetime.fromisoformat(date_str)
            except ValueError:
                logger.debug(f"Failed to parse date: {date_str}")

        # Fallback to year (default to Jan 1)
        if year:
            try:
                return datetime(year, 1, 1)
            except ValueError:
                logger.debug(f"Invalid year: {year}")

        # Ultimate fallback: current date
        logger.warning("No valid date found, using current date")
        return datetime.now()

    def _enforce_rate_limit(self):
        """Enforce rate limiting: 100 requests per 5 minutes.

        If the limit is exceeded, wait until the oldest request expires
        from the sliding window.
        """
        current_time = time.time()

        # Remove timestamps older than 5 minutes
        while self._request_timestamps and (
            current_time - self._request_timestamps[0] > RATE_LIMIT_WINDOW_SECONDS
        ):
            self._request_timestamps.popleft()

        # Check if we've hit the limit
        if len(self._request_timestamps) >= RATE_LIMIT_REQUESTS:
            # Calculate wait time until oldest request expires
            oldest_timestamp = self._request_timestamps[0]
            wait_time = RATE_LIMIT_WINDOW_SECONDS - (current_time - oldest_timestamp)
            
            if wait_time > 0:
                logger.warning(
                    f"Rate limit reached ({RATE_LIMIT_REQUESTS} requests in 5 min). "
                    f"Waiting {wait_time:.1f}s..."
                )
                time.sleep(wait_time)
                # Clean up again after waiting
                current_time = time.time()
                while self._request_timestamps and (
                    current_time - self._request_timestamps[0] > RATE_LIMIT_WINDOW_SECONDS
                ):
                    self._request_timestamps.popleft()

    def _record_request(self):
        """Record a successful request timestamp for rate limiting."""
        self._request_timestamps.append(time.time())
