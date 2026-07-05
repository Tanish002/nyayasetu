"""Drafting schemas + the required-field registry.

The registry is the heart of the "never assume information" rule: each document
type declares the fields it MUST have, and any that are missing become clarifying
questions before a single line is drafted.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class DocType(StrEnum):
    RTI = "rti_application"
    CONSUMER_COMPLAINT = "consumer_complaint"
    LEGAL_NOTICE = "legal_notice"
    OTHER = "other"


# doc_type -> [(field_key, clarifying_question)] that MUST be present to draft.
REQUIRED_FIELDS: dict[DocType, list[tuple[str, str]]] = {
    DocType.RTI: [
        ("applicant_name", "What is your full name (as the applicant)?"),
        ("applicant_address", "What is your address for correspondence?"),
        ("public_authority", "Which public authority/department should the RTI be addressed to?"),
        ("information_sought", "What specific information do you want to request?"),
    ],
    DocType.CONSUMER_COMPLAINT: [
        ("complainant_name", "What is your full name?"),
        ("complainant_city", "Which city and State are you in?"),
        ("opposite_party", "Who is the company/seller you're complaining against?"),
        ("product_or_service", "What product or service is involved?"),
        ("amount_paid", "How much did you pay (approx.)?"),
        ("deficiency", "What is the defect or deficiency in the product/service?"),
        ("relief_sought", "What remedy do you want (refund, replacement, compensation)?"),
    ],
    DocType.LEGAL_NOTICE: [
        ("sender_name", "What is your full name (the sender)?"),
        ("recipient_name", "Who is the notice addressed to (name/company)?"),
        ("grievance", "What is the grievance or dispute about?"),
        ("demand", "What are you demanding (specific action or amount)?"),
        ("timeline", "By when must they comply (e.g. 15 days)?"),
    ],
}


class DraftExtraction(BaseModel):
    """Structured output of the drafting extractor (cheap model)."""

    doc_type: DocType = Field(
        description="The kind of document requested. Use 'other' if it isn't one of "
        "the supported types."
    )
    fields: dict[str, str] = Field(
        default_factory=dict,
        description="Extracted values keyed by the canonical field_key (see the field "
        "list in the instructions). Only include fields you can fill from the request.",
    )


class DraftedDocument(BaseModel):
    doc_type: DocType
    title: str
    body: str  # markdown, ready to copy and edit
    disclaimer: str = ""


class DraftResult(BaseModel):
    """Outcome of a drafting attempt: either it needs info, or it produced a doc."""

    doc_type: DocType
    questions: list[str] = Field(default_factory=list)  # non-empty => needs info
    document: DraftedDocument | None = None
