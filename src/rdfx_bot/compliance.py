"""Promotion safety: a risk warning on every funnel post, and a block on claims that must never be posted.

Wording lives in messages/extras.yaml under  compliance:  (risk warnings and the banned phrases).
This is a safety net, not legal advice: have a compliance adviser check your final wording.
"""

from __future__ import annotations

import re

DEFAULT_BANNED = [
    "guarantee", "guaranteed", "guarantees", "easy money", "quick money", "fast money", "risk-free", "risk free",
    "no risk", "zero risk", "can't lose", "cannot lose", "never lose", "get rich", "passive income",
    "financial freedom", "double your", "triple your", "make money", "earn money", "sure profit", "sure thing",
]
RISK_VIP = "**Trading carries risk and could result in the loss of your capital.**"
RISK_MENTORSHIP = "**Trading carries risk and could result in the loss of your capital.**"
DEFAULT_RISK = {"funnel_vip": RISK_VIP, "funnel_mentorship": RISK_MENTORSHIP}


def banned_phrases(messages: dict) -> list[str]:
    configured = ((messages.get("extras") or {}).get("compliance") or {}).get("banned_phrases")
    return [str(p) for p in (configured if isinstance(configured, list) and configured else DEFAULT_BANNED) if str(p).strip()]


def find_banned(text: str, phrases: list[str]) -> str | None:
    """The first banned phrase found in the text (whole words, any capitals), or None."""
    for phrase in phrases:
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE):
            return phrase
    return None


def risk_warning(messages: dict, kind: str, pool: dict) -> str:
    """The risk line for a funnel kind. A pool can override it with its own  risk_warning:  in funnels.yaml."""
    if "risk_warning" in pool:
        return str(pool.get("risk_warning") or "").strip()
    configured = ((messages.get("extras") or {}).get("compliance") or {}).get("risk_warning") or {}
    return str(configured.get(kind) or DEFAULT_RISK.get(kind, "")).strip()
