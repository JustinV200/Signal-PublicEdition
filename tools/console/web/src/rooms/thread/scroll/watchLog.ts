// The changes a render doesn't show: the reader scrolls, the log or its content changes size,
// or the page comes back.

/**
 * Calls `onChange` on each of them. The log's content is its only child.
 *
 * @returns The clean-up.
 */
export function watchLog(log: HTMLElement, onChange: () => void): () => void {
  const observer = new ResizeObserver(onChange);
  observer.observe(log);
  if (log.firstElementChild) observer.observe(log.firstElementChild);
  log.addEventListener("scroll", onChange, { passive: true });
  document.addEventListener("visibilitychange", onChange);
  return () => {
    observer.disconnect();
    log.removeEventListener("scroll", onChange);
    document.removeEventListener("visibilitychange", onChange);
  };
}
