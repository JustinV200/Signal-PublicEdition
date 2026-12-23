// The mock's HTTP helpers: a capped JSON body reader and a JSON reply.
// Split out of mock-server.mjs; the server passes both on to its route handlers.

const MAX_BODY_BYTES = 64 * 1024;

/**
 * Reads a request's JSON body.
 * @param {import("node:http").IncomingMessage} req The request.
 * @returns {Promise<object>} The parsed body ({} when empty).
 * @throws {Error} With `status` 413 over 64 KiB, or 400 for bad JSON.
 */
export function readJson(req) {
  return new Promise((resolve, reject) => {
    let body = "";
    req.on("data", (chunk) => {
      body += chunk;
      if (body.length > MAX_BODY_BYTES)
        reject(Object.assign(new Error("body too large"), { status: 413 }));
    });
    req.on("end", () => {
      try {
        resolve(body ? JSON.parse(body) : {});
      } catch {
        reject(Object.assign(new Error("bad json"), { status: 400 }));
      }
    });
  });
}

/**
 * Answers with a JSON body.
 * @param {import("node:http").ServerResponse} res The response.
 * @param {number} status The HTTP status.
 * @param {object} body The body to stringify.
 * @returns {void}
 */
export const json = (res, status, body) => {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(JSON.stringify(body));
};
