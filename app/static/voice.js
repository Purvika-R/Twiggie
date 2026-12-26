(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.TwiggyVoice = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function getRecognitionCtor(win) {
    if (!win) return null;
    return win.SpeechRecognition || win.webkitSpeechRecognition || null;
  }

  function hasSpeechSynthesis(win) {
    return Boolean(
      win &&
        win.speechSynthesis &&
        typeof win.speechSynthesis.speak === "function"
    );
  }

  function isSecureOrLocalhost(win) {
    if (!win) return false;
    if (win.isSecureContext === true) return true;
    const loc = win.location;
    if (!loc) return false;
    const host = String(loc.hostname || "").toLowerCase();
    return (
      loc.protocol === "https:" ||
      host === "localhost" ||
      host === "127.0.0.1" ||
      host === "[::1]"
    );
  }

  function getVoiceSupport(win) {
    return {
      recognition: Boolean(getRecognitionCtor(win)),
      synthesis: hasSpeechSynthesis(win),
      secureContext: isSecureOrLocalhost(win),
    };
  }

  function getSupportNote(support) {
    if (!support) return "";
    if (!support.recognition && !support.synthesis) {
      return "Voice input and voice replies are not supported in this browser.";
    }
    if (!support.recognition) {
      return "Voice input is not supported in this browser.";
    }
    if (!support.synthesis) {
      return "Voice replies are not supported in this browser.";
    }
    if (!support.secureContext) {
      return "Microphone requires HTTPS or localhost.";
    }
    return "";
  }

  function getMicErrorMessage(errorCode) {
    switch (errorCode) {
      case "not-allowed":
      case "service-not-allowed":
        return "Microphone permission denied. Please allow mic access in your browser settings (requires HTTPS or localhost).";
      case "audio-capture":
        return "No microphone was found. Check your audio input device.";
      case "no-speech":
        return "No speech detected. Try speaking again.";
      case "network":
        return "Speech recognition network error. Please try again.";
      case "insecure-context":
        return "Microphone requires HTTPS or localhost.";
      default:
        return "Could not start voice input. You can type your message instead.";
    }
  }

  function sanitizeTextForSpeech(text) {
    if (typeof text !== "string") return "";
    let out = text;
    // Remove fenced code / JSON blocks completely
    out = out.replace(/```[\s\S]*?```/g, " ");
    // Remove standalone JSON object/array lines
    out = out
      .split(/\r?\n/)
      .filter((line) => {
        const trimmed = line.trim();
        if (!trimmed) return false;
        if (
          (trimmed.startsWith("{") && trimmed.endsWith("}")) ||
          (trimmed.startsWith("[") && trimmed.endsWith("]"))
        ) {
          return false;
        }
        return true;
      })
      .join(" ");
    // Remove arrows and markdown formatting markers
    out = out.replace(/->|=>|→|←|↔/g, " ");
    out = out.replace(/[`*_~#>]+/g, "");
    // Collapse whitespace
    out = out.replace(/\s+/g, " ").trim();
    return out;
  }

  function mergeTranscript(existingText, transcript) {
    const cleanTranscript = typeof transcript === "string" ? transcript.trim() : "";
    if (!cleanTranscript) return typeof existingText === "string" ? existingText : "";
    const base = typeof existingText === "string" ? existingText.trim() : "";
    return base ? `${base} ${cleanTranscript}` : cleanTranscript;
  }

  function speakReplyIfEnabled(win, enabled, eventType, content) {
    if (!enabled) return false;
    if (eventType !== "assistant_message") return false;
    if (!hasSpeechSynthesis(win)) return false;

    const spoken = sanitizeTextForSpeech(content);
    if (!spoken) return false;

    try {
      if (typeof win.speechSynthesis.cancel === "function") {
        win.speechSynthesis.cancel();
      }
      const UtteranceCtor = win.SpeechSynthesisUtterance;
      const utterance = UtteranceCtor ? new UtteranceCtor(spoken) : { text: spoken };
      utterance.lang = utterance.lang || "en-IN";
      win.speechSynthesis.speak(utterance);
      return true;
    } catch (_err) {
      return false;
    }
  }

  return {
    getRecognitionCtor,
    hasSpeechSynthesis,
    isSecureOrLocalhost,
    getVoiceSupport,
    getSupportNote,
    getMicErrorMessage,
    sanitizeTextForSpeech,
    mergeTranscript,
    speakReplyIfEnabled,
  };
});
