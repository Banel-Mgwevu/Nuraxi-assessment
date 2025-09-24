from fastapi import FastAPI, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, date
import asyncio
import json
import logging
from typing import List, Optional, Dict, Any, AsyncGenerator
from contextlib import asynccontextmanager
import uuid

from database import get_db, init_db
from models import Event, DailyAggregate, ModelRegistry
from schemas import (
    EventRequest, EventResponse, AggregateResponse, 
    TrainRequest, TrainResponse, PredictRequest, PredictResponse
)
from ml import MLService

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global ML service instance
ml_service = MLService()

# Event listeners for SSE
event_streams: Dict[str, List[asyncio.Queue]] = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle application lifespan events"""
    # Startup
    try:
        await init_db()
        await ml_service.load_latest_model()
        logger.info("Application startup completed")
    except Exception as e:
        logger.error(f"Startup failed: {str(e)}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Application shutdown")

# Initialize FastAPI app with lifespan
app = FastAPI(
    title="Nuraxi Wearable Analytics API",
    description="AI platform for personalized longevity insights",
    version="1.0.0",
    lifespan=lifespan
)

@app.post("/v1/events", response_model=EventResponse)
async def ingest_events(
    request: EventRequest,
    db: AsyncSession = Depends(get_db)
):
    """Ingest one or more wearable events for users"""
    try:
        events = []
        for event_data in request.events:
            event = Event(
                user_id=event_data.user_id,
                timestamp=event_data.timestamp,
                event_type=event_data.event_type,
                value=event_data.value
            )
            events.append(event)
        
        db.add_all(events)
        await db.commit()
        
        logger.info(f"Ingested {len(events)} events")
        return EventResponse(
            message=f"Successfully ingested {len(events)} events",
            count=len(events)
        )
    
    except Exception as e:
        await db.rollback()
        logger.error(f"Error ingesting events: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to ingest events: {str(e)}")

@app.post("/v1/aggregate/{user_id}", response_model=AggregateResponse)
async def compute_daily_aggregates(
    user_id: uuid.UUID,
    date: str = Query(..., description="Date in YYYY-MM-DD format"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_db)
):
    """Compute and persist daily aggregates for a user"""
    try:
        target_date = datetime.strptime(date, "%Y-%m-%d").date()
        
        # Query events for the specific date
        start_datetime = datetime.combine(target_date, datetime.min.time())
        end_datetime = datetime.combine(target_date, datetime.max.time())
        
        # Get aggregated data
        steps_result = await db.execute(
            select(func.sum(Event.value))
            .where(
                Event.user_id == user_id,
                Event.timestamp >= start_datetime,
                Event.timestamp <= end_datetime,
                Event.event_type == "steps"
            )
        )
        steps_total = steps_result.scalar() or 0
        
        hr_result = await db.execute(
            select(func.avg(Event.value))
            .where(
                Event.user_id == user_id,
                Event.timestamp >= start_datetime,
                Event.timestamp <= end_datetime,
                Event.event_type == "heart_rate"
            )
        )
        hr_avg = hr_result.scalar() or 0.0
        
        sleep_result = await db.execute(
            select(func.sum(Event.value))
            .where(
                Event.user_id == user_id,
                Event.timestamp >= start_datetime,
                Event.timestamp <= end_datetime,
                Event.event_type == "sleep"
            )
        )
        sleep_minutes = sleep_result.scalar() or 0
        
        # Create or update daily aggregate
        computed_at = datetime.utcnow()
        
        # Check if aggregate already exists
        existing = await db.execute(
            select(DailyAggregate)
            .where(
                DailyAggregate.user_id == user_id,
                DailyAggregate.date == target_date
            )
        )
        existing_aggregate = existing.scalar_one_or_none()
        
        if existing_aggregate:
            # Update existing
            existing_aggregate.steps_total = int(steps_total)
            existing_aggregate.hr_avg = float(hr_avg)
            existing_aggregate.sleep_minutes = int(sleep_minutes)
            existing_aggregate.computed_at = computed_at
            aggregate = existing_aggregate
        else:
            # Create new
            aggregate = DailyAggregate(
                user_id=user_id,
                date=target_date,
                steps_total=int(steps_total),
                hr_avg=float(hr_avg),
                sleep_minutes=int(sleep_minutes),
                computed_at=computed_at
            )
            db.add(aggregate)
        
        await db.commit()
        await db.refresh(aggregate)
        
        # Schedule SSE notification
        background_tasks.add_task(notify_sse_clients, str(user_id), aggregate)
        
        logger.info(f"Computed aggregates for user {user_id} on {date}")
        return AggregateResponse(
            user_id=aggregate.user_id,
            date=aggregate.date.strftime("%Y-%m-%d"),
            steps_total=aggregate.steps_total,
            hr_avg=aggregate.hr_avg,
            sleep_minutes=aggregate.sleep_minutes,
            computed_at=aggregate.computed_at.isoformat() + "Z"
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {str(e)}")
    except Exception as e:
        await db.rollback()
        logger.error(f"Error computing aggregates: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to compute aggregates: {str(e)}")

@app.get("/v1/users/{user_id}/daily/{date}", response_model=AggregateResponse)
async def get_daily_aggregates(
    user_id: uuid.UUID,
    date: str,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve previously computed daily aggregate"""
    try:
        target_date = datetime.strptime(date, "%Y-%m-%d").date()
        
        result = await db.execute(
            select(DailyAggregate)
            .where(
                DailyAggregate.user_id == user_id,
                DailyAggregate.date == target_date
            )
        )
        aggregate = result.scalar_one_or_none()
        
        if not aggregate:
            raise HTTPException(status_code=404, detail="Daily aggregate not found")
        
        return AggregateResponse(
            user_id=aggregate.user_id,
            date=aggregate.date.strftime("%Y-%m-%d"),
            steps_total=aggregate.steps_total,
            hr_avg=aggregate.hr_avg,
            sleep_minutes=aggregate.sleep_minutes,
            computed_at=aggregate.computed_at.isoformat() + "Z"
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {str(e)}")
    except Exception as e:
        logger.error(f"Error retrieving aggregates: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve aggregates: {str(e)}")

@app.post("/v1/model/train", response_model=TrainResponse)
async def train_model(
    request: TrainRequest,
    db: AsyncSession = Depends(get_db)
):
    """Train ML model on provided data"""
    try:
        # Extract features and labels
        features = []
        labels = []
        for row in request.rows:
            features.append([row.steps_total, row.hr_avg, row.sleep_minutes])
            labels.append(row.label)
        
        # Train model
        model_info = await ml_service.train_model(features, labels)
        
        # Save model metadata to database
        model_entry = ModelRegistry(
            version=model_info["version"],
            path=model_info["path"],
            metrics=model_info["metrics"],
            created_at=datetime.utcnow()
        )
        db.add(model_entry)
        await db.commit()
        
        logger.info(f"Trained model version {model_info['version']}")
        return TrainResponse(
            version=model_info["version"],
            metrics=model_info["metrics"]
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error training model: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to train model: {str(e)}")

@app.post("/v1/predict", response_model=PredictResponse)
async def predict(
    request: PredictRequest,
    db: AsyncSession = Depends(get_db)
):
    """Generate predictions using the latest trained model"""
    try:
        if not ml_service.is_model_loaded():
            raise HTTPException(status_code=400, detail="No trained model available")
        
        # Handle different request types
        if request.features:
            # Direct features provided
            features = [request.features.steps_total, request.features.hr_avg, request.features.sleep_minutes]
        elif request.user_id and request.date:
            # Fetch features from database
            target_date = datetime.strptime(request.date, "%Y-%m-%d").date()
            result = await db.execute(
                select(DailyAggregate)
                .where(
                    DailyAggregate.user_id == request.user_id,
                    DailyAggregate.date == target_date
                )
            )
            aggregate = result.scalar_one_or_none()
            if not aggregate:
                raise HTTPException(status_code=404, detail="Daily aggregate not found for prediction")
            
            features = [aggregate.steps_total, aggregate.hr_avg, aggregate.sleep_minutes]
        else:
            raise HTTPException(status_code=400, detail="Either features or user_id/date must be provided")
        
        # Make prediction
        prediction_result = ml_service.predict(features)
        
        return PredictResponse(
            version=prediction_result["version"],
            probability=prediction_result["probability"],
            prediction=prediction_result["prediction"]
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid input: {str(e)}")
    except Exception as e:
        logger.error(f"Error making prediction: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to make prediction: {str(e)}")

@app.get("/v1/stream/{user_id}")
async def stream_aggregates(user_id: str):
    """Stream newly computed aggregates for a user in real-time (SSE)"""
    
    async def event_generator() -> AsyncGenerator[str, None]:
        # Create a queue for this client
        queue = asyncio.Queue()
        
        # Add queue to the user's event streams
        if user_id not in event_streams:
            event_streams[user_id] = []
        event_streams[user_id].append(queue)
        
        try:
            while True:
                # Wait for new aggregate data
                try:
                    aggregate_data = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"data: {json.dumps(aggregate_data)}\n\n"
                except asyncio.TimeoutError:
                    # Send keepalive
                    yield f"data: {json.dumps({'type': 'keepalive'})}\n\n"
        except asyncio.CancelledError:
            logger.info(f"SSE connection closed for user {user_id}")
        finally:
            # Remove queue from event streams
            if user_id in event_streams:
                event_streams[user_id].remove(queue)
                if not event_streams[user_id]:
                    del event_streams[user_id]
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )

async def notify_sse_clients(user_id: str, aggregate: DailyAggregate):
    """Notify SSE clients of new aggregate data"""
    if user_id in event_streams:
        aggregate_data = {
            "user_id": str(aggregate.user_id),
            "date": aggregate.date.strftime("%Y-%m-%d"),
            "steps_total": aggregate.steps_total,
            "hr_avg": aggregate.hr_avg,
            "sleep_minutes": aggregate.sleep_minutes,
            "computed_at": aggregate.computed_at.isoformat() + "Z"
        }
        
        # Send to all connected clients for this user
        for queue in event_streams[user_id]:
            try:
                queue.put_nowait(aggregate_data)
            except asyncio.QueueFull:
                logger.warning(f"Queue full for user {user_id}, skipping notification")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)