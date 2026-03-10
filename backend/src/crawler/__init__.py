"""Crawlers for external data sources."""

from src.crawler.arxiv_crawler import ArxivCrawler, scrape_arxiv
from src.crawler.base import BaseCrawler, SourceItem
from src.crawler.github_crawler import GithubCrawler

__all__ = [
    "BaseCrawler",
    "SourceItem",
    "ArxivCrawler",
    "GithubCrawler",
    "scrape_arxiv",  # Legacy function for backward compatibility
]
