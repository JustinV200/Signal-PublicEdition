// The popover says each state in words, not by colour or shape alone.
import { createRef } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import {
  bestKey,
  skillsGroups,
  slashGroups,
} from "../../../../src/shell/home/composer/items/menuItems";
import type { MenuGroup, MenuKind } from "../../../../src/shell/home/composer/items/menuItems";
import { Popover } from "../../../../src/shell/home/composer/menu/Popover";
import type { PopoverProps } from "../../../../src/shell/home/composer/menu/Popover";
import { agentIn, ROWS } from "./fixture";

type Case = Partial<PopoverProps> & { groups: MenuGroup[]; kind: MenuKind };

function render(over: Case): string {
  const props: PopoverProps = {
    id: "pop",
    selected: bestKey(over.groups),
    status: "ready",
    error: null,
    query: "",
    rows: 8,
    moreCount: 0,
    listFocus: false,
    popRef: createRef(),
    listRef: createRef(),
    onPick: () => {},
    onRetry: () => {},
    onAllSkills: () => {},
    onListKey: () => {},
    ...over,
  };
  return renderToStaticMarkup(<Popover {...props} />);
}

const options = (html: string) => html.split('role="option"').slice(1);
const optionOf = (html: string, name: string) =>
  options(html).find((part) => part.includes(`>/${name}<`)) ?? "";

describe("Popover", () => {
  it("rows say their state in words", () => {
    const html = render({ kind: "slash", groups: slashGroups(ROWS, "", agentIn("idle"), "Main") });
    const stop = optionOf(html, "stop");
    expect(stop).toContain('aria-disabled="true"');
    expect(stop).toContain("· Main is idle, nothing to stop");
    expect(stop).not.toContain("▸");
    expect(options(html).find((part) => part.includes('aria-selected="true"'))).toContain("▸");
    expect(html.split("</svg>Yours<")).toHaveLength(2);
    // Tags end with their word (ids carry the folder path, so count the tag).
    expect(html.split("</svg>Signal<")).toHaveLength(2);
    expect(optionOf(html, "review")).not.toContain("</svg>");
  });

  it("skill rows hide their explanation behind a labelled toggle", () => {
    const skills = render({ kind: "skills", groups: skillsGroups(ROWS) });
    const rows = options(skills);
    expect(rows[0]).toContain('aria-expanded="false"');
    const target = /aria-controls="([^"]+)"/.exec(rows[0])?.[1] ?? "";
    expect(target).toMatch(/^pop-.+-summary$/);
    expect(rows[0]).toContain(`id="${target}"`);
    expect(rows[0]).toMatch(/hidden=""/);
    expect(rows[0]).toMatch(/aria-labelledby="pop-[^" ]+-text"/);
    // A duplicate-name skill's option name also includes its source tag.
    const tagged = rows.find((part) => part.includes("-tag"));
    expect(tagged).toMatch(/aria-labelledby="pop-[^" ]+-text pop-[^" ]+-tag"/);
    expect(skills.split("(from its description)")).toHaveLength(2);
    const slash = render({ kind: "slash", groups: slashGroups(ROWS, "", agentIn("idle"), "Main") });
    expect(slash).not.toContain("aria-expanded");
  });

  it("a group's note is a greyed option and replaces the empty line", () => {
    const groups = [{ title: "ROOM SKILLS", items: [], note: "No room skills in Secure rooms" }];
    const html = render({ kind: "slash", groups });
    expect(options(html)).toHaveLength(1);
    expect(options(html)[0]).toContain('aria-disabled="true"');
    expect(options(html)[0]).toContain("No room skills in Secure rooms");
    expect(html).not.toContain("Nothing matches");
  });

  it("a row that opens a review ends with its state words", () => {
    const [group] = slashGroups(ROWS, "code-review", agentIn("idle"), "Main");
    const act = { words: "Changed since you approved", run: () => {} };
    const groups = [{ ...group, items: group.items.map((item) => ({ ...item, act })) }];
    expect(render({ kind: "slash", groups })).toContain(
      ">Changed since you approved</span></span>",
    );
  });

  it.each([
    ["loading", { kind: "slash", status: "loading", groups: [] }, "reading skills and commands…"],
    [
      "error",
      { kind: "slash", status: "error", error: "daemon down", groups: [] },
      "Couldn&#x27;t read skills and commands: daemon down",
    ],
    ["retry", { kind: "slash", status: "error", error: "x", groups: [] }, "Try again"],
    [
      "no match",
      { kind: "slash", query: "zz", groups: [] },
      "Nothing matches &quot;/zz&quot;. Esc keeps your text.",
    ],
    ["skills", { kind: "skills", groups: skillsGroups(ROWS) }, "All skills…"],
    [
      "models, none",
      { kind: "models", query: "model ", groups: [] },
      "No model list: type a model name.",
    ],
    [
      "models, no match",
      { kind: "models", query: "model zz", status: "error", error: "x", groups: [] },
      "No model starts with &quot;zz&quot;. Enter sends it as typed.",
    ],
  ] as [string, Case, string][])("state line: %s", (_label, props, words) => {
    expect(render(props)).toContain(words);
  });
});
