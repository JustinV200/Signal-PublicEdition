// One section of a page's settings layout: its title, line, the shown fields, the page's
// extra block, then a `Show N more` button over the rarely changed fields. An edited or
// refused field is never hidden: the button counts edits, and a refusal opens it.
import { useState } from "react";
import type { ReactNode } from "react";
import type { PageSettingRow } from "../../../../api";
import { Button } from "../../../../ui";
import sideStyles from "../side.module.css";
import styles from "./layout.module.css";
import type { PlacedSection } from "./placeRows";

interface SectionBlockProps {
  placed: PlacedSection;
  renderField: (row: PageSettingRow) => ReactNode;
  editedIds: ReadonlySet<string>;
  refusedIds: ReadonlySet<string>;
}

/** `Show 3 more`, plus ` · 1 edited` while some of them are edited. */
function moreWords(more: readonly PageSettingRow[], editedIds: ReadonlySet<string>): string {
  const edited = more.filter((row) => editedIds.has(row.id)).length;
  return `Show ${more.length} more${edited > 0 ? ` · ${edited} edited` : ""}`;
}

/** The section. */
export function SectionBlock({ placed, renderField, editedIds, refusedIds }: SectionBlockProps) {
  const { section, shown, more } = placed;
  const [isOpened, setIsOpened] = useState(false);
  const headId = `frame-settings-${section.id}`;
  const moreId = `${headId}-more`;
  // A refused value in a hidden row opens it, so its words are never hidden.
  const isOpen = isOpened || more.some((row) => refusedIds.has(row.id));
  const Extra = section.Extra;
  return (
    <div className={styles.section} role="group" aria-labelledby={headId}>
      <h3 id={headId} className={sideStyles.subhead}>
        {section.title}
      </h3>
      {section.line && <p className={styles.sectionLine}>{section.line}</p>}
      {shown.map(renderField)}
      {Extra && <Extra />}
      {more.length > 0 && (
        <>
          <div>
            <Button expanded={isOpen} controls={moreId} onClick={() => setIsOpened(!isOpen)}>
              {isOpen ? "Show fewer" : moreWords(more, editedIds)}
            </Button>
          </div>
          {isOpen && (
            <div id={moreId} className={styles.more}>
              {more.map(renderField)}
            </div>
          )}
        </>
      )}
    </div>
  );
}
