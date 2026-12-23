// Vite config for the console front end. `npm run build` writes dist/, which
// the Python backend (tools/console/src) serves as static files under a
// `script-src 'self'` CSP, so the build must emit no inline scripts.
//
// Two pages: index.html (the desktop console) and mobile.html (the phone
// page, src/mobile). Each entry pulls in only what it imports, so the phone
// bundle carries none of setup, models or boards.
//
// `npm run dev` proxies /api to dev/mock-server.mjs on 127.0.0.1:8790. The
// real backend refuses proxied requests (their Host/Origin are Vite's), so
// test against it by building to dist/ and letting it serve the files.
// Tests run without vitest's persistent module cache (see `test`).
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const DEFAULT_BACKEND_PORT = 8790;

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${process.env.CONSOLE_PORT ?? DEFAULT_BACKEND_PORT}`,
        changeOrigin: false,
      },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Current browsers only; keeps the preload polyfill out of the bundle.
    modulePreload: { polyfill: false },
    rolldownOptions: {
      input: {
        main: fileURLToPath(new URL("index.html", import.meta.url)),
        mobile: fileURLToPath(new URL("mobile.html", import.meta.url)),
      },
    },
  },
  test: {
    include: ["tests/**/*.test.{ts,tsx}"],
    environment: "node",
    // Off: the persistent module cache keys a file by its own content, so a new match of an
    // `import.meta.glob` (a settings section, a tool page) went unseen until the cache was
    // deleted. Cold runs cost about 0.3 s more on the full suite (measured 12-15).
    fsModuleCache: false,
  },
});
