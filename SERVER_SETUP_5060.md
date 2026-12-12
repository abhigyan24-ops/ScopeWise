# ScopeWise — Hosting the RTX 5060 Laptop as a Live Server

Use this guide to run **ScopeWise** on the **RTX 5060 laptop** (Ollama + Streamlit + FastAPI) behind a **single free ngrok static domain**, connected straight to **`https://scopewisee.netlify.app/`**.

---

## Architecture Overview

```text
Internet / Judges
  ├── https://scopewisee.netlify.app/        (Static Netlify proof site + Live Query widget)
  │        └── CORS fetch + ngrok-skip-browser-warning ──┐
  ▼                                                      ▼
https://<your-static-domain>.ngrok-free.app  (1 free ngrok HTTPS tunnel -> localhost:8080)
  └── server/gateway.py (FastAPI + ASGI/WS proxy on 127.0.0.1:8080)
        ├── /api/*  ──> FastAPI (galent.api:app: /health, /chat, /cost/{id}, /reset/{id}, /docs)
        └── /*      ──> Streamlit v2 (127.0.0.1:8501, full WebSocket console)
                            └── Ollama (127.0.0.1:11434 ONLY — never exposed publicly)
```

- **Why a unified gateway (`:8080`)?** Free `ngrok` allows **1 static domain**. Mounting `/api/*` + proxying `/` and `/_stcore/stream` WebSockets on `:8080` serves BOTH Streamlit and FastAPI over one HTTPS URL.
- **CORS & Interstitial Bypass:** `src/galent/api.py` enables CORS and allows the `ngrok-skip-browser-warning` header sent by [app/landing/index.html](app/landing/index.html), so live browser queries from Netlify work directly without hitting ngrok's warning page. *(Direct human visitors opening the ngrok Streamlit URL click "Visit Site" once per browser session.)*

---

## One-Time Setup on the RTX 5060 Laptop

### 1. Pull latest code & verify environment (`cmd.exe` or PowerShell)
```cmd
cd /d C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
git pull origin main
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest -q
```
*(If your clone path differs on the 5060 laptop, run from your `galent-mvp` folder.)*

### 2. Claim 1 Free Static Domain in ngrok (takes ~2 minutes)
1. Install ngrok (if missing): `winget install Ngrok.Ngrok`
2. Sign in at `https://dashboard.ngrok.com/` -> **Your Authtoken** -> run once:
   ```cmd
   ngrok config add-authtoken YOUR_NGROK_TOKEN_HERE
   ```
3. In the ngrok dashboard -> **Domains** -> **Create Domain** (free tier includes 1 permanent static domain such as `<your-name>.ngrok-free.app` or `.ngrok-free.dev`).

### 3. Keep Laptop Awake While Acting as Server (Windows AC Power)
Run in an Administrator terminal (or change in Settings -> Power & Battery) so closing/idling does not suspend the GPU:
```cmd
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
```

---

## Starting the Hosted 5060 Server (1 Command)

- **Fastest zero-signup mode (Cloudflare Quick Tunnel, auto-selected when ngrok isn't configured):**
  ```cmd
  cd /d C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
  scripts\start_server.bat -Provider cloudflared
  ```
  Needs **zero login** and **zero visitor warning screen**.

- **Permanent static domain mode (ngrok free static domain):**
  Replace `YOUR_STATIC_DOMAIN` with your domain from step 2:

  **PowerShell:**
  ```powershell
  cd C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
  .\scripts\start_server.ps1 -Domain YOUR_STATIC_DOMAIN
  ```

  **cmd.exe:**
  ```cmd
  cd /d C:\Users\abhig\OneDrive\Desktop\ScopeWise\galent-mvp
  scripts\start_server.bat -Domain YOUR_STATIC_DOMAIN
  ```

What the launcher prints automatically:
- **Public Streamlit Console:** `https://YOUR_STATIC_DOMAIN/`
- **Public FastAPI Swagger Docs:** `https://YOUR_STATIC_DOMAIN/api/docs`
- **Connected Netlify URL:** `https://scopewisee.netlify.app/?server=https://YOUR_STATIC_DOMAIN#live-server`

*(Optional convenience: once you have your static domain, set `const DEFAULT_LIVE_SERVER = "https://YOUR_STATIC_DOMAIN";` inside `app/landing/index.html` and push `main:site/live` so `https://scopewisee.netlify.app/` auto-connects with zero URL parameter!)*

---

## Pre-Test on Local Laptop (`-LocalOnly` without ngrok)
```powershell
.\scripts\start_server.ps1 -LocalOnly
```
Then open:
- `http://127.0.0.1:8080/` (Streamlit via unified gateway)
- `http://127.0.0.1:8080/api/docs` (FastAPI via unified gateway)

---

## Security & Safety Notes
- Ollama (`11434`) stays bound locally; **do NOT tunnel port `11434`**.
- `src/galent/api.py` enforces message length limits (`<= 2000` chars), thread-safe session locks, config whitelist checks, and a per-IP sliding-window rate limit (`60 req/min` default, configurable via `GALENT_RATE_LIMIT_PER_MIN`).
- If the 5060 laptop goes offline or sleeps, `https://scopewisee.netlify.app/` degrades gracefully back to static Round 1 + Round 2 benchmark proof & calculator mode.
