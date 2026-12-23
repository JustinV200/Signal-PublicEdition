// An events page's failed view read says `Not updating` in the sheet's header (A3-05).
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { partError } from "../../../src/api";
import type { AnyToolPage } from "../../../src/toolpages";
import { ViewSheet } from "../../../src/toolpages/frame/sheet/ViewSheet";

const PAGE = {
  tool: "sessions",
  name: "Sessions",
  title: "Managers",
  tabWords: () => "",
  View: () => null,
  empty: { label: "Nothing yet", line: "No managers." },
  refresh: "events",
} as unknown as AnyToolPage;

describe("ViewSheet on an events page", () => {
  it.each([
    [partError("the sessions daemon isn't answering"), "Not updating: the sessions daemon", true],
    [null, "live", false],
  ])("read error %o", (error, words, isNotUpdating) => {
    const html = renderToStaticMarkup(
      <ViewSheet
        page={PAGE}
        tool="sessions"
        data={null}
        view={{ data: null, error, at: null }}
        now={0}
        refresh={() => {}}
        askMain={() => {}}
        onCheckAgain={() => {}}
        head={null}
        setSheetHead={() => {}}
      />,
    );
    expect(html).toContain(words);
    expect(html.includes("Not updating")).toBe(isNotUpdating);
  });
});
