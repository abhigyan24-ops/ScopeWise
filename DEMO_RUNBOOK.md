# ScopeWise — Round 2 Demo Runbook

Quick operator guide for running the live Code Red '26 Round 2 demo cleanly on the local RTX laptop (zero cloud API calls), plus FastAPI, Netlify proof verification, and offline fallbacks.

---

## 0. Hard Rules Before Going Live
- Keep `GALENT_PREVIEW` and `GALENT_ASSUMPTIONS` **unset** (`LOCAL METHOD A ACCOUNTING` green badge in UI, real Ollama inference + `configs/assumptions.yaml`).
- Explicitly set `OLLAMA_HOST=http://localhost:11434` in the terminal running Python/Streamlit/FastAPI so HTTP clients include the `http://` scheme even if Windows has `0.0.0.0:11434` set globally.
- Always state **"privacy-aware by design"** (regex PII redaction before model calls; no compliance or certification claims).
- Use `ScopeWise`, team `cache hit`, baseline `B0` (digit zero), and optimized `ALL`.

---

## 1. Startup Commands (Three Terminals from `galent-mvp`)

### Terminal 1 — Ollama + Pre-Flight Readiness
**PowerShell:**
```powershell
cd C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
$env:OLLAMA_HOST = "http://localhost:11434"
Remove-Item Env:GALENT_PREVIEW -ErrorAction SilentlyContinue
Remove-Item Env:GALENT_ASSUMPTIONS -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe eval\preflight.py
```

**cmd.exe:**
```cmd
cd /d C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
set OLLAMA_HOST=http://localhost:11434
set GALENT_PREVIEW=
set GALENT_ASSUMPTIONS=
.\.venv\Scripts\python.exe eval\preflight.py
```
Expected last line: `READY FOR GOOGLE MEET` (confirms both `llama3.2:3b-instruct-q4_K_M` and `qwen2.5:7b-instruct-q4_K_M` respond locally).

### Terminal 2 — Streamlit v2 UI (`http://localhost:8501`)
**PowerShell:**
```powershell
cd C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
$env:OLLAMA_HOST = "http://localhost:11434"
.\.venv\Scripts\streamlit.exe run app\streamlit_app.py --server.port 8501 --server.headless true
```

**cmd.exe:**
```cmd
cd /d C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
set OLLAMA_HOST=http://localhost:11434
.\.venv\Scripts\streamlit.exe run app\streamlit_app.py --server.port 8501 --server.headless true
```
Verify green badge **`Local Method A Accounting`** in the top-right header (zero preview banners).

### Terminal 3 — FastAPI REST Service (`http://127.0.0.1:8000/docs`)
Use `--app-dir src` so `uvicorn` resolves `galent.api:app` cleanly without manual `PYTHONPATH` edits:
```powershell
cd C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
$env:OLLAMA_HOST = "http://localhost:11434"
.\.venv\Scripts\uvicorn.exe galent.api:app --app-dir src --host 127.0.0.1 --port 8000
```
Open:
- Swagger UI: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/health` (`{"status":"ok"}`)
- Endpoints: `GET /health`, `POST /chat`, `GET /cost/{session_id}`, `POST /reset/{session_id}`

### Hosted Proof Site
- Netlify live URL (`site/live`): `https://scopewisee.netlify.app/`

---

## 2. Two-Minute Live Demo Click Script

1. **Tab 1 — Live Demo (Compare Mode: `B0` vs `ALL`) `[0:00 – 0:50]`**
   - Toggle **`Compare mode (B0 vs ALL)` ON** in the left sidebar (`role: employee`, `tenant: northwind`).
   - Click **Demo Prompt 1** (`"What's my daily meal limit?"`) -> point out **`Rule engine · 0 model calls`** in `ALL` vs LLM cost in `B0`.
   - Click **Demo Prompt 2** (`"Grade 3, Tier 1."`) -> both answer `Rs.800` grounded in `[meals-001]`.
   - Click **Demo Prompt 3** (`"How much can I claim for food per day as Grade 3 in a Tier 1 city?"`) -> **`Semantic cache hit`** at zero LLM cost in `ALL` while `B0` pays full LLM compute again; point out the **Cumulative Conversation Cost (USD)** chart diverging below.
   - Click **Demo Prompt 4** (`"Same question, but I'm Grade 5."`) -> `ALL` intentionally **misses** cache on the changed grade slot (`Rs.1200`), proving no cross-grade bleed.
   - *(Optional quick check)* Switch sidebar **`Role`** from `employee` to `manager` -> conversation resets automatically and cache keys isolate `(tenant_id, role)`. *(Scoped corpus policies are tested directly in `tests/test_doctor_whatif.py` against `data/policies_scoped/`.)*

2. **Tab 2 — What-If Calculator `[0:50 – 1:15]`**
   - Shows monthly projection driven dynamically by `runs/v2/summary_heldout.json` (or `app/landing/results.json`).
   - Slide **`Employees`** (`1,000` -> `5,000`) and **`Repeat-query fraction (%)`** (`0%` -> `30%`) to show the live Scale Ladder update without hardcoded savings.

3. **Tab 3 — Policy Doctor `[1:15 – 1:35]`**
   - Shows `3 / 3` (`100%`) planted-conflict detection recall alongside `0` real numeric conflicts and `0` gap patterns on `data/policies_v2` (`data/fact_sheet_v2.yaml`), plus held-out hotspot counts.

4. **Tab 4 — Results + FastAPI / Netlify `[1:35 – 2:00]`**
   - Open **Results** tab showing both Round 1 (`10/13 -> 11/13`) and Round 2 (`v2-frozen`: `9/15 (60.0%)` vs `12/15 (80.0%)`, `-36.2%` cost/conv, `-52.2%` cost/correct, `p95` `3.775s -> 2.523s`, paired bootstrap 95% CI).
   - Switch browser tab to `http://127.0.0.1:8000/docs` -> expand `GET /health` -> **Try it out -> Execute** (`200 OK`).
   - Switch browser tab to `https://scopewisee.netlify.app/` -> confirm live Round 1 + Round 2 proof cards + interactive monthly estimator.

---

## 3. Wi-Fi-Off Verification (Zero Cloud Dependency)
1. Turn **Wi-Fi OFF** on the demo laptop after `eval/preflight.py` passes (models stay cached locally in Ollama).
2. Reload `http://localhost:8501` and run Demo Prompts 1–3 (`B0` vs `ALL`), then `curl http://127.0.0.1:8000/health` (or execute `GET /health` in `/docs`).
3. Turn Wi-Fi back ON after confirming local execution (or keep Wi-Fi active only for Google Meet screenshare + `scopewisee.netlify.app`).

---

## 4. Backup / Emergency Fallback Trigger
Switch to backup assets immediately if GPU/Ollama stalls, Streamlit fails to respond within 10 seconds, or screenshare freezes:
1. Open the exported deck PDF (`ScopeWise_CodeRed26_Round2.pdf`) in Slide 3 / Slide 5.
2. Show the clean captured real-mode PNGs under `assets/shots_v2/` (`01_compare_mode.png`, `02_live_demo.png`, `03_fastapi_docs.png`, `04_netlify_proof.png`).
3. Play the pre-recorded backup clip (`assets/round2_backup_demo.mp4` if recorded before the call; keep under 60–90 seconds covering Compare Mode -> Calculator -> Policy Doctor -> `/docs`).
4. Note verbally that all metrics match `runs/v2/*.json` (`configs/assumptions.yaml`, `v2-frozen` / `pytest`: `34/34` passed).
