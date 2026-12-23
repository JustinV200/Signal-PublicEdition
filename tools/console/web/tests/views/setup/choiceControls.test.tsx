// A choice step (the console's theme pick): read from `setup list`, shown with
// its default preselected (or the saved pick), and saved as the picked value.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { parseTools } from "../../../src/api";
import type { SetupStep } from "../../../src/api";
import { ChoiceControls } from "../../../src/views/setup/steps/ChoiceControls";

/** The console's theme step as `setup list` prints it, with `answer` saved. */
function themeStep(answer: string): SetupStep {
  const [tool] = parseTools([
    {
      id: "console",
      steps: [
        {
          id: "theme",
          title: "Pick the console's theme",
          kind: "choice",
          options: [
            { value: "quiet-desk", label: "Quiet Desk" },
            { value: "flight-deck", label: "Flight Deck" },
            { label: "no value, dropped" },
          ],
          default_option: "quiet-desk",
          answer,
        },
      ],
    },
  ]);
  return tool.steps[0];
}

/** The controls' markup, Save's click, and the values Save sent. */
function render(step: SetupStep, draft = "") {
  const saved: string[] = [];
  const element = ChoiceControls({
    step,
    draft,
    setDraft: () => {},
    onSave: (value) => saved.push(value),
    saveLook: { pending: false },
  });
  // The tree is [select, Save, saved note]; Save's own onClick, with no DOM to click in.
  const [, saveButton] = (element.props as { children: { props: { onClick: () => void } }[] })
    .children;
  return { html: renderToStaticMarkup(element), save: saveButton.props.onClick, saved };
}

describe("choice step", () => {
  it("reads the options and preselects the default until a pick is saved", () => {
    const fresh = themeStep("");
    expect(fresh.kind).toBe("choice");
    expect(fresh.options.map((option) => option.value)).toEqual(["quiet-desk", "flight-deck"]);
    expect(render(fresh).html).toMatch(/<option value="quiet-desk" selected="">Quiet Desk/);
    expect(render(themeStep("flight-deck")).html).toMatch(
      /<option value="flight-deck" selected="">Flight Deck/,
    );
  });

  it("saves the shown pick: the unsaved one over the saved one", () => {
    const { save, saved } = render(themeStep("quiet-desk"), "flight-deck");
    save();
    expect(saved).toEqual(["flight-deck"]);
  });
});
