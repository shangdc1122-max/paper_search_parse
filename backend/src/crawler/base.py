"""Base crawler abstractions and shared utilities."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable, List, Optional, Sequence


@dataclass
class SourceItem:
    """Normalized item returned by all crawlers."""

    source_type: str
    source_id: str
    title: str
    description: str
    url: str
    published_date: datetime
    authors: Optional[List[str]] = None
    stars: Optional[int] = None
    language: Optional[str] = None
    extra_metadata: dict[str, Any] = field(default_factory=dict)


class BaseCrawler(ABC):
    """Abstract base class for all data source crawlers."""

    @abstractmethod
    def fetch(self, keywords: Sequence[str]) -> Iterable[Any]:
        """Fetch raw data from the source.

        Args:
            keywords: List of search terms/topics.

        Returns:
            Iterable of raw source-specific results.
        """

    @abstractmethod
    def parse(self, raw_data: Iterable[Any]) -> List[SourceItem]:
        """Parse raw data into normalized SourceItem objects.

        Args:
            raw_data: Iterable of raw results returned by fetch().

        Returns:
            List of normalized SourceItem entries.
        """

    def crawl(self, keywords: Sequence[str]) -> List[SourceItem]:
        """Fetch, parse, and deduplicate items for a set of keywords.

        Args:
            keywords: List of search terms/topics.

        Returns:
            List of unique SourceItem entries.
        """
        raw_data = self.fetch(keywords)
        items = self.parse(raw_data)
        return self._dedupe(items)

    @staticmethod
    def _dedupe(items: Iterable[SourceItem]) -> List[SourceItem]:
        """Deduplicate items by (source_type, source_id)."""
        seen: set[tuple[str, str]] = set()
        unique_items: List[SourceItem] = []
        for item in items:
            key = (item.source_type, item.source_id)
            if key in seen:
                continue
            seen.add(key)
            unique_items.append(item)
        return unique_items
