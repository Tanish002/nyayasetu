"""Orchestrator schemas.

`OrchestratorPlan` is the classifier's structured output: which intents, whether
the answer depends on the user's state, and what still needs clarifying. The
orchestrator then returns exactly one of three results — ask clarifying
questions, deliver a grounded answer, or a plain message (small talk / feature
not yet available). Making the result a typed union keeps the API honest: callers
must handle each case.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.agents import FinalAnswer
from app.schemas.drafting import DraftedDocument


class Intent(StrEnum):
    RIGHTS = "rights"            # citizens' legal rights in plain language
    RESEARCH = "research"        # explain sections/acts/judgments
    PROCEDURE = "procedure"      # step-by-step how-to (file FIR/RTI, etc.)
    ELIGIBILITY = "eligibility"  # do I qualify (legal aid, consumer court, bail)
    DRAFTING = "drafting"        # generate a document (not built yet)
    SMALLTALK = "smalltalk"      # greeting / off-topic / meta


# Intents that are answered by the grounded Legal QA agent.
QA_INTENTS = {Intent.RIGHTS, Intent.RESEARCH, Intent.PROCEDURE, Intent.ELIGIBILITY}


class OrchestratorPlan(BaseModel):
    """Structured output of the intent classifier (runs on the cheap model)."""

    intents: list[Intent] = Field(
        description="One or more intents this request needs. Use 'smalltalk' for "
        "greetings or non-legal chatter."
    )
    jurisdiction_state: str | None = Field(
        default=None,
        description="The Indian State/UT the user mentioned (e.g. 'Karnataka'), or "
        "null if none was mentioned.",
    )
    jurisdiction_sensitive: bool = Field(
        description="True if the correct legal answer could depend on which Indian "
        "State/UT applies."
    )
    clarifying_questions: list[str] = Field(
        default_factory=list,
        description="Only questions whose answers would CHANGE the legal answer and "
        "that are NOT already covered by KNOWN FACTS. Empty if none are needed.",
    )
    rationale: str = Field(
        description="One sentence explaining the chosen intents and whether "
        "clarification is needed."
    )


class ClarifyingQuestions(BaseModel):
    kind: Literal["clarify"] = "clarify"
    intents: list[Intent]
    questions: list[str]
    rationale: str


class AssistantTurn(BaseModel):
    """A completed turn — may carry a grounded answer, a drafted document, or both
    (with a synthesized summary tying them together for multi-agent turns)."""

    kind: Literal["turn"] = "turn"
    intents: list[Intent]
    summary: str | None = None
    answer: FinalAnswer | None = None
    document: DraftedDocument | None = None


class MessageResponse(BaseModel):
    kind: Literal["message"] = "message"
    intents: list[Intent]
    text: str


OrchestratorResult = ClarifyingQuestions | AssistantTurn | MessageResponse
