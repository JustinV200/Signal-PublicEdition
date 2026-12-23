// What a shared repo sends: three lists, one entry a line. The edit is held outside the panel,
// so a tab switch, a failed save or a failed reread loses nothing typed.
import { setRepoRules } from "../../../../api/rooms";
import type { LinkedRepo } from "../../../../api/rooms";
import { look, refreshRoom, useRoomAction } from "../../../../rooms";
import { Button } from "../../../../ui";
import { SaveRow, useDraft } from "../settings/form";
import type { Known } from "../settings/form";
import { inputClass } from "../shared";

export interface RulesText {
  branches: string;
  folders: string;
  exclude: string;
}

const FIELDS: readonly [keyof RulesText, string][] = [
  ["branches", "Branches (blank: every branch)"],
  ["folders", "Folders (blank: the whole repo)"],
  ["exclude", "Keep back"],
];

/** The labels of a list that shares nothing now, where a blank box keeps it so. */
const NONE_LABELS: Partial<Record<keyof RulesText, string>> = {
  branches: "Branches (shares none now; blank keeps it that way)",
  folders: "Folders (shares none now; blank keeps it that way)",
};
const isNone = (rules: LinkedRepo["rules"], name: keyof RulesText) =>
  name !== "exclude" && rules[name]?.length === 0;

export const rulesText = ({ rules }: LinkedRepo): RulesText => ({
  branches: (rules.branches ?? []).join("\n"),
  folders: (rules.folders ?? []).join("\n"),
  exclude: rules.exclude.join("\n"),
});

/** A box's lines: blank ones and outer spaces dropped. */
export const entries = (text: string): string[] =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

/**
 * The rules a save sends. A blank branch or folder box means all of them, unless the repo
 * shares none now: that stays none until something is typed.
 */
export function rulesBody({ id, rules }: LinkedRepo, text: RulesText) {
  const listed = (name: "branches" | "folders") => {
    const lines = entries(text[name]);
    if (lines.length) return lines;
    return isNone(rules, name) ? [] : null;
  };
  return {
    repo: id,
    branches: listed("branches"),
    folders: listed("folders"),
    exclude: entries(text.exclude),
  };
}

/** The rules in one line, for the note that they changed under an edit. */
function rulesWords({ branches, folders, exclude }: LinkedRepo["rules"]): string {
  const list = (items: string[] | null) => (items === null ? "all" : items.join(", ") || "none");
  return `branches ${list(branches)}, folders ${list(folders)}, kept back ${list(exclude)}`;
}

const same = (a: RulesText, b: RulesText) => FIELDS.every(([name]) => a[name] === b[name]);
const keyOf = (room: string, repo: string) => `${room}:rules:${repo}`;

/** An edit is waiting, so the form opens again by itself. */
export function useHasRulesDraft(room: string, repo: string): boolean {
  return useDraft<RulesText>(keyOf(room, repo), { kind: "reading" }, same).isTouched;
}

export interface RulesFormProps {
  room: string;
  repo: LinkedRepo;
  blockedWhy: string | null;
  onClose(): void;
}

export function RulesForm({ room, repo, blockedWhy, onClose }: RulesFormProps) {
  const known: Known<RulesText> = { kind: "known", value: rulesText(repo) };
  const draft = useDraft(keyOf(room, repo.id), known, same);
  const save = useRoomAction();
  const value = draft.value ?? rulesText(repo);

  const send = async () => {
    const call = () => setRepoRules(room, rulesBody(repo, value));
    const done = await save.run(call, { lead: "Not saved", done: "Saved." });
    if (done) draft.discard();
    refreshRoom(room);
  };
  return (
    <div className={look.form}>
      {FIELDS.map(([name, label]) => (
        <label key={name} className={look.field}>
          {isNone(repo.rules, name) ? NONE_LABELS[name] : label}
          <textarea
            className={inputClass}
            rows={3}
            dir="ltr"
            spellCheck={false}
            readOnly={save.isPending}
            value={value[name]}
            onChange={(event) => draft.set({ ...value, [name]: event.target.value })}
          />
        </label>
      ))}
      <SaveRow
        draft={draft}
        known={known}
        reason={blockedWhy}
        action={save}
        // Their value is the repo's own rules; the text form can't tell none from all.
        words={() => rulesWords(repo.rules)}
        onSave={send}
        usesDialog
      />
      {/* Shown only when nothing is unsaved, so an edit is thrown away only by Discard. What
          is still held then equals the repo's rules (a save whose answer was lost), and
          would hold the form open. */}
      {!draft.isTouched && (
        <div className={look.buttons}>
          <Button
            onClick={() => {
              draft.discard();
              onClose();
            }}
          >
            Close
          </Button>
        </div>
      )}
    </div>
  );
}
