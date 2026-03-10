"""Storage service for saving crawled items to database."""
from typing import List

from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.crawler.base import SourceItem
from src.database.connection import SessionLocal
from src.storage.schemas import ArxivItem, GithubRepo


class ItemStorageService:
    """Service for storing crawled items (ArXiv papers and GitHub repos)."""

    @staticmethod
    def save_arxiv_items(items: List[SourceItem], session: Session | None = None) -> dict:
        """Save ArXiv items to database with deduplication.

        Items are inserted if new, skipped if duplicate (by arxiv_id).

        Args:
            items: List of SourceItem objects from ArxivCrawler.
            session: Optional database session. Creates new one if not provided.

        Returns:
            Dictionary with counts: {"inserted": int, "duplicates": int, "errors": int}
        """
        if not items:
            logger.debug("No ArXiv items to save")
            return {"inserted": 0, "duplicates": 0, "errors": 0}

        close_session = False
        if session is None:
            session = SessionLocal()
            close_session = True

        inserted = 0
        duplicates = 0
        errors = 0

        try:
            for item in items:
                if item.source_type != "arxiv":
                    logger.warning(
                        "Skipping non-arxiv item",
                        source_type=item.source_type,
                        source_id=item.source_id,
                    )
                    continue

                try:
                    arxiv_item = ArxivItem.from_source_item(item)
                    session.add(arxiv_item)
                    session.flush()  # Detect duplicates early
                    inserted += 1
                except IntegrityError as e:
                    session.rollback()
                    logger.debug(
                        "ArXiv item already exists",
                        arxiv_id=item.source_id,
                    )
                    duplicates += 1
                except Exception as e:
                    session.rollback()
                    logger.error(
                        "Error saving ArXiv item",
                        arxiv_id=item.source_id,
                        error=str(e),
                    )
                    errors += 1

            session.commit()
            logger.info(
                "ArXiv items saved",
                inserted=inserted,
                duplicates=duplicates,
                errors=errors,
            )

        finally:
            if close_session:
                session.close()

        return {"inserted": inserted, "duplicates": duplicates, "errors": errors}

    @staticmethod
    def save_github_items(items: List[SourceItem], session: Session | None = None) -> dict:
        """Save GitHub items to database with deduplication.

        Items are inserted if new, skipped if duplicate (by full_name).

        Args:
            items: List of SourceItem objects from GithubCrawler.
            session: Optional database session. Creates new one if not provided.

        Returns:
            Dictionary with counts: {"inserted": int, "duplicates": int, "errors": int}
        """
        if not items:
            logger.debug("No GitHub items to save")
            return {"inserted": 0, "duplicates": 0, "errors": 0}

        close_session = False
        if session is None:
            session = SessionLocal()
            close_session = True

        inserted = 0
        duplicates = 0
        errors = 0

        try:
            for item in items:
                if item.source_type != "github":
                    logger.warning(
                        "Skipping non-github item",
                        source_type=item.source_type,
                        source_id=item.source_id,
                    )
                    continue

                try:
                    github_item = GithubRepo.from_source_item(item)
                    session.add(github_item)
                    session.flush()  # Detect duplicates early
                    inserted += 1
                except IntegrityError as e:
                    session.rollback()
                    logger.debug(
                        "GitHub repo already exists",
                        full_name=item.source_id,
                    )
                    duplicates += 1
                except Exception as e:
                    session.rollback()
                    logger.error(
                        "Error saving GitHub repo",
                        full_name=item.source_id,
                        error=str(e),
                    )
                    errors += 1

            session.commit()
            logger.info(
                "GitHub repos saved",
                inserted=inserted,
                duplicates=duplicates,
                errors=errors,
            )

        finally:
            if close_session:
                session.close()

        return {"inserted": inserted, "duplicates": duplicates, "errors": errors}

    @staticmethod
    def save_items_by_source(items: List[SourceItem], session: Session | None = None) -> dict:
        """Save items grouped by source type.

        Splits items by source_type and calls appropriate save function.

        Args:
            items: Mixed list of SourceItem objects from different crawlers.
            session: Optional database session. Creates new one if not provided.

        Returns:
            Dictionary with per-source counts and totals.
        """
        close_session = False
        if session is None:
            session = SessionLocal()
            close_session = True

        try:
            # Group items by source
            arxiv_items = [item for item in items if item.source_type == "arxiv"]
            github_items = [item for item in items if item.source_type == "github"]

            results = {
                "arxiv": ItemStorageService.save_arxiv_items(arxiv_items, session),
                "github": ItemStorageService.save_github_items(github_items, session),
            }

            # Calculate totals
            results["total"] = {
                "inserted": results["arxiv"]["inserted"] + results["github"]["inserted"],
                "duplicates": results["arxiv"]["duplicates"] + results["github"]["duplicates"],
                "errors": results["arxiv"]["errors"] + results["github"]["errors"],
            }

            logger.info(
                "Items saved by source",
                total_inserted=results["total"]["inserted"],
                total_duplicates=results["total"]["duplicates"],
                total_errors=results["total"]["errors"],
            )

            return results

        finally:
            if close_session:
                session.close()


__all__ = ["ItemStorageService"]
