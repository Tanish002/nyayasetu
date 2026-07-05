"""Golden retrieval eval set.

Each case is a realistic user question plus the section(s) that MUST be retrieved
to answer it well. This is what turns "the RAG feels okay" into a measured claim.
Grow this set as the corpus grows — it's the regression net for retrieval quality.
"""

from pydantic import BaseModel


class EvalCase(BaseModel):
    question: str
    expected_refs: list[str]  # any of these appearing in top_k counts as a hit
    jurisdictions: list[str] = ["central"]


EVAL_CASES: list[EvalCase] = [
    EvalCase(question="Can traffic police take my bike keys or seize my vehicle?",
             expected_refs=["S. 207", "S. 206"]),
    EvalCase(question="Can a police officer seize or impound my driving licence?",
             expected_refs=["S. 206"]),
    EvalCase(question="Do I need a driving licence to ride in a public place?",
             expected_refs=["S. 3"]),
    EvalCase(question="What is the legal blood alcohol limit for drunk driving?",
             expected_refs=["S. 185"]),
    EvalCase(question="Do I have to show my licence to a police officer on demand?",
             expected_refs=["S. 130"]),
    EvalCase(question="Is using a mobile phone or jumping a red light dangerous driving?",
             expected_refs=["S. 184"]),
    EvalCase(question="What are my rights when I am arrested by the police?",
             expected_refs=["Article 22"]),
    EvalCase(question="Must an arrested person be produced before a magistrate within 24 hours?",
             expected_refs=["Article 22"]),
    EvalCase(question="Is the right to life and personal liberty protected by the Constitution?",
             expected_refs=["Article 21"]),
    EvalCase(question="Can I be punished twice for the same offence (double jeopardy)?",
             expected_refs=["Article 20"]),
    # Consumer Protection Act, 2019
    EvalCase(question="Who counts as a consumer under Indian consumer law?",
             expected_refs=["S. 2(7)"]),
    EvalCase(question="Which consumer commission hears my complaint and what is the value limit?",
             expected_refs=["S. 34"]),
    EvalCase(question="Who is allowed to file a consumer complaint?",
             expected_refs=["S. 35"]),
    EvalCase(question="What remedies or relief can a consumer commission order?",
             expected_refs=["S. 39"]),
    EvalCase(question="What is the time limit to file a consumer complaint?",
             expected_refs=["S. 69"]),
    # Right to Information Act, 2005
    EvalCase(question="How do I make an RTI request for information?",
             expected_refs=["S. 6"]),
    EvalCase(question="How many days does a public authority have to reply to an RTI?",
             expected_refs=["S. 7"]),
    EvalCase(question="What kinds of information are exempt from RTI disclosure?",
             expected_refs=["S. 8"]),
    EvalCase(question="How do I appeal if my RTI request is not answered?",
             expected_refs=["S. 19"]),
]
