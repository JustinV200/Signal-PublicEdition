// One voice feed row: `HH:MM:SS  kind  text` (ds6 spec 1). The time and kind are small and
// quiet in fixed columns, `heard` is quoted, `said` is plain, `note` is faint, and a note
// that starts `error: ` reads kind `error` with the rest in 600 `--error`. The text comes from
// the hub, so it is a text node only.
import type { VoiceEvent } from "../../../api";
import { formatClockSeconds } from "../../../time";
import styles from "./audiohub.module.css";

const ERROR_PREFIX = "error: ";

/** A heard / said / note row; a `live` row (arrived after the page opened) animates in. */
export function FeedRow({ event, live }: { event: VoiceEvent; live: boolean }) {
  const isError = event.kind === "note" && event.text.startsWith(ERROR_PREFIX);
  const kind = isError ? "error" : event.kind;
  const text = isError ? event.text.slice(ERROR_PREFIX.length) : event.text;
  const textClasses = [
    styles.text,
    event.kind === "note" && !isError && styles.note,
    isError && styles.errorText,
    live && "anim-row",
  ].filter(Boolean);
  return (
    <div className={styles.row}>
      <span className={styles.meta}>{formatClockSeconds(event.at)}</span>
      <span className={styles.meta}>{kind}</span>
      <span className={textClasses.join(" ")}>{event.kind === "heard" ? `"${text}"` : text}</span>
    </div>
  );
}
