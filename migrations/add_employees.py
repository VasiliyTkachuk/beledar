"""Add employees and employee_services tables.

Migration: 2025-10-08 - Add Employee System
"""
import asyncio
from sqlalchemy import text
from database.engine import engine


async def migrate():
    """Run migration."""
    async with engine.begin() as conn:
        print("Creating employees table...")
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS employees (
                id SERIAL PRIMARY KEY,
                business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                name VARCHAR(255) NOT NULL,
                phone VARCHAR(50),
                description TEXT,
                photo_id VARCHAR(500),
                is_active BOOLEAN DEFAULT TRUE,
                sort_order INTEGER DEFAULT 0,
                working_hours JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_employees_business_id ON employees(business_id)
        """))
        
        print("Creating employee_services table...")
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS employee_services (
                employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
                service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (employee_id, service_id)
            )
        """))
        
        print("Adding employee_id to appointments table...")
        await conn.execute(text("""
            ALTER TABLE appointments 
            ADD COLUMN IF NOT EXISTS employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL
        """))
        
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_appointments_employee_id ON appointments(employee_id)
        """))
        
        print("Migration completed successfully!")


async def rollback():
    """Rollback migration."""
    async with engine.begin() as conn:
        print("Rolling back migration...")
        
        await conn.execute(text("""
            DROP INDEX IF EXISTS idx_appointments_employee_id
        """))
        
        await conn.execute(text("""
            ALTER TABLE appointments DROP COLUMN IF EXISTS employee_id
        """))
        
        await conn.execute(text("""
            DROP TABLE IF EXISTS employee_services
        """))
        
        await conn.execute(text("""
            DROP INDEX IF EXISTS idx_employees_business_id
        """))
        
        await conn.execute(text("""
            DROP TABLE IF EXISTS employees
        """))
        
        print("Rollback completed!")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "rollback":
        print("Running rollback...")
        asyncio.run(rollback())
    else:
        print("Running migration...")
        asyncio.run(migrate())

