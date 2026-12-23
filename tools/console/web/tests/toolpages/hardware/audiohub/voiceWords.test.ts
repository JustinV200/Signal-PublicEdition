// The Audio hub's state row and tab words, for each state the page can be in.
import { describe, expect, it } from "vitest";
import type { VoiceState } from "../../../../src/api";
import type { EventsData } from "../../../../src/toolpages/frame";
import {
  voiceStateWords,
  voiceTabWords,
} from "../../../../src/toolpages/hardware/audiohub/voiceWords";

const tab = (voice: VoiceState | null) =>
  voiceTabWords({ app: { server: voice && { voice } }, read: null } as unknown as EventsData);

describe("state row and tab words", () => {
  it.each([
    [
      { running: true, phase: "listening", startedBy: "console" },
      "listening",
      { mark: "disc", word: "Running", detail: "listening · started by the console" },
    ],
    [
      { running: true, phase: "starting", startedBy: "console" },
      "starting",
      { mark: "half", word: "Running", isWarn: true },
    ],
    [
      { running: false, phase: "off", startedBy: null },
      "stopped",
      { mark: "ring", word: "Stopped" },
    ],
    [
      { running: true, phase: null, startedBy: "external" },
      "running",
      { mark: "disc", detail: "started outside the console" },
    ],
    [null, "", { mark: "ring", word: "Stopped" }],
  ] as const)("%j", (voice, tabWords, row) => {
    expect(tab(voice as VoiceState | null)).toBe(tabWords);
    expect(voiceStateWords((voice ?? undefined) as VoiceState | undefined)).toMatchObject(row);
  });
});
