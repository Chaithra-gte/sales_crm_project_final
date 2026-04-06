"""
LLM Service — Groq API integration for Zia AI assistant.

Provides:
  classify_query(text) → "crm_query" | "help_query" | "action_query" | "general"
  generate_help_response(text, history) → str
  extract_action(text) → dict | None

Uses the user-provided Groq API key and model settings for all requests.
Every public function returns a safe default instead of raising.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional

import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# ── helpers ───────────────────────────────────────────────────────────────────

async def _call_groq(
    system: str, 
    user_msg: str, 
    history: Optional[List[Dict[str, str]]] = None,
    max_tokens: int = 512,
    temperature: float = 0.2,
    json_mode: bool = False
) -> Optional[str]:
    """
    Unified Groq API caller. Supports both single-turn and multi-turn (history).
    Returns the assistant text content on success, None on any failure.
    """
    if not settings.GROQ_API_KEY:
        logger.warning("[LLM] GROQ_API_KEY not configured")
        return None

    messages = [{"role": "system", "content": system}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_msg})

    try:
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient() as client:
            resp = await client.post(GROQ_URL, headers=headers, json=payload, timeout=12.0)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    except Exception as exc:
        logger.error("[LLM] Groq API call failed: %s", exc)
        return None


def _strip_fences(text: str) -> str:
    """Remove markdown code fences so json.loads works cleanly."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


# ── public functions ───────────────────────────────────────────────────────────

_CLASSIFY_SYSTEM = """\
You classify CRM assistant queries into exactly one of four categories.
Reply with ONLY a single JSON object — no prose, no markdown, no explanation.

Categories:
  "crm_query"    — user wants data from the CRM (leads, deals, activities, reminders, contacts, insights)
  "help_query"   — user asks how something works or needs guidance
  "action_query" — user wants to create or update a record (create lead, add reminder, create deal)
  "general"      — none of the above

Output format (exactly):
{"intent": "<category>"}
"""

async def classify_query(text: str) -> str:
    """
    Return one of: crm_query | help_query | action_query | general.
    Uses LLM via Groq for flexible classification.
    Never raises.
    """
    try:
        raw = await _call_groq(_CLASSIFY_SYSTEM, text, max_tokens=64, temperature=0, json_mode=True)
        if raw:
            data = json.loads(_strip_fences(raw))
            intent = data.get("intent", "general")
            if intent in ("crm_query", "help_query", "action_query", "general"):
                return intent
    except Exception as exc:
        logger.warning("[LLM] classify_query failed: %s", exc)
    
    # Simple keyword fallback if AI fails
    lower = text.lower()
    if any(k in lower for k in ["create", "add", "new"]): return "action_query"
    if any(k in lower for k in ["how", "explain", "what"]): return "help_query"
    return "general"


_HELP_SYSTEM = """\
You are Zia, the AI assistant for a sales CRM platform.
Answer the user's question clearly and concisely (3-5 sentences max).
Focus on CRM usage: managing leads, deals, contacts, activities, and reminders.
Do NOT use markdown headers. Use plain text or simple bullet points.
"""

async def generate_help_response(
    text: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> str:
    """
    Return a plain-text help answer using Groq with conversation history.
    """
    try:
        raw = await _call_groq(_HELP_SYSTEM, text, history=history, max_tokens=400)
        if raw:
            return raw.strip()
    except Exception as exc:
        logger.warning("[LLM] generate_help_response failed: %s", exc)

    return (
        "I can help you manage leads, deals, contacts, activities, and reminders. "
        "Try asking: \"Show my leads\", \"Active deals\", \"CRM summary\", or "
        "\"Create a lead for John Smith\"."
    )


_ACTION_SYSTEM = """\
You extract a structured action from a CRM assistant request.
Reply with ONLY a JSON object — no prose, no markdown, no explanation.

Supported actions:
create_lead: {first_name, last_name, email?, phone?, company?, status?}
add_reminder: {title, reminder_time (ISO-8601), description?}
create_deal: {name, amount?, stage?}

Output format:
{"action": "<category>", "params": { ... }}
"""

async def extract_action(text: str) -> Optional[Dict[str, Any]]:
    """
    Parse natural language into a structured action using Groq.
    """
    try:
        raw = await _call_groq(_ACTION_SYSTEM, text, max_tokens=256, temperature=0, json_mode=True)
        if raw:
            return json.loads(_strip_fences(raw))
    except Exception as exc:
        logger.warning("[LLM] extract_action failed: %s", exc)
    return None
