// The room's skills and their approval: the list, one skill's review in its place, and
// automatic approval. Taking an approval back never waits for a read or the room's mode.
import { useEffect, useState } from "react";
import { look, refreshRoom } from "../../../../../rooms";
import { CutName } from "../../../../../skills";
import { Mark } from "../../../../../ui";
import { takeFocus, useNav } from "../../nav";
import { knownOf, knownPart, mayBeOn, NotKnown } from "../form";
import type { Known } from "../form";
import type { SectionProps } from "../parts";
import { AutoApprove } from "./AutoApprove";
import { SkillReview } from "./SkillReview";
import { SkillRow } from "./SkillRow";
import { isStillApproved, skillState } from "./skillWords";
import styles from "./skills.module.css";

/** The composer's `review` link: the focus asked for names the skill to open. */
const TARGET = "skill:";

export function SkillsSection({ room, settings, skills, isIdle, blockedWhy }: SectionProps) {
  const [open, setOpen] = useState<string | null>(null);
  const [approved, setApproved] = useState<string | null>(null);
  const { focus } = useNav();
  const asked = focus?.room === room.id && focus.target.startsWith(TARGET) ? focus : null;
  const [seen, setSeen] = useState<typeof focus>(null);
  // Set while drawing, not in the effect: the review is what this draw should already show.
  if (asked && asked !== seen) {
    setSeen(asked);
    setApproved(null);
    setOpen(asked.target.slice(TARGET.length));
  }
  useEffect(() => {
    if (asked) takeFocus(room.id, asked.target);
  }, [asked, room.id]);

  const part = knownPart(skills);
  const { data } = skills;
  const isFresh = part.kind === "known" && !part.value.unchecked.includes("skills");
  const rows = data?.skills ?? [];
  const autoOn = knownPart(skills, (value) => value.autoApprove);
  const access = knownOf(settings, "access");
  const fullAuto: Known<boolean> =
    access.kind === "known" ? { kind: "known", value: access.value.fullAuto } : access;
  const refresh = () => refreshRoom(room.id);

  if (open !== null && !isIdle) {
    return (
      <SkillReview
        key={open}
        room={room.id}
        name={open}
        listedDigest={(isFresh && rows.find((row) => row.name === open)?.digest) || null}
        fullAuto={fullAuto}
        blockedWhy={blockedWhy}
        onBack={() => setOpen(null)}
        onRefresh={refresh}
        onApproved={() => {
          setApproved(open);
          setOpen((current) => (current === open ? null : current));
        }}
      />
    );
  }

  const isOff = isFresh && data !== null && !data.available;
  const canReview = !isIdle && isFresh && data !== null && data.available;
  // An idle section draws only what can still be taken back.
  const shown = isIdle && isFresh ? rows.filter((row) => skillState(row).canTakeBack) : rows;
  return (
    <>
      {approved !== null && isFresh && isStillApproved(rows, approved) && (
        <p className={look.line} role="status">
          <Mark shape="check" /> Approved: <CutName text={approved} />
        </p>
      )}
      {!isFresh && (
        <NotKnown
          known={part.kind === "known" ? { kind: "failed" } : part}
          what="this room's skills"
          onRetry={refresh}
        />
      )}
      {isOff && (
        <p className={look.hint}>{data.reason ?? "Opt in to Full trust to use room skills"}</p>
      )}
      {canReview && rows.length === 0 && (
        <>
          <p className={look.eyebrow}>NO ROOM SKILLS</p>
          <p className={look.hint}>Every member can use a room skill after approving it.</p>
        </>
      )}
      <ul className={styles.list}>
        {shown.map((row) => (
          <SkillRow
            key={row.name}
            room={room.id}
            row={row}
            isFresh={isFresh}
            isAutoMaybeOn={mayBeOn(autoOn, (on) => !on)}
            onReview={
              canReview
                ? () => {
                    setApproved(null);
                    setOpen(row.name);
                  }
                : undefined
            }
          />
        ))}
      </ul>
      <AutoApprove
        room={room.id}
        on={autoOn}
        fullAuto={fullAuto}
        canTurnOn={canReview}
        blockedWhy={blockedWhy}
      />
    </>
  );
}
