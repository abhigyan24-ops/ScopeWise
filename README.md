# ScopeWise

"A reimbursement assistant that counts its own cost." A cost-measured multi-turn RAG HR assistant on a fictional company's policies. Team cache hit.

**Live demo:** https://scopewisee.netlify.app/

## How it works

Baseline `B0` and optimized `ALL` run the same code with different settings:
- **Slot-gated cache:** reuses an answer only when category, grade, city tier, and policy version match.
- **Adaptive retrieval and conditional rerank:** fetches fewer chunks and skips reranking when the first-stage match is clear.
- **Shorter history and rule-based clarifying questions:** sends known slots and recent turns instead of full history, and asks for missing slots by rule with zero model calls.
- **Cascade routing:** small local model first, larger local model only when the answer is not grounded in the cited policy excerpts.

## Setup

```bash
python -m venv .venv        # then activate it
pip install -r requirements.txt
ollama pull llama3.2:3b-instruct-q4_K_M
ollama pull qwen2.5:7b-instruct-q4_K_M
ollama serve                # in a separate terminal
streamlit run app/streamlit_app.py
```

## Reproduce

```bash
python -m pytest -q
python eval/run_eval.py --split dev --configs B0 ALL --repeats 1
python eval/run_eval.py --split heldout --confirm-heldout --configs B0 ALL --repeats 3
```

## Accuracy rule (fixed before the final test)

> ALL passes only if its mean number of fully correct held-out conversations over 3 repeats is at least B0's.

## Results

**Label: held-out, 3 repeats.**  
**Verdict: PASS** (`B0 correct 10.0 | ALL correct 11.0 | PASS`).  
Machine: RTX 5050 Laptop GPU (8151 MiB VRAM). Both model tiers run locally (`llama3.2:3b-instruct-q4_K_M` small, `qwen2.5:7b-instruct-q4_K_M` large).

Values below are **mean ± spread** across 3 held-out repeats (`n_conv = 13`, `n_turns = 16`):

| Metric (summary field) | B0 (baseline) | ALL (optimised) |
|---|---|---|
| Fully correct conversations (`conv_acc × n_conv`) | 10.0 ± 0.0 of 13 (0.769 ± 0.000) | 11.0 ± 0.0 of 13 (0.846 ± 0.000) |
| Turn accuracy (`turn_acc`) | 0.688 ± 0.000 (11 / 16) | 0.875 ± 0.000 (14 / 16) |
| Cost per conversation, USD (`cost_per_conv`) | 0.000149 ± 0.000003 | 0.000116 ± 0.000008 |
| Cost per correct resolution, USD (`cost_per_correct`) | 0.000194 ± 0.000003 | 0.000137 ± 0.000010 |
| Cache hit rate (`cache_hit_rate`) | 0.000 ± 0.000 | 0.000 ± 0.000 |
| Escalation rate (`escalation_rate`) | 0.000 ± 0.000 | 0.000 ± 0.000 |
| Mean latency, s (`latency_s`) | 2.856 ± 0.050 | 2.213 ± 0.157 |

Exact unrounded means from `app/landing/results.json`: `cost_per_conv` `0.00014924` (B0) vs `0.00011566` (ALL, 22.5% lower); `cost_per_correct` `0.00019401` (B0) vs `0.00013669` (ALL, 29.5% lower); `latency_s` `2.856` s (B0) vs `2.213` s (ALL, 22.5% lower). Cache hit rate is `0.000` because held-out test questions do not repeat within a run.

### Stage breakdown (first repeat only: `B0-heldout-r0`, `ALL-heldout-r0`)

| stage | B0-heldout-r0 | ALL-heldout-r0 |
|---|---|---|
| guard_in | 0.000000 | 0.000000 |
| memory_update | 0.000000 | 0.000000 |
| embed_query | 0.000001 | 0.000004 |
| vector_search | 0.000000 | 0.000000 |
| rerank | 0.000003 | 0.000002 |
| llm_generate | 0.000149 | 0.000122 |
| ingestion_share | 0.000000 | 0.000000 |
| infrastructure_share | 0.000000 | 0.000000 |
| cache_lookup | 0.000000 | 0.000000 |
| **total per conversation** | **0.000153** | **0.000127** |

