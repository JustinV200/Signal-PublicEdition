// What the frame hands a page besides its data (ds3 frame spec 4): the list
// state for the View, the Advanced slot's data, and an events page's data.
// Pages import these through `./index.tsx` (type imports only).
import type { ReactNode } from "react";
import type { PageSettingRow, ToolHealth } from "../../api";
import type { AppState } from "../../state";

/** What a View tells the frame: a title in place of the page's, and sources it couldn't read. */
export interface SheetHead {
  title?: string;
  notUpdating?: readonly string[];
  /** The View shows its own message box: the chat strip says `Main` and takes no stray keys. */
  hasOwnBox?: boolean;
}

/** What the frame passes a page's View besides its data (ds3 frame spec 3.4). */
export interface ListState {
  tool: string;
  /** Why the last refresh failed while this data is the last good read; null when fresh. */
  staleWhy: string | null;
  /** The frame's EmptyState with the page's `empty` words; a View returns it when it has no rows. */
  empty: ReactNode;
  /** Re-reads the page now (after an action such as Cancel). */
  refresh: () => void;
  /** Re-runs the tool's check, then re-reads the view and activity (after a write that changes the check's words). */
  checkAgain: () => void;
  /** What the View puts in the sheet header: a title in place of the page's, and sources it couldn't read. Null clears. */
  setSheetHead: (head: SheetHead | null) => void;
  /** Puts `text` in the page's chat box and focuses it (the chamber's Ask Main). */
  askMain: (text: string) => void;
}

/** The Advanced slot's data. */
export interface AdvancedData {
  /** The provider's `advanced` JSON, unparsed; null when none or not read yet. */
  extra: unknown;
  /** Every `setup config --list` row (both levels), parsed. */
  settings: readonly PageSettingRow[];
  /** The tool's check row, parsed; null before the first status read. */
  status: ToolHealth | null;
}

/** An events page's data: the shell's store state and the last `view` read (unparsed). */
export interface EventsData {
  app: AppState;
  read: unknown;
}
