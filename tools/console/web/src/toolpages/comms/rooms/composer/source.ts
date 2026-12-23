// The commands and the skills as the one list source the composer draws.
import type { CommandSource } from "../../../../shell/home/composer";
import type { RoomSource } from "./parts";

/** Skills come first. Only they can be loading or failed: commands are always ready. */
export function mergeSources(commands: RoomSource, skills: RoomSource): CommandSource {
  return {
    status: skills.status,
    error: skills.error,
    reload: () => {
      skills.reload();
      commands.reload();
    },
    groups: (list, query) =>
      [...skills.groups(list, query), ...commands.groups(list, query)].filter(
        (group) => group.items.length > 0 || group.note,
      ),
    models: { names: [], current: null },
    // None: the line above the box is the one line about where a send goes (send/sendLine).
    pickedLine: () => null,
    // A command's name is its own, so it is never asked about.
    choicesFor: (name) => (commands.find(name)?.length ? [] : (skills.find(name) ?? [])),
  };
}
