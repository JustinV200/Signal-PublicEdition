// The mock's command line: every flag it reads, and `readArgs`.
// Split out of mock-server.mjs; only that file uses it.
//
//   node dev/mock-server.mjs                 # api only, for `npm run dev`
//   node dev/mock-server.mjs --static dist   # also serve the build
//   node dev/mock-server.mjs --old-whiteboard  # daemon up but board.view null, like an older build
//   node dev/mock-server.mjs --whiteboard-off  # daemon down: no saves, no view, online false
//   node dev/mock-server.mjs --empty-board     # `items` view with 0 items: a load asks nothing
//   node dev/mock-server.mjs --night           # sleep mode's night view: calibration is off,
//                                               # and boards sent stay hidden under it
//   node dev/mock-server.mjs --wb-settings odd  # whiteboard settings the edge cases need: a value past
//                                               # its slider, a key missing from its file, off-list picks
//   node dev/mock-server.mjs --ceiling sonnet  # none (default) | haiku | sonnet | opus | fable | unreadable:
//                                               # the model ceiling row and what every model list hides
//   node dev/mock-server.mjs --wb-align uncalibrated  # | unfitted | nocamera: the calibration steps' states
//   node dev/mock-server.mjs --many-saves      # 24 more saves: the list outgrows the view
//   node dev/mock-server.mjs --action-ms 20000  # slower button runs (a second board
//                                               # button meanwhile gets the busy refusal)
//   node dev/mock-server.mjs --answer-ms 30000   # the canned reply waits 30 s (the thinking radar's
//                                                # shots); also the tool-page chat
//   node dev/mock-server.mjs --send-queued       # sends come back `queued` behind a busy Main
//                                                # (Queued: Main is busy)
//   node dev/mock-server.mjs --stream-answer     # the reply streams word by word before it lands
//                                                # (the radar must go at the first word)
//   node dev/mock-server.mjs --setup-fail     # `setup list` and `setup status` fail
//   node dev/mock-server.mjs --setup-fresh    # first run: no picks, only the console built
//   node dev/mock-server.mjs --setup-done     # every pick finished: no Setup tab
//   node dev/mock-server.mjs --setup-all      # every tool picked: the wizard's longest strip
//   node dev/mock-server.mjs --away until     # until | default | asleep: start not Here
//   node dev/mock-server.mjs --health port    # port (default) | ok (see mock-health)
//   node dev/mock-server.mjs --empty-chat     # no seeded history: Chat and Voice open empty
//   node dev/mock-server.mjs --empty-lists    # no saved boards and no tasks: their empty states
//   node dev/mock-server.mjs --news-every 15  # a live unprompted reply or note every 15 s
//   node dev/mock-server.mjs --news-every 15 --long-news  # each reply taller than the view
//   node dev/mock-server.mjs --split-replay   # history arrives in two bursts 300 ms apart
//   node dev/mock-server.mjs --down-after 20  # stop answering 20 s after start, for 60 s
//   node dev/mock-server.mjs --many-tasks     # twelve active tasks, five need you: a crowded Home tree and Needs you list
//   node dev/mock-server.mjs --usage-windows fiveHour --usage-off  # the header's windows (mock-ui)
//   node dev/mock-server.mjs --tool-tabs   # + tabs for usage and analysis-chamber (mock-ui); the tool
//                                               # pages' own flags (--page-state, --page-health, --usage-missing,
//                                               # --sessions-down, --main-idle) are in toolpages/mock-toolpages.mjs;
//                                               # --managers many|crowded|none and --no-tree fill or empty
//                                               # the sessions page's tree (mock-agents)
//   node dev/mock-server.mjs --home-tree mixed  # Home's tree with every state: mixed | crowded | none-inactive
//                                               # (pins, Inactive rows, unread, Close); also --close-check fail,
//                                               # --close-fail, --new-reply-every 20 (agents/mock-home-tree)
//   node dev/mock-server.mjs --home-tree mixed --transcript big  # a subagent's transcript: normal (default) |
//                                               # big (Show earlier x3) | missing | fail (agents/mock-transcript)
//   node dev/mock-server.mjs --owner-start started  # New manager's replies: asking (default) | started |
//                                               # denied | failed | unknown | slow (agents/mock-owner-start)
//   node dev/mock-server.mjs --home-tree mixed --throttled on  # Throttled mode under the list: on | off |
//                                               # old (no switch) | fail | slow (agents/mock-throttled)
//   node dev/mock-server.mjs --model-menu stopped  # the tree's model panel; the states are listed in
//                                               # agents/mock-model-menu.mjs
//   node dev/mock-server.mjs --daemon-down # the sessions daemon isn't answering: Home's tree shows its retrying words (mock-agents)
//   node dev/mock-server.mjs --tool-tabs --comms-tabs   # + the Calendar, Texts and Mail digest tabs; the comms pages' flags
//                                               # (--comms <scenario>, --page-state, --page-health) are in toolpages/comms/mock-comms.mjs
//   node dev/mock-server.mjs --desk-tabs   # + tabs for trading-desk, jobhunt, keyforge, vault and browser
//                                               # scenarios --desk-trading,
//                                               # --desk-keyforge, --desk-browser (incl. pending), --browser-dialog allow|deny|timeout ... are in toolpages/desk/mock-desk.mjs
//   node dev/mock-server.mjs --hardware-tabs  # + tabs for audiohub, whiteboard, sleepmode (mock-ui); --linux
//                                               # makes those three not set up (no tab, as on Linux)
//   node dev/mock-server.mjs --hw-voice stopped  # running | starting | stopped | external (the hub)
//   node dev/mock-server.mjs --hw-devices missing  # normal | missing | bluetooth | error (toolpages/mock-hardware); --hw-sleep: see toolpages/mock-sleep
//   node dev/mock-server.mjs --hardware-tabs --hw-fleet no-phone  # many | only-this-pc | no-phone | phone-off | phone-error | error (toolpages/mock-fleet)
//   node dev/mock-server.mjs --hw-voices missing  # normal | missing | empty | error | slow (the voice Select's list); --hw-preview ok|down|old (Preview's answer)
//   node dev/mock-server.mjs --hw-feed-rows 30  # more voice rows; --hw-feed-every 5 adds a live one each 5 s
//   node dev/mock-server.mjs --hw-board-error-after 3  # good first, then the error (last rows stay)
//   node dev/mock-server.mjs --hw-board-error  # the board slice's `error`: the daemon answered badly
//   node dev/mock-server.mjs --hw-action-fail board.load  # that button's run ends failed
//   node dev/mock-server.mjs --tool-tabs --sched-state down  # the Scheduler page (also --sched-approval
//                                               # approved|not_approved|changed, --sched-dialog allow|deny|timeout): flags in toolpages/mock-scheduler.mjs
//   node dev/mock-server.mjs --rooms normal    # + the Rooms tab; the states are listed in
//                                               # toolpages/comms/rooms/mock-rooms.mjs
//   node dev/mock-server.mjs --skills-hidden   # the skill review's hidden characters and long
//                                               # lines; --skills-incomplete: a review with no Approve;
//                                               # also --skills-many,
//                                               # --skills-keys N, --skills-large (all in skills/mock-skills.mjs)
//   node dev/mock-server.mjs --named some     # Settings > Named managers: none (default) | some | unreadable |
//                                               # unreadable-nocopy | in-use (settings/mock-named)
//   node dev/mock-server.mjs --port 8795     # screen checks: 8790 is the real console's port
//   node dev/mock-server.mjs --theme quiet-desk --high-contrast --full-auto --main-stopped  # agents and look (mock-agents)
//   node dev/mock-server.mjs --commands-unsupported  # /context greyed (mock-commands); also
//                                               # --commands-fail, --commands-slow, --no-skills
//   node dev/mock-server.mjs --questions manager,main --question-reply stale  # agents' questions (mock-questions)
//   node dev/mock-server.mjs --needs-you many  # Home's Needs you list: default | empty | many | error | slow | kept (needsyou/mock-needs-you)
//   node dev/mock-server.mjs --desk-tabs --jobhunt-questions conflict --needs-you jobhunt  # the Job hunt page's questions: default | empty | conflict | error | slow | paused | unavailable; with `--needs-you jobhunt` Home shows two of them and answers are shared
//   open http://127.0.0.1:8790/#k=dev

/**
 * Reads the mock's flags.
 * @param {string[]} argv `process.argv.slice(2)`.
 * @returns {Record<string, string | true>} `--name value` gives {name: value}; a flag with no value gives true.
 */
export function readArgs(argv) {
  return Object.fromEntries(
    argv.map((arg, i, all) => (arg.startsWith("--") ? [arg.slice(2), all[i + 1] ?? true] : [])),
  );
}
