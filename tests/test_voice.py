"""Tests for browser-native voice input/output in the Genie chat."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "app" / "static"
VOICE_JS = STATIC_DIR / "voice.js"
APP_JS = STATIC_DIR / "app.js"
INDEX_HTML = STATIC_DIR / "index.html"

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "\u2300-\u23FF"
    "]"
)


def _run_voice_script(js_body: str) -> dict:
    script = f"const V = require({json.dumps(str(VOICE_JS))});\n{js_body}\n"
    proc = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_voice_markup_and_same_chat_endpoint():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert 'id="voice-mic-btn"' in html
    assert 'id="voice-speaker-toggle"' in html
    assert 'aria-pressed="false"' in html
    assert 'id="voice-status"' in html
    assert html.index("/static/voice.js") < html.index("/static/app.js")
    # Mic button must be type="button" so clicking it never auto-submits
    mic_pos = html.index('id="voice-mic-btn"')
    assert 'type="button"' in html[mic_pos : mic_pos + 120]

    app_js = APP_JS.read_text(encoding="utf-8")
    assert "TwiggyVoice.mergeTranscript" in app_js
    assert "TwiggyVoice.speakReplyIfEnabled" in app_js
    assert 'fetch("/api/chat"' in app_js
    assert "voiceOutputEnabled: false" in app_js

    # Ensure no auto-send inside recognition.onresult
    onresult_start = app_js.index("recognition.onresult")
    onresult_end = app_js.index("recognition.onerror")
    onresult_block = app_js[onresult_start:onresult_end]
    assert "dispatchEvent" not in onresult_block
    assert "fetch(" not in onresult_block
    assert ".submit(" not in onresult_block

    # Ensure spoken text goes only inside assistant_message branch
    assert app_js.count("speakReplyIfEnabled(") == 1
    evt_pos = app_js.index('evt.type === "assistant_message"')
    speak_pos = app_js.index("speakReplyIfEnabled(")
    done_pos = app_js.index('evt.type === "done"')
    assert evt_pos < speak_pos < done_pos


def test_speaker_reads_only_final_reply_and_no_tool_text():
    out = _run_voice_script(
        """
        const spoken = [];
        const win = {
          speechSynthesis: {
            cancel: () => {},
            speak: (u) => spoken.push(u.text),
          },
          SpeechSynthesisUtterance: function (text) { this.text = text; },
        };

        const toolCall = V.speakReplyIfEnabled(win, true, "tool_call", "add_to_cart {dish_id: D0001}");
        const toolResult = V.speakReplyIfEnabled(win, true, "tool_result", '{"ok": true}');
        const doneEvt = V.speakReplyIfEnabled(win, true, "done", "Finished");
        const offReply = V.speakReplyIfEnabled(win, false, "assistant_message", "Hello");
        const onReply = V.speakReplyIfEnabled(
          win,
          true,
          "assistant_message",
          'Please say "yes" to confirm your order for ₹240.\\n```json\\n{"dish_id":"D0001"}\\n```\\nstep1 -> step2'
        );

        console.log(JSON.stringify({
          toolCall,
          toolResult,
          doneEvt,
          offReply,
          onReply,
          spoken,
        }));
        """
    )
    assert out["toolCall"] is False
    assert out["toolResult"] is False
    assert out["doneEvt"] is False
    assert out["offReply"] is False
    assert out["onReply"] is True
    assert len(out["spoken"]) == 1
    text = out["spoken"][0]
    assert 'say "yes"' in text
    assert "₹240" in text
    assert "dish_id" not in text
    assert "D0001" not in text
    assert "->" not in text


def test_browser_support_hiding_and_permission_messages():
    out = _run_voice_script(
        """
        const none = V.getVoiceSupport({ location: { protocol: "https:", hostname: "example.com" } });
        const webkitOnly = V.getVoiceSupport({
          webkitSpeechRecognition: function () {},
          location: { protocol: "http:", hostname: "localhost" },
        });
        const insecure = V.getVoiceSupport({
          SpeechRecognition: function () {},
          speechSynthesis: { speak: () => {} },
          location: { protocol: "http:", hostname: "example.com" },
          isSecureContext: false,
        });
        const both = V.getVoiceSupport({
          SpeechRecognition: function () {},
          speechSynthesis: { speak: () => {} },
          location: { protocol: "https:", hostname: "twiggy.app" },
          isSecureContext: true,
        });

        console.log(JSON.stringify({
          none,
          noneNote: V.getSupportNote(none),
          webkitOnly,
          webkitNote: V.getSupportNote(webkitOnly),
          insecure,
          insecureNote: V.getSupportNote(insecure),
          both,
          bothNote: V.getSupportNote(both),
          deniedMsg: V.getMicErrorMessage("not-allowed"),
          merged: V.mergeTranscript("Order a", "masala dosa"),
        }));
        """
    )
    assert out["none"]["recognition"] is False
    assert out["none"]["synthesis"] is False
    assert "not supported" in out["noneNote"].lower()
    assert out["webkitOnly"]["recognition"] is True
    assert out["webkitOnly"]["synthesis"] is False
    assert "voice replies" in out["webkitNote"].lower()
    assert out["insecure"]["secureContext"] is False
    assert "https" in out["insecureNote"].lower()
    assert out["both"]["recognition"] is True
    assert out["both"]["synthesis"] is True
    assert out["bothNote"] == ""
    assert "permission denied" in out["deniedMsg"].lower()
    assert out["merged"] == "Order a masala dosa"

    app_js = APP_JS.read_text(encoding="utf-8")
    assert 'if (!support.recognition && micBtn)' in app_js
    assert 'micBtn.classList.add("hidden")' in app_js
    assert 'if (!support.synthesis && speakerBtn)' in app_js
    assert 'speakerBtn.classList.add("hidden")' in app_js


def test_no_emoji_in_voice_assets():
    for path in (VOICE_JS, APP_JS, INDEX_HTML):
        text = path.read_text(encoding="utf-8")
        hits = EMOJI_PATTERN.findall(text)
        assert not hits, f"Unexpected emoji in {path.name}: {hits}"
