// The Whiteboard's view (ds6 spec 2): the head line, the notes, the list of boards and the
// preview of the picked one. An events page: it reads only the shell's `board` slice (so a save
// Main makes appears at once) and never runs a CLI. States: loading until the shell's first
// state; off (a state, not an error: no saves, a note, every button still on); the night view;
// an older daemon (the fixed rows off); and the daemon answering badly, which draws the error
// with Check again over the last good rows under `Not updating`.
import { getState, partError, UnauthorizedError } from "../../../api";
import {
  boardIndexOf,
  boardRowKey,
  boardRows,
  isRowShowing,
  NIGHT_REASON,
  NIGHT_VIEW,
  useStore,
} from "../../../state";
import { useTicker } from "../../../time";
import { Mark } from "../../../ui";
import { ListStateBlock } from "../../frame";
import type { EventsData, ListState } from "../../frame";
import { HEAD_KEY } from "./boardActions";
import { BoardList } from "./BoardList";
import { BoardPreview } from "./BoardPreview";
import { BoardsHead } from "./BoardsHead";
import { useBoardConfirm } from "./useBoardConfirm";
import { useLastGoodBoard } from "./useLastGoodBoard";
import styles from "./whiteboard.module.css";

const RELATIVE_TICK_MS = 60_000;
const OFF_NOTE =
  "The whiteboard is off, so its saved boards are not listed. Sending the to-do list or the idle board turns it on.";
const ERROR_FIX =
  "Stop whiteboard in Advanced and send a board; the next board call starts it again.";

/** The error block with Check again (it asks the server to read the daemon again). */
function BoardError({ words }: { words: string }) {
  const { dispatch } = useStore();
  const check = () => {
    getState().catch((failure: unknown) => {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
    });
  };
  return (
    <ListStateBlock
      kind="error"
      name="Whiteboard"
      error={partError(words, ERROR_FIX)}
      onCheckAgain={check}
    />
  );
}

/** The view's content. */
export function BoardsView({ data, state }: { data: EventsData; state: ListState }) {
  const { app } = data;
  const { server, boardKey } = app;
  const { board, error } = useLastGoodBoard(server?.board);
  const confirm = useBoardConfirm();
  const now = useTicker(RELATIVE_TICK_MS);
  if (!server || !board) {
    return <ListStateBlock kind="loading" name="Whiteboard" />;
  }
  const rows = boardRows({ ...server, board });
  const selectedIndex = boardIndexOf(rows, boardKey);
  const selected = rows[selectedIndex];
  const isNight = board.view === NIGHT_VIEW;
  const isOff = !board.online;
  // A question opened on another board row is stale once the selection moved on.
  const openKey = confirm.confirm?.key;
  if (openKey && openKey !== HEAD_KEY && openKey !== boardRowKey(selected)) confirm.close();
  return (
    <div className={styles.boards}>
      {error && <BoardError words={error} />}
      {error && (
        <p className={styles.note}>
          <Mark shape="half" /> Not updating
        </p>
      )}
      <BoardsHead board={board} confirm={confirm} />
      {isOff && <p className={styles.note}>{OFF_NOTE}</p>}
      {isNight && <p className={styles.note}>{NIGHT_REASON}</p>}
      <div className={styles.columns}>
        <BoardList
          rows={rows}
          selectedIndex={selectedIndex}
          view={board.view}
          now={now}
          isOnline={!isOff && !error}
          empty={state.empty}
        />
        <BoardPreview
          row={selected}
          rowKey={boardRowKey(selected)}
          showing={isRowShowing(selected, board.view)}
          now={now}
          isNight={isNight}
          confirm={confirm}
        />
      </div>
    </div>
  );
}
