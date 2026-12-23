// The calendar tool's page (ds4 comms spec 2): the next two weeks as the tool sees them, with
// the flags the agenda gives and whether the cache the idle board reads is fresh. `poll`: the
// frame re-reads the provider's view every 10 s; the provider re-reads Google at most once a minute.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { calendarTabWords } from "./agendaWords";
import { CalendarAdvanced } from "./CalendarAdvanced";
import { CalendarView } from "./CalendarView";
import { parseCalendar } from "./parse";

export default {
  tool: "calendar",
  name: "Calendar",
  title: "Next 14 days",
  tabWords: (data) => calendarTabWords(parseCalendar(data), Date.now()),
  View: CalendarView,
  Advanced: CalendarAdvanced,
  empty: {
    label: "Nothing in the next 14 days",
    line: "Events on your ticked calendars show here.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
