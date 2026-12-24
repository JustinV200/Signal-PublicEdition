// The list shows a change that worked even when reading it again fails or an older read is late.
import { beforeEach, expect, it, vi } from "vitest";
import { getNamedManagers, saveNamedManager } from "../../../../src/api";
import type { NamedManager, NamedManagerList } from "../../../../src/api";
import {
  changeForm,
  openForm,
  saveForm,
} from "../../../../src/settings/sections/named/form/formStore";
import {
  applyDeleted,
  applyRestored,
  listState,
  readList,
} from "../../../../src/settings/sections/named/listStore";

vi.mock("../../../../src/api", () => ({ getNamedManagers: vi.fn(), saveNamedManager: vi.fn() }));

const manager = (id: string, instructions: string): NamedManager => ({
  id,
  name: id,
  model: null,
  repo: null,
  instructions,
});
const listOf = (...managers: NamedManager[]): NamedManagerList => ({
  managers,
  isUnreadable: false,
  hasLastGood: true,
});
const read = vi.mocked(getNamedManagers);
const old = manager("jobs", "old");
const other = manager("shop", "");

beforeEach(async () => {
  read.mockReset().mockResolvedValueOnce(listOf(old, other));
  await readList();
  read.mockRejectedValue(new Error("The file is in use."));
});

it("keeps a good save when reading the list again fails", async () => {
  const saved = manager("jobs", "new");
  vi.mocked(saveNamedManager).mockResolvedValueOnce(saved);
  openForm(old);
  changeForm({ instructions: "new" });
  await saveForm();
  await vi.waitFor(() => expect(listState().error).toBe("The file is in use."));
  expect(listState().list?.managers).toEqual([saved, other]);
});

it("ignores a read from before a change that answers after it", async () => {
  let answer: (list: NamedManagerList) => void = () => {};
  read.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
  const early = readList();
  await applyDeleted("jobs");
  answer(listOf(old, other));
  expect(await early).toBe(false);
  expect(listState().list?.managers).toEqual([other]);
});

it("shows no managers it hasn't read after a restore", async () => {
  await applyRestored(true);
  expect(listState().list).toBeNull();
});
