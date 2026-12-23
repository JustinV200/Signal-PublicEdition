// The mail page's canned view and advanced data (mock-comms.mjs), from the mockup's sample:
// three accounts, five new in personal (so `Show all 5 new` shows), one in work. The
// subject with <b> shows that markup stays text. Sent mail: two from personal, one from alt,
// none from work (the empty scenario has none anywhere). Scenarios (--comms): `reauth` (work needs
// sign-in), `mail-down` (the view fails).
import { todayAt } from "./comms-data.mjs";

// `name` is who it is from (direction `in`) or who it went to (`out`).
const message = (hour, minute, name, subject, direction = "in") => ({
  date: todayAt(hour, minute),
  direction,
  from_name: direction === "in" ? name : "",
  to_name: direction === "out" ? name : "",
  subject,
});

const byNewest = (a, b) => (a.date < b.date ? 1 : -1);

const account = (alias, email, newMail, sent = [], extra = {}) => ({
  alias,
  email,
  status: "ok",
  detail: "",
  new_count: newMail.length,
  sent_count: sent.length,
  messages: [...newMail, ...sent].sort(byNewest),
  search_error: null,
  sent_error: null,
  ...extra,
});

/** The view JSON for a scenario (`isEmpty`: nothing new anywhere). */
export function mailView(scenario, isEmpty) {
  const personal = isEmpty
    ? []
    : [
        message(14, 2, "City Water", "<b>Water</b> bill due Monday"),
        message(11, 48, "Northbank", "Your statement is ready"),
        message(8, 15, "Dana Reyes", "Re: Budget model, v3 sheet attached"),
        message(7, 40, "PayFriend", "You paid Sam €12.00"),
        message(6, 55, "Corner Gym", "Holiday hours <b>and</b> new class times"),
      ];
  const personalSent = isEmpty
    ? []
    : [
        message(10, 20, "Dana Reyes", "Re: Budget model, v3 sheet attached", "out"),
        message(9, 5, "Sam and 1 more", "Dinner Friday?", "out"),
      ];
  const altSent = isEmpty ? [] : [message(12, 40, "Mom", "Flight lands 6:40", "out")];
  const work = isEmpty ? [] : [message(13, 30, "Payroll", "Your payslip is ready")];
  const needsSignIn = scenario === "reauth";
  return {
    read_at: new Date(Date.now() - 48_000).toISOString(),
    accounts: [
      account("personal", "alex@example.com", personal, personalSent),
      account("alt", "alex.alt@example.com", [], altSent),
      needsSignIn
        ? account("work", "alex@work.example.com", [], [], {
            status: "needs re-auth",
            detail: "re-run mail add work",
            new_count: null,
            sent_count: null,
          })
        : account("work", "alex@work.example.com", work),
    ],
  };
}

/** The `mail-down` scenario's failed view part. */
export const MAIL_DOWN = {
  error: "the saved sign-in for work is unreadable",
  fix: "Sign work in again.",
  command: "uv run --project tools/mail --frozen --no-sync mail add work",
};

/** The advanced JSON. */
export function mailAdvanced() {
  return {
    accounts_saved: 3,
    accounts_dir: "tools/mail/.state/accounts",
    client_file: { path: "tools/mail/.state/google_client.json", present: true },
    downloads: { path: "tools/mail/.downloads", files: 4 },
    send_confirm: true,
  };
}
