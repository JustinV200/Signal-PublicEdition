// The mail tool's page (ds4 comms spec 1): which accounts Claude can read, whether each
// sign-in still works, what new mail is waiting and what was sent. An account and a direction
// filter (remembered in this browser) narrows the list and Recent activity. `poll`: the frame re-reads the
// provider's view every 10 s; the provider re-reads Gmail at most once a minute.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { MailAdvanced } from "./MailAdvanced";
import { mailActivityFilter } from "./filter/filterStore";
import { MailView } from "./MailView";
import { mailTabWords } from "./mailWords";
import { parseMail } from "./parse";

export default {
  tool: "mail",
  name: "Mail",
  title: "Accounts, new and sent mail",
  tabWords: (data) => mailTabWords(parseMail(data)),
  View: MailView,
  Advanced: MailAdvanced,
  empty: {
    label: "No new or sent mail",
    line: "Nothing unread arrived in the inbox and nothing was sent in the last day.",
  },
  refresh: "poll",
  activityFilter: mailActivityFilter,
} satisfies ToolPage<unknown, ListState, AdvancedData>;
