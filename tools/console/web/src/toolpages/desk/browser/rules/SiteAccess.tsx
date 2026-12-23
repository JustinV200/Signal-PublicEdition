// "Which sites can the browser open?": the two modes as radios (each with its words), the allowed
// list (kept while All sites is chosen) and the always-blocked list. Edits go to the draft only.
import { Mark } from "../../../../ui";
import { EntryChips } from "./EntryChips";
import { canonicalHost, hostPatternProblem } from "./model/rulesProblems";
import { withEntry, withMode, withoutEntry } from "./model/rulesModel";
import type { Rules } from "./model/rulesModel";
import { isBlockingEverything } from "./model/rulesWords";
import styles from "./rules.module.css";

const NONE_YET = "No sites allowed yet, so the browser can't open anything. Add a site below.";
const WILDCARD_NOTE =
  "example.com means exactly that site. *.example.com means every site under it, like mail.example.com, but not example.com itself: list both to allow both.";

interface SiteAccessProps {
  idPrefix: string;
  draft: Rules;
  /** Why edits are off (reading, or a save is waiting); undefined when on. */
  lockReason?: string;
  errors: Record<string, string>;
  onChange: (rules: Rules) => void;
}

interface ModeOptionProps {
  name: string;
  title: string;
  words: string;
  isChosen: boolean;
  lockReason?: string;
  onPick: () => void;
}

/** One radio with its explaining words. */
function ModeOption({ name, title, words, isChosen, lockReason, onPick }: ModeOptionProps) {
  return (
    <label className={styles.mode}>
      <input
        type="radio"
        name={name}
        checked={isChosen}
        disabled={Boolean(lockReason)}
        title={lockReason}
        onChange={onPick}
      />
      <span>
        <strong>{title}</strong>
        <span className={styles.quiet}>{words}</span>
      </span>
    </label>
  );
}

/** The site access fieldset. */
export function SiteAccess({ idPrefix, draft, lockReason, errors, onChange }: SiteAccessProps) {
  const name = `${idPrefix}-mode`;
  return (
    <fieldset className={styles.fieldset}>
      <legend className={styles.legend}>Which sites can the browser open?</legend>
      <ModeOption
        name={name}
        title="Only sites I allow"
        words="The browser opens only the sites on your list. Any other site is blocked, including links and redirects to it."
        isChosen={!draft.isAllowAll}
        lockReason={lockReason}
        onPick={() => onChange(withMode(draft, false))}
      />
      <ModeOption
        name={name}
        title="All sites except ones I block"
        words="The browser opens any site that isn't blocked below. Every visit is logged."
        isChosen={draft.isAllowAll}
        lockReason={lockReason}
        onPick={() => onChange(withMode(draft, true))}
      />
      <p className={styles.quiet}>{WILDCARD_NOTE}</p>
      {isBlockingEverything(draft) && (
        <p className={styles.noSites}>
          <Mark shape="ring" /> {NONE_YET}
        </p>
      )}
      {draft.isAllowAll && (
        <p className={styles.quiet}>
          {`Your allowed list (${draft.allow.length} ${draft.allow.length === 1 ? "site" : "sites"}) is kept and comes back if you switch to Only sites I allow.`}
        </p>
      )}
      {!draft.isAllowAll && (
        <EntryChips
          id={`${idPrefix}-allow`}
          label="Allowed sites"
          addLabel="Add a site"
          placeholder="example.com or *.example.com"
          entries={draft.allow}
          problemOf={hostPatternProblem}
          canonical={canonicalHost}
          lockReason={lockReason}
          error={errors.allow}
          onAdd={(host) => onChange(withEntry(draft, "allow", host))}
          onRemove={(host) => onChange(withoutEntry(draft, "allow", host))}
        />
      )}
      <EntryChips
        id={`${idPrefix}-deny`}
        label="Always blocked"
        addLabel="Block a site"
        placeholder="example.com or *.example.com"
        note="Blocked in both modes, even when also allowed."
        entries={draft.deny}
        problemOf={hostPatternProblem}
        canonical={canonicalHost}
        lockReason={lockReason}
        error={errors.deny}
        onAdd={(host) => onChange(withEntry(draft, "deny", host))}
        onRemove={(host) => onChange(withoutEntry(draft, "deny", host))}
      />
    </fieldset>
  );
}
