// A named manager's row words, and the parse of the list behind them.
import { describe, expect, it } from "vitest";
import { parseNamedManagers } from "../../../../src/api";
import type { AgentNode, NamedManager } from "../../../../src/api";
import { catalog, model, source } from "../../../models/settings/fixtures";
import {
  countWords,
  deleteQuestion,
  folderName,
  folderWords,
  nowOnWords,
  startsOnWords,
} from "../../../../src/settings/sections/named/words";

const manager: NamedManager = {
  id: "0a1b2c3d",
  name: "Jobs",
  model: "opus",
  repo: null,
  instructions: "",
};
const node = (model: string | null, modelLabel: string | null) =>
  ({ model, modelLabel }) as AgentNode;

describe("named manager words", () => {
  it("says the model it starts on, and the one it is on only when they differ", () => {
    expect(startsOnWords("opus", null, null)).toBe("Starts on opus");
    expect(startsOnWords(null, null, null)).toBe("Starts on the usual model for managers");
    expect(nowOnWords(manager, null)).toBeNull();
    expect(nowOnWords(manager, node("opus", "Opus"))).toBeNull();
    expect(nowOnWords(manager, node("sonnet", "Sonnet"))).toBe("Now on Sonnet");
  });

  it("says why a model the form's list lacks is not on offer", () => {
    const up = catalog(source("claude"), source("local"));
    const down = catalog(source("claude"), source("local", { server: null, models: [] }));
    expect(startsOnWords("opus", up, "haiku")).toBe("Starts on opus (above the ceiling)");
    expect(startsOnWords("local/qwen", up, "haiku")).toBe("Starts on qwen, local");
    expect(startsOnWords("local/gone", up, null)).toBe("Starts on local/gone (not found)");
    expect(startsOnWords("local/gone", down, null)).toBe(
      "Starts on local/gone (local server not running)",
    );
    expect(model("x").ref).toBe("x");
  });

  it("does not state a folder as fact for a manager that was opened", () => {
    expect(folderWords("C:\\code\\webshop", false)).toBe("Folder: webshop");
    expect(folderWords(null, false)).toBe("Signal's own folder");
    expect(folderWords("C:\\code\\webshop", true)).toBe("Folder when next opened: webshop");
  });

  it("says what delete takes, and leaves out Home for one never opened", () => {
    expect(deleteQuestion("Shop", false)).toBe(
      "Delete Shop? The setup and its instructions are gone for good.",
    );
    expect(deleteQuestion("Shop", true)).toContain("Its chat stays on Home");
  });

  it("names the folder and counts a long text", () => {
    expect(folderName(null)).toBe("Signal's own folder");
    expect(folderName("C:\\code\\site\\")).toBe("site");
    expect(countWords("short")).toBeNull();
    expect(countWords("x".repeat(8001))).toEqual({
      words: "8001 of 8000 characters: 1 too many.",
      isOver: true,
    });
  });

  it("reads the list, and refuses one with a row it doesn't know", () => {
    const list = parseNamedManagers({
      managers: [manager],
      isUnreadable: false,
      hasLastGood: true,
    });
    expect(list).toEqual({ managers: [manager], isUnreadable: false, hasLastGood: true });
    expect(() => parseNamedManagers({ managers: [{ name: "no id" }] })).toThrow();
  });
});
