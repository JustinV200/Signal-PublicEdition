// The Browser view (ds5 3): a summary line, the rules editor (what Claude may open and what still
// asks; the page's only buttons write there, through the tool's own dialog), then what it saved
// and whether sign-ins are saved. The browser itself acts only through Claude's tool calls.
// Download names are text.
import { useMemo } from "react";
import { partError } from "../../../api";
import { ListStateBlock } from "../../frame";
import type { ListState } from "../../frame";
import styles from "../desk.module.css";
import { FileTable, formatSize, whenWords } from "../shared";
import { isNoSiteAllowed, summaryWords } from "./browserWords";
import { parseBrowserView } from "./parse";
import type { BrowserView as View } from "./parse";
import { RulesEditor } from "./rules/RulesEditor";

const FIRST_ROWS = 10;

function DownloadsBlock({ view, state }: { view: View; state: ListState }) {
  const { downloads } = view;
  const rows = downloads.files.map((file) => ({
    key: `${file.name}-${file.modified}`,
    name: file.name,
    figure: formatSize(file.bytes),
    when: whenWords(file.modified),
  }));
  const isEverythingEmpty = isNoSiteAllowed(view) && rows.length === 0;
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>
        Downloads{" "}
        <span className={styles.quiet}>
          · {downloads.total} {downloads.total === 1 ? "file" : "files"}
        </span>
      </h3>
      {isEverythingEmpty && state.empty}
      {!isEverythingEmpty && rows.length === 0 && (
        <p className={styles.quiet}>nothing downloaded yet</p>
      )}
      {rows.length > 0 && <FileTable rows={rows} first={FIRST_ROWS} />}
      {downloads.isEnabled === false && (
        <p className={styles.quiet}>downloads are off: every download is refused.</p>
      )}
      <p className={styles.quiet}>
        In <code>{downloads.folder}</code>: saved only from allowed sites, never opened or run;
        names are the pages&apos; own.
      </p>
    </section>
  );
}

function SignInsBlock({ view }: { view: View }) {
  const { cookies } = view;
  const saved = cookies
    ? `Saved ${whenWords(cookies.modified)} on the last clean close (${formatSize(cookies.bytes)}); restored at the next launch.`
    : "None saved yet: the browser writes them when it closes cleanly.";
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>Saved sign-ins</h3>
      <p className={styles.quiet}>{saved}</p>
      <p className={styles.quiet}>Encrypted for your Windows login; never shown here.</p>
    </section>
  );
}

/** The Browser sheet's content. */
export function BrowserView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseBrowserView(data), [data]);
  if (!view) return state.empty;
  return (
    <div className={styles.view}>
      {!view.check.isOk && (
        <ListStateBlock
          kind="error"
          name="Browser"
          error={partError(view.check.words, view.check.fix ?? "")}
          onCheckAgain={state.refresh}
        />
      )}
      <div className={styles.summary}>
        <p>{summaryWords(view)}</p>
      </div>
      <RulesEditor initial={view.rules} onSaved={state.checkAgain} />
      <DownloadsBlock view={view} state={state} />
      <SignInsBlock view={view} />
    </div>
  );
}
