// Settings > Models, "Where models run": a row per source with its switch and its state in
// words, the local server's warnings and address, and "Check again".
import { useRef, useState } from "react";
import type { CatalogSource, ModelSettings, SourceName } from "../../../api";
import { InlineConfirm } from "../../../settingskit";
import { useStore } from "../../../state";
import { Button, Switch } from "../../../ui";
import { Line } from "../Line";
import styles from "../settings.module.css";
import type { CatalogState } from "../useCatalog";
import type { SaveChoice } from "../useChoices";
import { useSave } from "../useSave";
import { LocalAddress } from "./LocalAddress";
import * as words from "./sourceWords";

interface SourceRowsProps {
  settings: ModelSettings;
  list: CatalogState;
  save: SaveChoice;
}

const RUNS_ELSEWHERE = /^(local|codex)\//;

/** Claude off asks first when Local could take over: who runs on Claude now. */
function useClaudeQuestion(): string {
  const tree = useStore().state.agents.tree;
  const isOnClaude = (node: { isLive: boolean; model: string | null }) =>
    node.isLive && !RUNS_ELSEWHERE.test(node.model ?? "");
  const hasMain = Boolean(tree?.main && isOnClaude(tree.main));
  return words.claudeOffQuestion(hasMain, tree?.managers.filter(isOnClaude).length ?? 0);
}

export function SourceRows({ settings, list, save }: SourceRowsProps) {
  const { run, problem, isSaving } = useSave();
  const [isAsking, setIsAsking] = useState(false);
  const claudeSwitch = useRef<HTMLSpanElement>(null);
  const question = useClaudeQuestion();

  const set = (name: SourceName, isOn: boolean) =>
    void run(() => save(`source.${name}`, isOn), isOn ? "Off" : "On");
  const flip = (name: SourceName, isOn: boolean) => {
    if (isSaving) return;
    // Asked only when something else could run; otherwise the switch is off anyway.
    const hasOther = settings.sources.codex || settings.sources.local;
    if (name === "claude" && !isOn && hasOther) return setIsAsking(true);
    set(name, isOn);
  };
  const answer = (isYes: boolean) => {
    setIsAsking(false);
    claudeSwitch.current?.querySelector("button")?.focus();
    if (isYes) set("claude", false);
  };

  return (
    <section className={styles.group} aria-labelledby="models-sources">
      <div className={styles.titleRow}>
        <h3 id="models-sources">Where models run</h3>
        <Button onClick={() => !list.isChecking && void list.reload(true)}>
          {list.isChecking ? "Checking…" : "Check again"}
        </Button>
      </div>
      {words.SHOWN_SOURCES.map((name) => {
        const reason = words.offReason(name, settings, list.error ? null : list.catalog);
        // While the list is being read, the switch is off without claiming the daemon is down.
        const isReading = !list.catalog && !list.error;
        const switchReason = isReading && reason ? "Reading…" : reason;
        return (
          <div key={name} className={styles.source}>
            <h4>
              {words.SOURCE_TITLES[name]}
              {name === "local" && <span className={styles.says}> models on this PC</span>}
            </h4>
            <span ref={name === "claude" ? claudeSwitch : undefined}>
              <Switch
                label={words.SOURCE_TITLES[name]}
                isOn={settings.sources[name]}
                onChange={(isOn) => flip(name, isOn)}
                disabledReason={switchReason ?? undefined}
              />
            </span>
            <div className={styles.words}>
              <State name={name} settings={settings} list={list} />
              {!isReading && reason && <p className={styles.hint}>{reason}</p>}
              {name === "claude" && isAsking && (
                <InlineConfirm question={question} onAnswer={answer} />
              )}
              {name === "local" && <LocalExtras settings={settings} list={list} save={save} />}
            </div>
          </div>
        );
      })}
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </section>
  );
}

interface StateProps {
  name: SourceName;
  settings: ModelSettings;
  list: CatalogState;
}

function State({ name, settings, list }: StateProps) {
  const source: CatalogSource | undefined = list.catalog?.sources.find((s) => s.source === name);
  if (list.error) return <Line shape="dashedRing">{`Not read yet: ${list.error}.`}</Line>;
  if (!source) return <Line shape="half">Reading…</Line>;
  const isOn = settings.sources[name];
  const lines = {
    claude: () => words.claudeLine(source, isOn),
    codex: () => words.codexLine(source, isOn),
    local: () => words.localLine(source, isOn, words.shownAddress(settings.localUrl)),
  };
  const line = lines[name]();
  return <Line shape={line.shape}>{line.words}</Line>;
}

/** Local's warnings (shown on or off) and its address. */
function LocalExtras({ settings, list, save }: SourceRowsProps) {
  const warnings = list.catalog?.sources.find((s) => s.source === "local")?.warnings ?? [];
  return (
    <>
      {warnings.map((warning) => (
        <Line key={warning} shape="diamond" isWarning>
          <>
            <b>Warning:</b> {warning}
            {warning.startsWith(words.NETWORK_WARNING_START) &&
              " Signal only uses it from this PC, and changes nothing there."}
          </>
        </Line>
      ))}
      <LocalAddress
        url={settings.localUrl}
        save={save}
        offReason={
          list.error
            ? "The sessions daemon isn't answering, so the address can't be checked."
            : null
        }
        onSaved={() => void list.reload(true)}
      />
    </>
  );
}
