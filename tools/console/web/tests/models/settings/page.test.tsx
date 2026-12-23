// Settings > Models as markup: what each state says, and which controls exist.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Catalog, ModelSettings } from "../../../src/api";
import { AdvancedPicks, ModelTable, SourceRows } from "../../../src/models/settings";
import { roleOptions } from "../../../src/models/settings/advanced/roleWords";
import { claudeLine, codexLine, LAST_ON, localLine } from "../../../src/models/settings/sources/sourceWords";
import { StoreProvider } from "../../../src/state";
import { catalog, list, model, settings, source } from "./fixtures";

const save = async () => {};

const rows = (shown: ModelSettings, found: Catalog | null = catalog(), error = "") =>
  renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <SourceRows settings={shown} list={list(found, error || null)} save={save} />
    </StoreProvider>,
  );
const table = (found: Catalog, shown: ModelSettings = settings()) =>
  renderToStaticMarkup(<ModelTable list={list(found)} settings={shown} save={save} />);
const advanced = (shown: ModelSettings) =>
  renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <AdvancedPicks settings={shown} catalog={catalog()} ceiling="opus" save={save} />
    </StoreProvider>,
  );

describe("Settings > Models", () => {
  it("shows each source state in words", () => {
    const claude = (extra: object, isOn = true) => claudeLine(source("claude", extra), isOn).words;
    const local = (extra: object, isOn = true) =>
      localLine(source("local", extra), isOn, "127.0.0.1:1234").words;
    const unloaded = { models: [model("local/a", { isLoaded: false })] };

    expect([claude({}), claude({ isSignedIn: null }), claude({}, false).slice(0, 4)]).toEqual([
      "Signed in.",
      "Installed. Sign-in isn't checked here.",
      "Off.",
    ]);
    expect(claude({ isSignedIn: false })).toContain("Not signed in.");
    expect(claude({ isInstalled: false })).toBe("Not installed.");
    expect(local({})).toBe("1 model at 127.0.0.1:1234. Loaded now: qwen.");
    expect(local(unloaded)).toContain("none loaded. Signal won't load one by itself.");
    expect(local({}, false)).toBe("Off. 1 model at 127.0.0.1:1234, if you turn it on.");
    expect(local({ problem: "No local model is running at x.", server: null })).toContain(
      "Start your model server, then press Check again.",
    );
    expect(local({ problem: "OpenCode isn't installed.", isInstalled: false })).toBe(
      "OpenCode isn't installed.",
    );
    expect(rows(settings(), null, "the sessions daemon isn't answering")).toContain(
      "Not read yet: the sessions daemon isn&#x27;t answering.",
    );
  });

  it("shows Codex's state in words, with the sign-in line the daemon gives", () => {
    const codex = (extra: object, isOn = true) => codexLine(source("codex", extra), isOn).words;
    const signIn =
      "Not signed in. Run `CODEX_HOME=/s/codex codex login` in a terminal, then press Check again.";

    expect(codex({ isSignedIn: false, problem: signIn })).toBe(signIn);
    expect([codex({ isSignedIn: true }), codex({}, false), codex({})]).toEqual([
      "Signed in.",
      "Off.",
      "Installed. Sign-in isn't checked here.",
    ]);
    expect(codex({ isInstalled: false, problem: "Codex isn't installed." })).toBe(
      "Codex isn't installed.",
    );
    const html = rows(settings(), catalog(source("claude"), source("codex"), source("local")));
    expect(html.indexOf(">Claude<")).toBeLessThan(html.indexOf(">Codex<"));
    expect(html.indexOf(">Codex<")).toBeLessThan(html.indexOf(">Local<"));
  });

  it("last source says why it can't go off", () => {
    const escaped = LAST_ON.replaceAll("'", "&#x27;");
    const bothOn = settings({ sources: { claude: true, codex: false, local: true } });
    const cantRunLocal = catalog(source("claude"), source("local", { isInstalled: false }));

    expect(rows(settings())).toContain(escaped);
    expect(rows(bothOn, cantRunLocal)).toContain(escaped);
    expect(rows(bothOn)).not.toContain(escaped);
  });

  it("a switch waiting for the first read doesn't blame the daemon", () => {
    const html = rows(settings(), null);

    expect(html).toContain('title="Reading…"');
    expect(html).not.toContain("daemon");
  });

  it("a list that could not be read again stays, and its rows say so", () => {
    const stale = list(catalog(), "not answering");
    const shown = renderToStaticMarkup(
      <ModelTable list={stale} settings={settings()} save={save} />,
    );

    expect(shown).toContain("Couldn&#x27;t read the models: not answering.");
    expect(shown).toContain("Edit tier");
    const html = rows(settings(), catalog(), "not answering");
    expect(html).toContain("Not read yet: not answering.");
    expect(html).not.toContain("Signed in.");
  });

  it("warning says Warning", () => {
    const warned = source("local", { warnings: ["This model server is open to your network."] });
    const html = rows(settings(), catalog(source("claude"), warned));

    expect(html).toContain("<b>Warning:</b>");
    expect(html).toContain("changes nothing there.");
  });

  it("Claude rows have no Edit tier", () => {
    expect(table(catalog(source("claude")))).not.toContain("Edit tier");
    expect(table(catalog(source("local")))).toContain("Edit tier");
  });

  it("confirm only on agent-ranked, once per ranking row", () => {
    const html = table(catalog(source("claude")));

    expect(html.match(/>Confirm tier</g)).toHaveLength(1);
    expect(html).toContain("1 tier to confirm");
    expect(html).toContain("3 models");
  });

  it("advanced starts closed and says what's set", () => {
    const roles = { ...settings().roles, reviewing: "local/qwen" };
    const on = { claude: true, codex: false, local: true };
    const html = advanced(settings({ usageCap: 35, roles, sources: on }));

    expect(html).toMatch(/<details class="[^"]*">/);
    expect(html).toContain("stops at 35% of Claude&#x27;s usage, 1 role picked");
    expect(html).toContain("It has no tier yet, so it&#x27;s skipped for ranked models");
    expect(advanced(settings())).toContain("usual usage limits, no role picked");
  });

  it("local models stay in the role selects", () => {
    const values = roleOptions("local/gone", catalog(), "haiku");

    expect(values.map((option) => option.value)).toEqual(["", "haiku", "local/qwen", "local/gone"]);
    expect(values.at(-1)?.label).toBe("local/gone (not found)");
    expect(roleOptions("local//m/x.gguf", catalog(), null).at(-1)?.label).toBe(
      "x.gguf (not found)",
    );
  });

  it("has no private control", () => {
    const found = catalog(source("claude"), source("codex"), source("local"));
    const html = rows(settings(), found) + table(found) + advanced(settings());

    expect(html).not.toMatch(/Pin its file|Private/);
  });
});
