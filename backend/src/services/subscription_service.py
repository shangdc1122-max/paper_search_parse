"""Subscription management service - CRUD operations for subscriptions."""
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from loguru import logger
from sqlalchemy.exc import IntegrityError

from src.config.schemas import SubscriptionConfig
from src.database.connection import get_session
from src.storage.schemas import Subscription


class SubscriptionService:
    """Business logic for subscription management.
    
    Provides CRUD operations for managing research topic subscriptions,
    with database persistence and background sync capabilities.
    """

    @staticmethod
    def list_subscriptions(enabled_only: bool = False) -> List[SubscriptionConfig]:
        """List all subscriptions from database.
        
        Args:
            enabled_only: If True, only return enabled subscriptions
            
        Returns:
            List of SubscriptionConfig objects, ordered by created_at DESC
        """
        logger.debug("Listing subscriptions", enabled_only=enabled_only)
        
        try:
            with get_session() as session:
                query = session.query(Subscription)
                
                if enabled_only:
                    query = query.filter(Subscription.enabled == True)
                
                subscriptions = query.order_by(Subscription.created_at.desc()).all()
                
                result = [sub.to_pydantic() for sub in subscriptions]
                logger.info("Retrieved subscriptions", count=len(result), enabled_only=enabled_only)
                return result
                
        except Exception as exc:
            logger.error("Failed to list subscriptions", error=str(exc))
            raise

    @staticmethod
    def get_subscription(subscription_id: str) -> Optional[SubscriptionConfig]:
        """Get a single subscription by ID.
        
        Args:
            subscription_id: Unique subscription identifier
            
        Returns:
            SubscriptionConfig if found, None otherwise
        """
        logger.debug("Getting subscription", subscription_id=subscription_id)
        
        try:
            with get_session() as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == subscription_id
                ).first()
                
                if subscription:
                    logger.info("Subscription found", subscription_id=subscription_id)
                    return subscription.to_pydantic()
                else:
                    logger.warning("Subscription not found", subscription_id=subscription_id)
                    return None
                    
        except Exception as exc:
            logger.error("Failed to get subscription", subscription_id=subscription_id, error=str(exc))
            raise

    @staticmethod
    def create_subscription(config: SubscriptionConfig) -> SubscriptionConfig:
        """Create a new subscription.
        
        Args:
            config: SubscriptionConfig with subscription details
            
        Returns:
            Created SubscriptionConfig
            
        Raises:
            ValueError: If subscription ID already exists
        """
        logger.info("Creating subscription", subscription_id=config.id, name=config.name)
        
        try:
            with get_session() as session:
                # Check if ID already exists
                existing = session.query(Subscription).filter(
                    Subscription.id == config.id
                ).first()
                
                if existing:
                    raise ValueError(f"Subscription with ID '{config.id}' already exists")
                
                # Create new subscription
                subscription = Subscription.from_pydantic(config)
                session.add(subscription)
                session.commit()
                session.refresh(subscription)
                
                result = subscription.to_pydantic()
                logger.success(
                    "Subscription created successfully",
                    subscription_id=result.id,
                    name=result.name
                )
                return result
                
        except ValueError:
            raise
        except IntegrityError as exc:
            logger.error("Database integrity error", subscription_id=config.id, error=str(exc))
            raise ValueError(f"Failed to create subscription: {str(exc)}")
        except Exception as exc:
            logger.error("Failed to create subscription", subscription_id=config.id, error=str(exc))
            raise

    @staticmethod
    def update_subscription(
        subscription_id: str, 
        updates: Dict[str, Any]
    ) -> SubscriptionConfig:
        """Update an existing subscription.
        
        Args:
            subscription_id: Unique subscription identifier
            updates: Dictionary of fields to update (name, enabled, sources_config, schedule_config)
            
        Returns:
            Updated SubscriptionConfig
            
        Raises:
            ValueError: If subscription not found or validation fails
        """
        logger.info("Updating subscription", subscription_id=subscription_id, updates=list(updates.keys()))
        
        try:
            with get_session() as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == subscription_id
                ).first()
                
                if not subscription:
                    raise ValueError(f"Subscription '{subscription_id}' not found")
                
                # Update allowed fields
                allowed_fields = {"name", "enabled", "sources_config", "schedule_config"}
                for field, value in updates.items():
                    if field in allowed_fields and value is not None:
                        setattr(subscription, field, value)
                
                # Update timestamp
                subscription.updated_at = datetime.utcnow()
                
                session.commit()
                session.refresh(subscription)
                
                # Validate updated configuration
                result = subscription.to_pydantic()
                
                logger.success(
                    "Subscription updated successfully",
                    subscription_id=subscription_id,
                    fields_updated=list(updates.keys())
                )
                return result
                
        except ValueError:
            raise
        except Exception as exc:
            logger.error("Failed to update subscription", subscription_id=subscription_id, error=str(exc))
            raise

    @staticmethod
    def delete_subscription(subscription_id: str) -> None:
        """Delete a subscription.
        
        Args:
            subscription_id: Unique subscription identifier
            
        Raises:
            ValueError: If subscription not found
        """
        logger.info("Deleting subscription", subscription_id=subscription_id)
        
        try:
            with get_session() as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == subscription_id
                ).first()
                
                if not subscription:
                    raise ValueError(f"Subscription '{subscription_id}' not found")
                
                session.delete(subscription)
                session.commit()
                
                logger.success("Subscription deleted successfully", subscription_id=subscription_id)
                
        except ValueError:
            raise
        except Exception as exc:
            logger.error("Failed to delete subscription", subscription_id=subscription_id, error=str(exc))
            raise

    @staticmethod
    def trigger_sync(subscription_id: str) -> str:
        """Trigger asynchronous synchronization for a subscription.
        
        This method initiates a background task to crawl papers based on
        the subscription's configuration.
        
        Args:
            subscription_id: Unique subscription identifier
            
        Returns:
            Task ID (string UUID) for tracking the sync job
            
        Raises:
            ValueError: If subscription not found or disabled
        """
        logger.info("Triggering sync for subscription", subscription_id=subscription_id)
        
        try:
            with get_session() as session:
                subscription = session.query(Subscription).filter(
                    Subscription.id == subscription_id
                ).first()
                
                if not subscription:
                    raise ValueError(f"Subscription '{subscription_id}' not found")
                
                if not subscription.enabled:
                    raise ValueError(f"Subscription '{subscription_id}' is disabled")
                
                # Generate task ID
                task_id = str(uuid.uuid4())
                
                # TODO: Integrate with IngestService for actual crawling
                # For now, just log the intent
                logger.info(
                    "Sync task queued",
                    subscription_id=subscription_id,
                    task_id=task_id,
                    sources=list(subscription.sources_config.keys())
                )
                
                # In a real implementation, you would:
                # 1. Create a background task using FastAPI BackgroundTasks
                # 2. Call IngestService.run_ingestion() with subscription config
                # 3. Store task status in a tasks table
                # 
                # Example:
                # from src.services.ingest_service import IngestService
                # config = subscription.to_pydantic()
                # background_tasks.add_task(IngestService.run_ingestion, config)
                
                return task_id
                
        except ValueError:
            raise
        except Exception as exc:
            logger.error("Failed to trigger sync", subscription_id=subscription_id, error=str(exc))
            raise
