// Settings > Models' presses, without a DOM: state cells are kept between renders, and the
// buttons' and radios' handlers are called by hand.
import type { ReactElement, ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RequestError } from "../../../src/api";
import type { PinState } from "../../../src/api";
import { ModelTableRow } from "../../../src/models/settings/models/ModelTableRow";
import { PinPart } from "../../../src/models/settings/models/PinPart";
import { TierForm } from "../../../src/models/settings/models/TierForm";
import { UsageCap } from "../../../src/models/settings/advanced/UsageCap";
import { LocalAddress } from "../../../src/models/settings/sources/LocalAddress";
import { SourceRows } from "../../../src/models/settings/sources/SourceRows";
import { StylePicker } from "../../../src/models/settings/StylePicker";
import { useCatalog } from "../../../src/models/settings/useCatalog";
import { catalog, list, model, settings } from "./fixtures";

const page = vi.hoisted(() => ({
  cells: [] as unknown[],
  at: 0,
  presses: new Map<string, () => void>(),
  sent: [] as unknown[],
  /** What the next requests answer. */
  check: async (): Promise<unknown> => undefined,
  rank: async (): Promise<unknown> => undefined,
  read: async (): Promise<unknown> => undefined,
}));
vi.mock("react", async (original) => {
  const real = await original<Record<string, unknown>>();
  const useState = (first: unknown) => {
    const at = page.at++;
    if (at >= page.cells.length)
      page.cells[at] = typeof first === "function" ? (first as () => unknown)() : first;
    const set = (next: unknown) =>
      (page.cells[at] =
        typeof next === "function" ? (next as (last: unknown) => unknown)(page.cells[at]) : next);
    return [page.cells[at], set];
  };
  return { ...real, useState };
});
vi.mock("../../../src/api", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  checkLocal: (url: string) => (page.sent.push(url), page.check()),
  saveRanking: (change: unknown) => (page.sent.push(change), page.rank()),
  getCatalog: (isFresh: boolean) => (page.sent.push(isFresh), page.read()),
  pinModel: async () => {
    throw new Error("The file was checked again since you looked.");
  },
}));
vi.mock("../../../src/state", () => ({
  useStore: () => ({ dispatch: () => {}, state: { agents: { tree: null } } }),
}));
vi.mock("../../../src/models/settings/useSave", () => ({
  failureWords: (failure: Error) => failure.message.replace(/\.$/, ""),
  useSave: () => ({
    run: async (action: () => unknown) => {
      try {
        await action();
        return true;
      } catch {
        return false;
      }
    },
    problem: null,
    isSaving: false,
  }),
}));
vi.mock("../../../src/ui", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  Button: (props: { children: ReactNode; onClick: () => void }) => {
    page.presses.set(String(props.children), props.onClick);
    return <button>{props.children}</button>;
  },
}));

const draw = (element: ReactElement) => {
  page.at = 0;
  return renderToStaticMarkup(element);
};

/** The `onChange` of the input with `value`, in an element tree of plain tags. */
function changeOf(node: unknown, value: string): (() => void) | null {
  if (Array.isArray(node)) return node.map((child) => changeOf(child, value)).find(Boolean) ?? null;
  const props = (node as ReactElement<Record<string, unknown>> | null)?.props;
  if (!props) return null;
  if (props.value === value && props.onChange) return props.onChange as () => void;
  return changeOf(props.children, value);
}

