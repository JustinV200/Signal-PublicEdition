// The mock GET /api/health: the console's own checks in the order and shape
// signal_console.health sends them, `{rows: [{id, name, level, state, words,
// fix, command}]}`, never a socket name or token. `--health` picks the case:
//   port  (the default) another checkout's console holds the port (O11): its
//         own row names that checkout's path, with the fix in words only
//   ok    every check passes
// The whiteboard row follows `--whiteboard-off`.
// Used by mock-server.mjs.

// A made-up second checkout with a space in its path, like a real one could have.
const OTHER_CHECKOUT = String.raw`C:\Example Folder\Signal-other`;
const PORT = 8790;

const row = (id, name, level, state, words, fix = null, command = null) => ({
  id,
  name,
  level,
  state,
  words,
  fix,
  command,
});

function portRow(variant) {
  if (variant !== "port")
    return row("port", "Console port", "ok", "ours", `Port ${PORT} is this console's.`);
  const words = `Port ${PORT} is held by the console of another checkout, ${OTHER_CHECKOUT}.`;
  const fix = "Stop that program, or run `console open --port <a free port>`.";
  return row("port", "Console port", "attention", "taken", words, fix);
}

function whiteboardRow(isOff) {
  if (!isOff)
    return row(
      "whiteboard",
      "Whiteboard",
      "ok",
      "running",
      "The whiteboard is running on port 8770.",
    );
  const words = "The whiteboard isn't running, so the Boards page and the camera are empty.";
  return row(
    "whiteboard",
    "Whiteboard",
    "attention",
    "off",
    words,
    "It starts by itself the next time Claude uses the whiteboard.",
  );
}

/**
 * The health rows for one case.
 *
 * @param {{variant?: string, whiteboardOff?: boolean}} options `--health` and
 *   `--whiteboard-off` from the command line.
 * @returns {{rows: object[]}} The GET /api/health body.
 */
export function healthBody({ variant = "port", whiteboardOff = false }) {
  return {
    rows: [
      row(
        "server",
        "Console server",
        "ok",
        "running",
        `The console server is running on port ${PORT}.`,
      ),
      portRow(variant),
      row("web-build", "Console page", "ok", "built", "The console's page is built."),
      row("edge", "Microsoft Edge", "ok", "found", "Edge is installed for the console window."),
      whiteboardRow(whiteboardOff),
      row(
        "hub-log",
        "Voice log",
        "ok",
        "no errors",
        "No errors in Voice's log from the last 24 hours.",
      ),
    ],
  };
}
