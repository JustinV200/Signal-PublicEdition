/* floor.js: the gallery text box of a live council. The owner types a remark, it
   is posted to show.py's floor, and the council session reads it before its
   next phase. They speak; they never vote. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;
  const WAVE_MS = 1600;

  /** Show the box and wire it up. Only called on a live page. */
  function init() {
    const form = byId("floor-form");
    const input = byId("floor-text");
    const status = byId("floor-status");
    C.dom.show(form, true);
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      const text = input.value.trim();
      if (!text) return;
      byId("floor-send").disabled = true;
      try {
        await C.data.postRemark(text);
        input.value = "";
        status.textContent = "✓ On the record. The council hears it before its next phase.";
        wave();
      } catch (err) {
        status.textContent = "✗ " + err.message;
      }
      byId("floor-send").disabled = false;
    });
  }

  /** Wipe the "sent" or error note, e.g. once the council has ruled and it is stale. */
  function clearStatus() {
    byId("floor-status").textContent = "";
  }

  /** The citizen waves from the gallery once a remark is sent. */
  function wave() {
    const gallery = byId("gallery");
    C.dom.replay(gallery, "is-waving");
    setTimeout(function () { gallery.classList.remove("is-waving"); }, WAVE_MS);
  }

  C.floor = { init, clearStatus };
})(window.Chamber = window.Chamber || {});
