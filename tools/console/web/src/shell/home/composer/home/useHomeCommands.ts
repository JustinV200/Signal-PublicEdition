// What Home's lists show: the shown agent's commands and skills, the console's
// model aliases, and the line saying which same-named skill a pick will run.
import { useStore } from "../../../../state";
import { skillsGroups, slashGroups } from "../items/menuItems";
import { bindingWords } from "../items/sourceWords";
import type { CommandSource } from "../seam";
import { bindingFor } from "../send/slashDraft";
import { useCommandList } from "../send/useCommandList";
import { useHomeAgent } from "./useHomeTarget";

/** Home's command source. Nothing is fetched until a list calls `reload`. */
export function useHomeCommands(): CommandSource {
  const { state } = useStore();
  const { agent, label, agentId } = useHomeAgent();
  const { rows, status, error, reload } = useCommandList(agentId);
  const aliases = state.server?.models?.choices.orchestrator.model ?? [];
  // Skills and prompt commands go through Main, a cloud agent: the server refuses them for a
  // private agent, so they aren't offered.
  const offered = agent?.isPrivate ? rows.filter((row) => row.kind === "session") : rows;
  return {
    status,
    error,
    reload,
    groups: (list, query) =>
      list === "skills" ? skillsGroups(offered, agent) : slashGroups(offered, query, agent, label),
    models: {
      names: aliases.filter((name): name is string => typeof name === "string"),
      current: agent?.model ?? null,
    },
    pickedLine: (row) => {
      const binding = bindingFor(row, rows);
      return binding && !binding.unique ? bindingWords(binding) : null;
    },
    // The server refuses an ambiguous name in words, so Home never asks which.
    choicesFor: () => [],
  };
}
