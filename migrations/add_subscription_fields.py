"""Add subscription fields to EndUser table."""
import asyncio
from sqlalchemy import text
from database.engine import engine


async def migrate():
    """Add is_subscribed field to end_users table."""
    async with engine.begin() as conn:
        print("Adding subscription fields to end_users table...")
        
        # Add is_subscribed column (default True for existing users)
        await conn.execute(text("""
            ALTER TABLE end_users 
            ADD COLUMN IF NOT EXISTS is_subscribed BOOLEAN DEFAULT TRUE;
        """))
        
        # Add subscribed_at column
        await conn.execute(text("""
            ALTER TABLE end_users 
            ADD COLUMN IF NOT EXISTS subscribed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
        """))
        
        # Update existing records to have subscribed_at = created_at
        await conn.execute(text("""
            UPDATE end_users 
            SET subscribed_at = created_at 
            WHERE subscribed_at IS NULL;
        """))
        
        print("✅ Migration completed successfully!")


if __name__ == "__main__":
    asyncio.run(migrate())

