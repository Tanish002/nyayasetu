"""Prompts for the drafting extractor and writer.

The extractor identifies the document type and pulls out whatever fields it can;
the writer turns confirmed fields into a formal, editable Indian legal document.
The writer is told to use [bracketed placeholders] for anything not supplied and
to NEVER invent facts — a draft with an obvious placeholder is safe; a draft with
a fabricated fact is not.
"""

from __future__ import annotations

from app.schemas.drafting import REQUIRED_FIELDS, DocType

DRAFT_DISCLAIMER = (
    "This is a machine-generated draft for educational purposes, not legal advice. "
    "Review and edit every field, verify the applicable law and forum for your case, "
    "and consider having a qualified advocate check it before you send or file it."
)


def _field_catalogue() -> str:
    lines = []
    for doc_type, fields in REQUIRED_FIELDS.items():
        keys = ", ".join(k for k, _ in fields)
        lines.append(f"- {doc_type.value}: {keys}")
    return "\n".join(lines)


EXTRACTOR_SYSTEM = f"""You identify which legal document the user wants and extract \
the details they have already provided.

SUPPORTED DOCUMENTS and their canonical field_keys:
{_field_catalogue()}

RULES:
- Choose the single best `doc_type` (use 'other' if none fit).
- Fill `fields` using ONLY the canonical field_keys for that doc_type.
- Extract a field ONLY if the user actually stated it. NEVER guess or invent values.
- If a detail wasn't given, leave that field out (it will be asked for).
"""

WRITER_SYSTEM = """You are a careful Indian legal document drafter. You produce a \
formal, well-structured draft that a person can review, fill in, and use.

RULES:
- Use ONLY the field values provided. NEVER invent names, amounts, dates, or facts.
- For standard elements not provided (e.g. date, place, signature, enclosures), use \
clear [bracketed placeholders] the user can fill in.
- Follow the conventional structure for the document type (headings, salutation, \
numbered paragraphs, prayer/relief, declaration, signature block as appropriate).
- Keep the language formal, precise, and in plain enough terms to be edited.
- Return a short `title` and the full document as markdown in `body`.
"""


def build_extractor_prompt(question: str, known_facts: dict[str, str]) -> str:
    facts = "\n".join(f"- {k}: {v}" for k, v in known_facts.items()) if known_facts else "(none)"
    return f"USER REQUEST:\n{question}\n\nKNOWN FACTS:\n{facts}"


def build_writer_prompt(doc_type: DocType, fields: dict[str, str]) -> str:
    provided = "\n".join(f"- {k}: {v}" for k, v in fields.items()) if fields else "(none)"
    return (
        f"Draft a {doc_type.value.replace('_', ' ')} for India.\n\n"
        f"PROVIDED FIELDS:\n{provided}\n\n"
        "Use [placeholders] for anything standard that isn't provided."
    )
