// The phone's signed-out page never shows the desktop's `console open` block:
// inside the app it says it is signing in again, in a browser it names
// `console phone link`. Its ask to the app never clears a stored token.
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getToken, login } from "../../../src/api";
import { askAppToSignIn, PhoneSignIn } from "../../../src/mobile/signin";
import { APP_AGENT_MARK, SIGN_IN_URL } from "../../../src/mobile/voice";

const CHROME = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile";

describe("PhoneSignIn", () => {
  it.each<[string, string, string, string]>([
    [
      "the app's WebView",
      `${CHROME} ${APP_AGENT_MARK}1.0`,
      "Signing in again",
      "console phone link",
    ],
    ["plain Chrome", CHROME, "console phone link", "Signing in again"],
  ])("%s", (_case, userAgent, shown, hidden) => {
    const html = renderToStaticMarkup(<PhoneSignIn reason={null} userAgent={userAgent} />);
    expect(html).toContain(shown);
    expect(html).not.toContain(hidden);
    expect(html).not.toContain("console open");
  });
});

describe("askAppToSignIn", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("keeps a token a sign-in just stored, and its ping carries none", async () => {
    // Regression: the ping went through getState, whose 401 cleared the token.
    const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>((url) =>
      Promise.resolve(
        url === "/api/login"
          ? new Response(JSON.stringify({ token: "tok-1" }), { status: 200 })
          : new Response("{}", { status: 401 }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("location", { href: "" });
    await login("key");

    askAppToSignIn();
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(location.href).toBe(SIGN_IN_URL);
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe("/api/state");
    expect(init?.headers).toBeUndefined();
    expect(getToken()).toBe("tok-1");
  });
});
