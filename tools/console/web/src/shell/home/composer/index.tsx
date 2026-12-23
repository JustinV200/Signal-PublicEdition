// Public entry point of the composer. Home mounts it with no props; a tool page
// passes its own send target and command source. Import only through here.
export { Composer } from "./Composer";
export { commandGroup } from "./items/menuItems";
export type { MenuGroup, MenuItem } from "./items/menuItems";
export { useCommandList } from "./send/useCommandList";
// For a tool page that says, beside its box, what Send would do with what's in it.
export { boxFor, sentPatch } from "./draft/boxStore";
export { draftMessage } from "./send/slashDraft";
export type {
  CommandChoice,
  CommandSource,
  ComposerMessage,
  ComposerTarget,
  SendOutcome,
} from "./seam";
