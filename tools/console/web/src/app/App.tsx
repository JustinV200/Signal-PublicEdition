// Root component: the store, then a gate on the session state. Signing in
// re-reads the saved look (look's useSavedLook) and the UI choices (the
// header's usage windows), then opens the shell (shell/). The server-down
// notice is passed in because shell can't import app.
import { folderOf, SignalFolder } from "../context";
import { useSavedLook } from "../look";
import { Shell } from "../shell";
import { StoreProvider, useStore } from "../state";
import type { HashLink } from "../state";
import { SignIn } from "../signin";
import { useLoadUiPrefs } from "../uiprefs";
import { OfflineNotice } from "./OfflineNotice";
import { useShellReads } from "./useShellReads";

/** The shell, with the reads it shows. */
function SignedIn() {
  useShellReads();
  const { state } = useStore();
  return (
    <SignalFolder value={folderOf(state.openCommand)}>
      <Shell notice={<OfflineNotice />} />
    </SignalFolder>
  );
}

function Gate() {
  const { state } = useStore();
  useSavedLook(state.auth, state.server?.appearance ?? null);
  useLoadUiPrefs();
  if (state.auth === "out") return <SignIn />;
  // Nothing while the first login/state round trip, then the UI choices' read, is in flight (both are quick);
  // waiting for the choices lets the header's usage windows paint right the first time.
  if (state.auth === "checking" || state.uiPrefs === null) return null;
  return <SignedIn />;
}

/** The whole app, given the `#k=&v=&t=&a=` link taken from the URL before render. */
export function App({ link }: { link: HashLink }) {
  return (
    <StoreProvider loginKey={link.key} startAt={link}>
      <Gate />
    </StoreProvider>
  );
}
