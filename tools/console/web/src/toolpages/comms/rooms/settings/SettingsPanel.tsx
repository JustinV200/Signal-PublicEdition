// A room's Settings: the sections in order, each under its heading. Nothing wraps the panel in
// a PartGate: a failed read must not take Leave or a take-back away.
import { useId } from "react";
import type { ComponentType } from "react";
import { look, refreshRoom, useRoomPart } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import type { RoomTabProps } from "../room/types";
import { RunsAsks, ToolAccess } from "./access";
import { AgentSection } from "./agent";
import { DmSection } from "./dm";
import { ModeSection } from "./mode";
import { Ownership } from "./ownership";
import type { SectionProps } from "./parts";
import { RelaySection, RelaysLine } from "./relay";
import { RoomSection } from "./room";
import { isOutOfRoom, shownSections } from "./sections";
import type { SectionId } from "./sections";
import { ShareSection } from "./share";
import { SkillsSection } from "./skills";

const SECTIONS: Record<SectionId, { heading: string; parts: ComponentType<SectionProps>[] }> = {
  mode: { heading: "MODE", parts: [ModeSection] },
  agent: { heading: "ROOM AGENT", parts: [AgentSection, RunsAsks] },
  tools: { heading: "YOUR TOOLS IN THIS ROOM", parts: [ToolAccess] },
  skills: { heading: "ROOM SKILLS", parts: [SkillsSection] },
  share: { heading: "WHAT YOU SHARE", parts: [ShareSection] },
  relay: { heading: "MEMBER RELAY", parts: [RelaySection] },
  relays: { heading: "RELAYS", parts: [RelaysLine] },
  room: { heading: "ROOM", parts: [RoomSection, Ownership] },
  dm: { heading: "DIRECT MESSAGE", parts: [DmSection] },
};

function Section({ id, ...props }: SectionProps & { id: SectionId }) {
  const headingId = useId();
  const { heading } = SECTIONS[id];
  // An idle agent section has nothing of the room's agent to take back, only running asks.
  const parts = id === "agent" && props.isIdle ? [RunsAsks] : SECTIONS[id].parts;
  return (
    <section className={look.section} aria-labelledby={headingId}>
      <h4 id={headingId} className={look.eyebrow}>
        {heading}
      </h4>
      {props.isIdle && (
        <p className={look.hint}>This room&apos;s mode doesn&apos;t use this now.</p>
      )}
      {parts.map((Part, index) => (
        <Part key={index} {...props} />
      ))}
    </section>
  );
}

export function SettingsPanel(props: RoomTabProps) {
  const { room } = props;
  // A direct message has neither part: asking is refused, which would read as a failed read.
  const isDm = room.kind === "dm";
  const settings = useRoomPart(room.id, isDm ? null : "settings");
  const skills = useRoomPart(room.id, isDm ? null : "skills");
  // A part this daemon doesn't have isn't a failed read: checking again can't bring it.
  const failed = [settings.error, skills.error].find((each) => each && each.code !== "not_built");
  const isStale = failed && (settings.data ?? skills.data) !== null;
  return (
    <div>
      {isStale && (
        <p className={look.line} role="status">
          <Mark shape="half" /> Not updating: {failed.error}
          <Button onClick={() => refreshRoom(room.id)}>Check again</Button>
        </p>
      )}
      {isOutOfRoom(room.standing) && (
        <p className={look.hint}>
          You&apos;re no longer in this room, so there&apos;s nothing to set.
        </p>
      )}
      {shownSections(room, settings, skills).map(({ id, isIdle }) => (
        <Section key={id} {...props} id={id} isIdle={isIdle} settings={settings} skills={skills} />
      ))}
    </div>
  );
}
