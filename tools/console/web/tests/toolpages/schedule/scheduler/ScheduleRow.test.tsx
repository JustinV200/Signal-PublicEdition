// A row's text comes from items, agents and tools, so it renders as text; and while writes are
// off only the Scheduler and agent write buttons go dark, each with the check's words.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ScheduleRow } from "../../../../src/toolpages/schedule/scheduler/list/ScheduleRow";
import type { Nav } from "../../../../src/toolpages/schedule/scheduler/list/hooks/useNav";
import type { RowActions } from "../../../../src/toolpages/schedule/scheduler/list/hooks/useRowActions";
import type { ScheduleRow as Row } from "../../../../src/toolpages/schedule/scheduler/data/types";
import { ITEM, NOW, V2_ROWS, makeRow } from "./fixture";

const ACTIONS: RowActions = {
  pending: new Map(),
  failed: new Map(),
  queued: new Map(),
  act: async () => {},
  actAll: async () => {},
};
const NAV: Nav = { openAgent: () => {}, openBrief: () => {}, openSettings: () => {} };
const WORDS = "installed, daemon not running";

function html(row: Row, writesOff?: string): string {
  return renderToStaticMarkup(
    <ScheduleRow
      row={row}
      now={NOW}
      nameOf={(id) => id}
      actions={ACTIONS}
      nav={NAV}
      onEdit={() => {}}
      isPinned={false}
      writesOff={writesOff}
      platform="windows"
    />,
  );
}

/** The `<button ...>label` tag text for a label, to read its attributes. */
function button(markup: string, label: string): string {
  const tag = new RegExp(`<button[^>]*>${label}(?:<|$)`).exec(markup)?.[0];
  if (!tag) throw new Error(`no ${label} button in the row`);
  return tag;
}

describe("a schedule row", () => {
  it("renders hostile text as text", () => {
    const markup = html(
      makeRow({
        name: "<img src=x onerror=alert(1)>",
        lastRun: { at: NOW.toISOString(), result: "failed", reason: "<b>bad</b>", link: null },
      }),
    );
    expect(markup).not.toContain("<img");
    expect(markup).not.toContain("<b>");
    expect(markup).toContain("&lt;img src=x onerror=alert(1)&gt;");
    expect(markup).toContain("&lt;b&gt;bad&lt;/b&gt;");
  });

  it("turns writes off only for Scheduler and wait writes, with the check's words", () => {
    const scheduler = html(makeRow(), WORDS);
    for (const label of ["Run now", "Pause", "Edit", "Delete"]) {
      expect(button(scheduler, label)).toContain("disabled");
      expect(button(scheduler, label)).toContain(`title="${WORDS}"`);
    }
    expect(button(scheduler, "History")).not.toContain("disabled");

    const wait = html(
      makeRow({ source: "agent", key: "wait:w-0a1b2c3d", agent: "mgr-jobs" }),
      WORDS,
    );
    expect(button(wait, "Cancel")).toContain("disabled");
    expect(button(wait, "Open in Home")).not.toContain("disabled");

    const tool = html(makeRow({ source: "tool", key: "tool:sleepmode:wake", item: null }), WORDS);
    expect(button(tool, "Run now")).not.toContain("disabled");
  });

  it("offers Edit on a mail + notify item, and says why not on a message_agent one", () => {
    const withItem = (trigger: Record<string, unknown>, action: Record<string, unknown>) =>
      html(makeRow({ item: { ...ITEM, trigger, action } }));
    const mail = { kind: "mail", account: "personal", query: "invoice" };
    const edit = withItem(mail, { kind: "notify", channels: ["phone"], text: "x" });
    expect(button(edit, "Edit")).not.toContain("disabled");
    const message = withItem(mail, { kind: "message_agent", agent: "main", text: "x" });
    expect(button(message, "Edit")).toContain("this schedule&#x27;s trigger or action can&#x27;t");
  });

  // [row, buttons that are on, [off button, its exact reason words] ...]
  it.each([
    ["time wait", V2_ROWS.waitTime, ["Edit", "Cancel"], []],
    ["event wait: Edit stays on", V2_ROWS.waitEvent, ["Edit", "Cancel"], []],
    [
      "ended wait",
      V2_ROWS.waitEnded,
      ["Cancel"],
      [["Edit", "it has fired or ended; ask the agent to wait again"]],
    ],
    [
      "tool time",
      V2_ROWS.toolDay,
      ["Run now", "Pause", "Edit"],
      [["Remove", "the desk&#x27;s open timer is built in"]],
    ],
    [
      "tool v1",
      V2_ROWS.toolV1,
      ["Run now"],
      [
        ["Pause", "Old doesn&#x27;t offer this yet"],
        ["Edit", "Old doesn&#x27;t offer this yet"],
        ["Remove", "Old doesn&#x27;t offer this yet"],
      ],
    ],
    [
      "sleepmode datetime",
      V2_ROWS.toolDatetime,
      ["Run now", "Edit", "Remove"],
      [["Pause", "a wake can&#x27;t be paused; remove it instead"]],
    ],
    ["setup daily", V2_ROWS.setupDaily, ["Pause", "Edit", "Remove"], []],
    ["setup interval", V2_ROWS.setupInterval, ["Pause", "Edit", "Remove"], []],
    [
      "setup logon (paused)",
      V2_ROWS.setupLogon,
      ["Resume", "Remove"],
      [["Edit", "it starts at login, so there&#x27;s no time to change"]],
    ],
    [
      "setup protected",
      V2_ROWS.setupProtected,
      ["Edit"],
      [
        ["Pause", "the console must stay on"],
        ["Remove", "the console must stay on"],
      ],
    ],
    [
      "setup missing",
      V2_ROWS.setupMissing,
      ["Set up again"],
      [
        ["Edit", "it isn&#x27;t set up; Set up again adds it back"],
        ["Remove", "it isn&#x27;t set up; Set up again adds it back"],
      ],
    ],
  ] as const)("%s: which buttons are on, and the words of each that is off", (_n, row, on, off) => {
    const markup = html(row);
    expect(markup).not.toContain("offers no actions");
    for (const label of on) expect(button(markup, label)).not.toContain("disabled");
    for (const [label, words] of off) {
      expect(button(markup, label)).toContain("disabled");
      expect(button(markup, label)).toContain(`title="${words}"`);
    }
  });

  it("explains an ended row's Run now", () => {
    const ended = html(makeRow({ state: "ended", nextRun: null }));
    expect(button(ended, "Run now")).toContain("it has ended: edit its limits to run it again");
  });
});
