// Settings > Tools in the `setup` view (first run, Open setup, a row's Set up or Fix,
// Ctrl+9): the setup wizard under the section's header, with a way back to the tool list.
import { Section } from "../../../settingskit";
import { useStore } from "../../../state";
import { Button } from "../../../ui";
import { SetupView } from "../../../views/setup";

/** The setup wizard under the section's header, with Back to the tool list. */
export function SetupWizard() {
  const { dispatch } = useStore();
  return (
    <Section
      title="Tools"
      actions={
        <Button onClick={() => dispatch({ type: "view", view: "system" })}>
          Back to the tool list
        </Button>
      }
    >
      <SetupView />
    </Section>
  );
}
