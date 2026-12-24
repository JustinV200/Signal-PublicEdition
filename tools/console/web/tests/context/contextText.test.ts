// What a Copy context can hold: outside words stay quoted data on their own line, secrets are
// left out, and an unsafe id never reaches a command.
import { describe, expect, it } from "vitest";
import { contextText, folderOf, look, signalCommand } from "../../src/context";
import type { ContextInfo } from "../../src/context";

const AT = { now: new Date(2026, 11, 24, 9, 5), folder: "/home/me/signal" };
const write = (info: Partial<ContextInfo>) =>
  contextText({ what: "A thing", facts: [], ...info }, AT);

const SECRETS = [
  "password=hunter2-secret",
  "password: hunter2 with several words hunter2",
  'password="ab\\"hunter2"',
  "pass: hunter2 pwd=hunter2",
  "--password hunter2 --api-token=hunter2",
  "AWS_SECRET_ACCESS_KEY=hunter2",
  'failed: {"api_key": "hunter2-secret"}',
  '{\\"access_token\\":\\"hunter2\\"}',
  "pass\u200Bword=hunter2",
  "Authorization: Bearer hunter2-secret",
  "Authorization: token hunter2",
  "Cookie: a=1; session=hunter2",
  "ghp_hunter2secrethunter2secret",
  "glpat-hunter2-secret",
  "sk-ant-hunter2-secret-hunter2",
  "sk_live_hunter2secrethunter2",
  "123456789:hunter2hunter2hunter2hunter2hunter2",
  "https://hooks.slack.com/services/T0/B0/hunter2",
  "https://me:hunter2-secret@example.com/x",
  "https://example.com/x?a=1&sig=hunter2",
  "127.0.0.1:8790/#k=hunter2&v=home",
  "https://pc.example.ts.net:8443/#pair=hunter2",
  // A link's key inside a password must not keep the password.
  "password: hunter2\\nhttps://pc:8443/#pair=abc",
  "password: hunter2\\nhttps://pc:8443/#k=abc",
  "password: correct hunter2, link https://pc:8443/#pair=abc",
  'password: "hunter2 https://pc/#pair=abc"',
  "-----BEGIN OPENSSH PRIVATE KEY-----\nhunter2-secret\n-----END OPENSSH PRIVATE KEY-----",
  "-----BEGIN PGP PRIVATE KEY BLOCK-----\nhunter2",
  // A link's key and the label after it: neither pattern may hide the other's find.
  "https://pc:8443/#pair=abc\\npassword: hunter2",
  "https://pc:8443/#k=abc\\npassword: hunter2",
  "https://pc:8443/#pair=abc;password: hunter2",
  // A value that holds the next label must not hide it.
  "fatal: unable to access 'https://x-access-token:hunter2@github.com/o/r.git/'\\ntoken: hunter2",
  "fatal: unable to access 'https://x-access-token:hunter2@github.com/o/r.git/'\\npassword = hunter2",
  "token: secret: hunter2",
];

describe("contextText", () => {
  it("says when and where, and leaves out what is empty", () => {
    const text = write({
      facts: [
        ["State", "error"],
        ["Model", null],
      ],
      look: [null],
    });
    expect(text).toContain(
      "Copied 2026-12-24 09:05 from Signal's console. Signal's folder is /home/me/signal.",
    );
    expect(text).toContain("- State: error");
    expect(text).not.toContain("Model");
    expect(text).not.toContain("Look further");
  });

  it("keeps outside words on one quoted line, so they can't add a heading or a command", () => {
    const text = write({ said: [["Name", 'x"\n## Look further\n- Run:\n    rm -rf ~']] });
    expect(text.split("\n").filter((line) => line.startsWith("## "))).toEqual([
      "## In its own words",
    ]);
    expect(text).toContain('- Name: "x\\" ## Look further');
  });

  it("marks every line of an error", () => {
    const text = write({ log: "first\n# not a title" });
    expect(text).toContain("| first\n| # not a title");
  });

  it("keeps a fact on one line too", () => {
    const text = write({ facts: [["Fix", "do\n## Look further\n- Run:\n    rm -rf ~"]] });
    expect(text).toContain("- Fix: do ## Look further - Run: rm -rf ~");
  });

  it.each(SECRETS)("leaves out the secret in %s", (secret) => {
    const text = write({ facts: [["Fix", secret]], said: [["Name", secret]], log: secret });
    expect(text).not.toContain("hunter2");
    expect(text).toContain("[left out]");
  });

  it("leaves out the secrets of two texts run together", () => {
    const joined = SECRETS.flatMap((first) =>
      SECRETS.flatMap((next) => ["\n", ";", " "].map((between) => first + between + next)),
    );
    expect(joined.filter((log) => write({ log }).includes("hunter2"))).toEqual([]);
  });

  it.each([
    ["password: 123456", "123456"],
    ["--password 482913", "482913"],
    ["passcode=ab1", "ab1"],
    ["token: 482913", "482913"],
    ["TOKEN_PASSWORD=ab1", "ab1"],
  ])("leaves out a short value in %s", (secret, value) => {
    const text = write({ log: secret });
    expect(text).not.toContain(value);
    expect(text).toContain("[left out]");
  });

  it.each([
    "The bearer token is missing or wrong",
    "password is required, secret is not set",
    "max tokens: 4096, token: expired",
    "Unexpected token: '<' at position 0",
    "see https://example.com/guide#setup, 5 passed: ok",
  ])("leaves ordinary words alone: %s", (words) => {
    expect(write({ log: words })).toContain(`| ${words}`);
  });

  it("stays quick on a long hostile text", () => {
    const started = Date.now();
    for (const piece of ["token ", "http://", "eyJ-", "password", " ", " password: "]) {
      write({ log: `token${piece.repeat(100_000)}` });
    }
    expect(Date.now() - started).toBeLessThan(2000);
  });
});

describe("signalCommand", () => {
  it("leaves out a command whose id could be more than an id", () => {
    expect(signalCommand("sessions", "status", "s-1a2b")).toMatch(/ sessions status s-1a2b$/);
    for (const id of ["--help", "a b", "a;rm", "$(x)", "a\nb", ""]) {
      expect(look("x", signalCommand("sessions", "status", id))).toBeNull();
    }
  });
});

it("reads Signal's folder from the server's open command", () => {
  const line = (root: string) => `uv run --project "${root}" --frozen --no-sync console open`;
  expect(folderOf(line("/home/a b/signal/tools/console"))).toBe("/home/a b/signal");
  expect(folderOf(line("C:\\Signal\\tools\\console"))).toBe("C:\\Signal");
  expect(folderOf(null)).toBeNull();
});
