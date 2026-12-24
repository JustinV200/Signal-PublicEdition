// Settings > Named managers: the managers the owner set up and talks to directly. The list,
// adding and editing, and the way back from a damaged file.
import { useRef, useState } from "react";
import { Section } from "../../../settingskit";
import { useCatalog } from "../../../models/settings";
import { useStore } from "../../../state";
import { Button, isFocusLost } from "../../../ui";
import { ADD, CHECK, focusOpener, useFocusBack } from "./focusBack";
import { Damaged } from "./Damaged";
import { formState, openForm, useForm } from "./form/formStore";
import { ManagerForm } from "./form/ManagerForm";
import { applyDeleted, applyRestored, readList, useList } from "./listStore";
import { ManagerRow } from "./ManagerRow";
import styles from "./named.module.css";
import { ReadProblem } from "./ReadProblem";

/** Where the section sits on the page (the numbers are in settings/README.md). */
export const order = 45;

const INTRO =
  "Managers you set up once and talk to directly; they stay until you delete them. Opening one uses nothing until your first message, and messaging one on Claude uses your Claude usage. None closes by itself, and Main leaves them alone unless you ask for one by name.";
const FORM_OPEN = "Save or cancel the open form to edit or add another manager.";
const DAMAGED_FIRST = "The damaged file comes first: see above.";

/** The Named managers section. */
export default function NamedManagersSettings() {
  const { form } = useForm();
  const { list, error, isReading } = useList();
  const server = useStore().state.server?.models;
  const catalog = useCatalog(
    `${server?.settings?.localUrl} ${server?.settings?.sources.claude} ${server?.settings?.sources.local}`,
  );
  const rootRef = useRef<HTMLDivElement>(null);
  const focusBack = useFocusBack(rootRef);
  // Opened by a press here, not found open on coming back: only then does the form take focus.
  const [isJustOpened, setIsJustOpened] = useState(false);

  const open = (id: string | null) => {
    setIsJustOpened(true);
    openForm(list?.managers.find((manager) => manager.id === id) ?? null);
  };
  const done = () => {
    if (formState().form) return; // a refused save
    setIsJustOpened(false);
    focusBack(form?.id ?? ADD);
  };
  // Twice: what had focus may go now, or only once the list is read.
  const focusAround = async (read: Promise<boolean>) => {
    focusBack(ADD);
    await read;
    focusBack(ADD);
  };
  const dropRow = (id: string, row: HTMLElement | null) => {
    // First: a question that goes with its row hands focus to the next row's Delete.
    if (isFocusLost() || row?.contains(document.activeElement)) focusOpener(rootRef.current, ADD);
    void applyDeleted(id);
  };

  const managers = list?.managers ?? [];
  const isDamaged = list?.isUnreadable ?? false;
  const edited = managers.find((manager) => manager.id === form?.id);
  const formView = (title: string) => (
    <ManagerForm
      title={title}
      list={catalog}
      ceiling={server?.agents?.ceiling ?? null}
      takesFocus={isJustOpened}
      onDone={done}
    />
  );
  const addOff = isDamaged ? DAMAGED_FIRST : form ? FORM_OPEN : undefined;

  return (
    <Section title="Named managers">
      <div className={styles.root} ref={rootRef}>
        <p className={styles.facts}>{INTRO}</p>
        {error && (
          <div data-opener={CHECK}>
            <ReadProblem
              what="your named managers"
              error={error}
              isChecking={isReading}
              onCheck={() => void focusAround(readList())}
            />
          </div>
        )}
        {!list && isReading && !error && (
          <p className={styles.facts} role="status">
            Reading your named managers…
          </p>
        )}
        {isDamaged && (
          <Damaged
            hasLastGood={list?.hasLastGood ?? false}
            onFixed={(hasCopy) => void focusAround(applyRestored(hasCopy))}
          />
        )}
        {list && !isDamaged && managers.length === 0 && <p>None yet.</p>}
        {managers.length > 0 && (
          <ul className={styles.list}>
            {managers.map((manager) =>
              manager === edited ? (
                <li key={manager.id} className={styles.row}>
                  {formView(`Edit ${manager.name}`)}
                </li>
              ) : (
                <ManagerRow
                  key={manager.id}
                  manager={manager}
                  catalog={catalog.catalog}
                  ceiling={server?.agents?.ceiling ?? null}
                  editOff={form ? FORM_OPEN : undefined}
                  onEdit={() => open(manager.id)}
                  onDeleted={(row) => dropRow(manager.id, row)}
                />
              ),
            )}
          </ul>
        )}
        {list && form && (managers.length > 0 || form.id !== null) && (
          <p className={styles.facts}>{FORM_OPEN}</p>
        )}
        {form && !edited && formView(form.id === null ? "Add a manager" : "Edit a manager")}
        {list && !(form && form.id === null) && (
          <div data-opener={ADD}>
            <Button offReason={addOff} onClick={() => open(null)}>
              Add a manager
            </Button>
          </div>
        )}
      </div>
    </Section>
  );
}
