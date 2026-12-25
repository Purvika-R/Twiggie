from tests.conftest import auth_header, make_user_token


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_signup_login_profile_isolation(client):
    res = client.post("/api/auth/signup", json={
        "email": "alice_test@twiggy.local",
        "password": "secret",
        "name": "Alice",
        "city": "Bengaluru",
        "address": "Koramangala",
        "diet": "veg",
        "allergens": ["peanut"],
        "default_budget": 400,
    })
    assert res.status_code == 201
    token_a = res.json()["token"]

    login = client.post("/api/auth/login", json={"email": "alice_test@twiggy.local", "password": "secret"})
    assert login.status_code == 200
    assert login.json()["user"]["diet"] == "veg"

    # Second user cannot see Alice's cart or orders
    token_b, _ = make_user_token(client, diet="nonveg", city="Bengaluru")
    r_add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token_a))
    assert r_add.status_code == 200

    cart_b = client.get("/api/cart", headers=auth_header(token_b)).json()
    assert cart_b["items"] == []

    prev_a = client.post("/api/orders/preview", json={"specifications": "none"}, headers=auth_header(token_a)).json()
    ord_a = client.post("/api/orders", json={"confirmation_id": prev_a["confirmation_id"]}, headers=auth_header(token_a)).json()

    # User B tries to track or cancel User A's order -> 404
    assert client.get(f"/api/orders/{ord_a['id']}", headers=auth_header(token_b)).status_code == 404
    assert client.post(f"/api/orders/{ord_a['id']}/cancel", headers=auth_header(token_b)).status_code == 404


def test_search_and_menu_keep_dataset_ids(client):
    token, _ = make_user_token(client, diet="nonveg", city="Bengaluru")
    menu = client.get("/api/restaurants/R001/menu", headers=auth_header(token))
    assert menu.status_code == 200
    body = menu.json()
    assert body["restaurant"]["id"] == "R001"
    dish_ids = [d["id"] for d in body["dishes"]]
    assert "D0001" in dish_ids

    search = client.get("/api/restaurants?city=Bengaluru&max_price=300&min_spice=4&veg_only=true", headers=auth_header(token))
    assert search.status_code == 200
    for d in search.json()["dishes"]:
        assert d["price"] <= 300
        assert d["spice_level"] >= 4
        assert d["veg_type"] == "veg"
        assert "eta_minutes" in d


def test_order_lifecycle_and_cancel_rules(client):
    token, _ = make_user_token(client, diet="veg", city="Bengaluru")
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_header(token)).status_code == 200
    prev = client.post("/api/orders/preview", json={"specifications": "none"}, headers=auth_header(token)).json()
    order = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=auth_header(token)).json()
    assert order["status"] == "PLACED"

    # Advance through lifecycle
    for expected in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        step = client.post(f"/api/orders/{order['id']}/advance", headers=auth_header(token))
        assert step.status_code == 200
        assert step.json()["status"] == expected

    # Cannot cancel after delivery
    cancel = client.post(f"/api/orders/{order['id']}/cancel", headers=auth_header(token))
    assert cancel.status_code == 400
    assert cancel.json()["detail"]["code"] == "CANNOT_CANCEL"
