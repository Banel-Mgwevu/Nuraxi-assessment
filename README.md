# Nuraxi Wearable Analytics API

A FastAPI-based backend service for ingesting wearable events, computing daily aggregates, and providing ML-powered predictions for personalized longevity insights.

## Features

- **Event Ingestion**: Batch ingestion of wearable events (heart rate, steps, sleep)
- **Daily Aggregation**: Compute and store daily metrics with idempotent operations
- **Machine Learning**: Binary classifier for predicting low energy days
- **Real-time Streaming**: Server-Sent Events (SSE) for live aggregate updates
- **Async Architecture**: Built with FastAPI, SQLAlchemy 2.0 async, and asyncpg
- **Containerized**: Docker and Docker Compose support
- **Type Safety**: Comprehensive Pydantic models and type hints
- **Testing**: Pytest suite with async support

## Architecture

```
├── main.py              # FastAPI application and endpoints
├── models.py            # SQLAlchemy database models
├── schemas.py           # Pydantic request/response models
├── database.py          # Database connection and session management
├── ml.py                # Machine learning service
├── test_main.py         # Pytest test suite
├── Dockerfile           # Container image definition
├── docker-compose.yml   # Multi-service orchestration
└── requirements.txt     # Python dependencies
```

## Quick Start

### Using Docker Compose (Recommended)

1. **Clone and start services**:
   ```bash
   git clone <repository-url>
   cd nuraxi-backend
   docker-compose up --build
   ```

2. **Access the API**:
   - API Documentation: http://localhost:8000/docs
   - Health Check: http://localhost:8000/health

### Local Development

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Start PostgreSQL**:
   ```bash
   # Using Docker
   docker run -d --name postgres \
     -e POSTGRES_DB=nuraxi \
     -e POSTGRES_USER=postgres \
     -e POSTGRES_PASSWORD=password \
     -p 5432:5432 postgres:15.4-alpine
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

## Testing

Run the test suite:

```bash
# Install test dependencies
pip install pytest pytest-asyncio httpx aiosqlite

# Run tests
pytest test_main.py -v

# Run with coverage
pytest test_main.py --cov=. --cov-report=html
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql+asyncpg://postgres:password@localhost:5432/nuraxi` |
| `MODELS_DIR` | Directory for ML model storage | `/app/models` |

## Database Schema

### Events Table
- `id` (PK): Auto-incrementing integer
- `user_id`: UUID of the user
- `timestamp`: Timestamptz with timezone info
- `event_type`: Enum (heart_rate, steps, sleep)
- `value`: Numeric value of the event

### Daily Aggregates Table
- `user_id`, `date` (Composite PK): User and date
- `steps_total`: Sum of daily steps
- `hr_avg`: Average heart rate
- `sleep_minutes`: Total sleep minutes
- `computed_at`: Computation timestamp

### Model Registry Table
- `id` (PK): Auto-incrementing integer
- `version`: Model version string
- `path`: File path to saved model
- `metrics`: JSONB with model performance metrics
- `created_at`: Model creation timestamp

## Machine Learning

The service uses scikit-learn to train binary classifiers for predicting "low energy next day" based on:
- **Features**: steps_total, hr_avg, sleep_minutes
- **Models**: Logistic Regression and HistGradientBoosting
- **Selection**: Best performing model on validation set
- **Persistence**: Models saved with joblib to disk
- **Versioning**: Timestamp-based version management

## Real-time Features

Server-Sent Events (SSE) provide real-time updates:
- Automatic notifications when aggregates are computed
- Persistent connections with keepalive
- Per-user event streams
- Proper SSE formatting with double newline terminators

## Performance Considerations

- **Async Operations**: All database operations use async/await
- **Connection Pooling**: Configured for PostgreSQL async connections
- **Indexing**: Optimized indexes on frequently queried columns
- **Batch Processing**: Support for bulk event ingestion
- **Idempotent Operations**: Safe aggregate recomputation

## Security Notes

- **Model Persistence**: Using joblib for model serialization (consider skops.io for enhanced security)
- **Input Validation**: Comprehensive Pydantic validation
- **Error Handling**: Proper exception handling and logging
- **Container Security**: Non-root user in Docker container

## Monitoring and Logging

- **Health Checks**: Built-in health check endpoint
- **Structured Logging**: Comprehensive logging throughout the application
- **Metrics**: Model performance metrics stored and tracked
- **Error Tracking**: Detailed error messages and stack traces

## Development Notes

- **Type Safety**: Full type hints and Pydantic models
- **Code Organization**: Clear separation of concerns
- **Documentation**: OpenAPI/Swagger documentation at `/docs`
- **Testing**: Comprehensive test coverage with async support
- **Standards**: Follows FastAPI and SQLAlchemy best practices

## Troubleshooting

### Common Issues

1. **Database Connection Errors**:
   - Ensure PostgreSQL is running
   - Check DATABASE_URL environment variable
   - Verify network connectivity in Docker

2. **Model Training Failures**:
   - Check models directory permissions
   - Ensure sufficient training data (minimum 4 samples)
   - Review logs for detailed error messages

3. **SSE Connection Issues**:
   - Verify proper SSE client implementation
   - Check firewall and proxy settings
   - Monitor connection logs

### Logs and Debugging

View application logs:
```bash
# Docker Compose
docker-compose logs app

# Local development
# Logs are output to stdout/stderr
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## License

This project is part of a take-home assignment for Nuraxi.