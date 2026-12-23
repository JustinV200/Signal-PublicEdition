// The two node:fs calls the token test uses. The web package has no
// @types/node (nothing else in it runs on Node), and Vitest hands CSS imports
// over empty even with `?raw`, so the test reads the style files from disk.
declare module "node:fs" {
  export function readFileSync(path: URL, encoding: "utf-8"): string;
  export function readdirSync(path: URL): string[];
}
