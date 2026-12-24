// The open form keeps the owner's text until a save works.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveNamedManager } from "../../../../../src/api";
import {
  changeForm,
  closeForm,
  formState,
  openForm,
  saveForm,
} from "../../../../../src/settings/sections/named/form/formStore";

vi.mock("../../../../../src/api", () => ({
  saveNamedManager: vi.fn(),
  getNamedManagers: () => Promise.reject(new Error("no list in this test")),
}));

describe("the named manager form", () => {
  beforeEach(() => {
    closeForm();
    vi.mocked(saveNamedManager).mockReset();
  });

  it("keeps the text after a refused save and drops it after a good one", async () => {
    openForm(null);
    changeForm({ name: "Jobs", instructions: "Be brief." });
    vi.mocked(saveNamedManager).mockRejectedValueOnce(new Error("That name is taken."));
    await saveForm();
    expect(formState().form).toMatchObject({ name: "Jobs", instructions: "Be brief." });
    expect(formState().problem).toBe("That name is taken.");

    await saveForm();
    expect(formState().form).toBeNull();
    expect(saveNamedManager).toHaveBeenLastCalledWith({
      name: "Jobs",
      model: null,
      repo: null,
      instructions: "Be brief.",
    });
  });
});
