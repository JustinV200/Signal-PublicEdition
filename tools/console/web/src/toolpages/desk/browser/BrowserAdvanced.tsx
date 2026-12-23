// The Browser Advanced block (ds5 3): the Duo settings (the rules editor has the rest), the profile folders
// and sign-in file, the container browser's image and its rebuild command, and the files with
// Copy. Text only; nothing here reads a profile's or the cookie file's contents.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import styles from "../desk.module.css";
import { formatSize, PathRow, whenWords } from "../shared";
import { parseBrowserAdvanced } from "./parse";
import type { BrowserAdvancedData as Extra } from "./parse";

const UNREADABLE = "can't read browser.toml";
const REBUILD = "docker build --pull --no-cache -t signal-browser:latest tools/browser/docker";
const DOCKER_CONFIG = "tools/browser/browser-docker.toml";
const BUILT_DATE_CHARS = 10;

function duoWords(duo: NonNullable<Extra["duo"]>): string[] {
  return [
    `voice heads-up ${duo.isVoiceHeadsUp ? "on" : "off"}`,
    ...duo.siteNames.map(([host, name]) => `${host} → ${name}`),
    duo.codeRelaySites.length > 0
      ? `code relay: ${duo.codeRelaySites.join(", ")}`
      : "code relay: off (no sites)",
  ];
}

/** `built 2026-12-01`, `not built`, `Docker not found`, ... */
function imageWords(docker: Extra["docker"]): string {
  if (docker.image === "built") return `built ${docker.builtAt?.slice(0, BUILT_DATE_CHARS) ?? ""}`;
  return docker.detail ?? docker.image;
}

/** `3.1 KB, saved 14:02`, or `none saved yet`. */
function cookieWords(cookies: Extra["cookies"]): string {
  return cookies
    ? `${formatSize(cookies.bytes)}, saved ${whenWords(cookies.modified)}`
    : "none saved yet";
}

function PolicyBlock({ extra }: { extra: Extra }) {
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>Policy</h3>
      <dl className={styles.facts}>
        <dt>Duo</dt>
        <dd>{extra.duo ? duoWords(extra.duo).join(" · ") : UNREADABLE}</dd>
      </dl>
    </section>
  );
}

/** The block. */
export function BrowserAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseBrowserAdvanced(data.extra), [data.extra]);
  if (!extra) return null;
  return (
    <div className={styles.advanced}>
      <PolicyBlock extra={extra} />
      <section className={styles.block}>
        <h3 className={styles.subhead}>Profiles and sign-ins</h3>
        <dl className={styles.facts}>
          {extra.profiles.map((profile) => (
            <PathRow
              key={profile.folder}
              label={profile.use}
              path={profile.folder}
              extra={profile.isPresent ? "present" : "absent"}
            />
          ))}
          <PathRow label="Sign-ins" path={extra.cookieFile} extra={cookieWords(extra.cookies)} />
        </dl>
        <p className={styles.quiet}>Encrypted for your Windows login; never shown here.</p>
      </section>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Container browser</h3>
        <dl className={styles.facts}>
          <dt>Config</dt>
          <dd>
            <code>{DOCKER_CONFIG}</code>{" "}
            <span>{extra.docker.isConfigPresent ? "present" : "absent"}</span>
          </dd>
          <dt>Image</dt>
          <dd>
            <code>signal-browser:latest</code> {imageWords(extra.docker)}
          </dd>
          <PathRow label="Rebuild" path={REBUILD} />
        </dl>
      </section>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Files</h3>
        <dl className={styles.facts}>
          <PathRow label="Config" path={extra.configFile} />
          <PathRow label="Downloads" path={extra.downloadsFolder} />
        </dl>
      </section>
    </div>
  );
}
