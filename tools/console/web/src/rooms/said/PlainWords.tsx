// Someone's words as typed, in one box marked `data-words`: everything a member wrote is inside
// it, and nothing of the console's is. Text nodes only. Part of rooms/said.
import { memo } from "react";
import { proseText } from "../../markdown";
import { FoldButton, useFold } from "./FoldButton";
import styles from "./said.module.css";
import { foldAt, mentionParts } from "./words";

const NO_LABELS: readonly string[] = [];

/** Said instead of a box when there is nothing to put in it. */
export function Unshown() {
  return <div className={styles.note}>? This message couldn&apos;t be shown.</div>;
}

export interface PlainWordsProps {
  /** Untrusted. */
  text: string | null;
  /** Your own chat and asks: a filled box on the right, not a quote on the left. */
  isMine?: boolean;
  /** Untrusted words in bold before the text (an option's label). */
  lead?: string;
  yourLabels?: readonly string[];
}

/** One box of plain words, folded when long. Memoised: `now` redraws every run. */
export const PlainWords = memo(function PlainWords(props: PlainWordsProps) {
  const { text, isMine = false, lead, yourLabels = NO_LABELS } = props;
  const [isOpen, setOpen] = useFold();
  if (!text && !lead) return <Unshown />;
  const source = text ?? "";
  const cut = foldAt(source);
  const shown = isOpen || cut === null ? source : source.slice(0, cut);
  const Box = isMine ? "div" : "blockquote";
  return (
    <>
      <Box data-words dir="auto" className={isMine ? styles.mineWords : styles.quote}>
        {lead && <strong>{proseText(lead)} </strong>}
        {mentionParts(shown, yourLabels).map((part, i) =>
          part.isMention ? (
            <strong key={i} className={styles.mention}>
              {proseText(part.text)}
            </strong>
          ) : (
            proseText(part.text)
          ),
        )}
      </Box>
      {cut !== null && (
        <FoldButton isOpen={isOpen} onToggle={() => setOpen(!isOpen)} text={source} />
      )}
    </>
  );
});
