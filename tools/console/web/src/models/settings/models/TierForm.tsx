// A local model's tier and the reason for it, saved to the ranking table. It sends what the
// page showed when it opened, so a row edited since is refused; the typed text stays.
import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { RequestError, saveRanking } from "../../../api";
import type { CatalogModel, ShownRow } from "../../../api";
import { Button, Select } from "../../../ui";
import { Line } from "../Line";
import styles from "../settings.module.css";
import { failureWords } from "../useSave";

const NO_TIER = "none";
const TIER_WORDS = [
  "1, with Fable",
  "2, with Opus",
  "3, with Sonnet",
  "4, with Haiku",
  "5, below Haiku",
  "6, the lowest ranked now",
  "7, weaker than every ranked model",
];
const TIER_OPTIONS = [
  { value: NO_TIER, label: "No tier yet" },
  ...TIER_WORDS.map((label, i) => ({ value: String(i + 1), label })),
];
const MAX_REASON = 200;
const LOCAL_PREFIX = "local/";
const HTTP_CONFLICT = 409;
export const REMOVES_WARNING =
  "Saving this takes it out of the ranking. It can't review ranked models' work until it has a tier again.";

/** A changed row's own sentence; anything else as a failed save. */
export function rankingProblem(failure: unknown, words: string): string {
  const isChanged = failure instanceof RequestError && failure.status === HTTP_CONFLICT;
  return isChanged ? `${words}.` : `Couldn't save: ${words}.`;
}

const shownRow = (model: CatalogModel): ShownRow =>
  model.rankedAs && model.tier !== null ? { tier: model.tier, reason: model.reason ?? "" } : null;

/** What a second Save would replace. */
function currentWords(row: ShownRow): string {
  const now = row ? `Tier ${row.tier}, reason: "${row.reason}"` : "not ranked";
  return ` It's now ${now}. Save again to replace it.`;
}

interface TierFormProps {
  model: CatalogModel;
  onClose: () => void;
  reload: () => Promise<boolean>;
}

export function TierForm({ model, onClose, reload }: TierFormProps) {
  const id = useId();
  const [tier, setTier] = useState(model.tier === null ? NO_TIER : String(model.tier));
  const [reason, setReason] = useState(model.reason ?? "");
  // What the page showed on opening; undefined after a refusal: take the reread row.
  const [opened, setOpened] = useState<ShownRow | undefined>(() => shownRow(model));
  const [problem, setProblem] = useState<string | null>(null);
  // The save was refused and the row reread: the line shows it.
  const [isShowingRow, setIsShowingRow] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const isRemoval = tier === NO_TIER && model.rankedAs !== null;

  useEffect(() => form.current?.querySelector<HTMLElement>("select, input")?.focus(), []);

  const save = async (event?: FormEvent) => {
    event?.preventDefault();
    if (tier === NO_TIER && !model.rankedAs) return onClose();
    if (!isRemoval && !reason.trim()) return setProblem("Give a reason for the tier.");
    setProblem(null);
    setIsShowingRow(false);
    try {
      await saveRanking({
        model: model.rankedAs ?? model.ref.slice(LOCAL_PREFIX.length),
        tier: tier === NO_TIER ? null : Number(tier),
        reason,
        was: opened === undefined ? shownRow(model) : opened,
      });
    } catch (failure) {
      setProblem(rankingProblem(failure, failureWords(failure)));
      // An unread row can't be shown, so it can't be replaced either.
      if (await reload()) {
        setOpened(undefined);
        setIsShowingRow(failure instanceof RequestError && failure.status === HTTP_CONFLICT);
      }
      return;
    }
    await reload();
    onClose();
  };

  return (
    <form ref={form} className={styles.edit} onSubmit={(event) => void save(event)}>
      <label htmlFor={`${id}-tier`}>Tier</label>
      <Select id={`${id}-tier`} options={TIER_OPTIONS} value={tier} onChange={setTier} />
      {isRemoval ? (
        <p className={styles.full}>{REMOVES_WARNING}</p>
      ) : (
        <>
          <label htmlFor={`${id}-reason`}>Reason</label>
          <input
            id={`${id}-reason`}
            className={styles.input}
            maxLength={MAX_REASON}
            required
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </>
      )}
      <div className={styles.buttons}>
        <Button primary onClick={() => void save()}>
          Save tier
        </Button>
        <Button onClick={onClose}>Cancel</Button>
      </div>
      {problem && (
        <div className={styles.full}>
          <Line shape="cross" role="alert">
            {isShowingRow ? problem + currentWords(shownRow(model)) : problem}
          </Line>
        </div>
      )}
      <p className={`${styles.hint} ${styles.full}`}>
        Tier 1 is the strongest. A model can only review work from its own tier or a weaker one.
        Saved in refdocs/model-ranking.md.
      </p>
    </form>
  );
}
