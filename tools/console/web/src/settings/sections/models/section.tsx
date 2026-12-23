// Settings > Models (spec 7.17): Style, where models run, the highest model, Main, the model
// list and Advanced. The model list and the settings are read once here for all of them.
import type { ModelSettings, ModelsState } from "../../../api";
import { CeilingRow, ModelStrip } from "../../../models";
import {
  AdvancedPicks,
  Line,
  ModelTable,
  settingsStyles as styles,
  SourceRows,
  StylePicker,
  useCatalog,
  useChoices,
} from "../../../models/settings";
import { Section } from "../../../settingskit";
import { useStore } from "../../../state";

/** Where the section sits on the page (the numbers are in settings/README.md). */
export const order = 40;

const UNREADABLE =
  "Can't read the model settings, so Signal uses only Claude, with the Balanced style. Pick anything here to write them again. The old file is kept beside the new one.";

function Groups({ models, server }: { models: ModelsState; server: ModelSettings }) {
  const { settings, save } = useChoices(server);
  const { sources, localUrl } = settings;
  const list = useCatalog(`${localUrl} ${sources.claude} ${sources.local}`);
  return (
    <div className={styles.page}>
      {settings.isUnreadable && (
        <Line shape="cross" role="alert">
          {UNREADABLE}
        </Line>
      )}
      <StylePicker style={settings.style} save={save} />
      <SourceRows settings={settings} list={list} save={save} />
      <CeilingRow models={models} />
      <ModelStrip models={models} catalog={list.catalog} />
      <ModelTable list={list} settings={settings} save={save} />
      <AdvancedPicks
        settings={settings}
        catalog={list.catalog}
        ceiling={models.agents?.ceiling ?? null}
        save={save}
      />
    </div>
  );
}

/** The models group; empty until the server reports its models block. */
export default function ModelsSettings() {
  const models = useStore().state.server?.models;
  return (
    <Section title="Models">
      {models?.settings && <Groups models={models} server={models.settings} />}
    </Section>
  );
}
