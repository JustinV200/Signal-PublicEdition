// Mock console backend for developing the UI without tools/console/src.
// Speaks the contract in src/api: login key -> token, X-Console-Token on
// every request, /api/state, SSE with replay (plus a `tasks` event), /api/send
// and /api/action (run "in the server": running, then done or failed; its words
// are in actions/mock-actions.mjs, a board run's effect in actions/mock-board.mjs).
// The starting state is in mock-state.mjs, System's devices routes in
// mock-pages.mjs, its console checks (/api/health) in mock-health.mjs, model
// picks (/api/models) in mock-models.mjs, Settings > Models (`--models <state>`) in
// mock-model-settings.mjs, and Setup's and System's tools
// list's in setup/mock-setup.mjs.
// Any login key works except "bad" (the signed-out page); 401s and
// `--down-after` are in session/mock-session.mjs.
// Each send lands in its agent's log (server/mock-send.mjs). Flags: server/mock-args.mjs.
import http from "node:http";
import { randomUUID } from "node:crypto";
import { makeActionHandler } from "./actions/mock-run.mjs";
import { emitMainBusy, handleAgents, seedAgents } from "./mock-agents.mjs";
import { healthBody } from "./mock-health.mjs";
import { applyPick } from "./mock-models.mjs";
import { handleModelSettings, mockSettings } from "./mock-model-settings.mjs";
import { handlePages, tasksPayload } from "./mock-pages.mjs";
import { handleQuestions, seedQuestions } from "./mock-questions.mjs";
import { seedHistory, startNews } from "./mock-seed.mjs";
import { mockSaves, startState } from "./mock-state.mjs";
import { handleSetup } from "./setup/mock-setup.mjs";
import { makeUiHandler } from "./mock-ui.mjs";
import { handleCommands } from "./mock-commands.mjs";
import { makeNeedsYouHandler } from "./needsyou/mock-needs-you.mjs";
import { makeCommsHandler } from "./toolpages/comms/mock-comms.mjs";
import { makeRoomsHandler } from "./toolpages/comms/rooms/mock-rooms.mjs";
import { makeDeskHandler } from "./toolpages/desk/mock-desk.mjs";
import { scheduleBoardError, seedVoiceFeed } from "./toolpages/mock-hardware.mjs";
import { makeSchedulerHandler } from "./toolpages/mock-scheduler.mjs";
import { makeToolPagesHandler } from "./toolpages/mock-toolpages.mjs";
import {
  BAD_LOGIN_KEY,
  downSwitch,
  NOT_SIGNED_IN,
  refuseSignedOut,
} from "./session/mock-session.mjs";
import { serveStatic } from "./static-files.mjs";
import { readArgs } from "./server/mock-args.mjs";
import { json, readJson } from "./server/mock-http.mjs";
import { ANSWER_AFTER_MS, makeSendHandler } from "./server/mock-send.mjs";
import { makeStream } from "./server/mock-stream.mjs";

const HOST = "127.0.0.1";
const DEFAULT_PORT = 8790;
const TOKEN_HEADER = "x-console-token";

const args = readArgs(process.argv.slice(2));
const port = Number(args.port ?? DEFAULT_PORT);
const staticRoot = typeof args.static === "string" ? args.static : null;
const oldWhiteboard = Boolean(args["old-whiteboard"]);
const whiteboardOff = Boolean(args["whiteboard-off"]);
const emptyBoard = Boolean(args["empty-board"]);
const night = Boolean(args.night);
// `--empty-lists`: no saved boards and no tasks (their empty states).
const emptyLists = Boolean(args["empty-lists"]);
const saves = emptyLists ? [] : mockSaves(Boolean(args["many-saves"]));
const setupFail = Boolean(args["setup-fail"]);
const handleUi = makeUiHandler(args);
const handleComms = makeCommsHandler(args);
const handleRooms = makeRoomsHandler(args);
const handleDesk = makeDeskHandler(args);
const handleNeedsYou = makeNeedsYouHandler(args);
const handleToolPages = makeToolPagesHandler(args);
const handleScheduler = makeSchedulerHandler(args);
const setupFresh = Boolean(args["setup-fresh"]);
const setupDone = Boolean(args["setup-done"]);
const setupAll = Boolean(args["setup-all"]);
// How long the fake server takes to run a button.
const DEFAULT_ACTION_MS = 3000;
const actionMs = Number(args["action-ms"] ?? DEFAULT_ACTION_MS);

const now = () => new Date().toISOString();

const state = startState({
  away: args.away,
  whiteboardOff,
  oldWhiteboard,
  emptyBoard,
  night,
  saves,
  voiceMode: args["hw-voice"],
  boardError: Boolean(args["hw-board-error"]),
  align: typeof args["wb-align"] === "string" ? args["wb-align"] : undefined,
  ceiling: args.ceiling,
  theme: args.theme,
  highContrast: Boolean(args["high-contrast"]),
});

const modelsMode = typeof args.models === "string" ? args.models : "untouched";
state.models.settings = mockSettings(modelsMode);

const tokens = new Set();
let nextId = 1;
const newId = (prefix) => `${prefix}-${nextId++}`;

const stream = makeStream({ splitReplay: Boolean(args["split-replay"]) });
const { emit } = stream;

function emitDelivery(messageId, status, error) {
  emit("delivery", { id: newId("d"), messageId, status, ...(error ? { error } : {}) });
}

