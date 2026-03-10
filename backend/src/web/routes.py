"""API route registration."""
import html
import re
import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, FastAPI, HTTPException, BackgroundTasks, Query, Depends
from datetime import datetime
from loguru import logger

from src.profiling.user_profiler import UserProfiler
from src.services.subscription_service import SubscriptionService
from src.config.loader import CONFIG
from src.scheduler import GLOBAL_SCHEDULER
from src.services.email_service import get_email_service
from src.web.auth import verify_api_key, require_permissions
from src.storage.schemas import APIKey
from src.config.schemas import (
    SubscriptionConfig,
    ArxivSourceConfig,
    GithubSourceConfig,
    SourcesConfig,
    ScheduleConfig,
)
from src.web.schemas import (
    HealthResponse,
    PaperRecommendation,
    RecommendationResponse,
    SearchRequest,
    SearchResponse,
    UserProfileCreateRequest,
    UserProfileCreateResponse,
    UserProfileResponse,
    SubscriptionResponse,
    CreateSubscriptionRequest,
    UpdateSubscriptionRequest,
    SyncSubscriptionResponse,
    SourcesConfigSchema,
    ScheduleConfigSchema,
    ArxivSourceConfigSchema,
    GithubSourceConfigSchema,
)


# Email logging is now handled in EmailLog table (database)
# Legacy in-memory log removed


