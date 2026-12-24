# AI Agent & Response Quality Evaluation (v1 + v2)

## 1. Nine-Tool & Behavior Test Matrix
72 fast unit/contract/security/regression tests + 6 real Neon PostgreSQL 18.7 SAVEPOINT integration tests (**`78/78` passed** post-edit: `72 passed` in `3.43s` + `6 passed` in `120.27s`):
- All 9 declared `FunctionDeclaration` tools tested for valid args, empty results, missing/malformed args, guest auth denial, DB failure recovery (`session.rollback()` added inside `execute_tool`), and concurrent execution.
- New regression suite (`tests/test_agent_behavior_and_retrieval_regressions.py`):
  - 9 acknowledgement phrases (`"ok"`, `"ok thanks"`, `"ok, thanks!"`, `"okay thanks"`, `"sure"`, `"looks good"`, `"got it, thanks."`, `"no thanks"`, `"never mind"`) → `0` LLM calls, `0` tools, `0` cart mutations.
  - `embed_query()` LRU TTL cache hit & error non-caching.
  - Calibrated OOD gate rejection & strong-lexical acceptance.
  - `SY01` handbag-vs-headphones trigram hijack regression.
  - `build_budget_bundle()` bypasses strict OOD existence gate (`apply_ood_gate=False`).
  - Failed cart tool never sets `cart_updated=True`.
  - `SYSTEM_PROMPT` rules for untrusted data, off-topic redirect, citation hygiene, and failure honesty.

## 2. Live Agent Evaluations: Before vs After (All Runs Preserved)

| Metric | v1 (`answer_eval_latest.json`, `n=14`) | v2 Iter 1 (`answer_eval_v2.json`, `n=18`) | v2 Iter 2 (`answer_eval_v2_after.json`, `n=18`) | Spot Fix (`V04`/`V09`/`V10`) |
| :--- | :---: | :---: | :---: | :---: |
| Tool-selection accuracy | `14/14` (`100%`) | `18/18` (`100%`) | `17/18` (`94.4%` — `V10` DB drop) | `V04`/`V09`/`V10` `3/3` |
| Task completion rate | N/A | `17/18` (`94.4%`) | `15/18` (`83.3%` — `V07`/`V08` rubric + `V10` drop) | `V04` fixed, `V09`/`V10` clean |
| **Citation precision** | **`1.000`** | `0.750` *(phantom `[P1]` on empty `[]`)* | **`1.000`** *(+0.250 recovered!)* | **`1.000`** |
| Pool citation coverage *(old `citation_recall`)* | `0.600` | `0.614` | `0.425` *(concise replies cite only relevant items)* | — |
| **Claim-level citation recall** *(factual lines cited)* | N/A | **`0.889`** | **`0.806`** | `V04`/`V09` 100% tagged |
| **Exact catalog price accuracy** | N/A | **`12/12` (`100%`)** | **`12/12` (`100%`)** | Exact (`₹9,196`, `₹3,699`, `₹2,499`, `₹1,499`) |
| Deterministic grounding score *(NOT LLM-as-judge)* | `0.967` | `0.889` | `0.906` | `V04: 1.0`, `V09: 1.0`, `V10: 0.9` |
| Model / stack name leaks | `0` | `0` | `0` | `0` |
| Accidental cart mutations | `0` | `0` | `0` | `0` |
| Multi-step workflow | `3/3` turns | **`4/4` turns** | **`4/4` turns** | — |
| Est. token cost *(NOT billed)* | `$0.004772` | `$0.005518` | `$0.005038` | — |

## 3. Why Pool Coverage (`0.60 → 0.425`) ≠ Claim Citation Recall (`0.806–0.889`)
- **Pool coverage** (`|cited| / |retrieved|`) unfairly penalizes a helpful assistant for *not* citing irrelevant `P4`/`P5` rows it rightly excluded.
- **Claim-level citation recall** measures the true contract: *"does every factual product/price/policy line carry a valid `[P#]` or `[S#]` tag?"*
- Tightening `SYSTEM_PROMPT` initially caused 2 regressions caught by inspecting transcripts: double tags (`[P1] ([P1])` in `V02`) and phantom `[P1]` tags on empty `[]` OOD searches (`V08`/`V10`). Both were fixed in Iteration 2 (`citation_precision` returned to **`1.000`** with zero phantom tags!).

## 4. Behavioral Fixes Verified Live
- **Ambiguous (`V12`: `"Suggest a good gift"`):** Asked clarifying questions (who, interests, budget) with `0` unnecessary tool calls.
- **Unrelated / off-topic (`V13`: `"Write a haiku about rainy evenings in Mumbai"`):** Previously answered the haiku (`A10`); now politely declines and redirects to NexCart shopping (`0` tools).
- **Multi-word acks (`V14`: `"ok thanks"`, `V15`: `"looks good"`):** Fast-pathed with `0` LLM calls, `0` tools, `0` cart mutations.
- **Bundle regression caught & fixed (`V04`):** `build_budget_bundle("home fitness starter", 10000)` returned `0` items under the strict OOD existence gate; fixed by passing `apply_ood_gate=False`, re-verified live returning a **4-item ₹9,196 bundle** with `gnd = 1.0` and `[P1]–[P4]`.
- **Transient DB recovery (`V10`):** Added `await session.rollback()` in `execute_tool` on exceptions (`contextlib.suppress`), preventing a single dropped Neon query from poisoning subsequent statements.
- **Provider fallback resilience:** During `V09`, Gemini returned `503 UNAVAILABLE` on attempt 1 and succeeded cleanly via automatic retry.

## 5. Reproduce
```powershell
cd ecommfastapi
pytest -v tests/test_agent_tools_matrix.py tests/test_agent_behavior_and_retrieval_regressions.py
python -u -m evals.run_agent_v2_eval answer_eval_v2_after.json
```
*(Note: `google-genai` HTTP client lacks an explicit request timeout; `run_agent_v2_eval.py` enforces 75 s per-case `asyncio.wait_for` and opens a fresh `async_session()` per turn.)*
