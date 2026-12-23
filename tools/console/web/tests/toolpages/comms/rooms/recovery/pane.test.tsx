// Which code the recovery pane shows, and what it says when there is none.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import {
  codeAfterRead,
  firstStep,
  type HeadSays,
} from "../../../../../src/toolpages/comms/rooms/recovery/held";
import { NoCode } from "../../../../../src/toolpages/comms/rooms/recovery/RecoveryPane";
import { KeepAdvice, tellSaved } from "../../../../../src/toolpages/comms/rooms/recovery/SaveCode";

const HELD = { room: "a", name: "A", code: "HELD" };

describe("the recovery pane", () => {
  it.each<[boolean, HeadSays, string]>([
    [false, "pending", "read"],
    [false, "none", "read"],
    [true, "pending", "wait"],
    [true, "waiting", "read"],
    [true, "none", "held"],
    [true, "unread", "held"],
  ])("held %s with the head %s: %s", (isHeld, head, step) => {
    expect(firstStep(isHeld, head)).toBe(step);
  });

  it.each([
    [{ code: "NEW", key: "k" }, HELD, { code: "NEW", key: "k" }],
    [null, HELD, { code: "HELD", key: null }],
    [null, null, null],
  ])("after a read of %o", (read, held, shown) => {
    expect(codeAfterRead(read, held)).toEqual(shown);
  });

  it.each<[string | null, string[]]>([
    ["k", ["k"]],
    // Today's daemon gives no key: there is nothing to tell it.
    [null, []],
  ])("Done with key %s sends %o", async (key, expected) => {
    const sent: string[] = [];
    await tellSaved(key, async (used) => sent.push(used));
    expect(sent).toEqual(expected);
  });

  it("warns that a code with no key exists only in this window", () => {
    const advice = (isOnlyHere: boolean) =>
      renderToStaticMarkup(<KeepAdvice isOnlyHere={isOnlyHere} />);
    expect(advice(true)).toContain("Only this window has it");
    expect(advice(false)).not.toContain("Only this window has it");
    expect(advice(false)).toContain("show it again after Done");
  });

  it("never says a code is gone for good, and always has a way out", () => {
    const none = renderToStaticMarkup(<NoCode view={{ kind: "none" }} onRetry={() => {}} />);
    expect(none).toContain("No recovery code is waiting.");
    expect(none).toContain("Close");
    const failed = renderToStaticMarkup(
      <NoCode view={{ kind: "failed", why: "no daemon" }} onRetry={() => {}} />,
    );
    expect(failed).toContain("Couldn&#x27;t check");
    expect(failed).not.toContain("No recovery code is waiting");
    expect(failed).toContain("Try again");
  });
});
