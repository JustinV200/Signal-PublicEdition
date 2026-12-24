// The add and edit form. Its text lives in formStore, so it survives a refused save and a
// page switch.
import { useEffect, useId, useRef } from "react";
import type { KeyboardEvent } from "react";
import type { Catalog } from "../../../../api";
import { roleOptions } from "../../../../models/settings";
import type { useCatalog } from "../../../../models/settings";
import { Button, isFocusLost, Mark, Select } from "../../../../ui";
import { FolderField } from "./FolderField";
import { changeForm, closeForm, saveForm, useForm } from "./formStore";
import styles from "../named.module.css";
import { ReadProblem } from "../ReadProblem";
import { countWords, MAX_NAME, USUAL_MODEL } from "../words";

const NEEDS_NAME = "give it a name first";

function modelChoices(pick: string, catalog: Catalog | null, ceiling: string | null) {
  // The first option of a role's list is its own "no pick" words; ours replace it.
  const [, ...models] = roleOptions(pick || null, catalog, ceiling);
  return [{ value: "", label: USUAL_MODEL }, ...models];
}

interface ManagerFormProps {
  title: string;
  list: ReturnType<typeof useCatalog>;
  ceiling: string | null;
  /** Take focus on mount: the owner just opened it. */
  takesFocus: boolean;
  /** After Cancel, or a good save. */
  onDone: () => void;
}

export function ManagerForm({ title, list, ceiling, takesFocus, onDone }: ManagerFormProps) {
  const id = useId();
  const { form, isSaving, problem } = useForm();
  const nameRef = useRef<HTMLInputElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const formRef = useRef<HTMLFieldSetElement>(null);
  const problemRef = useRef<HTMLParagraphElement>(null);
  const saveRef = useRef<HTMLDivElement>(null);
  const hadProblem = useRef(problem);
  const count = countWords(form?.instructions ?? "");
  const isTooLong = count?.isOver ?? false;

  useEffect(() => {
    if (takesFocus) nameRef.current?.focus();
  }, [takesFocus]);
  // A refused save: the fields were off while it ran, which drops focus. It goes to Save, beside
  // the reason, or to a text that is too long, with the reason still in view.
  useEffect(() => {
    const isNew = problem && problem !== hadProblem.current;
    hadProblem.current = problem;
    // The owner may have moved on to another part of the page meanwhile.
    if (!isNew || !(isFocusLost() || formRef.current?.contains(document.activeElement))) return;
    if (isTooLong) textRef.current?.focus();
    else saveRef.current?.querySelector("button")?.focus();
    problemRef.current?.scrollIntoView({ block: "nearest" });
  }, [problem, isTooLong]);

  if (!form) return null;
  const describedBy = [
    `${id}-text-hint`,
    count && `${id}-text-count`,
    isTooLong && problem && `${id}-problem`,
  ]
    .filter(Boolean)
    .join(" ");
  const isBlank = !form.name.trim();
  const save = () => void saveForm().then(onDone);
  // Enter saves, as in Settings > Models' forms; not one that is held or picks a character.
  const saveOnEnter = (event: KeyboardEvent) => {
    if (event.key === "Enter" && !event.repeat && !event.nativeEvent.isComposing && !isBlank)
      save();
  };
  const cancel = () => {
    closeForm();
    onDone();
  };

  return (
    <fieldset
      ref={formRef}
      className={`panel anim-view ${styles.form}`}
      disabled={isSaving}
      aria-label={title}
    >
      <h3 className={styles.name}>{title}</h3>
      <label htmlFor={`${id}-name`}>Name</label>
      <input
        ref={nameRef}
        id={`${id}-name`}
        className={styles.input}
        value={form.name}
        maxLength={MAX_NAME}
        autoComplete="off"
        onChange={(event) => changeForm({ name: event.target.value })}
        onKeyDown={saveOnEnter}
      />
      <label htmlFor={`${id}-model`}>Model</label>
      <div className={styles.field}>
        <div className={styles.pick}>
          <Select
            id={`${id}-model`}
            options={modelChoices(form.model, list.catalog, ceiling)}
            value={form.model}
            onChange={(model) => changeForm({ model })}
            aria-describedby={`${id}-model-hint`}
          />
        </div>
        <p id={`${id}-model-hint`} className={styles.facts}>
          Used when it is first opened. To switch one that&apos;s already running, use its model
          button on Home.
          {form.model.startsWith("local/") &&
            " A manager on a local model never moves to another model by itself. Its replies come from your PC, but the main agent can read its questions and last replies. For text that must stay on this PC, start one on Home with Private: local models only turned on."}
        </p>
        {list.error && (
          <ReadProblem
            what="the model list"
            error={list.error}
            isChecking={list.isChecking}
            onCheck={() => void list.reload()}
            controlId={`${id}-model`}
          />
        )}
      </div>
      <label htmlFor={`${id}-repo`}>Folder</label>
      <FolderField id={`${id}-repo`} value={form.repo} onChange={(repo) => changeForm({ repo })} />
      <label htmlFor={`${id}-text`}>Instructions</label>
      <div className={styles.field}>
        <textarea
          ref={textRef}
          id={`${id}-text`}
          className={styles.area}
          rows={6}
          value={form.instructions}
          aria-describedby={describedBy}
          aria-invalid={isTooLong}
          onChange={(event) => changeForm({ instructions: event.target.value })}
        />
        <p id={`${id}-text-hint`} className={styles.facts}>
          A change reaches it with your next message.
        </p>
        {count && (
          <p
            id={`${id}-text-count`}
            className={count.isOver ? styles.problem : styles.facts}
            role="status"
          >
            {count.isOver && <Mark shape="cross" />} {count.words}
          </p>
        )}
      </div>
      {problem && (
        <p
          ref={problemRef}
          id={`${id}-problem`}
          className={`${styles.problem} ${styles.full}`}
          role="alert"
        >
          <Mark shape="cross" /> Not saved: {problem}
        </p>
      )}
      <div ref={saveRef} className={`${styles.buttons} ${styles.full}`}>
        <Button
          primary
          awaitsInput={isBlank}
          quietReason={isBlank ? NEEDS_NAME : undefined}
          pending={isSaving}
          onClick={save}
        >
          Save
        </Button>
        <Button onClick={cancel}>Cancel</Button>
      </div>
    </fieldset>
  );
}
