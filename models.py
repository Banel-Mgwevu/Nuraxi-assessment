from sqlalchemy import Column, Integer, String, DateTime, Date, Float, Text, Index
from sqlalchemy.dialects.postgresql import UUID, JSON
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
import uuid

Base = declarative_base()

class Event(Base):
    """Wearable events table"""
    __tablename__ = "events"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(UUID(as_uuid=True), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    event_type = Column(String(50), nullable=False)
    value = Column(Float, nullable=False)
    
    __table_args__ = (
        Index('idx_events_user_timestamp', 'user_id', 'timestamp'),
        Index('idx_events_user_type_timestamp', 'user_id', 'event_type', 'timestamp'),
    )

class DailyAggregate(Base):
    """Daily aggregated metrics table"""
    __tablename__ = "daily_aggregates"
    
    user_id = Column(UUID(as_uuid=True), primary_key=True)
    date = Column(Date, primary_key=True)
    steps_total = Column(Integer, nullable=False, default=0)
    hr_avg = Column(Float, nullable=False, default=0.0)
    sleep_minutes = Column(Integer, nullable=False, default=0)
    computed_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

class ModelRegistry(Base):
    """ML model registry table"""
    __tablename__ = "model_registry"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    version = Column(String(100), nullable=False, unique=True)
    path = Column(Text, nullable=False)
    metrics = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    
    __table_args__ = (
        Index('idx_model_created_at', 'created_at'),
    )