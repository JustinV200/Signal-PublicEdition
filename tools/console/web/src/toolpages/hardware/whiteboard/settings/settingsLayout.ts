// How the Whiteboard page groups its settings in the side form: five sections, the controls
// each row uses and what hides behind `Show N more`. The words of each row (label and
// explanation) come from setup's whiteboard.json, so the setup terminal and Settings > Tools
// say the same; this file only places them.
import type { SettingsLayout } from "../../../frame";
import { AlignSteps } from "./AlignSteps";
import { NightLink } from "./NightLink";
import {
  BACKEND_OPTIONS,
  CAMERA_OPTIONS,
  formatDuration,
  formatLight,
  formatMinutes,
  formatMs,
} from "./settingWords";

/** The Whiteboard page's settings layout. */
export const WHITEBOARD_SETTINGS: SettingsLayout = {
  intro:
    "How the whiteboard finds its projector and camera, and how it reacts when you write on the board.",
  sections: [
    { id: "projector", title: "Projector", fields: [{ id: "display.name_match" }] },
    {
      id: "camera",
      title: "Camera and fit",
      line: "The camera watches the board so Claude can read your writing. Line it up after setting up or moving anything.",
      fields: [
        { id: "camera.index", control: { kind: "select", options: CAMERA_OPTIONS } },
        { id: "align.auto" },
        {
          id: "align.marker_check_s",
          isMore: true,
          control: { kind: "slider", min: 900, max: 14400, step: 900, format: formatDuration },
        },
        {
          id: "capture.blank_ms",
          isMore: true,
          control: { kind: "slider", min: 0, max: 1000, step: 50, format: formatMs },
        },
        {
          id: "camera.backend",
          isMore: true,
          control: { kind: "select", options: BACKEND_OPTIONS },
        },
      ],
      Extra: AlignSteps,
    },
    {
      id: "drawing",
      title: "Drawing",
      line: "What happens when you write on the board, and what shows when nothing is drawn.",
      fields: [
        { id: "watcher.enabled" },
        { id: "agent.enabled" },
        { id: "agent.model" },
        { id: "idle.auto" },
        { id: "agent.triage", isMore: true },
        { id: "agent.triage_model", isMore: true },
        { id: "agent.verify_after_draw", isMore: true },
        {
          id: "idle.empty_s",
          isMore: true,
          control: { kind: "slider", min: 5, max: 120, step: 5, format: formatDuration },
        },
        {
          id: "idle.ink_quiet_minutes",
          isMore: true,
          control: { kind: "slider", min: 0, max: 60, step: 1, format: formatMinutes },
        },
        { id: "idle.locate", isMore: true },
        { id: "idle.place", isMore: true },
        { id: "idle.lat", isMore: true },
        { id: "idle.lon", isMore: true },
      ],
    },
    {
      id: "todo",
      title: "TODO view",
      line: "The board's to-do list comes from your week plans. To tick an item, cross it out on the board; that works while Watch for new writing and Let Claude answer on the board are both on.",
      fields: [{ id: "RunTimes" }],
    },
    {
      id: "night",
      title: "Night view",
      line: "Sleep mode puts a dim night sky on the board while you sleep. When it runs is set on the Sleep mode page.",
      fields: [
        {
          id: "watcher.dark_floor",
          isMore: true,
          control: { kind: "slider", min: 0, max: 100, step: 5, format: formatLight },
        },
      ],
      Extra: NightLink,
    },
  ],
};
