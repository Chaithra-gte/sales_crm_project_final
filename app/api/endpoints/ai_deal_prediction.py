from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Any, Dict

from app.db.session import get_db
from app.models.user import User
from app.api.deps import get_current_user
from app.services import ai_deal_prediction_service

router = APIRouter(prefix="/ai", tags=["AI Deal Prediction"])

@router.get("/deal-prediction/{deal_id}")
async def get_deal_prediction(
    deal_id: int,
    refresh: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Get AI-powered win probability and risk analysis for a specific deal.
    - Admins/Managers can view any deal prediction.
    - Sales reps can view predictions for deals they own.
    """
    from app.models.deal import Deal
    deal = db.query(Deal).filter(Deal.id == deal_id).first()
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
        
    # RBAC logic
    user_role = getattr(user, "role", "sales_rep")
    is_authorized = (user_role == "admin" or deal.owner_id == user.id)
    
    if not is_authorized:
        raise HTTPException(status_code=403, detail="Not authorized to view this deal's prediction")

    try:
        result = await ai_deal_prediction_service.predict_deal_outcome(db, deal_id, force_refresh=refresh)
        if "error" in result:
            # Return partial data instead of 500 for better UI experience
            return {
                "win_probability": 0,
                "risk_level": "Unknown",
                "recommended_action": "Analysis temporarily unavailable.",
                "reasoning": [result["error"]],
                "confidence": 0,
                "error": result["error"]
            }
        return result
    except Exception as e:
        return {
            "win_probability": 0,
            "risk_level": "Error",
            "recommended_action": "System error. Please try again later.",
            "reasoning": [str(e)],
            "confidence": 0,
            "error": str(e)
        }
