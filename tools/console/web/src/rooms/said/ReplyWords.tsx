// A room agent's reply: another member's markdown, drawn by OutsideMarkdown (nothing in it
// links or loads) inside one `data-words` box. Cut before it is parsed; plain text when it is
// too long or the thread has been slow to format. Part of rooms/said.
import { memo, useCallback, useState } from "react";
import { OutsideMarkdown, proseText } from "../../markdown";
import { FoldButton, useFold } from "./FoldButton";
import { Unshown } from "./PlainWords";
import styles from "./said.module.css";
import { foldAt, isSpent, spend } from "./words";
import type { FormatBudget } from "./words";

/** A longer reply opens as plain text: parsing it could hold the page. */
const FORMAT_MAX = 8000;

/** `text` is untrusted markdown. */
export const ReplyWords = memo(function ReplyWords({
  text,
  budget,
}: {
  text: string | null;
  budget: FormatBudget;
}) {
  const [isOpen, setOpen] = useFold();
  // Decided once, so a reply already formatted stays as it was drawn.
  const [isTooSlow] = useState(() => isSpent(budget));
  const onSpent = useCallback((ms: number) => spend(budget, ms), [budget]);
  if (!text) return <Unshown />;
  const cut = foldAt(text);
  const shown = isOpen || cut === null ? text : text.slice(0, cut);
  const isLong = shown.length > FORMAT_MAX;
  return (
    <>
      <blockquote data-words dir="auto" className={styles.reply}>
        {isTooSlow || isLong ? (
          <div className={styles.plain}>{proseText(shown)}</div>
        ) : (
          <OutsideMarkdown text={shown} onSpent={onSpent} />
        )}
      </blockquote>
      {isTooSlow && (
        <div className={styles.note}>? Shown as plain text: this thread is slow to format.</div>
      )}
      {cut !== null && (
        <FoldButton
          isOpen={isOpen}
          onToggle={() => setOpen(!isOpen)}
          text={text}
          note={text.length > FORMAT_MAX ? ", as plain text" : ""}
        />
      )}
    </>
  );
});
