# Twiggy Genie

AI-powered food ordering system for **Twiggy** across 6 Indian cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune). Includes:

- **Twiggy Commerce API** (`FastAPI`, `SQLAlchemy 2.0`, `Alembic`, Postgres-ready with SQLite local support)
- **Twiggy Remote MCP Server** (`/mcp`, Streamable HTTP via the official `mcp` Python SDK, per-user Bearer token auth)
- **Genie Web App** (`/`, plain HTML/CSS/JS streaming chat with visible tool calls and live cart panel — no Node build step)
- **Deterministic Guardrails** enforced in server/tool code (diet, allergens, closed restaurants, >₹2,000 confirmation, server-side `confirmation_id`, prompt-injection sanitization)
- **Eval Harness** (`evals/run_evals.py`)

See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model, auth design, confirmation-id flow, ask-vs-act policy, ETA assumptions, and guardrail design.

## 1. Environment Setup (venv mandatory)

From `twiggy-genie/`:

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
```

> Every command below assumes `.venv` is activated (`source .venv/bin/activate` or `.\.venv\Scripts\Activate.ps1`).

## 2. Configuration

Copy `.env.example` to `.env` and fill in your LLM API key (supports OpenAI, Gemini OpenAI-compat, Groq, or OpenRouter via `LLM_BASE_URL` + `LLM_MODEL`):

```bash
source .venv/bin/activate
cp .env.example .env
```

> **Local database note:** Defaults to SQLite (`sqlite:///./twiggy.db`) for zero-friction local dev. The exact same SQLAlchemy models and Alembic migrations run on Postgres by setting `DATABASE_URL=postgresql+psycopg://...`.

## 3. Run Migrations, Seed Dataset & Start Server

```bash
source .venv/bin/activate
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```

- Web App: `http://localhost:8000/`
- API Docs (Swagger): `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`
- Remote MCP endpoint (Streamable HTTP): `http://localhost:8000/mcp/`

## 4. Get a Test Token (`POST /api/eval/token`)

```bash
source .venv/bin/activate
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

Response:
```json
{
  "token": "twg_...",
  "user": { "id": 1, "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "default_budget": 500 }
}
```

## 5. Connect an MCP Client

Use the token from `/api/eval/token` (or from `/api/auth/login`) as the Bearer token for `http://localhost:8000/mcp/`:

### MCP Inspector
```bash
source .venv/bin/activate
npx @modelcontextprotocol/inspector
```
- Transport: **Streamable HTTP**
- URL: `http://localhost:8000/mcp/`
- Header: `Authorization: Bearer twg_YOUR_TOKEN`

### Claude Desktop / Cursor (`mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp/",
      "headers": {
        "Authorization": "Bearer twg_YOUR_TOKEN"
      }
    }
  }
}
```

### Available MCP Tools (12)
`get_profile`, `search_restaurants`, `get_menu`, `get_cart`, `add_to_cart`, `update_cart_item`, `remove_from_cart`, `clear_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## 6. Run Tests (pytest)

```bash
source .venv/bin/activate
pytest -v
```

**Verified run result:**
- `19 passed, 1 warning in 1.90s`
- Covers: auth & cross-user isolation, dataset ID preservation (`R001`, `D0001`), order lifecycle & cancellation rules, allergen traps (`peanut`, `shellfish`), diet traps (`veg`, `jain`), closed restaurants, >₹2,000 confirmation trap, prompt-injection sanitization (`R007`, `R023`, `R041`), server-side `confirmation_id` enforcement (missing/fake/replayed/modified-cart/wrong-user/expired), and `/mcp` auth & tool layer.

**Streamable HTTP `/mcp` smoke test (verified):**
- `POST /mcp/` `initialize` → `200 OK`
- `POST /mcp/` `tools/list` → `200 OK` (`12` tools)
- `POST /mcp/` `tools/call get_menu(R001)` → `200 OK`

## 7. Run Evals (`evals/run_evals.py`)

```bash
source .venv/bin/activate
python evals/run_evals.py --limit 30
```

**Status of LLM eval run:** Not yet completed because the configured `OPENAI_API_KEY` returned `HTTP 429: credit_balance_exhausted`. No numbers are invented here. Once a funded API key (OpenAI, Gemini, Groq, or OpenRouter) is configured in `.env`, running the command above will execute 30 intents end-to-end and write metrics (task success, constraint violations, avg tool calls, latency, tokens, and estimated USD cost) to `evals/last_results.json`.

## 8. Issues Caught & Fixed (Walkthrough Log)

1. **`421 Misdirected Request (Invalid Host header)` on `/mcp/`:**
   - **Cause:** `mcp` 1.30 enables DNS-rebinding host validation (`localhost`/`127.0.0.1` only) by default, rejecting `testserver` and cloud deployment hosts.
   - **Fix:** Configured `TransportSecuritySettings(enable_dns_rebinding_protection=False)` on `FastMCP` in `app/mcp_server.py` (safe because `/mcp` uses strict per-user Bearer token auth, no cookies).
2. **`alembic upgrade head` failed with `KeyError: 'qualname'`:**
   - **Cause:** `[logger_sqlalchemy]` and `[logger_alembic]` sections in `alembic.ini` lacked `qualname`.
   - **Fix:** Added explicit `qualname` entries to both logger sections.
3. **`StreamableHTTPSessionManager .run() can only be called once per instance` during pytest:**
   - **Cause:** Function-scoped `TestClient(app)` restarted FastAPI lifespan per test.
   - **Fix:** Switched the `client` fixture in `tests/conftest.py` to `scope="session"`.

## 9. Deployment

Includes [Dockerfile](Dockerfile) and [render.yaml](render.yaml). Set `DATABASE_URL` (Postgres), `OPENAI_API_KEY`, and optionally `LLM_BASE_URL` / `LLM_MODEL` in your platform dashboard.
