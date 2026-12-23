// The one step between parsing another member's markdown and drawing it: every string gets its
// hidden characters spelled out, and every node that would hide, link or load something becomes
// visible text. It runs on the parsed tree, so entities such as `&#x202E;` are caught too.
import type {
  Code,
  Image,
  ImageReference,
  Link,
  ListItem,
  Nodes,
  Paragraph,
  PhrasingContent,
} from "mdast";
import { visibleText } from "../../ui";
import { proseText } from "./proseText";

/** How many list items and quotes may sit inside each other. */
const MAX_NESTED = 10;
/** How many levels of any kind: the renderer walks the tree by recursion. */
const MAX_DEPTH = 40;
/** The marker a list item starts with in the source. */
const MARKER = /^(?:\d{1,9}[.)]|[-+*])/;
const ADDRESS_SCHEMES = ["", "http://", "https://", "mailto:"];
/** A combining mark that opens a node, with any space before it (the renderer may trim that). */
const OPENING_MARK = /^([ \t\r\n]*)(\p{M})/u;

/** What the walk tells the caller. */
export interface Found {
  /** Whether anything but markdown's own signs and list markers is left to read. */
  hasWords: boolean;
}

interface Walk {
  /** The markdown as typed (list markers and some images are copied from it). */
  source: string;
  found: Found;
}

const exact = (value: string) => visibleText(value).shown;

/**
 * `spell` of a text or code node's value, with a combining mark that opens it written out. It
 * would stack on the node before, where `spell` can't count it: `~~` or `*` between marks would
 * otherwise start the count of four again each time.
 */
function spellNode(value: string, spell: (value: string) => string): string {
  const [lead = "", space = "", mark = ""] = OPENING_MARK.exec(value) ?? [];
  if (!mark) return spell(value);
  const code = (mark.codePointAt(0) ?? 0).toString(16).toUpperCase().padStart(4, "0");
  return `${space}<U+${code}>${spell(value.slice(lead.length))}`;
}
const text = (value: string): PhrasingContent => ({ type: "text", value });
const paragraph = (children: PhrasingContent[]): Paragraph => ({ type: "paragraph", children });
const titleOf = (title: string | null | undefined) => (title ? ` "${proseText(title)}"` : "");

/** Puts `lead` at the start of the node's first paragraph, or in a new one before the rest. */
function leadWith(nodes: Nodes[], lead: string): Nodes[] {
  const first = nodes[0];
  if (first?.type !== "paragraph") return [paragraph([text(lead)]), ...nodes];
  first.children.unshift(text(lead));
  return nodes;
}

/** Whether a link's label already shows its whole address, with every mark an address keeps. */
function isOwnAddress(link: Link): boolean {
  if (!link.children.every((child) => child.type === "text")) return false;
  const label = link.children.map((child) => (child.type === "text" ? child.value : "")).join("");
  return (
    ADDRESS_SCHEMES.some((scheme) => scheme + label === link.url) &&
    proseText(link.url) === exact(link.url)
  );
}

/** A link's children, already spelled out, then its address and title as words. */
function linkWords(link: Link, children: PhrasingContent[], isAddressShown: boolean) {
  const address = isAddressShown ? "" : ` (${exact(link.url)})`;
  const tail = address + titleOf(link.title);
  return tail ? [...children, text(tail)] : children;
}

/**
 * An image as words. The parser flattens its alt to plain text, dropping the addresses and
 * titles of anything nested in it (links, images, references, footnotes) and hard breaks. So
 * unless the alt is written just as it reads, the whole image is shown as typed.
 */
function imageWords(image: Image | ImageReference, walk: Walk): PhrasingContent {
  const { start, end } = image.position ?? {};
  const typed = walk.source.slice(start?.offset, end?.offset);
  const alt = image.alt ?? "";
  const after = typed.charAt(alt.length + "![]".length);
  if (!typed.startsWith(`![${alt}]`) || !["", "(", "["].includes(after)) return text(exact(typed));
  const target =
    image.type === "image"
      ? `(${exact(image.url)})${titleOf(image.title)}`
      : `[${proseText(image.label ?? image.identifier)}]`;
  return text(`[image] ${proseText(alt)} ${target}`);
}

