"""
Script to completely reset the database - drop all tables and recreate them.
"""
import asyncio
from database.engine import engine, Base
from database.models import *


async def reset_database():
    """Drop all tables and recreate them."""
    print("🗑️  Dropping all tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    print("✅ All tables dropped!")
    
    print("🔨 Creating new tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    print("✅ All tables created!")
    print("🎉 Database reset complete!")


if __name__ == "__main__":
    asyncio.run(reset_database())

