"""Ingestion orchestration service - Multi-source architecture."""
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

from loguru import logger
from sqlalchemy.orm import Session

from src.crawler.base import SourceItem
from src.crawler.factory import CrawlerFactory
from src.database.connection import SessionLocal
from src.storage.schemas import Paper
from src.storage.item_storage import ItemStorageService


class IngestService:
    """Multi-source crawl and storage orchestration.
    
    Supports ArXiv and GitHub data sources with independent crawling
    and storage pipelines.
    """

    def __init__(self, config: Dict[str, Any] | None = None) -> None:
        """Initialize ingestion service with optional configuration."""
        self.config = config or {}

    def run_ingestion(
        self,
        source_type: str,
        keywords: List[str],
        **crawler_kwargs
    ) -> Dict[str, Any]:
        """Run complete ingestion for a single source.

        Args:
            source_type: "arxiv" or "github"
            keywords: List of search keywords
            **crawler_kwargs: Additional parameters for crawler initialization

        Returns:
            Dictionary with detailed metrics
        """
        start_time = time.time()
        
        logger.info(
            "Starting ingestion",
            source=source_type,
            keywords=keywords,
            kwargs=crawler_kwargs,
        )

        try:
            # Get appropriate crawler from factory
            crawler = CrawlerFactory.get_crawler(source_type, **crawler_kwargs)
            
            # Crawl (fetch + parse + dedupe)
            fetch_start = time.time()
            items = crawler.crawl(keywords)
            fetch_elapsed = time.time() - fetch_start
            
            logger.info(
                "Crawl completed",
                source=source_type,
                fetched=len(items),
                elapsed_seconds=round(fetch_elapsed, 2),
            )
            
            # Store items
            storage_start = time.time()
            if source_type == "arxiv":
                save_result = ItemStorageService.save_arxiv_items(items)
            elif source_type == "github":
                save_result = ItemStorageService.save_github_items(items)
            else:
                raise ValueError(f"Unsupported source_type: {source_type}")
            
            storage_elapsed = time.time() - storage_start
            
            total_elapsed = time.time() - start_time
            
            # Build comprehensive metrics
            metrics = {
                "source": source_type,
                "keywords": keywords,
                "fetched": len(items),
                "parsed": len(items),  # crawl() already includes parsing
                "inserted": save_result["inserted"],
                "duplicates": save_result["duplicates"],
                "errors": save_result["errors"],
                "timing": {
                    "fetch_seconds": round(fetch_elapsed, 2),
                    "storage_seconds": round(storage_elapsed, 2),
                    "total_seconds": round(total_elapsed, 2),
                },
            }
            
            logger.info(
                "Ingestion completed",
                source=source_type,
                fetched=metrics["fetched"],
                inserted=metrics["inserted"],
                duplicates=metrics["duplicates"],
                errors=metrics["errors"],
                total_seconds=metrics["timing"]["total_seconds"],
            )
            
            return metrics
            
        except Exception as e:
            logger.exception("Ingestion failed", source=source_type, error=str(e))
            raise

    def ingest_arxiv(
        self,
        keywords: List[str],
        max_results: int = 100,
        **kwargs
    ) -> Dict[str, Any]:
        """Convenience method for ArXiv ingestion.

        Args:
            keywords: List of ArXiv keywords/categories
            max_results: Maximum papers to fetch
            **kwargs: Additional ArxivCrawler parameters

        Returns:
            Metrics dictionary
        """
        return self.run_ingestion(
            source_type="arxiv",
            keywords=keywords,
            max_results=max_results,
            **kwargs
        )

    def ingest_github(
        self,
        keywords: List[str],
        max_results: int = 100,
        min_stars: int = 0,
        language: str | None = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Convenience method for GitHub ingestion.

        Args:
            keywords: List of GitHub search terms
            max_results: Maximum repos to fetch
            min_stars: Minimum star count filter
            language: Programming language filter
            **kwargs: Additional GithubCrawler parameters

        Returns:
            Metrics dictionary
        """
        return self.run_ingestion(
            source_type="github",
            keywords=keywords,
            max_results=max_results,
            min_stars=min_stars,
            language=language,
            **kwargs
        )

    def ingest_multi_source(
        self,
        sources_config: Dict[str, Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """Ingest from multiple sources in sequence.

        Args:
            sources_config: Dictionary mapping source_type to config.
                Example: {
                    "arxiv": {"keywords": ["cs.AI"], "max_results": 50},
                    "github": {"keywords": ["llm"], "min_stars": 100}
                }

        Returns:
            Dictionary mapping source_type to metrics
        """
        start_time = time.time()
        results = {}
        
        logger.info("Starting multi-source ingestion", sources=list(sources_config.keys()))
        
        for source_type, config in sources_config.items():
            try:
                keywords = config.pop("keywords", [])
                metrics = self.run_ingestion(
                    source_type=source_type,
                    keywords=keywords,
                    **config
                )
                results[source_type] = metrics
            except Exception as e:
                logger.error(f"Failed to ingest {source_type}", error=str(e))
                results[source_type] = {"error": str(e)}
        
        total_elapsed = time.time() - start_time
        
        # Aggregate totals
        total_fetched = sum(r.get("fetched", 0) for r in results.values() if "error" not in r)
        total_inserted = sum(r.get("inserted", 0) for r in results.values() if "error" not in r)
        total_duplicates = sum(r.get("duplicates", 0) for r in results.values() if "error" not in r)
        
        logger.info(
            "Multi-source ingestion completed",
            total_fetched=total_fetched,
            total_inserted=total_inserted,
            total_duplicates=total_duplicates,
            total_seconds=round(total_elapsed, 2),
        )
        
        results["_summary"] = {
            "total_fetched": total_fetched,
            "total_inserted": total_inserted,
            "total_duplicates": total_duplicates,
            "total_seconds": round(total_elapsed, 2),
        }
        
        return results

    def run_multi_source_ingestion(
        self,
        keywords: List[str],
        sources: Optional[List[str]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Run multi-source ingestion concurrently.

        Args:
            keywords: List of search keywords.
            sources: Optional list of sources (default: ["arxiv", "semantic_scholar"]).
            **kwargs: Source-specific parameters using prefixes:
                - arxiv_* for ArXiv crawler
                - s2_* or semantic_scholar_* for Semantic Scholar crawler

        Returns:
            Aggregated metrics with per-source stats and timing.
        """
        if not keywords:
            raise ValueError("keywords must be a non-empty list")

        sources = sources or ["arxiv", "semantic_scholar"]
        start_time = time.time()
        results: Dict[str, Any] = {"by_source": {}, "timing": {}}

        logger.info("Starting multi-source ingestion", sources=sources, keywords=keywords)

        def _run_source(source_type: str) -> Dict[str, Any]:
            source_kwargs = self._build_source_kwargs(source_type, kwargs)
            crawler = CrawlerFactory.get_crawler(source_type, **source_kwargs)

            fetch_start = time.time()
            items = crawler.crawl(keywords)
            fetch_elapsed = time.time() - fetch_start

            session = SessionLocal()
            try:
                dedupe_result = self._deduplicate_and_store(items, source_type, session)
            finally:
                session.close()

            return {
                "fetched": len(items),
                "new": dedupe_result["new"],
                "duplicates": dedupe_result["duplicates"],
                "fetch_seconds": round(fetch_elapsed, 2),
            }

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = {executor.submit(_run_source, source): source for source in sources}
            for future in as_completed(futures):
                source = futures[future]
                try:
                    metrics = future.result()
                    results["by_source"][source] = metrics
                    results["timing"][f"{source}_seconds"] = metrics["fetch_seconds"]
                except Exception as exc:
                    logger.error("Source ingestion failed", source=source, error=str(exc))
                    results["by_source"][source] = {"error": str(exc)}

        total_new = sum(
            m.get("new", 0) for m in results["by_source"].values() if "error" not in m
        )
        total_duplicates = sum(
            m.get("duplicates", 0) for m in results["by_source"].values() if "error" not in m
        )
        total_seconds = time.time() - start_time

        results["total_new"] = total_new
        results["total_duplicates"] = total_duplicates
        results["timing"]["total_seconds"] = round(total_seconds, 2)

        logger.info(
            "Multi-source ingestion completed",
            total_new=total_new,
            total_duplicates=total_duplicates,
            total_seconds=round(total_seconds, 2),
        )

        return results

    @staticmethod
    def _build_source_kwargs(source_type: str, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """Extract per-source kwargs using prefixes."""
        source_kwargs: Dict[str, Any] = {}
        normalized = (source_type or "").strip().lower()

        if normalized == "arxiv":
            prefix = "arxiv_"
            for key, value in kwargs.items():
                if key.startswith(prefix):
                    source_kwargs[key[len(prefix):]] = value
            return source_kwargs

        if normalized in {"semantic_scholar", "s2"}:
            mapping = {
                "s2_max_results": "max_results",
                "s2_min_citation_count": "min_citation_count",
                "s2_year_range": "year_range",
                "s2_api_key": "api_key",
                "semantic_scholar_max_results": "max_results",
                "semantic_scholar_min_citation_count": "min_citation_count",
                "semantic_scholar_year_range": "year_range",
                "semantic_scholar_api_key": "api_key",
            }
            for key, value in kwargs.items():
                if key in mapping:
                    source_kwargs[mapping[key]] = value
            if not source_kwargs.get("api_key"):
                env_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY") or os.getenv("S2_API_KEY")
                if env_key:
                    source_kwargs["api_key"] = env_key
            return source_kwargs

        return source_kwargs

    @staticmethod
    def _deduplicate_and_store(
        items: List[SourceItem],
        source_type: str,
        session: Session,
    ) -> Dict[str, int]:
        """Deduplicate and store items for a single source.

        Returns:
            {"new": int, "duplicates": int}
        """
        if not items:
            return {"new": 0, "duplicates": 0}

        normalized = (source_type or "").strip().lower()
        
        # Unified Paper table handling for ArXiv
        if normalized == "arxiv":
            inserted = 0
            duplicates = 0

            for item in items:
                arxiv_id = item.source_id
                primary_id = arxiv_id

                exists = session.query(Paper).filter_by(primary_id=primary_id).first()
                if exists:
                    duplicates += 1
                    continue

                paper = Paper(
                    primary_id=primary_id,
                    title=item.title,
                    authors=item.authors or [],
                    abstract=item.description,
                    published_date=item.published_date,
                    source=normalized,
                    source_id=item.source_id,
                    arxiv_id=arxiv_id,
                    pdf_url=item.url,
                    paper_url=item.url,
                    extra_metadata=item.extra_metadata,
                )
                session.add(paper)
                inserted += 1

            session.commit()
            return {"new": inserted, "duplicates": duplicates}

        if normalized == "github":
            result = ItemStorageService.save_github_items(items, session=session)
            return {"new": result["inserted"], "duplicates": result["duplicates"]}

        if normalized == "semantic_scholar":
            inserted = 0
            duplicates = 0

            for item in items:
                doi = item.extra_metadata.get("doi")
                arxiv_id = item.extra_metadata.get("arxiv_id")
                primary_id = doi or arxiv_id or item.source_id

                exists = session.query(Paper).filter_by(primary_id=primary_id).first()
                if exists:
                    duplicates += 1
                    continue

                paper = Paper(
                    primary_id=primary_id,
                    title=item.title,
                    authors=item.authors or [],
                    abstract=item.description,
                    published_date=item.published_date,
                    source=normalized,
                    source_id=item.source_id,
                    doi=doi,
                    arxiv_id=arxiv_id,
                    venue=item.extra_metadata.get("venue"),
                    year=item.extra_metadata.get("year"),
                    citation_count=item.extra_metadata.get("citation_count", 0),
                    influential_citation_count=item.extra_metadata.get(
                        "influential_citation_count", 0
                    ),
                    fields_of_study=item.extra_metadata.get("fields_of_study", []),
                    pdf_url=item.extra_metadata.get("pdf_url"),
                    paper_url=item.url,
                    extra_metadata=item.extra_metadata,
                )
                session.add(paper)
                inserted += 1

            session.commit()
            return {"new": inserted, "duplicates": duplicates}

        raise ValueError(f"Unsupported source_type: {source_type}")

