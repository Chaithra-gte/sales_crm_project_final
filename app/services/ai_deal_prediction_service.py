import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.models.deal import Deal
from app.models.activity import Activity
from app.models.ai_prediction import AIPrediction
from app.services.ai import call_groq_json

logger = logging.getLogger(__name__)

async def predict_deal_outcome(db: Session, deal_id: int, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Predicts deal outcome using AI, with caching.
    """
    # 0. Ensure table exists
    try:
        _ensure_table(db)
    except Exception as e:
        logger.warning(f"[AI] Could not verify/create ai_predictions table: {e}")

    # 1. Check Cache
    if not force_refresh:
        cached = db.query(AIPrediction).filter(
            AIPrediction.entity_type == "deal",
            AIPrediction.entity_id == deal_id
        ).order_by(AIPrediction.updated_at.desc()).first()
        
        if cached:
            # Check for stale cache based on snapshot
            current_activities = db.query(Activity).filter(Activity.deal_id == deal_id).count()
            deal = db.query(Deal).filter(Deal.id == deal_id).first()
            
            if deal:
                is_stale = False
                if not cached.snapshot:
                    is_stale = True
                else:
                    snap = cached.snapshot
                    if snap.get("amount") != deal.amount or snap.get("stage") != deal.stage or snap.get("activity_count") != current_activities:
                        is_stale = True
                        logger.info(f"[AI] Cache stale for Deal {deal_id} due to state change.")

                if not is_stale and (datetime.utcnow() - cached.updated_at).total_seconds() < 86400:
                    return {
                        "win_probability": cached.win_probability,
                        "risk_level": cached.risk_level,
                        "recommended_action": cached.recommended_action,
                        "confidence": cached.confidence,
                        "reasoning": cached.reasoning,
                        "cached": True,
                        "updated_at": cached.updated_at.isoformat()
                    }

    # 2. Fetch Fresh Data
    deal = db.query(Deal).filter(Deal.id == deal_id).first()
    if not deal:
        return {"error": "Deal not found"}

    # Counts for summary
    activity_count = db.query(Activity).filter(Activity.deal_id == deal_id).count()
    calls = db.query(Activity).filter(Activity.deal_id == deal_id, Activity.activity_type == "Call").count()
    emails = db.query(Activity).filter(Activity.deal_id == deal_id, Activity.activity_type == "Email").count()
    meetings = db.query(Activity).filter(Activity.deal_id == deal_id, Activity.activity_type == "Meeting").count()
    
    last_activity = db.query(Activity).filter(Activity.deal_id == deal_id).order_by(Activity.created_at.desc()).first()
    last_activity_days = (datetime.utcnow() - last_activity.created_at).days if last_activity else 999
    
    days_since_created = (datetime.utcnow() - deal.created_at).days
    expected_close_in_days = (deal.closing_date - datetime.utcnow()).days if deal.closing_date else 30 # fallback

    # Generate exact summary requested by USER
    summary = {
        "deal_stage": deal.stage,
        "deal_value": deal.amount,
        "days_since_created": days_since_created,
        "expected_close_in_days": expected_close_in_days,
        "activity_count": activity_count,
        "last_activity_days": last_activity_days,
        "calls": calls,
        "emails": emails,
        "meetings": meetings
    }

    # 3. Call AI - Strict Prompt
    prompt = f"""
    Analyze the following deal data and predict the outcome:
    {summary}
    
    Predict win probability (0–100), classify risk level (Low/Medium/High), 
    and suggest the next best action with reasoning.
    
    Return STRICT JSON:
    {{
      "win_probability": number,
      "risk_level": "Low/Medium/High",
      "recommended_action": "text",
      "confidence": number (0–1),
      "reasoning": ["text", "text"]
    }}
    """
    
    prediction_data = await call_groq_json(prompt, system_prompt="You are a professional sales intelligence assistant.")
    if not prediction_data:
        return {"error": "AI analysis failed or returned invalid format"}

    # 4. Save/Update Cache
    try:
        prediction = AIPrediction(
            entity_type="deal",
            entity_id=deal_id,
            win_probability=prediction_data.get("win_probability"),
            risk_level=prediction_data.get("risk_level"),
            recommended_action=prediction_data.get("recommended_action"),
            reasoning=prediction_data.get("reasoning"),
            confidence=prediction_data.get("confidence"),
            snapshot={
                "amount": deal.amount,
                "stage": deal.stage,
                "activity_count": activity_count
            }
        )
        db.add(prediction)
        db.commit()
    except Exception as e:
        logger.error(f"[AI] Failed to cache prediction: {e}")
        db.rollback()

    prediction_data["cached"] = False
    return prediction_data

def _ensure_table(db: Session):
    """Ensure the ai_predictions table exists."""
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS ai_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type VARCHAR(20),
            entity_id INTEGER,
            win_probability FLOAT,
            risk_level VARCHAR(20),
            recommended_action TEXT,
            reasoning JSON,
            confidence FLOAT,
            snapshot JSON,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            created_by_id INTEGER
        )
    """))
    # Opportunistically add column if it doesn't exist (SQLite)
    try:
        db.execute(text("ALTER TABLE ai_predictions ADD COLUMN snapshot JSON"))
    except:
        pass
    db.commit()
