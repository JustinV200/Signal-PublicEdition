// One import waiting for approval (ds2 2): `◐ Not approved`, its name and where it came
// from, with Review and Remove. A record that can't be read says why and only offers Remove.
// Remove asks first, under the row, so the buttons never move.
import { useState } from "react";
import { Button, Mark } from "../../../../ui";
import { RemoveQuestion } from "../../../../skills";
import type { PendingImport } from "../../../../api";
import { originWords } from "./listModel";
import styles from "./list.module.css";

interface PendingRowProps {
  row: PendingImport;
  onReview: (name: string) => void;
  onRemove: (name: string) => void;
}

/** A Not approved row. */
export function PendingRow({ row, onReview, onRemove }: PendingRowProps) {
  const [isAsking, setIsAsking] = useState(false);
  const ask = () => setIsAsking(true);
  const question = isAsking && (
    <span className={styles.note}>
      <RemoveQuestion
        onYes={() => {
          setIsAsking(false);
          onRemove(row.name);
        }}
        onNo={() => setIsAsking(false)}
      />
    </span>
  );
  if (row.problem) {
    return (
      <li className={styles.row}>
        <span className={styles.name}>{row.name}</span>
        <span className={styles.errWord}>
          <Mark shape="cross" /> Can&apos;t read this import: {row.problem}
        </span>
        <span className={styles.side}>
          <Button onClick={ask}>Remove</Button>
        </span>
        {question}
      </li>
    );
  }
  return (
    <li className={styles.row}>
      <span className={styles.name}>{row.name}</span>
      <span className={styles.warnWord}>
        <Mark shape="half" /> Not approved
      </span>
      <span className={styles.side}>
        <Button primary onClick={() => onReview(row.name)}>
          Review
        </Button>
        <Button onClick={ask}>Remove</Button>
      </span>
      <span className={styles.note}>{originWords(row.source)}</span>
      {question}
    </li>
  );
}
