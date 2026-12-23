// A private job's composer offers no skills and no prompt commands: the server refuses them,
// since they go through Main.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { Composer } from "../../../../src/shell/home/composer";
import type { CommandSource, ComposerTarget } from "../../../../src/shell/home/composer";
import { useHomeCommands } from "../../../../src/shell/home/composer/home/useHomeCommands";
import { StoreProvider } from "../../../../src/state";
import { ROWS } from "./fixture";

const shown = vi.hoisted(() => ({ isPrivate: false }));

vi.mock("../../../../src/shell/home/composer/home/useHomeTarget", async (load) => ({
  ...(await load<object>()),
  useHomeAgent: () => ({
    agent: { role: "manager", state: "idle", isPrivate: shown.isPrivate },
    label: "notes",
    agentId: "s-p",
  }),
}));
vi.mock("../../../../src/shell/home/composer/send/useCommandList", () => ({
  useCommandList: () => ({ rows: ROWS, status: "ready", error: null, reload: () => {} }),
}));

const render = (node: React.ReactNode) =>
  renderToStaticMarkup(<StoreProvider loginKey={null}>{node}</StoreProvider>);

/** The row kinds Home's two lists offer for the shown agent. */
function offeredKinds(): Set<string | undefined> {
  let source: CommandSource | undefined;
  function Probe() {
    source = useHomeCommands();
    return null;
  }
  render(<Probe />);
  const groups = [...source!.groups("skills", ""), ...source!.groups("slash", "")];
  return new Set(groups.flatMap((group) => group.items).map((item) => item.row?.kind));
}

describe("a private job's composer", () => {
  it("lists session commands only", () => {
    shown.isPrivate = false;
    expect(offeredKinds()).toContain("skill");
    shown.isPrivate = true;
    expect(offeredKinds()).toEqual(new Set(["session"]));
  });

  it("has no Skills button", () => {
    const target: ComposerTarget = {
      name: "notes",
      placeholder: "Message notes…",
      isWorking: false,
      offReason: null,
      draftKey: "private-test",
      send: () => ({ kind: "sent" }),
    };
    expect(render(<Composer target={target} />)).toContain("Skills <span");
    expect(render(<Composer target={{ ...target, isPrivate: true }} />)).not.toContain("Skills <");
  });
});
