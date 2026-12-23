// KeyForge's view (ds5 5): a summary line with `Open the window`, then three blocks: the model
// (ready, or what is missing and where it goes), the adapters and the output CSVs. File and
// folder names are text. A model that isn't in place turns the button off with its reason.
import { useMemo, useState } from "react";
import { partError, postToolAction } from "../../../api";
import { Button } from "../../../ui";
import type { ListState } from "../../frame";
import styles from "../desk.module.css";
import { FileTable, formatSize, StateTag, whenWords } from "../shared";
import type { FileRow } from "../shared";
import { isModelMissing, summaryWords } from "./keyforgeWords";
import { parseKeyforgeView } from "./parse";
import type { KeyforgeFile, KeyforgeView as View } from "./parse";

const OPEN_PATH = "/api/tools/keyforge/open";
const FIRST_ROWS = 10;
const NO_ADAPTERS = "no adapters: the window's User list shows the base model only";
const MODEL_ORIGIN = "They come from the training repo's pipeline and never go in this repo.";

const rowsFor = (files: KeyforgeFile[], figure: (file: KeyforgeFile) => string): FileRow[] =>
  files.map((file) => ({
    key: file.name,
    name: file.name,
    figure: figure(file),
    when: whenWords(file.modified),
  }));

function ModelBlock({ view }: { view: View }) {
  const { checkpoint, stats } = view.modelFiles;
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>
        Model <code>{view.modelDir}</code>
      </h3>
      {isModelMissing(view) ? (
        <>
          <p>
            <StateTag shape="cross" word={view.check.words} />
          </p>
          <p className={styles.quiet}>
            Put best_model.pt and cont_stats.json in {view.modelDir}, or set model_dir in Settings.{" "}
            {MODEL_ORIGIN}
          </p>
        </>
      ) : (
        <p>
          <StateTag shape="check" word="ready" />{" "}
          <span className={styles.quiet}>
            best_model.pt {formatSize(checkpoint ?? 0)} · cont_stats.json {formatSize(stats ?? 0)} ·{" "}
            {view.isTokenizerCached ? "tokenizer cached" : "tokenizer downloads on the first run"}
          </span>
        </p>
      )}
    </section>
  );
}

function OutputBlock({ view, state }: { view: View; state: ListState }) {
  const rows = rowsFor(view.output.files, (file) =>
    file.rows === null ? "" : `${file.rows.toLocaleString("en-US")} rows`,
  );
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>
        Output CSVs <code>{view.output.dir}</code>
      </h3>
      {rows.length === 0 ? state.empty : <FileTable rows={rows} first={FIRST_ROWS} />}
    </section>
  );
}

/** The KeyForge sheet's content. */
export function KeyforgeView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseKeyforgeView(data), [data]);
  const [isOpening, setIsOpening] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  if (!view) return state.empty;

  const open = async () => {
    setIsOpening(true);
    setFailure(null);
    try {
      await postToolAction(OPEN_PATH, {});
    } catch (error) {
      setFailure(partError(error instanceof Error ? error.message : String(error)).error);
    } finally {
      setIsOpening(false);
    }
  };

  return (
    <div className={styles.view}>
      <div className={styles.summary}>
        <p>{summaryWords(view)}</p>
        <span className={styles.acts}>
          <Button
            pending={isOpening}
            disabledReason={isModelMissing(view) ? "put the model files in place first" : undefined}
            onClick={() => void open()}
          >
            Open the window
          </Button>
        </span>
      </div>
      {failure && <p className={styles.errorWords}>failed: {failure}</p>}
      <ModelBlock view={view} />
      <section className={styles.block}>
        <h3 className={styles.subhead}>
          Adapters <code>{view.usersDir}</code>
        </h3>
        {view.adapters.length === 0 ? (
          <p className={styles.quiet}>{NO_ADAPTERS}</p>
        ) : (
          <FileTable rows={rowsFor(view.adapters, (f) => formatSize(f.bytes))} first={FIRST_ROWS} />
        )}
      </section>
      <OutputBlock view={view} state={state} />
    </div>
  );
}
