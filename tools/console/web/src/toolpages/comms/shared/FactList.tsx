// A term/value list for the comms Advanced blocks: each fact a label and its words, with
// an optional path in code and a Copy button. Everything is text; a path is never a link.
import type { ReactNode } from "react";
import { CopyButton } from "../../../ui";
import styles from "./comms.module.css";

/** One fact. */
export interface Fact {
  term: string;
  value: ReactNode;
  /** A path or command shown in code after `value`, with Copy. */
  copy?: string;
}

/** The facts as a definition list. */
export function FactList({ facts }: { facts: readonly Fact[] }) {
  return (
    <dl className={styles.facts}>
      {facts.map(({ term, value, copy }) => (
        <div key={term} className={styles.fact}>
          <dt>{term}</dt>
          <dd>
            {value}
            {copy && (
              <>
                <code>{copy}</code>
                <CopyButton text={copy} />
              </>
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
