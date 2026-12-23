// The `Phone mic and glasses` link shows only inside the glasses app (its
// user-agent mark); in a plain browser signal-app:// would go nowhere.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { APP_AGENT_MARK, BRIDGE_URL, BridgeLink } from "../../../src/mobile/voice";

const CHROME = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile";

describe("BridgeLink", () => {
  it.each<[string, string, boolean]>([
    ["the app's WebView", `${CHROME} ${APP_AGENT_MARK}1.0`, true],
    ["plain Chrome", CHROME, false],
  ])("%s", (_case, userAgent, isShown) => {
    const html = renderToStaticMarkup(<BridgeLink userAgent={userAgent} />);
    expect(html.includes(`href="${BRIDGE_URL}"`)).toBe(isShown);
  });
});
