// Folding, mentions, times and the formatting budget behind other people's lines.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { newFormatBudget, saidWhen, SaidRun } from "../../../src/rooms/said";
import { foldAt, mentionParts, spend } from "../../../src/rooms/said/words";
import { BASE, NOW } from "./hostile";

describe("foldAt", () => {
  it.each<[string, string, number | null]>([
    ["short text", "hello", null],
    ["40 line breaks", "a\n".repeat(40), null],
    ["more lines", "a\n".repeat(60), 81],
    ["a long line", "x".repeat(5000), 4000],
    ["an emoji at the cut", `${"x".repeat(3999)}😀tail`, 3999],
  ])("cuts %s", (_, text, at) => {
    expect(foldAt(text)).toBe(at);
  });
});

describe("mentionParts", () => {
  it.each<[string, string, string[]]>([
    ["your name, any case, before a full stop", "hi @Sam.", ["@Sam"]],
    ["a joiner inside", "@Sa\u200Cm", ["@Sa\u200Cm"]],
    ["a longer name", "@Sam\u200Cx", []],
    ["an address", "a\u200C@Sam", []],
    ["someone else", "@Ali", []],
    ["no name, not even a shorter one, before a loose mark", "@Sam\u0301", []],
  ])("finds %s", (_, text, mentions) => {
    const parts = mentionParts(text, ["sam", "sa"]);
    expect(parts.filter((part) => part.isMention).map((part) => part.text)).toEqual(mentions);
    expect(parts.map((part) => part.text).join("")).toBe(text);
  });
});

describe("saidWhen", () => {
  it.each<[string, string]>([
    ["", "time unknown"],
    ["soon", "time unknown"],
    ["2026-12-22T16:00:00", "16:00"],
    ["2026-12-21T14:02:00", "Mon 14:02"],
    ["2026-12-23T14:02:00", "23 Dec, 14:02"],
    ["2026-12-01T14:02:00", "1 Dec"],
    ["2025-01-03T14:02:00", "3 Jan 2025"],
    ["9999-01-03T14:02:00", "3 Jan 9999, 14:02"],
  ])("words %j", (at, words) => {
    expect(saidWhen(at, NOW)).toBe(words);
  });
});

const run = (over: object, budget = newFormatBudget()) =>
  renderToStaticMarkup(
    createElement(SaidRun, {
      messages: [{ ...BASE, ...over }],
      you: "key-me",
      yourLabels: [],
      now: NOW,
      budget,
    }),
  );

describe("a run", () => {
  it("shows the placed time and says clocks differ only when this PC placed it", () => {
    expect(run({})).not.toContain("Clocks differ");
    const placed = run({ at: "2031-01-01T09:00:00", placedAt: "2026-12-22T13:30:00" });
    expect(placed).toContain("13:30");
    expect(placed).toContain("Clocks differ");
  });

  it("shows a new reply as plain text, and says so, once the budget is spent", () => {
    const budget = newFormatBudget();
    const reply = { kind: "reply", text: "**bold**" };
    expect(run(reply, budget)).toContain("<strong>bold</strong>");
    spend(budget, 1100);
    const plain = run(reply, budget);
    expect(plain).toContain("**bold**");
    expect(plain).toContain("slow to format");
  });
});
