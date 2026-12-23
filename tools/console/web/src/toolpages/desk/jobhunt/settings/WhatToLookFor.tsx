// The "What to look for" part of the run settings form: field, roles, experience level, places,
// job sources (the built-ins as checkboxes, plus sites the user adds) and, behind Advanced, the
// board scan's words. An older job runner CLI has only roles and places. Nothing here saves.
import { Select } from "../../../../ui";
import { ChipList } from "./ChipList";
import type { Draft } from "./draft";
import type { RunSettingsView, ScanBlock, WorkBlock } from "./parseRunSettings";
import styles from "./settings.module.css";

/** The built-ins' names on screen; an unknown id is shown as it is. */
const SOURCE_NAMES: Record<string, string> = {
  "web-search": "Web search",
  "company-boards": "Company boards",
  "tech-sites": "Tech job sites",
  runbook: "Your runbook's sources",
};

interface LookProps {
  draft: Draft;
  view: RunSettingsView;
  onChange: (draft: Draft) => void;
}

interface SourcesProps {
  sources: string[];
  view: RunSettingsView;
  onChange: (sources: string[]) => void;
}

function Sources({ sources, view, onChange }: SourcesProps) {
  const { limits, sourceChoices } = view;
  const builtIn = sources.filter((s) => sourceChoices.some((choice) => choice.id === s));
  const sites = sources.filter((s) => !builtIn.includes(s));
  const fullWhy = `up to ${limits.maxSources} job sources: remove one first`;
  const toggle = (id: string) =>
    onChange(sources.includes(id) ? sources.filter((s) => s !== id) : [...sources, id]);
  return (
    <div className={styles.group}>
      <h4 className={styles.groupHead}>
        Job sources <span className={styles.quiet}>· {sources.length}</span>
      </h4>
      {sourceChoices.map(({ id, description }) => {
        const isOn = sources.includes(id);
        const isBlocked = !isOn && sources.length >= limits.maxSources;
        return (
          <label key={id} className={styles.mode} title={isBlocked ? fullWhy : undefined}>
            <input
              type="checkbox"
              checked={isOn}
              disabled={isBlocked}
              onChange={() => toggle(id)}
            />
            <span>
              {SOURCE_NAMES[id] ?? id} <span className={styles.quiet}>{description}</span>
            </span>
          </label>
        );
      })}
      <ChipList
        id="jh-sites"
        label="Sites you named"
        addLabel="Add a site"
        chips={sites}
        minChips={0}
        limits={{
          ...limits,
          maxChips: limits.maxSources - builtIn.length,
          chipChars: limits.sourceChars,
        }}
        onChange={(next) => onChange([...builtIn, ...next])}
      />
    </div>
  );
}

interface ScanProps {
  scan: ScanBlock;
  view: RunSettingsView;
  onChange: (scan: ScanBlock) => void;
}

function ScanWords({ scan, view, onChange }: ScanProps) {
  const { limits } = view;
  const list = (id: string, key: keyof ScanBlock, label: string, max: number) => (
    <ChipList
      id={id}
      label={label}
      chips={scan[key]}
      minChips={0}
      limits={{ ...limits, maxChips: max }}
      onChange={(chips) => onChange({ ...scan, [key]: chips })}
    />
  );
  return (
    <details className={styles.advanced}>
      <summary>Advanced: board scan words</summary>
      <div className={styles.group}>
        <p className={styles.quiet}>
          An empty list of title words or searches is made from your roles and level.
        </p>
        {list("jh-title-words", "titleWords", "A title must contain one of", limits.maxWords)}
        {list("jh-exclude-words", "excludeWords", "Drop titles with", limits.maxWords)}
        {list("jh-searches", "searches", "Workday searches", limits.maxSearches)}
      </div>
    </details>
  );
}

/** The group. */
export function WhatToLookFor({ draft, view, onChange }: LookProps) {
  const { run, work, scan } = draft;
  const { limits, levels } = view;
  const editRun = (change: Partial<typeof run>) =>
    onChange({ ...draft, run: { ...run, ...change } });
  const editWork = (change: Partial<WorkBlock>) =>
    work && onChange({ ...draft, work: { ...work, ...change } });
  return (
    <fieldset className={styles.fieldset}>
      <legend className={styles.legend}>What to look for</legend>
      {work && (
        <div className={styles.group}>
          <label htmlFor="jh-field" className={styles.groupHead}>
            Field
          </label>
          <input
            id="jh-field"
            className={styles.input}
            value={work.field}
            maxLength={limits.chipChars}
            placeholder="e.g. nursing"
            onChange={(event) => editWork({ field: event.target.value })}
          />
        </div>
      )}
      <ChipList
        id="jh-roles"
        label="Roles"
        chips={run.roles}
        limits={limits}
        onChange={(roles) => editRun({ roles })}
      />
      {work && (
        <div className={styles.group}>
          <label htmlFor="jh-level" className={styles.groupHead}>
            Experience level
          </label>
          <Select
            id="jh-level"
            options={levels}
            value={work.level}
            emptyLabel="not set"
            onChange={(level) => editWork({ level })}
          />
        </div>
      )}
      <ChipList
        id="jh-locations"
        label="Places, most wanted first"
        addLabel="Add a place"
        chips={run.locations}
        limits={limits}
        onChange={(locations) => editRun({ locations })}
      />
      {work && (
        <Sources sources={work.sources} view={view} onChange={(sources) => editWork({ sources })} />
      )}
      {scan && (
        <ScanWords
          scan={scan}
          view={view}
          onChange={(next) => onChange({ ...draft, scan: next })}
        />
      )}
    </fieldset>
  );
}
