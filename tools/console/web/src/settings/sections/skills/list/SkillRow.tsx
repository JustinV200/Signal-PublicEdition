// One installed skill in the list: its name, one line (its written summary, else its
// description) and where it lives; the title keeps the full description. A tool's skill
// reads "■ Signal" plus "installed with <tool>" in words.
// No button and no hover: a skill is read here, not opened. An invalid name or a name shared
// with another skill says so in words under the row.
import { SourceTag, sourceLook } from "../../../../skills";
import type { CatalogSkill } from "../../../../api";
import { Mark } from "../../../../ui";
import { installedWithWords, rowSource } from "./listModel";
import styles from "./list.module.css";

/** One skill row; `note` is `rowNote`'s line ("" for none). */
export function SkillRow({ skill, note }: { skill: CatalogSkill; note: string }) {
  const hasWrittenSummary = skill.summary !== "" && !skill.summaryFromDescription;
  const withWords = installedWithWords(skill);
  return (
    <li className={styles.row} title={`${skill.description}\n${skill.path}`}>
      <span className={styles.name}>
        {skill.name}
        {!skill.valid && (
          <span className={styles.errWord}>
            {" "}
            <Mark shape="cross" /> Invalid name
          </span>
        )}
      </span>
      <span className={styles.desc} title={skill.description}>
        {hasWrittenSummary ? skill.summary : skill.description}
      </span>
      <span className={styles.side}>
        <SourceTag look={sourceLook(rowSource(skill))} />
        {withWords && <span className={styles.with}>{withWords}</span>}
      </span>
      {note && <span className={styles.note}>{note}</span>}
    </li>
  );
}
