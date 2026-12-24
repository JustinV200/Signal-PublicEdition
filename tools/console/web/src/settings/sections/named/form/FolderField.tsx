// The form's Folder field: the folders a manager can work in, read when the form opens. One
// the list lacks stays picked and is named in words under the field, where nothing cuts it.
import { useCallback, useEffect, useState } from "react";
import { getRepos } from "../../../../api/scheduler";
import type { Repo } from "../../../../api/scheduler";
import { Mark, Select } from "../../../../ui";
import styles from "../named.module.css";
import { ReadProblem } from "../ReadProblem";
import { folderName, OWN_FOLDER } from "../words";

interface Repos {
  /** null until read. */
  repos: Repo[] | null;
  error: string | null;
  isChecking: boolean;
  reload: () => void;
}

function useRepos(): Repos {
  const [last, setLast] = useState<Pick<Repos, "repos" | "error">>({ repos: null, error: null });
  const [isChecking, setIsChecking] = useState(false);
  const read = useCallback(
    () =>
      getRepos().then(
        (repos) => setLast({ repos, error: null }),
        (failure: unknown) => {
          const error = failure instanceof Error ? failure.message : String(failure);
          setLast(({ repos }) => ({ repos, error }));
        },
      ),
    [],
  );
  useEffect(() => void read(), [read]);
  const reload = () => {
    setIsChecking(true);
    void read().finally(() => setIsChecking(false));
  };
  return { ...last, isChecking, reload };
}

const FOLDER_HINT =
  "Used when it is first opened. One that is already open keeps its folder until you close it on Home and open it again, which starts a new chat.";

interface FolderFieldProps {
  /** The control's id, for its label. */
  id: string;
  /** The folder's path; "" is Signal's own. */
  value: string;
  onChange: (repo: string) => void;
}

export function FolderField({ id, value, onChange }: FolderFieldProps) {
  const { repos, error, isChecking, reload } = useRepos();
  const isListed = value === "" || (repos ?? []).some((repo) => repo.path === value);
  const missing = repos ? "not found" : "not read yet";
  const options = [
    { value: "", label: OWN_FOLDER },
    ...(repos ?? []).map((repo) => ({ value: repo.path, label: repo.name })),
    // The Select's own words for a missing value start with the whole path, which hides them.
    ...(isListed ? [] : [{ value, label: `${folderName(value)} (${missing})` }]),
  ];
  // Not while the first read runs: the line would come and go under the pointer.
  const isMissingSaid = !isListed && (repos !== null || error !== null);

  return (
    <div className={styles.field}>
      <div className={styles.pick}>
        <Select
          id={id}
          options={options}
          value={value}
          onChange={onChange}
          aria-describedby={isMissingSaid ? `${id}-hint ${id}-missing` : `${id}-hint`}
        />
      </div>
      <p id={`${id}-hint`} className={styles.facts}>
        {FOLDER_HINT}
      </p>
      {isMissingSaid && (
        <p id={`${id}-missing`} className={repos ? styles.problem : styles.facts}>
          {repos ? (
            <>
              <Mark shape="cross" /> Folder not found: {value}. Pick another one.
            </>
          ) : (
            `Folder not read yet: ${value}`
          )}
        </p>
      )}
      {error && (
        <ReadProblem
          what="your folders"
          error={error}
          isChecking={isChecking}
          onCheck={reload}
          controlId={id}
        />
      )}
    </div>
  );
}
