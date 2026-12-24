// The mock's Fleet page: the provider's `view` (what `fleet devices --json` prints plus the paired
// phones) and `advanced`. Made-up names only. Flag: --hw-fleet many|only-this-pc|no-phone|
// phone-off|phone-error|error
//   many (default): this PC, two other PCs, a long-named PC, two phones, one paired phone, and a
//     hostile name shown as text; only-this-pc: nothing else on the tailnet; no-phone: phone access
//     is on with no phone paired; phone-off: phone access is off; phone-error: the phone file
//     can't be read (the devices still show); error: Tailscale is signed out.
const MS_PER_DAY = 86_400_000;
const S_PER_DAY = 86_400;
const LONG_NAME = "build-server-with-a-very-long-name-that-has-to-wrap-on-a-narrow-phone-screen";
const FAILED = {
  ok: false,
  error: "Tailscale is signed out or stopped here.",
  fix: "Open Tailscale and sign in, then Check again.",
};

const device = (name, os, extra = {}) => ({
  name,
  os,
  online: true,
  last_seen: null,
  this_pc: false,
  phone: ["android", "iOS"].includes(os),
  ...extra,
});

const iso = (daysAgo) => new Date(Date.now() - daysAgo * MS_PER_DAY).toISOString();

function devices(mode) {
  const here = device("desk-pc", "windows", { this_pc: true });
  if (mode === "only-this-pc") return [here];
  return [
    here,
    device("laptop", "macOS", { online: false, last_seen: iso(5) }),
    device("linux-box", "linux", { online: false }),
    device(LONG_NAME, "linux"),
    device("<img src=x onerror=alert(1)>", "windows"),
    device("pixel", "android"),
    device("tablet", "iOS", { online: false, last_seen: iso(40) }),
  ];
}

function phoneAccess(mode) {
  if (mode === "phone-off") return { on: false, phones: [] };
  if (mode === "phone-error") {
    return {
      error:
        "Phone access can't be read: the paired phones' file can't be read (JSONDecodeError). Fix or restore tools/console/.state/remote-devices.json, or delete it and pair the phone again.",
    };
  }
  const nowS = Date.now() / 1000;
  const phones =
    mode === "no-phone"
      ? []
      : [{ label: "Pixel", paired_at: nowS - 3 * S_PER_DAY, last_used_at: nowS }];
  return { on: true, phones };
}

/** The provider's `view` part for the `--hw-fleet` flag. */
export function fleetView(args) {
  const mode = typeof args["hw-fleet"] === "string" ? args["hw-fleet"] : "many";
  if (mode === "error") return FAILED;
  return { ok: true, data: { devices: devices(mode), phone_access: phoneAccess(mode) } };
}

/** The provider's `advanced` part: none yet. */
export function fleetAdvanced() {
  return { ok: true, data: {} };
}
