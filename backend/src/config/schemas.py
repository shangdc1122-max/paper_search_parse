"""Pydantic models for configuration validation."""
from datetime import datetime
from typing import List, Literal, Optional
import re

from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict


class ArxivSourceConfig(BaseModel):
    """
    Configuration for ArXiv data source.
    
    Defines search parameters for fetching papers from ArXiv API.
    """
    
    model_config = ConfigDict(str_strip_whitespace=True, validate_assignment=True)
    
    keywords: List[str] = Field(
        ...,
        min_length=1,
        description="Search keywords for ArXiv (e.g., 'cs.CL', 'transformer', 'RAG')",
        examples=[["cs.CL", "transformer", "attention mechanism"]]
    )
    
    max_results: int = Field(
        default=100,
        ge=1,
        le=500,
        description="Maximum number of papers to fetch per crawl",
        examples=[100]
    )
    
    @field_validator('keywords')
    @classmethod
    def validate_keywords_not_empty(cls, v: List[str]) -> List[str]:
        """Ensure at least one keyword is provided."""
        if not v or all(not keyword.strip() for keyword in v):
            raise ValueError("At least one non-empty keyword is required")
        return [keyword.strip() for keyword in v if keyword.strip()]


class GithubSourceConfig(BaseModel):
    """
    Configuration for GitHub data source.
    
    Defines search parameters for fetching repositories from GitHub API.
    """
    
    model_config = ConfigDict(str_strip_whitespace=True, validate_assignment=True)
    
    topics: List[str] = Field(
        default_factory=list,
        description="GitHub topic tags to search (e.g., 'rag', 'transformer')",
        examples=[["rag", "llm", "retrieval"]]
    )
    
    keywords: List[str] = Field(
        default_factory=list,
        description="Search keywords for GitHub repositories",
        examples=[["retrieval augmented generation", "RAG"]]
    )
    
    min_stars: int = Field(
        default=50,
        ge=0,
        le=10000,
        description="Minimum star count filter",
        examples=[50]
    )
    
    languages: Optional[List[str]] = Field(
        default=None,
        description="Programming language filter (e.g., ['Python', 'TypeScript'])",
        examples=[["Python", "JavaScript"]]
    )
    
    @model_validator(mode='after')
    def validate_at_least_one_search_criterion(self):
        """Ensure at least one of topics or keywords is provided."""
        if not self.topics and not self.keywords:
            raise ValueError("At least one of 'topics' or 'keywords' must be provided")
        return self


class SourcesConfig(BaseModel):
    """
    Configuration for all data sources.
    
    Supports multiple data sources (ArXiv, GitHub) with independent configurations.
    """
    
    model_config = ConfigDict(validate_assignment=True)
    
    arxiv: Optional[ArxivSourceConfig] = Field(
        default=None,
        description="ArXiv source configuration"
    )
    
    github: Optional[GithubSourceConfig] = Field(
        default=None,
        description="GitHub source configuration"
    )
    
    @model_validator(mode='after')
    def validate_at_least_one_source(self):
        """Ensure at least one data source is configured."""
        if not self.arxiv and not self.github:
            raise ValueError("At least one data source (arxiv or github) must be configured")
        return self


