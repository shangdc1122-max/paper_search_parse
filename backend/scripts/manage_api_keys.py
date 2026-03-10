"""API Key management CLI tool."""
import sys
from datetime import datetime, timedelta
from typing import List, Optional

import click
from loguru import logger
from tabulate import tabulate

from src.database.connection import SessionLocal
from src.storage.schemas import APIKey
from src.web.auth import generate_api_key, hash_api_key


@click.group()
def cli():
    """API Key management tool."""
    pass


@cli.command()
@click.option("--name", required=True, help="Human-readable name for the API key")
@click.option("--description", default="", help="Description of the API key")
@click.option("--permissions", default="read,write", help="Comma-separated permissions (read,write,admin)")
@click.option("--expires-days", type=int, default=None, help="Days until expiration (None = never expires)")
@click.option("--rate-limit", type=int, default=None, help="Requests per minute limit (None = unlimited)")
def create(name: str, description: str, permissions: str, expires_days: Optional[int], rate_limit: Optional[int]):
    """Create a new API key."""
    logger.info(f"Creating API key: {name}")
    
    # Generate raw key
    raw_key = generate_api_key()
    key_hash = hash_api_key(raw_key)
    
    # Parse permissions
    perms = [p.strip() for p in permissions.split(",")]
    
    # Calculate expiration
    expires_at = None
    if expires_days:
        expires_at = datetime.utcnow() + timedelta(days=expires_days)
    
    # Create database entry
    with SessionLocal() as session:
        api_key = APIKey(
            key=key_hash,
            name=name,
            description=description,
            permissions=perms,
            rate_limit_per_minute=rate_limit,
            expires_at=expires_at,
            is_active=True
        )
        session.add(api_key)
        session.commit()
        
        logger.success(f"✅ API key created: {name} (ID: {api_key.id})")
        
        # Print the raw key (ONLY TIME IT WILL BE SHOWN)
        click.echo("\n" + "="*70)
        click.echo("⚠️  IMPORTANT: Save this API key now. It will not be shown again!")
        click.echo("="*70)
        click.echo(f"\nAPI Key: {raw_key}\n")
        click.echo("="*70)
        click.echo(f"\nKey Details:")
        click.echo(f"  Name: {name}")
        click.echo(f"  Permissions: {', '.join(perms)}")
        if expires_at:
            click.echo(f"  Expires: {expires_at.strftime('%Y-%m-%d')}")
        else:
            click.echo(f"  Expires: Never")
        if rate_limit:
            click.echo(f"  Rate Limit: {rate_limit} req/min")
        else:
            click.echo(f"  Rate Limit: Unlimited")


@cli.command()
def list():
    """List all API keys."""
    with SessionLocal() as session:
        keys = session.query(APIKey).order_by(APIKey.created_at.desc()).all()
        
        if not keys:
            click.echo("No API keys found.")
            return
        
        # Prepare table data
        table_data = []
        for key in keys:
            status = "✅ Active" if key.is_active else "❌ Inactive"
            expires = key.expires_at.strftime("%Y-%m-%d") if key.expires_at else "Never"
            last_used = key.last_used_at.strftime("%Y-%m-%d %H:%M") if key.last_used_at else "Never"
            perms = ", ".join(key.permissions or [])
            
            table_data.append([
                key.id,
                key.name,
                status,
                perms,
                key.usage_count,
                last_used,
                expires,
            ])
        
        headers = ["ID", "Name", "Status", "Permissions", "Uses", "Last Used", "Expires"]
        click.echo("\n" + tabulate(table_data, headers=headers, tablefmt="grid"))


@cli.command()
@click.argument("key_id", type=int)
def revoke(key_id: int):
    """Revoke (deactivate) an API key."""
    with SessionLocal() as session:
        key = session.query(APIKey).filter(APIKey.id == key_id).first()
        
        if not key:
            click.echo(f"❌ API key not found: ID {key_id}")
            return
        
        key.is_active = False
        session.commit()
        
        logger.success(f"✅ API key revoked: {key.name}")
        click.echo(f"✅ API key '{key.name}' (ID: {key_id}) has been revoked.")


@cli.command()
@click.argument("key_id", type=int)
def activate(key_id: int):
    """Activate a previously revoked API key."""
    with SessionLocal() as session:
        key = session.query(APIKey).filter(APIKey.id == key_id).first()
        
        if not key:
            click.echo(f"❌ API key not found: ID {key_id}")
            return
        
        key.is_active = True
        session.commit()
        
        logger.success(f"✅ API key activated: {key.name}")
        click.echo(f"✅ API key '{key.name}' (ID: {key_id}) has been activated.")


@cli.command()
@click.argument("key_id", type=int)
def delete(key_id: int):
    """Permanently delete an API key."""
    with SessionLocal() as session:
        key = session.query(APIKey).filter(APIKey.id == key_id).first()
        
        if not key:
            click.echo(f"❌ API key not found: ID {key_id}")
            return
        
        name = key.name
        session.delete(key)
        session.commit()
        
        logger.success(f"✅ API key deleted: {name}")
        click.echo(f"✅ API key '{name}' (ID: {key_id}) has been permanently deleted.")


@cli.command()
@click.argument("key_id", type=int)
def info(key_id: int):
    """Show detailed information about an API key."""
    with SessionLocal() as session:
        key = session.query(APIKey).filter(APIKey.id == key_id).first()
        
        if not key:
            click.echo(f"❌ API key not found: ID {key_id}")
            return
        
        click.echo("\n" + "="*60)
        click.echo(f"API Key Details (ID: {key.id})")
        click.echo("="*60)
        click.echo(f"Name:        {key.name}")
        click.echo(f"Description: {key.description or 'N/A'}")
        click.echo(f"Status:      {'✅ Active' if key.is_active else '❌ Inactive'}")
        click.echo(f"Permissions: {', '.join(key.permissions or [])}")
        click.echo(f"Usage Count: {key.usage_count}")
        click.echo(f"Rate Limit:  {key.rate_limit_per_minute or 'Unlimited'} req/min")
        click.echo(f"Created:     {key.created_at.strftime('%Y-%m-%d %H:%M:%S')}")
        click.echo(f"Last Used:   {key.last_used_at.strftime('%Y-%m-%d %H:%M:%S') if key.last_used_at else 'Never'}")
        click.echo(f"Expires:     {key.expires_at.strftime('%Y-%m-%d') if key.expires_at else 'Never'}")
        click.echo("="*60 + "\n")


if __name__ == "__main__":
    cli()
