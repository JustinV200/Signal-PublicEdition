// A page read's parts are parsed one by one: a good part keeps its shape, a
// failed part keeps the server's words, fix and command, and a malformed part
// becomes a failed part with plain words, never a throw.
import { describe, expect, it } from "vitest";
import { parsePageRead } from "../../../src/api";
import { parseChoiceList, parsePageSettings } from "../../../src/api/toolpages/parse";

const ROW = { id: "usage", name: "Usage tracker", state: "active", wired: true, active: true };

describe("parsePageRead", () => {
  it("parses good parts, keeps a failed part's fix and command, and survives a malformed part", () => {
    const read = parsePageRead({
      tool: "usage",
      status: {
        ok: true,
        data: {
          row: ROW,
          checked_at: "2026-12-15T14:00:00Z",
          mcp: [],
          hooks: ["SubagentStart"],
          log: "tools/usage/.state/errors.log",
          autostart: {
            name: "Signal usage",
            state: "on",
            when: { kind: "daily", times: ["07:00"] },
          },
        },
      },
      settings: {
        ok: true,
        data: [{ id: "a", file: "x.toml", default: 3, value: 4, type: "int", level: "basic" }],
      },
      view: { ok: false, error: "usage.json couldn't be read", fix: "fix it", command: "cmd" },
      advanced: "not a part",
    });
    expect(read.status).toMatchObject({
      ok: true,
      data: {
        row: { id: "usage", wired: true },
        hooks: ["SubagentStart"],
        stateFolder: null,
        log: "tools/usage/.state/errors.log",
        autostart: { when: { kind: "daily", times: ["07:00"], minutes: null } },
      },
    });
    expect(read.settings).toMatchObject({
      ok: true,
      data: [{ id: "a", file: "x.toml", default: 3 }],
    });
    expect(read.view).toEqual({
      ok: false,
      error: { error: "usage.json couldn't be read", fix: "fix it", command: "cmd" },
    });
    expect(read.advanced).toMatchObject({ ok: false });
    expect("activity" in read).toBe(false);
  });
});

describe("settings Select data", () => {
  it("carries choices, choicesFrom and unit on a setting row", () => {
    const [row] = parsePageSettings([
      {
        id: "tts.voice",
        file: "a.toml",
        type: "str",
        choices: ["a", 3, "b"],
        choices_from: "audiohub/voices",
        empty_label: "none",
        unit: "%",
      },
    ]);
    expect(row).toMatchObject({
      choices: ["a", "b"],
      choicesFrom: "audiohub/voices",
      emptyLabel: "none",
      unit: "%",
    });
    const [plain] = parsePageSettings([{ id: "x", file: "a.toml", type: "str" }]);
    expect(plain).toMatchObject({ choices: null, choicesFrom: null, emptyLabel: "", unit: "" });
  });

  it("keeps a live list's good options and defaults the missing words", () => {
    const list = parseChoiceList({
      options: [{ value: "bm_george", label: "George", group: "British" }, { value: 4 }, "x"],
    });
    expect(list).toEqual({
      options: [{ value: "bm_george", label: "George", group: "British" }],
      missing: "not available",
      empty: "",
    });
    expect(() => parseChoiceList({ nope: 1 })).toThrow();
  });
});
