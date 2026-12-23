// The Scheduler page's time words, against a fixed now (Tue 15 Dec 2026, 14:05).
import { expect, it } from "vitest";
import {
  consoleClockWords,
  historyTime,
  lastWhen,
  nextWords,
  sinceWords,
} from "../../../../src/toolpages/schedule/scheduler/data/whenWords";
import { NOW, at } from "./fixture";

it.each([
  ["next today", nextWords(at(0, 23, 30), NOW), "next 23:30 today"],
  ["next tomorrow", nextWords(at(1, 8), NOW), "next tomorrow 08:00"],
  ["next a weekday", nextWords(at(4, 8), NOW), "next Sat 08:00"],
  ["next far", nextWords(at(8, 8), NOW), "next 23 Dec 08:00"],
  ["last today", lastWhen(at(0, 8), NOW), "08:00 today"],
  ["last yesterday", lastWhen(at(-1, 8), NOW), "yesterday 08:00"],
  ["last a weekday", lastWhen(at(-2, 8), NOW), "Sun 08:00"],
  ["last far", lastWhen(at(-8, 8), NOW), "7 Dec 08:00"],
  ["since today", sinceWords(at(0, 13, 40), NOW), "since 13:40"],
  ["since older", sinceWords(at(-2, 13, 40), NOW), "since Sun 13:40"],
  ["history today", historyTime(at(0, 13, 40), NOW), "13:40"],
  ["history weekday", historyTime(at(-1, 8), NOW), "Mon 08:00"],
  ["history far", historyTime(at(-9, 8), NOW), "6 Dec 08:00"],
])("time words: %s", (_name, actual, expected) => {
  expect(actual).toBe(expected);
});

it.each([
  ["Weekdays at 8:00 AM", "Weekdays at 08:00"],
  ["Every day at 9:00 AM, 2:00 PM and 8:00 PM", "Every day at 09:00, 14:00 and 20:00"],
  ["Once at 12:30 AM", "Once at 00:30"],
  ["Once at 12:00 PM", "Once at 12:00"],
  ['New mail matching "9:30 PM"', 'New mail matching "9:30 PM"'],
])("consoleClockWords: %s", (words, expected) => {
  expect(consoleClockWords(words)).toBe(expected);
});
