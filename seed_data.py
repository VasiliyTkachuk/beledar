"""Seed test data for development."""
import asyncio
from sqlalchemy import select

from database.engine import async_session_maker
from database.models import User, Business, Service, Product, UserRole


async def seed_data():
    """Seed test data."""
    async with async_session_maker() as session:
        # Check if data already exists
        result = await session.execute(select(Service))
        if result.scalars().first():
            print("✅ Test data already exists, skipping...")
            return
        
        print("📦 Seeding test data...")
        
        # Create test user (owner)
        test_user = User(
            telegram_id=999999999,
            username="test_owner",
            first_name="Test",
            last_name="Owner",
            role=UserRole.BUSINESS_OWNER
        )
        session.add(test_user)
        await session.flush()
        
        # Create test business
        business = Business(
            owner_id=test_user.id,
            name="Тестовый салон красоты",
            description="Салон красоты с широким спектром услуг",
            category="Красота",
            phone="+7 (999) 123-45-67",
            email="salon@example.com"
        )
        session.add(business)
        await session.flush()
        
        # Create test services
        services = [
            Service(
                business_id=business.id,
                name="Стрижка женская",
                description="Стрижка любой сложности",
                duration=60,
                price=1500.0,
                is_active=True
            ),
            Service(
                business_id=business.id,
                name="Стрижка мужская",
                description="Классическая мужская стрижка",
                duration=30,
                price=800.0,
                is_active=True
            ),
            Service(
                business_id=business.id,
                name="Окрашивание",
                description="Окрашивание волос профессиональными средствами",
                duration=120,
                price=3000.0,
                is_active=True
            ),
            Service(
                business_id=business.id,
                name="Маникюр",
                description="Классический маникюр с покрытием",
                duration=90,
                price=1200.0,
                is_active=True
            ),
        ]
        
        for service in services:
            session.add(service)
        
        # Create test products
        products = [
            Product(
                business_id=business.id,
                name="Шампунь профессиональный",
                description="Шампунь для восстановления волос 250мл",
                price=850.0,
                stock=15,
                category="Уход за волосами",
                is_active=True
            ),
            Product(
                business_id=business.id,
                name="Бальзам для волос",
                description="Увлажняющий бальзам 200мл",
                price=650.0,
                stock=20,
                category="Уход за волосами",
                is_active=True
            ),
            Product(
                business_id=business.id,
                name="Маска для волос",
                description="Восстанавливающая маска 300мл",
                price=1200.0,
                stock=10,
                category="Уход за волосами",
                is_active=True
            ),
            Product(
                business_id=business.id,
                name="Лак для ногтей",
                description="Стойкий лак, различные цвета",
                price=350.0,
                stock=30,
                category="Маникюр",
                is_active=True
            ),
            Product(
                business_id=business.id,
                name="Крем для рук",
                description="Питательный крем для рук и ногтей 75мл",
                price=450.0,
                stock=25,
                category="Уход за руками",
                is_active=True
            ),
        ]
        
        for product in products:
            session.add(product)
        
        await session.commit()
        
        print(f"✅ Created:")
        print(f"  • 1 test business")
        print(f"  • {len(services)} services")
        print(f"  • {len(products)} products")
        print("\n🎉 Test data seeded successfully!")


if __name__ == "__main__":
    asyncio.run(seed_data())
