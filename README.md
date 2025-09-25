# Nuraxi Wearable Analytics API

A FastAPI-based backend service for ingesting wearable events, computing daily aggregates, and providing ML-powered predictions for personalized longevity insights.

**⚠️ PostgreSQL Required**: This application requires PostgreSQL as the database backend.

## Features

- **Event Ingestion**: Batch ingestion of wearable events (heart rate, steps, sleep)
- **Daily Aggregation**: Compute and store daily metrics with idempotent operations
- **Machine Learning**: Binary classifier for predicting low energy days
- **Real-time Streaming**: Server-Sent Events (SSE) for live aggregate updates
- **Async Architecture**: Built with FastAPI, SQLAlchemy 2.0 async, and asyncpg
- **PostgreSQL Storage**: Full PostgreSQL integration with advanced features
- **Containerized**: Docker and Docker Compose support
- **Type Safety**: Comprehensive Pydantic models and type hints
- **Testing**: Pytest suite with async support

## Architecture

```
├── main.py              # FastAPI application and endpoints
├── models.py            # SQLAlchemy database models (PostgreSQL)
├── schemas.py           # Pydantic request/response models
├── database.py          # PostgreSQL connection and session management
├── ml.py                # Machine learning service
├── test_main.py         # Pytest test suite
├── Dockerfile           # Container image definition
├── docker-compose.yml   # Multi-service orchestration (PostgreSQL + App)
└── requirements.txt     # Python dependencies
```

## Quick Start (Recommended)

### Using Docker Compose with PostgreSQL

1. **Clone and start services**:
   ```bash
   git clone <repository-url>
   cd nuraxi-backend
   docker-compose up --build
   ```

2. **Wait for services to start**:
   - PostgreSQL will initialize first
   - App will connect once PostgreSQL is ready

3. **Access the API**:
   - API Documentation: http://localhost:8000/docs
   - Health Check: http://localhost:8000/health

### Local Development with PostgreSQL

1. **Start PostgreSQL**:
   ```bash
   # Option 1: Using Docker
   docker run -d --name nuraxi-postgres \
     -e POSTGRES_DB=nuraxi \
     -e POSTGRES_USER=postgres \
     -e POSTGRES_PASSWORD=password \
     -p 5432:5432 postgres:15.4-alpine

   # Option 2: Using local PostgreSQL installation
   # Ensure PostgreSQL is running and create database:
   createdb nuraxi
   ```

2. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Set environment variables**:
   ```bash
   export DATABASE_URL="postgresql+asyncpg://postgres:password@localhost:5432/nuraxi"
   export MODELS_DIR="./models"
   ```

4. **Run the application**:
   ```bash
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

## PostgreSQL Database Schema

The application automatically creates the following tables on startup:

### Events Table
```sql
CREATE TABLE events (
    id SERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    event_type VARCHAR(50) NOT NULL CHECK (event_type IN ('heart_rate', 'steps', 'sleep')),
    value NUMERIC NOT NULL
);

