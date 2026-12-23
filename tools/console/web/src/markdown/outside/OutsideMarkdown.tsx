// Draws markdown written by someone else (a room agent's reply, which any member can post).
// Nothing in it links, loads or hides: see spellOut. Text that would be slow to parse, throws
// or has nothing to read is shown as it was typed.
import { memo } from "react";
import type { ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import type { Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { markdownComponents } from "../components";
import markdown from "../markdown.module.css";
import styles from "./outside.module.css";
import { proseText } from "./proseText";
import { spellOut } from "./spellOut";
import type { Found } from "./spellOut";

/**
 * 11 list, quote or footnote-definition markers in a row nest that deep, which takes seconds to
 * parse. Anywhere in the text: what may come before them on a line (a byte order mark, another
 * container's marker) can't be listed safely.
 */
const TOO_MANY_MARKERS =
  /(?:(?:[-+*]|\d{1,9}[.)])[ \t]+|>[ \t]*|\[\^(?:\\\S|[^\][\\\s])*\]:[ \t]*){11}/;

// No heading joins the page's outline, and none is upper-cased (`rm -rF` must stay as typed).
const Heading = ({ children }: { children?: ReactNode }) => (
  <p className={styles.heading}>{children}</p>
);
// spellOut leaves no link or image node; these make sure a missed one still can't link or load.
const Inert = ({ children }: { children?: ReactNode }) => <span>{children}</span>;

const components: Components = {
  ...markdownComponents,
  a: Inert,
  img: Inert,
  h1: Heading,
  h2: Heading,
  h3: Heading,
  h4: Heading,
  h5: Heading,
  h6: Heading,
  // Both scroll sideways when wide, so the keyboard has to reach them.
  pre: ({ children }) => (
    <pre className="panel" tabIndex={0}>
      {children}
    </pre>
  ),
  table: ({ children }) => (
    <div className={markdown.tableWrap} tabIndex={0}>
      <table>{children}</table>
    </div>
  ),
};

/** The parsed reply, or null when it has to be shown as typed. */
function parsed(text: string): ReactNode {
  const found: Found = { hasWords: false };
  try {
    // ReactMarkdown has no hooks: calling it parses here, where a throw can be caught.
    const tree = ReactMarkdown({
      children: text,
      // `~5 min or ~10` isn't struck out.
      remarkPlugins: [
        [remarkGfm, { singleTilde: false }],
        [spellOut, found],
      ],
      components,
    });
    return found.hasWords ? tree : null;
  } catch {
    return null; // nested too deep, or the parser gave up: the plain text says every word
  }
}

/** `parsed`, unless the text is one that would be slow, telling `onSpent` how long it took. */
function formatted(text: string, onSpent?: (ms: number) => void): ReactNode {
  if (TOO_MANY_MARKERS.test(text)) return null;
  const start = performance.now();
  const body = parsed(text);
  onSpent?.(performance.now() - start);
  return body;
}

export interface OutsideMarkdownProps {
  /** Untrusted. */
  text: string;
  /** Told how long parsing took, when the text was parsed. */
  onSpent?(ms: number): void;
}

/** One reply by someone else. Memoised: parsing is the cost. */
export const OutsideMarkdown = memo(function OutsideMarkdown({
  text,
  onSpent,
}: OutsideMarkdownProps) {
  const body = formatted(text, onSpent);
  if (body === null) return <div className={styles.plain}>{proseText(text)}</div>;
  return <div className={`${markdown.body} ${styles.outside}`}>{body}</div>;
});
