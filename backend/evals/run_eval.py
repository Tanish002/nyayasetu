"""Run the retrieval eval and report metrics.

Reports two configurations side by side so the value of reranking is visible:
  hybrid            : RRF fusion only
  hybrid + rerank   : fusion then cross-encoder

Metrics:
  Hit@k : fraction of cases where an expected section appears in top_k
  MRR   : mean reciprocal rank of the first expected section (rewards ranking it high)

Usage:  uv run python -m evals.run_eval
"""

from __future__ import annotations

from app.db.session import SessionLocal
from app.retrieval.retriever import retrieve
from evals.eval_cases import EVAL_CASES, EvalCase

TOP_K = 5


def _first_hit_rank(case: EvalCase, refs: list[str]) -> int | None:
    expected = set(case.expected_refs)
    for i, ref in enumerate(refs, 1):
        if ref in expected:
            return i
    return None


def _evaluate(session, use_rerank: bool) -> tuple[float, float, list[tuple[str, int | None]]]:
    hits, rr_sum = 0, 0.0
    rows: list[tuple[str, int | None]] = []
    for case in EVAL_CASES:
        results = retrieve(
            session, case.question, top_k=TOP_K,
            jurisdictions=case.jurisdictions, use_rerank=use_rerank,
        )
        refs = [c.base_ref for c in results]
        rank = _first_hit_rank(case, refs)
        if rank:
            hits += 1
            rr_sum += 1.0 / rank
        rows.append((case.question, rank))
    n = len(EVAL_CASES)
    return hits / n, rr_sum / n, rows


def main() -> None:
    with SessionLocal() as session:
        # warm models once
        retrieve(session, "warmup", top_k=1)

        print(f"\nRetrieval eval — {len(EVAL_CASES)} cases, top_k={TOP_K}\n" + "=" * 64)
        for label, use_rerank in [("hybrid", False), ("hybrid + rerank", True)]:
            hit, mrr, rows = _evaluate(session, use_rerank)
            print(f"\n### {label}")
            for q, rank in rows:
                mark = f"rank {rank}" if rank else "MISS"
                flag = "✓" if rank else "✗"
                print(f"  {flag} [{mark:>6}] {q[:58]}")
            print(f"  ── Hit@{TOP_K}: {hit:.0%}   MRR: {mrr:.3f}")
        print()


if __name__ == "__main__":
    main()
