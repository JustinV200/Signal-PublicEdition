// The joining pane's screens: each stage says what the daemon said and has a way out.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { JoinStage, JoinState, Person } from "../../../../../src/api/rooms";
import { afterCancel } from "../../../../../src/toolpages/comms/rooms/join/cancel/afterCancel";
import { paneView } from "../../../../../src/toolpages/comms/rooms/join/paneView";
import type { PaneFacts } from "../../../../../src/toolpages/comms/rooms/join/paneView";
import { StageView } from "../../../../../src/toolpages/comms/rooms/join/StageView";
import type { StageProps } from "../../../../../src/toolpages/comms/rooms/join/StageView";
import { noticeOf } from "../../../../../src/toolpages/comms/rooms/join/SummaryStep";

const PRIYA = { key: "k", keyShort: "7F3A", name: "Priya", label: "new" } as Person;

const joinAt = (stage: JoinStage, over: Partial<JoinState> = {}): JoinState => ({
  room: "r",
  name: "Lab",
  stage,
  ready: true,
  votes: null,
  newMembers: [],
  deniedBy: null,
  text: "",
  ...over,
});

const facts = (over: Partial<PaneFacts>): PaneFacts => ({
  join: null,
  error: null,
  isLooking: false,
  askedCancel: false,
  ...over,
});

const stage = (kind: StageProps["kind"], over: Partial<StageProps> = {}) => {
  const on = {
    retry: () => {},
    cancel: () => {},
    close: () => {},
    lookAgain: () => {},
    leaveRoom: () => {},
    openRoom: () => {},
  };
  return renderToStaticMarkup(
    <StageView
      kind={kind}
      join={null}
      name="Lab"
      why=""
      wasWithdrawn={false}
      isCancelling={false}
      on={on}
      {...over}
    />,
  );
};

describe("joining", () => {
  const gone = { code: "no_room", error: "", fix: "", command: "" };
  it.each<[string, Partial<PaneFacts>, string]>([
    ["no_room wins over a stale state", { join: joinAt("requested"), error: gone }, "gone"],
    ["a re-confirm is a summary", { join: joinAt("confirm_again") }, "summary"],
    ["cancelled", { join: joinAt("withdrawn") }, "withdrawn"],
    ["looking again", { join: joinAt("withdrawn"), isLooking: true }, "summary"],
    ["let in after a cancel", { join: joinAt("joined"), askedCancel: true }, "letIn"],
    ["removed", { join: joinAt("removed") }, "removed"],
    ["a stage nobody knows", { join: joinAt("unknown") }, "unknown"],
  ])("%s", (_, over, kind) => {
    expect(paneView(facts(over))).toBe(kind);
  });

  it.each<[StageProps["kind"], Partial<StageProps>, string[]]>([
    [
      "removed",
      { join: joinAt("removed", { text: "You're in this room on another device now." }) },
      ["on another device now", "Close"],
    ],
    ["ended", {}, ["This room has ended.", "Close"]],
    ["denied", { join: joinAt("denied", { deniedBy: PRIYA }) }, ["denied the request", "7F3A"]],
    ["denied", { join: joinAt("denied") }, ["Your request was denied"]],
    ["withdrawn", {}, ["Look at the room again", "Close"]],
    ["left", { wasWithdrawn: true }, ["so this PC left Lab", "Close"]],
    ["failed", { why: "no daemon" }, ["no daemon", "Try again", "Cancel"]],
    ["letIn", {}, ["Leave room", "Open room"]],
  ])("%s says so and leads out", (kind, over, words) => {
    const html = stage(kind, over).replaceAll("&#x27;", "'");
    for (const word of words) expect(html).toContain(word);
  });

  it.each<StageProps["kind"]>(["reading", "failed", "unknown"])(
    "%s can be left without withdrawing the request",
    (kind) => {
      const html = stage(kind);
      expect(html).toContain(">Cancel request<");
      expect(html).toContain(">Close<");
    },
  );

  it("names who is new, key first, else says the room changed", () => {
    const named = renderToStaticMarkup(
      noticeOf(joinAt("confirm_again", { newMembers: [PRIYA] }), false),
    );
    expect(named).toMatch(/7F3A .*Priya.*\(new to you\)/);
    expect(named).not.toContain("The room changed");
    const empty = renderToStaticMarkup(noticeOf(joinAt("confirm_again"), true));
    expect(empty.match(/The room changed/g)).toHaveLength(1);
  });

  it.each([
    [{ outcome: "forgotten" as const }, "close"],
    [{ outcome: "left" as const }, "close"],
    [{ outcome: "withdrawn" as const }, "stay"],
    [{ outcome: null }, "stay"],
    // Refused, timed out or never answered.
    [null, "stay"],
  ])("a cancel answered %o: %s", (reply, then) => {
    expect(afterCancel(reply)).toBe(then);
  });
});
