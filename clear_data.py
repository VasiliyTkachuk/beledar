"""
Script to clear all data from tables but keep the structure.
"""
import asyncio
from sqlalchemy import text
from database.engine import engine


async def clear_all_data():
    """Clear all data from all tables."""
    print("🧹 Clearing all data from tables...")
    
    async with engine.begin() as conn:
        # Disable foreign key checks temporarily
        await conn.execute(text("SET session_replication_role = 'replica';"))
        
        # Get all table names
        result = await conn.execute(text("""
            SELECT tablename FROM pg_tables 
            WHERE schemaname = 'public'
        """))
        tables = result.fetchall()
        
        # Truncate each table
        for table in tables:
            table_name = table[0]
            print(f"   Clearing {table_name}...")
            await conn.execute(text(f"TRUNCATE TABLE {table_name} CASCADE;"))
        
        # Re-enable foreign key checks
        await conn.execute(text("SET session_replication_role = 'origin';"))
    
    print("✅ All data cleared!")
    print("🎉 Database is now empty but structure remains!")


if __name__ == "__main__":
    asyncio.run(clear_all_data())

