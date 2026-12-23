---
name: whiteboard-design
description: >
  Design a reusable whiteboard layout with the user on the projector board.
  Asks what the layout is for and what data fills it, one question at a time
  with a recommendation, drafts it live, checks it with board_look, takes
  changes by chat or by marker on the board, then saves it as a named layout
  any agent can load and fill with fresh data. Also lists and edits saved
  layouts. Use on "design a board layout", "make a whiteboard layout",
  "whiteboard design", "change the <name> layout", "list my board layouts" or
  "/whiteboard-design".
summary: Designs a reusable whiteboard layout with you on the board, then saves it so any agent can fill it in later.
argument-hint: "[what the layout is for, or a saved layout's name]"
---

# Whiteboard design

Design one board layout with the user: interview, draft on the board, look, change, save. A layout is a board save (its items, with their ids, boxes and sample text) plus a description that says what each item holds and how to fill it, so any agent can later "load the <name> layout and fill it in".

**Rules**
- Run in main or a manager, never a subagent: the interview needs AskUserQuestion.
- Follow the whiteboard server's drawing rules (its instructions): bright, thin strokes on black, no large fills, a margin inside the board size board_look reports, never colour alone, and a key for every status number.
- Before the first draw, call board_list. If anything is projected, ask before replacing it, and offer to board_save it first.
- Fill drafts with sample data in the real format, marked as sample ("Task A, 60%"). Never put real figures in a layout: a saved layout must never pass for current data.

## 0. List or edit
- **List:** board_saves, then show the saves whose description starts with "Layout:": name, the purpose (its first sentence) and item count. Stop.
- **Edit `<name>`:** board_load(name, include_ink=false), board_remove any saved-ink-* item, board_look(clean=false), and go to step 3 with its description as the starting spec. Save over it in step 5.

## 1. Interview
Ask **one question per AskUserQuestion call**, 2-4 options, the recommended option first with " (Recommended)" at the end of its label and a one-line reason in its description. The tool adds Other for free text. Don't ask what the request already answers: state the default in one line instead. Cover, in order:
1. **Purpose:** what the board is for and when it's shown (a status wall, a day plan, a tracker).
2. **Data:** what fills it, where it comes from (a tool, a file, a command, the user's words) and how often it changes.
3. **Items:** the most items it must show, and what each shows (name, %, status, next step...).
4. **Order and overflow:** how items are ordered, and what happens when more than fit (another column, a "+N more" line).
5. **Statuses:** the states an item can have. Each gets a number (1, 2, 3...) and a word in a key; a colour only as a second cue.
6. **Header:** title, counts, the key, anything always shown.
7. **Name:** a short name for the layout (it becomes the save's slug).

## 2. Draft
1. board_look(clean=true) for the board size and the user's ink. Lay everything out for that size, inside the margin.
2. Plan the regions first: a header across the top, then the item area.
3. Use stable, meaningful ids: `header`, `key`, `item-1` to `item-N`, `queued`, `done`, and one rough item (`frames`) for all the outlines.
4. Fill each item with sample data in the exact format real data will use.
5. Draw it, then board_look(clean=false) and fix overlaps, wrapping and cut-off text before showing the user.

## 3. Review
Tell the user it's up and ask what to change. They can say it in chat, or mark the board with a marker (circle, cross out, an arrow, a word) and say "look". For marker changes, board_look(clean=true) shows only their ink: say back what you read before changing anything.

## 4. Change
Change only what they asked, redraw, board_look(clean=false), and ask again. Once a marker change is done, ask them to wipe it. Stop when they say it's done.

## 5. Save
1. Write the description, at most 1000 characters, in this order:
   `Layout: <purpose>. Data: <where fresh data comes from>. Items: <id> = <what it holds, its format>; ... Fill: <order, overflow, what to show when empty>. Key: 1 <word>, 2 <word>, ... Made for <w>x<h>.`
2. Show it to the user. On their OK, board_save(name, description), with overwrite only when editing this layout or when the user says to replace a save of that name. Saved ink doesn't matter: a layout is always loaded without it.
3. Tell the user any agent can now "load the <name> layout and fill it in".

## Filling a layout (what any agent does)
board_saves to find it, board_load(name, include_ink=false), board_remove any saved-ink-* item, board_list for the ids and boxes, get the data fresh, redraw every item the description names in its box (board_draw with the same id), then board_look(clean=false) and fix. No sample text may stay on the board.
