// Public entry point of the tool pages (plan D5, D10; ds3's frame spec 4).
// Each page lives at `./<group>/<tool>/page.tsx` (group: agents, comms, desk,
// hardware, schedule) and is found here by glob, so adding a page never edits
// this file or the shell. A page module's default export is ds3's ToolPage
// object (`{tool, name, title, tabWords, View, Advanced?, empty, refresh}
// satisfies ToolPage<Data>`); the shell mounts it inside the frame
// (`toolpages/frame/index.tsx`), passing only the route, the tool id and its
// D5 state (ds1 3.6). The folder name is the tool's setup id. No page exists
// until u06 adds the frame and the first group, so until then every tool
// reads as having no page and gets no tab.
import type { ComponentType } from "react";
import type { SettingsLayout } from "./frame";

/** A tool's D5 state as the shell knows it (from GET /api/tools/switches). */
export interface ToolPageState {
  setUp: boolean;
  active: boolean;
  showTab: boolean;
}

/** What the shell passes the frame for a page (ds1 3.6): the route, the tool id and its D5 state. */
export interface ToolPageProps {
  /** The shell's current route, e.g. `tool/mail`, for links the page emits. */
  route: string;
  tool: string;
  state: ToolPageState;
}

/** The fields of an activity row a filter may read. */
export interface ActivityFilterRow {
  kind: string;
  text: string;
  tags?: Readonly<Record<string, string>>;
}

/** A page's filter on its Recent activity: the words it shows and which rows stay. */
export interface ActivityFilter {
  /** The filter in words, e.g. `personal · inbound`. */
  words: string;
  keep: (row: ActivityFilterRow) => boolean;
}

/** Where the frame reads a page's activity filter (useSyncExternalStore's shape). */
export interface ActivityFilterSource {
  subscribe: (onChange: () => void) => () => void;
  /** The filter now; null shows every row. Must return the same object until the filter changes. */
  current: () => ActivityFilter | null;
}

/**
 * One page's slots (ds3 frame spec 4). `Data` is the view's data from the
 * tool's provider, `ListState` the frame's list-state props for the view and
 * `AdvancedData` the drawer slot's data; u06's frame defines the last two.
 */
export interface ToolPage<Data = unknown, ListState = unknown, AdvancedData = unknown> {
  /** The tools.json id; the route and the provider use it. */
  tool: string;
  /** The short word for the tab and the page's h1. */
  name: string;
  /** The View sheet's h2. */
  title: string;
  /** The tab's status words from the latest view data: a count, a time or a word; "" for none. */
  tabWords: (data: Data) => string;
  /** The sheet's content. */
  View: ComponentType<{ data: Data; state: ListState }>;
  /** The Advanced drawer's last block, if the tool has one. */
  Advanced?: ComponentType<{ data: AdvancedData }>;
  /** Drawn at the end of the side column's Settings: settings that aren't setup's own. */
  SideSettings?: ComponentType;
  /** The view's empty words. */
  empty: { label: string; line: string };
  /** poll: the frame re-reads the view and activity every 10 s while visible; events: the view reads the shell's SSE state and the frame polls only the activity. */
  refresh: "poll" | "events";
  /** An events page whose provider `view` adds what the SSE slice lacks; the frame keeps polling it. */
  pollsView?: boolean;
  /** Setting ids the page edits in its own View; the frame leaves them out of its forms. */
  ownsSettings?: readonly string[];
  /** Filters the frame's Recent activity by the page's own choice (mail's account and direction). */
  activityFilter?: ActivityFilterSource;
  /** How the page groups its settings (sections, controls, More); unset = the frame's plain form. */
  settingsLayout?: SettingsLayout;
  /** Components shown under a settings field, by setting id (e.g. a Preview button). */
  settingExtras?: Readonly<Record<string, ComponentType<{ draft: string }>>>;
}

/**
 * Any page, its data types erased: what the glob holds. `never` lets a page typed for its own
 * data fit; the frame reads each page's data back through the page's own `tabWords` and `View`.
 */
export type AnyToolPage = ToolPage<never, never, never>;

interface PageModule {
  default: AnyToolPage;
}

// Eager: a page is small and the tab row must know at once which tools have one.
const MODULES = import.meta.glob<PageModule>("./*/*/page.tsx", { eager: true });

// `./comms/mail/page.tsx` -> `mail`.
const PAGE_PATH = /^\.\/[^/]+\/([^/]+)\/page\.tsx$/;

const PAGES: ReadonlyMap<string, AnyToolPage> = new Map(
  Object.entries(MODULES).flatMap(([path, module]) => {
    const tool = PAGE_PATH.exec(path)?.[1];
    return tool ? [[tool, module.default] as const] : [];
  }),
);

/** Whether `tool` (a setup id) has a page. */
export function hasPage(tool: string): boolean {
  return PAGES.has(tool);
}

/** `tool`'s page, or null when it has none. */
export function pageFor(tool: string): AnyToolPage | null {
  return PAGES.get(tool) ?? null;
}
