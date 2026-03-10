"""Database models for paper storage and metadata."""
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text, JSON
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class UserProfile(Base):
    """User research profile and interests."""

    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(128), unique=True, index=True, nullable=False)
    keywords = Column(Text, nullable=False)  # JSON-encoded list of keywords
    profile_vector = Column(Text, nullable=True)  # JSON-encoded embedding vector
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<UserProfile(user_id={self.user_id})>"


class PaperRanking(Base):
    """Ranking scores for user-paper interactions."""

    __tablename__ = "paper_rankings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(128), index=True, nullable=False)
    arxiv_id = Column(String(64), index=True, nullable=False)
    relevance_score = Column(Integer, nullable=False)  # 0-100
    novelty_score = Column(Integer, nullable=False)  # 0-100
    methodology_score = Column(Integer, nullable=False)  # 0-100
    final_score = Column(Integer, nullable=False)  # 0-100 (weighted average)
    is_liked = Column(Integer, default=0)  # 1: liked, -1: disliked, 0: neutral
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    def __repr__(self) -> str:
        return f"<PaperRanking(user_id={self.user_id}, arxiv_id={self.arxiv_id}, score={self.final_score})>"


class DeepAnalysis(Base):
    """Deep analysis results for academic papers using LLM.
    
    Stores comprehensive technical analysis including RF steganography
    parameters, algorithms, formulas, security evaluation, and reproducibility
    assessment.
    """

    __tablename__ = "deep_analysis"

    id = Column(Integer, primary_key=True, index=True)
    paper_id = Column(String(128), unique=True, index=True, nullable=False)
    
    # Analysis results (JSON fields)
    carrier_identification = Column(JSON, nullable=True)
    embedding_extraction_method = Column(JSON, nullable=True)
    physical_layer_params = Column(JSON, nullable=True)
    algorithm_architecture = Column(JSON, nullable=True)
    core_formulas = Column(JSON, nullable=True)
    robustness_defense = Column(JSON, nullable=True)
    experimental_setup = Column(JSON, nullable=True)
    innovation_analysis = Column(JSON, nullable=True)
    
    # Generated report
    report_markdown = Column(Text, nullable=True)
    
    # Status tracking
    analysis_status = Column(
        String(32), 
        nullable=False, 
        default="pending",
        index=True
    )  # success / partial / failed / pending
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(
        DateTime, 
        default=datetime.utcnow, 
        onupdate=datetime.utcnow,
        index=True
    )

    def __repr__(self) -> str:
        return f"<DeepAnalysis(paper_id={self.paper_id}, status={self.analysis_status})>"
