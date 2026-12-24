# Hybrid RAG Evaluation Report (Baseline + Iteration 2)

## 1. Datasets Preserved (Strict Zero-Leakage Separation)
1. **Legacy `golden_dataset.json` (`n=23`)** — preserved untouched for historical traceability (`README.md` earlier 20-product run: KW `60.0%` → Hybrid `100.0%`; Neon `ai_eval_runs` `5b105c46`: KW `93.33%` → Hybrid `100.0%`).
2. **`golden_dataset_v2.json` (`n=134`)** — `110` product + `14` policy + `4` dual + `6` OOD cases (held-out from OOD threshold calibration).
3. **`ood_validation_dataset.json` (`n=40`, disjoint)** — `20` in-catalog + `20` **near-domain hard out-of-catalog** queries (espresso machine, robot vacuum, 4K OLED monitor, RTX 4090, split mechanical keyboard, DSLR body, dumbbells, etc.). Used **exclusively** to calibrate OOD rejection thresholds.
4. **`retrieval_hard_test.json` (`n=24`, disjoint held-out)** — tricky close distractors, exact model/spec tokens, paraphrases, and heavy typos.

*Cross-file query overlap verified `0` programmatically.*

## 2. Root-Cause Diagnosis: Why Dense Beat Baseline RRF (`k=60, w=0.62/0.38`)
Inspection of all 4 `golden_dataset_v2` regressions (`retrieval_experiments.json`) uncovered the exact mechanism:
- In `rrf_k60_62_38`, dense rank-1 vs rank-2 only differed by `0.62/61 - 0.62/62 = 0.00016`, while **any** candidate entering the sparse leg at `s_rnk = 1` gained `0.38/61 = 0.00623` (**39× larger!**).
- All 4 regressions had `ts_rank = 0.000`, `is_like = 0`, and noisy `pg_trgm` `title_sim` just above `0.16`:
  - **`SY01`** (`"noise cancelling headset for remote work"`): **`NoirCraft Structured Work Tote`** (`d_rnk=10`, `v=0.5766`, `title_sim=0.161`) jumped to **rank #1** over `Aether QuietPro ANC Headphones` (`d_rnk=1`, `v=0.6774`)!
  - **`SE12`** (`"cozy flicker-free bedside reading glow at night"`): `cherrywood-bedside-nightstand` (`v=0.6459`, `title_sim=0.222`) beat `lumos-smart-desk-lamp` (`v=0.7117`).
  - **`TY07`** (`"bascetbal size 7 court"`): `CourtHigh` shoes (`v=0.6421`, `title_sim=0.267`) beat `hooppro-court-basketball` (`v=0.6703`).
  - **`NL04`** (`"looking for a sleek smart home speaker with cyan light ring"`): `sonora-mini-360-speaker` (`title_sim=0.186`) & `prismglow` (`title_sim=0.188`) demoted `soundbar-arc-compact` (`v=0.7081`) to **rank #3**.

## 3. Cross-Encoder Feasibility & 13-Strategy Fusion Ablation (`retrieval_experiments.json`)
- **Neural cross-encoder feasibility:** Local environment is Windows ARM64 Python 3.12 (`numpy 2.5.5` only; no `torch`/`sentence-transformers`/`onnxruntime`/`flashrank`). Render free tier provides `512 MB RAM / 0.1 CPU`, making a local PyTorch cross-encoder infeasible in prod.
- **Offline ablation on frozen candidate pools (same DB top-24 dense + top-24 sparse):**

| Strategy | `v2 (110)` R@1 / MRR / nDCG | `val_id (20)` R@1 / MRR | `hard_test (24)` R@1 / MRR / nDCG |
| :--- | :---: | :---: | :---: |
| `keyword_only` | 0.718 / 0.732 / 0.704 | 0.300 / 0.300 | 0.667 / 0.729 / 0.746 |
| `dense_only` | **0.991 / 0.996 / 0.996** | **1.000 / 1.000** | **1.000 / 1.000 / 1.000** |
| `rrf_k60_62_38` *(baseline)* | 0.955 / 0.976 / 0.982 | 0.800 / 0.892 | 0.917 / 0.951 / 0.964 |
| `rrf_k60_85_15` | 0.955 / 0.976 / 0.982 | 0.850 / 0.917 | 0.958 / 0.972 / 0.979 |
| `rrf_k20_80_20` | 0.964 / 0.980 / 0.985 | 0.850 / 0.917 | 0.958 / 0.979 / 0.985 |
| `rrf_k10_85_15` | 0.964 / 0.980 / 0.985 | 0.900 / 0.950 | **1.000 / 1.000 / 1.000** |
| `score_norm_80_20` | 0.973 / 0.986 / 0.990 | 0.900 / 0.950 | **1.000 / 1.000 / 1.000** |
| `query_adaptive_rrf` | 0.964 / 0.980 / 0.985 | 0.850 / 0.917 | 0.958 / 0.972 / 0.979 |
| `cosine_gated_rrf` | 0.964 / 0.980 / 0.985 | 0.900 / 0.942 | 0.958 / 0.979 / 0.985 |
| **`lightweight_exact_rerank`** *(shipped)* | **0.982 / 0.991 / 0.994** | **1.000 / 1.000** | **1.000 / 1.000 / 1.000** |