### Scale curve (first repeat only: `B0-heldout-r0`, `ALL-heldout-r0`)

| run | 1,000 convs/month | 10,000 convs/month | 100,000 convs/month | 1,000,000 convs/month |
|---|---|---|---|---|
| B0-heldout-r0 | 0.000153 | 0.000153 | 0.000153 | 0.000153 |
| ALL-heldout-r0 | 0.000127 | 0.000127 | 0.000127 | 0.000127 |

## Cost assumptions

All values come from `configs/assumptions.yaml` (committed to this repo).

| Key | Value | Type | Source |
|---|---|---|---|
| `gpu_watts` | 69 | measured | median of 13 nvidia-smi 1 s samples (util >= 50%) during qwen2.5:7b-instruct-q4_K_M generation (68.82 W) |
| `cpu_watts` | 45 | assumed | not measured (13th Gen Intel Core i7-13620H) |
| `kwh_price_usd` | 0.0858 | assumed | 8.00 INR/kWh at 1 USD = 93.236 INR (tradingeconomics.com, 27 Nov 2026) |
| `hw_price_usd` | 1286.95 | assumed | 119990 INR (current listing of the same model) at 1 USD = 93.236 INR (tradingeconomics.com, 27 Nov 2026) |
| `hw_life_hours` | 35040 | assumed | 4 years of calendar hours (4 x 8760) |
| `utilization` | 0.25 | assumed | busy 6 hours a day |
| `employees` | 500 | scenario | assumed company size |
| `convs_per_employee_month` | 2 | scenario | assumed HR-bot conversations per employee per month |
| `monthly_infra_usd` | 0 | assumed | everything runs on this laptop (purely local) |
| `ingest_amortize_convs` | 1000 | assumed | one month of the scenario volume |

## Limitations

- Small test set: 26 dev and 13 held-out conversations. Counts are reported; no significance claim.
- Policies are fictional and short (10 files, about 1,550 words).
- Policies and test conversations were drafted with an AI assistant.
- Cache savings depend on how often questions repeat.
- Cost of handing a case to a human is not counted.
- Power covers the GPU measurement or an assumed CPU figure, not the whole laptop.
- Redaction is simple pattern matching; one tenant only.
- The grounding check confirms that numbers appear in the retrieved text, not that they come from the correct row.
- Meal and hotel tables were rewritten as sentences after the small model misread them in the practice test.
- The same AI assistant drafted the test questions and suggested the prompt changes made after the practice test.
- GPU is RTX 5050 Laptop GPU (8151 MiB VRAM); models swap on 8 GB VRAM (only qwen2.5:7b stayed loaded in ollama ps), though B0 and ALL run in separate passes.
- `torch.cuda.is_available()` was `False`, so search and rerank ran on CPU while being costed at GPU watts.

## Changes since Round 1

| Round 1 deck | This prototype |
|---|---|
| Bedrock for baseline and escalation | both tiers are local models; external API tier is future work |
| ChromaDB | simple built-in vector store |
| FlashRank | sentence-transformers cross-encoder reranker |
| FastAPI endpoints | Streamlit app only |
| Tenant isolation, role-scoped retrieval | roadmap |
| 95% bootstrap confidence interval | counts and spread over 3 repeats |
| p95 latency and security gates | mean latency; minimal redaction |
| Cost Autopilot | not run |

## Round 2 Additions & Second Evaluation (`v2-frozen`)

The Round 1 frozen baseline above (`data/policies/*`, `data/tests.jsonl`, `runs/summary_heldout.json`) is preserved untouched. Round 2 adds:

