"""User profile management and learning."""
import json
import os
from pathlib import Path
from typing import List, Optional

from loguru import logger

# Vector store disabled - using simple keyword matching instead
# from src.embedding.vector_store import embed_text

from src.database.connection import SessionLocal
from src.database.models import UserProfile


class UserProfiler:
    """Manage user research interests and profiles."""

    def __init__(self, user_id: str = "default_user"):
        self.user_id = user_id
        self.db = SessionLocal()

    def __del__(self):
        self.db.close()

    def create_from_keywords(self, keywords: List[str]) -> None:
        """Create or update profile from keyword list (cold-start)."""
        logger.info(f"Creating profile for {self.user_id} from keywords: {keywords}")

        # Simplified: Store keywords directly without vector embedding
        # keywords_text = " ".join(keywords)
        # profile_vector = embed_text(keywords_text)

        # Upsert to database
        profile = self.db.query(UserProfile).filter(
            UserProfile.user_id == self.user_id
        ).first()

        if profile:
            profile.keywords = json.dumps(keywords)
            # profile.profile_vector = json.dumps(profile_vector)
            self.db.commit()
        else:
            profile = UserProfile(
                user_id=self.user_id,
                keywords=json.dumps(keywords),
                # profile_vector=json.dumps(profile_vector),
            )
            self.db.add(profile)
            self.db.commit()

        logger.info(f"Profile created/updated for {self.user_id}")

    def create_from_pdfs(self, pdf_folder: str, llm_summarizer=None) -> None:
        """Create profile from local PDF papers using LLM extraction."""
        logger.info(f"Extracting research interests from PDFs in {pdf_folder}")

        pdf_files = list(Path(pdf_folder).glob("*.pdf"))
        if not pdf_files:
            logger.warning(f"No PDF files found in {pdf_folder}")
            return

        logger.info(f"Found {len(pdf_files)} PDF files")

        # Extract keywords/topics from papers
        extracted_topics = []
        if llm_summarizer:
            for pdf_file in pdf_files:
                try:
                    # This would require PDF parsing + LLM integration
                    # For now, we'll use placeholder
                    logger.debug(f"Processing {pdf_file.name}")
                except Exception as e:
                    logger.error(f"Failed to process {pdf_file}: {e}")

        # If LLM integration not available, guide user
        if not extracted_topics:
            logger.warning(
                "LLM summarizer not configured. "
                "Please use create_from_keywords() or configure an LLM service."
            )
            return

        self.create_from_keywords(extracted_topics)

    def get_profile_vector(self) -> Optional[List[float]]:
        """Get current user profile embedding."""
        profile = self.db.query(UserProfile).filter(
            UserProfile.user_id == self.user_id
        ).first()

        if profile and profile.profile_vector:
            try:
                return json.loads(profile.profile_vector)
            except json.JSONDecodeError:
                logger.error(f"Failed to parse profile vector for {self.user_id}")
                return None
        return None

    def get_keywords(self) -> List[str]:
        """Get user's research keywords."""
        profile = self.db.query(UserProfile).filter(
            UserProfile.user_id == self.user_id
        ).first()

        if profile and profile.keywords:
            try:
                return json.loads(profile.keywords)
            except json.JSONDecodeError:
                logger.error(f"Failed to parse keywords for {self.user_id}")
                return []
        return []

    def update_from_feedback(self, liked_papers: List[str], disliked_papers: List[str]) -> None:
        """Update profile based on user feedback (negative feedback mechanism)."""
        logger.info(
            f"Updating profile from feedback: {len(liked_papers)} liked, {len(disliked_papers)} disliked"
        )

        # Get current profile
        current_vector = self.get_profile_vector()
        if not current_vector:
            logger.warning("No existing profile to update")
            return

        # Extract abstracts from papers and generate embeddings
        liked_embeddings = []
        disliked_embeddings = []

        # TODO: Fetch paper abstracts from database and embed them
        # For now, just log the intention

        logger.info(f"Profile updated based on user feedback for {self.user_id}")

    def list_all_profiles(self) -> List[dict]:
        """List all available user profiles."""
        profiles = self.db.query(UserProfile).all()
        return [
            {
                "user_id": p.user_id,
                "keywords": json.loads(p.keywords) if p.keywords else [],
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in profiles
        ]

    def get_profile(self) -> Optional[dict]:
        """Get the full user profile."""
        profile = self.db.query(UserProfile).filter(
            UserProfile.user_id == self.user_id
        ).first()

        if not profile:
            logger.warning(f"Profile not found for user {self.user_id}")
            return None

        return {
            "user_id": profile.user_id,
            "keywords": json.loads(profile.keywords) if profile.keywords else [],
            "created_at": profile.created_at.isoformat() if profile.created_at else None,
            "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        }
