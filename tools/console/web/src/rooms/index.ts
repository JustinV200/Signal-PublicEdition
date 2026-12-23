// Public entry point of the rooms package: what the desktop Rooms page and the phone's Rooms
// tab share. Import from here only.

export * from "./words/listWords";
export * from "./words/roomWords";
export * from "./words/standingWords";
export * from "./words/timeWords";

export { createHeldStore } from "./live/held";
export { applyPresence, partsFor } from "./live/eventRules";
export { patchUnread, pickListing } from "./live/listing";
export { readErrorOf } from "./live/readError";
export type { ReadError } from "./live/readError";
export { createRoomReads } from "./live/roomReads";
export type {
  PartData,
  PartName,
  PartView,
  RoomReads,
  RoomReadsDeps,
  RoomSnapshot,
} from "./live/roomReads";
export { refreshRoom, useRoomHead, useRoomPart, useRoomWorking } from "./live/useRoomReads";
export { useRoomsListing } from "./live/useRoomsListing";
export type { ListingView } from "./live/useRoomsListing";
export { useRoomWatch } from "./live/send/useRoomWatch";
export { useTypingSender } from "./live/send/useTypingSender";

export { PersonKey } from "./people/PersonKey";
export { PersonLabel } from "./people/PersonLabel";
export { PersonName } from "./people/PersonName";
export { RoomName } from "./people/RoomName";

export { ActionLine } from "./act/ActionLine";
export { outcomeOf, thrownOutcome } from "./act/outcomeOf";
export type { Outcome, RunOptions } from "./act/outcomeOf";
export { useRoomAction } from "./act/useRoomAction";
export type { RoomAction } from "./act/useRoomAction";
export { SEND_LIMIT_MS, settle, tooLongWords, UNSURE_WORDS, withLimit } from "./act/settle";

export { PartGate } from "./parts/PartGate";

export { default as look } from "./look/look.module.css";
export { WarnText } from "./look/WarnText";

export { sortRooms } from "./list/groups";
export { RoomList } from "./list/RoomList";
export type { RoomListProps } from "./list/RoomList";

// Chat and agent thread (U42)
export * from "./said";
export * from "./chat";
export * from "./agent";
export { refreshThread } from "./thread";
