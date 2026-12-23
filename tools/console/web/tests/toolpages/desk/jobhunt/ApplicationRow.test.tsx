// A row's words come from a CSV the runner wrote after reading job pages: they render as text,
// and the posting is a link only when its address is http(s).
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ApplicationRow } from "../../../../src/toolpages/desk/jobhunt/ApplicationRow";
import type { Application } from "../../../../src/toolpages/desk/jobhunt/parse";

const row = (url: string | null, notes = "ok"): Application => ({
  date: "2026-12-15",
  company: "Stripe",
  title: "Engineer",
  location: "Remote",
  url,
  ats: "greenhouse",
  status: "applied",
  notes,
});
const html = (application: Application) =>
  renderToStaticMarkup(<ApplicationRow row={application} today="2026-12-15" />);

describe("ApplicationRow", () => {
  it("renders tool text as text and links only http(s) postings", () => {
    expect(html(row(null, "<img src=x onerror=alert(1)>"))).not.toContain("<img");
    expect(html(row("javascript:alert(1)"))).not.toContain("<a ");
    const linked = html(row("https://jobs.example/1"));
    expect(linked).toContain('href="https://jobs.example/1"');
    expect(linked).toContain('rel="noopener noreferrer"');
    expect(linked).toContain('target="_blank"');
  });
});
