// The comms group's mock settings rows (the tools' setup schemas, as `setup config <tool> --list`
// prints them), served by mock-comms.mjs.

import { digestModelRows } from "../model-rows.mjs";

const settingRow = (tool, id, type, value, description, hint, extra = {}) => ({
  id,
  file: `tools/${tool}/.state/${tool}.toml`,
  group: "",
  value,
  default: value,
  type,
  level: "basic",
  description,
  hint,
  min: null,
  max: null,
  choices: null,
  choices_from: null,
  unit: null,
  is_placeholder: false,
  ...extra,
});

const checkerRow = (id, type, value, description, hint) =>
  settingRow("mail-digest", id, type, value, description, hint, {
    file: "tools/mail-digest/assignment-check.toml",
  });

/** Each tool's settings rows (the one row each schema has; the digest's has four, brief none). */
export function commsSettings() {
  return {
    mail: [
      settingRow(
        "mail",
        "send.confirm",
        "bool",
        true,
        "Ask before every send",
        "Leave this on: turning it off lets Claude send mail without asking you",
      ),
    ],
    calendar: [
      settingRow(
        "calendar",
        "IntervalMinutes",
        "int",
        10,
        "How often the agenda cache refreshes",
        "minutes, e.g. 10",
        {
          file: "tools/calendar/schedule/schedule.psd1",
          min: 1,
          max: 1440,
          unit: "minutes",
        },
      ),
    ],
    rcs: [
      settingRow(
        "rcs",
        "send.enabled",
        "bool",
        false,
        "Let agents text other people",
        "off by default; texts to you stay on either way",
      ),
    ],
    "mail-digest": [
      settingRow(
        "mail-digest",
        "RunTimes",
        "times",
        "07:00",
        "When the digest runs each day",
        "24-hour local times, comma-separated, e.g. 07:00, 18:00 · saving re-runs the schedule step",
        { file: "tools/mail-digest/schedule.psd1" },
      ),
      checkerRow(
        "moodle.base",
        "str",
        "https://moodle.example.edu",
        "Your school's Moodle address",
        "https://moodle.yourschool.edu, no trailing slash",
      ),
      checkerRow(
        "moodle.courses",
        "list",
        "course-101:1001, course-202:1002",
        "Your Moodle courses, one tag:id each",
        "the course's tag in life/ and the number after ?id= on its page, e.g. course-101:12345",
      ),
      {
        ...checkerRow(
          "moodle.login_credential",
          "str",
          "school-sso",
          "The vault credential for the SSO login",
          "the vault login for your SSO host (its id)",
        ),
        level: "advanced",
        choices_from: "vault/logins",
      },
      ...digestModelRows(),
    ],
    brief: [],
  };
}

/** The mail tool's `accounts` list behind another tool's settings Select (the server's `choices` data). */
export const MAIL_ACCOUNT_CHOICES = {
  options: [
    { value: "alex@example.com", label: "personal (alex@example.com)", group: "" },
    { value: "alex@work.example.com", label: "work (alex@work.example.com)", group: "" },
  ],
  missing: "not a mail account here",
  empty: "",
};
