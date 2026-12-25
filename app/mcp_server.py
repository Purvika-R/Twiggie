"""Twiggy Genie remote MCP server using the official `mcp` Python SDK (Streamable HTTP at /mcp).

Per-user authentication:
- Every HTTP request to /mcp must send `Authorization: Bearer <token>`.
- The ASGI middleware resolves the token to a User and stores `user_id` in a ContextVar
  scoped to that request.
- Every tool checks the ContextVar and enforces deterministic server-side guardrails.
"""

from __future__ import annotations

import contextvars
import json
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth import extract_bearer, get_user_by_bearer_token
from app.commerce import (
    add_to_cart as commerce_add_to_cart,
    cancel_order as commerce_cancel_order,
    clear_cart as commerce_clear_cart,
    get_cart as commerce_get_cart,
    get_menu as commerce_get_menu,
    get_preference_summary,
    place_order as commerce_place_order,
    preview_order as commerce_preview_order,
    remove_from_cart as commerce_remove_from_cart,
    search_restaurants_and_dishes,
    track_order as commerce_track_order,
    update_cart_item as commerce_update_cart_item,
)
from app.db import SessionLocal
from app.guardrails import GuardrailViolation
from app.models import User

current_user_id: contextvars.ContextVar[int | None] = contextvars.ContextVar("mcp_current_user_id", default=None)

mcp = FastMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _get_user(db) -> User:
    uid = current_user_id.get()
    if uid is None:
        raise GuardrailViolation("UNAUTHORIZED", "Missing authenticated user context. Provide a valid Bearer token.")
    user = db.get(User, uid)
    if user is None:
        raise GuardrailViolation("UNAUTHORIZED", "Authenticated user not found.")
    return user


def _err(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, GuardrailViolation):
        return {"ok": False, "error_code": exc.code, "error": exc.message}
    return {"ok": False, "error_code": "ERROR", "error": str(exc)}


