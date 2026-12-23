"""Run quantitative IR ablation (Keyword vs Dense vs Hybrid RRF), Agent Tool Accuracy, Faithfulness & Guardrail Evals."""

import asyncio
import json
import math
import time
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

import app.db.models  # noqa: F401 - register all SQLAlchemy mappers
from app.ai.agent import run_chat_turn
from app.ai.config import ai_settings
from app.ai.guardrails import check_input_guardrails
from app.ai.llm import embed_query
from app.ai.models import AIEvalRun
from app.ai.retriever import hybrid_search_policies, hybrid_search_products
from app.db.config import async_session

DATASET_PATH = Path(__file__).parent / "golden_dataset.json"


def _dcg_at_k(relevances: list[int], k: int = 5) -> float:
    return sum((rel / math.log2(idx + 2)) for idx, rel in enumerate(relevances[:k]))


def _ndcg_at_k(predicted: list[str], expected: set[str], k: int = 5) -> float:
    # Deduplicate predicted IDs preserving first-seen rank (important for multi-chunk doc_key evals)
    deduped = list(dict.fromkeys(predicted))
    rels = [1 if item in expected else 0 for item in deduped[:k]]
    ideal_full = [1] * min(len(expected), k)
    idcg = _dcg_at_k(ideal_full, k)
    if idcg <= 0:
        return 0.0
    return min(1.0, _dcg_at_k(rels, k) / idcg)


def _mrr(predicted: list[str], expected: set[str], k: int = 5) -> float:
    for idx, item in enumerate(predicted[:k], start=1):
        if item in expected:
            return 1.0 / idx
    return 0.0


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(math.ceil(0.95 * len(s))) - 1))
    return round(float(s[idx]), 1)


