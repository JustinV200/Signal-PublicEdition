// The room's composer, under Chat and Agent: Home's box, aimed at the room and thread on screen.
import { useId, useState, useSyncExternalStore } from "react";
import { look, plainName, RoomName, useRoomPart, useTypingSender } from "../../../../rooms";
import { boxFor, Composer } from "../../../../shell/home/composer";
import type { ComposerTarget } from "../../../../shell/home/composer";
import { roomTitle, rowFor } from "../room/body/roomRow";
import type { RoomComposerProps } from "../room/types";
import { useRoomCommands } from "./commands";
import { offReason } from "./send/offReason";
import { roomSend } from "./send/roomSend";
import { sendLine } from "./send/sendLine";
import { useRoomSkills } from "./skills";
import { mergeSources } from "./source";

const NAME_MAX = 40;
const AGENT_NAME = "the room agent";

/** Returns a fragment, never a wrapper: the list's popup measures from the pane's first child. */
export default function RoomComposer(props: RoomComposerProps) {
  const { room, thread, draftKey, blockedWhy, listing } = props;
  const agent = useRoomPart(room.id, thread === "agent" ? "agent" : null);
  const commands = useRoomCommands(props);
  const skills = useRoomSkills(props);
  const typing = useTypingSender(room.id);
  const [note, setNote] = useState("");
  const off = offReason(blockedWhy, thread, agent);
  const title =
    room.kind === "dm" ? roomTitle(listing, room.id, room) : plainName(room.name, NAME_MAX);
  const isChat = thread === "chat";
  const toId = useId();
  const box = boxFor(draftKey);
  const { draft, picked } = useSyncExternalStore(box.subscribe, box.get, box.get);
  // A `/name` draft has its own line, in place of the room's: it may not go to the room at all.
  const commandLine = sendLine(draft, picked, commands, skills);
  // Where Send goes, in words that stay while typing: Main's box sits right under this one.
  // A DM the list lacks has no key to name its person by, so no name of their choosing is shown.
  const to = !isChat ? (
    "To the room agent · everyone here sees it"
  ) : room.kind !== "dm" ? (
    <>
      To everyone in <RoomName name={room.name} />
    </>
  ) : (room.dm ?? rowFor(listing, room.id).dm) ? (
    <>
      To <bdi>{title}</bdi>
    </>
  ) : (
    "To the other person in this direct message"
  );

  // Made anew each render, so a press sends to the room and thread it was rendered for.
  const target: ComposerTarget = {
    name: isChat ? title : AGENT_NAME,
    placeholder: isChat ? `Message ${title}…` : "Ask the room agent…",
    // A direct message has no room agent, so only your own skills run from it.
    slashOffers: room.kind === "dm" ? "your skills" : undefined,
    isWorking: false,
    offReason: off,
    draftKey,
    describedBy: toId,
    send: (message) => {
      typing.stopped();
      setNote("");
      return roomSend(message, { room: room.id, thread, commands, skills, say: setNote });
    },
    typed: () => {
      setNote("");
      // An ask isn't chat typing, and nobody is told while nothing can be sent.
      if (isChat && off === null) typing.typed();
    },
    stopped: typing.stopped,
  };

  return (
    <>
      {commands.question}
      {/* Always there, so the note is announced; out of the grid while empty. */}
      <div role="status" className={note ? undefined : "sr-only"}>
        {note && <p className={look.hint}>{note}</p>}
      </div>
      <div id={toId} className={look.hint}>
        {commandLine ?? to}
      </div>
      <Composer key={draftKey} target={target} commands={mergeSources(commands, skills)} />
    </>
  );
}
