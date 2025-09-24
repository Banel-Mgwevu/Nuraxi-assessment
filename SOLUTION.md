# Solution Design and Trade-offs

This document outlines the key design decisions, architecture choices, and trade-offs made in implementing the Nuraxi wearable analytics backend service.

## Architecture Overview

The solution follows a modern async Python web architecture with clear separation of concerns:

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   FastAPI App   │    │   Database      │    │   ML Service    │
│                 │────│   (PostgreSQL)  │    │   (scikit-learn)│
│ • REST APIs     │    │                 │    │                 │
│ • SSE Streaming │    │ • Async queries │    │ • Model training│
│ • Validation    │    │ • Transactions  │    │ • Predictions   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## Key Design Decisions

### 1. Async-First Architecture

**Decision**: Used SQLAlchemy 2.0 async with asyncpg throughout the application.

**Rationale**:
- Better concurrency handling for I/O-bound operations
- Improved scalability under load
- Modern Python best practices
- Non-blocking database operations

**Trade-offs**:
- ✅ Higher throughput and better resource utilization
- ✅ Better support for long-running connections (SSE)
- ❌ Slightly more complex code and debugging
- ❌ Limited library ecosystem compared to sync code

### 2. Database Schema Design

**Events Table**:
```sql
CREATE TABLE events (
    id SERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    event_type VARCHAR(50) NOT NULL,
    value NUMERIC NOT NULL
);
```

**Design Decisions**:
- **Composite indexing** on (user_id, timestamp) and (user_id, event_type, timestamp)
- **Timestamptz** for proper timezone handling
- **Numeric type** for values to handle both integers and floats
- **Simple schema** optimized for time-series queries

**Trade-offs**:
- ✅ Fast queries for aggregation by user and date
- ✅ Flexible value storage for different metric types
- ❌ No built-in data validation at database level
- ❌ Potential for large table growth without partitioning

**Daily Aggregates Table**:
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

**Design Decisions**:
- **Composite primary key** for natural uniqueness
- **Denormalized storage** for fast retrieval
- **Default values** to handle missing data gracefully

**Trade-offs**:
- ✅ O(1) lookups by user and date
- ✅ Built-in upsert capability with composite PK
- ❌ Data duplication (stored in both events and aggregates)
- ❌ Manual consistency management required

### 3. ML Component Architecture

**Decision**: Simple, file-based model persistence with in-memory training.

**Model Selection Process**:
```python
models = {
    "logistic_regression": LogisticRegression(random_state=42, max_iter=1000),
    "hist_gradient_boosting": HistGradientBoostingClassifier(random_state=42)
}
```

**Design Decisions**:
- **Automatic model selection** based on validation accuracy
- **Feature scaling** with StandardScaler
- **Version management** using ISO timestamps
- **Joblib persistence** for model storage

**Trade-offs**:
- ✅ Simple and reliable model persistence
- ✅ Automatic feature scaling and model selection
- ✅ Easy to add new model types
- ❌ **Security risk**: Joblib can execute arbitrary code during deserialization
- ❌ No distributed training capability
- ❌ Limited model versioning and rollback features

**Security Considerations**:
The use of joblib for model persistence introduces a security vulnerability as it can deserialize and execute arbitrary Python code. For production use, consider:
- **skops.io**: Safer serialization format specifically designed for scikit-learn
- **ONNX**: Model format that's execution-safe
- **Custom serialization**: JSON-based parameter storage with model reconstruction

### 4. Real-time Streaming (SSE)

**Decision**: Server-Sent Events for real-time aggregate notifications.

**Implementation**:
```python
async def event_generator():
    queue = asyncio.Queue()
    event_streams[user_id].append(queue)
    
    while True:
        aggregate_data = await queue.get()
        yield f"data: {json.dumps(aggregate_data)}\n\n"
```

**Design Decisions**:
- **Per-user event queues** for targeted notifications
- **Background task integration** to notify after aggregate computation
- **Keepalive messages** to maintain connections
- **Graceful cleanup** when connections close

**Trade-offs**:
- ✅ Low-latency real-time updates
- ✅ Browser-native support (EventSource API)
- ✅ Automatic reconnection handling
- ❌ Memory usage grows with concurrent connections
- ❌ No message persistence or replay capability
- ❌ Single-server limitation (no clustering support)

### 5. API Design Choices

**Endpoint Structure**:
- `/v1/events` - RESTful resource-based naming
- `/v1/aggregate/{user_id}` - Action-based for compute operations  
- `/v1/users/{user_id}/daily/{date}` - Hierarchical resource access

