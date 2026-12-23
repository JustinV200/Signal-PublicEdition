// The Add and Edit login form's pure rules: the id suggested from a name, the origin check, the
// field errors, and that the request bodies carry only the four page fields (never a secret).
import { expect, it } from "vitest";
import {
  addBody,
  checkOrigin,
  editBody,
  formErrors,
  ID_PATTERN,
  idFromName,
} from "../../../../../src/toolpages/desk/vault/form/formRules";
import type { LoginFields } from "../../../../../src/toolpages/desk/vault/form/formRules";

const FIELDS: LoginFields = {
  name: " Canvas ",
  id: "canvas",
  origins: ["https://a.com"],
  confirm: "never",
};

it.each([
  ["GitHub", [], "github"],
  ["Work login", [], "work-login"],
  ["Café Ünïcode", [], "cafe-unicode"],
  ["!!!", [], "login"],
  ["GitHub", ["github"], "github-2"],
  ["GitHub", ["github", "github-2"], "github-3"],
])("idFromName(%j, taken %j) is %j", (name, taken, want) => {
  expect(idFromName(name, taken)).toBe(want);
});

it("idFromName keeps a long name inside the id pattern, even when taken", () => {
  const long = "x".repeat(100);
  const first = idFromName(long, []);
  expect(first).toMatch(ID_PATTERN);
  const second = idFromName(long, [first]);
  expect(second).toMatch(ID_PATTERN);
  expect(second).not.toBe(first);
});

it.each([
  ["https://github.com", "https://github.com", false],
  ["https://github.com/login?x=1", "https://github.com", true],
  ["HTTPS://GitHub.com:443", "https://github.com", false],
  ["https://bücher.de", "https://xn--bcher-kva.de", false],
])("checkOrigin(%j) gives %j (note %j)", (text, origin, hasNote) => {
  const check = checkOrigin(text);
  expect(check).toMatchObject({ origin });
  expect("note" in check && check.note !== null).toBe(hasNote);
});

it.each(["http://a.com", "https://u:p@a.com", "https://[::1]", "github.com"])(
  "checkOrigin(%j) is refused in words",
  (text) => {
    expect(checkOrigin(text)).toHaveProperty("error");
  },
);

it("addBody and editBody carry only the four page fields", () => {
  const sneaky = { ...FIELDS, password: "x", username: "y" } as LoginFields;
  expect(Object.keys(addBody(sneaky)).sort()).toEqual(["confirm", "id", "name", "origins"]);
  expect(Object.keys(editBody("canvas", sneaky)).sort()).toEqual([
    "confirm",
    "id",
    "name",
    "origins",
  ]);
  expect(addBody(FIELDS).name).toBe("Canvas");
});

it.each([
  [{ name: "  " }, "name", false],
  [{ id: "Bad Id" }, "id", false],
  [{ id: "taken" }, "id", false],
  [{ id: "taken" }, null, true],
  [{ origins: [] }, "origins", false],
])("formErrors %j (edit %j)", (change, field, isEdit) => {
  const errors = formErrors({ ...FIELDS, ...change }, ["taken"], isEdit);
  expect(Object.keys(errors)).toEqual(field ? [field] : []);
});
