// One position's reasoning on the trading page (ds5 1): the one-line reason under its figures
// and a `More reasoning` disclosure with the plain sections, the decider's own words and the
// reviewer's verdict. Collapsed by default, no saved choice; the panel is always rendered
// (hidden while closed) so `aria-controls` resolves. All daemon text is a text node.
import { useId, useState } from "react";
import { Mark } from "../../../ui";
import deskStyles from "../desk.module.css";
import type { Book, Position, Reasoning } from "./parse";
import styles from "./reasoning.module.css";
import { reasoningLine, reasoningNote, reasoningRows } from "./reasoningWords";

interface ReasoningFoldProps {
  position: Position;
  reasoning: Reasoning;
  book: Book;
}

/** The one-liner and the disclosure for one position. */
export function ReasoningFold({ position, reasoning, book }: ReasoningFoldProps) {
  const panelId = useId();
  const [isOpen, setIsOpen] = useState(false);
  const { line, label } = reasoningLine(reasoning);
  const note = reasoningNote(reasoning);
  // A plain text button, not ui/Button (that is for bordered actions).
  return (
    <div className={styles.reasoning}>
      {line && (
        <p className={styles.line}>
          {line}
          {label && <span className={deskStyles.quiet}> ({label})</span>}
        </p>
      )}
      <button
        type="button"
        className={styles.toggle}
        aria-expanded={isOpen}
        aria-controls={panelId}
        // Starts with the visible words (label-in-name) and names the symbol.
        aria-label={`More reasoning for ${position.symbol}`}
        title={isOpen ? "Hide the full reasoning" : "Show the full reasoning"}
        onClick={() => setIsOpen(!isOpen)}
      >
        <span className={styles.caret} aria-hidden="true">
          <Mark shape="triangle" />
        </span>
        <span className={styles.words}>More reasoning</span>
      </button>
      <div id={panelId} className={styles.panel} hidden={!isOpen}>
        {note && <p className={deskStyles.quiet}>{note}</p>}
        <dl className={styles.sections}>
          {reasoningRows(position, reasoning, book).flatMap((row) => [
            <dt key={`${row.label}-term`}>{row.label}</dt>,
            <dd key={`${row.label}-text`}>{row.text}</dd>,
          ])}
        </dl>
      </div>
    </div>
  );
}
