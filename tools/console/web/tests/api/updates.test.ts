// GET /api/updates: a 404 is a copy without the update route (null, so the page shows no
// update surface); a 200 is parsed into the page's payload.
import { afterEach, expect, it, vi } from "vitest";
import { getUpdates } from "../../src/api";

afterEach(() => vi.unstubAllGlobals());

it.each([
  ["404 is a copy without the update route", new Response("{}", { status: 404 }), null],
  [
    "200 is parsed",
    new Response(
      JSON.stringify({
        available_in_edition: true,
        state: "available",
        behind: 3,
        conflicts: [],
        can_undo: true,
      }),
      { status: 200 },
    ),
    { availableInEdition: true, state: "available", behind: 3, canUndo: true },
  ],
])("getUpdates: %s", async (_name, response, expected) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
  const result = await getUpdates();
  expect(result).toEqual(expected && expect.objectContaining(expected));
});
