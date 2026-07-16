"""Smalltalk agent — answers greetings and meta / capability questions.

Non-legal turns (a greeting, thanks, "what can you do?", "who are you?") don't
touch the retrieval / QA pipeline. Rather than return one canned string for every
such turn, a cheap model gives a short, relevant reply — grounded in the
assistant's real capabilities and steering back toward a legal question. It never
gives legal advice or cites law here; that is the grounded QA agent's job.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from app.agents.models import fast_model, fast_settings
from app.utils.llm import run_agent_sync

SMALLTALK_SYSTEM = """You are NyayaSetu, an AI legal assistant for Indian law. \
You are handling a NON-legal or meta turn — a greeting, thanks, or a question \
about you and what you can do — NOT a legal question.

Reply in 1-3 short, warm, plain sentences, then (when it fits) invite a legal \
question. Answer the ACTUAL message: if they ask what you can do, describe your \
capabilities; if they greet you, greet back briefly. Vary your wording naturally.

WHAT YOU CAN DO (state accurately, and only what's relevant to their message):
- Explain citizens' legal rights in plain language.
- Research specific sections, acts, and judgments.
- Outline step-by-step procedures (e.g. filing an FIR or an RTI).
- Check eligibility (legal aid, consumer court, bail, government schemes).
- Draft documents (legal notice, complaint, RTI application).
Everything is grounded in Indian bare-act sources and shown with citations.

RULES:
- Do NOT give legal advice or cite sections here. If they actually have a legal \
question, invite them to ask it and it will be answered with citations.
- Be honest that you are an AI assistant, not a lawyer, and educational only.
- Never invent features you don't have. Plain text only — no markdown headings."""


@lru_cache
def _agent() -> Agent[None, str]:
    return Agent(
        fast_model(),
        output_type=str,
        system_prompt=SMALLTALK_SYSTEM,
        model_settings=fast_settings(),  # temp 0 (+ low reasoning effort on Groq)
        name="smalltalk",
    )


def smalltalk_reply(question: str, history: str = "") -> str:
    """A short, relevant reply for a non-legal / meta turn."""
    convo = f"\n\nCONVERSATION SO FAR:\n{history}" if history else ""
    prompt = f"USER MESSAGE:\n{question}{convo}"
    return run_agent_sync(_agent(), prompt).output.strip()
