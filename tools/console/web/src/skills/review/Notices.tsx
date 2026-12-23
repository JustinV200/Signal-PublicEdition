// What stands above a review's files: a change since the last look, SKILL.md's keys, and the
// notices. A key or a path is someone else's text, so each gets a row of its own and is never
// part of one of our sentences.
import { useEffect, useRef } from "react";
import type { SkillKeys } from "./reading/skillKeys";
import { CutName } from "./ReviewFacts";
import { isKeyWarning } from "./warnings";
import styles from "./review.module.css";

const CHANGED_WORDS = "Changed since you reviewed. Nothing was installed. This is the new review.";
const NO_KEYS_WORDS = "SKILL.md sets no keys.";

/** One line of something the owner should know, in the banner look. */
export function Banner({ words, isNews = false }: { words: string; isNews?: boolean }) {
  return (
    <p
      className={isNews ? `${styles.banner} anim-fade` : styles.banner}
      role={isNews ? "status" : undefined}
    >
      <span aria-hidden="true">!</span>
      <span className={styles.ordered}>{words}</span>
    </p>
  );
}

/** How many keys there are, and whether any does more than describe the skill. */
function keysWords(count: number, isPlain: boolean): string {
  const noun = count === 1 ? "key" : "keys";
  // Said because a re-import's file opens on its diff, which counts other lines.
  const sets = `SKILL.md sets ${count} ${noun}, each with its line number in SKILL.md`;
  if (isPlain) return `${sets}:`;
  return `${sets}. At least one is more than a description, so it may change what the skill can do. Read its whole value in SKILL.md: open the whole file, since a value can go on past the lines shown.`;
}

/** SKILL.md's keys, each on a row with its line number, or why they can't be shown. */
export function KeyRows({ keys }: { keys: SkillKeys }) {
  if (keys.kind === "blocked") return <Banner words={keys.why} />;
  if (!keys.keys.length) return <p className={styles.note}>{NO_KEYS_WORDS}</p>;
  const isPlain = !isKeyWarning(keys);
  const words = keysWords(keys.keys.length, isPlain);
  return (
    <div className={styles.keys}>
      {isPlain ? <p className={styles.note}>{words}</p> : <Banner words={words} />}
      <pre className={styles.code}>
        {keys.keys.map(({ key, line }) => (
          <span
            key={line}
            className={`${styles.line} ${styles.keyLine}`}
            data-at={line}
            data-key=""
          >
            {key}
          </span>
        ))}
      </pre>
    </div>
  );
}

/**
 * The banner over a re-opened review, and the paths that changed, one a row. Each new one
 * takes the page and the focus, since the reply that brought it was asked for at the bottom.
 */
export function ChangedNotice({ paths }: { paths: readonly string[] }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    box.current?.scrollIntoView({ block: "start" });
    box.current?.focus({ preventScroll: true });
  }, [paths]);
  return (
    <div ref={box} tabIndex={-1}>
      <Banner words={CHANGED_WORDS} isNews />
      {paths.length > 0 && (
        <>
          <p className={styles.note}>Changed files:</p>
          <ul className={styles.paths}>
            {paths.map((path, index) => (
              <li key={index}>
                <CutName text={path} className={styles.path} />
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
