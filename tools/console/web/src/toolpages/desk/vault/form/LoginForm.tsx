// The Add and Edit login form. It collects the page's four fields (name, id, sites, fill policy)
// and nothing else: the username and password are typed in the vault's own window on this PC,
// never here (there is no secret input on this page). A wrong field says why in words and takes
// focus on submit. Add suggests an id from the name until the owner types one; Edit shows the id
// read-only. Submit hands the fields to the vault and reports the outcome to the caller.
import { useId, useState } from "react";
import { Button, Mark, Select } from "../../../../ui";
import { PENDING_WORDS, runVaultAction } from "../actions/vaultActions";
import type { VaultActionKind, VaultOutcome } from "../actions/vaultActions";
import type { Login } from "../parse";
import {
  addBody,
  editBody,
  fieldsFromLogin,
  formErrors,
  idFromName,
  MAX_NAME,
  policyMeaning,
  POLICY_OPTIONS,
} from "./formRules";
import type { Confirm, FieldErrors, LoginFields } from "./formRules";
import { OriginsInput } from "./OriginsInput";
import styles from "./form.module.css";

interface LoginFormProps {
  mode: "add" | "edit";
  /** The login being edited (edit mode). */
  login?: Login;
  /** Every id in the vault now, for the suggested id and the taken check. */
  takenIds: readonly string[];
  /** Off, with this reason (another vault window is open). */
  disabledReason?: string;
  onPending: (kind: VaultActionKind | null) => void;
  onDone: (outcome: VaultOutcome) => void;
  onCancel: () => void;
}

const EMPTY: LoginFields = { name: "", id: "", origins: [], confirm: "always" };
const FIELD_ORDER = ["name", "id", "origins"] as const;
const SECRET_NOTE =
  "The username and password go in the vault's own window on this PC, never on this page.";
const EDIT_NOTE =
  "Saving asks you to Allow it in the vault's dialog on this PC, then Windows Hello.";

function ErrorLine({ id, text }: { id: string; text?: string }) {
  if (!text) return null;
  return (
    <p id={id} className={styles.problem}>
      <Mark shape="cross" /> {text}
    </p>
  );
}

/** The form. */
export function LoginForm(props: LoginFormProps) {
  const { mode, login, takenIds, disabledReason } = props;
  const isEdit = mode === "edit" && login !== undefined;
  const [fields, setFields] = useState<LoginFields>(login ? fieldsFromLogin(login) : EMPTY);
  const [isIdEdited, setIsIdEdited] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [isPending, setIsPending] = useState(false);
  const kind: VaultActionKind = isEdit ? "edit" : "add";
  // Every id is prefixed, so an Add form and row Edit forms open together never share one.
  const p = `vault-form${useId()}`;
  const clear = (key: keyof FieldErrors) => setErrors((e) => ({ ...e, [key]: undefined }));

  const setName = (name: string) => {
    clear("name");
    clear("id");
    setFields((f) => ({
      ...f,
      name,
      id: isIdEdited || isEdit ? f.id : idFromName(name, takenIds),
    }));
  };

  const submit = async () => {
    const found = formErrors(fields, takenIds, isEdit);
    setErrors(found);
    const first = FIELD_ORDER.find((key) => found[key]);
    if (first) return void document.getElementById(`${p}-${first}`)?.focus();
    setIsPending(true);
    props.onPending(kind);
    const body = isEdit && login ? editBody(login.id, fields) : addBody(fields);
    const outcome = await runVaultAction(kind, body);
    setIsPending(false);
    props.onPending(null);
    props.onDone(outcome);
  };

  const described = (key: keyof FieldErrors, hint: string) =>
    [errors[key] && `${p}-${key}-error`, hint].filter(Boolean).join(" ");
  return (
    <form
      className={styles.form}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <h3 className={styles.title}>{isEdit ? `Edit ${login?.name ?? ""}` : "Add a login"}</h3>
      <div className={styles.field}>
        <label className={styles.label} htmlFor={`${p}-name`}>
          Name
        </label>
        <input
          id={`${p}-name`}
          className={styles.input}
          value={fields.name}
          maxLength={MAX_NAME}
          aria-invalid={errors.name ? true : undefined}
          aria-describedby={described("name", "") || undefined}
          onChange={(event) => setName(event.target.value)}
        />
        <ErrorLine id={`${p}-name-error`} text={errors.name} />
      </div>
      <div className={styles.field}>
        {isEdit ? (
          <>
            <span className={styles.label}>Id</span>
            <code>{fields.id}</code>
            <p className={styles.quiet}>An id can't change: remove the login and add it again.</p>
          </>
        ) : (
          <>
            <label className={styles.label} htmlFor={`${p}-id`}>
              Id
            </label>
            <input
              id={`${p}-id`}
              className={`${styles.input} ${styles.mono}`}
              value={fields.id}
              aria-invalid={errors.id ? true : undefined}
              aria-describedby={described("id", `${p}-id-hint`)}
              onChange={(event) => {
                setIsIdEdited(true);
                clear("id");
                setFields((f) => ({ ...f, id: event.target.value }));
              }}
            />
            <p id={`${p}-id-hint`} className={styles.quiet}>
              What Claude passes to fill_login. a-z, 0-9, - and _.
            </p>
            <ErrorLine id={`${p}-id-error`} text={errors.id} />
          </>
        )}
      </div>
      <div className={styles.field}>
        <label className={styles.label} htmlFor={`${p}-origins`}>
          Sites
        </label>
        <OriginsInput
          id={`${p}-origins`}
          origins={fields.origins}
          error={errors.origins}
          describedBy={`${p}-origins-hint`}
          onChange={(origins) => {
            clear("origins");
            setFields((f) => ({ ...f, origins }));
          }}
        />
        <p id={`${p}-origins-hint`} className={styles.quiet}>
          The vault fills only on these exact https sites.
        </p>
      </div>
      <div className={styles.field}>
        <label className={styles.label} htmlFor={`${p}-confirm`}>
          Fills
        </label>
        <Select
          id={`${p}-confirm`}
          options={POLICY_OPTIONS}
          value={fields.confirm}
          aria-describedby={`${p}-confirm-meaning`}
          onChange={(value) => setFields((f) => ({ ...f, confirm: value as Confirm }))}
        />
        <p id={`${p}-confirm-meaning`} className={styles.quiet}>
          {policyMeaning(fields.confirm)}
        </p>
      </div>
      <p className={styles.quiet}>{isEdit ? EDIT_NOTE : SECRET_NOTE}</p>
      <div className={styles.buttons}>
        <Button
          primary
          pending={isPending}
          disabledReason={disabledReason}
          onClick={() => void submit()}
        >
          {isEdit ? "Save changes" : "Open the vault window"}
        </Button>
        <Button
          quietReason={isPending ? "Waiting for the vault" : undefined}
          onClick={props.onCancel}
        >
          Cancel
        </Button>
      </div>
      {isPending && (
        <p role="status" className={styles.outcome}>
          {PENDING_WORDS[kind]}
        </p>
      )}
    </form>
  );
}
