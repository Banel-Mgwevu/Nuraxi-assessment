import pytest
import asyncio
import os
from datetime import datetime, date
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool
import uuid

from main import app
from database import get_db
from models import Base
from ml import MLService

# Test database URL - use PostgreSQL test database or SQLite for CI
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", 
    "postgresql+asyncpg://postgres:password@localhost:5432/nuraxi_test"
)

# Fallback to SQLite only for CI environments where PostgreSQL isn't available
if os.getenv("CI") or os.getenv("GITHUB_ACTIONS"):
    TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

# Create test engine
if TEST_DATABASE_URL.startswith("sqlite"):
    test_engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
else:
    test_engine = create_async_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=True,
        echo=False,
    )

TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

async def override_get_db():
    async with TestingSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

app.dependency_overrides[get_db] = override_get_db

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
async def setup_database():
    """Setup test database"""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Clean up
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()

@pytest.fixture
def client():
    """Create test client"""
    return TestClient(app)

@pytest.fixture
def sample_user_id():
    """Generate a sample user ID"""
    return str(uuid.uuid4())

@pytest.fixture
def sample_events(sample_user_id):
    """Generate sample events data"""
    base_time = datetime.utcnow().replace(hour=10, minute=0, second=0, microsecond=0)
    return {
        "events": [
            {
                "user_id": sample_user_id,
                "timestamp": base_time.isoformat() + "Z",
                "event_type": "steps",
                "value": 1000
            },
            {
                "user_id": sample_user_id,
                "timestamp": base_time.replace(hour=11).isoformat() + "Z",
                "event_type": "heart_rate",
                "value": 75
            },
            {
                "user_id": sample_user_id,
                "timestamp": base_time.replace(hour=12).isoformat() + "Z",
                "event_type": "sleep",
                "value": 480
            }
        ]
    }

class TestEventIngestion:
    """Test event ingestion functionality"""
    
    @pytest.mark.asyncio
    async def test_ingest_events_success(self, client, sample_events, setup_database):
        """Test successful event ingestion"""
        response = client.post("/v1/events", json=sample_events)
        assert response.status_code == 200
        
        data = response.json()
        assert data["count"] == 3
        assert "Successfully ingested" in data["message"]
    
    @pytest.mark.asyncio 
    async def test_ingest_events_invalid_type(self, client, sample_user_id, setup_database):
        """Test event ingestion with invalid event type"""
        invalid_events = {
            "events": [
                {
                    "user_id": sample_user_id,
                    "timestamp": datetime.utcnow().isoformat() + "Z",
                    "event_type": "invalid_type",
                    "value": 100
                }
            ]
        }
        
        response = client.post("/v1/events", json=invalid_events)
        assert response.status_code == 422  # Validation error
    
    @pytest.mark.asyncio
    async def test_ingest_events_empty_list(self, client, setup_database):
        """Test event ingestion with empty events list"""
        empty_events = {"events": []}
        
        response = client.post("/v1/events", json=empty_events)
        assert response.status_code == 422  # Validation error

class TestAggregation:
    """Test daily aggregation functionality"""
    
    @pytest.mark.asyncio
    async def test_compute_aggregates_success(self, client, sample_events, sample_user_id, setup_database):
        """Test successful aggregate computation"""
        # First ingest some events
        client.post("/v1/events", json=sample_events)
        
        # Compute aggregates for today
        today = date.today().strftime("%Y-%m-%d")
        response = client.post(f"/v1/aggregate/{sample_user_id}?date={today}")
        
        assert response.status_code == 200
        
        data = response.json()
        assert data["user_id"] == sample_user_id
        assert data["date"] == today
        assert data["steps_total"] == 1000
        assert data["hr_avg"] == 75.0
        assert data["sleep_minutes"] == 480
    
    @pytest.mark.asyncio
    async def test_get_daily_aggregates_success(self, client, sample_events, sample_user_id, setup_database):
        """Test retrieving daily aggregates"""
        # First ingest events and compute aggregates
        client.post("/v1/events", json=sample_events)
        today = date.today().strftime("%Y-%m-%d")
        client.post(f"/v1/aggregate/{sample_user_id}?date={today}")
        
        # Retrieve aggregates
        response = client.get(f"/v1/users/{sample_user_id}/daily/{today}")
        
        assert response.status_code == 200
        
        data = response.json()
        assert data["user_id"] == sample_user_id
        assert data["date"] == today
        assert data["steps_total"] == 1000
    
    @pytest.mark.asyncio
    async def test_get_daily_aggregates_not_found(self, client, sample_user_id, setup_database):
        """Test retrieving non-existent daily aggregates"""
        today = date.today().strftime("%Y-%m-%d")
        response = client.get(f"/v1/users/{sample_user_id}/daily/{today}")
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_compute_aggregates_invalid_date(self, client, sample_user_id, setup_database):
        """Test aggregate computation with invalid date format"""
        response = client.post(f"/v1/aggregate/{sample_user_id}?date=invalid-date")
        assert response.status_code == 400

