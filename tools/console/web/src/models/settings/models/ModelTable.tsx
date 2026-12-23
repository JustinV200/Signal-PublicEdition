// Settings > Models, "Models": a fold per source, closed at first. Tiers to confirm are
// counted, and confirmed, once per ranking row ("Opus" and "Opus, 1M context" share one).
import type { CatalogModel, ModelSettings } from "../../../api";
import { Button } from "../../../ui";
import { Line } from "../Line";
import { modelsOf, nameOf } from "../modelNames";
import styles from "../settings.module.css";
import { SHOWN_SOURCES, SOURCE_TITLES } from "../sources/sourceWords";
import type { CatalogState } from "../useCatalog";
import type { SaveChoice } from "../useChoices";
import { ModelTableRow } from "./ModelTableRow";

/** The refs that carry a ranking row's Confirm: the first model using each agent-ranked row. */
export function confirmRefs(models: readonly CatalogModel[]): Set<string> {
  const first = new Map<string, string>();
  for (const { rankedAs, isAgentRanked, ref } of models)
    if (rankedAs && isAgentRanked && !first.has(rankedAs)) first.set(rankedAs, ref);
  return new Set(first.values());
}

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** The abliterated model whose pin names `model` as its normal version. */
function variantOf(
  model: CatalogModel,
  models: readonly CatalogModel[],
  settings: ModelSettings,
): { other: CatalogModel; isOn: boolean } | null {
  const pairs = models.filter((other) => other.pin?.normal === model.ref);
  const on = pairs.find((other) => settings.abliterated.variant[model.ref] === other.ref);
  const other = on ?? pairs[0];
  return other ? { other, isOn: on !== undefined } : null;
}

interface ModelTableProps {
  list: CatalogState;
  settings: ModelSettings;
  save: SaveChoice;
}

export function ModelTable({ list, settings, save }: ModelTableProps) {
  const { catalog, error } = list;
  return (
    <section className={styles.group} aria-labelledby="models-list">
      <h3 id="models-list">Models</h3>
      {!catalog && !error && <Line shape="half">Reading the models…</Line>}
      {error && (
        <>
          <Line shape="cross" role="alert">
            {`Couldn't read the models: ${error}. The settings above still save.`}
          </Line>
          <Button onClick={() => void list.reload()}>Try again</Button>
        </>
      )}
      {catalog &&
        SHOWN_SOURCES.map((name) => {
          const models = modelsOf(catalog, name);
          const toConfirm = confirmRefs(models);
          const found = catalog.sources.find((source) => source.source === name);
          const problem = found?.problem;
          return (
            <details key={name} className={styles.fold}>
              <summary>
                <b>{SOURCE_TITLES[name]}</b> · {count(models.length, "model")}
                {toConfirm.size > 0 && ` · ${count(toConfirm.size, "tier")} to confirm`}
              </summary>
              {models.length === 0 ? (
                <p className={styles.hint}>{problem ?? "No models."}</p>
              ) : (
                <ul className={styles.models}>
                  {models.map((model) => (
                    <ModelTableRow
                      key={model.ref}
                      model={model}
                      source={name}
                      canConfirm={toConfirm.has(model.ref)}
                      reload={list.reload}
                      refresh={list.refresh}
                      variant={variantOf(model, models, settings)}
                      normalName={model.pin?.normal ? nameOf(model.pin.normal, catalog) : null}
                      cantRun={found?.isInstalled === false ? (problem ?? null) : null}
                      save={save}
                    />
                  ))}
                </ul>
              )}
            </details>
          );
        })}
    </section>
  );
}
