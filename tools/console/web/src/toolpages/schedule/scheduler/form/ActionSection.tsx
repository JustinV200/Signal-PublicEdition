// The Action section (ds7 3.5): the kind select and the fields it takes. `Run a skill` offers the
// console's valid skills; `Run an allowed tool command` offers Advanced's list, with a warning
// while that list isn't approved (the item still saves; every run is skipped until then).
// `Notify me` is offered on Event triggers only (and its fields come from `events/`).
import {
  aboveCeilingWords,
  ceilingHiddenWords,
  isAboveCeiling,
  MODEL_CHOICES,
  modelSelectOptions,
} from "../../../../models";
import { useStore } from "../../../../state";
import { Mark } from "../../../../ui";
import type { SchedulerView } from "../data/types";
import { Field, fieldAria } from "./Field";
import type { SectionProps } from "./Field";
import { ChoiceField, NotifyFields, roomActionHint, TextField } from "./events";
import { useRepos } from "./hooks/useRepos";
import type { ReposRead } from "./hooks/useRepos";
import { useSkills } from "./hooks/useSkills";
import type { SkillsRead } from "./hooks/useSkills";
import type { ActionKind } from "./model/draft";
import { LockedSection } from "./sources";
import styles from "./form.module.css";

/** The prompt counter shows once the prompt is past this many characters. */
const COUNTER_FROM = 3000;
const MAX_PROMPT = 4000;
const ACTION_OPTIONS: ReadonlyArray<{ value: ActionKind; word: string }> = [
  { value: "prompt_main", word: "Send a prompt to Main" },
  { value: "start_manager", word: "Start a manager" },
  { value: "run_skill", word: "Run a skill" },
  { value: "tool_command", word: "Run an allowed tool command" },
  { value: "notify", word: "Notify me" },
];
// A schedule picks a real model or follows the scheduler's setting; `default` is that "" choice.
const SCHEDULE_MODELS = MODEL_CHOICES.filter((name) => name !== "default");
const MODEL_EMPTY = "Use the scheduler's default (recommended)";
const MODEL_HINT =
  "One place to change every scheduled run: the scheduler's settings. Applies from the next run.";
const NOT_APPROVED =
  "! Not yet approved: open Advanced > Allowed commands. It saves, but every run is skipped until the list is approved.";

/** `<n> characters left` once past 3,000 of 4,000, else nothing. */
function counterWords(prompt: string): string | null {
  if (prompt.length <= COUNTER_FROM) return null;
  return `${Math.max(MAX_PROMPT - prompt.length, 0).toLocaleString("en-US")} characters left`;
}

function PromptField({ draft, set, errors, hint }: SectionProps & { hint: string }) {
  const counter = counterWords(draft.prompt);
  return (
    <Field id="sched-prompt" label="Prompt" hint={hint} error={errors.prompt}>
      <textarea
        id="sched-prompt"
        rows={3}
        className={`${styles.input} ${styles.wide}`}
        value={draft.prompt}
        onChange={(event) => set({ prompt: event.target.value })}
        {...fieldAria("sched-prompt", errors.prompt, true)}
      />
      {counter && <span className={styles.quiet}>{counter}</span>}
    </Field>
  );
}

function ManagerFields(props: SectionProps & { reposRead: ReposRead }) {
  const { reposRead } = props;
  const ceiling = useStore().state.server?.models?.agents?.ceiling ?? null;
  const { options, hidden } = modelSelectOptions(SCHEDULE_MODELS, null, ceiling);
  const hiddenWords = ceilingHiddenWords(ceiling, hidden);
  const repo = { ...props, id: "sched-repo", label: "Repo", field: "repo" as const };
  return (
    <>
      <PromptField
        {...props}
        hint="Goes through the sessions daemon's usage guard and manager rules."
      />
      {reposRead.status === "failed" ? (
        <TextField
          {...repo}
          hint={`Couldn't read the repos: ${reposRead.error}. Type the repo's name.`}
        />
      ) : (
        <ChoiceField
          {...repo}
          empty="Choose a repo"
          disabledReason={reposRead.status === "reading" ? "Reading the repos…" : undefined}
          options={reposRead.repos.map(({ name, path }) => ({
            value: name,
            label: path ? `${name} (${path})` : name,
          }))}
        />
      )}
      <ChoiceField
        {...props}
        id="sched-model"
        label="Model"
        field="model"
        empty={MODEL_EMPTY}
        options={options}
        missingWords={
          isAboveCeiling(props.draft.model, ceiling) ? aboveCeilingWords(ceiling) : undefined
        }
        hint={hiddenWords ? `${MODEL_HINT} ${hiddenWords}` : MODEL_HINT}
      />
    </>
  );
}

function SkillFields(props: SectionProps & { read: SkillsRead }) {
  const { read } = props;
  return (
    <>
      <ChoiceField
        {...props}
        id="sched-skill"
        label="Skill"
        field="skill"
        empty="Choose a skill"
        options={read.skills.map(([name, source]) => ({
          value: name,
          label: `${name} (${source})`,
        }))}
        hint={
          read.status === "reading"
            ? "Reading skills…"
            : read.status === "failed"
              ? `Couldn't read the skills: ${read.error}`
              : "Runs through Main, bound to this skill's source."
        }
      />
      <TextField {...props} id="sched-args" label="Arguments" field="skillArgs" hint="optional" />
    </>
  );
}

function CommandField(props: SectionProps & { view: SchedulerView }) {
  const { view } = props;
  const isApproved = view.approval.state === "approved";
  return (
    <ChoiceField
      {...props}
      id="sched-command"
      label="Command"
      field="command"
      empty="Choose a command"
      options={Object.entries(view.commands).map(([name, argv]) => ({
        value: name,
        label: `${name}: ${argv.join(" ")}`,
      }))}
      hint={
        isApproved ? undefined : (
          <span className={styles.warn}>
            <Mark shape="diamond" />
            {NOT_APPROVED}
          </span>
        )
      }
    />
  );
}

/** The Action section. */
export function ActionSection(
  props: SectionProps & { view: SchedulerView; lockedReason?: string },
) {
  const { draft, view } = props;
  // Read once per form, the first time `Run a skill` is picked, and kept when the kind changes.
  const skills = useSkills(draft.actionKind === "run_skill");
  const repos = useRepos(draft.actionKind === "start_manager");
  // Notify is offered on events, and kept for an item that already is one (a time + notify item
  // Main made), so editing it doesn't show a different action in the select.
  const isEvent = draft.triggerMode === "event";
  return (
    <LockedSection id="sched-action-box" legend="Action" lockedReason={props.lockedReason}>
      <ChoiceField
        {...props}
        id="sched-action"
        label="Action"
        field="actionKind"
        hint={roomActionHint(draft)}
        options={ACTION_OPTIONS.filter(
          ({ value }) => value !== "notify" || isEvent || draft.actionKind === "notify",
        ).map(({ value, word }) => ({ value, label: word }))}
      />
      {draft.actionKind === "prompt_main" && (
        <PromptField
          {...props}
          hint="Main gets this as your standing request, marked as coming from this schedule."
        />
      )}
      {draft.actionKind === "start_manager" && <ManagerFields {...props} reposRead={repos} />}
      {draft.actionKind === "run_skill" && <SkillFields {...props} read={skills} />}
      {draft.actionKind === "tool_command" && <CommandField {...props} view={view} />}
      {draft.actionKind === "notify" && <NotifyFields {...props} />}
    </LockedSection>
  );
}
