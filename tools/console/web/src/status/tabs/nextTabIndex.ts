// Where an arrow, Home or End key moves focus along the shell's tab row (shell/tabs/ShellTabs).

/** Where an arrow, Home or End key moves focus from tab `at` of `count`; null for other keys. */
export function nextTabIndex(key: string, at: number, count: number): number | null {
  if (key === "ArrowRight") return (at + 1) % count;
  if (key === "ArrowLeft") return (at - 1 + count) % count;
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}
