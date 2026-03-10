"""Paper scheduler for automated crawling and email notifications."""
from typing import Dict, List, Any, Optional
from datetime import datetime
from threading import Lock

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.job import Job
from loguru import logger

from src.services.subscription_service import SubscriptionService
from src.services.ingest_service import IngestService


class PaperScheduler:
    """
    Background scheduler for automated paper crawling and email notifications.
    
    This scheduler manages periodic tasks for each subscription, including:
    - Paper crawling based on subscription schedule
    - Email digest sending based on email configuration
    
    Thread-safe singleton implementation.
    """
    
    def __init__(self):
        """Initialize the scheduler."""
        self.scheduler = BackgroundScheduler(timezone='UTC')
        self.running = False
        self._lock = Lock()
        logger.info("PaperScheduler initialized")
    
    def start(self) -> None:
        """
        Start the scheduler and load all enabled subscriptions.
        
        This method:
        1. Loads all enabled subscriptions from the database
        2. Creates crawl and email jobs for each subscription
        3. Starts the background scheduler
        
        Raises:
            Exception: If scheduler fails to start
        """
        with self._lock:
            if self.running:
                logger.warning("Scheduler is already running")
                return
            
            try:
                logger.info("Starting paper scheduler...")
                
                # Load all enabled subscriptions
                subscriptions = SubscriptionService.list_subscriptions(enabled_only=True)
                logger.info(f"Found {len(subscriptions)} enabled subscriptions")
                
                # Schedule jobs for each subscription
                for subscription in subscriptions:
                    try:
                        self._schedule_crawl_job(subscription)
                        self._schedule_email_job(subscription)
                    except Exception as e:
                        logger.error(f"Failed to schedule jobs for subscription {subscription.id}: {e}")
                        continue
                
                # Start the scheduler
                self.scheduler.start()
                self.running = True
                
                logger.success(f"Scheduler started with {len(self.scheduler.get_jobs())} jobs")
            
            except Exception as e:
                logger.exception(f"Failed to start scheduler: {e}")
                raise
    
    def stop(self) -> None:
        """
        Stop the scheduler gracefully.
        
        This method shuts down the scheduler and waits for all jobs to complete.
        """
        with self._lock:
            if not self.running:
                logger.warning("Scheduler is not running")
                return
            
            try:
                logger.info("Stopping paper scheduler...")
                self.scheduler.shutdown(wait=True)
                self.running = False
                logger.success("Scheduler stopped successfully")
            
            except Exception as e:
                logger.exception(f"Error stopping scheduler: {e}")
                raise
    
    def reload_jobs(self) -> None:
        """
        Reload all jobs from the database.
        
        This method:
        1. Removes all existing jobs
        2. Reloads subscriptions from database
        3. Recreates jobs for all enabled subscriptions
        
        Called when subscriptions are created, updated, or deleted.
        """
        with self._lock:
            try:
                logger.info("Reloading all scheduler jobs...")
                
                # Remove all existing jobs
                for job in self.scheduler.get_jobs():
                    job.remove()
                logger.debug("Removed all existing jobs")
                
                # Reload subscriptions and create new jobs
                subscriptions = SubscriptionService.list_subscriptions(enabled_only=True)
                logger.info(f"Reloading {len(subscriptions)} enabled subscriptions")
                
                for subscription in subscriptions:
                    try:
                        self._schedule_crawl_job(subscription)
                        self._schedule_email_job(subscription)
                    except Exception as e:
                        logger.error(f"Failed to schedule jobs for subscription {subscription.id}: {e}")
                        continue
                
                logger.success(f"Reloaded {len(self.scheduler.get_jobs())} jobs")
            
            except Exception as e:
                logger.exception(f"Failed to reload jobs: {e}")
                raise
    
    def _schedule_crawl_job(self, subscription) -> None:
        """
        Create a crawl job for a subscription.
        
        Args:
            subscription: Subscription configuration object
            
        Raises:
            ValueError: If schedule configuration is invalid
        """
        try:
            schedule = subscription.schedule
            frequency = schedule.frequency
            time_str = schedule.time
            
            # Parse time
            if time_str and ':' in time_str:
                hour, minute = map(int, time_str.split(':'))
            else:
                hour, minute = 0, 0
            
            # Create trigger based on frequency
            if frequency == 'hourly':
                trigger = CronTrigger(minute=minute)
            elif frequency == 'daily':
                trigger = CronTrigger(hour=hour, minute=minute)
            elif frequency == 'weekly':
                # Default to Monday (day_of_week=0) if not specified
                trigger = CronTrigger(day_of_week=0, hour=hour, minute=minute)
            else:
                raise ValueError(f"Unsupported frequency: {frequency}")
            
            # Add job to scheduler
            job_id = f"crawl_{subscription.id}"
            self.scheduler.add_job(
                func=self._execute_crawl,
                trigger=trigger,
                args=[subscription.id],
                id=job_id,
                name=f"Crawl: {subscription.name}",
                replace_existing=True
            )
            
            logger.debug(f"Scheduled crawl job: {job_id} with frequency={frequency}")
        
        except Exception as e:
            logger.error(f"Failed to schedule crawl job for {subscription.id}: {e}")
            raise
    
    def _schedule_email_job(self, subscription) -> None:
        """
        Create an email job for a subscription if email is enabled.
        
        Args:
            subscription: Subscription configuration object
            
        Raises:
            ValueError: If email configuration is invalid
        """
        try:
            schedule = subscription.schedule
            
            # Check if email is enabled
            if not schedule.email_enabled:
                logger.debug(f"Email not enabled for subscription {subscription.id}")
                return
            
            email_frequency = schedule.email_frequency
            email_time_str = schedule.email_time
            
            # Parse email time
            if email_time_str and ':' in email_time_str:
                hour, minute = map(int, email_time_str.split(':'))
            else:
                hour, minute = 9, 0  # Default to 9:00 AM
            
            # Create trigger based on email frequency
            if email_frequency == 'daily':
                trigger = CronTrigger(hour=hour, minute=minute)
            elif email_frequency == 'weekly':
                day = schedule.email_day if schedule.email_day is not None else 0
                trigger = CronTrigger(day_of_week=day, hour=hour, minute=minute)
            elif email_frequency == 'biweekly':
                # Run every other week on specified day (default Monday)
                day = schedule.email_day if schedule.email_day is not None else 0
                trigger = CronTrigger(day_of_week=day, hour=hour, minute=minute, week='*/2')
            elif email_frequency == 'monthly':
                # Run on the first day of each month
                trigger = CronTrigger(day=1, hour=hour, minute=minute)
            else:
                raise ValueError(f"Unsupported email frequency: {email_frequency}")
            
            # Add job to scheduler
            job_id = f"email_{subscription.id}"
            self.scheduler.add_job(
                func=self._execute_email,
                trigger=trigger,
                args=[subscription.id],
                id=job_id,
                name=f"Email: {subscription.name}",
                replace_existing=True
            )
            
            logger.debug(f"Scheduled email job: {job_id} with frequency={email_frequency}")
        
        except Exception as e:
            logger.error(f"Failed to schedule email job for {subscription.id}: {e}")
            raise
    
    def _execute_crawl(self, subscription_id: str) -> None:
        """
        Execute a crawl job for a subscription.
        
        Args:
            subscription_id: ID of the subscription to crawl
        """
        try:
            logger.info(f"Starting crawl job for subscription: {subscription_id}")
            
            # Get subscription configuration
            subscription = SubscriptionService.get_subscription(subscription_id)
            if not subscription:
                logger.error(f"Subscription not found: {subscription_id}")
                return
            
            # Execute crawl for each source
            results = {}
            ingest_service = IngestService()
            
            # ArXiv crawl
            if subscription.sources.arxiv:
                try:
                    result = ingest_service.ingest_arxiv(
                        keywords=subscription.sources.arxiv.keywords,
                        max_results=subscription.sources.arxiv.max_results
                    )
                    results['arxiv'] = result
                    logger.info(
                        f"ArXiv crawl completed for {subscription_id}: "
                        f"{result['inserted']} inserted, {result['duplicates']} duplicates"
                    )
                except Exception as e:
                    logger.error(f"ArXiv crawl failed for {subscription_id}: {e}")
                    results['arxiv'] = {'error': str(e)}
            
            # GitHub crawl (if configured)
            if subscription.sources.github:
                try:
                    result = ingest_service.ingest_github(
                        keywords=subscription.sources.github.keywords,
                        max_results=100,
                        min_stars=subscription.sources.github.min_stars
                    )
                    results['github'] = result
                    logger.info(
                        f"GitHub crawl completed for {subscription_id}: "
                        f"{result['inserted']} inserted, {result['duplicates']} duplicates"
                    )
                except Exception as e:
                    logger.error(f"GitHub crawl failed for {subscription_id}: {e}")
                    results['github'] = {'error': str(e)}
            
            logger.success(f"Crawl job completed for subscription: {subscription_id}")
        
        except Exception as e:
            logger.exception(f"Crawl job failed for {subscription_id}: {e}")
    
    def _execute_email(self, subscription_id: str) -> None:
        """
        Execute an email job for a subscription.
        
        Args:
            subscription_id: ID of the subscription to send email for
        """
        try:
            logger.info(f"Starting email job for subscription: {subscription_id}")
            
            # Get subscription configuration
            subscription = SubscriptionService.get_subscription(subscription_id)
            if not subscription:
                logger.error(f"Subscription not found: {subscription_id}")
                return
            
            # Check if email is enabled
            if not subscription.schedule.email_enabled:
                logger.warning(f"Email not enabled for subscription: {subscription_id}")
                return
            
            # Get recipient email
            recipient = subscription.schedule.email_recipient
            if not recipient:
                logger.warning(f"No recipient specified for subscription: {subscription_id}")
                return
            
            # Send email using EmailService
            try:
                from src.services.email_service import get_email_service
                from src.config.loader import CONFIG
                
                # Get email service with configuration
                email_config = getattr(CONFIG, 'email', None)
                if not email_config:
                    logger.warning("Email configuration not found in CONFIG")
                    return
                
                email_service = get_email_service(
                    smtp_host=email_config.get('smtp_host', 'smtp.gmail.com'),
                    smtp_port=email_config.get('smtp_port', 465),
                    sender_email=email_config.get('sender_email', ''),
                    sender_password=email_config.get('sender_password', '')
                )
                
                # Determine days based on frequency
                if subscription.schedule.email_frequency == 'daily':
                    days = 1
                elif subscription.schedule.email_frequency == 'biweekly':
                    days = 14
                elif subscription.schedule.email_frequency == 'monthly':
                    days = 30
                else:  # weekly
                    days = 7
                
                success = email_service.send_digest(
                    subscription_id=subscription_id,
                    recipient=recipient,
                    days=days
                )
                
                if success:
                    logger.success(f"Email sent successfully for {subscription_id}")
                else:
                    logger.error(f"Failed to send email for {subscription_id}")
            
            except Exception as e:
                logger.error(f"Error sending email for {subscription_id}: {e}")
        
        except Exception as e:
            logger.exception(f"Email job failed for {subscription_id}: {e}")
    
    def get_status(self) -> Dict[str, Any]:
        """
        Get the current status of the scheduler.
        
        Returns:
            Dictionary containing scheduler status and job information:
            {
                'running': bool,
                'total_jobs': int,
                'jobs': [
                    {
                        'id': str,
                        'name': str,
                        'next_run_time': str,
                        'trigger': str
                    }
                ]
            }
        """
        jobs_info = []
        
        for job in self.scheduler.get_jobs():
            jobs_info.append({
                'id': job.id,
                'name': job.name,
                'next_run_time': job.next_run_time.isoformat() if job.next_run_time else None,
                'trigger': str(job.trigger)
            })
        
        return {
            'running': self.running,
            'total_jobs': len(jobs_info),
            'jobs': jobs_info
        }
    
    def trigger_crawl_now(self, subscription_id: str) -> Dict[str, Any]:
        """
        Manually trigger a crawl job immediately.
        
        Args:
            subscription_id: ID of the subscription to crawl
            
        Returns:
            Dictionary with execution results
            
        Raises:
            ValueError: If subscription not found
        """
        try:
            logger.info(f"Manual trigger requested for subscription: {subscription_id}")
            
            # Verify subscription exists
            subscription = SubscriptionService.get_subscription(subscription_id)
            if not subscription:
                raise ValueError(f"Subscription not found: {subscription_id}")
            
            # Execute crawl immediately
            self._execute_crawl(subscription_id)
            
            return {
                'status': 'triggered',
                'subscription_id': subscription_id,
                'subscription_name': subscription.name,
                'timestamp': datetime.utcnow().isoformat() + 'Z'
            }
        
        except Exception as e:
            logger.exception(f"Failed to trigger crawl for {subscription_id}: {e}")
            raise


# Global singleton instance
GLOBAL_SCHEDULER = PaperScheduler()
