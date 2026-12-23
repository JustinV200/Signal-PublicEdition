// A row's buttons by source (ds7 2.4): the dispatcher. Every row has Edit and a way to end it
// (Delete, Cancel or Remove), enabled or disabled with its reason in words. The four groups are
// in this folder, one per source.
import { SchedulerButtons } from "./SchedulerButtons";
import { SetupButtons } from "./SetupButtons";
import { ToolButtons } from "./ToolButtons";
import { WaitButtons } from "./WaitButtons";
import type { RowButtonsProps } from "./props";

/** The buttons for `props.row`'s source. */
export function RowButtons(props: RowButtonsProps) {
  const { source } = props.row;
  if (source === "scheduler") return <SchedulerButtons {...props} />;
  if (source === "agent") return <WaitButtons {...props} />;
  if (source === "tool") return <ToolButtons {...props} />;
  return <SetupButtons {...props} />;
}
