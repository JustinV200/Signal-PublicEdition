// The room's tab row: arrows move focus along it, Enter or Space opens (spec 3).
import { useRef } from "react";
import type { KeyboardEvent } from "react";
import { nextTabIndex } from "../../../../status";
import Agent from "../agent";
import Chat from "../chat";
import Code from "../code";
import Files from "../files";
import Members from "../members";
import { openTab, useIsStacked } from "../nav";
import type { RoomTabId } from "../nav";
import Settings from "../settings";
import { roomTitle } from "./body/roomRow";
import styles from "./room.module.css";
import type { RoomTab, RoomTabProps } from "./types";
import { useTabScroll } from "./useTabScroll";

export const TABS: Record<RoomTabId, RoomTab> = {
  chat: Chat,
  agent: Agent,
  files: Files,
  code: Code,
  members: Members,
  settings: Settings,
};

export const tabId = (base: string, tab: RoomTabId) => `${base}-tab-${tab}`;
export const panelId = (base: string) => `${base}-panel`;

interface RoomTabsProps {
  /** Prefix of the tabs' and the panel's ids. */
  base: string;
  shown: readonly RoomTabId[];
  open: RoomTabId;
  tabProps: RoomTabProps;
}

export function RoomTabs({ base, shown, open, tabProps }: RoomTabsProps) {
  const listRef = useRef<HTMLDivElement>(null);
  const { room, listing } = tabProps;
  const hasMore = useTabScroll(listRef, useIsStacked(), open);

  const move = (event: KeyboardEvent) => {
    const tabs = [...(listRef.current?.querySelectorAll<HTMLElement>('[role="tab"]') ?? [])];
    const at = tabs.indexOf(event.target as HTMLElement);
    const next = at < 0 ? null : nextTabIndex(event.key, at, tabs.length);
    if (next === null) return;
    event.preventDefault();
    tabs[next].focus();
  };

  return (
    <div className={styles.tabRow}>
      <div
        ref={listRef}
        className={styles.tabs}
        role="tablist"
        aria-label={`${roomTitle(listing, room.id, room)} sections`}
        onKeyDown={move}
      >
        {shown.map((id) => {
          const { label, Words } = TABS[id];
          const isOpen = id === open;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              id={tabId(base, id)}
              className={styles.tab}
              aria-selected={isOpen}
              aria-controls={isOpen ? panelId(base) : undefined}
              tabIndex={isOpen ? 0 : -1}
              onClick={() => openTab(room.id, id)}
            >
              {label}
              {Words && (
                <span className={styles.words}>
                  <Words {...tabProps} />
                </span>
              )}
            </button>
          );
        })}
      </div>
      {hasMore && (
        <span className={styles.moreTabs} aria-hidden="true">
          ›
        </span>
      )}
    </div>
  );
}
