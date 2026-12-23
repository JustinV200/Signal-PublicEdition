// The Texts page's canned view and advanced data (mock-comms.mjs), from the mockup's sample:
// unread is a flag per conversation (three of five here). Scenarios (--comms): `phone` (the
// phone is unreachable), `unpaired` (the pairing expired), `daemon` (not syncing),
// `nocheck` (rcs couldn't run its check).
import { minutesAgo } from "./comms-data.mjs";

const conversation = (name, participants, isGroup, minutes, isUnread) => ({
  name,
  is_group: isGroup,
  participants,
  last_message_time: minutesAgo(minutes),
  unread: isUnread,
});

const BITLOCKER_WARNING =
  "BitLocker is off on this drive, so the saved Google session isn't encrypted.";

/** The words rcs's status prints for a scenario (`--check` shows them as the state line). */
const RCS_WORDS = {
  phone: "The owner's phone isn't reachable right now.",
  unpaired: "The pairing has expired.",
  nocheck: "gmcli took too long and was stopped.",
  daemon: "The rcs daemon isn't running, so new texts aren't syncing or reaching the brief.",
};

/** What the registry's `--check` makes of a scenario: null when it passes. */
export function rcsDown(scenario) {
  if (scenario === "unpaired") {
    return {
      words: RCS_WORDS.unpaired,
      fix: "Pair with the phone again at the PC (stop the daemon first).",
      command: "uv run --project tools/rcs --frozen --no-sync rcs pair",
    };
  }
  if (scenario === "daemon") {
    return {
      words: RCS_WORDS.daemon,
      fix: "Register and start its logon task.",
      command: "powershell -NoProfile -ExecutionPolicy Bypass -File tools/rcs/register.ps1 -RunNow",
    };
  }
  if (scenario === "nocheck") return { words: RCS_WORDS.nocheck, fix: null, command: null };
  return null;
}

/** The state line's words for a scenario. */
export const rcsWords = (scenario) =>
  scenario === "phone" ? RCS_WORDS.phone : "Paired and syncing.";

/** The view JSON for a scenario (`isEmpty`: no conversations). */
export function rcsView(scenario, isEmpty) {
  const isPaired = scenario === "nocheck" ? null : scenario !== "unpaired";
  const isDaemonUp = scenario !== "daemon";
  const isPhoneDown = scenario === "phone";
  const conversations =
    isEmpty || isPaired !== true
      ? []
      : [
          conversation("Mom", ["Mom"], false, 12, true),
          conversation("", ["Dad", "Sam"], true, 34, true),
          conversation("", ["86753"], false, 61, true),
          conversation("Robin Park", ["Robin Park"], false, 1500, false),
          conversation("", ["+1 202 555 0144"], false, 2400, false),
        ];
  return {
    read_at: minutesAgo(1),
    phone: {
      paired: isPaired,
      phone: isPhoneDown ? "unresponsive" : "responding",
      last_sync: minutesAgo(isPhoneDown ? 62 : isDaemonUp ? 1 : 900),
      daemon_running: isDaemonUp,
      message: RCS_WORDS[scenario] ?? "Paired and syncing.",
      warnings: isPaired === true ? [BITLOCKER_WARNING] : [],
    },
    conversations,
    omitted: 0,
    conversations_error: null,
    notify: { sent_this_hour: 3, cap: 10, queued: 1 },
    texting_others: false,
  };
}

/** The advanced JSON. */
export function rcsAdvanced() {
  return {
    engine: "gmcli v1.2.0",
    engine_path: "tools/rcs/.state/bin/gmcli.exe",
    store_path: "tools/rcs/.state/gmcli",
    store_owner_only: true,
    bitlocker: "off",
    owner_channel_set: true,
    waiting_on_main: 2,
    texting_others: false,
    notify: { sent_this_hour: 3, cap: 10, queued: 1 },
    daemon_log: "tools/rcs/.state/daemon.log",
  };
}
