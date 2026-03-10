"""Ranking and reranking module for two-stage retrieval."""
import json
from typing import Any, Dict, List, Optional

from loguru import logger

# Vector store disabled - using simple keyword matching instead  
# from src.embedding.vector_store import search_papers, embed_text

from src.database.connection import SessionLocal
from src.database.models import PaperRanking


class TwoStageRanker:
    """Implement two-stage ranking: coarse retrieval + fine reranking."""

    def __init__(self, user_id: str = "default_user", llm_scorer=None):
        self.user_id = user_id
        self.llm_scorer = llm_scorer
        self.db = SessionLocal()

    def __del__(self):
        self.db.close()

    def retrieve(
        self,
        query_text: str,
        top_k: int = 20,
        collection_name: str = "papers"
    ) -> List[Dict[str, Any]]:
        """Stage 1: Coarse retrieval using database keyword search."""
        logger.info(f"Stage 1 - Retrieval: Getting top-{top_k} papers for query")

        # Simple database search instead of vector search
        from src.storage.schemas import ArxivItem
        from sqlalchemy import or_
        
        search_terms = query_text.lower().split()
        filters = []
        for term in search_terms:
            filters.append(ArxivItem.title.ilike(f"%{term}%"))
            filters.append(ArxivItem.abstract.ilike(f"%{term}%"))
        
        session = SessionLocal()
        query = session.query(ArxivItem)
        if filters:
            query = query.filter(or_(*filters))
        
        papers_db = query.order_by(ArxivItem.published_date.desc()).limit(top_k).all()
        
        papers = [
            {
                "id": p.arxiv_id,
                "title": p.title,
                "authors": p.authors or [],
                "abstract": p.abstract or "",
                "published_date": p.published_date.isoformat() if p.published_date else "",
                "pdf_link": p.url,
                "similarity_score": 1.0
            }
            for p in papers_db
        ]
        session.close()

        logger.info(f"Retrieved {len(papers)} candidate papers")
        return papers

    def rerank(
        self,
        candidate_papers: List[Dict[str, Any]],
        user_profile: Optional[List[float]] = None,
        user_keywords: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Stage 2: Fine reranking using multi-dimensional scoring."""
        logger.info(f"Stage 2 - Reranking: Scoring {len(candidate_papers)} papers")

        if not candidate_papers:
            logger.warning("No candidate papers to rerank")
            return []

        scored_papers = []

        for paper in candidate_papers:
            try:
                scores = self._score_paper(
                    paper,
                    user_profile=user_profile,
                    user_keywords=user_keywords
                )

                final_score = self._compute_final_score(scores)
                paper["scores"] = scores
                paper["final_score"] = final_score

                # Save to database
                self._save_ranking(paper, scores, final_score)

                scored_papers.append(paper)

            except Exception as e:
                logger.error(f"Failed to score paper {paper.get('id')}: {e}")
                continue

        # Sort by final score descending
        scored_papers.sort(key=lambda x: x.get("final_score", 0), reverse=True)

        logger.info(f"Reranking completed. Top paper score: {scored_papers[0].get('final_score', 0) if scored_papers else 'N/A'}")
        return scored_papers

    def _score_paper(
        self,
        paper: Dict[str, Any],
        user_profile: Optional[List[float]] = None,
        user_keywords: Optional[List[str]] = None,
    ) -> Dict[str, int]:
        """Score paper across three dimensions: relevance, novelty, methodology."""
        scores = {
            "relevance": 50,
            "novelty": 50,
            "methodology": 50,
        }

        # If LLM scorer is configured, use it for more sophisticated scoring
        if self.llm_scorer:
            try:
                prompt = self._build_scoring_prompt(paper, user_keywords)
                llm_scores = self.llm_scorer(prompt)
                scores.update(llm_scores)
                logger.debug(f"LLM scores for {paper.get('id')}: {scores}")
            except Exception as e:
                logger.error(f"LLM scoring failed, using defaults: {e}")
        else:
            # Fallback: use heuristics
            scores = self._heuristic_scoring(paper, user_profile, user_keywords)

        return scores

    def _build_scoring_prompt(
        self,
        paper: Dict[str, Any],
        user_keywords: Optional[List[str]] = None,
    ) -> str:
        """Build prompt for LLM-based scoring."""
        keywords_str = ", ".join(user_keywords) if user_keywords else "General ML"

        prompt = f"""
        评估以下论文在用户研究方向中的价值。
        
        用户研究方向: {keywords_str}
        
        论文标题: {paper.get('title', '')}
        论文摘要: {paper.get('abstract', '')}
        
        请从以下三个维度分别给出0-100的分数：
        1. 相关性 (Relevance): 与用户研究方向的相关程度
        2. 创新性 (Novelty): 论文的新颖程度和创新力
        3. 方法论价值 (Methodology): 对用户研究方法的指导价值
        
        请按 JSON 格式返回:
        {{"relevance": <score>, "novelty": <score>, "methodology": <score>}}
        """
        return prompt

    def _heuristic_scoring(
        self,
        paper: Dict[str, Any],
        user_profile: Optional[List[float]] = None,
        user_keywords: Optional[List[str]] = None,
    ) -> Dict[str, int]:
        """Heuristic scoring when LLM is not available."""
        scores = {
            "relevance": 50,
            "novelty": 50,
            "methodology": 50,
        }

        # Adjust relevance based on similarity score
        if "similarity_score" in paper:
            scores["relevance"] = max(0, min(100, int(paper["similarity_score"] * 100)))

        # Adjust novelty based on recency
        if paper.get("published_date"):
            # Newer papers might be more novel
            scores["novelty"] = min(100, scores["novelty"] + 10)

        # Adjust methodology based on abstract length (longer abstracts often have more detail)
        abstract = paper.get("abstract", "")
        if len(abstract) > 500:
            scores["methodology"] = min(100, scores["methodology"] + 10)

        return scores

    def _compute_final_score(self, scores: Dict[str, int]) -> int:
        """Compute weighted final score."""
        # Equal weights: you can adjust these based on your preference
        weights = {
            "relevance": 0.5,
            "novelty": 0.3,
            "methodology": 0.2,
        }

        final_score = sum(
            scores.get(dim, 0) * weight
            for dim, weight in weights.items()
        )
        return int(final_score)

    def _save_ranking(
        self,
        paper: Dict[str, Any],
        scores: Dict[str, int],
        final_score: int
    ) -> None:
        """Save ranking to database."""
        try:
            ranking = PaperRanking(
                user_id=self.user_id,
                arxiv_id=paper.get("id", ""),
                relevance_score=scores.get("relevance", 0),
                novelty_score=scores.get("novelty", 0),
                methodology_score=scores.get("methodology", 0),
                final_score=final_score,
            )
            self.db.add(ranking)
            self.db.commit()
        except Exception as e:
            logger.error(f"Failed to save ranking: {e}")
            self.db.rollback()

    def rank(
        self,
        query_text: str,
        user_profile: Optional[List[float]] = None,
        user_keywords: Optional[List[str]] = None,
        top_k: int = 3,
    ) -> List[Dict[str, Any]]:
        """End-to-end ranking: retrieve then rerank."""
        logger.info(f"Full ranking pipeline: query='{query_text[:50]}...', top_k={top_k}")

        # Stage 1: Retrieve candidates
        candidates = self.retrieve(query_text, top_k=20)  # Get more candidates for reranking
        if not candidates:
            logger.warning("No candidates retrieved")
            return []

        # Stage 2: Rerank
        ranked = self.rerank(candidates, user_profile, user_keywords)

        # Return top-k
        top_results = ranked[:top_k]
        logger.info(f"Returned top-{len(top_results)} ranked papers")
        return top_results