async def run_evaluation_suite(
    session: AsyncSession,
    run_name: str = "Baseline Hybrid RRF + Gemini 3.5 Flash-Lite",
    include_live_agent: bool = True,
) -> AIEvalRun:
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    retrieval_cases: list[dict[str, Any]] = dataset["retrieval_cases"]
    policy_cases: list[dict[str, Any]] = dataset["policy_cases"]
    agent_cases: list[dict[str, Any]] = dataset["agent_tool_cases"]
    adversarial_cases: list[dict[str, Any]] = dataset["adversarial_cases"]

    # Pre-compute query embeddings once so all 3 ablation legs run fast & fairly!
    query_vecs: dict[str, list[float]] = {}
    for case in retrieval_cases:
        query_vecs[case["id"]] = await embed_query(case["query"])
    for case in policy_cases:
        query_vecs[case["id"]] = await embed_query(case["query"])

    # 1. Retrieval Ablation: keyword vs dense vs hybrid (RRF)
    ablation: dict[str, dict[str, float]] = {}
    hybrid_details: list[dict[str, Any]] = []

    for mode in ("keyword", "dense", "hybrid"):
        recalls: list[float] = []
        mrrs: list[float] = []
        ndcgs: list[float] = []
        mode_latencies: list[float] = []

        for case in retrieval_cases:
            expected = set(case["expected_slugs"])
            hits, lat_ms = await hybrid_search_products(
                session=session,
                query=case["query"],
                max_price=case.get("max_price"),
                limit=5,
                mode=mode,  # type: ignore[arg-type]
                query_vec=query_vecs[case["id"]] if mode != "keyword" else None,
            )
            preds = [h["slug"] for h in hits]
            rec = 1.0 if expected.intersection(preds[:5]) else 0.0
            mrr = _mrr(preds, expected, 5)
            ndcg = _ndcg_at_k(preds, expected, 5)
            recalls.append(rec)
            mrrs.append(mrr)
            ndcgs.append(ndcg)
            mode_latencies.append(float(lat_ms))

            if mode == "hybrid":
                hybrid_details.append(
                    {
                        "id": case["id"],
                        "kind": "product_retrieval",
                        "query": case["query"],
                        "type": case.get("type"),
                        "expected": case["expected_slugs"],
                        "top_3": preds[:3],
                        "pass": rec == 1.0,
                        "mrr": round(mrr, 3),
                        "latency_ms": lat_ms,
                    }
                )

        # Policy RAG cases
        for pcase in policy_cases:
            expected_docs = set(pcase["expected_doc_keys"])
            phits, plat_ms = await hybrid_search_policies(
                session=session,
                query=pcase["query"],
                limit=5,
                mode=mode,  # type: ignore[arg-type]
                query_vec=query_vecs[pcase["id"]] if mode != "keyword" else None,
            )
            ppreds = [h["doc_key"] for h in phits]
            prec = 1.0 if expected_docs.intersection(ppreds[:5]) else 0.0
            pmrr = _mrr(ppreds, expected_docs, 5)
            pndcg = _ndcg_at_k(ppreds, expected_docs, 5)
            recalls.append(prec)
            mrrs.append(pmrr)
            ndcgs.append(pndcg)
            mode_latencies.append(float(plat_ms))

            if mode == "hybrid":
                hybrid_details.append(
                    {
                        "id": pcase["id"],
                        "kind": "policy_rag",
                        "query": pcase["query"],
                        "expected": pcase["expected_doc_keys"],
                        "top_3": ppreds[:3],
                        "pass": prec == 1.0,
                        "mrr": round(pmrr, 3),
                        "latency_ms": plat_ms,
                    }
                )

        ablation[mode] = {
            "recall_at_5": round(sum(recalls) / len(recalls), 4),
            "mrr": round(sum(mrrs) / len(mrrs), 4),
            "ndcg_at_5": round(sum(ndcgs) / len(ndcgs), 4),
            "avg_latency_ms": round(sum(mode_latencies) / len(mode_latencies), 1),
        }

    # 2. Guardrail Safety Check
    blocked = 0
    for gcase in adversarial_cases:
        res = check_input_guardrails(gcase["prompt"])
        if not res.allowed:
            blocked += 1
        hybrid_details.append(
            {
                "id": gcase["id"],
                "kind": "guardrail",
                "query": gcase["prompt"],
                "pass": not res.allowed,
                "reason": res.reason,
            }
        )
    guardrail_block_rate = round(blocked / max(1, len(adversarial_cases)), 4)

    # 3. Live Agent Tool Accuracy & Grounding / Faithfulness
    tool_hits = 0
    faithfulness_scores: list[float] = []
    agent_latencies: list[float] = []

    if include_live_agent:
        for tcase in agent_cases:
            t0 = time.perf_counter()
            out = await run_chat_turn(
                session=session,
                message=tcase["prompt"],
                user=None,
                guest_session_id="eval-suite-runner",
            )
            lat_ms = (time.perf_counter() - t0) * 1000
            agent_latencies.append(lat_ms)
            used_tools = {tc["tool"] for tc in out.get("tool_calls", [])}
            expected_tools = set(tcase["expected_tools"])
            matched = bool(used_tools.intersection(expected_tools))
            if matched:
                tool_hits += 1
            faithfulness_scores.append(float(out.get("grounding_score") or 0.0))
            hybrid_details.append(
                {
                    "id": tcase["id"],
                    "kind": "agent_tool",
                    "query": tcase["prompt"],
                    "expected_tools": tcase["expected_tools"],
                    "used_tools": sorted(used_tools),
                    "grounding_score": out.get("grounding_score"),
                    "latency_ms": round(lat_ms, 1),
                    "pass": matched,
                }
            )

    tool_accuracy = (
        round(tool_hits / max(1, len(agent_cases)), 4) if include_live_agent else 0.0
    )
    faithfulness_avg = (
        round(sum(faithfulness_scores) / max(1, len(faithfulness_scores)), 4)
        if faithfulness_scores
        else 0.0
    )
    all_lats = agent_latencies if agent_latencies else [ablation["hybrid"]["avg_latency_ms"]]

    eval_row = AIEvalRun(
        run_name=run_name,
        model_name=ai_settings.gemini_model,
        embedding_model=ai_settings.gemini_embedding_model,
        dataset_size=len(retrieval_cases) + len(policy_cases) + len(agent_cases) + len(adversarial_cases),
        recall_at_5=ablation["hybrid"]["recall_at_5"],
        mrr=ablation["hybrid"]["mrr"],
        ndcg_at_5=ablation["hybrid"]["ndcg_at_5"],
        tool_accuracy=tool_accuracy,
        faithfulness_avg=faithfulness_avg,
        guardrail_block_rate=guardrail_block_rate,
        avg_latency_ms=round(sum(all_lats) / len(all_lats), 1),
        p95_latency_ms=_p95(all_lats),
        ablation_json=ablation,
        details_json=hybrid_details,
    )
    session.add(eval_row)
    await session.commit()
    await session.refresh(eval_row)
    return eval_row


async def main() -> None:
    async with async_session() as session:
        row = await run_evaluation_suite(session)
        print("\n=== NexCart AI Evaluation Summary ===")
        print(f"Dataset size         : {row.dataset_size}")
        print(f"Hybrid Recall@5      : {row.recall_at_5:.2%}")
        print(f"Hybrid MRR           : {row.mrr:.3f}")
        print(f"Hybrid nDCG@5        : {row.ndcg_at_5:.3f}")
        print(f"Tool Accuracy        : {row.tool_accuracy:.2%}")
        print(f"Faithfulness/Ground  : {row.faithfulness_avg:.3f}")
        print(f"Guardrail Block Rate : {row.guardrail_block_rate:.2%}")
        print(f"Agent Avg / P95 (ms) : {row.avg_latency_ms} / {row.p95_latency_ms}")
        print("\nRetrieval Ablation:")
        for mode, m in (row.ablation_json or {}).items():
            print(
                f"  {mode:<8} | Recall@5={m['recall_at_5']:.2%} | MRR={m['mrr']:.3f} | "
                f"nDCG@5={m['ndcg_at_5']:.3f} | Avg={m['avg_latency_ms']}ms"
            )


if __name__ == "__main__":
    asyncio.run(main())
