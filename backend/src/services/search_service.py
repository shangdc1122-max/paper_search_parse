"""Search orchestration service."""
from typing import Any, Dict, List, Union

from loguru import logger

from src.config.schemas import AppConfig
from src.ranking.embedding import Embedder
from src.ranking.rerank import Reranker
from src.ranking.scoring import score_candidates
from src.storage.vector_store import VectorStore


class SearchService:
    """Handle query -> retrieve -> rerank flow."""

    def __init__(self, config: Union[Dict[str, Any], AppConfig]) -> None:
        # Support both dict and Pydantic model
        if isinstance(config, AppConfig):
            backend = config.storage.vector_backend
            index_path = config.storage.vector_index_path
            collection_name = "papers"
            embedding_model = config.embedding.model_name
            rerank_model = ""
        else:
            storage_cfg = config.get("storage", {})
            models_cfg = config.get("models", {})
            backend = storage_cfg.get("vector_backend", "faiss")
            index_path = storage_cfg.get("vector_index_path", "")
            collection_name = storage_cfg.get("collection_name", "papers")
            embedding_model = models_cfg.get("embedding_model", "")
            rerank_model = models_cfg.get("rerank_model", "")

        self.vector_store = VectorStore(backend, index_path, collection_name)
        self.embedder = Embedder(embedding_model)
        self.reranker = Reranker(rerank_model)

    def search(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """Return ranked search results for a query."""
        logger.info("Searching papers", query=query)
        query_vector = self.embedder.encode([query])[0]
        candidates = self.vector_store.search(query_vector, top_k=top_k)
        candidate_dicts = [
            {"id": candidate_id, "similarity": score}
            for candidate_id, score in candidates
        ]
        reranked = self.reranker.rerank(query, candidate_dicts)
        return score_candidates(reranked)
