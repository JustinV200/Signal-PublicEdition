// Root of the phone page: the same store and session as the desktop page
// (state's StoreProvider: the `#k=` login, the event stream, the backoff),
// the phone navigation, then a gate on the session: the phone's own
// signed-out page on 401, nothing while checking, otherwise the phone shell.
// Signing in re-reads the saved look (look's useSavedLook), as on the desktop.
import { useSavedLook } from "../../look";
import { StoreProvider, useStore } from "../../state";
import type { HashLink } from "../../state";
import { NavProvider, toMobileTab } from "../nav";
import { PhoneSignIn } from "../signin";
import { MobileShell } from "./MobileShell";

function Gate({ pairError }: { pairError: string | null }) {
  const { state } = useStore();
  useSavedLook(state.auth, state.server?.appearance ?? null);
  if (state.auth === "out") return <PhoneSignIn reason={pairError ?? state.signOutReason} />;
  // Nothing while the first login/state round trip is in flight (it is quick).
  if (state.auth === "checking") return null;
  return <MobileShell />;
}

/**
 * The phone page, given the `#k=&v=` link taken from the URL before render (`v` picks the tab)
 * and the reason a `#pair=` link failed to pair this browser (null when it didn't or worked).
 */
export function MobileApp({
  link,
  pairError = null,
}: {
  link: HashLink;
  pairError?: string | null;
}) {
  return (
    <StoreProvider loginKey={link.key}>
      <NavProvider startTab={toMobileTab(link.view)}>
        <Gate pairError={pairError} />
      </NavProvider>
    </StoreProvider>
  );
}
