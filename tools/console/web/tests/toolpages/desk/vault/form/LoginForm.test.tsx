// The form's first paint, as static markup (the suite has no DOM): no secret input anywhere, no
// username or password label, and the words a field and the Fills choice carry.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { LoginForm } from "../../../../../src/toolpages/desk/vault/form/LoginForm";

const noop = () => undefined;
const html = renderToStaticMarkup(
  <LoginForm mode="add" takenIds={[]} onPending={noop} onDone={noop} onCancel={noop} />,
);

it("has no password or username field, and says where they go", () => {
  expect(html).not.toMatch(/type="password"/);
  expect(html).not.toMatch(/<label[^>]*>[^<]*(password|username)/i);
  expect(html).toContain("never on this page");
});

it("labels every field and explains the default Fills choice", () => {
  for (const label of ["Name", "Id", "Sites", "Fills"]) expect(html).toContain(`>${label}</label>`);
  expect(html).toContain("Ask me each time");
  expect(html).toContain("Allow dialog on this PC before every fill");
  expect(html).toContain("Open the vault window");
});

it("prefixes every field id, so two open forms never share one", () => {
  const two = renderToStaticMarkup(
    <>
      <LoginForm mode="add" takenIds={[]} onPending={noop} onDone={noop} onCancel={noop} />
      <LoginForm mode="add" takenIds={[]} onPending={noop} onDone={noop} onCancel={noop} />
    </>,
  );
  const ids = [...two.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]);
  expect(new Set(ids).size).toBe(ids.length);
});
