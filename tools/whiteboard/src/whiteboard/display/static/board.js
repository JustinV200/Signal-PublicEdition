// Board page entry point: connects to the daemon's /ws and dispatches its messages.
// Messages: {type:"scene", items, view, night, stage, static_version},
// {type:"mode", mode, markers},
// {type:"todo", todo, newly_done}, {type:"idle", idle}, {type:"highlight", x,y,w,h,seconds}.
// `night` is {seed, previous_view} while the view is "night" (sleep mode), else null.
// A scene with a static_version other than the first one seen means the daemon now serves
// newer page code (files changed, or a crashed daemon's page reconnected to a new one):
// the page reloads, since it never would by itself and would keep running the old code.
// Render failures go back to the daemon as {type:"render_error"} so they show up in its log.

import { fitIdle, renderIdle } from "./idle/idle.js";
import { startNight } from "./night/night.js";
import { renderScene } from "./renderers.js";
import { applyStage, flashHighlight, setMode, setView } from "./stage.js";
import { renderTodo } from "./todo.js";

const RECONNECT_MS = 1000;
const nightEl = document.getElementById("night");
let socket = null;
// The running night sky, {key, handle}, or null outside the night view.
let night = null;
// The static_version this page's code matches: the first one a scene message brings.
let loadedVersion;

function connect() {
  socket = new WebSocket(`ws://${location.host}/ws`);
  socket.onmessage = (event) => handleMessage(JSON.parse(event.data));
  // The daemon restarts now and then; keep retrying until it's back.
  socket.onclose = () => setTimeout(connect, RECONNECT_MS);
}

function handleMessage(message) {
  if (message.type === "scene") {
    if (isStale(message.static_version)) {
      location.reload();
      return;
    }
    applyStage(message.stage);
    fitIdle(message.stage);
    setView(message.view);
    showNight(message.night);
    renderScene(message.items, reportRenderError);
  } else if (message.type === "mode") {
    setMode(message.mode, message.markers);
  } else if (message.type === "todo") {
    renderTodo(message.todo, message.newly_done);
  } else if (message.type === "idle") {
    renderIdle(message.idle);
  } else if (message.type === "highlight") {
    flashHighlight(message);
  }
}

// Whether the daemon's static files differ from the ones this page loaded. The first
// version seen is taken as this page's own (shortcut: a file edited between the page load
// and its first scene goes unnoticed until the next change; fine for edits made by hand).
function isStale(version) {
  if (loadedVersion === undefined) loadedVersion = version;
  return version !== loadedVersion;
}

// Start the sky for the scene's night settings, or stop it once the view isn't night:
// hiding the layer alone would keep its frame loop running all day. Only a new seed
// restarts it, since every start rebuilds the sky; scene messages come often.
function showNight(settings) {
  const key = settings ? settings.seed : null;
  if (key === (night?.key ?? null)) return;
  night?.handle.stop();
  night = null;
  if (settings) night = { key, handle: startNight(nightEl, settings) };
}

function reportRenderError(itemId, error) {
  console.error(`item ${itemId} failed to render`, error);
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ type: "render_error", id: itemId, error: String(error) }));
  }
}

connect();
