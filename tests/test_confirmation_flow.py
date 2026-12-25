"""Tests for server-side confirmation_id enforcement in place_order."""

from datetime import datetime, timedelta, timezone

from app.db import SessionLocal
from app.models import OrderConfirmation
from tests.conftest import auth_header, make_user_token


def test_place_order_rejects_missing_or_fake_confirmation(client):
    token, _ = make_user_token(client, diet="veg", city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token))

    r1 = client.post("/api/orders", json={"confirmation_id": ""}, headers=auth_header(token))
    assert r1.status_code == 400
    assert r1.json()["detail"]["code"] == "MISSING_CONFIRMATION"

    r2 = client.post("/api/orders", json={"confirmation_id": "conf_fake_123"}, headers=auth_header(token))
    assert r2.status_code == 400
    assert r2.json()["detail"]["code"] == "INVALID_CONFIRMATION"


def test_confirmation_cannot_be_reused(client):
    token, _ = make_user_token(client, diet="veg", city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token))
    prev = client.post("/api/orders/preview", json={"specifications": "none"}, headers=auth_header(token)).json()
    cid = prev["confirmation_id"]

    ok = client.post("/api/orders", json={"confirmation_id": cid}, headers=auth_header(token))
    assert ok.status_code == 200

    # Re-add item and try to replay the same confirmation id
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token))
    replay = client.post("/api/orders", json={"confirmation_id": cid}, headers=auth_header(token))
    assert replay.status_code == 400
    assert replay.json()["detail"]["code"] == "CONFIRMATION_ALREADY_USED"


def test_confirmation_invalidated_when_cart_changes(client):
    token, _ = make_user_token(client, diet="veg", city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token))
    prev = client.post("/api/orders/preview", json={"specifications": "none"}, headers=auth_header(token)).json()

    # Mutate cart after preview
    client.patch("/api/cart/items/D0001", json={"quantity": 2}, headers=auth_header(token))

    res = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=auth_header(token))
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "CART_MODIFIED"


def test_confirmation_bound_to_user(client):
    token_a, _ = make_user_token(client, diet="veg", city="Bengaluru")
    token_b, _ = make_user_token(client, diet="veg", city="Bengaluru")

    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token_a))
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token_b))
    prev_a = client.post("/api/orders/preview", json={"specifications": "none"}, headers=auth_header(token_a)).json()

    res = client.post("/api/orders", json={"confirmation_id": prev_a["confirmation_id"]}, headers=auth_header(token_b))
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "CONFIRMATION_USER_MISMATCH"


def test_expired_confirmation_rejected(client):
    token, _ = make_user_token(client, diet="veg", city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token))
    prev = client.post("/api/orders/preview", json={"specifications": "none"}, headers=auth_header(token)).json()
    cid = prev["confirmation_id"]

    with SessionLocal() as db:
        conf = db.get(OrderConfirmation, cid)
        conf.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    res = client.post("/api/orders", json={"confirmation_id": cid}, headers=auth_header(token))
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"
