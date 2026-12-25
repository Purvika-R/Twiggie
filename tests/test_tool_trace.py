"""Tests for the plain-language tool-call trace display in the Genie web UI."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRACE_JS = ROOT / "app" / "static" / "trace.js"
APP_JS = ROOT / "app" / "static" / "app.js"
INDEX_HTML = ROOT / "app" / "static" / "index.html"


def _run_trace_script(js_body: str) -> dict:
    script = f"const T = require({json.dumps(str(TRACE_JS))});\n{js_body}\n"
    proc = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_search_restaurants_renders_plain_language_summary():
    out = _run_trace_script(
        """
        const cache = T.createNameCache();
        const result = {
          ok: true,
          city: "Bengaluru",
          restaurants: [{ id: "R001", name: "Vidyarthi Bhavan" }],
          dishes: [{ id: "D0001", name: "Mysore Masala Dosa", restaurant_id: "R001", restaurant_name: "Vidyarthi Bhavan" }],
        };
        T.recordNamesFromResult(result, cache);
        console.log(JSON.stringify({
          beforeResult: T.formatToolSummary("search_restaurants", { city: "Bengaluru", query: "chocolate" }, null, cache),
          afterResult: T.formatToolSummary("search_restaurants", { query: "chocolate" }, result, cache),
          outcome: T.formatToolOutcome(result),
          raw: T.formatRawDetails("search_restaurants", { query: "chocolate" }, result, true),
        }));
        """
    )
    assert out["beforeResult"] == "Searching Bengaluru restaurants for chocolate"
    assert out["afterResult"] == "Searching Bengaluru restaurants for chocolate"
    assert out["outcome"] == {"status": "done", "text": "Done"}
    parsed_raw = json.loads(out["raw"])
    assert parsed_raw["tool"] == "search_restaurants"
    assert parsed_raw["arguments"] == {"query": "chocolate"}
    assert parsed_raw["result"]["ok"] is True


def test_failed_tool_call_shows_failed_with_reason_and_never_done():
    out = _run_trace_script(
        """
        const failed = { ok: false, error_code: "ALLERGEN_CONFLICT", error: "Dish contains peanut" };
        const missingOk = { message: "No status flag" };
        const nullRes = null;
        console.log(JSON.stringify({
          failed: T.formatToolOutcome(failed),
          missingOk: T.formatToolOutcome(missingOk),
          nullRes: T.formatToolOutcome(nullRes),
          summary: T.formatToolSummary("add_to_cart", { dish_id: "D9999" }, failed, T.createNameCache()),
        }));
        """
    )
    assert out["failed"] == {"status": "failed", "text": "Failed: Dish contains peanut"}
    assert out["missingOk"]["status"] == "failed"
    assert out["missingOk"]["text"].startswith("Failed: ")
    assert out["nullRes"]["status"] == "failed"
    assert out["nullRes"]["text"].startswith("Failed: ")
    assert out["summary"] == "Adding item to your cart"


def test_cart_and_order_summaries_use_tool_result_names():
    out = _run_trace_script(
        """
        const cache = T.createNameCache();
        const addResult = {
          ok: true,
          restaurant_id: "R001",
          restaurant_name: "Vidyarthi Bhavan",
          items: [
            { dish_id: "D0001", dish_name: "Mysore Masala Dosa", restaurant_id: "R001", restaurant_name: "Vidyarthi Bhavan" },
            { dish_id: "D0002", dish_name: "Medu Vada", restaurant_id: "R001", restaurant_name: "Vidyarthi Bhavan" },
          ],
        };
        T.recordNamesFromResult(addResult, cache);
        const removeResult = { ok: true, items: [addResult.items[0]] };
        console.log(JSON.stringify({
          add: T.formatToolSummary("add_to_cart", { dish_id: "D0001" }, addResult, cache),
          remove: T.formatToolSummary("remove_from_cart", { dish_id: "D0002" }, removeResult, cache),
          getCart: T.formatToolSummary("get_cart", {}, { ok: true, items: [] }, cache),
          viewCart: T.formatToolSummary("view_cart", {}, { ok: true, items: [] }, cache),
          menu: T.formatToolSummary("get_menu", { restaurant_id: "R001" }, { ok: true, restaurant: { id: "R001", name: "Vidyarthi Bhavan" } }, cache),
          preview: T.formatToolSummary("preview_order", {}, { ok: true }, cache),
          place: T.formatToolSummary("place_order", { confirmation_id: "conf_1" }, { ok: true }, cache),
        }));
        """
    )
    assert out["add"] == "Adding Mysore Masala Dosa to your cart"
    assert out["remove"] == "Removing Medu Vada from your cart"
    assert out["getCart"] == "Checking your cart"
    assert out["viewCart"] == "Checking your cart"
    assert out["menu"] == "Checking menu at Vidyarthi Bhavan"
    assert out["preview"] == "Preparing your order preview"
    assert out["place"] == "Placing your order"


def test_ui_serves_trace_js_and_keeps_details_collapsed(client):
    res = client.get("/static/trace.js")
    assert res.status_code == 200
    assert "formatToolSummary" in res.text

    html = INDEX_HTML.read_text(encoding="utf-8")
    assert html.index("/static/trace.js") < html.index("/static/app.js")

    app_js = APP_JS.read_text(encoding="utf-8")
    assert 'createElement("details")' in app_js
    assert 'detailsSummary.textContent = "Details"' in app_js
    assert 'detailsEl.open = true' not in app_js
    assert "createTraceCard(evt.name, evt.arguments)" in app_js
    assert "updateTraceCard(entry, evt.result)" in app_js


def test_chat_add_dish_strips_tool_lines_and_keeps_trace_events(client, monkeypatch, caplog):
    import logging
    from types import SimpleNamespace

    from app import agent
    from tests.conftest import auth_header, make_user_token

    token, _user = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")
    seen_messages: list[list[dict]] = []

    class FakeCompletions:
        def __init__(self):
            self.calls = 0

        async def create(self, **kwargs):
            seen_messages.append(kwargs["messages"])
            self.calls += 1
            if self.calls == 1:
                tc = SimpleNamespace(
                    id="call_add_1",
                    function=SimpleNamespace(name="add_to_cart", arguments='{"dish_id": "D0001", "quantity": 1}'),
                )
                msg = SimpleNamespace(content="", tool_calls=[tc])
            else:
                msg = SimpleNamespace(
                    content=(
                        '→ Tool: add_to_cart({"dish_id": "D0001"})\n'
                        "← add_to_cart: OK\n"
                        "Added your dish to your cart."
                    ),
                    tool_calls=[],
                )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=msg)],
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=10),
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    monkeypatch.setattr(agent, "_make_openai_client", lambda: fake_client)

    history = [
        {"role": "tool", "content": '{"ok": true, "secret": "should_not_pass"}'},
        {
            "role": "assistant",
            "content": "→ Tool: get_cart({})\n← get_cart: OK\nYour cart is empty.",
        },
        {"role": "user", "content": "Add D0001"},
    ]

    with caplog.at_level(logging.WARNING, logger="app.agent"):
        res = client.post(
            "/api/chat",
            headers=auth_header(token),
            json={"message": "Add D0001 to my cart", "history": history},
        )
    assert res.status_code == 200, res.text

    events = [
        json.loads(line[6:])
        for line in res.text.splitlines()
        if line.startswith("data: ")
    ]
    event_types = [e["type"] for e in events]
    assert "tool_call" in event_types
    assert "tool_result" in event_types
    assert "assistant_message" in event_types
    assert "done" in event_types

    # System prompt contains the explicit anti-tool-line instruction
    sys_prompt = seen_messages[0][0]["content"]
    assert "Never write tool calls, tool names, JSON, arrows (→ ←), or the word 'Tool:' in your replies." in sys_prompt

    # History forwarded to the model contains no role='tool' or leaked arrow/Tool: lines
    first_call_history = seen_messages[0][1:-1]
    assert all(m["role"] in ("user", "assistant") for m in first_call_history)
    for m in first_call_history:
        assert "→" not in m["content"]
        assert "←" not in m["content"]
        assert "Tool:" not in m["content"]

    # Assistant reply is sanitized server-side before streaming
    assistant_evt = next(e for e in events if e["type"] == "assistant_message")
    done_evt = next(e for e in events if e["type"] == "done")
    for text in (assistant_evt["content"], done_evt["reply"]):
        assert "→" not in text
        assert "←" not in text
        assert "Tool:" not in text
    assert assistant_evt["content"] == "Added your dish to your cart."
    assert any("Stripped" in rec.message for rec in caplog.records)

    # Trace panel receives the real add_to_cart call and result and formats it cleanly
    tc_evt = next(e for e in events if e["type"] == "tool_call" and e["name"] == "add_to_cart")
    tr_evt = next(e for e in events if e["type"] == "tool_result" and e["name"] == "add_to_cart")
    assert tr_evt["result"]["ok"] is True
    expected_dish = tr_evt["result"]["items"][0]["dish_name"]
    rendered = _run_trace_script(
        f"""
        const cache = T.createNameCache();
        const res = {json.dumps(tr_evt["result"])};
        T.recordNamesFromResult(res, cache);
        console.log(JSON.stringify({{
          summary: T.formatToolSummary("add_to_cart", {json.dumps(tc_evt["arguments"])}, res, cache),
          outcome: T.formatToolOutcome(res),
        }}));
        """
    )
    assert rendered["summary"] == f"Adding {expected_dish} to your cart"
    assert rendered["outcome"] == {"status": "done", "text": "Done"}


def test_streamed_chunks_with_split_tool_line_are_filtered_and_logged(client, monkeypatch, caplog):
    import logging

    from app.api import chat_routes
    from tests.conftest import auth_header, make_user_token

    token, _user = make_user_token(client, diet="veg", allergens=[], city="Bengaluru")

    async def fake_stream(_user, _message, _history=None):
        yield {"type": "tool_call", "name": "search_restaurants", "arguments": {"query": "dosa"}}
        yield {"type": "tool_result", "name": "search_restaurants", "result": {"ok": True, "city": "Bengaluru", "dishes": [], "restaurants": []}}
        # Split "→ Tool: search_restaurants(...)" across chunks
        yield {"type": "assistant_message", "content": "Checking options.\n→ "}
        yield {"type": "assistant_message", "content": "Tool: search_restaurants({'query': 'dosa'})\n"}
        yield {"type": "assistant_message", "content": "← search_restaurants: OK\n"}
        yield {"type": "assistant_message", "content": "Here are 2 dosa places."}
        yield {
            "type": "done",
            "reply": "Checking options.\n→ Tool: search_restaurants({'query': 'dosa'})\n← search_restaurants: OK\nHere are 2 dosa places.",
            "cart": {"items": [], "item_count": 0, "total_amount": 0, "eta_minutes": 0},
            "tool_calls": [],
        }

    monkeypatch.setattr(chat_routes, "run_agent_stream", fake_stream)

    with caplog.at_level(logging.WARNING, logger="app.agent"):
        res = client.post(
            "/api/chat",
            headers=auth_header(token),
            json={"message": "Find dosa", "history": []},
        )
    assert res.status_code == 200, res.text

    events = [
        json.loads(line[6:])
        for line in res.text.splitlines()
        if line.startswith("data: ")
    ]

    # No leaked text anywhere in assistant_message events or done.reply
    assistant_text = "".join(e["content"] for e in events if e["type"] == "assistant_message")
    done_evt = next(e for e in events if e["type"] == "done")
    for text in (assistant_text, done_evt["reply"]):
        assert "→" not in text
        assert "←" not in text
        assert "Tool:" not in text

    assert "Checking options." in assistant_text
    assert "Here are 2 dosa places." in assistant_text

    # Structured trace events are untouched
    assert any(e["type"] == "tool_call" and e["name"] == "search_restaurants" for e in events)
    assert any(e["type"] == "tool_result" and e["name"] == "search_restaurants" for e in events)

    # One warning logged per stripped line (2 lines in stream + 2 lines in done.reply = 4)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING and "Stripped tool-call line" in r.message]
    assert len(warnings) == 4
