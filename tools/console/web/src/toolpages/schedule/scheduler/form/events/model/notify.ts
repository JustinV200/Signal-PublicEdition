// The Notify action's boxes (channels, text, hand to Main) and its JSON, the shape in
// `sched/actions/schemas.py`. Pure.

/** The channels in the order the scheduler's words and the form list them. */
export const CHANNELS = ["phone", "voice", "brief"] as const;
export const CHANNEL_WORDS: Readonly<Record<(typeof CHANNELS)[number], string>> = {
  phone: "Phone",
  voice: "Voice",
  brief: "Brief",
};

export interface NotifyDraft {
  channels: string[];
  notifyText: string;
  handToMain: boolean;
}

/** Phone only, no text, not handed to Main. */
export function newNotifyDraft(): NotifyDraft {
  return { channels: ["phone"], notifyText: "", handToMain: false };
}

/** The boxes for a saved notify action, or null for any other action. */
export function notifyDraftOf(action: Record<string, unknown>): Partial<NotifyDraft> | null {
  if (action.kind !== "notify") return null;
  return {
    channels: Array.isArray(action.channels)
      ? action.channels.filter((channel): channel is string => typeof channel === "string")
      : [],
    notifyText: typeof action.text === "string" ? action.text : "",
    handToMain: action.hand_to_main === true,
  };
}

/** The notify action JSON: channels in `CHANNELS` order (`[]` stays so the scheduler words it). */
export function notifyActionOf(draft: NotifyDraft): Record<string, unknown> {
  return {
    kind: "notify",
    channels: CHANNELS.filter((channel) => draft.channels.includes(channel)),
    text: draft.notifyText,
    ...(draft.handToMain ? { hand_to_main: true } : {}),
  };
}
