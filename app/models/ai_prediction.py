from sqlalchemy import Column, Integer, String, Float, DateTime, JSON, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base_class import Base

class AIPrediction(Base):
    __tablename__ = "ai_predictions"

    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String, index=True) # "deal", "lead"
    entity_id = Column(Integer, index=True)
    
    win_probability = Column(Float)
    risk_level = Column(String) # Low, Medium, High
    recommended_action = Column(String)
    reasoning = Column(JSON) # List of strings
    confidence = Column(Float)
    snapshot = Column(JSON) # Snapshot of entity state (amount, stage, etc.)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Optional: Link to user who triggered it
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
