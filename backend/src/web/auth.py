"""API authentication middleware and dependencies."""
import hashlib
import secrets
from datetime import datetime
from typing import List, Optional

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from loguru import logger
from sqlalchemy.orm import Session

from src.database.connection import SessionLocal
from src.storage.schemas import APIKey

# API Key header scheme
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_db() -> Session:
    """Get database session for dependency injection."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_api_key(key: str) -> str:
    """Hash API key using SHA-256.
    
    Args:
        key: Raw API key string
        
    Returns:
        Hexadecimal hash string
    """
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key() -> str:
    """Generate a cryptographically secure API key.
    
    Returns:
        32-byte hex string (64 characters)
    """
    return secrets.token_hex(32)


async def verify_api_key(
    api_key: Optional[str] = Security(api_key_header),
    db: Session = Depends(get_db),
) -> APIKey:
    """Verify API key and return the associated APIKey model.
    
    Args:
        api_key: Raw API key from request header
        db: Database session
        
    Returns:
        APIKey model if valid
        
    Raises:
        HTTPException: If API key is invalid or expired
    """
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    
    # Hash the provided key for lookup
    key_hash = hash_api_key(api_key)
    
    # Query database
    api_key_record = db.query(APIKey).filter(
        APIKey.key == key_hash,
        APIKey.is_active == True
    ).first()
    
    if not api_key_record:
        logger.warning(f"Invalid API key attempt: {api_key[:8]}...")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    
    # Check expiration
    if api_key_record.expires_at and api_key_record.expires_at < datetime.utcnow():
        logger.warning(f"Expired API key used: {api_key_record.name}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key expired",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    
    # Update last used timestamp and usage count
    api_key_record.last_used_at = datetime.utcnow()
    api_key_record.usage_count += 1
    db.commit()
    
    logger.debug(f"API key verified: {api_key_record.name}")
    return api_key_record


def require_permissions(required_permissions: List[str]):
    """Dependency factory for permission checking.
    
    Args:
        required_permissions: List of required permissions (e.g., ['read', 'write'])
        
    Returns:
        Dependency function that checks permissions
    """
    async def check_permissions(
        api_key_record: APIKey = Depends(verify_api_key),
    ) -> APIKey:
        """Check if API key has required permissions."""
        key_permissions = api_key_record.permissions or []
        
        # Admin has all permissions
        if "admin" in key_permissions:
            return api_key_record
        
        # Check if all required permissions are present
        missing = set(required_permissions) - set(key_permissions)
        if missing:
            logger.warning(
                f"Insufficient permissions for {api_key_record.name}: "
                f"missing {missing}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permissions: {', '.join(missing)}",
            )
        
        return api_key_record
    
    return check_permissions


# Convenience dependencies
RequireReadPermission = Depends(require_permissions(["read"]))
RequireWritePermission = Depends(require_permissions(["write"]))
RequireAdminPermission = Depends(require_permissions(["admin"]))
