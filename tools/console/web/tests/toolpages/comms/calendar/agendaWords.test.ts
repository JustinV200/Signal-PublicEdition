// The agenda's grouping and its now/ended words, at a fixed Monday 14 Dec 2026, 14:00.
import { expect, it } from "vitest";
import { eventTiming, groupByDay } from "../../../../src/toolpages/comms/calendar/agendaWords";
import type { AgendaEvent } from "../../../../src/toolpages/comms/calendar/parse";

const NOW = new Date(2026, 11, 14, 14, 0).getTime();
const event = (
  start: string,
  end: string | null,
  extra: Partial<AgendaEvent> = {},
): AgendaEvent => ({
  start,
  end,
  allDay: false,
  title: start,
  calendar: "c",
  invite: null,
  recurring: null,
  mine: null,
  ...extra,
});

it("groups by day, all-day first, and says which of today's rows are over or under way", () => {
  const past = event("2026-12-14T09:00:00", "2026-12-14T10:00:00");
  const current = event("2026-12-14T13:30:00", "2026-12-14T14:30:00");
  const later = event("2026-12-14T18:30:00", "2026-12-14T19:30:00");
  const tomorrow = event("2026-12-15T10:00:00", "2026-12-15T11:00:00");
  const allDay = event("2026-12-15", null, { allDay: true });
  const thursday = event("2026-12-17T09:00:00", "2026-12-17T11:00:00");

  const days = groupByDay([thursday, tomorrow, later, allDay, past, current], NOW);

  expect(days.map((day) => day.head)).toEqual([
    "Today Mon 14 Dec",
    "Tomorrow Tue 15 Dec",
    "Thu 17 Dec",
  ]);
  expect(days[1].events[0]).toBe(allDay);
  expect([past, current, later, tomorrow].map((row) => eventTiming(row, NOW))).toEqual([
    "ended",
    "now",
    null,
    null,
  ]);
});
