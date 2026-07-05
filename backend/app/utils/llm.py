"""Resilient LLM invocation.

Hosted models return transient 429/5xx under load (we hit a 503 "high demand"
from Gemini). Retrying with exponential backoff turns most of these into a slight
delay instead of a failed turn. Non-transient errors (bad request, auth) are
re-raised immediately — no point retrying those.
"""

from __future__ import annotations

import time

from pydantic_ai.exceptions import ModelHTTPError

_TRANSIENT_STATUS = {429, 500, 502, 503, 504}


def run_agent_sync(agent, prompt: str, *, retries: int = 4, base_delay: float = 3.0):
    """agent.run_sync(prompt) with backoff on transient upstream errors.

    Defaults tuned for Gemini's free tier (5 requests/minute): backoff grows
    3 -> 6 -> 12 -> 24s so a burst of calls in one multi-agent turn rides out the
    per-minute cooldown instead of failing. Enable billing to raise the RPM limit
    and make this rarely trigger.
    """
    for attempt in range(retries + 1):
        try:
            return agent.run_sync(prompt)
        except ModelHTTPError as exc:
            if exc.status_code in _TRANSIENT_STATUS and attempt < retries:
                time.sleep(base_delay * (2**attempt))
                continue
            raise
