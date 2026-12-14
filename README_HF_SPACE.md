---
title: ScopeWise
emoji: 💼
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# ScopeWise — 24/7 Cloud Space

Cost-measured multi-turn RAG HR reimbursement assistant (`B0` baseline vs `ALL` optimised).

## Required Space Secrets
Set **one** of the following in **Settings → Variables and secrets**:
- **OpenAI-compatible open-weights (Groq / OpenRouter, default in `configs/models_cloud.yaml`):**
  - `OPENAI_API_KEY`
  - `OPENAI_BASE_URL` (optional; defaults to `https://api.groq.com/openai/v1`)
- **Amazon Bedrock (if switching `configs/models_cloud.yaml` `backend` to `bedrock`):**
  - `AWS_ACCESS_KEY_ID`
  - `AWS_SECRET_ACCESS_KEY`
  - `AWS_DEFAULT_REGION`

Optional safety guard: `GALENT_MAX_HOSTED_CALLS` (default `50`).
