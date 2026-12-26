"""Tests for the browse home page, safety filtering, Add button parity, images, and floating chat button."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from app.mcp_server import invoke_tool_for_user
from tests.conftest import auth_header, make_user_token

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "app" / "static"
IMAGES_DIR = STATIC_DIR / "images"
BROWSE_JS = STATIC_DIR / "browse.js"
APP_JS = STATIC_DIR / "app.js"
INDEX_HTML = STATIC_DIR / "index.html"
STYLES_CSS = STATIC_DIR / "styles.css"

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "\u2300-\u23FF"
    "]"
)


def _run_browse_script(js_body: str) -> dict:
    script = f"const B = require({json.dumps(str(BROWSE_JS))});\n{js_body}\n"
    proc = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_veg_peanut_user_sees_no_nonveg_or_peanut_dishes(client):
    token, user = make_user_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    headers = auth_header(token)

    res = client.get(
        "/api/restaurants",
        params={"city": user["city"], "include_closed": "false", "respect_user_safety": "true", "limit": 50},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["city"] == "Bengaluru"
    assert len(data["restaurants"]) > 0

    for rest in data["restaurants"]:
        assert rest["is_open"] is True
        menu_res = client.get(
            f"/api/restaurants/{rest['id']}/menu",
            params={"include_unsafe": "false"},
            headers=headers,
        )
        assert menu_res.status_code == 200, menu_res.text
        menu = menu_res.json()
        for dish in menu["dishes"]:
            assert dish["veg_type"] == "veg"
            allergens = [a.lower() for a in dish.get("allergens", [])]
            assert "peanut" not in allergens
            assert "peanuts" not in allergens
            assert dish["safe_for_user"] is True


def test_browse_add_button_matches_chat_add_to_cart(client):
    token_api, _user_api = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")
    _token_mcp, user_mcp = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")

    api_res = client.post(
        "/api/cart/items",
        headers=auth_header(token_api),
        json={"dish_id": "D0001", "quantity": 1},
    )
    assert api_res.status_code == 200, api_res.text
    api_cart = api_res.json()

    mcp_cart = invoke_tool_for_user(user_mcp["id"], "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    assert mcp_cart["ok"] is True

    assert len(api_cart["items"]) == 1
    assert len(mcp_cart["items"]) == 1
    assert api_cart["items"][0] == mcp_cart["items"][0]
    assert api_cart["total_amount"] == mcp_cart["total_amount"]


def test_category_images_placeholder_and_credits(client):
    out = _run_browse_script(
        """
        console.log(JSON.stringify({
          dosa: B.getDishImagePath("Mysore Masala Dosa"),
          biryani: B.getDishImagePath("Hyderabadi Veg Biryani"),
          paneer: B.getDishImagePath("Paneer Butter Masala"),
          sweets: B.getDishImagePath("Gulab Jamun (Regular)"),
          placeholder: B.getDishImagePath("Chef Mystery Special"),
          priceBand: B.formatPriceBand(2),
          safeOnly: B.filterSafeDishes([
            { id: "D1", safe_for_user: true },
            { id: "D2", safe_for_user: false },
          ]),
        }));
        """
    )
    assert out["dosa"] == "/static/images/dosa.svg"
    assert out["biryani"] == "/static/images/biryani.svg"
    assert out["paneer"] == "/static/images/paneer.svg"
    assert out["sweets"] == "/static/images/sweets.svg"
    assert out["placeholder"] == "/static/images/placeholder.svg"
    assert out["priceBand"] == "₹₹"
    assert [d["id"] for d in out["safeOnly"]] == ["D1"]

    for path in (out["dosa"], out["biryani"], out["paneer"], out["sweets"], out["placeholder"]):
        res = client.get(path)
        assert res.status_code == 200, path

    assert (ROOT / "CREDITS.md").exists()


def test_floating_button_opens_chat_and_hides_bubble_after_first_open():
    out = _run_browse_script(
        """
        const store = {};
        const storage = {
          getItem: (k) => (k in store ? store[k] : null),
          setItem: (k, v) => { store[k] = String(v); },
        };
        const before = B.shouldShowHelpBubble(storage);
        B.markChatOpened(storage);
        const after = B.shouldShowHelpBubble(storage);
        console.log(JSON.stringify({ before, after, saved: store[B.CHAT_OPENED_KEY] }));
        """
    )
    assert out["before"] is True
    assert out["after"] is False
    assert out["saved"] == "1"

    html = INDEX_HTML.read_text(encoding="utf-8")
    assert 'id="genie-fab"' in html
    assert 'id="genie-help-bubble"' in html
    assert "Need help ordering?" in html
    assert 'id="chat-widget"' in html
    assert html.index("/static/browse.js") < html.index("/static/app.js")

    app_js = APP_JS.read_text(encoding="utf-8")
    assert 'img.loading = "lazy"' in app_js
    assert '$("genie-fab").onclick = () => openChat()' in app_js
    assert '$("genie-help-bubble").onclick = () => openChat()' in app_js
    assert 'TwiggyBrowse.markChatOpened(localStorage)' in app_js

    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "@media (max-width: 768px)" in css
    assert ".genie-help-bubble { display: none !important; }" in css
    assert "height: 100vh;" in css


def test_no_emoji_on_home_screen_or_category_images():
    for path in (INDEX_HTML, APP_JS, BROWSE_JS):
        text = path.read_text(encoding="utf-8")
        hits = EMOJI_PATTERN.findall(text)
        assert not hits, f"Unexpected emoji in {path.name}: {hits}"

    svg_files = list(IMAGES_DIR.glob("*.svg"))
    assert len(svg_files) >= 11
    for svg in svg_files:
        text = svg.read_text(encoding="utf-8")
        hits = EMOJI_PATTERN.findall(text)
        assert not hits, f"Unexpected emoji in {svg.name}: {hits}"


def test_home_layout_bottom_nav_and_profile_menu():
    html = INDEX_HTML.read_text(encoding="utf-8")
    for required in (
        "Eat what makes you happy",
        "Offers for you",
        "Order again",
        "Restaurants near you",
        'id="bottom-nav"',
        'id="nav-home"',
        'id="nav-search"',
        'id="nav-orders"',
        'id="nav-account"',
        'id="profile-drawer"',
        "Track your order",
        "Offers",
        "Address",
        "Diet and allergens",
        "Order history",
        "Settings",
        "Log out",
        'id="pf-diet"',
        'id="pf-allergens"',
    ):
        assert required in html, f"Missing {required!r} in index.html"

    out = _run_browse_script(
        """
        console.log(JSON.stringify({
          vegCats: B.getVisibleCategories("veg").map((c) => c.id),
          nonvegCats: B.getVisibleCategories("nonveg").map((c) => c.id),
          restDosa: B.getRestaurantImagePath({ cuisine: "South Indian", name: "Dosa Plaza" }, []),
          restFallback: B.getRestaurantImagePath({ cuisine: "Fusion", name: "House 42" }, []),
          offerCount: B.TWIGGY_OFFERS.length,
        }));
        """
    )
    assert "chicken" not in out["vegCats"]
    assert "seafood" not in out["vegCats"]
    assert "chicken" in out["nonvegCats"]
    assert out["restDosa"] == "/static/images/dosa.svg"
    assert out["restFallback"] == "/static/images/placeholder.svg"
    assert out["offerCount"] >= 2

    css = STYLES_CSS.read_text(encoding="utf-8")
    assert "border-radius: 50%;" in css
    assert ".restaurant-card.is-closed" in css
    assert "--accent: #fc8019;" in css


def test_reorder_button_adds_same_cart_line_as_chat(client):
    token_api, _user_api = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")
    _token_mcp, user_mcp = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")

    out = _run_browse_script(
        """
        const order = {
          id: "ORD-1",
          restaurant_id: "R001",
          restaurant_name: "Udupi Garden",
          items: [{ dish_id: "D0001", dish_name: "Masala Dosa", quantity: 2 }],
        };
        console.log(JSON.stringify({ reorderItems: B.buildReorderItems(order) }));
        """
    )
    item = out["reorderItems"][0]

    api_res = client.post(
        "/api/cart/items",
        headers=auth_header(token_api),
        json={"dish_id": item["dish_id"], "quantity": item["quantity"]},
    )
    assert api_res.status_code == 200, api_res.text
    api_cart = api_res.json()

    mcp_cart = invoke_tool_for_user(
        user_mcp["id"],
        "add_to_cart",
        {"dish_id": item["dish_id"], "quantity": item["quantity"]},
    )
    assert mcp_cart["ok"] is True

    assert api_cart["items"][0] == mcp_cart["items"][0]
    assert api_cart["total_amount"] == mcp_cart["total_amount"]
