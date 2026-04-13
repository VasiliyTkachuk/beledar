#!/usr/bin/env python3
"""Add last_viewed_by_owner field to end_users table."""
import asyncio
from sqlalchemy import text
from database.engine import engine


async def migrate():
    """Apply migration."""
    async with engine.begin() as conn:
        # Check if column exists
        result = await conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='end_users' AND column_name='last_viewed_by_owner'
        """))
        
        if result.fetchone() is None:
            print("Adding last_viewed_by_owner column...")
            await conn.execute(text("""
                ALTER TABLE end_users 
                ADD COLUMN last_viewed_by_owner TIMESTAMP
            """))
            print("✅ Column added successfully!")
        else:
            print("✅ Column already exists, skipping migration.")


if __name__ == "__main__":
    asyncio.run(migrate())

