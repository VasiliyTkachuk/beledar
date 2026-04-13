"""Migration script to platform architecture."""
import asyncio
from sqlalchemy import text

from database.engine import engine


async def migrate():
    """Migrate database to new platform architecture."""
    print("🔄 Starting migration to platform architecture...")
    
    async with engine.begin() as conn:
        print("📦 Dropping old tables...")
        # Drop old tables
        await conn.execute(text("DROP TABLE IF EXISTS crm_leads CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS order_items CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS orders CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS appointments CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS products CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS services CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS subscriptions CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS businesses CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS users CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS bot_templates CASCADE;"))
        
        # Drop old enums
        await conn.execute(text("DROP TYPE IF EXISTS userrole CASCADE;"))
        await conn.execute(text("DROP TYPE IF EXISTS subscriptionstatus CASCADE;"))
        await conn.execute(text("DROP TYPE IF EXISTS appointmentstatus CASCADE;"))
        await conn.execute(text("DROP TYPE IF EXISTS orderstatus CASCADE;"))
        
        print("✅ Old tables dropped")
    
    # Import Base to create tables
    from database.models import Base
    
    print("📦 Creating new tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    print("✅ New tables created")
    print("🎉 Migration completed successfully!")


if __name__ == "__main__":
    asyncio.run(migrate())
