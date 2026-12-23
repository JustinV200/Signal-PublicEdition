// The sheet above the box that holds the Skills listbox, the `/` menu and the
// `/model` list (ds2 4). It draws the groups it is given and says every state
// in words: reading, couldn't read (with Try again), nothing matches, no skills; the
// `/model` list has its own empty and no-match lines.
import { useLayoutEffect, useState } from "react";
import type { CSSProperties, KeyboardEvent, RefObject } from "react";
import { Button, Mark } from "../../../../ui";
import type { MenuGroup, MenuItem, MenuKind } from "../items/menuItems";
import { toggleKey } from "../items/summaryKeys";
import { MenuRow } from "./MenuRow";
import styles from "./popover.module.css";

export interface PopoverProps {
  id: string;
  kind: MenuKind;
  groups: MenuGroup[];
  selected: string | null;
  status: "loading" | "error" | "ready";
  error: string | null;
  /** What follows the `/` in the box. */
  query: string;
  rows: number;
  moreCount: number;
  /** The Skills listbox holds focus (the `/` lists leave it in the box). */
  listFocus: boolean;
  popRef: RefObject<HTMLDivElement | null>;
  listRef: RefObject<HTMLDivElement | null>;
  onPick(item: MenuItem): void;
  onRetry(): void;
  onAllSkills(): void;
  onListKey(event: KeyboardEvent<HTMLDivElement>): void;
}

const LIST_LABELS: Record<MenuKind, string> = {
  skills: "Skills",
  slash: "Skills and commands",
  models: "Models",
};
const NOUNS: Record<MenuKind, string> = {
  skills: "skills",
  slash: "skills and commands",
  models: "models",
};
const NO_MODELS_WORDS = "No model list: type a model name.";

/** A DOM id for an option: the pop's id plus the key with odd characters swapped out. */
export function optionId(popId: string, key: string): string {
  return `${popId}-${key.replace(/[^A-Za-z0-9_-]/g, "_")}`;
}

/** What the list says when it has no rows. */
function emptyWords(kind: MenuKind, query: string): string {
  if (kind === "skills") return "No skills yet.";
  return `Nothing matches "/${query}". Esc keeps your text.`;
}

/** The loading line, the error line with its retry, or the empty line; null when rows show. */
function StateLine(props: PopoverProps) {
  const { kind, status, error, groups, query, onRetry } = props;
  const hasRows = groups.some((group) => group.items.length > 0 || group.note);
  if (kind === "models") {
    // The aliases come with the server's state, not the command list: no reading or error state.
    if (hasRows) return null;
    const typed = query.replace(/^model ?/, "");
    const words = typed
      ? `No model starts with "${typed}". Enter sends it as typed.`
      : NO_MODELS_WORDS;
    return <p className={styles.line}>{words}</p>;
  }
  if (status === "error") {
    return (
      <div className={styles.line}>
        <p role="alert" className={styles.failed}>
          <Mark shape="cross" />
          {` Couldn't read ${NOUNS[kind]}: ${error}`}
        </p>
        <Button onClick={onRetry}>Try again</Button>
      </div>
    );
  }
  if (status === "loading") return <p className={styles.line}>{`reading ${NOUNS[kind]}…`}</p>;
  return hasRows ? null : <p className={styles.line}>{emptyWords(kind, query)}</p>;
}

/** The popover: listbox of groups, then the state, `+ N more` and `All skills…` lines. */
export function Popover(props: PopoverProps) {
  const { id, kind, groups, selected, rows, moreCount, listFocus, popRef, listRef } = props;
  const selectedId = selected ? optionId(id, selected) : undefined;
  // Skills rows whose explanation is open; gone when the popover closes (it unmounts).
  const [openSummaries, setOpenSummaries] = useState<ReadonlySet<string>>(new Set());
  const isSkills = kind === "skills";
  // Right opens and Left closes the selected skill's explanation; every other key is the list's.
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const isArrow = event.key === "ArrowRight" || event.key === "ArrowLeft";
    const hasModifier = event.ctrlKey || event.altKey || event.metaKey || event.shiftKey;
    if (!isSkills || !selected || !isArrow || hasModifier) {
      props.onListKey(event);
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    setOpenSummaries((open) => toggleKey(open, selected, event.key === "ArrowRight"));
  };
  // Keep the selected row in view as Up / Down or typing moves it.
  useLayoutEffect(() => {
    if (selectedId) document.getElementById(selectedId)?.scrollIntoView({ block: "nearest" });
  }, [selectedId]);
  return (
    <div
      id={id}
      ref={popRef}
      className={`${styles.pop} anim-pop`}
      style={{ "--pop-rows": rows } as CSSProperties}
    >
      <div
        role="listbox"
        tabIndex={-1}
        ref={listRef}
        className={styles.list}
        aria-label={LIST_LABELS[kind]}
        aria-activedescendant={listFocus ? selectedId : undefined}
        onKeyDown={onKeyDown}
      >
        {groups.map((group, index) => {
          const titleId = `${id}-group-${index}`;
          return (
            <div
              key={group.title ?? LIST_LABELS[kind]}
              role="group"
              aria-labelledby={group.title ? titleId : undefined}
              aria-label={group.title ? undefined : LIST_LABELS[kind]}
            >
              {group.title && (
                <div id={titleId} className={styles.eyebrow}>
                  {group.title}
                </div>
              )}
              {group.note && (
                // No key, so Up / Down and Enter never land on it.
                <div
                  role="option"
                  aria-disabled="true"
                  aria-selected={false}
                  className={styles.item}
                >
                  <span className={styles.cursor} aria-hidden="true" />
                  <span className={styles.why}>{group.note}</span>
                </div>
              )}
              {group.items.map((item) => (
                <MenuRow
                  key={item.key}
                  id={optionId(id, item.key)}
                  item={item}
                  kind={kind}
                  selected={item.key === selected}
                  summaryOpen={isSkills ? openSummaries.has(item.key) : undefined}
                  onToggleSummary={
                    isSkills
                      ? () => setOpenSummaries((open) => toggleKey(open, item.key))
                      : undefined
                  }
                  onPick={props.onPick}
                />
              ))}
            </div>
          );
        })}
      </div>
      <StateLine {...props} />
      {kind === "slash" && moreCount > 0 && (
        <p data-more className={styles.line}>{`+ ${moreCount} more: scroll or keep typing`}</p>
      )}
      {kind === "skills" && (
        <button
          type="button"
          className={`${styles.line} ${styles.allLink}`}
          onClick={props.onAllSkills}
        >
          All skills…
        </button>
      )}
    </div>
  );
}
