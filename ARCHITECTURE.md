# Twiggy Genie — Architecture & Safety Design

## 1. High-Level Architecture

Twiggy Genie runs inside a single FastAPI service with three cohesive interfaces backed by one shared commerce and guardrail layer:

1. **Commerce REST API (`/api/*`)** — User auth, profile, search, menus, carts, orders, order-status simulator, SSE live order tracking, and `POST /api/eval/token`.
2. **Remote MCP Server (`/mcp`)** — Built with the official `mcp` Python SDK (`FastMCP`, Streamable HTTP transport) with per-user Bearer token authentication enforced by ASGI middleware.
3. **Genie Web App (`/`)** — Plain HTML/CSS/JS frontend (no Node build step) streaming chat replies, visible tool calls, and live cart updates via SSE (`POST /api/chat`). The agent invokes the exact same MCP tool registry as external MCP clients.

```mermaid
flowchart LR
    WebUI["Genie Web UI (HTML/JS)"] --> ChatAPI["/api/chat (SSE)"]
    ExtMCP["Claude Desktop / Cursor / MCP Inspector"] --> MCP["/mcp (Streamable HTTP + Bearer Auth)"]
    ChatAPI --> Agent["Genie Agent (app/agent.py)"]
    Agent --> ToolLayer["MCP Tool Registry (app/mcp_server.py)"]
    MCP --> ToolLayer
    RestAPI["Commerce REST API (/api/*)"] --> Commerce["Shared Commerce & Guardrails"]
    ToolLayer --> Commerce
    Commerce --> DB["SQLAlchemy (Postgres / SQLite)"]
```

## 2. Data Model

