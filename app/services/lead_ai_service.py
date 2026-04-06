import json
import logging
import httpx
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.lead import Lead
from app.models.activity import Activity

logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

async def generate_lead_score(db: Session, lead: Lead, activities: List[Activity]) -> Dict[str, Any]:
    """
    Call Groq API to analyze lead data and return a score + reason.
    """
    if not settings.GROQ_API_KEY:
        return {"score": None, "reason": "AI service unavailable (Missing API Key)"}

    # Prepare activity summary from passed activities
    activity_desc = [f"- {a.activity_type}: {a.title} ({a.status})" for a in activities[:5]]
    activity_text = "\n".join(activity_desc) if activity_desc else "No recent activities."

    prompt = f"""
    Analyze the following lead from our CRM and provide a sales readiness score (0-100) and a brief reasoning summary of why they are a good lead.
    
    LEAD DATA:
    - Name: {lead.first_name} {lead.last_name}
    - Email: {lead.email}
    - Company: {lead.company or 'Unknown'}
    - Current Status: {lead.status}
    
    RECENT ACTIVITIES:
    {activity_text}
    
    Reply ONLY with a JSON object in this format:
    {{"score": 78, "reason": "Lead showed high interest in the last meeting..."}}
    """

    try:
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {"role": "system", "content": "You are a professional sales scoring assistant."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"}
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(GROQ_URL, headers=headers, json=payload, timeout=10.0)
            resp.raise_for_status()
            data = resp.json()
            
            content = data["choices"][0]["message"]["content"]
            result = json.loads(content)
            
            score = result.get("score")
            if score is not None:
                lead.lead_score = score
                db.add(lead)
                db.commit()
            
            return {
                "score": score,
                "reason": result.get("reason", "No reason provided.")
            }

    except Exception as exc:
        logger.error(f"[Groq] Lead scoring failed: {exc}")
        return {"score": None, "reason": "AI service unavailable"}

async def generate_lead_summary(db: Session, lead: Lead, activities: List[Activity]) -> Dict[str, Any]:
    """
    Call Groq API to generate a concise 'Executive Brief' summary.
    """
    if not settings.GROQ_API_KEY:
        return {"summary": "AI summary unavailable (Missing API Key)"}

    activity_desc = [f"- {a.activity_type}: {a.title} ({a.status})" for a in activities[:10]]
    activity_text = "\n".join(activity_desc) if activity_desc else "No recent activities logged."

    prompt = f"""
    Create a highly concise 'Executive Brief' for this lead. 
    Focus on key context, buying intent, and the state of our relationship.
    
    LEAD: {lead.first_name} {lead.last_name} at {lead.company or 'Unknown'}
    STATUS: {lead.status}
    
    RECENT ACTIVITY:
    {activity_text}
    
    Format the response as a JSON object with a 'summary' key.
    The summary value should be a string containing a short, professional bulleted list (using Markdown).
    Example: {{"summary": "• **Strong Intent**: Lead requested pricing details...\\n• **Next Step**: Follow up on contract..."}}
    """

    try:
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {"role": "system", "content": "You are a professional CRM intelligence assistant."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"}
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(GROQ_URL, headers=headers, json=payload, timeout=12.0)
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            return json.loads(content)

    except Exception as exc:
        logger.error(f"[Groq] Lead summary failed: {exc}")
        return {"summary": "Failed to generate executive brief at this time."}
