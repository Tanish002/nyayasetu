"""Agent I/O schemas.

`LegalAnswer` is the RAW structured output the LLM produces. `FinalAnswer` is what
we return AFTER the citation-verification gate — its citations are guaranteed to
correspond to sources we actually retrieved, and its disclaimer is our canonical
constant (never model-generated), so safety text can't be omitted or altered.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.retrieval import Citation


class CitedSection(BaseModel):
    """A citation as claimed by the model — verified before it reaches the user."""

    source_slug: str = Field(
        description="The source_slug of the cited law, exactly as shown in SOURCES "
        "(e.g. 'mv-act-1988')."
    )
    section_ref: str = Field(
        description="The section or article cited (e.g. 'S. 207' or 'Article 21')."
    )


class LawRef(BaseModel):
    statute: str  # e.g. "Motor Vehicles Act, 1988"
    section: str  # e.g. "S. 207"


class LegalAnswer(BaseModel):
    """Raw structured output from the QA agent (pre-verification)."""

    direct_answer: str = Field(
        description="A concise, direct answer to the question in plain language."
    )
    explanation: str = Field(
        description="A clear explanation grounded ONLY in the provided SOURCES."
    )
    exceptions: list[str] = Field(
        default_factory=list,
        description="Important caveats, conditions, or exceptions — including where "
        "the answer depends on the user's state/jurisdiction.",
    )
    citations: list[CitedSection] = Field(
        default_factory=list,
        description="Every source relied on. Cite ONLY from the provided SOURCES.",
    )


class FinalAnswer(BaseModel):
    """Verified, assembled answer returned to callers (the 6-part contract)."""

    direct_answer: str
    explanation: str
    relevant_laws: list[LawRef]
    exceptions: list[str]
    citations: list[Citation]
    disclaimer: str
    # Transparency: citations the model emitted that we could NOT verify (stripped).
    dropped_citations: list[CitedSection] = Field(default_factory=list)
    # False when no citation survived verification — answer is ungrounded, flag it.
    grounded: bool = True
