// The new shell's window keys (ds1 2): Ctrl+1 Home, Ctrl+2 to Ctrl+8 the tool
// tabs in row order, Ctrl+9 Settings (tabSpecs' tabForDigit); Esc closes Help
// and never changes view; and on Home a printable key typed outside a text
// field goes to the composer.
import { useEffect, useMemo } from "react";
import { focusInput } from "../../input";
import { sendsToInput } from "../../keys";
import { useStore } from "../../state";
import { openTabAction, pageNameOf } from "../tabs/ShellTabs";
import { shellPage, shellTabs, tabForDigit } from "../tabs/tabSpecs";

/** The focused element's input type, for sendsToInput; undefined when it isn't an input. */
function inputTypeOf(element: Element | null): string | undefined {
  return element instanceof HTMLInputElement ? element.type : undefined;
}

/** Installs the shell's key handler. */
export function useShellKeys(): void {
  const { state, dispatch } = useStore();
  const { helpOpen, toolSwitches } = state;
  const isHome = shellPage(state.view) === "home";
  // The row as the owner sees it, so a digit follows its tabs.
  const tabs = useMemo(() => shellTabs(toolSwitches ?? [], pageNameOf), [toolSwitches]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const active = document.activeElement;
      const tab = event.ctrlKey ? tabForDigit(tabs, event.key) : undefined;
      if (tab) {
        dispatch(openTabAction(tab));
      } else if (event.key === "Escape") {
        if (helpOpen) dispatch({ type: "help", open: false });
        if (isHome) focusInput();
      } else if (isHome && sendsToInput(event, active?.tagName, inputTypeOf(active))) {
        // Focus now; the browser delivers this same keystroke to the textarea.
        focusInput();
        return;
      } else {
        return;
      }
      event.preventDefault();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [tabs, helpOpen, isHome, dispatch]);
}
