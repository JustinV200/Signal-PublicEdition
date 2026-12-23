// The Browser rules routes for the mock (plan m2-browser-policy P3): GET /api/tools/browser/rules,
// POST /api/tools/browser/rules (stands in for `browser-rules apply` and its desktop dialog) and
// POST /api/tools/browser/rules/test-pattern. In memory only; nothing here touches a real file.
//   --browser-dialog allow|deny|timeout   what the owner "answers" 2 s after a save that lets the
//        browser do more: allow saves it, deny and timeout refuse it (timeout adds timed_out: true).
//        A save with only stricter changes applies at once, with no dialog.
// The profiles: desktop follows --desk-browser (normal, allow-all, no-sites, empty, problem,
// pending: the file adds example.org and drops send, so `rules` and `file_rules` differ); jobs
// reads All sites, Purchases only and allow_secret_fields; docker is not set up.
import { createHash } from "node:crypto";
import { changeLines, isLooser } from "./mock-browser-diff.mjs";

const DIALOG_DELAY_MS = 2000;
const DENIED_WORDS = "Not saved: the desktop dialog wasn't allowed.";
const KEYS = [
  "allow",
  "deny",
  "allow_all",
  "always_confirm",
  "patterns",
  "confirm_timeout_s",
  "no_confirm_origins",
];
const HOST = /^(\*\.)?[a-z0-9_]([a-z0-9_.-]*[a-z0-9_])?$/;
const ORIGIN = /^https?:\/\/[^/?#@\s]+$/;
const REPEATED_REPEAT = /\([^)]*[+*]\)[+*{]/;
const UNSAFE_WORDS = "repeats a repeat (like (a+)+), which can freeze the browser";
const NOT_SET_UP =
  "Not set up yet: set up the container browser first (Settings > Tools > Browser)";

const base = () => ({
  allow: [],
  deny: ["*.doubleclick.net"],
  allow_all: false,
  always_confirm: ["purchase", "send", "delete"],
  patterns: [],
  confirm_timeout_s: 120,
  no_confirm_origins: [],
});
const hashOf = (rules) =>
  createHash("sha256")
    .update(JSON.stringify(Object.fromEntries(KEYS.map((key) => [key, rules[key]]))))
    .digest("hex");

/** Each profile's saved file, the rules in force and whether it can be edited. */
function seedProfiles(scenario, sites, problem) {
  const desktop = { ...base(), allow: sites };
  if (scenario === "allow-all") desktop.allow_all = true;
  if (scenario === "no-sites" || scenario === "empty") desktop.allow = [];
  const file = { ...desktop };
  if (scenario === "pending") {
    file.allow = [...sites, "example.org"];
    file.always_confirm = ["purchase", "delete"];
  }
  return {
    desktop: {
      file: "tools/browser/browser.toml",
      editable: scenario !== "problem",
      problem: scenario === "problem" ? problem : null,
      rules: desktop,
      fileRules: file,
      allowSecretFields: false,
    },
    jobs: {
      file: "tools/browser/browser-jobs.toml",
      editable: true,
      problem: null,
      rules: { ...base(), allow_all: true, always_confirm: ["purchase"], deny: [] },
      fileRules: { ...base(), allow_all: true, always_confirm: ["purchase"], deny: [] },
      allowSecretFields: true,
    },
    docker: {
      file: "tools/browser/browser-docker.toml",
      editable: false,
      problem: NOT_SET_UP,
      rules: null,
      fileRules: null,
      allowSecretFields: false,
    },
  };
}

/** What the tool's loader would refuse in a proposal, per rule key. */
function fieldErrors(rules) {
  const errors = {};
  for (const key of ["allow", "deny"]) {
    const bad = rules[key].find((host) => !HOST.test(host));
    if (bad) errors[key] = `"${bad}" isn't a site: use example.com or *.example.com`;
  }
  const origin = rules.no_confirm_origins.find((text) => !ORIGIN.test(text));
  if (origin)
    errors.no_confirm_origins = `"${origin}" isn't a site address: use https://chat.example.com (no path)`;
  const unsafe = rules.patterns.find((text) => REPEATED_REPEAT.test(text));
  if (unsafe) errors.patterns = `${JSON.stringify(unsafe)} ${UNSAFE_WORDS}`;
  return errors;
}

/** The mock's rules for `scenario`: `show(profile, check)` and the route handler. */
export function makeBrowserRules({ scenario, sites, problem, dialog, record }) {
  const profiles = seedProfiles(scenario, sites, problem);
  let isWaiting = false;

  function show(id, check) {
    const p = profiles[id];
    // A file that can't be edited shows no rules at all, like the real `show`.
    const rules = p.editable ? p.rules : null;
    const fileRules = p.editable ? p.fileRules : null;
    const pending = rules ? changeLines(rules, fileRules) : [];
    return {
      ok: true,
      profile: id,
      file: p.file,
      exists: id !== "docker",
      editable: p.editable,
      problem: p.problem,
      rules,
      file_rules: fileRules,
      base_hash: rules ? hashOf(rules) : null,
      pending,
      approval: rules ? "approved" : "none",
      approved_at: rules ? "2026-12-16T14:02:00-05:00" : null,
      allow_secret_fields: p.allowSecretFields,
      check:
        id === "desktop" ? check : { ok: p.editable, words: p.problem ?? "config OK", fix: null },
    };
  }

  const write = (p, rules) => {
    p.rules = rules;
    p.fileRules = rules;
  };

  function apply(res, body, json) {
    const p = profiles[body.profile];
    if (!p || !body.rules || KEYS.some((key) => !(key in body.rules)))
      return json(res, 400, { error: "bad rules body" });
    const refuse = (reason, words, errors = {}) =>
      json(res, 200, { ok: false, reason, words, errors, timed_out: false });
    if (!p.editable) return refuse("not_editable", p.problem);
    if (body.base_hash !== hashOf(p.rules))
      return refuse(
        "stale",
        "Changed somewhere else since this page read it: nothing saved. Read it again and redo your change.",
      );
    const errors = fieldErrors(body.rules);
    if (Object.keys(errors).length)
      return refuse("invalid", "Not saved: fix the marked fields.", errors);
    const changes = changeLines(p.rules, body.rules);
    const isPutBack = changes.length === 0 && hashOf(p.fileRules) !== hashOf(body.rules);
    if (changes.length === 0 && !isPutBack)
      return json(res, 200, {
        ok: true,
        asked: false,
        changed: false,
        words: "Nothing to save.",
        timed_out: false,
      });
    if (!isLooser(p.rules, body.rules)) {
      write(p, body.rules);
      record("rules", `${body.profile} rules saved (stricter, no dialog)`);
      return json(res, 200, {
        ok: true,
        asked: false,
        changed: true,
        words: "Saved.",
        timed_out: false,
      });
    }
    isWaiting = true;
    setTimeout(() => {
      isWaiting = false;
      if (dialog === "allow") {
        write(p, body.rules);
        record("rules", `${body.profile} rules saved (allowed on the desktop)`);
        return json(res, 200, {
          ok: true,
          asked: true,
          changed: true,
          words: "Allowed and saved.",
          timed_out: false,
        });
      }
      record("rules", `${body.profile} rules not changed: ${DENIED_WORDS}`);
      json(res, 200, {
        ok: false,
        reason: "denied",
        words: DENIED_WORDS,
        errors: {},
        timed_out: dialog === "timeout",
      });
    }, DIALOG_DELAY_MS);
  }

  function testPattern(res, body, json) {
    const { pattern, text } = body;
    if (typeof pattern !== "string" || typeof text !== "string")
      return json(res, 400, { error: "pattern and text must be text" });
    if (REPEATED_REPEAT.test(pattern))
      return json(res, 200, { ok: false, words: `${JSON.stringify(pattern)} ${UNSAFE_WORDS}` });
    try {
      json(res, 200, { ok: true, matches: new RegExp(pattern, "i").test(text) });
    } catch (error) {
      json(res, 200, {
        ok: false,
        words: `${JSON.stringify(pattern)} isn't a valid pattern: ${error.message}`,
      });
    }
  }

  /** Answers the three rules routes; false for any other path. */
  async function handle(req, res, url, { json, readJson }, check) {
    if (url.pathname === "/api/tools/browser/rules/test-pattern" && req.method === "POST")
      return (testPattern(res, await readJson(req), json), true);
    if (url.pathname !== "/api/tools/browser/rules") return false;
    if (req.method === "GET") {
      const id = url.searchParams.get("profile") ?? "desktop";
      return (
        id in profiles ? json(res, 200, show(id, check)) : json(res, 400, { error: "bad profile" }),
        true
      );
    }
    if (req.method !== "POST") return false;
    const body = await readJson(req);
    if (isWaiting) json(res, 409, { error: "the desktop dialog is already up; answer it first" });
    else apply(res, body, json);
    return true;
  }

  return { show, handle };
}