/** A code block; its language and info text become a small line above it, so no class is made. */
function codeWords(node: Code): Nodes[] {
  const info = [node.lang, node.meta].filter(Boolean).join(" ");
  const code: Code = { ...node, value: spellNode(node.value, exact), lang: null, meta: null };
  if (!info) return [code];
  // `<small>` rather than a paragraph, which a tight list would unwrap into the code.
  return [{ ...paragraph([text(exact(info))]), data: { hName: "small" } }, code];
}

/** A list item with its marker written into its text; a task's box too, so no `<input>`. */
function itemWords(item: ListItem, walk: Walk): ListItem {
  const offset = item.position?.start.offset ?? 0;
  const marker = MARKER.exec(walk.source.slice(offset))?.[0] ?? "";
  const box = typeof item.checked === "boolean" ? `[${item.checked ? "x" : " "}] ` : "";
  const children = leadWith(item.children, `${marker} ${box}`) as ListItem["children"];
  return { ...item, checked: null, children };
}

/** What one node becomes, its children already done. */
function replace(node: Nodes, walk: Walk): Nodes[] {
  switch (node.type) {
    case "text":
      return [{ ...node, value: spellNode(node.value, proseText) }];
    case "inlineCode":
    case "html":
      return [{ ...node, value: spellNode(node.value, exact) }];
    case "code":
      return codeWords(node);
    case "listItem":
      return [itemWords(node, walk)];
    case "image":
    case "imageReference":
      return [imageWords(node, walk)];
    case "linkReference":
      return [...node.children, text(` [${proseText(node.label ?? node.identifier)}]`)];
    case "definition": {
      const label = proseText(node.label ?? node.identifier);
      return [paragraph([text(`[${label}]: ${exact(node.url)}${titleOf(node.title)}`)])];
    }
    case "footnoteReference":
      return [text(`[^${proseText(node.label ?? node.identifier)}]`)];
    case "footnoteDefinition":
      // Left where it was written: the renderer would move it into a footer of links.
      return leadWith(node.children, `[^${proseText(node.label ?? node.identifier)}]: `);
    default:
      return [node];
  }
}

const isWords = (node: Nodes) =>
  "value" in node
    ? node.value.trim() !== "" || (node.type === "code" && Boolean(node.lang))
    : ["link", "image", "imageReference", "definition", "footnoteReference"].includes(node.type) ||
      node.type === "footnoteDefinition";

/** `node`'s replacements. `depth` counts every level, `nested` only list items and quotes. */
function visit(node: Nodes, walk: Walk, depth: number, nested: number): Nodes[] {
  const inside = nested + (node.type === "listItem" || node.type === "blockquote" ? 1 : 0);
  if (depth > MAX_DEPTH || inside > MAX_NESTED) throw new Error("nested too deep to format");
  if (isWords(node)) walk.found.hasWords = true;
  // Read before the children are rewritten.
  const isAddressShown = node.type === "link" && isOwnAddress(node);
  if (node.type === "table") delete node.align; // the renderer would cut rows to its length
  if ("children" in node) {
    const children = node.children.flatMap((child) => visit(child, walk, depth + 1, inside));
    node.children = children as typeof node.children;
  }
  if (node.type === "link") return linkWords(node, node.children, isAddressShown);
  return replace(node, walk);
}

/**
 * A remark plugin that rewrites the tree in place. Sets `found.hasWords`.
 *
 * @throws Error when the text nests too deep to format.
 */
export function spellOut(found: Found) {
  return (tree: Nodes, file: { toString(): string }): void => {
    // The parser drops a leading byte order mark, and counts positions without it.
    visit(tree, { source: file.toString().replace(/^\uFEFF/, ""), found }, 0, 0);
  };
}
