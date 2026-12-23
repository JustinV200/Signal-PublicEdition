// The Whiteboard's facts line and Advanced facts, for each shape the board slice can take.
import { describe, expect, it } from "vitest";
import type { BoardState } from "../../../../src/api";
import { advancedFacts, factsLine } from "../../../../src/toolpages/hardware/whiteboard/boardFacts";

const BOARD: BoardState = {
  saves: [],
  view: "todo",
  itemCount: 0,
  online: true,
  pagesConnected: 1,
  camera: "1920x1080 via msmf",
  calibrated: true,
  fitted: true,
  stage: { width: 1066, height: 720 },
  error: null,
};

describe("facts line", () => {
  it.each([
    [BOARD, "1 projector page · 0 items drawn · camera live, calibrated"],
    [
      { ...BOARD, pagesConnected: 0 },
      "no projector page · 0 items drawn · camera live, calibrated",
    ],
    [
      { ...BOARD, pagesConnected: null, itemCount: null, calibrated: null },
      "items unknown · camera live",
    ],
    [{ ...BOARD, camera: null, itemCount: 4 }, "1 projector page · 4 items drawn · no camera"],
    [
      { ...BOARD, calibrated: false },
      "1 projector page · 0 items drawn · camera live, not calibrated",
    ],
    [{ ...BOARD, online: false }, ""],
  ])("%j", (board, line) => {
    expect(factsLine(board)).toBe(line);
  });
});

describe("advanced facts", () => {
  const values = (board: BoardState | undefined, times?: unknown) =>
    Object.fromEntries(advancedFacts(board, times).map((fact) => [fact.label, fact.value]));

  it("words the daemon, board size and morning run", () => {
    expect(values(BOARD, ["06:00", "18:00"])).toEqual({
      Daemon: "running · a board call started it",
      "Projector page": "1 connected",
      Camera: "1920x1080 via msmf · calibrated",
      "Board size": "1066×720 board px · fitted to the board",
      "Morning run": "06:00, 18:00 · keynotes, then the to-do list",
    });
    expect(values({ ...BOARD, fitted: false, pagesConnected: 0 }, [])).toMatchObject({
      "Projector page": "none · the daemon reopens its kiosk every 30 s",
      "Board size": "1280×720 · the projector's, no fit",
      "Morning run": "not set",
    });
    expect(values({ ...BOARD, stage: null })["Board size"]).toBe("unknown");
    expect(values({ ...BOARD, online: false })).toMatchObject({
      Daemon: "not running · the next board call starts it",
      Camera: "none",
    });
  });
});
