// The browser's own ask patterns: the list (each row can fill the test box or be removed), an add
// box, and a test box that runs a pattern on some text in the tool's child process, never here.
// Patterns are text nodes. Edits go to the draft only; the tool judges a pattern's safety on save.
import { useId, useState } from "react";
import { Button, Mark } from "../../../../ui";
import { patternLengthProblem } from "./model/rulesProblems";
import { tryPattern } from "./model/rulesApi";
import type { TryResult } from "./model/rulesApi";
import styles from "./rules.module.css";

const MAX_TRY_CHARS = 500;
const NOTE =
  "Case-insensitive regular expressions, at most 200 characters and 20 patterns. A click, key or choice whose text matches one always asks.";
const MATCH_WORDS = "✓ Matches: this would ask.";
const NO_MATCH_WORDS = "✗ No match: this wouldn't ask.";

interface PatternListProps {
  idPrefix: string;
  patterns: readonly string[];
  lockReason?: string;
  /** The tool's refusal of the list after a save. */
  error?: string;
  onAdd: (pattern: string) => void;
  onRemove: (pattern: string) => void;
}

/** The result line of a try: a word and a mark, never colour alone. */
function tryWords(result: TryResult): string {
  if (result.kind === "refused") return `✗ ${result.words}`;
  return result.matches ? MATCH_WORDS : NO_MATCH_WORDS;
}

/** The test box: a pattern, some text and a Try button. */
function TryBox({
  idPrefix,
  pattern,
  setPattern,
}: {
  idPrefix: string;
  pattern: string;
  setPattern: (text: string) => void;
}) {
  const [text, setText] = useState("");
  const [words, setWords] = useState("");
  const [isTrying, setIsTrying] = useState(false);
  const run = async () => {
    setIsTrying(true);
    setWords(tryWords(await tryPattern(pattern, text)));
    setIsTrying(false);
  };
  return (
    <div className={styles.tryBox}>
      <label htmlFor={`${idPrefix}-try-pattern`}>Pattern</label>
      <input
        id={`${idPrefix}-try-pattern`}
        className={styles.input}
        value={pattern}
        onChange={(event) => setPattern(event.target.value)}
      />
      <label htmlFor={`${idPrefix}-try-text`}>Text to try</label>
      <input
        id={`${idPrefix}-try-text`}
        className={styles.input}
        value={text}
        maxLength={MAX_TRY_CHARS}
        onChange={(event) => setText(event.target.value)}
      />
      <Button
        pending={isTrying}
        quietReason={pattern === "" ? "Type a pattern first" : undefined}
        onClick={() => void run()}
      >
        Try it
      </Button>
      <p role="status" className={styles.status}>
        {words}
      </p>
    </div>
  );
}

/** The ask patterns block. */
export function PatternList({
  idPrefix,
  patterns,
  lockReason,
  error,
  onAdd,
  onRemove,
}: PatternListProps) {
  const addId = useId();
  const [text, setText] = useState("");
  const [tryPatternText, setTryPatternText] = useState("");
  const problem = text === "" ? null : patternLengthProblem(text, patterns);
  const isAddable = text.trim() !== "" && problem === null && !lockReason;
  const add = () => {
    if (!isAddable) return;
    onAdd(text);
    setText("");
  };
  return (
    <div className={styles.group}>
      <h4 className={styles.groupHead}>
        Also ask when the text matches <span className={styles.quiet}>· {patterns.length}</span>
      </h4>
      <p className={styles.quiet}>{NOTE}</p>
      {patterns.length === 0 && <p className={styles.quiet}>none</p>}
      <ul className={styles.rows}>
        {patterns.map((pattern) => (
          <li key={pattern} className={styles.patternRow}>
            <code>{pattern}</code>
            <span className={styles.rowActs}>
              <Button onClick={() => setTryPatternText(pattern)}>
                Try<span className="sr-only"> pattern {pattern}</span>
              </Button>
              <Button quietReason={lockReason} onClick={() => onRemove(pattern)}>
                Remove<span className="sr-only"> pattern {pattern}</span>
              </Button>
            </span>
          </li>
        ))}
      </ul>
      <div className={styles.addRow}>
        <label htmlFor={addId} className={styles.addLabel}>
          Add a pattern
        </label>
        <input
          id={addId}
          className={styles.input}
          value={text}
          placeholder="\bcancel\b"
          disabled={Boolean(lockReason)}
          aria-invalid={problem ? true : undefined}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            add();
          }}
        />
        <Button
          quietReason={isAddable ? undefined : (lockReason ?? "Type a pattern first")}
          onClick={add}
        >
          Add
        </Button>
      </div>
      {problem && (
        <p className={styles.problem}>
          <Mark shape="cross" /> {problem}
        </p>
      )}
      {error && (
        <p className={styles.problem}>
          <Mark shape="cross" /> {error}
        </p>
      )}
      <TryBox idPrefix={idPrefix} pattern={tryPatternText} setPattern={setTryPatternText} />
    </div>
  );
}
