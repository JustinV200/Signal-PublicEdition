// The tool page frame (ds3 frame spec): the one page shape every tool shares. It
// owns the header and state line, the attention banner, the Advanced drawer, the
// View sheet, Recent activity, Status, Settings and the chat box; a page fills only
// the View (and the drawer's last block). It renders at once from the shell's
// route, tool id and D5 state, then fills in as the page's parts arrive. DOM order
// is the phone's reading order (header, banner, drawer, view, status, settings,
// activity, chat); desktop places the same elements in two columns with CSS grid.
import { useId, useRef, useState } from "react";
import type { ComponentType } from "react";
import { useStore } from "../../state";
import { useTicker } from "../../time";
import { AddResult, useAddToClaude } from "../../views/setup";
import type { AnyToolPage, ToolPageProps } from "..";
import { ChatBox } from "./chat/ChatBox";
import type { ChatBoxHandle } from "./chat/ChatBox";
import { pollPartsFor } from "./data/pollParts";
import { usePageReads } from "./data/usePageReads";
import styles from "./frame.module.css";
import { AdvancedDrawer } from "./head/AdvancedDrawer";
import { AttentionBanner } from "./head/AttentionBanner";
import { bannerFor } from "./head/bannerFor";
import { FrameHead } from "./head/FrameHead";
import { ActivityPanel } from "./sheet/ActivityPanel";
import { ViewSheet } from "./sheet/ViewSheet";
import { layoutIds } from "./side/layout/placeRows";
import { SettingExtrasContext } from "./side/settingExtras";
import { SettingsPanel } from "./side/SettingsPanel";
import { StatusPanel } from "./side/StatusPanel";
import type { AdvancedData, SheetHead } from "./types";
import { useStripHeight } from "./useStripHeight";

// What a page with no settingExtras gives the forms (one object, so context never changes).
const NO_EXTRAS = {};
const NO_IDS: ReadonlySet<string> = new Set();

/** How often the `updated Ns ago` and `checked Ns ago` words are re-worked out. */
const CLOCK_MS = 5_000;

/** What the shell mounts for an open tool tab: the page inside the frame. */
export interface ToolPageFrameProps extends ToolPageProps {
  page: AnyToolPage;
}

/** The page inside the frame. */
export function ToolPageFrame({ page, tool, state }: ToolPageFrameProps) {
  const headingId = useId();
  const { state: app } = useStore();
  const now = useTicker(CLOCK_MS);
  const { snapshot, reload, checkAgain, isChecking } = usePageReads(tool, pollPartsFor(page));
  const wiring = useAddToClaude();
  const chatRef = useRef<ChatBoxHandle>(null);
  const stripRef = useRef<HTMLDivElement>(null);
  // The question dialog (docked on `main`) stands above this strip.
  useStripHeight(stripRef);
  const [isAdvancedOpen, setIsAdvancedOpen] = useState(false);
  const [sheetHead, setSheetHead] = useState<SheetHead | null>(null);

  const row = snapshot.status.data?.row ?? null;
  const banner = bannerFor(state, row);
  // The shell's D5 state, or the check, says it isn't set up.
  const isSetUp = state.setUp && row?.state !== "not_set_up";
  const settings = snapshot.settings.data ?? [];
  // A page that edits some settings in its own View (the audio hub's device picks) owns them:
  // the side form and More settings leave them out; the Advanced slot still sees every row.
  const owned = new Set(page.ownsSettings ?? []);
  const formRows = settings.filter((setting) => !owned.has(setting.id));
  const formPart = { ...snapshot.settings, data: snapshot.settings.data && formRows };
  // Rows a page's layout places show in its side form; the drawer's More settings skips them.
  const laidOut = page.settingsLayout ? layoutIds(page.settingsLayout) : NO_IDS;
  const advancedData: AdvancedData = { extra: snapshot.advanced.data, settings, status: row };
  // An events page reads the shell's store; a poll page reads the provider's JSON.
  const viewData =
    page.refresh === "events" ? { app, read: snapshot.view.data } : snapshot.view.data;
  const onSaved = () => reload();
  const addToClaude = async () => {
    if (await wiring.add()) await checkAgain();
  };

  return (
    <SettingExtrasContext.Provider value={page.settingExtras ?? NO_EXTRAS}>
      <article className={`frame ${styles.page}`} aria-labelledby={headingId}>
        <FrameHead
          headingId={headingId}
          name={page.name}
          state={state}
          row={row}
          isAdvancedOpen={isAdvancedOpen}
          onToggleAdvanced={() => setIsAdvancedOpen((isOpen) => !isOpen)}
        />
        {banner && (
          <AttentionBanner
            kind={banner}
            tool={tool}
            name={page.name}
            row={row}
            wiring={wiring}
            onAdd={() => void addToClaude()}
          />
        )}
        <AddResult wiring={wiring} />
        {isAdvancedOpen && (
          <AdvancedDrawer
            tool={tool}
            status={snapshot.status.data}
            settings={formRows.filter((setting) => !laidOut.has(setting.id))}
            Slot={page.Advanced as ComponentType<{ data: AdvancedData }> | undefined}
            slotTitle={`${page.name} details`}
            slotData={advancedData}
            isChecking={isChecking}
            onCheckAgain={() => void checkAgain()}
            onSaved={onSaved}
          />
        )}
        <div className={styles.columns}>
          <div className={styles.view}>
            <ViewSheet
              page={page}
              tool={tool}
              data={viewData}
              view={snapshot.view}
              now={now}
              refresh={() => void reload(["view", "activity"])}
              askMain={(text) => chatRef.current?.fill(text)}
              onCheckAgain={() => void checkAgain()}
              head={sheetHead}
              setSheetHead={setSheetHead}
            />
          </div>
          <div className={styles.side}>
            <StatusPanel
              tool={tool}
              name={page.name}
              state={state}
              snapshot={snapshot}
              isChecking={isChecking}
              onCheckAgain={() => void checkAgain()}
              now={now}
            />
            <SettingsPanel
              tool={tool}
              name={page.name}
              part={formPart}
              isSetUp={isSetUp}
              layout={page.settingsLayout}
              onSaved={onSaved}
              extra={page.SideSettings && <page.SideSettings />}
            />
          </div>
          <div className={styles.activity}>
            <ActivityPanel
              tool={tool}
              name={page.name}
              part={snapshot.activity}
              now={now}
              filter={page.activityFilter}
            />
          </div>
        </div>
        <div ref={stripRef} className={styles.strip}>
          <ChatBox ref={chatRef} tool={tool} name={page.name} hasOwnBox={sheetHead?.hasOwnBox} />
        </div>
      </article>
    </SettingExtrasContext.Provider>
  );
}