class ScheduleConfig(BaseModel):
    """
    Configuration for crawling schedule.
    
    Defines when and how frequently the subscription should be updated.
    """
    
    model_config = ConfigDict(validate_assignment=True)
    
    frequency: Literal["hourly", "daily", "weekly"] = Field(
        ...,
        description="Update frequency",
        examples=["daily"]
    )
    
    time: Optional[str] = Field(
        default=None,
        description="Execution time in HH:MM format (required for daily/weekly)",
        examples=["08:00"]
    )
    
    priority: Literal["high", "medium", "low"] = Field(
        default="medium",
        description="Scheduling priority level",
        examples=["high"]
    )
    
    # Email notification settings
    email_enabled: bool = Field(
        default=False,
        description="Enable email notifications for this subscription",
        examples=[True]
    )
    
    email_frequency: Optional[Literal["daily", "weekly", "biweekly", "monthly"]] = Field(
        default=None,
        description="Email notification frequency (required if email_enabled=True)",
        examples=["weekly"]
    )
    
    email_day: Optional[int] = Field(
        default=None,
        ge=0,
        le=6,
        description="Day of week for email (0=Monday, 6=Sunday, required for weekly frequency)",
        examples=[0]
    )
    
    email_time: Optional[str] = Field(
        default=None,
        description="Email send time in HH:MM format (required if email_enabled=True)",
        examples=["10:00"]
    )
    
    email_recipient: Optional[str] = Field(
        default=None,
        description="Email recipient address (uses global config if not specified)",
        examples=["user@example.com"]
    )
    
    @field_validator('time')
    @classmethod
    def validate_time_format(cls, v: Optional[str]) -> Optional[str]:
        """Validate time format as HH:MM."""
        if v is None:
            return v
        
        pattern = r'^([01]\d|2[0-3]):([0-5]\d)$'
        if not re.match(pattern, v):
            raise ValueError("Time must be in HH:MM format (e.g., '08:00')")
        return v
    
    @field_validator('email_time')
    @classmethod
    def validate_email_time_format(cls, v: Optional[str]) -> Optional[str]:
        """Validate email time format as HH:MM."""
        if v is None:
            return v
        
        pattern = r'^([01]\d|2[0-3]):([0-5]\d)$'
        if not re.match(pattern, v):
            raise ValueError("Email time must be in HH:MM format (e.g., '10:00')")
        return v
    
    @field_validator('email_recipient')
    @classmethod
    def validate_email_format(cls, v: Optional[str]) -> Optional[str]:
        """Validate email address format."""
        if v is None:
            return v
        
        # Simple email regex pattern
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, v):
            raise ValueError("Invalid email address format")
        return v
    
    @model_validator(mode='after')
    def validate_time_required_for_daily_weekly(self):
        """Ensure time is specified for daily and weekly frequencies."""
        if self.frequency in ["daily", "weekly"] and not self.time:
            raise ValueError(f"'time' field is required for {self.frequency} frequency")
        
        if self.frequency == "hourly" and self.time:
            raise ValueError("'time' field should not be specified for hourly frequency")
        
        return self
    
    @model_validator(mode='after')
    def validate_email_settings(self):
        """Validate email notification settings."""
        if self.email_enabled:
            # Require email_frequency when email is enabled
            if not self.email_frequency:
                raise ValueError("'email_frequency' is required when email_enabled=True")
            
            # Require email_time when email is enabled
            if not self.email_time:
                raise ValueError("'email_time' is required when email_enabled=True")
            
            # Require email_day for weekly frequency
            if self.email_frequency == "weekly" and self.email_day is None:
                raise ValueError("'email_day' is required for weekly email frequency")
            
            # email_day should only be set for weekly frequency
            if self.email_frequency != "weekly" and self.email_day is not None:
                raise ValueError("'email_day' should only be specified for weekly email frequency")
        
        return self


class SubscriptionConfig(BaseModel):
    """
    Configuration for a single subscription topic.
    
    Represents a user-defined topic with independent data sources and scheduling.
    """
    
    model_config = ConfigDict(validate_assignment=True)
    
    id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique identifier in slug format (lowercase, numbers, hyphens)",
        examples=["rag-research"]
    )
    
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Display name for the subscription",
        examples=["RAG Research"]
    )
    
    enabled: bool = Field(
        default=True,
        description="Whether this subscription is active",
        examples=[True]
    )
    
    sources: SourcesConfig = Field(
        ...,
        description="Data source configurations"
    )
    
    schedule: ScheduleConfig = Field(
        ...,
        description="Crawling schedule configuration"
    )
    
    created_at: datetime = Field(
        default_factory=datetime.now,
        description="Subscription creation timestamp",
        examples=["2026-02-11T00:00:00Z"]
    )
    
    updated_at: Optional[datetime] = Field(
        default=None,
        description="Subscription last update timestamp",
        examples=["2026-02-12T00:00:00Z"]
    )
    
    @field_validator('id')
    @classmethod
    def validate_slug_format(cls, v: str) -> str:
        """Validate ID follows slug format (lowercase, numbers, hyphens)."""
        pattern = r'^[a-z0-9]+(-[a-z0-9]+)*$'
        if not re.match(pattern, v):
            raise ValueError(
                "ID must be in slug format: lowercase letters, numbers, and hyphens "
                "(e.g., 'rag-research', 'nlp-2024')"
            )
        return v


class EmailConfig(BaseModel):
    """
    Email service configuration for SMTP-based email delivery.
    
    Manages settings for sending email notifications with paper digests.
    Uses environment variables for sensitive credentials.
    """
    
    model_config = ConfigDict(validate_assignment=True)
    
    enabled: bool = Field(
        default=True,
        description="Enable email notification service",
        examples=[True]
    )
    
    smtp_host: str = Field(
        default="smtp.gmail.com",
        description="SMTP server hostname",
        examples=["smtp.gmail.com"]
    )
    
    smtp_port: int = Field(
        default=465,
        ge=1,
        le=65535,
        description="SMTP server port (465 for SSL, 587 for TLS)",
        examples=[465]
    )
    
    sender_email: str = Field(
        default="",
        description="Sender email address (loaded from EMAIL_ADDRESS environment variable)",
        examples=["noreply@example.com"]
    )
    
    sender_password: str = Field(
        default="",
        description="SMTP authentication password (loaded from EMAIL_PASSWORD environment variable)",
        examples=["xxxx-xxxx-xxxx-xxxx"]
    )
    
    @field_validator('sender_email')
    @classmethod
    def validate_sender_email_format(cls, v: str) -> str:
        """Validate email address format when provided."""
        if not v:  # Allow empty for optional loading from env
            return v
        
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, v):
            raise ValueError("Invalid email address format for sender_email")
        return v


