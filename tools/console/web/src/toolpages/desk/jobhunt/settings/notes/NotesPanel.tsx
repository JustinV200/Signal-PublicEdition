// "Send info to jobhunt": a note box with an optional attached file, then the active notes.
// Send uploads the file first (the server saves it and answers its name), then posts the note
// with that name; every future run reads the notes. Only this PC's console can add them.
// Notes and file names are text nodes.
import { useRef, useState } from "react";
import { postToolAction, postToolFile } from "../../../../../api";
import { Button, Mark } from "../../../../../ui";
import desk from "../../../desk.module.css";
import type { Limits, OwnerNote } from "../parseRunSettings";
import styles from "../settings.module.css";
import { NoteList } from "./NoteList";

const NOTES_PATH = "/api/tools/jobhunt/notes";
const ATTACHMENT_PATH = "/api/tools/jobhunt/attachment";
const NOTE_REMOVE_PATH = "/api/tools/jobhunt/notes/remove";
const FILE_HINT =
  "PDF, Word, Markdown or text, up to 5 MB. Runs read it; to change the resume they upload, replace it in resume/.";
const ACCEPT = ".pdf,.docx,.md,.txt";

interface NotesPanelProps {
  notes: readonly OwnerNote[];
  notesUnreadable: number;
  limits: Limits;
  /** Reads the settings again after a write. */
  onChanged: () => void;
}

const failure = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** The saved name the attachment route answers, or null. */
function savedName(reply: unknown): string | null {
  const file =
    typeof reply === "object" && reply !== null ? (reply as { file?: unknown }).file : null;
  return typeof file === "string" ? file : null;
}

/** The box and the list. */
export function NotesPanel({ notes, notesUnreadable, limits, onChanged }: NotesPanelProps) {
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const clean = text.trim();
  const isFull = notes.length >= limits.maxNotes;
  const why = isFull
    ? `${limits.maxNotes} notes is the most: remove an old one first`
    : clean === ""
      ? "Type a note first"
      : undefined;

  const dropFile = () => {
    setFile(null);
    if (picker.current) picker.current.value = "";
  };

  const send = async () => {
    setIsSending(true);
    setError(null);
    try {
      const name = file ? await upload(file) : null;
      await postToolAction(NOTES_PATH, name ? { text: clean, file: name } : { text: clean });
      setText("");
      dropFile();
      onChanged();
    } catch (problem) {
      setError(failure(problem));
    }
    setIsSending(false);
  };

  const remove = async (id: string) => {
    setError(null);
    try {
      await postToolAction(NOTE_REMOVE_PATH, { id });
      onChanged();
    } catch (problem) {
      setError(failure(problem));
    }
  };

  return (
    <section className={desk.block}>
      <h3 className={desk.subhead}>Send info to jobhunt</h3>
      <label htmlFor="jh-note" className={styles.quiet}>
        A note every future run reads
      </label>
      <textarea
        id="jh-note"
        className={styles.textarea}
        rows={3}
        maxLength={limits.noteChars}
        placeholder="e.g. focus on part-time roles this week"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <p className={styles.quiet} aria-live="off">
        {text.length}/{limits.noteChars}
      </p>
      <div className={styles.addRow}>
        <label htmlFor="jh-note-file" className={styles.addLabel}>
          Attach a file
        </label>
        <input
          id="jh-note-file"
          ref={picker}
          type="file"
          accept={ACCEPT}
          className={styles.fileInput}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        {file && (
          <span className={styles.chip}>
            <span>{file.name}</span>
            <button
              type="button"
              className={styles.chipRemove}
              aria-label={`Remove ${file.name}`}
              title={`Remove ${file.name}`}
              onClick={dropFile}
            >
              <span aria-hidden="true">✕</span>
            </button>
          </span>
        )}
      </div>
      <p className={styles.quiet}>{FILE_HINT}</p>
      <div className={styles.addRow}>
        <Button primary pending={isSending} quietReason={why} onClick={() => void send()}>
          Send
        </Button>
        {isFull && <span className={styles.quiet}>{why}</span>}
      </div>
      {error && (
        <p className={desk.errorWords} role="alert">
          <Mark shape="cross" /> {error}
        </p>
      )}
      <NoteList notes={notes} onRemove={remove} />
      <p className={styles.quiet}>
        Every future run reads these. Only this PC's console can add them.
      </p>
      {notesUnreadable > 0 && (
        <p className={styles.warning}>
          <Mark shape="diamond" /> {notesUnreadable} {notesUnreadable === 1 ? "line" : "lines"} of
          run-notes.jsonl couldn't be read.
        </p>
      )}
    </section>
  );
}

/** Uploads `file` and answers the name the server saved it under. */
async function upload(file: File): Promise<string> {
  const reply = await postToolFile(
    `${ATTACHMENT_PATH}?name=${encodeURIComponent(file.name)}`,
    file,
  );
  const name = savedName(reply);
  if (!name) throw new Error("the attachment was saved but the server didn't name it");
  return name;
}
