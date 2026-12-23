// One model of the list: its name, tier and facts. "Confirm tier" on an agent's ranking,
// "Edit tier" on a local model (Claude's order is fixed).
import { useRef, useState } from "react";
import { saveRanking } from "../../../api";
import type { CatalogModel, SourceName } from "../../../api";
import { Button, StateTag } from "../../../ui";
import { Line } from "../Line";
import { MODEL_MEANINGS } from "../../modelWords";
import styles from "../settings.module.css";
import { failureWords } from "../useSave";
import { PinPart } from "./PinPart";
import { rankingProblem, TierForm } from "./TierForm";
import { VariantChoice } from "./VariantChoice";
import type { SaveChoice } from "../useChoices";

const ABLITERATED =
  "Runs only when you pick it. It finds files by name and reads them, nothing else, unless you allow more in Advanced.";

interface ModelTableRowProps {
  model: CatalogModel;
  source: SourceName;
  /** It is the one model that carries its ranking row's Confirm. */
  canConfirm: boolean;
  reload: () => Promise<boolean>;
  refresh: () => Promise<boolean>;
  /** The abliterated model pinned as this one's version, and whether that version is on. */
  variant: { other: CatalogModel; isOn: boolean } | null;
  /** This abliterated model's normal version, in words. */
  normalName: string | null;
  /** Why no local agent can run here at all. */
  cantRun?: string | null;
  save: SaveChoice;
}

/** "Opus, for hard and long tasks" for Claude; context and loaded state for a local model. */
function factsOf(model: CatalogModel, source: SourceName): string {
  if (source === "claude") return MODEL_MEANINGS[model.ref] ?? "";
  const context =
    model.context !== null ? `${model.context.toLocaleString("en-US")} tokens of context` : null;
  const loaded = model.isLoaded === null ? null : model.isLoaded ? "loaded" : "not loaded";
  return [context, loaded].filter(Boolean).join(" · ");
}

function useOfModel(model: CatalogModel): string {
  // Unpinned, its pin part says why it can't run.
  if (model.isAbliterated) return model.pin?.state === "pinned" ? ABLITERATED : "";
  const review = model.tier === null ? ", but it can't review ranked models' work" : "";
  return `Can be: Main and managers${review}`;
}

export function ModelTableRow(props: ModelTableRowProps) {
  const { model, source, canConfirm, reload, refresh, variant, normalName, save } = props;
  const cantRun = props.cantRun ?? null;
  const [isEditing, setIsEditing] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const name = useRef<HTMLSpanElement>(null);
  const editButton = useRef<HTMLSpanElement>(null);
  const tier = model.tier === null ? "No tier yet" : `Tier ${model.tier}`;
  const canEdit = source === "local";

  const confirm = async () => {
    if (!model.rankedAs || model.tier === null) return;
    const was = { tier: model.tier, reason: model.reason ?? "" };
    setProblem(null);
    try {
      await saveRanking({ model: model.rankedAs, confirm: true, was });
      name.current?.focus();
    } catch (failure) {
      setProblem(rankingProblem(failure, failureWords(failure)));
    }
    await reload();
  };
  const close = () => {
    setIsEditing(false);
    // After the form has gone and the button is back.
    requestAnimationFrame(() => editButton.current?.querySelector("button")?.focus());
  };

  return (
    <li className={styles.model}>
      <div className={styles.modelMain}>
        <span ref={name} tabIndex={-1} className={styles.modelName}>
          {model.label}
        </span>
        <span className={styles.tier}>{tier}</span>
        {model.isAgentRanked && <StateTag shape="half" word="agent-ranked, not confirmed" wraps />}
        {model.isAbliterated && <StateTag shape="diamond" word="Abliterated" wraps />}
        <p className={styles.facts}>{factsOf(model, source)}</p>
        <p className={styles.facts}>{useOfModel(model)}</p>
      </div>
      <div className={styles.modelActs}>
        {canConfirm && (
          <Button title={`Confirm ${tier} for ${model.label}`} onClick={() => void confirm()}>
            Confirm tier
          </Button>
        )}
        {canEdit && !isEditing && (
          <span ref={editButton}>
            <Button title={`Edit tier of ${model.label}`} onClick={() => setIsEditing(true)}>
              Edit tier
            </Button>
          </span>
        )}
      </div>
      {variant && <VariantChoice model={model} {...variant} cantRun={cantRun} save={save} />}
      {model.pin && (
        <PinPart model={model} pin={model.pin} normalName={normalName} refresh={refresh} />
      )}
      {isEditing && <TierForm model={model} onClose={close} reload={reload} />}
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </li>
  );
}
