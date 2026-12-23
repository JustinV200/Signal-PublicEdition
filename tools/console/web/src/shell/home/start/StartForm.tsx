// The New manager form's fields and Start. Locked while a press is out. It takes its text only
// from the owner's own draft; it has no prop that fills it from anywhere else.
import { Button, Select, visiblePath } from "../../../ui";
import type { Repo } from "../../../api/scheduler";
import { PrivateFields } from "./PrivateFields";
import styles from "./start.module.css";
import type { Draft, StartPhase } from "./startStore";
import { countLine, draftProblem, WARNING } from "./startWords";

const KINDS = [
  { value: "code", label: "Code (own worktree)" },
  { value: "life", label: "Life notes (main checkout)" },
  { value: "read", label: "Read only" },
];

export interface ReposList {
  repos: Repo[];
  /** The read's words when it failed. */
  error: string;
  isReading: boolean;
  /** Reads the list again after a failure. */
  reread: () => void;
}

export interface StartFormProps {
  draft: Draft;
  phase: StartPhase["name"];
  repos: ReposList;
  onEdit: (patch: Partial<Draft>) => void;
  onStart: () => void;
}

/** A repo's choice: its name and full path, so a look-alike folder can be told apart. */
function repoOption({ name, path }: Repo) {
  const label = path ? `${visiblePath(name)} (${visiblePath(path)})` : visiblePath(name);
  return { value: path || name, label };
}

export function StartForm({ draft, phase, repos, onEdit, onStart }: StartFormProps) {
  const isLocked = phase !== "form";
  return (
    <div className={styles.form}>
      <fieldset className={styles.fields} disabled={isLocked}>
        <label htmlFor="start-repo">Repo</label>
        <Select
          id="start-repo"
          value={draft.repo}
          emptyLabel="Pick a repo"
          // While the list loads, a kept pick isn't "not available" yet.
          missingWords={repos.isReading ? "reading…" : undefined}
          disabledReason={repos.isReading ? "Reading the repos…" : undefined}
          options={repos.repos.map(repoOption)}
          onChange={(repo) => onEdit({ repo })}
        />
        <PrivateFields draft={draft} onEdit={onEdit} />
        {/* A private job always gets a worktree of its own, so there is no kind to pick. */}
        {!draft.isPrivate && (
          <>
            <label htmlFor="start-kind">Kind</label>
            <Select
              id="start-kind"
              value={draft.kind}
              options={KINDS}
              onChange={(kind) => onEdit({ kind: kind as Draft["kind"] })}
            />
          </>
        )}
        <label htmlFor="start-name">Name (optional)</label>
        <input
          id="start-name"
          className={styles.input}
          value={draft.name}
          autoComplete="off"
          onChange={(event) => onEdit({ name: event.target.value })}
        />
        <label htmlFor="start-prompt">What it should do</label>
        {/* No maxLength: it would cut a paste short without saying so. */}
        <textarea
          id="start-prompt"
          className={styles.input}
          rows={4}
          value={draft.prompt}
          onChange={(event) => onEdit({ prompt: event.target.value })}
        />
      </fieldset>
      {/* Both are about the Allow window and the room mark, which a private job has neither of. */}
      {!draft.isPrivate && (
        <>
          <p className={styles.hint}>{countLine(draft.prompt.length)}</p>
          <p className={styles.warning}>! {WARNING}</p>
        </>
      )}
      {repos.error && (
        <>
          <p className={styles.warning} role="alert">
            ✕ Couldn't read the repos: {repos.error}
          </p>
          <Button onClick={repos.reread}>Check again</Button>
        </>
      )}
      <Button
        primary
        pending={phase === "sending"}
        quietReason={phase === "checking" ? "Waiting to hear how it went" : undefined}
        disabledReason={
          isLocked ? undefined : repos.error ? "Can't read the repos." : draftProblem(draft)
        }
        onClick={onStart}
      >
        Start
      </Button>
    </div>
  );
}
