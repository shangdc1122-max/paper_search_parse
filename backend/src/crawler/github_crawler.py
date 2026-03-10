"""GitHub repository scraping using GitHub REST API v3.

The crawler accepts keywords and filters (language, min_stars) and returns
normalized repository metadata with error handling and rate limit management.
"""
from __future__ import annotations

import os
import time
from datetime import datetime
from typing import Any, Dict, Iterable, List, Sequence

import requests
from loguru import logger

from src.crawler.base import BaseCrawler, SourceItem

GITHUB_API_URL = "https://api.github.com/search/repositories"
DEFAULT_USER_AGENT = os.getenv(
    "GITHUB_USER_AGENT",
    "Real-Time-Reviewer/0.1 (mailto:your-email@example.com)",
)


class GithubCrawler(BaseCrawler):
    """GitHub repository crawler implementing BaseCrawler interface."""

    def __init__(
        self,
        max_results: int = 100,
        timeout_seconds: int = 30,
        max_retries: int = 3,
        backoff_base_seconds: float = 1.0,
        min_request_interval_seconds: float = 1.0,
        github_token: str | None = None,
        github_tokens: Sequence[str] | None = None,
        min_stars: int = 0,
        language: str | None = None,
        sort_by: str = "stars",
        pushed_within_days: int | None = None,
    ):
        """Initialize GitHub crawler with request parameters.

        Args:
            max_results: Maximum number of repositories to fetch.
            timeout_seconds: HTTP timeout per request.
            max_retries: Maximum retry attempts on failure.
            backoff_base_seconds: Base seconds for exponential backoff.
            min_request_interval_seconds: Minimum interval between requests.
            github_token: Optional GitHub personal access token for higher rate limits.
            github_tokens: Optional list of tokens for rotation (overrides github_token).
            min_stars: Minimum number of stars for repositories (default: 0).
            language: Filter by programming language (e.g., "Python", "JavaScript").
            sort_by: Sort order - "stars", "forks", "updated" (default: "stars").
            pushed_within_days: Filter repos pushed within last N days (for recency).
        """
        self.max_results = max_results
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.min_request_interval_seconds = min_request_interval_seconds
        
        # Token rotation support
        if github_tokens:
            self.github_tokens = list(github_tokens)
        elif github_token:
            self.github_tokens = [github_token]
        elif os.getenv("GITHUB_TOKEN"):
            self.github_tokens = [os.getenv("GITHUB_TOKEN")]
        else:
            self.github_tokens = []
        self._current_token_index = 0
        
        self.min_stars = min_stars
        self.language = language
        self.sort_by = sort_by
        self.pushed_within_days = pushed_within_days
        self._last_request_time = 0.0

    def fetch(self, keywords: Sequence[str]) -> Iterable[Dict[str, Any]]:
        """Fetch raw GitHub repository data.

        Args:
            keywords: List of search keywords or topics.

        Returns:
            Iterable of repository dictionaries from GitHub API.
        """
        if not keywords:
            logger.warning("No keywords provided; skipping GitHub fetch")
            return []

        query = self._build_query(keywords)
        per_page = min(100, self.max_results) if self.max_results > 0 else 100
        page = 1
        all_repos: List[Dict[str, Any]] = []
        total_count: int | None = None

        while self.max_results <= 0 or len(all_repos) < self.max_results:
            params = {
                "q": query,
                "sort": self.sort_by,
                "order": "desc",
                "per_page": per_page,
                "page": page,
            }
            headers = self._build_headers()

            response = self._make_request(params, headers)
            if response is None or response.status_code >= 400:
                break

            try:
                data = response.json()
                repos = data.get("items", [])
                total_count = data.get("total_count", 0)
            except (ValueError, KeyError) as exc:
                logger.exception("Failed to parse GitHub response", exc_info=exc)
                break

            all_repos.extend(repos)
            if not repos:
                break

            # GitHub API has a limit of 1000 results
            if total_count is not None and len(all_repos) >= min(1000, total_count):
                break

            page += 1

        if self.max_results > 0 and len(all_repos) > self.max_results:
            all_repos = all_repos[: self.max_results]

        logger.info(
            "GitHub fetch completed",
            requested=self.max_results,
            received=len(all_repos),
            total_count=total_count,
        )
        return all_repos

    def parse(self, raw_data: Iterable[Any]) -> List[SourceItem]:
        """Parse GitHub repository data into SourceItem objects.

        Args:
            raw_data: Iterable of repository dictionaries.

        Returns:
            List of normalized SourceItem objects.
        """
        items: List[SourceItem] = []
        for repo in raw_data:
            if not isinstance(repo, dict):
                continue

            full_name = repo.get("full_name")
            if not full_name:
                continue

            name = repo.get("name", "")
            description = repo.get("description") or ""
            html_url = repo.get("html_url", "")
            pushed_at_str = repo.get("pushed_at") or repo.get("created_at", "")
            stargazers_count = repo.get("stargazers_count", 0)
            language = repo.get("language")

            # Parse pushed_at date
            try:
                published_date = datetime.fromisoformat(pushed_at_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                published_date = datetime.now()

            # Build extra_metadata with comprehensive GitHub-specific fields
            extra_metadata = {
                "full_name": full_name,
                "owner": repo.get("owner", {}).get("login", ""),
                "topics": repo.get("topics", []),
                "forks": repo.get("forks_count", 0),
                "open_issues": repo.get("open_issues_count", 0),
                "watchers": repo.get("watchers_count", 0),
                "default_branch": repo.get("default_branch", "main"),
                "created_at": repo.get("created_at", ""),
                "updated_at": repo.get("updated_at", ""),
                "is_fork": repo.get("fork", False),
                "has_issues": repo.get("has_issues", True),
                "has_wiki": repo.get("has_wiki", True),
                "archived": repo.get("archived", False),
            }

            # Add license info if available
            license_info = repo.get("license")
            if license_info and isinstance(license_info, dict):
                extra_metadata["license"] = license_info.get("name", "")
            
            # Add homepage URL if available
            if repo.get("homepage"):
                extra_metadata["homepage"] = repo.get("homepage")

            items.append(
                SourceItem(
                    source_type="github",
                    source_id=full_name,
                    title=name,
                    description=description,
                    url=html_url,
                    published_date=published_date,
                    stars=stargazers_count,
                    language=language,
                    extra_metadata=extra_metadata,
                )
            )

        logger.info("GitHub parse completed", parsed=len(items))
        return items

    def _build_query(
        self, 
        keywords: Sequence[str],
        topics: Sequence[str] | None = None,
    ) -> str:
        """Construct a robust GitHub search query.

        Combines keywords, topics, and filters (language, stars, recency).
        Supports multi-word phrases, topic filtering, and pushed date filtering.

        Args:
            keywords: Search terms (in repo name/description/readme).
            topics: Optional topic tags to filter by.

        Returns:
            GitHub search query string.
        """
        query_parts = []
        
        # Build keyword portion (OR semantics)
        keyword_parts = [kw.strip() for kw in keywords if kw and kw.strip()]
        if keyword_parts:
            # Wrap multi-word phrases in quotes
            quoted_keywords = []
            for kw in keyword_parts:
                if " " in kw:
                    quoted_keywords.append(f'"{kw}"')
                else:
                    quoted_keywords.append(kw)
            query_parts.append("(" + " OR ".join(quoted_keywords) + ")")
        
        # Add topic filters (AND semantics for multiple topics)
        if topics:
            topic_parts = [t.strip() for t in topics if t and t.strip()]
            for topic in topic_parts:
                query_parts.append(f"topic:{topic}")
        
        # Build base query
        if not query_parts:
            base_query = "*"
        else:
            base_query = " ".join(query_parts)
        
        # Add filter qualifiers
        filters = []
        
        # Stars filter
        if self.min_stars > 0:
            filters.append(f"stars:>={self.min_stars}")
        
        # Language filter
        if self.language:
            filters.append(f"language:{self.language}")
        
        # Recency filter (pushed within last N days)
        if self.pushed_within_days is not None and self.pushed_within_days > 0:
            from datetime import datetime, timedelta
            cutoff_date = (datetime.now() - timedelta(days=self.pushed_within_days)).strftime("%Y-%m-%d")
            filters.append(f"pushed:>={cutoff_date}")
        
        # Combine base query with filters
        if filters:
            full_query = f"{base_query} {' '.join(filters)}"
        else:
            full_query = base_query
        
        logger.debug("GitHub query built", query=full_query)
        return full_query

    def _build_headers(self) -> Dict[str, str]:
        """Build HTTP headers for GitHub API requests.
        
        Uses token rotation if multiple tokens are available.
        """
        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "application/vnd.github+json",
        }
        
        # Use current token from rotation pool
        if self.github_tokens:
            current_token = self.github_tokens[self._current_token_index]
            headers["Authorization"] = f"Bearer {current_token}"
        
        return headers
    
    def _rotate_token(self) -> bool:
        """Rotate to next token in the pool.
        
        Returns:
            True if rotation succeeded, False if no more tokens available.
        """
        if not self.github_tokens or len(self.github_tokens) <= 1:
            return False
        
        self._current_token_index = (self._current_token_index + 1) % len(self.github_tokens)
        logger.info(
            "Rotated to next GitHub token",
            token_index=self._current_token_index,
            total_tokens=len(self.github_tokens),
        )
        return True

    def _make_request(
        self, params: Dict[str, Any], headers: Dict[str, str]
    ) -> requests.Response | None:
        """Make HTTP request to GitHub API with retry logic."""
        response = None
        for attempt in range(self.max_retries + 1):
            # Throttle to respect rate limits
            elapsed = time.time() - self._last_request_time
            if elapsed < self.min_request_interval_seconds:
                time.sleep(self.min_request_interval_seconds - elapsed)

            try:
                response = requests.get(
                    GITHUB_API_URL,
                    params=params,
                    timeout=self.timeout_seconds,
                    headers=headers,
                )
                self._last_request_time = time.time()
            except requests.Timeout:
                logger.warning(
                    "GitHub request timed out",
                    timeout=self.timeout_seconds,
                    attempt=attempt,
                )
            except requests.RequestException as exc:
                logger.warning("GitHub request failed", exc_info=exc, attempt=attempt)
            else:
                # Check rate limit headers
                if response.status_code == 403:
                    remaining = response.headers.get("X-RateLimit-Remaining", "unknown")
                    reset_time = response.headers.get("X-RateLimit-Reset", "unknown")
                    logger.warning(
                        "GitHub rate limit exceeded",
                        remaining=remaining,
                        reset_time=reset_time,
                        attempt=attempt,
                        token_index=self._current_token_index,
                    )
                    
                    # Try rotating to next token if available
                    if self._rotate_token():
                        logger.info("Retrying with rotated token")
                        continue
                    
                    # Calculate sleep time until reset
                    if reset_time != "unknown":
                        try:
                            reset_timestamp = int(reset_time)
                            sleep_duration = max(0, reset_timestamp - time.time()) + 1
                            if sleep_duration < 3600:  # Don't sleep more than 1 hour
                                logger.info(f"Sleeping {sleep_duration:.0f}s until rate limit reset")
                                time.sleep(sleep_duration)
                                continue
                        except ValueError:
                            pass
                elif response.status_code >= 500:
                    logger.warning("GitHub server error", status=response.status_code, attempt=attempt)
                elif response.status_code >= 400:
                    logger.error(
                        "GitHub client error",
                        status=response.status_code,
                        detail=response.text[:200],
                    )
                    response = None
                    break
                else:
                    # Log rate limit info on success
                    remaining = response.headers.get("X-RateLimit-Remaining")
                    limit = response.headers.get("X-RateLimit-Limit")
                    reset_time = response.headers.get("X-RateLimit-Reset")
                    
                    if remaining and limit:
                        logger.debug(
                            "GitHub rate limit status",
                            remaining=remaining,
                            limit=limit,
                            reset_time=reset_time,
                        )
                        
                        # Warn if approaching rate limit
                        try:
                            if int(remaining) < 10:
                                logger.warning(
                                    "Approaching GitHub rate limit",
                                    remaining=remaining,
                                    limit=limit,
                                )
                        except ValueError:
                            pass
                    break

            # Exponential backoff for retries
            if attempt < self.max_retries:
                sleep_seconds = self.backoff_base_seconds * (2**attempt)
                time.sleep(sleep_seconds)

        return response


__all__ = ["GithubCrawler"]
