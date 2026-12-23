// The calibration steps' status line for each board slice, and why the later steps are off.
import { describe, expect, it } from "vitest";
import type { BoardState } from "../../../../src/api";
import { NIGHT_REASON } from "../../../../src/state";
import {
  afterCalibrateReason,
  alignStatus,
} from "../../../../src/toolpages/hardware/whiteboard/settings/alignWords";

const UP: BoardState = {
  saves: [],
  view: "items",
  itemCount: 0,
  online: true,
  pagesConnected: 1,
  camera: "1920x1080 via msmf",
  calibrated: true,
  fitted: true,
  stage: null,
  error: null,
};

describe("alignStatus", () => {
  it.each([
    [undefined, "half", "The whiteboard is off."],
    [{ ...UP, online: false }, "half", "The whiteboard is off."],
    [{ ...UP, view: "night" }, "half", NIGHT_REASON],
    [{ ...UP, camera: null, calibrated: null }, "half", "No camera reported."],
    [{ ...UP, calibrated: false, fitted: false }, "cross", "Not lined up yet."],
    [{ ...UP, fitted: false }, "half", "Calibrated, but the board's edges weren't found."],
    [UP, "check", "Lined up: calibrated and fitted to the board."],
    [{ ...UP, fitted: null }, "check", "Calibrated."],
  ])("%j", (board, shape, words) => {
    expect(alignStatus(board)).toEqual({ shape, words: expect.stringContaining(words) });
  });

  it.each([
    [{ ...UP, calibrated: false }, "calibrate first"],
    [UP, undefined],
    [{ ...UP, calibrated: null }, undefined],
  ])("steps 3 and 4 for %j", (board, reason) => {
    expect(afterCalibrateReason(board)).toBe(reason);
  });
});
