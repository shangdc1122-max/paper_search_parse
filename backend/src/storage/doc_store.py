"""Document store adapter for metadata and content."""
from typing import Any, Dict, List, Optional

from loguru import logger


class DocumentStore:
    """Handles persistence of paper metadata and text."""

    def __init__(self, url: str) -> None:
        self.url = url
        logger.info("DocumentStore initialized", url=url)

    def upsert_documents(self, records: List[Dict[str, Any]]) -> None:
        """Insert or update documents."""
        logger.debug("Upserting documents", count=len(records))
        # TODO: implement persistence via ORM/SQL

    def fetch_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a document by id."""
        logger.debug("Fetching document", doc_id=doc_id)
        # TODO: implement retrieval
        return None