-- Indexes for performance
CREATE INDEX idx_events_user_timestamp ON events (user_id, timestamp);
CREATE INDEX idx_events_user_type_timestamp ON events (user_id, event_type, timestamp);
```

### Daily Aggregates Table
```sql
CREATE TABLE daily_aggregates (
    user_id UUID,
    date DATE,
    steps_total INTEGER DEFAULT 0,
    hr_avg FLOAT DEFAULT 0.0,
    sleep_minutes INTEGER DEFAULT 0,
    computed_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (user_id, date)
);
```

### Model Registry Table
```sql
CREATE TABLE model_registry (
    id SERIAL PRIMARY KEY,
    version VARCHAR(100) UNIQUE NOT NULL,
    path TEXT NOT NULL,
    metrics JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_model_created_at ON model_registry (created_at);
```

## API Endpoints

### Event Ingestion
```http
POST /v1/events
Content-Type: application/json

{
  "events": [
    {
      "user_id": "550e8400-e29b-41d4-a716-446655440000",
      "timestamp": "2024-01-01T10:00:00Z",
      "event_type": "heart_rate",
      "value": 75
    }
  ]
}
```

### Daily Aggregation
```http
POST /v1/aggregate/{user_id}?date=2024-01-01
```

### Retrieve Aggregates
```http
GET /v1/users/{user_id}/daily/2024-01-01
```

### Train ML Model
```http
POST /v1/model/train
Content-Type: application/json

{
  "rows": [
    {
      "steps_total": 8000,
      "hr_avg": 70.5,
      "sleep_minutes": 480,
      "label": false
    }
  ]
}
```

### Make Predictions
```http
POST /v1/predict
Content-Type: application/json

{
  "features": {
    "steps_total": 7500,
    "hr_avg": 72.0,
    "sleep_minutes": 450
  }
}
```

### Real-time Streaming
```http
GET /v1/stream/{user_id}
Accept: text/event-stream
```

## Testing with PostgreSQL

### Run Tests with Local PostgreSQL
```bash
# Create test database
createdb nuraxi_test

# Set test database URL
export TEST_DATABASE_URL="postgresql+asyncpg://postgres:password@localhost:5432/nuraxi_test"

# Install test dependencies
pip install pytest pytest-asyncio httpx

# Run tests
pytest test_main.py -v

# Run with coverage
pytest test_main.py --cov=. --cov-report=html
```

### Run Tests with Docker PostgreSQL
```bash
# Start test PostgreSQL container
docker run -d --name test-postgres \
  -e POSTGRES_DB=nuraxi_test \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=password \
  -p 5433:5432 postgres:15.4-alpine

# Set test database URL
export TEST_DATABASE_URL="postgresql+asyncpg://postgres:password@localhost:5433/nuraxi_test"

# Run tests
pytest test_main.py -v
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql+asyncpg://postgres:password@localhost:5432/nuraxi` |
| `TEST_DATABASE_URL` | PostgreSQL test database connection | `postgresql+asyncpg://postgres:password@localhost:5432/nuraxi_test` |
| `MODELS_DIR` | Directory for ML model storage | `/app/models` |

## PostgreSQL Features Used

### Advanced Data Types
- **UUID**: For user identifiers with proper indexing
- **TIMESTAMPTZ**: Timezone-aware timestamps for global users
- **JSONB**: Flexible storage for ML model metrics
- **NUMERIC**: Precise decimal values for sensor data

### Performance Optimizations
- **Composite Indexes**: Multi-column indexes for complex queries
- **Connection Pooling**: Async connection management
- **Query Optimization**: Efficient aggregation queries using SQL functions

### Data Integrity
- **Primary Keys**: Natural composite keys for aggregates
- **Foreign Key Constraints**: Data consistency (can be added)
- **Check Constraints**: Event type validation
- **Unique Constraints**: Model version uniqueness

## Machine Learning with PostgreSQL

The ML component leverages PostgreSQL for:
- **Training Data Storage**: Historical aggregates for model training
- **Model Metadata**: Version tracking and performance metrics in JSONB
- **Feature Engineering**: SQL-based aggregate computations
- **Prediction Logging**: Store predictions for analysis (optional)

## Deployment

### Production PostgreSQL Setup
```bash
# Using managed PostgreSQL (recommended)
export DATABASE_URL="postgresql+asyncpg://user:password@your-postgres-host:5432/nuraxi"

# Or using Docker with persistent volumes
docker run -d --name nuraxi-postgres \
  -e POSTGRES_DB=nuraxi \
  -e POSTGRES_USER=nuraxi_user \
  -e POSTGRES_PASSWORD=secure_password \
  -v postgres_data:/var/lib/postgresql/data \
  -p 5432:5432 postgres:15.4-alpine
```

### Health Checks
The application includes PostgreSQL-specific health checks:
- Database connectivity verification
- Table existence validation
- Connection pool status

## Performance Considerations

### PostgreSQL Optimization
- **Indexing Strategy**: Optimized for time-series queries
- **Connection Pooling**: Async pooling with proper lifecycle management  
- **Query Patterns**: Efficient aggregation using SQL functions
- **Bulk Operations**: Batch inserts for better throughput

### Scaling PostgreSQL
- **Read Replicas**: Scale read operations for large datasets
- **Partitioning**: Time-based partitioning for events table
- **Connection Limits**: Proper connection pool sizing
- **Monitoring**: PostgreSQL-specific metrics and alerts

## Troubleshooting

### PostgreSQL Connection Issues

1. **Connection Refused**:
   ```bash
   # Check PostgreSQL is running
   docker ps | grep postgres
   # Or for local installation
   pg_isready -h localhost -p 5432
   ```

2. **Authentication Failed**:
   ```bash
   # Verify credentials in DATABASE_URL
   echo $DATABASE_URL
   # Test connection
   psql $DATABASE_URL -c "SELECT 1;"
   ```

3. **Database Not Found**:
   ```bash
   # Create database
   createdb nuraxi
   # Or using SQL
   psql -c "CREATE DATABASE nuraxi;"
   ```

4. **Permission Errors**:
   ```bash
   # Grant permissions to user
   psql -c "GRANT ALL PRIVILEGES ON DATABASE nuraxi TO your_user;"
   ```

### Performance Troubleshooting

1. **Slow Queries**:
   ```sql
   -- Enable query logging
   SET log_statement = 'all';
   -- Check running queries
   SELECT * FROM pg_stat_activity WHERE state = 'active';
   ```

2. **Connection Pool Issues**:
   ```bash
   # Check connection limits
   psql -c "SELECT * FROM pg_stat_database WHERE datname = 'nuraxi';"
   ```

## Security Considerations

### PostgreSQL Security
- **Connection Encryption**: Use SSL in production
- **User Permissions**: Principle of least privilege
- **Network Security**: Firewall rules for database access
- **Backup Strategy**: Regular automated backups

### Application Security
- **SQL Injection**: Protected by SQLAlchemy ORM
- **Connection Strings**: Secure environment variable storage
- **Model Persistence**: Consider skops.io instead of joblib for production

## Contributing

1. Fork the repository
2. Set up PostgreSQL locally or use Docker
3. Create a feature branch
4. Add tests for new functionality
5. Ensure all tests pass with PostgreSQL
6. Submit a pull request

## License

This project is part of a take-home assignment for Nuraxi.