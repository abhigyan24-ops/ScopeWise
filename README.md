# ScopeWise

"A reimbursement assistant that counts its own cost." A cost-measured multi-turn RAG HR assistant on a fictional company's policies. Team cache hit.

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

Results are from the **dev split** (tuning set — not a final test). The final held-out test has not been run yet.

| Metric | B0 (baseline) | ALL (optimised) |
|---|---|---|
| Cost per conversation (USD) | \$0.000587 | \$0.000406 |
| Cost saving vs B0 | — | ~31% |

> **Label:** dev smoke run, 1 repeat each. Full eval (3 repeats, held-out) pending.  
> Models run locally on the engine laptop. No external API calls.

## Cost assumptions

All values come from `configs/assumptions.yaml` (committed to this repo).

| Key | Value | Type | Source |
|---|---|---|---|
| `gpu_watts` | 69 W | measured | median of 13 nvidia-smi 1 s samples (util ≥ 50%) during qwen2.5:7b generation |
| `cpu_watts` | 45 W | assumed | 13th Gen Intel Core i7-13620H, not measured |
| `kwh_price_usd` | \$0.0858 / kWh | assumed | 8.00 INR/kWh at 1 USD = 93.236 INR (tradingeconomics.com, 27 Nov 2026) |
| `hw_price_usd` | \$1 286.95 | assumed | 119 990 INR at same rate (current listing of same model) |
| `hw_life_hours` | 35 040 h | assumed | 4 years of calendar hours |
| `utilization` | 0.25 | assumed | busy 6 hours a day |
| `employees` | 500 | scenario | assumed company size |
| `convs_per_employee_month` | 2 | scenario | assumed HR-bot conversations per employee per month |
| `monthly_infra_usd` | \$0 | assumed | everything runs on the laptop (purely local) |
| `ingest_amortize_convs` | 1 000 | assumed | one month of the scenario volume |

## Limitations

- Small test set: 26 dev and 13 held-out conversations. Counts are reported; no significance claim.
- Policies are fictional and short (10 files, about 1,400 words).
- Policies and test conversations were drafted with an AI assistant.
- Cache savings depend on how often questions repeat.
- Cost of handing a case to a human is not counted.
- Power covers the GPU measurement or an assumed CPU figure, not the whole laptop.
- Redaction is simple pattern matching; one tenant only.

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

## Team

Abhigyan · Shubh Jain · Abhigyan Shukla · Suha Kashish
