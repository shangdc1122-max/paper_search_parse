"""Paper deduplication service with three-layer strategy."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import List, Tuple

from loguru import logger
from sqlalchemy.orm import Session

from src.crawler.base import SourceItem
from src.storage.schemas import Paper


class PaperDeduplicator:
    """Paper deduplication engine using three-layer strategy."""

    def deduplicate(
        self,
        items: List[SourceItem],
        session: Session,
    ) -> Tuple[List[SourceItem], List[SourceItem]]:
        """Deduplicate incoming items against existing papers.

        Args:
            items: Newly crawled SourceItem list.
            session: SQLAlchemy database session.

        Returns:
            (new_items, duplicate_items)
        """
        new_items: List[SourceItem] = []
        duplicate_items: List[SourceItem] = []

        for item in items:
            if self._is_duplicate(item, session):
                duplicate_items.append(item)
            else:
                new_items.append(item)

        logger.info(
            "Deduplication completed",
            total=len(items),
            new=len(new_items),
            duplicates=len(duplicate_items),
        )

        return new_items, duplicate_items

    def _layer1_doi_match(self, item: SourceItem, session: Session) -> bool:
        """Check duplicate by exact DOI match."""
        doi = (item.extra_metadata or {}).get("doi")
        if not doi:
            return False
        return session.query(Paper).filter(Paper.doi == doi).first() is not None

    def _layer2_arxiv_id_match(self, item: SourceItem, session: Session) -> bool:
        """Check duplicate by exact ArXiv ID match."""
        arxiv_id = (item.extra_metadata or {}).get("arxiv_id")
        if not arxiv_id and item.source_type == "arxiv":
            arxiv_id = item.source_id
        if not arxiv_id:
            return False
        return session.query(Paper).filter(Paper.arxiv_id == arxiv_id).first() is not None

    def _layer3_title_author_match(self, item: SourceItem, session: Session) -> bool:
        """Check duplicate by title similarity and first author match."""
        title = item.title or ""
        normalized_title = self._normalize_title(title)
        if not normalized_title:
            return False

        year = (item.extra_metadata or {}).get("year")
        first_author = None
        if item.authors:
            first_author = item.authors[0].strip().lower()

        query = session.query(Paper)
        if year:
            query = query.filter(Paper.year == year)

        candidates = query.order_by(Paper.ingested_at.desc()).limit(100).all()

        for candidate in candidates:
            candidate_authors = candidate.authors or []
            if first_author:
                if not any(
                    first_author in (author or "").lower() for author in candidate_authors
                ):
                    continue

            candidate_title = self._normalize_title(candidate.title or "")
            similarity = self._calculate_similarity(normalized_title, candidate_title)
            if similarity > 0.9:
                return True

        return False

    def _is_duplicate(self, item: SourceItem, session: Session) -> bool:
        """Check duplicate using three-layer strategy."""
        if self._layer1_doi_match(item, session):
            return True
        if self._layer2_arxiv_id_match(item, session):
            return True
        if self._layer3_title_author_match(item, session):
            return True
        return False

    @staticmethod
    def _normalize_title(title: str) -> str:
        """Normalize title for similarity comparison."""
        normalized = title.lower()
        normalized = re.sub(r"[^a-z0-9\s]", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        return normalized

    @staticmethod
    def _calculate_similarity(title1: str, title2: str) -> float:
        """Calculate similarity ratio between two titles."""
        if not title1 or not title2:
            return 0.0
        return SequenceMatcher(None, title1, title2).ratio()
