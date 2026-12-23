// The lines under the header of a question from a room's agent: an answer is not
// an approval, and the whole room sees it. Those are the console's own words.
// What the room sent stands apart: one value to a labelled line, always.
// Lines are divs, not paragraphs: a theme restyles paragraphs under <main>.
import type { Question } from "../../api";
import { roomText } from "../../state";
import styles from "./room.module.css";

const WARNING = "Answer only, not an approval";
const SEEN_BY_ALL =
  "Everyone in the room sees your answer, and the agent treats it as outside text.";
/** A note made only of these sentences repeats our lines (the last is the daemon's own). */
const SAID = [WARNING, SEEN_BY_ALL, "Everyone in the room sees your answer"].map(plain);
/** A member's short id; anything else in its place is not shown as one. */
const MEMBER_ID = /^[0-9A-Z]{4}-[0-9A-Z]{4}$/;
const NOTE_MAX_CHARS = 300;
/** A room's or an asker's name is cut to this. */
const NAME_MAX_CHARS = 80;

/** For comparing sentences: no case, outer space or final full stop. */
function plain(text: string): string {
  return text.trim().replace(/\.$/, "").trim().toLowerCase();
}

/** Whether the note says anything our two lines don't. */
function isNews(note: string): boolean {
  return note
    .split(".")
    .map(plain)
    .some((part) => part !== "" && !SAID.includes(part));
}

/** Whose PC runs the agent (its id), and on a line of its own what the asker calls itself. */
function Whose({ id, asker }: { id: string; asker: string }) {
  return (
    <>
      <div>
        <span className={styles.label}>Whose agent:</span>{" "}
        {MEMBER_ID.test(id) ? <code>{id.replace("-", " ")}</code> : "couldn't tell"}
      </div>
      {asker && (
        <div>
          <span className={styles.label}>Calls itself:</span>{" "}
          <bdi>{roomText(asker, NAME_MAX_CHARS)}</bdi>
        </div>
      )}
    </>
  );
}

interface RoomNoticeProps {
  /** The id the dialog's `aria-describedby` points at. */
  id: string;
  room: NonNullable<Question["room"]>;
  /** What the asker calls itself. */
  asker: string;
}

/** The warning, who sees the answer, then the room, whose agent and any note. */
export function RoomNotice({ id, room, asker }: RoomNoticeProps) {
  return (
    <div id={id} className={styles.notice}>
      <div className={styles.warning}>
        <span aria-hidden="true">!</span> {WARNING}
      </div>
      <div className={styles.noticeText}>{SEEN_BY_ALL}</div>
      <div className={styles.theirs}>
        {room.name && (
          <div>
            <span className={styles.label}>Room:</span>{" "}
            <bdi>{roomText(room.name, NAME_MAX_CHARS)}</bdi>
          </div>
        )}
        <Whose id={room.askerId} asker={asker} />
        {isNews(room.note) && (
          <div>
            <span className={styles.label}>Note:</span>{" "}
            <bdi>{roomText(room.note, NOTE_MAX_CHARS)}</bdi>
          </div>
        )}
      </div>
    </div>
  );
}