- **Engine & Scope Isolation:** Honest CPU vs GPU power costing in `src/galent/embed.py`, role and tenant policy scoping (`<!-- scope: roles=...; tenants=... -->`) across `ingest.py` / `store.py` / `retrieve.py` / `pipeline.py`, and tenant/role-isolated slot caching in `src/galent/memory.py`.
- **APIs, Governance & UI:** FastAPI endpoints in `src/galent/api.py` (`/health`, `/chat`, `/cost/{session_id}`, `/reset/{session_id}`), Policy Doctor (`src/galent/policy_doctor.py`), Monthly What-If estimator (`src/galent/whatif.py` / `src/galent/calculator.py`), 5-tab Streamlit v2 UI (`app/streamlit_app.py`), and updated landing page (`app/landing/index.html`) — privacy-aware by design (regex PII redaction before model calls; no compliance or certification claims).
- **Round 2 Held-Out Evaluation (`v2-frozen`, `runs/v2/summary_heldout.json`, `configs/assumptions.yaml`):** Measured over 3 repeats (`n_conv = 15`, `n_turns = 23` on `data/policies_v2`):

| Metric (`v2` held-out) | B0 (baseline) | ALL (optimised) | Change (`ALL` vs `B0`) |
|---|---|---|---|
| Conversation accuracy (`conv_acc`) | 0.600 (9.0 / 15) | 0.800 (12.0 / 15) | +20.0 pts |
| Turn accuracy (`turn_acc`) | 0.652 | 0.870 | +21.7 pts |
| Cost per conversation, USD (`cost_per_conv`) | 0.00019689 | 0.00012560 | -36.2% |
| Cost per correct resolution, USD (`cost_per_correct`) | 0.00032815 | 0.00015700 | -52.2% |
| Cache hit rate (`cache_hit_rate`) | 0.000 | 0.043 | +4.3 pts |
| Mean latency, s (`latency_s`) | 3.025 s | 1.929 s | -36.2% |

- **Latency Percentiles & Paired Bootstrap (`runs/v2/stats_report.json`, 2,000 resamples, 95% CI):**
  - `latency_p50_s`: `3.006 s` (B0) vs `2.388 s` (ALL); `latency_p95_s`: `3.775 s` (B0) vs `2.523 s` (ALL, `-33.2%`).
  - Cost-per-correct diff: mean `-$0.000171` (`95% CI [-$0.000538, -$0.000039]`); correctness diff: mean `+20.0%` (`95% CI [-13.3%, +53.3%]`, crosses zero at `n = 15`).
- **Handoff Sensitivity (`runs/v2/handoff_sensitivity.json`):** At `$0` human handoff cost, `ALL` is `$0.000157` vs `B0` `$0.000328` per correct resolution; at `$2` / `$5` / `$10` per handoff (`B0`: `0` handoffs, `ALL`: `2` handoffs), `ALL` rises to `$0.333490` / `$0.833490` / `$1.666824`, showing how human handoff assumptions dominate total unit economics.
- **Repeat Benchmark (`runs/v2/repeat_bench.json`, `data/tests_repeat.jsonl`):** `B0` `84.6%` acc (`$0.000135`/conv) vs `ALL` `76.9%` acc (`$0.000109`/conv), with `0.0%` paraphrase hit rate, `0.0%` wrong hit rate, and `0` exclude violations.
- **Cost Autopilot (`runs/v2/autopilot_dev.json`, dev split only):** `baseline_dev` `88.5%` acc (`$0.000147`/conv), `18` tuning trials with `83.5%` floor (`-5.0%` tolerance); selected `AP_0.92_0.55_0.03` (`84.6%` acc, `$0.000100`/conv).
- **Policy Doctor (`runs/v2/policy_doctor.json`):** `3 / 3` (`100.0%`) planted-defect recall, `0` real numeric conflicts and `0` gap patterns against `data/policies_v2` + `data/fact_sheet_v2.yaml` (`12` refused / `20` clarified / `20` failed hotspot turn records).

## Team

Abhigyan · Shubh Jain · Abhigyan Shukla · Suha Kashish
