// One option of the popover. A div, not a button, so options aren't tab stops;
// the list (or the box) holds focus and names the selected option with
// aria-activedescendant. The one thing nested inside is a Skills row's
// explanation toggle (SummaryToggle), a deliberate exception: it is not a tab
// stop and Right / Left on the selected row do the same job from the keyboard.
import type { MenuItem, MenuKind } from "../items/menuItems";
import styles from "./popover.module.css";
import { SourceTag } from "../../../../skills";
import { SummaryToggle } from "./SummaryToggle";

interface MenuRowProps {
  id: string;
  item: MenuItem;
  kind: MenuKind;
  selected: boolean;
  /** Whether the row's explanation is open (Skills rows only). */
  summaryOpen?: boolean;
  onToggleSummary?(): void;
  onPick(item: MenuItem): void;
}

/** The name as the list writes it: a bare skill name, or `/name` for commands. */
function NameCell({ item, kind }: { item: MenuItem; kind: MenuKind }) {
  if (kind === "skills") return <span className={styles.name}>{item.name}</span>;
  return <span className={styles.cmd}>{item.kind === "model" ? item.name : `/${item.name}`}</span>;
}

/** An option row: cursor column, name, description (or, when greyed, why), source tag, toggle. */
export function MenuRow(props: MenuRowProps) {
  const { id, item, kind, selected, summaryOpen = false, onToggleSummary, onPick } = props;
  const isDisabled = item.disabledReason !== null;
  const hasToggle = kind === "skills" && item.summary !== "" && onToggleSummary !== undefined;
  const summaryId = `${id}-summary`;
  const classes = [
    styles.item,
    selected && !isDisabled ? styles.selected : "",
    hasToggle ? styles.hasToggle : "",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <div
      role="option"
      id={id}
      className={classes}
      aria-selected={selected && !isDisabled}
      aria-disabled={isDisabled || undefined}
      // With a toggle inside, name the option from its text and source tag only (not the
      // toggle's label or the open summary, which aria-describedby already reads).
      aria-labelledby={hasToggle ? `${id}-text${item.tag ? ` ${id}-tag` : ""}` : undefined}
      aria-describedby={hasToggle && summaryOpen ? summaryId : undefined}
      title={item.description}
      // Keeps focus where it is (the box or the list) when a row is clicked.
      onMouseDown={(event) => event.preventDefault()}
      onClick={isDisabled ? undefined : () => onPick(item)}
    >
      <span className={styles.cursor} aria-hidden="true">
        {selected && !isDisabled ? "▸" : ""}
      </span>
      <span id={`${id}-text`} className={styles.text}>
        <span className={isDisabled ? styles.off : undefined}>
          <NameCell item={item} kind={kind} />
        </span>
        {/* A greyed row's reason takes the description's place (ds2 4.2). */}
        {!isDisabled && <span className={styles.desc}>{item.description}</span>}
        {!isDisabled && item.act && <span className={styles.act}>{item.act.words}</span>}
        {isDisabled && <span className={styles.why}>{`· ${item.disabledReason}`}</span>}
      </span>
      {item.tag && (
        <span id={`${id}-tag`}>
          <SourceTag look={item.tag} />
        </span>
      )}
      {hasToggle && (
        <>
          <SummaryToggle
            name={item.name}
            open={summaryOpen}
            summaryId={summaryId}
            onToggle={onToggleSummary}
          />
          {/* Always in the markup so aria-controls resolves; hidden until opened. */}
          <span id={summaryId} className={styles.summary} hidden={!summaryOpen}>
            {item.summary}
            {item.summaryFromDescription && (
              <span className={styles.from}> (from its description)</span>
            )}
          </span>
        </>
      )}
    </div>
  );
}
