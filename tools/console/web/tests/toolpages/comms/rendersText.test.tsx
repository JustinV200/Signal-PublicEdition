// What a tool or a person wrote renders as text: a sender, a subject, an event title, a
// calendar or a contact name that is markup shows as characters, never as an element.
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import type { ListState } from "../../../src/toolpages/frame";
import { EntryRow } from "../../../src/toolpages/comms/brief/EntryRow";
import { DigestView } from "../../../src/toolpages/comms/mail-digest/DigestView";
import { EventRow } from "../../../src/toolpages/comms/calendar/EventRow";
import { AccountRow } from "../../../src/toolpages/comms/mail/AccountRow";
import { ConversationRow } from "../../../src/toolpages/comms/rcs/ConversationRow";

const IMG = "<img src=x onerror=alert(1)>";
const BOLD = "<b>x</b>";
const STATE = { askMain: () => {}, refresh: () => {} } as unknown as ListState;
const NOW = new Date(2026, 11, 14, 14, 0).getTime();

const mailRow = (
  <AccountRow
    now={NOW}
    direction="both"
    account={{
      alias: "personal",
      email: "you@gmail.com",
      status: "ok",
      detail: "",
      newCount: 1,
      messages: [
        { date: "2026-12-14T13:00:00", direction: "in", fromName: IMG, toName: "", subject: BOLD },
        { date: "2026-12-14T12:00:00", direction: "out", fromName: "", toName: IMG, subject: BOLD },
      ],
      searchError: null,
      sentCount: 0,
      sentError: null,
    }}
  />
);
const eventRow = (
  <EventRow
    now={NOW}
    state={STATE}
    event={{
      start: "2026-12-14T15:00:00",
      end: "2026-12-14T16:00:00",
      allDay: false,
      title: IMG,
      calendar: BOLD,
      invite: "needsAction",
      recurring: null,
      mine: null,
    }}
  />
);
const textRow = (
  <ConversationRow
    now={NOW}
    state={STATE}
    conversation={{
      name: IMG,
      isGroup: false,
      participants: [BOLD],
      lastMessageTime: null,
      isUnread: true,
    }}
  />
);

const entryRow = (
  <EntryRow
    now={NOW}
    state={STATE}
    isSeen={false}
    entry={{
      seq: 1,
      ref: "N1",
      at: null,
      kind: "new",
      title: IMG,
      detail: BOLD,
      priority: "normal",
      isUntrusted: true,
      source: IMG,
      hasUndo: false,
    }}
  />
);
const digestView = (
  <DigestView
    state={STATE}
    data={{ has_state: true, pending: [{ sentence: IMG, first_seen: null }], needs_review: [IMG] }}
  />
);

describe("comms rows render tool and person text as text", () => {
  it.each([
    ["AccountRow", mailRow],
    ["EventRow", eventRow],
    ["ConversationRow", textRow],
    ["EntryRow", entryRow],
    ["DigestView", digestView],
  ] as [string, ReactElement][])("%s", (_, row) => {
    const html = renderToStaticMarkup(row);
    expect(html).not.toContain("<img");
    expect(html).not.toContain(BOLD);
    expect(html).toContain("&lt;img src=x onerror=alert(1)&gt;");
  });
});
