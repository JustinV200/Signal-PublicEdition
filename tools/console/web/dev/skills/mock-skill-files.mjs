// The skills mock's fixtures: the review's files (text that tries to be markup, a long
// script, a binary), the re-import diff, and the refusal words (c02b's, copied from
// skills/imports).
import { createHash } from "node:crypto";
import { SHAPES } from "./mock-skill-shapes.mjs";

export const WORDS = {
  link: "Links aren't allowed in a skill: data/latest is a link.",
  big: "A skill can be at most 5 MB.",
  command: (name) =>
    `'${name}' is an agent command (/${name}), so a skill can't use that name. Rename it.`,
  daemon:
    "Can't check 'x' against the agent's commands, because the sessions daemon couldn't say (the sessions daemon isn't running). Try again once it's running.",
  notHttps: "A git import takes only https:// URLs.",
  badName: (name) => `'${name}' isn't a valid skill name: use 1 to 64 of a-z, 0-9, -.`,
  taken: (name) =>
    `'${name}' is already one of your skills or under Not approved. Rename the import, or replace it.`,
  signalTaken: (name) =>
    `The repo skill '${name}' already has that name. Import it under another name.`,
  gone: (name) => `No import named '${name}' is under Not approved any more. Import it again.`,
  notInstalled: "Not installed: the dialog was denied, closed or timed out.",
  changed: "The files changed since you reviewed them. Nothing was installed.",
};

const SKILL_MD = (name, extra) =>
  [
    "---",
    `name: ${name}`,
    "description: Turn a meeting transcript into decisions, owners and dates",
    "---",
    "",
    "# Meeting notes",
    "",
    "Read the transcript, then write [the summary](http://example.com/not-a-link) with <b>bold</b> words.",
    extra,
  ].join("\n");

const RUN_LINES = Array.from({ length: 60 }, (_, i) => `    step_${i + 1}()  # does step ${i + 1}`);
const RUN_PY = (extra) => ["def main():", ...RUN_LINES, extra].join("\n");
const README = "Notes on how the summary is laid out.\n";
const MODEL_SHA = "9b01e4c77a2d5f3e8a1c0d6b7e92f4a3c58d1e0b6f7a2c9d4e3b8a1f0c5d6e7a";
const MODEL_SIZE = 1_258_291;

const sha = (text) => createHash("sha256").update(text).digest("hex");

/** The re-import's change words against an installed copy. */
export const REIMPORT_DIFF = {
  added: ["notes/README.md"],
  removed: ["old.txt"],
  changed: [
    {
      path: "SKILL.md",
      diff: "--- installed/SKILL.md\n+++ import/SKILL.md\n@@ -6,3 +6,3 @@\n # Meeting notes\n \n-Read the transcript.\n+Read the transcript, then write the summary.",
    },
  ],
};

// `--skills-incomplete`: rows the page can't read; it keeps them and has no Approve.
const BROKEN_ROWS = [
  { path: "", size: 4, sha256: "", binary: false, text: "lost" },
  { path: "scripts/half.sh", size: 12, sha256: "ab12", binary: false },
];

/** A waiting import's review. `changed` is the second snapshot (two files differ). */
export function reviewOf(name, source, { isReimport, isChanged, shape, isIncomplete, keys }) {
  const tag = isChanged ? "\nEdited after you opened the review." : "";
  const special = SHAPES[shape];
  const texts = special
    ? special.texts(name, Number(keys))
    : [
        ["SKILL.md", SKILL_MD(name, tag)],
        ["scripts/run.py", RUN_PY(tag)],
        ["notes/README.md", README],
      ];
  const files = texts.map(([path, text]) => ({
    path,
    size: Buffer.byteLength(text),
    sha256: sha(text),
    binary: false,
    text,
  }));
  files.push({
    path: "data/model.bin",
    size: MODEL_SIZE,
    sha256: MODEL_SHA,
    binary: true,
    text: null,
    note: "binary, not shown",
  });
  if (isIncomplete) files.push(...BROKEN_ROWS);
  return {
    name,
    source,
    digest: isIncomplete ? "" : sha(files.map((f) => f.sha256).join("")),
    fileCount: files.length,
    totalBytes: files.reduce((sum, f) => sum + f.size, 0),
    files,
    // REIMPORT_DIFF names the default files, so a shape uses its own diff or has none.
    diff: isReimport ? (special ? (special.diff ?? null) : REIMPORT_DIFF) : null,
  };
}
