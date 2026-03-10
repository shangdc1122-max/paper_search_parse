"""Data schemas for storage layer."""
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.sqlite import JSON as SQLiteJSON

from src.config.schemas import SubscriptionConfig
from src.database.models import Base


class Subscription(Base):
    """SQLAlchemy model for subscription data."""

    __tablename__ = "subscriptions"

    id = Column(String(50), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), nullable=False, index=True)
    enabled = Column(Boolean, default=True, nullable=False, index=True)
    
    # Use SQLite-compatible JSON for storage
    # Note: SQLite JSON support is available in SQLite 3.9.0+
    sources_config = Column(SQLiteJSON, nullable=False)
    schedule_config = Column(SQLiteJSON, nullable=False)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Create composite index for common query patterns
    __table_args__ = (
        Index("ix_subscriptions_enabled_name", "enabled", "name"),
    )

    def __repr__(self) -> str:
        """String representation for debugging."""
        return (
            f"<Subscription(id='{self.id}', name='{self.name}', "
            f"enabled={self.enabled}, created_at='{self.created_at}')>"
        )

    @classmethod
    def from_pydantic(cls, config: SubscriptionConfig) -> "Subscription":
        """Create SQLAlchemy model from Pydantic config.

        Args:
            config: SubscriptionConfig Pydantic model

        Returns:
            Subscription SQLAlchemy model instance
        """
        return cls(
            id=config.id,
            name=config.name,
            enabled=config.enabled,
            sources_config={
                "arxiv": config.sources.arxiv.model_dump() if config.sources.arxiv else None,
                "github": config.sources.github.model_dump() if config.sources.github else None,
            },
            schedule_config=config.schedule.model_dump(),
            created_at=config.created_at,
        )

    def to_pydantic(self) -> SubscriptionConfig:
        """Convert to Pydantic SubscriptionConfig model.

        Returns:
            SubscriptionConfig Pydantic model
        """
        from src.config.schemas import (
            ArxivSourceConfig,
            GithubSourceConfig,
            ScheduleConfig,
            SourcesConfig,
        )

        # Reconstruct sources config
        sources_dict: Dict[str, Any] = {}
        if self.sources_config.get("arxiv"):
            sources_dict["arxiv"] = ArxivSourceConfig(**self.sources_config["arxiv"])
        if self.sources_config.get("github"):
            sources_dict["github"] = GithubSourceConfig(**self.sources_config["github"])

        return SubscriptionConfig(
            id=self.id,
            name=self.name,
            enabled=self.enabled,
            sources=SourcesConfig(**sources_dict),
            schedule=ScheduleConfig(**self.schedule_config),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class ArxivItem(Base):
    """SQLAlchemy model for ArXiv paper items."""

    __tablename__ = "arxiv_items"

    id = Column(String(50), primary_key=True, default=lambda: str(uuid.uuid4()))
    arxiv_id = Column(String(50), nullable=False, unique=True, index=True)
    title = Column(String(512), nullable=False)
    abstract = Column(String(4096), nullable=True)
    url = Column(String(512), nullable=False)
    authors = Column(SQLiteJSON, nullable=True)  # List of author names
    categories = Column(SQLiteJSON, nullable=False)  # List of category codes
    published_date = Column(DateTime, nullable=False, index=True)
    extra_metadata = Column(SQLiteJSON, nullable=True)
    
    # Track when this item was ingested
    ingested_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("arxiv_id", name="uq_arxiv_items_arxiv_id"),
    )

    def __repr__(self) -> str:
        return f"<ArxivItem(arxiv_id='{self.arxiv_id}', title='{self.title[:50]}...')>"

    @classmethod
    def from_source_item(cls, item: "SourceItem") -> "ArxivItem":
        """Create ArxivItem from SourceItem.

        Args:
            item: SourceItem from crawler

        Returns:
            ArxivItem model instance
        """
        if item.source_type != "arxiv":
            raise ValueError(f"Expected arxiv source, got {item.source_type}")

        return cls(
            arxiv_id=item.source_id,
            title=item.title,
            abstract=item.description,
            url=item.url,
            authors=item.authors,
            categories=item.extra_metadata.get("categories", []),
            published_date=item.published_date,
            extra_metadata=item.extra_metadata,
        )


