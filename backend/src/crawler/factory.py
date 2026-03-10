"""Crawler factory for centralized crawler creation."""
from __future__ import annotations

from typing import Dict, Type

from src.crawler.arxiv_crawler import ArxivCrawler
from src.crawler.base import BaseCrawler
from src.crawler.github_crawler import GithubCrawler
from src.crawler.semantic_scholar_crawler import SemanticScholarCrawler


class CrawlerFactory:
    """Factory for crawler singletons."""

    _instances: Dict[str, BaseCrawler] = {}
    _crawlers: Dict[str, Type[BaseCrawler]] = {
        "arxiv": ArxivCrawler,
        "github": GithubCrawler,
        "semantic_scholar": SemanticScholarCrawler,
    }

    @classmethod
    def get_crawler(cls, source_type: str, **kwargs) -> BaseCrawler:
        """Return a singleton crawler instance for the given source type.

        Args:
            source_type: Source identifier (e.g., "arxiv", "github", "semantic_scholar").
            **kwargs: Optional keyword arguments forwarded to crawler constructor.

        Returns:
            Singleton instance of a BaseCrawler implementation.

        Raises:
            ValueError: If source_type is unsupported.
        """
        normalized = (source_type or "").strip().lower()
        crawler_class = cls._crawlers.get(normalized)
        if not crawler_class:
            raise ValueError(f"Unsupported source_type: {source_type}")

        if normalized not in cls._instances:
            cls._instances[normalized] = crawler_class(**kwargs)
        return cls._instances[normalized]

    @classmethod
    def register_crawler(cls, source_type: str, crawler_class: Type[BaseCrawler]) -> None:
        """Register a new crawler type.

        Args:
            source_type: Source identifier to register.
            crawler_class: BaseCrawler subclass.
        """
        normalized = (source_type or "").strip().lower()
        if not normalized:
            raise ValueError("source_type must be a non-empty string")
        cls._crawlers[normalized] = crawler_class
        cls._instances.pop(normalized, None)


__all__ = ["CrawlerFactory"]
