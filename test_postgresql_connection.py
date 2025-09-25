#!/usr/bin/env python3
"""
PostgreSQL connection test script for Nuraxi backend.
Run this to verify your PostgreSQL setup before starting the application.
"""

import asyncio
import os
import sys
from datetime import datetime, date
import uuid
import logging

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from database import get_db, init_db, engine
from models import Event, DailyAggregate, ModelRegistry
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def test_postgresql_connection():
    """Test PostgreSQL connection and basic operations"""
    
    logger.info("🔍 Testing PostgreSQL connection...")
    
    try:
        # Test basic connection
        async with engine.begin() as conn:
            result = await conn.execute(text("SELECT version()"))
            pg_version = result.scalar()
            logger.info(f"✅ Connected to: {pg_version}")
            
            # Test database name
            result = await conn.execute(text("SELECT current_database()"))
            db_name = result.scalar()
            logger.info(f"✅ Database: {db_name}")
            
            # Test timezone
            result = await conn.execute(text("SELECT current_setting('timezone')"))
            timezone = result.scalar()
            logger.info(f"✅ Timezone: {timezone}")
            
    except Exception as e:
        logger.error(f"❌ Connection failed: {e}")
        return False
        
    return True

async def test_table_creation():
    """Test table creation and schema setup"""
    
    logger.info("🔍 Testing table creation...")
    
    try:
        await init_db()
        logger.info("✅ Tables created successfully")
        
        # Verify tables exist
        async with engine.begin() as conn:
            # Check events table
            result = await conn.execute(text("""
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_name = 'events'
                ORDER BY ordinal_position
            """))
            events_columns = result.fetchall()
            logger.info(f"✅ Events table columns: {[col[0] for col in events_columns]}")
            
            # Check daily_aggregates table
            result = await conn.execute(text("""
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_name = 'daily_aggregates'
                ORDER BY ordinal_position
            """))
            aggregates_columns = result.fetchall()
            logger.info(f"✅ Daily aggregates columns: {[col[0] for col in aggregates_columns]}")
            
            # Check model_registry table
            result = await conn.execute(text("""
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_name = 'model_registry'
                ORDER BY ordinal_position
            """))
            model_columns = result.fetchall()
            logger.info(f"✅ Model registry columns: {[col[0] for col in model_columns]}")
            
    except Exception as e:
        logger.error(f"❌ Table creation failed: {e}")
        return False
        
    return True

async def test_data_operations():
    """Test CRUD operations"""
    
    logger.info("🔍 Testing data operations...")
    
    try:
        async with AsyncSession(engine) as session:
            test_user_id = uuid.uuid4()
            
            # Insert test event
            event = Event(
                user_id=test_user_id,
                timestamp=datetime.utcnow(),
                event_type="heart_rate",
                value=75.5
            )
            session.add(event)
            await session.commit()
            logger.info("✅ Event insertion successful")
            
            # Insert test aggregate
            aggregate = DailyAggregate(
                user_id=test_user_id,
                date=date.today(),
                steps_total=8000,
                hr_avg=72.5,
                sleep_minutes=480,
                computed_at=datetime.utcnow()
            )
            session.add(aggregate)
            await session.commit()
            logger.info("✅ Aggregate insertion successful")
            
            # Insert test model registry entry
            model_entry = ModelRegistry(
                version="test_20240101T120000",
                path="/app/models/test_model.pkl",
                metrics={"accuracy": 0.85, "precision": 0.82},
                created_at=datetime.utcnow()
            )
            session.add(model_entry)
            await session.commit()
            logger.info("✅ Model registry insertion successful")
            
            # Clean up test data
            await session.execute(text("DELETE FROM events WHERE user_id = :user_id"), {"user_id": test_user_id})
            await session.execute(text("DELETE FROM daily_aggregates WHERE user_id = :user_id"), {"user_id": test_user_id})
            await session.execute(text("DELETE FROM model_registry WHERE version LIKE 'test_%'"))
            await session.commit()
            logger.info("✅ Test data cleanup successful")
            
    except Exception as e:
        logger.error(f"❌ Data operations failed: {e}")
        return False
        
    return True