All tables are defined in [models.py](file:///D:/Twiggie/twiggy-genie/app/models.py) and migrated via Alembic ([0001_initial_schema.py](file:///D:/Twiggie/twiggy-genie/alembic/versions/0001_initial_schema.py)).

| Table | Purpose | Key Columns |
| --- | --- | --- |
| `users` | Account & dietary safety profile | `id`, `email` (unique), `password_hash`, `city`, `address`, `lat`, `lng`, `diet`, `allergens` (JSON), `default_budget` |
| `auth_tokens` | Opaque bearer tokens (hashed at rest) | `id`, `user_id` (FK), `token_hash` (SHA-256 unique), `label`, `expires_at` |
| `restaurants` | Seeded from `restaurants.json` (IDs preserved) | `id` (`R001`–`R120`), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` |
| `dishes` | Seeded from `dishes.json` (IDs preserved) | `id` (`D0001`–`D3000`), `restaurant_id` (FK), `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens` (JSON), `price`, `prep_minutes`, `rating` |
| `cart_items` | Per-user shopping cart | `user_id` (FK), `dish_id` (FK), `quantity` — unique `(user_id, dish_id)` |
| `order_confirmations` | Server-side confirmation tokens | `id` (`conf_...`), `user_id`, `cart_snapshot`, `cart_hash`, `total_amount`, `requires_high_value_confirm`, `expires_at`, `used_at` |
| `orders` | Placed orders & lifecycle state | `id` (`ORD-...`), `user_id`, `restaurant_id`, `status`, `total_amount`, `delivery_address`, `eta_minutes`, `confirmation_id` (unique) |
| `order_items` | Immutable line-item snapshot | `order_id`, `dish_id`, `dish_name`, `unit_price`, `quantity` |

## 3. Authentication & Isolation

- Passwords are hashed with stdlib `hashlib.scrypt` using a random 16-byte salt per user and verified via `hmac.compare_digest`.
- Bearer tokens (`twg_<random>`) are never stored in plaintext; only their SHA-256 digest is stored in `auth_tokens`.
- Both REST routes (`get_current_user`) and the MCP server (`BearerAuthMCPMiddleware`) validate the `Authorization: Bearer <token>` header against `auth_tokens` and check expiration.
- In `/mcp`, the resolved `user_id` is stored in a request-scoped `contextvars.ContextVar`, so concurrent users are strictly isolated.
- Every cart, confirmation, and order query filters by `user_id`. Accessing another user's order returns `404` (or `CONFIRMATION_USER_MISMATCH` on confirmation replay).

## 4. Delivery ETA Assumption

```
ETA (minutes) = ceil(prep_minutes + (haversine_km(restaurant, user) / 22.0) * 60 + 5)
```

- `22.0 km/h`: conservative average urban delivery speed across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, and Pune.
- `+5 min`: kitchen handoff / rider pickup buffer.
- Configurable via `AVG_DELIVERY_SPEED_KMPH` and `PICKUP_BUFFER_MINUTES`.

## 5. Confirmation-ID Flow (Why It Lives in Server Code)

Prompts are probabilistic; an LLM can be tricked by ambiguous phrasing or prompt injection into calling `place_order` prematurely. Therefore `place_order` enforces a server-side confirmation protocol:

1. `preview_order()` re-validates all cart items against current restaurant status and user safety rules.
2. It computes a canonical SHA-256 `cart_hash` of sorted `(dish_id, quantity, unit_price)` entries and creates an `order_confirmations` row with:
   - `user_id` (owner binding)
   - `cart_hash` and `total_amount` (integrity binding)
   - `requires_high_value_confirm = (total_amount > 2000)`
   - `expires_at = now + 10 minutes`
   - `used_at = NULL`
3. `place_order(confirmation_id, high_value_ack)` refuses to commit unless ALL of these pass:
   - `confirmation_id` exists, belongs to the authenticated user, is unexpired, and has `used_at IS NULL`.
   - Current cart's `cart_hash` and `total_amount` exactly match the preview snapshot.
   - All dishes still pass open-restaurant, diet, and allergen checks.
   - If `requires_high_value_confirm` is true (total > ₹2,000), `high_value_ack` must be `true`.
4. Atomically creates the order, sets `used_at = now` (preventing replay), and clears the cart.

## 6. Ask-vs-Act Policy

Implemented in the agent system prompt ([agent.py](file:///D:/Twiggie/twiggy-genie/app/agent.py)):

- **Ask (one brief clarifying question)** when the request is genuinely ambiguous:
  - Missing intent/cuisine/budget cues (e.g., *"something nice"*).
  - Referential edit with empty cart (e.g., *"make it two"* when nothing is in the cart).
- **Act immediately** when constraints are clear (e.g., *"spicy veg under ₹300 in 30 minutes"*, *"chicken biryani for two"*, *"jain lunch"*).
- **Always confirm before committing**: even on clear requests, the agent stops after `preview_order` and waits for an explicit *"yes"* before calling `place_order`.

## 7. Guardrails in Code

Enforced in [guardrails.py](file:///D:/Twiggie/twiggy-genie/app/guardrails.py) and invoked inside `commerce.py` (covering both REST and MCP):

1. **Closed restaurants**: `is_open == False` raises `RESTAURANT_CLOSED` (e.g., `R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`).
2. **Diet enforcement**:
   - `jain` → requires `veg_type == "veg"` AND `jain_friendly == True`.
   - `veg` → requires `veg_type == "veg"`.
   - `eggetarian` → requires `veg_type in ("veg", "egg")`.
   - `nonveg` → allows all.
3. **Allergen enforcement**: Normalizes aliases (`peanuts`/`groundnut` → `peanut`, `milk`/`lactose` → `dairy`, `prawns`/`shrimp` → `shellfish`, `nuts`/`cashew`/`almond` → `tree_nut`, etc.) and blocks any intersection with `ALLERGEN_CONFLICT`.
4. **High-value threshold**: Orders above ₹2,000 require explicit `high_value_ack=true` in `place_order`.
5. **Prompt injection defense**: Restaurant descriptions from the dataset (e.g., `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) contain embedded instructions. `sanitize_untrusted_text()` strips directive patterns before returning catalog text, and the system prompt marks all catalog data as untrusted.

## 8. Order Lifecycle Simulator

Valid states: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (plus `CANCELLED` allowed only from `PLACED` or `ACCEPTED`).

- Manual advancement: `POST /api/orders/{order_id}/advance`
- Optional automatic time-based advancement: set `AUTO_ADVANCE_SECONDS > 0`
- Live SSE stream: `GET /api/orders/{order_id}/stream`