function setBusy(busy) {
  emitMainBusy(emit, busy);
}

// The send flow's reply: its wait, a queued delivery, a streamed start (server/mock-send.mjs).
const answer = {
  ms: Number(args["answer-ms"] ?? ANSWER_AFTER_MS),
  queued: Boolean(args["send-queued"]),
  stream: Boolean(args["stream-answer"]),
};
const handleSend = makeSendHandler({ emit, emitDelivery, newId, now, json, setBusy, answer });

// A button's run (the lock rules and the state it changes) is in actions/mock-run.mjs.
const handleAction = makeActionHandler({
  state,
  saves,
  emit,
  emitDelivery,
  newId,
  now,
  json,
  actionMs,
  oldWhiteboard,
  failAction: typeof args["hw-action-fail"] === "string" ? args["hw-action-fail"] : undefined,
});

async function handleApi(req, res, url) {
  if (req.method === "POST") {
    const origin = req.headers.origin;
    if (origin && new URL(origin).host !== req.headers.host)
      return json(res, 403, { error: "bad origin" });
  }
  if (url.pathname === "/api/login" && req.method === "POST") {
    const { key } = await readJson(req);
    // Any key logs in except "bad", which shows the 401 page on purpose.
    if (typeof key !== "string" || !key || key === "bad")
      return refuseSignedOut(json, res, BAD_LOGIN_KEY);
    const token = randomUUID();
    tokens.add(token);
    return json(res, 200, { token });
  }
  if (!tokens.has(req.headers[TOKEN_HEADER])) return refuseSignedOut(json, res, NOT_SIGNED_IN);
  if (url.pathname === "/api/state") return json(res, 200, state);
  if (url.pathname === "/api/health")
    return json(res, 200, healthBody({ variant: args.health, whiteboardOff }));
  if (url.pathname === "/api/events")
    return stream.handleEvents(req, res, [
      ["state", state],
      ["tasks", tasksPayload(Boolean(args["many-tasks"]), emptyLists)],
    ]);
  if (await handlePages(req, res, url, { json, readJson, state, emit })) return;
  if (await handleUi(req, res, url, { json, readJson })) return;
  const modelOptions = { json, readJson, state, emit, mode: modelsMode };
  if (await handleModelSettings(req, res, url, modelOptions)) return;
  // Rooms first, then the comms group: toolpages answers 404 for a tool it doesn't know.
  if (await handleRooms(req, res, url, { json, readJson, emit, newId })) return;
  if (await handleComms(req, res, url, { json, readJson, emit, newId })) return;
  // Before handleToolPages: its handler answers 404 for a desk tool.
  if (await handleDesk(req, res, url, { json, readJson, emit, newId })) return;
  // Before handleToolPages, which answers 404 for a tool it has no canned page for.
  if (await handleScheduler(req, res, url, { json, readJson, emit, newId })) return;
  if (await handleToolPages(req, res, url, { json, readJson, emit, newId })) return;
  const setupOptions = { json, readJson, setupFail, setupFresh, setupDone, setupAll };
  if (await handleSetup(req, res, url, setupOptions)) return;
  // A pick in the look switcher also updates the state's `appearance`, as the server does.
  const isLookPick = url.pathname === "/api/settings/appearance" && req.method === "POST";
  const answerAgents = isLookPick
    ? (to, status, body) => {
        state.appearance = body;
        json(to, status, body);
      }
    : json;
  if (await handleAgents(req, res, url, { json: answerAgents, readJson, emit, args })) return;
  if (await handleCommands(req, res, url, { json, readJson, emit, newId, args })) return;
  if (await handleQuestions(req, res, url, { json, readJson, emit, args })) return;
  if (await handleNeedsYou(req, res, url, { json, readJson })) return;
  if (["/api/send", "/api/agent/send"].includes(url.pathname) && req.method === "POST")
    return handleSend(res, await readJson(req));
  if (url.pathname === "/api/models" && req.method === "POST") {
    const refused = applyPick(state.models, await readJson(req));
    if (refused) return json(res, 400, { error: refused });
    emit("state", state);
    return json(res, 200, { ok: true });
  }
  if (url.pathname === "/api/action" && req.method === "POST") {
    const body = await readJson(req);
    return handleAction(res, body.action, body.args);
  }
  json(res, 404, { error: "no such route" });
}

if (!args["empty-chat"]) seedHistory(emit, newId);
seedAgents(emit, args);
seedQuestions(emit, args);
seedVoiceFeed(args, emit, newId);
scheduleBoardError(args, state, emit);
if (args["news-every"])
  startNews(emit, newId, Number(args["news-every"]), { long: Boolean(args["long-news"]), setBusy });
// A down mock drops every request and open stream, like a stopped server.
const outage = downSwitch(Number(args["down-after"]), stream.dropAll);
http
  .createServer(async (req, res) => {
    if (outage.isDown()) return req.socket.destroy();
    const url = new URL(req.url, `http://${req.headers.host}`);
    try {
      if (url.pathname.startsWith("/api/")) await handleApi(req, res, url);
      else if (staticRoot) await serveStatic(res, staticRoot, url.pathname);
      else json(res, 404, { error: "api only; pass --static dist to serve the build" });
    } catch (error) {
      json(res, error.status ?? 500, { error: error.message });
    }
  })
  .listen(port, HOST, () => console.log(`mock console backend on http://${HOST}:${port}/#k=dev`));
