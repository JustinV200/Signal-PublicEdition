// KeyForge's Advanced block (ds5 5): the two commands with Copy and the notes that go with
// them, then the tokenizer, the GPU line, and the output folder and config file as paths with Copy. Text only.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import styles from "../desk.module.css";
import { PathRow } from "../shared";
import { parseKeyforgeAdvanced } from "./parse";

/** Label and command, as the mockup labels them. */
const COMMANDS: readonly (readonly [string, string])[] = [
  ["Timings to CSV", "uv run --project tools/keyforge keyforge synth notes.txt"],
  ["Type it", "uv run --project tools/keyforge keyforge type notes.txt --wpm 60 --countdown 5"],
];
const TOKENIZER = "microsoft/deberta-v3-base";
const LOAD_NOTE =
  "synth and type load the model every run (10 to 30 s on CPU); the window loads it once.";
const WPM_NOTE = "The baseline is 40 WPM; the window's slider runs from 20 to 200.";
const FOCUS_NOTE = "type presses real keys, so the target window must keep focus.";
const GPU_WORDS =
  "CUDA is used when the tool's torch can see it; not checked here (it needs the model's venv). See the README for the CUDA build.";

/** The block. */
export function KeyforgeAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseKeyforgeAdvanced(data.extra), [data.extra]);
  return (
    <div className={styles.advanced}>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Commands</h3>
        <dl className={styles.facts}>
          {COMMANDS.map(([label, text]) => (
            <PathRow key={label} label={label} path={text} />
          ))}
        </dl>
        <p className={styles.quiet}>
          {LOAD_NOTE} {WPM_NOTE} {FOCUS_NOTE}
        </p>
      </section>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Model</h3>
        <dl className={styles.facts}>
          <dt>Tokenizer</dt>
          <dd>
            <code>{TOKENIZER}</code> · in the Hugging Face cache
          </dd>
          <dt>GPU</dt>
          <dd>{GPU_WORDS}</dd>
          {extra && <PathRow label="Output folder" path={extra.outputDir} />}
          {extra && (
            <PathRow
              label="Config"
              path={extra.configFile}
              extra={extra.isConfigPresent ? "present" : "not created yet"}
            />
          )}
        </dl>
      </section>
    </div>
  );
}
