// What the job hunt page adds under its run line: what a run still needs, the notes box and the run settings panel. It
// reads the settings itself (on mount and after each write). An edition without the job runner's
// settings CLI shows its words only; a failed read shows the error words with Check again.
import { Button, Mark } from "../../../../ui";
import desk from "../../desk.module.css";
import { NotesPanel } from "./notes/NotesPanel";
import { RunSettingsForm } from "./RunSettingsForm";
import styles from "./settings.module.css";
import { missingWords } from "./settingsWords";
import { useRunSettings } from "./useRunSettings";

/** The notes and the run settings, or the words for why they aren't there. */
export function JobhuntSettings() {
  const { read, error, reload } = useRunSettings();
  if (error && !read) {
    return (
      <p className={desk.errorWords} role="alert">
        <Mark shape="cross" /> Couldn't read the run settings: {error}{" "}
        <Button onClick={reload}>Check again</Button>
      </p>
    );
  }
  if (!read) return <p className={desk.quiet}>Reading the run settings…</p>;
  if (!read.available) return <p className={desk.quiet}>{read.words}</p>;
  const { view } = read;
  return (
    <>
      {view.missing.length > 0 && (
        <p className={styles.warning} role="status">
          <Mark shape="diamond" /> Runs are stopped until you fill in: {missingWords(view.missing)}.
        </p>
      )}
      <NotesPanel
        notes={view.notes}
        notesUnreadable={view.notesUnreadable}
        limits={view.limits}
        onChanged={reload}
      />
      <RunSettingsForm view={view} onSaved={reload} />
      {error && (
        <p className={desk.errorWords} role="alert">
          <Mark shape="cross" /> Couldn't read the run settings again: {error}{" "}
          <Button onClick={reload}>Check again</Button>
        </p>
      )}
    </>
  );
}
