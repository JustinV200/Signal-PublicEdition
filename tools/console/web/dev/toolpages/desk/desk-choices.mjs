// The mock's lists behind the desk tools' settings Selects: the resume Word files (jobhunt) and
// the vault's logins (used by mail-digest's login_credential). Same shape as the server's
// `choices` part data: `{options: [{value, label, group}], missing, empty}`.
const RESUME_FILES = ["resume.docx", "AlexMorgan_base.docx"];

export const DESK_CHOICES = {
  "jobhunt/resume-files": {
    options: [
      { value: "none", label: "none (no resume tailoring file)", group: "" },
      ...RESUME_FILES.map((name) => ({ value: name, label: name, group: "" })),
    ],
    missing: "not in the resume folder",
    empty: "",
  },
  "vault/logins": {
    options: [
      { value: "school-sso", label: "School SSO (school-sso), sso.example.edu", group: "" },
      { value: "github", label: "GitHub (github), github.com", group: "" },
    ],
    missing: "not in the vault",
    empty: "The vault has no logins yet.",
  },
};