def _html_to_text(html_content: str) -> str:
    """Convert HTML to plain text for preview responses."""
    text = re.sub(r"<\s*br\s*/?>", "\n", html_content, flags=re.IGNORECASE)
    text = re.sub(r"</p>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def register_routes(app: FastAPI) -> None:
    router = APIRouter()

    @router.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @router.post("/search", response_model=SearchResponse)
    def search(payload: SearchRequest) -> SearchResponse:
        """Search papers from database by keywords (multi-source)."""
        from src.database.connection import get_session
        from src.storage.schemas import Paper
        from sqlalchemy import or_
        
        with get_session() as session:
            # Simple keyword search in title and abstract
            query = session.query(Paper)
            search_terms = payload.query.lower().split()
            
            # Build OR conditions for each search term
            filters = []
            for term in search_terms:
                filters.append(Paper.title.ilike(f"%{term}%"))
                filters.append(Paper.abstract.ilike(f"%{term}%"))
            
            if filters:
                query = query.filter(or_(*filters))
            
            # Order by citation count (if available) then by most recent
            papers = query.order_by(
                Paper.citation_count.desc().nullslast(),
                Paper.published_at.desc()
            ).limit(payload.top_k).all()
            
            results = [
                {
                    "id": paper.primary_id,
                    "title": paper.title,
                    "authors": paper.authors or [],
                    "abstract": paper.abstract or "",
                    "published_date": paper.published_at if paper.published_at else "",
                    "pdf_url": paper.pdf_url or "",
                    "score": 1.0,  # Simple match score
                    "source": paper.source,
                    "citation_count": paper.citation_count or 0,
                }
                for paper in papers
            ]

        return SearchResponse(results=results)

    @router.post("/profiles", response_model=UserProfileCreateResponse)
    def create_profile(payload: UserProfileCreateRequest) -> UserProfileCreateResponse:
        profiler = UserProfiler(user_id=payload.user_id)
        profiler.create_from_keywords(payload.keywords)
        return UserProfileCreateResponse(
            user_id=payload.user_id,
            keywords=payload.keywords,
            status="created",
        )

    @router.get("/profiles/{user_id}", response_model=UserProfileResponse)
    def get_profile(user_id: str) -> UserProfileResponse:
        """Get user profile with keywords and metadata."""
        profiler = UserProfiler(user_id=user_id)
        profile = profiler.get_profile()
        
        if not profile:
            raise HTTPException(status_code=404, detail=f"Profile not found for user {user_id}")
        
        return UserProfileResponse(
            user_id=profile["user_id"],
            keywords=profile["keywords"],
            created_at=profile["created_at"],
            updated_at=profile["updated_at"],
        )

    @router.get("/recommend", response_model=RecommendationResponse)
    def get_recommendations(user_id: str, top_k: int = 5) -> RecommendationResponse:
        """Get personalized paper recommendations based on user profile."""
        # Get user profile
        profiler = UserProfiler(user_id=user_id)
        profile = profiler.get_profile()
        
        if not profile:
            raise HTTPException(status_code=404, detail=f"Profile not found for user {user_id}")
        
        keywords = profile["keywords"]
        if not keywords:
            raise HTTPException(status_code=400, detail=f"User {user_id} has no keywords in profile")
        
        # Search for papers based on user keywords using database (multi-source)
        from src.database.connection import get_session
        from src.storage.schemas import Paper
        from sqlalchemy import or_
        
        with get_session() as session:
            query = session.query(Paper)
            
            # Build OR conditions for keywords
            filters = []
            for keyword in keywords:
                filters.append(Paper.title.ilike(f"%{keyword}%"))
                filters.append(Paper.abstract.ilike(f"%{keyword}%"))
            
            if filters:
                query = query.filter(or_(*filters))
            
            # Order by citation count then by recency
            papers = query.order_by(
                Paper.citation_count.desc().nullslast(),
                Paper.published_at.desc()
            ).limit(top_k).all()
            
            # Convert to recommendation format with rank
            recommendations = [
                PaperRecommendation(
                    id=paper.primary_id,
                    title=paper.title,
                    authors=paper.authors or [],
                    abstract=paper.abstract or "",
                    published_date=paper.published_at if paper.published_at else "",
                    pdf_link=paper.pdf_url or "",
                    similarity_score=1.0,
                    recommendation_rank=idx + 1,
                )
                for idx, paper in enumerate(papers)
            ]
        
        return RecommendationResponse(
            user_id=user_id,
            keywords=keywords,
            recommendations=recommendations,
            total_count=len(recommendations),
        )

    # ========================================
    # Subscription Management Routes
    # ========================================
    
    @router.get(
        "/subscriptions",
        response_model=List[SubscriptionResponse],
        summary="List all subscriptions",
        description="Retrieve all subscriptions with optional filtering by enabled status"
    )
    def list_subscriptions(
        enabled_only: bool = Query(False, description="Filter to only enabled subscriptions")
    ) -> List[SubscriptionResponse]:
        """Get all subscriptions from database.
        
        Args:
            enabled_only: If True, only return enabled subscriptions
            
        Returns:
            List of subscription objects
        """
        logger.info("API: Listing subscriptions", enabled_only=enabled_only)
        
        try:
            subscriptions = SubscriptionService.list_subscriptions(enabled_only=enabled_only)
            
            # Convert Pydantic models to response schema
            response = []
            for sub in subscriptions:
                sources_dict = {}
                if sub.sources.arxiv:
                    sources_dict["arxiv"] = ArxivSourceConfigSchema(
                        keywords=sub.sources.arxiv.keywords,
                        max_results=sub.sources.arxiv.max_results,
                    )
                if sub.sources.github:
                    sources_dict["github"] = GithubSourceConfigSchema(
                        topics=sub.sources.github.topics,
                        keywords=sub.sources.github.keywords,
                        min_stars=sub.sources.github.min_stars,
                        languages=sub.sources.github.languages,
                    )
                
                response.append(
                    SubscriptionResponse(
                        id=sub.id,
                        name=sub.name,
                        enabled=sub.enabled,
                        sources=SourcesConfigSchema(**sources_dict),
                        schedule=ScheduleConfigSchema(
                            frequency=sub.schedule.frequency,
                            time=sub.schedule.time,
                            priority=sub.schedule.priority,
                        ),
                        created_at=sub.created_at.isoformat() if sub.created_at else None,
                        updated_at=sub.updated_at.isoformat() if sub.updated_at else None,
                    )
                )
            
            logger.info("API: Subscriptions retrieved successfully", count=len(response))
            return response
            
        except Exception as exc:
            logger.error("API: Failed to list subscriptions", error=str(exc))
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

    @router.get(
        "/subscriptions/{subscription_id}",
        response_model=SubscriptionResponse,
        summary="Get a subscription",
        description="Retrieve a specific subscription by its ID"
    )
    def get_subscription(subscription_id: str) -> SubscriptionResponse:
        """Get a specific subscription by ID.
        
        Args:
            subscription_id: Unique subscription identifier
            
        Returns:
            Subscription object
            
        Raises:
            404: Subscription not found
        """
        logger.info("API: Getting subscription", subscription_id=subscription_id)
        
        try:
            subscription = SubscriptionService.get_subscription(subscription_id)
            
            if not subscription:
                logger.warning("API: Subscription not found", subscription_id=subscription_id)
                raise HTTPException(
                    status_code=404,
                    detail=f"Subscription '{subscription_id}' not found"
                )
            
            # Convert to response schema
            sources_dict = {}
            if subscription.sources.arxiv:
                sources_dict["arxiv"] = ArxivSourceConfigSchema(
                    keywords=subscription.sources.arxiv.keywords,
                    max_results=subscription.sources.arxiv.max_results,
                )
            if subscription.sources.github:
                sources_dict["github"] = GithubSourceConfigSchema(
                    topics=subscription.sources.github.topics,
                    keywords=subscription.sources.github.keywords,
                    min_stars=subscription.sources.github.min_stars,
                    languages=subscription.sources.github.languages,
                )
            
            response = SubscriptionResponse(
                id=subscription.id,
                name=subscription.name,
                enabled=subscription.enabled,
                sources=SourcesConfigSchema(**sources_dict),
                schedule=ScheduleConfigSchema(
                    frequency=subscription.schedule.frequency,
                    time=subscription.schedule.time,
                    priority=subscription.schedule.priority,
                ),
                created_at=subscription.created_at.isoformat() if subscription.created_at else None,
                updated_at=subscription.updated_at.isoformat() if subscription.updated_at else None,
            )
            
            logger.info("API: Subscription retrieved successfully", subscription_id=subscription_id)
            return response
            
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("API: Failed to get subscription", subscription_id=subscription_id, error=str(exc))
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

    @router.post(
        "/subscriptions",
        response_model=SubscriptionResponse,
        status_code=201,
        summary="Create a subscription",
        description="Create a new subscription with the provided configuration"
    )
    def create_subscription(
        payload: CreateSubscriptionRequest,
        api_key: APIKey = Depends(require_permissions(["write"]))
    ) -> SubscriptionResponse:
        """Create a new subscription.
        
        Args:
            payload: Subscription creation request
            
        Returns:
            Created subscription object
            
        Raises:
            409: Subscription ID already exists
            422: Invalid request data
        """
        logger.info("API: Creating subscription", name=payload.name)
        
        try:
            # Generate unique ID from name
            subscription_id = str(uuid.uuid4())[:8] + "-" + payload.name.lower().replace(" ", "-")
            
            # Build sources config
            sources_dict = {}
            if payload.sources.arxiv:
                sources_dict["arxiv"] = ArxivSourceConfig(
                    keywords=payload.sources.arxiv.keywords,
                    max_results=payload.sources.arxiv.max_results,
                )
            if payload.sources.github:
                sources_dict["github"] = GithubSourceConfig(
                    topics=payload.sources.github.topics,
                    keywords=payload.sources.github.keywords,
                    min_stars=payload.sources.github.min_stars,
                    languages=payload.sources.github.languages,
                )
            
            # Create SubscriptionConfig
            config = SubscriptionConfig(
                id=subscription_id,
                name=payload.name,
                enabled=payload.enabled,
                sources=SourcesConfig(**sources_dict),
                schedule=ScheduleConfig(
                    frequency=payload.schedule.frequency,
                    time=payload.schedule.time,
                    priority=payload.schedule.priority,
                ),
                created_at=datetime.utcnow(),
            )
            
            # Save to database
            created = SubscriptionService.create_subscription(config)
            
            # Convert to response schema
            sources_response = {}
            if created.sources.arxiv:
                sources_response["arxiv"] = ArxivSourceConfigSchema(
                    keywords=created.sources.arxiv.keywords,
                    max_results=created.sources.arxiv.max_results,
                )
            if created.sources.github:
                sources_response["github"] = GithubSourceConfigSchema(
                    topics=created.sources.github.topics,
                    keywords=created.sources.github.keywords,
                    min_stars=created.sources.github.min_stars,
                    languages=created.sources.github.languages,
                )
            
            response = SubscriptionResponse(
                id=created.id,
                name=created.name,
                enabled=created.enabled,
                sources=SourcesConfigSchema(**sources_response),
                schedule=ScheduleConfigSchema(
                    frequency=created.schedule.frequency,
                    time=created.schedule.time,
                    priority=created.schedule.priority,
                ),
                created_at=created.created_at.isoformat() if created.created_at else None,
                updated_at=created.updated_at.isoformat() if created.updated_at else None,
            )
            
            logger.success("API: Subscription created successfully", subscription_id=created.id)
            
            # Reload scheduler to pick up new subscription
            try:
                GLOBAL_SCHEDULER.reload_jobs()
                logger.info("Scheduler reloaded after subscription creation")
            except Exception as e:
                logger.warning(f"Failed to reload scheduler: {e}")
            
            return response
            
        except ValueError as exc:
            logger.warning("API: Subscription creation conflict", error=str(exc))
            raise HTTPException(status_code=409, detail=str(exc))
        except Exception as exc:
            logger.error("API: Failed to create subscription", error=str(exc))
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

    @router.put(
        "/subscriptions/{subscription_id}",
        response_model=SubscriptionResponse,
        summary="Update a subscription",
        description="Update an existing subscription's configuration"
    )
    def update_subscription(
        subscription_id: str, 
        payload: UpdateSubscriptionRequest,
        api_key: APIKey = Depends(require_permissions(["write"]))
    ) -> SubscriptionResponse:
        """Update an existing subscription.
        
        Args:
            subscription_id: Unique subscription identifier
            payload: Fields to update
            
        Returns:
            Updated subscription object
            
        Raises:
            404: Subscription not found
            422: Invalid update data
        """
        logger.info("API: Updating subscription", subscription_id=subscription_id)
        
        try:
            # Build update dictionary
            updates: Dict[str, any] = {}
            
            if payload.name is not None:
                updates["name"] = payload.name
            
            if payload.enabled is not None:
                updates["enabled"] = payload.enabled
            
            if payload.sources is not None:
                sources_dict = {}
                if payload.sources.arxiv:
                    sources_dict["arxiv"] = {
                        "keywords": payload.sources.arxiv.keywords,
                        "max_results": payload.sources.arxiv.max_results,
                    }
                if payload.sources.github:
                    sources_dict["github"] = {
                        "topics": payload.sources.github.topics,
                        "keywords": payload.sources.github.keywords,
                        "min_stars": payload.sources.github.min_stars,
                        "languages": payload.sources.github.languages,
                    }
                updates["sources_config"] = sources_dict
            
            if payload.schedule is not None:
                updates["schedule_config"] = {
                    "frequency": payload.schedule.frequency,
                    "time": payload.schedule.time,
                    "priority": payload.schedule.priority,
                }
            
            # Update in database
            updated = SubscriptionService.update_subscription(subscription_id, updates)
            
            # Convert to response schema
            sources_response = {}
            if updated.sources.arxiv:
                sources_response["arxiv"] = ArxivSourceConfigSchema(
                    keywords=updated.sources.arxiv.keywords,
                    max_results=updated.sources.arxiv.max_results,
                )
            if updated.sources.github:
                sources_response["github"] = GithubSourceConfigSchema(
                    topics=updated.sources.github.topics,
                    keywords=updated.sources.github.keywords,
                    min_stars=updated.sources.github.min_stars,
                    languages=updated.sources.github.languages,
                )
            
            response = SubscriptionResponse(
                id=updated.id,
                name=updated.name,
                enabled=updated.enabled,
                sources=SourcesConfigSchema(**sources_response),
                schedule=ScheduleConfigSchema(
                    frequency=updated.schedule.frequency,
                    time=updated.schedule.time,
                    priority=updated.schedule.priority,
                ),
                created_at=updated.created_at.isoformat() if updated.created_at else None,
                updated_at=updated.updated_at.isoformat() if updated.updated_at else None,
            )
            
            logger.success("API: Subscription updated successfully", subscription_id=subscription_id)
            
            # Reload scheduler to reflect updated subscription
            try:
                GLOBAL_SCHEDULER.reload_jobs()
                logger.info("Scheduler reloaded after subscription update")
            except Exception as e:
                logger.warning(f"Failed to reload scheduler: {e}")
            
            return response
            
        except ValueError as exc:
            logger.warning("API: Subscription not found for update", subscription_id=subscription_id)
            raise HTTPException(status_code=404, detail=str(exc))
        except Exception as exc:
            logger.error("API: Failed to update subscription", subscription_id=subscription_id, error=str(exc))
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

    @router.delete(
        "/subscriptions/{subscription_id}",
        status_code=204,
        summary="Delete a subscription",
        description="Delete an existing subscription by ID"
    )
    def delete_subscription(
        subscription_id: str,
        api_key: APIKey = Depends(require_permissions(["write"]))
    ) -> None:
        """Delete a subscription.
        
        Args:
            subscription_id: Unique subscription identifier
            
        Raises:
            404: Subscription not found
        """
        logger.info("API: Deleting subscription", subscription_id=subscription_id)
        
        try:
            SubscriptionService.delete_subscription(subscription_id)
            logger.success("API: Subscription deleted successfully", subscription_id=subscription_id)
            
            # Reload scheduler to remove deleted subscription's jobs
            try:
                GLOBAL_SCHEDULER.reload_jobs()
                logger.info("Scheduler reloaded after subscription deletion")
            except Exception as e:
                logger.warning(f"Failed to reload scheduler: {e}")
            
            return None
            
        except ValueError as exc:
            logger.warning("API: Subscription not found for deletion", subscription_id=subscription_id)
            raise HTTPException(status_code=404, detail=str(exc))
        except Exception as exc:
            logger.error("API: Failed to delete subscription", subscription_id=subscription_id, error=str(exc))
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

    @router.post(
        "/subscriptions/{subscription_id}/sync",
        response_model=Dict[str, str],
        status_code=202,
        summary="Sync a subscription",
        description="Trigger asynchronous synchronization (crawling) for a subscription"
    )
    def sync_subscription(
        subscription_id: str,
        background_tasks: BackgroundTasks
    ) -> Dict[str, str]:
        """Trigger synchronization for a subscription.
        
        Args:
            subscription_id: Unique subscription identifier
            background_tasks: FastAPI background tasks manager
            
        Returns:
            Job ID and status information
            
        Raises:
            404: Subscription not found
            422: Subscription is disabled
        """
        logger.info("API: Triggering sync for subscription", subscription_id=subscription_id)
        
        try:
            task_id = SubscriptionService.trigger_sync(subscription_id)
            
            response = {
                "job_id": task_id,
                "status": "queued",
                "message": f"Synchronization task queued for subscription '{subscription_id}'"
            }
            
            logger.success("API: Sync triggered successfully", subscription_id=subscription_id, task_id=task_id)
            return response
            
        except ValueError as exc:
            logger.warning("API: Failed to trigger sync", subscription_id=subscription_id, error=str(exc))
            raise HTTPException(status_code=404, detail=str(exc))
        except Exception as exc:
            logger.error("API: Failed to trigger sync", subscription_id=subscription_id, error=str(exc))
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

    @router.get(
        "/scheduler/status",
        response_model=Dict[str, Any],
        summary="Get scheduler status",
        description="Get the current status of the paper scheduler and all scheduled jobs"
    )
    def get_scheduler_status() -> Dict[str, Any]:
        """Get scheduler status including all scheduled jobs.
        
        Returns:
            Scheduler status with running state and job details
            
        Raises:
            500: Scheduler error
        """
        logger.info("API: Getting scheduler status")
        
        try:
            status = GLOBAL_SCHEDULER.get_status()
            
            # Enhance job information with subscription details
            enhanced_jobs = []
            for job in status.get('jobs', []):
                job_id = job['id']
                
                # Parse job type and subscription_id from job_id
                # Format: "crawl_{subscription_id}" or "email_{subscription_id}"
                if job_id.startswith('crawl_'):
                    job_type = 'crawl'
                    subscription_id = job_id[6:]  # Remove 'crawl_' prefix
                elif job_id.startswith('email_'):
                    job_type = 'email'
                    subscription_id = job_id[6:]  # Remove 'email_' prefix
                else:
                    # Unknown job type, keep original format
                    enhanced_jobs.append(job)
                    continue
                
                # Get subscription name
                subscription_name = job['name'].replace('Crawl: ', '').replace('Email: ', '')
                
                enhanced_jobs.append({
                    'id': job_id,
                    'subscription_id': subscription_id,
                    'subscription_name': subscription_name,
                    'type': job_type,
                    'next_run_time': job['next_run_time'],
                    'trigger': job['trigger']
                })
            
            response = {
                'running': status['running'],
                'total_jobs': status['total_jobs'],
                'jobs': enhanced_jobs
            }
            
            logger.success("API: Scheduler status retrieved", total_jobs=status['total_jobs'])
            return response
            
        except Exception as exc:
            logger.error("API: Failed to get scheduler status", error=str(exc))
            raise HTTPException(status_code=500, detail=f"Scheduler error: {str(exc)}")

    @router.post(
        "/scheduler/trigger/{subscription_id}",
        response_model=Dict[str, Any],
        status_code=200,
        summary="Manually trigger crawl",
        description="Manually trigger a crawl job for a specific subscription immediately"
    )
    def trigger_crawl(
        subscription_id: str
    ) -> Dict[str, Any]:
        """Manually trigger a crawl job for a subscription.
        
        Args:
            subscription_id: Unique subscription identifier
            
        Returns:
            Trigger status and timestamp
            
        Raises:
            404: Subscription not found
            500: Scheduler error
        """
        logger.info("API: Manual crawl trigger requested", subscription_id=subscription_id)
        
        try:
            result = GLOBAL_SCHEDULER.trigger_crawl_now(subscription_id)
            
            response = {
                'status': result['status'],
                'subscription_id': result['subscription_id'],
                'subscription_name': result['subscription_name'],
                'timestamp': result['timestamp'],
                'message': 'Crawl job triggered manually'
            }
            
            logger.success("API: Crawl triggered successfully", subscription_id=subscription_id)
            return response
            
        except ValueError as exc:
            logger.warning("API: Subscription not found for trigger", subscription_id=subscription_id)
            raise HTTPException(status_code=404, detail=f"Subscription not found: {subscription_id}")
        except Exception as exc:
            logger.error("API: Failed to trigger crawl", subscription_id=subscription_id, error=str(exc))
            raise HTTPException(status_code=500, detail=f"Scheduler error: {str(exc)}")

    @router.post(
        "/scheduler/reload",
        response_model=Dict[str, Any],
        status_code=200,
        summary="Reload scheduler jobs",
        description="Reload all scheduled jobs from database (call after subscription changes)"
    )
    def reload_scheduler() -> Dict[str, Any]:
        """Reload all scheduled jobs from the database.
        
        This should be called after creating, updating, or deleting subscriptions
        to ensure the scheduler reflects the latest configuration.
        
        Returns:
            Reload status and job count
            
        Raises:
            500: Scheduler error
        """
        logger.info("API: Scheduler reload requested")
        
        try:
            GLOBAL_SCHEDULER.reload_jobs()
            status = GLOBAL_SCHEDULER.get_status()
            
            response = {
                'status': 'reloaded',
                'jobs_count': status['total_jobs'],
                'timestamp': datetime.utcnow().isoformat() + 'Z'
            }
            
            logger.success("API: Scheduler reloaded", jobs_count=status['total_jobs'])
            return response
            
        except Exception as exc:
            logger.error("API: Failed to reload scheduler", error=str(exc))
            raise HTTPException(status_code=500, detail=f"Scheduler error: {str(exc)}")

    @router.post("/api/v1/email/send-digest/{subscription_id}")
    def send_subscription_digest(
        subscription_id: str,
        days: int = Query(7, ge=1, le=30),
        force: bool = Query(False),
        api_key: APIKey = Depends(require_permissions(["write"]))
    ) -> Dict[str, Any]:
        """Manually send subscription digest email."""
        logger.info("API: Send digest requested", subscription_id=subscription_id, days=days, force=force)

        subscription = SubscriptionService.get_subscription(subscription_id)
        if not subscription:
            raise HTTPException(status_code=404, detail=f"Subscription not found: {subscription_id}")

        if not CONFIG.email.sender_email or not CONFIG.email.sender_password:
            raise HTTPException(
                status_code=400,
                detail="Email service not configured. Set EMAIL_SENDER_EMAIL and EMAIL_SENDER_PASSWORD.",
            )

        email_service = get_email_service(config=CONFIG)
        papers = email_service._fetch_papers_for_email(subscription_id, days)
        success = email_service.send_subscription_digest(subscription_id, days)

        recipient = subscription.schedule.email_recipient
        timestamp = datetime.utcnow().isoformat() + "Z"

        # Logging is now handled in EmailService._log_email_send()

        if not success:
            raise HTTPException(status_code=500, detail="Email send failed")

        return {
            "success": True,
            "message": "Email sent successfully",
            "subscription_id": subscription_id,
            "papers_count": len(papers),
            "recipient": recipient,
            "timestamp": timestamp,
        }

    @router.get("/api/v1/email/preview/{subscription_id}")
    def preview_subscription_email(
        subscription_id: str,
        days: int = Query(7, ge=1, le=30),
    ) -> Dict[str, Any]:
        """Preview email HTML without sending."""
        subscription = SubscriptionService.get_subscription(subscription_id)
        if not subscription:
            raise HTTPException(status_code=404, detail=f"Subscription not found: {subscription_id}")

        email_service = get_email_service(config=CONFIG)
        papers = email_service._fetch_papers_for_email(subscription_id, days)
        if papers:
            html_preview = email_service._render_email_html(subscription.name, papers)
        else:
            html_preview = email_service._render_no_papers_email(subscription.name)

        return {
            "subscription_id": subscription_id,
            "papers_count": len(papers),
            "html_preview": html_preview,
            "plain_text": _html_to_text(html_preview),
        }

    @router.get("/api/v1/email/stats/{subscription_id}")
    def get_email_send_stats(
        subscription_id: str,
        limit: int = Query(10),
    ) -> Dict[str, Any]:
        """Get email send stats for a subscription from database."""
        from src.database.connection import get_session
        from src.storage.schemas import EmailLog
        
        with get_session() as session:
            # Query recent logs from database
            logs = session.query(EmailLog).filter(
                EmailLog.subscription_id == subscription_id
            ).order_by(
                EmailLog.timestamp.desc()
            ).limit(limit).all()
            
            # Convert to response format
            history = [
                {
                    "timestamp": log.timestamp.isoformat() + "Z",
                    "papers_count": log.papers_count,
                    "recipient": log.recipient_email,
                    "status": log.status,
                    "error": log.error_message,
                }
                for log in logs
            ]
            
            # Find last successful send
            last_sent = None
            for log in logs:
                if log.status == "success":
                    last_sent = log.timestamp.isoformat() + "Z"
                    break
            
            # Calculate total sends and success rate
            total_count = session.query(EmailLog).filter(
                EmailLog.subscription_id == subscription_id
            ).count()
            
            success_count = session.query(EmailLog).filter(
                EmailLog.subscription_id == subscription_id,
                EmailLog.status == "success"
            ).count()

        return {
            "subscription_id": subscription_id,
            "total_sent": total_count,
            "success_count": success_count,
            "success_rate": success_count / total_count if total_count > 0 else 0.0,
            "last_sent": last_sent,
            "recent_sends": history,
        }

    @router.post(
        "/email/send-test",
        response_model=Dict[str, Any],
        status_code=200,
        summary="Send test email",
        description="Send a test email digest for a subscription to verify email configuration"
    )
    def send_test_email(
        subscription_id: str = Query(..., description="Subscription ID to send digest for"),
        recipient: Optional[str] = Query(None, description="Recipient email (uses subscription config if not provided)"),
        days: int = Query(7, ge=1, le=30, description="Number of days to look back for papers")
    ) -> Dict[str, Any]:
        """Send a test email digest for a subscription.
        
        This endpoint allows testing the email configuration by sending a digest
        with recent papers from the specified subscription.
        
        Args:
            subscription_id: ID of the subscription to send digest for
            recipient: Optional recipient email (defaults to subscription's email_recipient)
            days: Number of days to look back for papers (default: 7)
            
        Returns:
            Email send status and details
            
        Raises:
            404: Subscription not found
            400: Email not configured or invalid configuration
            500: Email service error
        """
        logger.info("API: Test email requested", subscription_id=subscription_id, recipient=recipient)
        
        try:
            # Get subscription configuration
            subscription = SubscriptionService.get_subscription(subscription_id)
            if not subscription:
                logger.warning("API: Subscription not found", subscription_id=subscription_id)
                raise HTTPException(status_code=404, detail=f"Subscription not found: {subscription_id}")
            
            # Determine recipient
            if not recipient:
                recipient = subscription.schedule.email_recipient
                if not recipient:
                    logger.warning("API: No recipient specified", subscription_id=subscription_id)
                    raise HTTPException(
                        status_code=400, 
                        detail="No recipient specified. Provide 'recipient' parameter or configure email_recipient in subscription."
                    )
            
            # Initialize email service
            email_service = get_email_service(config=CONFIG)
            
            # Check if email is configured
            if not CONFIG.email.sender_email or not CONFIG.email.sender_password:
                logger.error("API: Email not configured")
                raise HTTPException(
                    status_code=400,
                    detail="Email service not configured. Set EMAIL_SENDER_EMAIL and EMAIL_SENDER_PASSWORD environment variables."
                )
            
            # Send test email
            logger.info("API: Sending test email", subscription_id=subscription_id, recipient=recipient, days=days)
            success = email_service.send_digest(
                subscription_id=subscription_id,
                recipient=recipient,
                days=days
            )
            
            if success:
                response = {
                    'status': 'sent',
                    'subscription_id': subscription_id,
                    'subscription_name': subscription.name,
                    'recipient': recipient,
                    'days': days,
                    'smtp_host': CONFIG.email.smtp_host,
                    'timestamp': datetime.utcnow().isoformat() + 'Z'
                }
                logger.success("API: Test email sent successfully", recipient=recipient)
                return response
            else:
                logger.error("API: Failed to send test email", subscription_id=subscription_id)
                raise HTTPException(status_code=500, detail="Failed to send email. Check logs for details.")
                
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("API: Email service error", error=str(exc))
            raise HTTPException(status_code=500, detail=f"Email service error: {str(exc)}")

    app.include_router(router)
