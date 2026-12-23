// parseServerState reads the board's whiteboard facts defensively: a bad type is null.
import { describe, expect, it } from "vitest";
import { parseServerState } from "../../src/api/parse";

const VOICE = { running: false, phase: "off", startedBy: null };
const GOOD = {
  pagesConnected: 1,
  camera: "1920x1080 via msmf",
  calibrated: true,
  fitted: false,
  stage: { width: 1066, height: 720 },
  error: "its daemon answered, but not with its status",
};
const JUNK = {
  pagesConnected: "1",
  camera: 5,
  calibrated: "yes",
  fitted: 1,
  stage: { width: 0, height: 720 },
  error: false,
};
const NONE = {
  pagesConnected: null,
  camera: null,
  calibrated: null,
  fitted: null,
  stage: null,
  error: null,
};

describe("parseServerState board facts", () => {
  it.each([
    ["good values pass through", GOOD, GOOD],
    ["junk values read as null", JUNK, NONE],
    ["missing values read as null", {}, NONE],
  ])("%s", (_name, sent, expected) => {
    const board = { saves: [], view: "todo", online: true, ...sent };
    expect(parseServerState({ voice: VOICE, board }).board).toMatchObject(expected);
  });
});
