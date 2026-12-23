// What a cancel's reply does to the pane: it closes only when the daemon says the join is
// gone. Pure.

/** `reply` is null when the cancel was refused, timed out or never answered. */
export function afterCancel(
  reply: { outcome: "forgotten" | "left" | "withdrawn" | null } | null,
): "close" | "stay" {
  return reply?.outcome === "forgotten" || reply?.outcome === "left" ? "close" : "stay";
}
