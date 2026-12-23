// The fields of the event kinds that watch the world outside Signal (ds7 3.2, narrowed to what
// the scheduler's kinds take, plan decision 1): mail, text, calendar, GitHub, file, web page and
// threshold. One small component per kind; `OutsideFields` picks by the draft's `eventKind`.
import { Mark } from "../../../../../ui";
import type { SectionProps } from "../Field";
import { ChoiceField, TextField } from "./Inputs";
import type { EventOptions } from "./EventSection";
import styles from "../form.module.css";

const NOT_APPROVED =
  "! Not yet approved: open Advanced > Allowed commands. It saves, but it isn't checked until the list is approved.";
const MAX_MINUTES_BEFORE = 1440;

/** The mail kind: an account (a select, or a text box when the accounts can't be read) and a search. */
function MailFields(props: SectionProps & { options: EventOptions }) {
  const read = props.options.accounts;
  const account = {
    ...props,
    id: "sched-mail-account",
    label: "Account",
    field: "mailAccount" as const,
  };
  return (
    <>
      {read.status === "failed" ? (
        <TextField
          {...account}
          hint={`Couldn't read the mail accounts: ${read.error}. Type the account's alias, such as personal.`}
        />
      ) : (
        <ChoiceField
          {...account}
          empty="Choose an account"
          disabledReason={read.status === "reading" ? "Reading the mail accounts…" : undefined}
          options={read.accounts.map(({ alias, email }) => ({
            value: alias,
            label: email ? `${alias} (${email})` : alias,
          }))}
          hint={
            read.status === "reading"
              ? "Reading the mail accounts…"
              : read.accounts.length === 0
                ? "No mail accounts are set up yet: add one in the mail tool's setup."
                : "Which mail account to watch."
          }
        />
      )}
      <TextField
        {...props}
        id="sched-mail-query"
        label="Search"
        field="mailQuery"
        hint="the mail tool's search words, such as from:landlord invoice"
      />
    </>
  );
}

/** The threshold kind: an allowed command, a JSON path, a side and a value. */
function ThresholdFields(props: SectionProps & { options: EventOptions }) {
  const { commands, isApproved } = props.options;
  const names = Object.keys(commands);
  const hasHint = names.length === 0 || !isApproved;
  return (
    <>
      <ChoiceField
        {...props}
        id="sched-th-command"
        label="Allowed command"
        field="thCommand"
        empty="Choose a command"
        options={names.map((name) => ({ value: name, label: name }))}
        hint={
          hasHint ? (
            <>
              {names.length === 0 && <span>No allowed commands yet: add them in Advanced.</span>}{" "}
              {!isApproved && (
                <span className={styles.warn}>
                  <Mark shape="diamond" />
                  {NOT_APPROVED}
                </span>
              )}
            </>
          ) : undefined
        }
      />
      <TextField
        {...props}
        id="sched-th-field"
        label="Field"
        field="thField"
        hint="a dotted path in its JSON, such as five_hour.pct"
      />
      <ChoiceField
        {...props}
        id="sched-th-side"
        label="Goes"
        field="thSide"
        options={[
          { value: "above", label: "above" },
          { value: "below", label: "below" },
        ]}
      />
      <TextField {...props} id="sched-th-value" label="Value" field="thValue" isNumber step="any" />
    </>
  );
}

/** The fields of the chosen outside kind, or nothing for an inside one. */
export function OutsideFields(props: SectionProps & { options: EventOptions }) {
  switch (props.draft.eventKind) {
    case "mail":
      return <MailFields {...props} />;
    case "text":
      return (
        <>
          <TextField
            {...props}
            id="sched-text-from"
            label="From"
            field="textFrom"
            hint="a contact's name as Messages shows it; empty: anyone"
          />
          <TextField
            {...props}
            id="sched-text-words"
            label="Containing words"
            field="textWords"
            hint="either may be empty, not both"
          />
        </>
      );
    case "calendar":
      return (
        <>
          <TextField
            {...props}
            id="sched-cal-minutes"
            label="Minutes before"
            field="calMinutes"
            isNumber
            min={1}
            max={MAX_MINUTES_BEFORE}
          />
          <TextField
            {...props}
            id="sched-cal-title"
            label="Matching title"
            field="calTitle"
            hint="optional"
          />
        </>
      );
    case "github":
      return (
        <>
          <TextField
            {...props}
            id="sched-gh-repo"
            label="Repo"
            field="ghRepo"
            hint="owner/name, such as octocat/hello-world"
          />
          <TextField
            {...props}
            id="sched-gh-ref"
            label="PR number or branch"
            field="ghRef"
            hint="a PR number such as 42, or a branch such as main"
          />
          <p className={styles.hint}>Fires when its state or its latest CI run changes.</p>
        </>
      );
    case "file":
      return (
        <>
          <TextField
            {...props}
            id="sched-file-path"
            label="Path"
            field="filePath"
            hint="under your home folder or the repo"
          />
          <p className={styles.hint}>
            Fires when it appears or changes; reads only its size and time, never its contents.
          </p>
        </>
      );
    case "web":
      return (
        <TextField
          {...props}
          id="sched-web-url"
          label="URL"
          field="webUrl"
          hint="https only; no private or local addresses"
        />
      );
    case "threshold":
      return <ThresholdFields {...props} />;
    default:
      return null;
  }
}
