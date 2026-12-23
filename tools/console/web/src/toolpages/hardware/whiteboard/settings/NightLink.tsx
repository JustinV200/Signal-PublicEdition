// The Night view section's one button: a link to the Sleep mode page, where the night sky's
// schedule is set.
import { useStore } from "../../../../state";
import { Button } from "../../../../ui";

/** `Open the Sleep mode page`. */
export function NightLink() {
  const { dispatch } = useStore();
  return (
    <div>
      <Button onClick={() => dispatch({ type: "openTool", tool: "sleepmode" })}>
        Open the Sleep mode page
      </Button>
    </div>
  );
}
