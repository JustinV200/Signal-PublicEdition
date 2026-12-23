// Public entry point of the comms pages' shared pieces: the state tag, Ask Main, the fact
// list, the date helpers and the outside-text quoting, plus the shared row styles. Each page
// imports from here only.
export { AskMain } from "./AskMain";
export { clockOf, dateKeyOf, dayHead, dayWord, parseLocal, weekdayOf, whenShort } from "./clock";
export { FactList } from "./FactList";
export type { Fact } from "./FactList";
export { LogTail } from "./LogTail";
export { quoteOutside } from "./outsideText";
export { StateTag } from "../../../ui";
export { useNow } from "./useNow";
export { default as styles } from "./comms.module.css";
