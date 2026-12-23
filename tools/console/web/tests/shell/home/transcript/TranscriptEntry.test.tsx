// Transcript entries show the subagent's text as text, never as HTML, and only a finished
// subagent's last words are the final report.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { TranscriptEntry } from "../../../../src/shell/home/transcript/TranscriptEntry";

const hostile = "<img src=x onerror=alert(1)><script>alert(1)</script>";

describe("TranscriptEntry", () => {
  it("renders tool output as text, never HTML", () => {
    const html = renderToStaticMarkup(
      <ol>
        <TranscriptEntry
          entry={{
            kind: "tool_result",
            toolUseId: "u",
            text: hostile,
            isError: true,
            at: "",
            offset: 1,
          }}
        />
        <TranscriptEntry entry={{ kind: "text", text: hostile, at: "", offset: 2 }} />
        <TranscriptEntry
          entry={{
            kind: "tool_call",
            name: "Bash",
            toolUseId: "u",
            input: hostile,
            at: "",
            offset: 3,
          }}
        />
      </ol>,
    );
    expect(html).not.toMatch(/<img|<script/);
    expect(html.split("&lt;img src=x onerror=alert(1)&gt;")).toHaveLength(4);
    expect(html).toContain("Result · error · 1 line");
  });

  it("labels the last words Final report only when told it is the final report", () => {
    const entry = { kind: "text" as const, text: "done", at: "", offset: 1 };
    expect(renderToStaticMarkup(<TranscriptEntry entry={entry} />)).toContain("Said");
    expect(renderToStaticMarkup(<TranscriptEntry entry={entry} isFinalReport />)).toContain(
      "Final report",
    );
  });
});
