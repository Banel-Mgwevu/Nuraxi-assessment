from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any, Union
from datetime import datetime
from enum import Enum
import uuid

class EventType(str, Enum):
    """Valid event types"""
    HEART_RATE = "heart_rate"
    STEPS = "steps"
    SLEEP = "sleep"

class EventData(BaseModel):
    """Individual event data"""
    user_id: uuid.UUID
    timestamp: datetime = Field(..., description="ISO8601 UTC with Z suffix")
    event_type: EventType
    value: float
    
    @validator('timestamp')
    def validate_timestamp(cls, v):
        """Ensure timestamp is in UTC"""
        if v.tzinfo is None:
            raise ValueError("Timestamp must include timezone information")
        return v

class EventRequest(BaseModel):
    """Request body for event ingestion"""
    events: List[EventData] = Field(..., min_items=1, description="List of events to ingest")

class EventResponse(BaseModel):
    """Response for event ingestion"""
    message: str
    count: int

class AggregateResponse(BaseModel):
    """Response for daily aggregates"""
    user_id: uuid.UUID
    date: str = Field(..., description="Date in YYYY-MM-DD format")
    steps_total: int
    hr_avg: float
    sleep_minutes: int
    computed_at: str = Field(..., description="ISO8601 timestamp")

class TrainingRow(BaseModel):
    """Training data row"""
    steps_total: int
    hr_avg: float
    sleep_minutes: int
    label: bool

class TrainRequest(BaseModel):
    """Request body for model training"""
    rows: List[TrainingRow] = Field(..., min_items=1, description="Training data")

class TrainResponse(BaseModel):
    """Response for model training"""
    version: str
    metrics: Dict[str, float]

class PredictionFeatures(BaseModel):
    """Direct features for prediction"""
    steps_total: int
    hr_avg: float
    sleep_minutes: int

class PredictRequest(BaseModel):
    """Request body for predictions"""
    features: Optional[PredictionFeatures] = None
    user_id: Optional[uuid.UUID] = None
    date: Optional[str] = Field(None, description="Date in YYYY-MM-DD format")
    
    @validator('date')
    def validate_date_format(cls, v):
        """Validate date format if provided"""
        if v is not None:
            try:
                datetime.strptime(v, "%Y-%m-%d")
            except ValueError:
                raise ValueError("Date must be in YYYY-MM-DD format")
        return v
    
    def __init__(self, **data):
        super().__init__(**data)
        # Validate that either features or user_id/date are provided
        if not self.features and not (self.user_id and self.date):
            raise ValueError("Either features or user_id/date must be provided")

class PredictResponse(BaseModel):
    """Response for predictions"""
    version: str
    probability: float = Field(..., ge=0.0, le=1.0, description="Probability of low energy next day")
    prediction: bool = Field(..., description="Binary prediction")