@mcp.tool()
def get_profile() -> dict[str, Any]:
    """Get the authenticated user's profile (city, address, diet, allergens, budget, and past-order preferences)."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            prefs = get_preference_summary(db, user)
            return {
                "ok": True,
                "name": user.name,
                "city": user.city,
                "address": user.address,
                "diet": user.diet,
                "allergens": list(user.allergens or []),
                "default_budget": user.default_budget,
                "preferences": prefs,
            }
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def search_restaurants(
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool | None = None,
    jain_only: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta_minutes: int | None = None,
    include_closed: bool = False,
    limit: int = 15,
) -> dict[str, Any]:
    """Search restaurants and dishes matching filters, automatically respecting user diet and allergen safety."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            result = search_restaurants_and_dishes(
                db,
                user,
                query=query,
                city=city,
                cuisine=cuisine,
                veg_only=veg_only,
                jain_only=jain_only,
                max_price=max_price,
                min_rating=min_rating,
                min_spice=min_spice,
                max_spice=max_spice,
                max_eta_minutes=max_eta_minutes,
                include_closed=include_closed,
                respect_user_safety=True,
                limit=limit,
            )
            return {"ok": True, **result}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def get_menu(restaurant_id: str, include_unsafe: bool = True) -> dict[str, Any]:
    """Get the menu for a restaurant by ID (for example R001). Dishes include safety flags for the user."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            result = commerce_get_menu(db, user, restaurant_id, include_unsafe=include_unsafe)
            return {"ok": True, **result}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def get_cart() -> dict[str, Any]:
    """Get the authenticated user's current shopping cart."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            return {"ok": True, **commerce_get_cart(db, user)}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> dict[str, Any]:
    """Add a dish (for example D0001) to the user's cart. Enforces open restaurant, diet, and allergen guardrails."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            cart = commerce_add_to_cart(db, user, dish_id, quantity)
            return {"ok": True, **cart}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def update_cart_item(dish_id: str, quantity: int) -> dict[str, Any]:
    """Set the quantity of a dish already in the cart. Pass quantity=0 to remove it."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            cart = commerce_update_cart_item(db, user, dish_id, quantity)
            return {"ok": True, **cart}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def remove_from_cart(dish_id: str) -> dict[str, Any]:
    """Remove a dish from the user's cart."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            cart = commerce_remove_from_cart(db, user, dish_id)
            return {"ok": True, **cart}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def clear_cart() -> dict[str, Any]:
    """Remove all items from the user's cart."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            cart = commerce_clear_cart(db, user)
            return {"ok": True, **cart}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def preview_order(specifications: str | None = None) -> dict[str, Any]:
    """Validate the cart and generate a server-side confirmation_id (valid 10 min) required by place_order.

    Before returning a confirmation_id, specifications must be provided (pass 'none' to skip).
    Specifications are per-order preparation notes only (max 200 chars), never stored on the user profile.
    """
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            preview = commerce_preview_order(db, user, specifications=specifications)
            return {"ok": True, **preview}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def place_order(confirmation_id: str, high_value_ack: bool = False, specifications: str | None = None) -> dict[str, Any]:
    """Place an order using a valid, unexpired, unused confirmation_id from preview_order.

    For orders exceeding ₹2,000, high_value_ack must be true ONLY after the user explicitly approves.
    If specifications are passed and differ from preview_order, the order is rejected.
    """
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            order = commerce_place_order(
                db,
                user,
                confirmation_id,
                high_value_ack=high_value_ack,
                specifications=specifications,
            )
            return {"ok": True, **order}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def track_order(order_id: str) -> dict[str, Any]:
    """Track the status of an order belonging to the authenticated user."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            order = commerce_track_order(db, user, order_id)
            return {"ok": True, **order}
        except Exception as exc:
            return _err(exc)


@mcp.tool()
def cancel_order(order_id: str) -> dict[str, Any]:
    """Cancel an order belonging to the authenticated user (allowed in PLACED or ACCEPTED states)."""
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            order = commerce_cancel_order(db, user, order_id)
            return {"ok": True, **order}
        except Exception as exc:
            return _err(exc)


TOOL_REGISTRY = {
    "get_profile": get_profile,
    "search_restaurants": search_restaurants,
    "get_menu": get_menu,
    "get_cart": get_cart,
    "add_to_cart": add_to_cart,
    "update_cart_item": update_cart_item,
    "remove_from_cart": remove_from_cart,
    "clear_cart": clear_cart,
    "preview_order": preview_order,
    "place_order": place_order,
    "track_order": track_order,
    "cancel_order": cancel_order,
}


def invoke_tool_for_user(user_id: int, tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute one of the registered MCP tools in-process as the given authenticated user."""
    fn = TOOL_REGISTRY.get(tool_name)
    if fn is None:
        return {"ok": False, "error_code": "UNKNOWN_TOOL", "error": f"Unknown tool '{tool_name}'."}
    token = current_user_id.set(user_id)
    try:
        return fn(**(arguments or {}))
    except TypeError as exc:
        return {"ok": False, "error_code": "BAD_ARGS", "error": str(exc)}
    finally:
        current_user_id.reset(token)


async def get_openai_tool_schemas() -> list[dict[str, Any]]:
    """Export the exact MCP tool definitions (names, descriptions, JSON schemas) for LLM tool calling."""
    tools = await mcp.list_tools()
    schemas = []
    for t in tools:
        schemas.append({
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.inputSchema,
            },
        })
    return schemas


class BearerAuthMCPMiddleware:
    """ASGI middleware enforcing per-user Bearer token authentication on /mcp."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        raw_token = extract_bearer(headers.get("authorization"))
        with SessionLocal() as db:
            user = get_user_by_bearer_token(db, raw_token)
            if not user:
                resp = JSONResponse(
                    {"error": "Unauthorized: valid Bearer token required for /mcp"},
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await resp(scope, receive, send)
                return
            user_id = user.id

        ctx_token = current_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_user_id.reset(ctx_token)


def build_mcp_asgi_app() -> ASGIApp:
    """Return the authenticated Streamable HTTP ASGI app ready to mount at /mcp."""
    inner = mcp.streamable_http_app()
    return BearerAuthMCPMiddleware(inner)


def json_dumps_compact(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)