/** Lets a press finish its requests. */
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("Settings > Models presses", () => {
  beforeEach(() => {
    page.cells = [];
    page.sent = [];
    page.presses.clear();
    page.check = page.rank = page.read = async () => undefined;
  });

  it("picks a style", () => {
    const save = vi.fn(async () => {});

    changeOf(StylePicker({ style: "balanced", save }), "saver")?.();

    expect(save).toHaveBeenCalledWith("style", "saver");
  });

  it("quick choice fills the field and asks nothing", () => {
    const save = vi.fn(async () => {});
    const form = (
      <LocalAddress url="http://127.0.0.1:11434" save={save} offReason={null} onSaved={() => {}} />
    );
    draw(form);
    page.presses.get("Change address")?.();
    draw(form);

    page.presses.get("LM Studio, 127.0.0.1:1234")?.();

    expect(draw(form)).toContain('value="http://127.0.0.1:1234"');
    expect(page.sent).toEqual([]);
    expect(save).not.toHaveBeenCalled();
  });

  it("confirm sends the row id, not the alias", () => {
    const opus = model("opus", {
      tier: 2,
      isAgentRanked: true,
      rankedAs: "claude-opus-5-6",
      reason: "carried over",
    });
    const none = async () => {};
    const read = async () => true;
    draw(
      <ModelTableRow
        model={opus}
        source="claude"
        canConfirm
        reload={read}
        refresh={read}
        variant={null}
        normalName={null}
        save={none}
      />,
    );

    page.presses.get("Confirm tier")?.();

    expect(page.sent).toEqual([
      { model: "claude-opus-5-6", confirm: true, was: { tier: 2, reason: "carried over" } },
    ]);
  });

  it("reads the file's state again after a refused pin press", async () => {
    const refresh = vi.fn(async () => true);
    const pin = { state: "pinned", pinnedOn: "2027-01-22", normal: null } as PinState;
    const part = model("local/qwen-abliterated", { isAbliterated: true, pin });
    draw(<PinPart model={part} pin={pin} normalName={null} refresh={refresh} />);

    page.presses.get("Unpin")?.();
    await settle();

    expect(refresh).toHaveBeenCalledOnce();
  });

  it("no tier says it leaves the ranking", () => {
    const ranked = model("local/qwen", { tier: 5, rankedAs: "qwen", reason: "a guess" });
    const form = <TierForm model={ranked} onClose={() => {}} reload={async () => true} />;
    expect(draw(form)).not.toContain("takes it out of the ranking");

    page.cells[0] = "none";

    const html = draw(form);
    expect(html).toContain("Saving this takes it out of the ranking.");
    expect(html).not.toContain("Reason</label>");
    page.presses.get("Save tier")?.();
    expect(page.sent).toEqual([
      { model: "qwen", tier: null, reason: "a guess", was: { tier: 5, reason: "a guess" } },
    ]);
  });

  it("a changed row is shown before a second Save replaces it", async () => {
    const form = (tier: number, reason: string) => (
      <TierForm
        model={model("local/qwen", { tier, rankedAs: "qwen", reason })}
        onClose={() => {}}
        reload={async () => true}
      />
    );
    draw(form(5, "a guess"));
    page.rank = async () => {
      throw new RequestError("That row changed. Here's the current one.", null, 409);
    };
    page.presses.get("Save tier")?.();
    await settle();

    expect(draw(form(3, "by hand"))).toContain(
      "It&#x27;s now Tier 3, reason: &quot;by hand&quot;.",
    );
    page.presses.get("Save tier")?.();
    expect(page.sent.at(-1)).toMatchObject({ tier: 5, was: { tier: 3, reason: "by hand" } });
  });

  it.each(["Cancel", "typing"])("%s drops a running check, so nothing is saved", async (leave) => {
    const save = vi.fn(async () => {});
    const form = (
      <LocalAddress url="http://127.0.0.1:1" save={save} offReason={null} onSaved={() => {}} />
    );
    let answer: (reply: unknown) => void = () => {};
    page.check = () => new Promise((resolve) => (answer = resolve));
    draw(form);
    page.presses.get("Change address")?.();
    draw(form);

    page.presses.get("Check and save")?.();
    page.presses.get(leave === "Cancel" ? "Cancel" : "Ollama, 127.0.0.1:11434")?.();
    answer({ state: "answers", words: "It answers." });
    await settle();

    expect(save).not.toHaveBeenCalled();
    expect(draw(form)).not.toContain("Saved.");
  });

  it("reads the list afresh after an address is saved", async () => {
    const reload = vi.fn(async () => true);
    const found = { ...list(catalog()), reload };
    const rows = <SourceRows settings={settings()} list={found} save={async () => {}} />;
    page.check = async () => ({ state: "answers", words: "It answers." });
    draw(rows);
    page.presses.get("Change address")?.();
    draw(rows);

    page.presses.get("Check and save")?.();
    await settle();

    expect(reload).toHaveBeenCalledWith(true);
  });

  it("keeps the last list when a read fails, and stays fresh until answered", async () => {
    let shown!: ReturnType<typeof useCatalog>;
    const Probe = () => {
      shown = useCatalog("key");
      return null;
    };
    page.read = async () => catalog();
    draw(<Probe />);
    await shown.reload();
    page.read = async () => {
      throw new Error("not answering");
    };
    draw(<Probe />);
    expect(await shown.reload()).toBe(false);

    draw(<Probe />);
    expect([shown.catalog, shown.error]).toEqual([catalog(), "not answering"]);
    page.sent = [];
    page.read = () => new Promise(() => {});
    void shown.reload(true);
    void shown.reload();
    expect(page.sent).toEqual([true, true]);
  });

  it("the percent field follows the stored cap after a save", async () => {
    const save = vi.fn(async () => {});
    draw(<UsageCap cap={35} save={save} />);
    page.cells[1] = "50";
    draw(<UsageCap cap={35} save={save} />);

    page.presses.get("Save")?.();
    await settle();

    expect(save).toHaveBeenCalledWith("usage_cap", 50);
    expect(draw(<UsageCap cap={60} save={save} />)).toContain('value="60"');
  });
});
