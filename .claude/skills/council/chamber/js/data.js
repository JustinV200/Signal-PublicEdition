/* data.js: where the transcript comes from, and where gallery remarks go.
   Static replay: the transcript is baked into the page by show.py (TRANSCRIPT).
   Live: the page polls show.py's local server and posts remarks to its floor,
   proving itself with the per-run LIVE_TOKEN. Also the gallery's label,
   CITIZEN_NAME, which show.py fills from the owner's name. */
(function (C) {
  "use strict";

  const POLL_MS = 2000;
  const TOKEN_HEADER = "X-Council-Token";
  const HTTP_TOO_LARGE = 413;
  const DEFAULT_CITIZEN = "Citizen";

  /** True when this page was served by `show.py --live`. */
  function isLive() {
    return typeof LIVE_TOKEN === "string" && LIVE_TOKEN.length > 0;
  }

  /** The gallery's label: "Citizen <name>", or plain "Citizen" with no name set. */
  function citizenName() {
    return typeof CITIZEN_NAME === "string" && CITIZEN_NAME.trim() ? CITIZEN_NAME : DEFAULT_CITIZEN;
  }

  /**
   * Deliver the transcript to `onTranscript`: once for a static page, and again
   * every time the file changes for a live one. `onLink(isUp)` reports whether
   * the live server answered the latest poll.
   */
  function watchTranscript(onTranscript, onLink) {
    if (!isLive()) {
      onTranscript(TRANSCRIPT);
      return;
    }
    let lastText = "";
    async function poll() {
      try {
        const response = await fetch("/transcript.json", {
          cache: "no-store",
          headers: { [TOKEN_HEADER]: LIVE_TOKEN },
        });
        const text = response.ok ? await response.text() : lastText;
        onLink(true);
        // An unparseable file is left for the next poll: lastText stays put.
        const transcript = text === lastText ? null : parseOrNull(text);
        if (transcript) {
          lastText = text;
          onTranscript(transcript);
        }
      } catch (err) {
        onLink(false); // server stopped or unreachable; the pill says so and we keep trying
      }
      setTimeout(poll, POLL_MS);
    }
    poll();
  }

  /** Parse JSON, or null when the council session is mid-rewrite of the file. */
  function parseOrNull(text) {
    try {
      const value = JSON.parse(text);
      return value && typeof value === "object" ? value : null;
    } catch (err) {
      return null;
    }
  }

  /**
   * Send one gallery remark to the floor. Resolves when the server has
   * appended it; rejects with an Error whose message can be shown as is.
   */
  async function postRemark(text) {
    let response;
    try {
      response = await fetch("/floor", {
        method: "POST",
        headers: { "Content-Type": "application/json", [TOKEN_HEADER]: LIVE_TOKEN },
        body: JSON.stringify({ text: text }),
      });
    } catch (err) {
      throw new Error("Not sent: the chamber server isn't answering.");
    }
    if (response.status === HTTP_TOO_LARGE) throw new Error("Not sent: too long, trim it a bit.");
    if (!response.ok) throw new Error("Not sent: the floor refused it (HTTP " + response.status + ").");
  }

  C.data = { isLive, citizenName, watchTranscript, postRemark };
})(window.Chamber = window.Chamber || {});
