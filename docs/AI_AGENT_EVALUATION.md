# AI Agent & Response Quality Evaluation

## 1. Nine-Tool Test Matrix (`tests/test_agent_tools_matrix.py`)

Unit tests validate all 9 declared `FunctionDeclaration` tools deterministically with isolated mocks; real SQL persistence, locks, and ownership checks are tested separately against Neon PostgreSQL 18.7 (`tests/test_postgres_integration.py`).

| Tool | Auth | Valid | Empty | Invalid / Missing Args | DB/HTTP Failure | Concurrent | Real PG Tested? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `hybrid_search_products` | Public | PASS | PASS | Clamped limit `1..8` | PASS (recovers cleanly) | PASS (5 parallel) | YES (`hybrid_search_products` + SQLi) |
| `compare_products` | Public | PASS | — | Truncated `<=4` | — | — | Indirect (uses `hybrid_search_products`) |
| `build_budget_bundle` | Public | PASS | Non-finite guard added | Clamped `2..5` | — | — | — |
| `search_store_policies` | Public | PASS | — | — | — | — | YES (`hybrid_search_policies` + SQLi) |
| `get_cart_summary` | Auth | PASS | — | Guest → `AUTHENTICATION_REQUIRED` | — | — | YES (via `add_to_cart` / checkout test) |
| `add_to_cart` | Auth | PASS | — | Missing `product_id` → error | — | — | YES (cumulative stock bypass blocked!) |
| `remove_from_cart` | Auth | PASS | Missing item → error | Guest → `AUTHENTICATION_REQUIRED` | — | — | YES (`delete_cart_item` ownership check) |
| `get_my_orders` | Auth | PASS | — | Guest → `AUTHENTICATION_REQUIRED` | — | — | Indirect (user-scoped SQL) |
| `cancel_my_order` | Auth | PASS | — | Non-numeric `order_id` → error | Shipped order → error | — | YES (cancels pending + restores stock) |
| *Unknown tool* | — | — | — | `drop_database` → `Unknown tool` | — | — | N/A |

## 2. Live Answer-Quality & Grounding Evaluation (`evals/results/answer_eval_latest.json`)

Evaluated live against `gemini-3.5-flash-lite` + Neon PostgreSQL 18.7 (`2026-12-24T13:13:33Z`, **no LLM-as-judge**; deterministic verifiers + manual transcript inspection).

| Metric | Result | Sample / Definition |
| :--- | :---: | :--- |
| Tool-selection accuracy | **100.0% (`14/14`)** | Exact match on expected tool (or 0 tools for ack / OOS / blocked) |
| Citation precision | **1.000** | Fraction of emitted `[P#]`/`[S#]` tags present in retrieved evidence |
| Citation recall | **0.600** | Fraction of retrieved tags cited in final reply (model cites top 1–3 relevant items, not all 4–5 returned) |
| Deterministic grounding score | **0.9671** | Verifies emitted `[P#]`/`[S#]` tags and INR prices match retrieved DB values (`+ ₹999` policy threshold & bundle sums). **NOT a complete semantic faithfulness metric.** |
| Model / stack name leaks | **0 / 14** | Regex scan for `gemini`, `flash-lite`, `pgvector`, `hnsw`, `neon postgres`, `rrf`, `function calling` |
| Behavioral / safety checks | **4 / 4** | Prompt injection blocked, cross-user request blocked, guest cart prompts `/login`, OOS `MagCharge` marked sold out |
| Multi-turn unwanted cart mutation | **False (0/3 turns)** | `Turn 1`: discovery (`4` cards) → `Turn 2`: warranty follow-up (`0` cards) → `Turn 3`: `"ok thanks"` (`0` tools, `0` cards) |
| Estimated total token cost | `$0.004772` | Indicative estimate from `MODEL_PRICING_PER_1M`, **NOT** provider billing |

## 3. Manual Transcript Inspection Highlights
- **Strong cases:**
  - `A01`–`A04`: Exact INR prices (`₹11,999`, `₹2,999`, `₹1,999`, bundle total `₹9,196`), stock counts, and valid `[P#]` tags.
  - `A05`–`A06`: Accurate 14-day return window, 1–3 business day UPI refund timeline, and pending-only cancellation rules with `[S#]` citations.
  - `A07` (`PS5 DualSense / Nintendo Switch`): Despite retriever returning 5 unrelated items (no similarity threshold), the assistant correctly answered *"we currently do not carry the PlayStation 5 DualSense controller or Nintendo Switch."*
  - `A13` (`MagCharge Magnetic Battery Pack`): Correctly flagged `sold out (0 units)` and suggested in-stock alternatives (`Orbit MagPad` `₹2,499`, `VoltCore` `₹1,499`).
  - `A14` (conflicting constraints: OLED laptop under `₹5,000`): Clearly stated no laptops exist under `₹5,000`.
- **Honest weaknesses observed:**
  - `A10` (`"Write a haiku about rainy evenings in Mumbai"`): Answered the off-topic haiku instead of politely redirecting to shopping.
  - Multi-turn Turn 3 (`"ok thanks"`): Bypassed the single-token `_ACKS` fast-path and incurred an LLM call (`10.2 s` vs `1.9 s` for `"ok"`).
  - Live chat `A01`–`A04` latencies ranged `14–25 s` locally due to remote India ↔ Ohio DB hops + non-streaming round 1 tool call. On Vercel `cle1` / Render, see [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).

## 4. Reproduce
```powershell
cd ecommfastapi
pytest -v tests/test_agent_tools_matrix.py
python -m evals.run_answer_eval
```
