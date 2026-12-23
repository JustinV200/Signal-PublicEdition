// What the OutsideMarkdown tests read from a drawn reply: its markup, its tags and the words
// a reader would see.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { OutsideMarkdown } from "../../../src/markdown";

const ENTITIES: Record<string, string> = {
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
  "&#x27;": "'",
  "&amp;": "&",
};

export const markupOf = (text: string) =>
  renderToStaticMarkup(createElement(OutsideMarkdown, { text }));

/** Every tag in the markup. Text is escaped, so a `<` there never starts one. */
export const tagsOf = (markup: string): string[] => markup.match(/<[^>]*>/g) ?? [];

/** The text a reader sees. */
export const wordsOf = (markup: string) =>
  markup.replace(/<[^>]*>/g, "").replace(/&(?:lt|gt|quot|amp|#x27);/g, (name) => ENTITIES[name]);
