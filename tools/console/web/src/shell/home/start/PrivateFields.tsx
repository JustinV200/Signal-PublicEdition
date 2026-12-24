// The New manager form's private switch and what it brings: the local model, the outside tools
// (off unless ticked) and what the owner should know before typing something private.
import { useEffect, useState } from "react";
import { getCatalog } from "../../../api/models";
import type { CatalogSource } from "../../../api/models/types";
import { Select, Switch } from "../../../ui";
import styles from "./start.module.css";
import type { Draft } from "./startStore";

export const PRIVATE_LABEL = "Private: local models only";
export const PRIVATE_INTRO =
  "One agent does the whole job, with no helpers. These stay off unless you tick them:";
export const PRIVATE_NOTES = [
  "LM Studio's LM Link can serve a model from another of your devices. If you use it, this " +
    "job's text goes to that device.",
  "It works in a worktree of its own, so it sees only committed files. The worktree is kept " +
    "when you remove it with work that isn't landed.",
];
const TOOLS = [
  {
    name: "shell",
    label: "Shell",
    note:
      "It can reach the internet from the shell. Signal asks you each time. Commands that only " +
      "read run without this, unasked.",
  },
  { name: "web", label: "Web", note: "What it searches for leaves this PC. Signal asks." },
  { name: "mail", label: "Mail", note: "Your mail. Signal asks you each time." },
];
const LOCAL_PREFIX = "local/";

/** The local source as the daemon lists it; null until read, or when it can't be. */
function useLocalSource(): CatalogSource | null {
  const [source, setSource] = useState<CatalogSource | null>(null);
  useEffect(() => {
    let isCurrent = true;
    getCatalog(false).then(
      (catalog) => {
        const found = catalog.sources.find((entry) => entry.source === "local");
        if (isCurrent) setSource(found ?? null);
      },
      // The daemon still refuses in words at Start.
      () => undefined,
    );
    return () => {
      isCurrent = false;
    };
  }, []);
  return source;
}

interface PrivateProps {
  draft: Draft;
  onEdit: (patch: Partial<Draft>) => void;
}

/** A pick from the server's list, or a typed name while no server answers. */
function ModelField({ draft, onEdit, source }: PrivateProps & { source: CatalogSource | null }) {
  const models = source?.models ?? [];
  return (
    <>
      <label htmlFor="start-model">Local model</label>
      {models.length > 0 ? (
        <Select
          id="start-model"
          value={draft.model ?? ""}
          emptyLabel="Pick a model"
          options={models.map(({ ref, label }) => ({ value: ref, label }))}
          onChange={(model) => onEdit({ model })}
        />
      ) : (
        <>
          <input
            id="start-model"
            className={styles.input}
            value={(draft.model ?? "").slice(LOCAL_PREFIX.length)}
            autoComplete="off"
            onChange={(event) => {
              const name = event.target.value;
              onEdit({ model: name ? `${LOCAL_PREFIX}${name}` : "" });
            }}
          />
          <p className={styles.hint}>
            No local model is listed. Type its name: the job waits until it is there.
          </p>
        </>
      )}
    </>
  );
}

export function PrivateFields({ draft, onEdit }: PrivateProps) {
  const source = useLocalSource();
  const isMissing = source !== null && !source.isInstalled;
  const reason = isMissing ? (source.problem ?? "Local models can't run here.") : undefined;
  const allow = draft.allow ?? [];
  const tick = (name: string, isOn: boolean) =>
    onEdit({ allow: isOn ? [...allow, name] : allow.filter((entry) => entry !== name) });
  return (
    <>
      <div className={styles.switchRow}>
        <span>{PRIVATE_LABEL}</span>
        <Switch
          label={PRIVATE_LABEL}
          isOn={draft.isPrivate === true}
          disabledReason={reason}
          onChange={(isPrivate) => onEdit({ isPrivate })}
        />
      </div>
      {reason && <p className={styles.hint}>{reason}</p>}
      {draft.isPrivate && (
        <>
          <ModelField draft={draft} onEdit={onEdit} source={source} />
          <p className={styles.hint}>{PRIVATE_INTRO}</p>
          {TOOLS.map(({ name, label, note }) => (
            <label key={name} className={styles.tick}>
              <input
                type="checkbox"
                checked={allow.includes(name)}
                onChange={(event) => tick(name, event.target.checked)}
              />
              <span>
                {label}. {note}
              </span>
            </label>
          ))}
          {PRIVATE_NOTES.map((note) => (
            <p key={note} className={styles.hint}>
              {note}
            </p>
          ))}
        </>
      )}
    </>
  );
}
