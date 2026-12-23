// The room message event's fields: Room and Sender (picked by name, saved as ids), the mention
// switch and the text it must contain. Each is optional and says what empty means.
import { PersonLabel } from "../../../../../../rooms";
import { Button, Switch } from "../../../../../../ui";
import { Field, fieldAria } from "../../Field";
import type { SectionProps } from "../../Field";
import type { EventOptions } from "../EventSection";
import { ChoiceField, TextField } from "../Inputs";
import { warningLine } from "./roomActionHint";
import { ANY_ROOM_WORDS, roomHint, roomOptions, senderHint, senderOptions } from "./roomChoices";
import type { FieldHint } from "./roomChoices";
import type { ReadOf } from "./useRoomReads";

/** The tool id setup gives Rooms. */
const ROOMS_TOOL_ID = "rooms";

type RoomFieldsProps = SectionProps & { options: EventOptions };

const drawHint = ({ words, isWarning }: FieldHint) => (isWarning ? warningLine(words) : words);

/** `Check again`, beside the line saying a read failed. */
const retryButton = (read: ReadOf<unknown>) =>
  read.status === "failed" && <Button onClick={read.retry}>Check again</Button>;

/**
 * Why the Sender select is off, if it is: no room is picked and no sender saved, or the room list
 * or its members are loading. A saved sender with no room keeps it on, to set it back to anyone.
 */
function senderOffReason(room: string, sender: string, isReading: boolean): string | undefined {
  if (room === "" && sender === "") return "Pick a room first";
  return isReading ? "Reading the members…" : undefined;
}

/** The Room and Sender selects. */
function RoomPickers(props: RoomFieldsProps) {
  const { room, sender } = props.draft;
  const { rooms, members } = props.options.rooms;
  const { tools } = props.options;
  // An empty tool list means the store hasn't said, not that nothing is set up.
  const isSetUp = tools.length === 0 || tools.some(({ id }) => id === ROOMS_TOOL_ID);
  const chosen =
    members.status === "ready" ? members.data.find(({ key }) => key === sender) : undefined;
  return (
    <>
      <ChoiceField
        {...props}
        id="sched-room"
        label="Room"
        field="room"
        empty={ANY_ROOM_WORDS}
        options={roomOptions(rooms, room)}
        disabledReason={rooms.status === "reading" ? "Reading your rooms…" : undefined}
        hint={
          <>
            {drawHint(roomHint(rooms, room, isSetUp))} {retryButton(rooms)}
          </>
        }
      />
      <ChoiceField
        {...props}
        id="sched-room-sender"
        label="Sender"
        field="sender"
        empty="anyone"
        options={senderOptions(members, room, sender)}
        disabledReason={senderOffReason(room, sender, members.status === "reading")}
        hint={
          <>
            {chosen && <PersonLabel person={chosen} />}{" "}
            {drawHint(senderHint(members, room, sender))} {retryButton(members)}
          </>
        }
      />
    </>
  );
}

/** The fields of a room message event, or nothing for another kind. */
export function RoomFields(props: RoomFieldsProps) {
  const { draft, set, errors } = props;
  if (draft.eventKind !== "room_message") return null;
  return (
    <>
      <RoomPickers {...props} />
      <Field
        id="sched-room-mention"
        label="Only when you're mentioned"
        hint="Off: every chat message counts. Messages to the room's agent never do."
        error={errors.mentionOnly}
        isGroup
      >
        <Switch
          label="Only when you're mentioned"
          isOn={draft.mentionOnly}
          onChange={(isOn) => set({ mentionOnly: isOn })}
          {...fieldAria("sched-room-mention", errors.mentionOnly, true)}
        />
      </Field>
      <TextField
        {...props}
        id="sched-room-contains"
        label="Containing"
        field="roomWords"
        hint="empty: any message; up to 200 characters, found anywhere in it, in capitals or not"
      />
    </>
  );
}
