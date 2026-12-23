// A private job's form says what is off and what leaves the PC, and its row says why it waits.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { parseTree } from "../../../../src/api/agents/parse";
import { AgentRow } from "../../../../src/agents/tree/AgentRow";
import { StartForm } from "../../../../src/shell/home/start/StartForm";
import { draftProblem } from "../../../../src/shell/home/start/startWords";

const DRAFT = { repo: "r", prompt: "p", name: "", kind: "code" as const };

const formHtml = (isPrivate: boolean) =>
  renderToStaticMarkup(
    <StartForm
      draft={{ ...DRAFT, isPrivate }}
      phase="form"
      repos={{ repos: [], error: "", isReading: false, reread: () => {} }}
      onEdit={() => {}}
      onStart={() => {}}
    />,
  );

describe("private jobs", () => {
  it("private form lists what is off", () => {
    const html = formHtml(true);
    for (const words of ["These stay off unless you tick them", "Shell.", "Web.", "Mail."])
      expect(html).toContain(words);
    expect(html).toContain("that device");
    expect(html).toContain("committed files");
    expect(html).not.toContain('checked=""');
    expect(html).not.toContain("start-kind");
    expect(formHtml(false)).not.toContain("These stay off");
    expect(draftProblem({ ...DRAFT, isPrivate: true })).toBe("Pick a local model.");
  });

  it("waiting reason shown", () => {
    const tree = parseTree({
      tree: {
        main: null,
        managers: [
          { id: "a", name: "A", is_private: true, waiting_for: "no local model is running" },
          { id: "b", name: "B", is_private: true, waiting_for: null },
          { id: "c", name: "C" },
        ],
      },
    });
    const rows = tree.managers.map((node) =>
      renderToStaticMarkup(<AgentRow node={node} isSelected={false} now={0} onPick={() => {}} />),
    );
    expect(rows[0]).toContain("Private, waiting: no local model is running.");
    expect(rows[1]).toContain("Private");
    expect(rows[1]).not.toContain("waiting");
    expect(rows[2]).not.toContain("Private");
    expect(tree.managers[2]).not.toHaveProperty("isPrivate");
  });
});