**Design Decisions**:
- **Version prefix** (`/v1/`) for API evolution
- **Query parameters** for optional filters (date)
- **Comprehensive Pydantic models** for validation
- **Consistent error responses** across endpoints

**Trade-offs**:
- ✅ Clear, self-documenting API structure
- ✅ Strong type safety and validation
- ✅ Automatic OpenAPI documentation
- ❌ Slightly verbose endpoint paths
- ❌ No pagination implemented for large datasets

### 6. Error Handling Strategy

**Decision**: Centralized exception handling with detailed error responses.

**Implementation Pattern**:
```python
try:
    # Business logic
    await db.commit()
except Exception as e:
    await db.rollback()
    logger.error(f"Error context: {str(e)}")
    raise HTTPException(status_code=500, detail=f"Descriptive error: {str(e)}")
```

**Trade-offs**:
- ✅ Consistent error responses
- ✅ Detailed logging for debugging
- ✅ Proper transaction rollback
- ❌ May expose internal details in error messages
- ❌ No structured error codes for client handling

## Performance Considerations

### Database Optimization

1. **Indexing Strategy**:
   - Primary indexes on frequently queried columns
   - Composite indexes for multi-column queries
   - Timestamp indexing for time-range queries

2. **Query Patterns**:
   - Batch event insertion for better throughput
   - Aggregate queries using SQL functions (SUM, AVG)
   - Prepared statements through SQLAlchemy

3. **Connection Management**:
   - Async connection pooling
   - Proper session lifecycle management
   - Transaction boundary optimization

### Scalability Bottlenecks

**Current Limitations**:
1. **Single-server SSE**: Event streams tied to single application instance
2. **In-memory ML training**: Limited by server memory
3. **File-based model storage**: No distributed model registry
4. **No pagination**: Large result sets could cause memory issues

**Scaling Solutions**:
1. **Message queues** (Redis/RabbitMQ) for SSE scaling
2. **Distributed ML training** with external services
3. **Object storage** (S3) for model artifacts
4. **Database partitioning** for large event tables

## Testing Strategy

**Approach**: Comprehensive async testing with isolated test database.

**Test Categories**:
1. **Unit Tests**: Individual component testing
2. **Integration Tests**: Database and API endpoint testing
3. **ML Tests**: Model training and prediction validation
4. **Error Tests**: Exception handling and edge cases

**Trade-offs**:
- ✅ Good test coverage across all components
- ✅ Isolated test environment with SQLite
- ✅ Async test support with pytest-asyncio
- ❌ Tests don't cover production PostgreSQL specifics
- ❌ No performance or load testing included

## Deployment and Operations

### Docker Strategy

**Multi-stage approach**:
1. **Base Python image** with system dependencies
2. **Dependency installation** with caching optimization
3. **Application code** with proper permissions
4. **Non-root user** for security

**Trade-offs**:
- ✅ Reproducible deployments
- ✅ Security hardening with non-root user
- ✅ Efficient layer caching
- ❌ Larger image size compared to minimal alternatives
- ❌ No multi-architecture builds

### Environment Configuration

**Approach**: Environment variables for all configuration.

**Configuration**:
- Database connection strings
- Model storage paths
- Application settings

**Trade-offs**:
- ✅ 12-factor app compliance
- ✅ Easy container orchestration
- ✅ No secrets in code
- ❌ No configuration validation at startup
- ❌ Limited support for complex configuration structures

## Future Improvements

### Short-term (1-2 sprints)
1. **Pagination**: Add limit/offset to large result sets
2. **Input validation**: Enhanced Pydantic validators
3. **Metrics collection**: Prometheus metrics for monitoring
4. **Configuration validation**: Startup config checking

### Medium-term (1-2 months)
1. **Model security**: Replace joblib with skops.io
2. **Distributed SSE**: Redis-backed event streaming
3. **Database partitioning**: Time-based event table partitioning
4. **Rate limiting**: API throttling and abuse prevention

### Long-term (3-6 months)
1. **Microservices**: Split ML service into separate component
2. **Event streaming**: Kafka/Pulsar for real-time event processing
3. **Advanced ML**: Feature stores and model serving infrastructure
4. **Multi-tenancy**: Organization-level data isolation

## Conclusion

This solution prioritizes:
1. **Developer experience** with strong typing and async patterns
2. **Operational simplicity** with Docker and clear documentation
3. **Extensibility** through modular design and clear interfaces
4. **Production readiness** with proper error handling and logging

The main trade-offs focus on simplicity over advanced features, making it suitable for the stated 4-hour development timeline while providing a solid foundation for future enhancements.