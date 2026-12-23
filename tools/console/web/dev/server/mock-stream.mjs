// The mock's event stream (GET /api/events): the replay buffer, live fan-out and keepalives.
// Split out of mock-server.mjs; the server builds one with `makeStream` and routes to it.

const REPLAY_LIMIT = 200;
const HEARTBEAT_MS = 5_000;
const SPLIT_REPLAY_MS = 300;

const frame = (event, data) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

/**
 * Makes the stream.
 * @param {{splitReplay: boolean}} options `--split-replay`: a new stream gets the replay in two bursts.
 * @returns {{emit: (event: string, data: object) => void,
 *   handleEvents: (req, res, firstEvents: Array<[string, object]>) => void,
 *   dropAll: () => void}} `emit` records and sends an event; `handleEvents` opens a stream, writing
 *   `firstEvents` then the replay; `dropAll` destroys every open stream (an outage).
 */
export function makeStream({ splitReplay }) {
  const replay = [];
  const clients = new Set();

  function emit(event, data) {
    // As the real server: a notification's event is live only, never sent again.
    if (event !== "room.notice") replay.push({ event, data });
    if (replay.length > REPLAY_LIMIT) replay.shift();
    for (const res of clients) res.write(frame(event, data));
  }

  function handleEvents(req, res, firstEvents) {
    res.writeHead(200, {
      "content-type": "text/event-stream",
      "cache-control": "no-cache",
      connection: "keep-alive",
    });
    firstEvents.forEach(([event, data]) => res.write(frame(event, data)));
    const write = ({ event, data }) => res.write(frame(event, data));
    // `--split-replay`: the history's second half lands a beat later, as the real
    // server's one-write-per-event replay can reach the page in several chunks.
    const cut = splitReplay ? Math.ceil(replay.length / 2) : replay.length;
    const rest = replay.slice(cut);
    replay.slice(0, cut).forEach(write);
    if (rest.length) setTimeout(() => rest.forEach(write), SPLIT_REPLAY_MS);
    clients.add(res);
    const heartbeat = setInterval(() => res.write(": keepalive\n\n"), HEARTBEAT_MS);
    req.on("close", () => {
      clients.delete(res);
      clearInterval(heartbeat);
    });
  }

  const dropAll = () => {
    for (const res of clients) res.destroy();
  };

  return { emit, handleEvents, dropAll };
}
