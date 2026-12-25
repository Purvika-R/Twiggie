"""Tests ensuring dishes with duplicate names stay distinct by dish_id across menu and cart."""

from __future__ import annotations

from pathlib import Path

from app.agent import build_system_prompt
from app.db import SessionLocal
from app.mcp_server import invoke_tool_for_user
from app.models import CartItem, Dish, User
from tests.conftest import make_user_token

APP_JS = Path(__file__).resolve().parent.parent / "app" / "static" / "app.js"


def test_duplicate_name_dishes_stay_separate_in_cart_with_snapshot_fields(client):
    _token, user = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")
    uid = user["id"]

    # First verify get_menu returns both rows separately with id, price, and prep_minutes
    menu = invoke_tool_for_user(uid, "get_menu", {"restaurant_id": "R007"})
    assert menu["ok"] is True
    gj_rows = {d["id"]: d for d in menu["dishes"] if d["id"] in ("D0169", "D0157")}
    assert len(gj_rows) == 2
    assert gj_rows["D0169"]["name"] == "Gulab Jamun (Regular)"
    assert gj_rows["D0169"]["price"] == 148
    assert gj_rows["D0169"]["prep_minutes"] == 10
    assert gj_rows["D0157"]["name"] == "Gulab Jamun (Regular)"
    assert gj_rows["D0157"]["price"] == 186
    assert gj_rows["D0157"]["prep_minutes"] == 10

    # Add both dishes with the same name
    add1 = invoke_tool_for_user(uid, "add_to_cart", {"dish_id": "D0169", "quantity": 1})
    assert add1["ok"] is True
    add2 = invoke_tool_for_user(uid, "add_to_cart", {"dish_id": "D0157", "quantity": 1})
    assert add2["ok"] is True

    cart = invoke_tool_for_user(uid, "get_cart")
    assert cart["ok"] is True
    assert len(cart["items"]) == 2
    assert cart["item_count"] == 2
    assert cart["total_amount"] == 148 + 186

    by_id = {item["dish_id"]: item for item in cart["items"]}
    assert set(by_id.keys()) == {"D0169", "D0157"}

    assert by_id["D0169"]["dish_name"] == "Gulab Jamun (Regular)"
    assert by_id["D0169"]["name"] == "Gulab Jamun (Regular)"
    assert by_id["D0169"]["unit_price"] == 148
    assert by_id["D0169"]["prep_minutes"] == 10
    assert by_id["D0169"]["line_total"] == 148

    assert by_id["D0157"]["dish_name"] == "Gulab Jamun (Regular)"
    assert by_id["D0157"]["name"] == "Gulab Jamun (Regular)"
    assert by_id["D0157"]["unit_price"] == 186
    assert by_id["D0157"]["prep_minutes"] == 10
    assert by_id["D0157"]["line_total"] == 186

    # Verify snapshot values are actually stored on the CartItem rows in DB
    with SessionLocal() as db:
        rows = db.query(CartItem).filter(CartItem.user_id == uid).all()
        db_by_id = {r.dish_id: r for r in rows}
        assert db_by_id["D0169"].dish_name == "Gulab Jamun (Regular)"
        assert db_by_id["D0169"].unit_price == 148
        assert db_by_id["D0169"].prep_minutes == 10
        assert db_by_id["D0157"].unit_price == 186


def test_cart_uses_add_time_snapshot_if_dish_row_changes(client):
    _token, user = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")
    uid = user["id"]

    added = invoke_tool_for_user(uid, "add_to_cart", {"dish_id": "D0169", "quantity": 1})
    assert added["ok"] is True

    with SessionLocal() as db:
        dish = db.get(Dish, "D0169")
        orig_name, orig_price, orig_prep = dish.name, dish.price, dish.prep_minutes
        try:
            dish.name = "Renamed Gulab Jamun"
            dish.price = 999
            dish.prep_minutes = 45
            db.commit()

            cart = invoke_tool_for_user(uid, "get_cart")
            assert cart["ok"] is True
            item = cart["items"][0]
            assert item["dish_id"] == "D0169"
            assert item["dish_name"] == orig_name
            assert item["unit_price"] == orig_price
            assert item["prep_minutes"] == orig_prep
        finally:
            dish = db.get(Dish, "D0169")
            dish.name = orig_name
            dish.price = orig_price
            dish.prep_minutes = orig_prep
            db.commit()


def test_cart_panel_and_prompt_include_dish_id_price_and_prep_time(client):
    app_js = APP_JS.read_text(encoding="utf-8")
    assert "cart-dish-id" in app_js
    assert "(${i.dish_id})" in app_js
    assert "i.unit_price" in app_js
    assert "i.prep_minutes" in app_js

    _token, user_dict = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")
    with SessionLocal() as db:
        user = db.get(User, user_dict["id"])
        prompt = build_system_prompt(user)
    assert "dish_id" in prompt
    assert "Never combine rows with the same name" in prompt
    assert "prep_minutes" in prompt
