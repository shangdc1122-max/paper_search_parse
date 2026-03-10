"""API request and response models."""
from typing import Any, Dict, List, Optional
from datetime import datetime

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(..., description="User query text")
    top_k: int = Field(10, ge=1, le=50, description="Number of results to return")


class SearchResult(BaseModel):
    id: str
    title: str | None = None
    authors: List[str] | None = None
    abstract: str | None = None
    published_date: str | None = None
    pdf_url: str | None = None
    score: float
    similarity: float | None = None
    metadata: Dict[str, Any] | None = None


class SearchResponse(BaseModel):
    results: List[SearchResult]


class HealthResponse(BaseModel):
    status: str


class UserProfileCreateRequest(BaseModel):
    user_id: str = Field(..., description="User identifier")
    keywords: List[str] = Field(..., min_length=1, description="Research keywords")


class UserProfileCreateResponse(BaseModel):
    user_id: str
    keywords: List[str]
    status: str


class UserProfileResponse(BaseModel):
    """User profile details (read response)."""
    user_id: str
    keywords: List[str]
    created_at: str | None = None
    updated_at: str | None = None


class PaperRecommendation(BaseModel):
    """Single paper recommendation with relevance score."""
    id: str
    title: str
    authors: List[str]
    abstract: str
    published_date: str
    pdf_link: str
    similarity_score: float
    recommendation_rank: int


class RecommendationResponse(BaseModel):
    """Personalized paper recommendations for a user."""
    user_id: str
    keywords: List[str]
    recommendations: List[PaperRecommendation]
    total_count: int


# ========================================
# Subscription Management Schemas
# ========================================

class ArxivSourceConfigSchema(BaseModel):
    """ArXiv data source configuration."""
    keywords: List[str] = Field(..., min_length=1)
    max_results: Optional[int] = Field(None, ge=1, le=500)


class GithubSourceConfigSchema(BaseModel):
    """GitHub data source configuration."""
    topics: Optional[List[str]] = None
    keywords: Optional[List[str]] = None
    min_stars: Optional[int] = Field(None, ge=0, le=10000)
    languages: Optional[List[str]] = None


class SourcesConfigSchema(BaseModel):
    """Combined data sources configuration."""
    arxiv: Optional[ArxivSourceConfigSchema] = None
    github: Optional[GithubSourceConfigSchema] = None


class ScheduleConfigSchema(BaseModel):
    """Crawling schedule configuration."""
    frequency: str = Field(..., pattern="^(hourly|daily|weekly)$")
    time: Optional[str] = Field(None, pattern="^([0-1][0-9]|2[0-3]):[0-5][0-9]$")
    priority: str = Field(..., pattern="^(high|medium|low)$")


class SubscriptionResponse(BaseModel):
    """Subscription details response."""
    id: str
    name: str
    enabled: bool
    sources: SourcesConfigSchema
    schedule: ScheduleConfigSchema
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class CreateSubscriptionRequest(BaseModel):
    """Create subscription request."""
    name: str = Field(..., min_length=1, max_length=200)
    enabled: bool = True
    sources: SourcesConfigSchema
    schedule: ScheduleConfigSchema


class UpdateSubscriptionRequest(BaseModel):
    """Update subscription request."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    enabled: Optional[bool] = None
    sources: Optional[SourcesConfigSchema] = None
    schedule: Optional[ScheduleConfigSchema] = None


class SyncSubscriptionResponse(BaseModel):
    """Sync subscription response."""
    subscription_id: str
    status: str
    message: str
    papers_fetched: Optional[int] = None
