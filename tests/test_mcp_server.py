"""Tests for the remote MCP server (/mcp) authentication and tool layer."""

from app.mcp_server import invoke_tool_for_user
from tests.conftest import auth_header, make_user_token


def test_mcp_endpoint_rejects_unauthenticated(client):
    res = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert res.status_code == 401


def test_mcp_endpoint_rejects_bad_token(client):
    res = client.post(
        "/mcp",
        headers={"Authorization": "Bearer twg_invalid_token"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert res.status_code == 401


def test_mcp_tool_layer_end_to_end(client):
    _token, user = make_user_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    uid = user["id"]

    prof = invoke_tool_for_user(uid, "get_profile")
    assert prof["ok"] is True
    assert prof["diet"] == "veg"

    menu = invoke_tool_for_user(uid, "get_menu", {"restaurant_id": "R001"})
    assert menu["ok"] is True
    assert menu["restaurant"]["id"] == "R001"

    added = invoke_tool_for_user(uid, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    assert added["ok"] is True
    assert added["item_count"] == 1

    # Cannot place order without confirmation_id
    bad_place = invoke_tool_for_user(uid, "place_order", {"confirmation_id": ""})
    assert bad_place["ok"] is False
    assert bad_place["error_code"] == "MISSING_CONFIRMATION"

    prev = invoke_tool_for_user(uid, "preview_order", {"specifications": "none"})
    assert prev["ok"] is True
    cid = prev["confirmation_id"]

    placed = invoke_tool_for_user(uid, "place_order", {"confirmation_id": cid})
    assert placed["ok"] is True
    assert placed["status"] == "PLACED"

    tracked = invoke_tool_for_user(uid, "track_order", {"order_id": placed["id"]})
    assert tracked["ok"] is True
    assert tracked["id"] == placed["id"]

    cancelled = invoke_tool_for_user(uid, "cancel_order", {"order_id": placed["id"]})
    assert cancelled["ok"] is True
    assert cancelled["status"] == "CANCELLED"
