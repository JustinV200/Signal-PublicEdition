// A history row's fired event: the title, and the payload as plain text (no element, no markup)
// in a native `<details>`; a cut payload says so, and no payload means the title alone.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { RunEvent as RunEventData } from "../../../../src/api/scheduler";
import { CUT_WORDS } from "../../../../src/toolpages/schedule/scheduler/data/payloadText";
import { RunEvent } from "../../../../src/toolpages/schedule/scheduler/list/RunEvent";

const PAYLOAD = JSON.stringify({
  messages: [
    {
      subject:
        "<untrusted_email_content>Invoice 42 for December <b>due</b></untrusted_email_content>",
      snippet: "<img src=x onerror=alert(1)> pay",
    },
  ],
});
const MAIL_EVENT: RunEventData = {
  title: "New mail from Landlord Co",
  payload: PAYLOAD,
  isCut: false,
};
const markupOf = (event: RunEventData) => renderToStaticMarkup(<RunEvent event={event} />);

describe("a run's event", () => {
  it("renders the payload as plain text", () => {
    const markup = markupOf(MAIL_EVENT);
    expect(markup).not.toContain("<img");
    expect(markup).not.toContain("<b>");
    expect(markup).toContain("&lt;b&gt;due&lt;/b&gt;");
    expect(markup).toContain("Invoice 42 for December");
    expect(markup).not.toContain("untrusted_email_content");
    expect(markup).toContain("What the event carried");
    expect(markup).not.toContain(CUT_WORDS);
    expect(markupOf({ ...MAIL_EVENT, isCut: true })).toContain(CUT_WORDS);
  });

  it("shows only the title when the event carried nothing", () => {
    const markup = markupOf({ ...MAIL_EVENT, payload: null });
    expect(markup).toContain("New mail from Landlord Co");
    expect(markup).not.toContain("<details");
  });
});
