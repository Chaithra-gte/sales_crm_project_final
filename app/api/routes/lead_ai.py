from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.user import User
from app.api.deps import get_current_user
from app.services import lead as lead_service
from app.services import activity as activity_service
from app.services import lead_ai_service

router = APIRouter(tags=["AI Lead Scoring"])

@router.get("/leads/{lead_id}/ai-score")
async def get_lead_ai_score(
    lead_id: int, 
    db: Session = Depends(get_db), 
    user: User = Depends(get_current_user)
):
    lead = lead_service.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    # Fetch related activities
    activities = activity_service.get_activities_by_lead(db, lead_id)
    
    # Call AI service
    try:
        result = await lead_ai_service.generate_lead_score(db, lead, activities)
    except Exception as e:
        return {"score": None, "reason": f"System error: {str(e)}"}
    
    return result

@router.get("/leads/{lead_id}/summary")
async def get_lead_summary_route(
    lead_id: int, 
    db: Session = Depends(get_db), 
    user: User = Depends(get_current_user)
):
    lead = lead_service.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    # Fetch related activities
    activities = activity_service.get_activities_by_lead(db, lead_id)
    
    # Call AI service
    try:
        result = await lead_ai_service.generate_lead_summary(db, lead, activities)
    except Exception as e:
        return {"summary": f"System error: {str(e)}"}
    
    return result
