// The rooms mock's people, and how a member is named in a reply. Dev only.

/** A 64-hex id made of `seed` (4 hex) repeated. */
export const hex = (seed) => seed.repeat(16);

export const at = (time) => `2026-12-21T${time}.000Z`;

export function person(seed, name, role = "member", label = null, labelText = "") {
  const key = hex(seed);
  const short = `${seed} E4A8`.toUpperCase();
  return {
    key,
    keyShort: short,
    keyFull: key
      .toUpperCase()
      .match(/.{1,4}/g)
      .join("-"),
    name,
    role,
    label,
    labelText,
  };
}

export const PEOPLE = {
  you: person("aa01", "Ali Khan", "manager", "you"),
  sam: person("5b0d", "Sam Reyes", "member", "known", "known: you share Ops"),
  dana: person("77ee", "Dana Ng", "owner"),
  jo: person("3c3c", "Jo Park"),
  priya: person("9f9f", "Priya Shah", "member", "new", "new to you"),
};

export const named = (who) => ({
  key: who.key,
  name: who.name ?? who.keyShort,
  keyShort: who.keyShort,
  keyFull: who.keyFull,
});
