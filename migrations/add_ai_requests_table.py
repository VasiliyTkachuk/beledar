"""Add AI requests table migration."""
import asyncio
from sqlalchemy import text
from database.engine import engine


async def migrate():
    """Add ai_requests table."""
    async with engine.begin() as conn:
        # Create ai_requests table
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS ai_requests (
                id SERIAL PRIMARY KEY,
                business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                tokens_used INTEGER DEFAULT 0,
                model VARCHAR(50) DEFAULT 'deepseek-chat',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_ai_requests_business FOREIGN KEY (business_id) 
                    REFERENCES businesses(id) ON DELETE CASCADE
            );
        """))
        
        # Create index on business_id and created_at for faster queries
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_ai_requests_business_id 
            ON ai_requests(business_id);
        """))
        
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_ai_requests_created_at 
            ON ai_requests(created_at);
        """))
        
        print("✅ AI requests table created successfully!")


if __name__ == "__main__":
    asyncio.run(migrate())