async def test_indexes():
    """Test that indexes are created properly"""
    
    logger.info("🔍 Testing database indexes...")
    
    try:
        async with engine.begin() as conn:
            # Check indexes on events table
            result = await conn.execute(text("""
                SELECT indexname, indexdef 
                FROM pg_indexes 
                WHERE tablename = 'events'
            """))
            events_indexes = result.fetchall()
            logger.info(f"✅ Events table indexes: {len(events_indexes)} found")
            for idx_name, idx_def in events_indexes:
                logger.info(f"   - {idx_name}")
            
            # Check primary key constraints
            result = await conn.execute(text("""
                SELECT tc.table_name, tc.constraint_name, tc.constraint_type
                FROM information_schema.table_constraints tc
                WHERE tc.table_schema = 'public'
                AND tc.constraint_type = 'PRIMARY KEY'
                ORDER BY tc.table_name
            """))
            pk_constraints = result.fetchall()
            logger.info(f"✅ Primary key constraints: {len(pk_constraints)} found")
            for table, constraint, type_ in pk_constraints:
                logger.info(f"   - {table}: {constraint}")
                
    except Exception as e:
        logger.error(f"❌ Index check failed: {e}")
        return False
        
    return True

async def test_postgresql_features():
    """Test PostgreSQL-specific features"""
    
    logger.info("🔍 Testing PostgreSQL-specific features...")
    
    try:
        async with engine.begin() as conn:
            # Test UUID extension
            result = await conn.execute(text("SELECT uuid_generate_v4()"))
            test_uuid = result.scalar()
            logger.info(f"✅ UUID generation: {test_uuid}")
            
            # Test JSONB functionality
            result = await conn.execute(text("""
                SELECT '{"test": "value", "number": 42}'::jsonb -> 'test'
            """))
            json_value = result.scalar()
            logger.info(f"✅ JSONB operations: {json_value}")
            
            # Test timestamp with timezone
            result = await conn.execute(text("SELECT NOW() AT TIME ZONE 'UTC'"))
            utc_time = result.scalar()
            logger.info(f"✅ UTC timestamp: {utc_time}")
            
            # Test aggregate functions
            result = await conn.execute(text("SELECT AVG(75.5), SUM(100), COUNT(*)"))
            agg_result = result.fetchone()
            logger.info(f"✅ Aggregate functions: avg={agg_result[0]}, sum={agg_result[1]}, count={agg_result[2]}")
            
    except Exception as e:
        logger.error(f"❌ PostgreSQL features test failed: {e}")
        return False
        
    return True

async def main():
    """Run all PostgreSQL tests"""
    
    print("🚀 Nuraxi PostgreSQL Connection Test")
    print("=" * 50)
    
    # Get DATABASE_URL
    database_url = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:password@localhost:5432/nuraxi")
    print(f"Database URL: {database_url.replace(':password@', ':***@')}")
    print()
    
    tests = [
        ("PostgreSQL Connection", test_postgresql_connection),
        ("Table Creation", test_table_creation),
        ("Data Operations", test_data_operations),
        ("Database Indexes", test_indexes),
        ("PostgreSQL Features", test_postgresql_features),
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        print(f"Running {test_name}...")
        try:
            success = await test_func()
            if success:
                passed += 1
                print(f"✅ {test_name} passed")
            else:
                print(f"❌ {test_name} failed")
        except Exception as e:
            print(f"❌ {test_name} failed with exception: {e}")
        print()
    
    print("=" * 50)
    print(f"Test Results: {passed}/{total} passed")
    
    if passed == total:
        print("🎉 All tests passed! Your PostgreSQL setup is ready.")
        return 0
    else:
        print("⚠️  Some tests failed. Please check your PostgreSQL configuration.")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())