class GithubRepo(Base):
    """SQLAlchemy model for GitHub repository items."""

    __tablename__ = "github_repos"

    id = Column(String(50), primary_key=True, default=lambda: str(uuid.uuid4()))
    full_name = Column(String(255), nullable=False, unique=True, index=True)
    repo_name = Column(String(255), nullable=False)
    owner = Column(String(255), nullable=False, index=True)
    description = Column(String(2048), nullable=True)
    url = Column(String(512), nullable=False)
    stargazers = Column(Integer, default=0)
    forks = Column(Integer, default=0)
    open_issues = Column(Integer, default=0)
    language = Column(String(50), nullable=True, index=True)
    topics = Column(SQLiteJSON, nullable=True)  # List of topic tags
    published_date = Column(DateTime, nullable=False, index=True)
    extra_metadata = Column(SQLiteJSON, nullable=True)
    
    # Track when this repo was ingested
    ingested_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("full_name", name="uq_github_repos_full_name"),
    )

    def __repr__(self) -> str:
        return f"<GithubRepo(full_name='{self.full_name}', stars={self.stargazers})>"

    @classmethod
    def from_source_item(cls, item: "SourceItem") -> "GithubRepo":
        """Create GithubRepo from SourceItem.

        Args:
            item: SourceItem from crawler

        Returns:
            GithubRepo model instance
        """
        if item.source_type != "github":
            raise ValueError(f"Expected github source, got {item.source_type}")

        return cls(
            full_name=item.source_id,
            repo_name=item.title,
            owner=item.extra_metadata.get("owner", ""),
            description=item.description,
            url=item.url,
            stargazers=item.stars or 0,
            forks=item.extra_metadata.get("forks", 0),
            open_issues=item.extra_metadata.get("open_issues", 0),
            language=item.language,
            topics=item.extra_metadata.get("topics", []),
            published_date=item.published_date,
            extra_metadata=item.extra_metadata,
        )


class Paper(Base):
    """Unified paper model supporting multiple sources."""

    __tablename__ = "papers"

    id = Column(Integer, primary_key=True)
    primary_id = Column(String(200), unique=True, nullable=False, index=True)

    title = Column(String(500), nullable=False)
    authors = Column(SQLiteJSON, nullable=False)
    abstract = Column(Text)
    published_date = Column(DateTime, index=True)

    source = Column(String(50), nullable=False, index=True)
    source_id = Column(String(200), nullable=False)

    doi = Column(String(100), index=True)
    arxiv_id = Column(String(50), index=True)
    venue = Column(String(200))
    year = Column(Integer, index=True)

    citation_count = Column(Integer, default=0)
    influential_citation_count = Column(Integer, default=0)
    fields_of_study = Column(SQLiteJSON)

    pdf_url = Column(Text)
    paper_url = Column(Text)

    extra_metadata = Column(SQLiteJSON, default={})

    ingested_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_papers_source_id", "source", "source_id"),
        Index("ix_papers_year_source", "year", "source"),
    )

    def __repr__(self) -> str:
        return f"<Paper(primary_id='{self.primary_id}', title='{self.title[:50]}...')>"


class PaperSource(Base):
    """Track multi-source identifiers for a paper."""

    __tablename__ = "paper_sources"

    id = Column(Integer, primary_key=True)
    paper_id = Column(Integer, ForeignKey("papers.id"))
    source = Column(String(50), nullable=False)
    source_id = Column(String(200), nullable=False)
    discovered_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("paper_id", "source", "source_id"),
    )


class PaperSchema(BaseModel):
    id: str
    title: str
    abstract: str
    authors: List[str]
    categories: List[str]
    published_at: Optional[str] = None


class EmbeddingRecord(BaseModel):
    id: str
    vector: List[float]
    metadata: dict


class EmailLog(Base):
    """SQLAlchemy model for email send logs."""

    __tablename__ = "email_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    subscription_id = Column(String(50), ForeignKey("subscriptions.id"), nullable=False, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    papers_count = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False)  # 'success' or 'failed'
    error_message = Column(Text, nullable=True)
    recipient_email = Column(String(255), nullable=True)
    
    # Store paper IDs as JSON array
    paper_ids = Column(SQLiteJSON, nullable=True)
    
    # Metadata like processing time, template version, etc.
    extra_data = Column(SQLiteJSON, nullable=True)

    __table_args__ = (
        Index("ix_email_logs_subscription_timestamp", "subscription_id", "timestamp"),
    )

    def __repr__(self) -> str:
        return f"<EmailLog(id={self.id}, subscription_id='{self.subscription_id}', status='{self.status}', timestamp='{self.timestamp}')>"


class APIKey(Base):
    """SQLAlchemy model for API key authentication."""

    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(64), unique=True, nullable=False, index=True)  # SHA-256 hash
    name = Column(String(100), nullable=False)  # Human-readable name
    description = Column(Text, nullable=True)
    
    # Permissions: 'read', 'write', 'admin'
    permissions = Column(SQLiteJSON, nullable=False, default=list)
    
    # Rate limiting
    rate_limit_per_minute = Column(Integer, nullable=True)  # None = unlimited
    
    # Status
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=True, index=True)
    last_used_at = Column(DateTime, nullable=True)
    
    # Usage tracking
    usage_count = Column(Integer, default=0, nullable=False)

    __table_args__ = (
        Index("ix_api_keys_key_active", "key", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<APIKey(id={self.id}, name='{self.name}', is_active={self.is_active})>"
