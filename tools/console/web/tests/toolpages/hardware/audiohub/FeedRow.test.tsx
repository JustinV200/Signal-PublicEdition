// A feed row's text comes from the voice hub, so it renders as text; `heard` is quoted and an
// `error: ` note reads as an error row.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { FeedRow } from "../../../../src/toolpages/hardware/audiohub/FeedRow";

const row = (kind: "heard" | "said" | "note", text: string) =>
  renderToStaticMarkup(<FeedRow event={{ id: "1", kind, text, at: 0 }} live={false} />);

it("quotes heard, styles an error note and keeps every text as text", () => {
  expect(row("heard", "pause the music")).toContain("&quot;pause the music&quot;");
  const error = row("note", "error: PortAudioError: Error querying device -1");
  expect(error).toContain(">error<");
  expect(error).toContain("PortAudioError: Error querying device -1");
  expect(error).not.toContain("error: PortAudioError");
  const hostile = row("said", "<img src=x onerror=alert(1)>");
  expect(hostile).not.toContain("<img");
  expect(hostile).toContain("&lt;img src=x onerror=alert(1)&gt;");
});
