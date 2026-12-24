# context

Copy context: a right-click that copies what the console knows about one thing (an agent, a schedule, a health check), so another agent, or any AI chat, can look into it by itself. The text says what the thing is, its state and error, the commands that show more, and where the files are.

- `useCopyContext(info)`: spread `onContextMenu` on a row or header and put `menu` inside it. The Menu key and Shift+F10 open it too, on anything focused in the row. A row with nothing to focus (a subagent in the Sessions list, a passing health check) has the mouse only. A long press on a touch screen, a right-click in a text box or link, and one on selected text keep the browser's menu. With one inside another, the inner one answers.
- `CopyContextButton`: the visible one, only beside an error message.
- `contextText(info, at)`: writes the text. Always the same parts: facts, words from outside, the error, commands, files, notes.
- `signalCommand(tool, args, ...ids)` and `look(label, command)`, `toolHealthLook(tool)`: Signal's own commands, as they run from Signal's folder. An id that isn't safe on a command line gives null, and the command is left out.
- `SignalFolder` and `folderOf(openCommand)`: Signal's folder, taken from the server's `console open` line. `app` provides it; the phone never hears it.
- `ContextMenu.tsx`: the menu, a native popover (above everything; Escape or a click elsewhere closes it and gives the focus back).

Rules for a new one:

- What to say lives with the thing (`agents/agentContext.ts`, the Scheduler list's `scheduleContext.ts`, `views/setup/health/healthContext.ts`), not here.
- Never put a password, key, token or sign-in link in. `cleanText.ts` takes out what looks like one, as a safety net for error texts.
- Names, tasks and other words that an agent, tool or person chose go in `said` or `log`, which are quoted and marked as data, not instructions.
- A private job's words (its name, task, error, messages) never go in; they may not leave the PC. Neither do those of an agent that may have read a shared room's text (`mayHoldRoomText`): the sessions daemon keeps them from other agents too.
- `look` holds only commands that read.

Public API: `index.ts`. Depends on React and `ui`.