class TestMLService:
    """Test ML service functionality"""
    
    def test_ml_service_initialization(self):
        """Test ML service initialization"""
        ml_service = MLService()
        assert not ml_service.is_model_loaded()
        assert ml_service.get_current_version() is None
    
    @pytest.mark.asyncio
    async def test_train_model_success(self):
        """Test successful model training"""
        ml_service = MLService()
        
        # Sample training data
        features = [
            [8000, 70, 480],
            [5000, 85, 300],
            [12000, 65, 520],
            [3000, 90, 200]
        ]
        labels = [False, True, False, True]
        
        result = await ml_service.train_model(features, labels)
        
        assert "version" in result
        assert "metrics" in result
        assert "accuracy" in result["metrics"]
        assert ml_service.is_model_loaded()
    
    def test_predict_without_model(self):
        """Test prediction without loaded model"""
        ml_service = MLService()
        
        with pytest.raises(Exception, match="No model is currently loaded"):
            ml_service.predict([8000, 70, 480])
    
    @pytest.mark.asyncio
    async def test_train_and_predict(self):
        """Test training model and making predictions"""
        ml_service = MLService()
        
        # Training data
        features = [
            [8000, 70, 480],
            [5000, 85, 300],
            [12000, 65, 520],
            [3000, 90, 200],
            [10000, 68, 500],
            [4000, 88, 250]
        ]
        labels = [False, True, False, True, False, True]
        
        # Train model
        await ml_service.train_model(features, labels)
        
        # Make prediction
        result = ml_service.predict([7000, 72, 450])
        
        assert "version" in result
        assert "prediction" in result
        assert "probability" in result
        assert isinstance(result["prediction"], bool)
        assert 0.0 <= result["probability"] <= 1.0

class TestModelEndpoints:
    """Test ML model API endpoints"""
    
    @pytest.mark.asyncio
    async def test_train_model_endpoint(self, client, setup_database):
        """Test model training endpoint"""
        training_data = {
            "rows": [
                {"steps_total": 8000, "hr_avg": 70, "sleep_minutes": 480, "label": False},
                {"steps_total": 5000, "hr_avg": 85, "sleep_minutes": 300, "label": True},
                {"steps_total": 12000, "hr_avg": 65, "sleep_minutes": 520, "label": False},
                {"steps_total": 3000, "hr_avg": 90, "sleep_minutes": 200, "label": True}
            ]
        }
        
        response = client.post("/v1/model/train", json=training_data)
        assert response.status_code == 200
        
        data = response.json()
        assert "version" in data
        assert "metrics" in data
        assert "accuracy" in data["metrics"]
    
    @pytest.mark.asyncio
    async def test_predict_with_features(self, client, setup_database):
        """Test prediction endpoint with direct features"""
        # First train a model
        training_data = {
            "rows": [
                {"steps_total": 8000, "hr_avg": 70, "sleep_minutes": 480, "label": False},
                {"steps_total": 5000, "hr_avg": 85, "sleep_minutes": 300, "label": True},
                {"steps_total": 12000, "hr_avg": 65, "sleep_minutes": 520, "label": False},
                {"steps_total": 3000, "hr_avg": 90, "sleep_minutes": 200, "label": True}
            ]
        }
        client.post("/v1/model/train", json=training_data)
        
        # Make prediction
        prediction_data = {
            "features": {
                "steps_total": 7000,
                "hr_avg": 72,
                "sleep_minutes": 450
            }
        }
        
        response = client.post("/v1/predict", json=prediction_data)
        assert response.status_code == 200
        
        data = response.json()
        assert "version" in data
        assert "prediction" in data
        assert "probability" in data
        assert isinstance(data["prediction"], bool)
        assert 0.0 <= data["probability"] <= 1.0

class TestHealthCheck:
    """Test health check endpoint"""
    
    def test_health_check(self, client):
        """Test health check endpoint"""
        response = client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data