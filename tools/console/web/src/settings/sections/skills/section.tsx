// Settings > Skills (ds2 2, 3, 5), the page's second section: the skill list, importing,
// reviewing and approving, and Make one with Claude. The root carries the id the composer's
// `All skills…` scrolls to, and takes focus after an install.
import { useRef } from "react";
import { SKILLS_SECTION_ID } from "../../../skills";
import { SkillsSection } from "./SkillsSection";
import styles from "./skills.module.css";

/** Where the section sits on the page (the numbers are in settings/README.md). */
export const order = 20;

/** The Skills section. */
export default function SkillsSettings() {
  const rootRef = useRef<HTMLDivElement>(null);
  return (
    <div id={SKILLS_SECTION_ID} tabIndex={-1} ref={rootRef} className={styles.root}>
      <SkillsSection onDone={() => rootRef.current?.focus()} />
    </div>
  );
}
