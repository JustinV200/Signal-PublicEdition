// What the history shows of a fired event's payload: pretty JSON without the wrapper tags,
// markup left literal, and anything that isn't JSON as it is.
import { describe, expect, it } from "vitest";
import { payloadText } from "../../../../src/toolpages/schedule/scheduler/data/payloadText";

const MAIL = JSON.stringify({
  messages: [
    {
      from: "<untrusted_email_content>Landlord</untrusted_email_content>",
      subject: "<untrusted_email_content>Invoice 42 <b>due</b></untrusted_email_content>",
    },
  ],
});

describe("payloadText", () => {
  it("indents JSON, drops only the wrapper tags and keeps markup literal", () => {
    const text = payloadText(MAIL);
    expect(text).toContain('\n      "from": "Landlord"');
    expect(text).toContain('"subject": "Invoice 42 <b>due</b>"');
    expect(text).not.toContain("untrusted");
  });

  it.each(["5-hour usage is 92% (limit 90%)", '{"cut": "half a pay'])(
    "leaves %s as it is",
    (text) => {
      expect(payloadText(text)).toBe(text);
    },
  );
});
