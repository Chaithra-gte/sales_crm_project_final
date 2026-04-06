import json
import httpx
import logging
from typing import Any, Dict, Optional
from app.core.config import settings
from app.models.lead import Lead

logger = logging.getLogger(__name__)

def calculate_lead_score(lead: Lead) -> int:
    """
    Returns the AI-generated score stored in the database.
    """
    return lead.lead_score or 0

async def call_groq_json(prompt: str, system_prompt: str = "You are a professional sales assistant.") -> Optional[Dict[str, Any]]:
    """
    Shared utility to call Groq with JSON response format.
    """
    if not settings.GROQ_API_KEY:
        logger.warning("[AI] Groq API key missing")
        return None
        
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": settings.GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"}
    }
    
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, headers=headers, json=payload, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            return json.loads(content)
    except Exception as e:
        logger.error(f"[AI] Groq call failed: {e}")
        return None

async def generate_followup_email(lead: Lead) -> str:
    """
    Call Groq to create a personalized, data-driven follow-up email.
    """
    company_context = f" at {lead.company}" if lead.company else ""
    
    prompt = f"""
    Write a professional and concise sales follow-up email for this lead:
    - Name: {lead.first_name} {lead.last_name}
    - Company: {lead.company or 'Unknown'}
    - Status: {lead.status}
    
    The email should be warm but professional.
    Include a clear Subject: line at the very top.
    Do not include [placeholder] text; use only the data provided.
    Keep it under 150 words.
    
    Respond with a JSON object: {{"draft": "Subject: ...\\n\\nMessage..."}}
    """
    
    result = await call_groq_json(prompt, system_prompt="You are a professional sales automation assistant.")
    
    if result and "draft" in result:
        return result["draft"]
        
    # Fallback to smart template if AI fails
    first_name = lead.first_name or "there"
    return f"""Subject: Optimizing your sales process{company_context}

Hi {first_name},

I noticed your interest regarding our solutions. Considering you are exploring CRM options{company_context}, I wanted to reach out.

Our platform is designed to streamline your workflows and automate task tracking. I'd love to schedule a quick call this week to show you more.

Do you have any availability?

Best regards,
Your AI Sales Assistant
"""