class AppSettings(BaseModel):
    """Application server settings."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    host: str = Field(
        default="0.0.0.0",
        description="Server host address",
        examples=["0.0.0.0"]
    )
    
    port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="Server port number",
        examples=[8000]
    )
    
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Logging level",
        examples=["INFO"]
    )


class ArxivSettings(BaseModel):
    """Default ArXiv crawler settings (used when subscriptions are not defined)."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    keywords: List[str] = Field(
        default_factory=list,
        description="Default search keywords"
    )
    
    max_results: int = Field(
        default=200,
        ge=1,
        le=1000,
        description="Maximum papers to fetch"
    )
    
    poll_interval_seconds: int = Field(
        default=1800,
        ge=60,
        description="Interval between crawls in seconds"
    )
    
    timeout_seconds: int = Field(
        default=30,
        ge=5,
        le=300,
        description="HTTP request timeout"
    )
    
    max_retries: int = Field(
        default=3,
        ge=0,
        le=10,
        description="Maximum retry attempts"
    )
    
    backoff_base_seconds: float = Field(
        default=1.0,
        ge=0.1,
        description="Base delay for exponential backoff"
    )
    
    min_request_interval_seconds: float = Field(
        default=0.5,
        ge=0.1,
        description="Minimum delay between API requests"
    )


class StorageSettings(BaseModel):
    """Storage backend settings."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    vector_backend: Literal["faiss", "chromadb"] = Field(
        default="faiss",
        description="Vector database backend"
    )
    
    vector_index_path: str = Field(
        default="data/index.faiss",
        description="Path to vector index file"
    )
    
    doc_store_path: str = Field(
        default="data/papers.db",
        description="Path to document metadata database"
    )


class EmbeddingSettings(BaseModel):
    """Embedding model settings."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    model_name: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="HuggingFace model name"
    )
    
    device: Literal["auto", "cpu", "cuda", "mps"] = Field(
        default="mps",
        description="Compute device (auto-detect or specify)"
    )
    
    batch_size: int = Field(
        default=32,
        ge=1,
        le=512,
        description="Batch size for encoding"
    )
    
    show_progress: bool = Field(
        default=True,
        description="Display progress bar during encoding"
    )


class LoggingSettings(BaseModel):
    """Logging configuration."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Log level"
    )
    
    json: bool = Field(
        default=False,
        description="Output logs in JSON format"
    )
    
    file: str = Field(
        default="logs/app.log",
        description="Log file path"
    )


class AppConfig(BaseModel):
    """
    Root configuration model for the entire application.
    
    Combines all configuration sections and validates the complete config file.
    """
    
    model_config = ConfigDict(validate_assignment=True, extra='forbid')
    
    app: AppSettings = Field(
        default_factory=AppSettings,
        description="Application server settings"
    )
    
    arxiv: ArxivSettings = Field(
        default_factory=ArxivSettings,
        description="Default ArXiv crawler settings"
    )
    
    storage: StorageSettings = Field(
        default_factory=StorageSettings,
        description="Storage backend settings"
    )
    
    embedding: EmbeddingSettings = Field(
        default_factory=EmbeddingSettings,
        description="Embedding model settings"
    )
    
    logging: LoggingSettings = Field(
        default_factory=LoggingSettings,
        description="Logging configuration"
    )
    
    email: EmailConfig = Field(
        default_factory=EmailConfig,
        description="Email service configuration for sending digests"
    )
    
    subscriptions: List[SubscriptionConfig] = Field(
        default_factory=list,
        description="List of subscription topics"
    )
    
    @field_validator('subscriptions')
    @classmethod
    def validate_unique_subscription_ids(cls, v: List[SubscriptionConfig]) -> List[SubscriptionConfig]:
        """Ensure all subscription IDs are unique."""
        if not v:
            return v
        
        ids = [sub.id for sub in v]
        if len(ids) != len(set(ids)):
            duplicates = [id for id in ids if ids.count(id) > 1]
            raise ValueError(f"Duplicate subscription IDs found: {set(duplicates)}")
        
        return v
