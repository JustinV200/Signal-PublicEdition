// Settings > Tools (ds1 5.1), the page's first section: the tool list in the `system`
// view, the setup wizard (with its way back) in the
// `setup` view, so first run and every Set up, Fix or Re-run land in the wizard here.
import { useEffect, useRef } from "react";
import { useStore } from "../../../state";
import { SetupWizard } from "./SetupWizard";
import { ToolsList } from "./ToolsList";

/** Where the section sits on the page (the numbers are in settings/README.md). */
export const order = 10;

/** The tool list, or the setup wizard in the `setup` view. */
export default function ToolsSettings() {
  const { state } = useStore();
  const isWizard = state.view === "setup";
  const topRef = useRef<HTMLDivElement>(null);
  // The list runs long: a Set up near its bottom swaps in a wizard whose top would be off-screen.
  useEffect(() => {
    if (isWizard) topRef.current?.scrollIntoView({ block: "start" });
  }, [isWizard]);
  return <div ref={topRef}>{isWizard ? <SetupWizard /> : <ToolsList />}</div>;
}
