// The Browser page's rules editor: a profile picker, the headline (what the browser can open),
// the held-back banner, Site access, When to ask, and a save bar. Edits change only the draft;
// Save, Review and allow and Put back are the only writes, all through `useRules.save`, and the
// tool shows its Allow/Deny dialog on this PC when a change lets the browser do more.
import { Mark, Select } from "../../../../ui";
import type { SelectOption } from "../../../../ui";
import { PendingBanner } from "./PendingBanner";
import { SaveBar } from "./SaveBar";
import { SiteAccess } from "./SiteAccess";
import { WhenToAsk } from "./WhenToAsk";
import { headlineWords } from "./model/rulesWords";
import { PROFILE_IDS } from "./model/rulesModel";
import type { ProfileId, RulesRead } from "./model/rulesModel";
import { useRules } from "./useRules";
import styles from "./rules.module.css";

const PROFILE_LABELS: Record<ProfileId, string> = {
  desktop: "Desktop browser (browser.toml)",
  jobs: "Job runner (browser-jobs.toml)",
  docker: "Container browser (browser-docker.toml)",
};
const READING_WORDS = "Reading the rules…";
const EDITS_FIRST_WORDS = "Save or discard your changes first";

/** The profile's options; the open one says when its file isn't there yet. */
function profileOptions(profile: ProfileId, read: RulesRead | null): SelectOption[] {
  return PROFILE_IDS.map((id) => ({
    value: id,
    label: PROFILE_LABELS[id] + (id === profile && read && !read.exists ? " · not set up" : ""),
  }));
}

/** The editor for the provider's first read `initial`; `onSaved` re-runs the page's check. */
export function RulesEditor({
  initial,
  onSaved,
}: {
  initial: RulesRead | null;
  onSaved: () => void;
}) {
  const state = useRules(initial, onSaved);
  const { read, draft } = state;
  const lockReason = state.isWaiting
    ? "Waiting for the dialog"
    : state.isLocked
      ? READING_WORDS
      : undefined;
  const editsFirst = state.isChanged ? EDITS_FIRST_WORDS : undefined;
  return (
    <section className={styles.editor}>
      <div className={styles.profileRow}>
        <label htmlFor="browser-profile">Rules for</label>
        <Select
          id="browser-profile"
          options={profileOptions(state.profile, read)}
          value={state.profile}
          disabledReason={editsFirst ?? (state.isWaiting ? "Waiting for the dialog" : undefined)}
          onChange={(id) => state.setProfile(id as ProfileId)}
        />
      </div>
      {read?.rules && <p className={styles.headline}>{headlineWords(read.rules)}</p>}
      {read && !read.isEditable && (
        <p className={styles.notEditable}>
          <Mark shape="cross" /> {read.problem ?? "These rules can't be edited."}
        </p>
      )}
      {read && (
        <PendingBanner
          read={read}
          lockReason={lockReason ?? editsFirst}
          onReview={() => read.fileRules && void state.save(read.fileRules)}
          onPutBack={() => read.rules && void state.save(read.rules)}
        />
      )}
      {read?.isEditable && draft && (
        <>
          <SiteAccess
            idPrefix={state.profile}
            draft={draft}
            lockReason={lockReason}
            errors={state.fieldErrors}
            onChange={state.setDraft}
          />
          <WhenToAsk
            idPrefix={state.profile}
            draft={draft}
            allowSecretFields={read.allowSecretFields}
            lockReason={lockReason}
            errors={state.fieldErrors}
            onChange={state.setDraft}
          />
        </>
      )}
      <SaveBar state={state} />
    </section>
  );
}
