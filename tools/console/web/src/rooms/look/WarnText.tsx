// The `!` warning words (spec 20): the mark is text, the colour only repeats it.
import type { ReactNode } from "react";
import look from "./look.module.css";

/** `! <words>` in 600. */
export function WarnText({ children }: { children: ReactNode }) {
  return <span className={look.warn}>! {children}</span>;
}