**Shipped design:** Retains the **single-CTE Hybrid SQL candidate pool** (dense + sparse) so exact slug/title/spec matches missed by dense stay recallable, then ranks by `cosine_similarity + exact_bonus(0.12 if slug/substring) + 0.04*token_overlap + 0.03(if title_sim >= 0.50)`. Zero extra RAM, `< 0.1 ms` CPU.

## 4. Calibrated Out-of-Catalog (OOD) Rejection Gate
Calibrated **strictly on `ood_validation_dataset.json` (20 ID + 20 hard near-domain OOD)**:
- **Validation ID `top_vec`:** `min = 0.6660`, `p50 = 0.6888`, `max = 0.7342`, `mean = 0.6935` (`strong_lex = 3/20`)
- **Validation OOD `top_vec`:** `min = 0.5476`, `p50 = 0.5951`, **`max = 0.6327`**, `mean = 0.5925` (`strong_lex = 0/20`)
- **Frozen thresholds** (`app/ai/retriever.py`): `OOD_VEC_THRESHOLD_NO_LEX = 0.64`, `OOD_VEC_THRESHOLD_WITH_LEX = 0.56` (`strong_lex` = exact substring `LIKE`, `ts_rank > 0.02`, or `title_sim >= 0.30`).
- **Validation result (20 ID + 20 OOD):** `TPR = 100.0%` (`20/20`), `FNR = 0.0%`, `TNR = 100.0%` (`20/20`), `FPR = 0.0%`, `F1 = 1.000`, `Youden's J = 1.000`.
- **Note:** `build_budget_bundle()` explicitly passes `apply_ood_gate=False` because thematic kit prompts like `"home fitness starter"` are exploratory rather than existence checks (caught in live `V04` eval and covered by unit regression test!).

## 5. Live End-to-End Before vs After (Neon PostgreSQL 18.7, `rag_after_live_verification.json`)

| Dataset | Metric | Baseline (`rrf_k60_62_38`, no OOD gate) | After (Exact-Lex Rerank + OOD Gate) | Delta |
| :--- | :--- | :---: | :---: | :---: |
| **`v2_product_110`** | `R@1` | 95.45% | **97.27%** | **+1.82 pp** |
| | `MRR@5` | 0.976 | **0.982** | **+0.006** |
| | `nDCG@5` | 0.982 | **0.985** | **+0.003** |
| | `R@5` | 100.00% | 99.09% | **-0.91 pp** *(honest trade-off: `1` FN)* |
| **`val_id_20`** *(disjoint)* | `R@1` / `MRR` | 80.00% / 0.892 | **100.00% / 1.000** | **+20.00 pp / +0.108** |
| **`hard_test_24`** *(held-out)* | `R@1` / `MRR` / `nDCG` | 91.67% / 0.951 / 0.964 | **100.00% / 1.000 / 1.000** | **+8.33 pp / +0.049 / +0.036** |
| **`val_ood_20`** *(disjoint OOD)* | `TNR` / `FPR` | 0/20 (0% / 100%) | **20/20 (100% / 0%)** | **+100.0 pp** |
| **`v2_ood_6`** *(held-out OOD)* | `TNR` / `FPR` | 0/6 (0% / 100%) | **6/6 (100% / 0%)** | **+100.0 pp** |

- **Honest false-negative disclosure:** Threshold `0.64` was **NOT** moved after seeing held-out results. `1/154` total in-catalog queries (`0.65%` combined FNR) was rejected: **`SE03`** (`"relieve sore muscles after heavy gym leg day"`, `best_vec = 0.6071`, `strong_lex = False`).
- **Policy RAG (`n=14`, single-CTE refactor):** Baseline `p50 = 1732.44 ms` → After **`1048.82 ms` (`-39.5%`)**, `Hit@5 = 100.0%`.

## 6. Statistical Limitations
- Small catalog (`66` products) means cosine distributions can shift when catalog expands to 1,000+ SKUs; re-calibrate thresholds on a larger validation set before production.
- Single-annotator labels (authored independently from retriever).

## 7. Reproduce
```powershell
cd ecommfastapi
python -u -m evals.run_retrieval_experiments
python -u -m evals.verify_live_after_rag
```
