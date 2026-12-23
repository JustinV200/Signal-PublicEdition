# agents.claude.rooms

What a room session (role `room_agent` or `room_request`) gets in place of the owner's settings files, which it never loads. The room folder's own `.claude/settings.json` and `settings.local.json` aren't read either, so guards the owner keeps in a repo's settings don't apply: never pass an owner's live repo as the room folder.

- `read_owner_settings() -> OwnerSettings(deny, ask, sandbox, permission_switches, switches)`: the owner's own guards, from `settings.json` in `$CLAUDE_CONFIG_DIR` or `~/.claude`. `options.py` puts them in the flag settings.
  - A missing or blank file is no settings. An unreadable or malformed one raises `ValueError`, so no room session starts without a guard the owner relies on. `daemon/rooms` checks this first and refuses in plain words.
  - Paths relative to the config folder (`Read(/x)`, a `sandbox.filesystem` or `sandbox.credentials.files` path `x` or `./x`) are made absolute, since flag settings resolve them against another folder. If that folder's own name holds a wildcard character, it's refused.
  - The sandbox always gets `autoAllowBashIfSandboxed: false`, so every shell call still reaches the approval gate, and `allowUnsandboxedCommands: false`, so no command can leave it.
- `room_env(environ) -> dict`: `""` for each credential-like name in the daemon's environment (token, secret, password, key and similar) except the CLI's own sign-in, `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` (the CLI keeps that sign-in from the commands it runs) and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` (the CLI otherwise adds the owner's private memory for the folder's git repo) and `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` (a run leaves nothing behind).
  - Sign-ins this breaks in rooms, when they come from the daemon's environment: Bedrock through `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `AWS_SESSION_TOKEN` or a container token; Vertex through `GOOGLE_APPLICATION_CREDENTIALS`; Foundry through `AZURE_CLIENT_SECRET`, `AZURE_CLIENT_CERTIFICATE_PASSWORD` or `AZURE_FEDERATED_TOKEN_FILE`; `ANTHROPIC_IDENTITY_TOKEN` and its `_FILE`; mutual TLS through `CLAUDE_CODE_CLIENT_KEY`; a gateway or host sign-in (`CLAUDE_CODE_GATEWAY_TOKEN`, `CLAUDE_CODE_HOST_CREDS_FILE`, the `*_FILE_DESCRIPTOR` ones); and `CLAUDE_CODE_OAUTH_REFRESH_TOKEN` alone. The CLI's saved sign-in, an API key and `CLAUDE_CODE_OAUTH_TOKEN` are kept.
  - Known gap: this covers the environment only. A shell under room full auto runs as the owner, so it can still read files that hold credentials.

## Which owner settings reach a room

From the settings schema of CLI 2.1.354 (what the SDK bundles; the same version of the TypeScript Agent SDK publishes it as its `Settings` type). `restrictions.py` holds the carried ones and logs the names of all others it finds, once, so a new restricting setting never vanishes silently.

| Setting | In a room | Why |
| :- | :- | :- |
| `permissions.deny`, `ask` | carried | The owner's rules. |
| `permissions.blockReadsOutsideWorkingDirectories`, `blockWritesOutsideWorkingDirectories`, `denyInsteadOfPrompting`, `disableAutoMode` | carried when on | They only take away. With `denyInsteadOfPrompting` the CLI refuses whatever would have asked, so a room can only use what is allowed without asking. |
| `permissions.disableBypassPermissionsMode` | always on | Signal sets it for every session. |
| `permissions.allow`, `additionalDirectories`, `defaultMode` | dropped | They grant. The room's own policy and mode decide. |
| `permissions.blockReadsExemptPaths`, `workingDirectoriesAsGiven`, `workingDirectoriesExclude`, `blockFileToolReadsOutsideWorkingDirectories` | dropped | The CLI ignores them in the owner's file and only reads them from the program that starts it, so carrying them would switch them on. |
| `sandbox.*` | see [The sandbox](#the-sandbox) | Only known keys, and it never asks. |
| `availableModels`, `enforceAvailableModels`, `maxEffortLevel` | carried | Limits on models and effort. |
| `allowedMcpServers`, `deniedMcpServers`, `disabledMcpjsonServers` | carried | They narrow which of the room's picked servers load. |
| `disable*` when on, `enable*` when off | carried | The CLI's own rule for restricting values; it covers switches added later. |
| `disableAllHooks` | dropped | It would switch off the hook that limits the room. |
| `crossSessionInbound` (`hold`, `refuse`), `isolatePeerMachines`, `remoteControlAtStartup: false`, `autoUploadSessions: false`, `syncClaudeAiSkills` and `syncClaudeAiPlugins: false`, `feedbackDrafts: "off"`, `modelProposedGoals` (`alwaysAsk`, `disabled`), `autoContinueAtUsageLimit: false` | carried | They cut what reaches or leaves the session, or what it spends. Their other values are dropped. |
| `cleanupPeriodDays`, `desktopSessionCleanupPeriodDays` | carried | Not limits, but without them the CLI could delete old transcripts at its default age. |
| `hooks`, `allowedHttpHookUrls`, `httpHookAllowedEnvVars` | dropped | A hook can block a call, but it also runs the owner's commands on other people's text and can add private context. A block that must hold in rooms belongs in a deny rule. |
| `env` | dropped | Often holds credentials. The variables that matter are set in `room_env.py`. |
| `agent` | dropped | Its tool limits are replaced by the room's own. |
| `autoMode`, `useAutoModeDuringPlan` | dropped | Rooms never run in auto mode. |
| `modelSettings` | dropped | Effort preferences; a per-model cap in it is lost, `maxEffortLevel` isn't. |
| `askUserQuestionTimeout`, `dialogExpiry` | dropped | Signal's own gate handles questions and approvals. |
| `worktree`, `remoteTools`, `remoteControl`, `channelsEnabled`, `sshConfigs`, `sshHostCommands` | dropped | Features a room session doesn't start. |
| `enabledPlugins`, `pluginConfigs`, `skillOverrides`, `pluginRedirects`, marketplace keys | dropped | No owner plugins or skills load. |
| `fastModePerSessionOptIn`, `workflowKeywordTriggerEnabled` | dropped | `fastMode` isn't carried, so fast mode is off anyway; the workflow keyword is escaped in all room text. |
| `availableModelsMatch`, `deniedModels`, `isolation`, `lockedEffortLevel`, `permissions.webFetchAllowRulesSkipAsk`, `attributionProjectPolicy`, `strictPluginOnlyCustomization`, `allowManaged*`, `forceLogin*`, `allowedProviders`, `required*Version`, `policyHelper` and the like | dropped | The CLI honours them from managed settings only, which still apply to rooms. |
| `apiKeyHelper`, `customHeadersHelper`, `inferenceIdpOidc`, `proxyAuthHelper`, `aws*`, `gcpAuthRefresh`, `otelHeadersHelper`, `processWrapper` | dropped | Sign-in and launch helpers, not limits; a sign-in that needs one doesn't work in rooms. |
| `autoMemoryDirectory`, `autoMemoryEnabled`, `plansDirectory`, `claudeMdExcludes`, `fileSuggestion`, `statusLine` | dropped | Paths and commands for things a room doesn't load or show. |
| `skipWebFetchPreflight`, `skip*Prompt`, `skipWorkflowUsageWarning` | dropped | They only loosen. |
| `attribution` | replaced | Signal's own: none. |
| `attributionProject` | dropped | It only labels usage reports. |
| Everything else | dropped | Display, updates and preferences. |

## The sandbox

`sandbox.py` carries only the keys below, so one that a later CLI adds can't open a room's sandbox unseen: anything else is dropped and logged once by name. These are all the keys in the settings types of CLI 2.1.354, and three it reads that the types leave out. An owner without a `sandbox` setting gets none in rooms either.

A room's sandbox never asks. The CLI's sandbox questions aren't tool calls, so no hook sees them; in a room without full auto a member could keep putting them to the owner.

| `sandbox` key | In a room | Why |
| :- | :- | :- |
| `enabled`, `failIfUnavailable` | carried | With `failIfUnavailable: true`, a sandbox that can't start stops the room session. |
| `autoAllowBashIfSandboxed`, `allowUnsandboxedCommands` | always off | Each shell call reaches the approval gate, and none can leave the sandbox. An enabled sandbox that can't start (as on Windows with CLI 2.1.354) means a room gets no shell: the CLI refuses each command. The room hook also refuses `dangerouslyDisableSandbox`, with or without a sandbox. |
| `limits` | carried when `all` | `network` leaves the files open. |
| `network.strictAllowlist` | always on | A host that isn't allowed is refused, not asked about. **With no `allowedDomains`, the shell in the owner's rooms has no network at all**, where their own sessions would ask. |
| `network.allowedDomains`, `allow` | carried | The hosts the owner already allows; emptied when they use their own proxy (below). |
| `network.deniedDomains`, `deny`, `covers` | carried | They only restrict (`covers: "everything"` holds WebFetch to the list too). |
| `network.ask` | becomes `deny` | |
| `network.httpProxyPort`, `socksProxyPort` | dropped, and no hosts are allowed | The owner's proxy replaces the CLI's, which is the one that checks the list, and may allow less than the list does. |
| `network.tlsTerminate` | dropped | It serves masks and rules on single requests; without it the CLI refuses the whole host such a rule is about. |
| `network.trustGitOverSsh`, `allowUnixSockets`, `allowAllUnixSockets`, `allowLocalBinding`, `allowLocalPorts`, `allowMachLookup` | dropped | Ways to reach a program outside the sandbox. |
| `network.allowManagedDomainsOnly`, `filesystem.allowManagedReadPathsOnly`, `allowManagedExcludedCommandsOnly`, `bwrapPath`, `socatPath` | dropped | The CLI honours them from managed settings only, which still apply to rooms. |
| `filesystem.deny`, `denyRead`, `denyWrite` | carried, paths made absolute | They only restrict. |
| `filesystem.ask` | becomes `deny` | |
| `filesystem.allow`, `allowWrite`, `allowRead` | carried, paths made absolute | The paths the owner already opened. |
| `filesystem.disabled` | dropped | It opens every file. |
| `credentials.files`, `envVars` | carried, every entry as `deny` | A `mask` would let a room's shell use the owner's real credential through the CLI's proxy. |
| `credentials.preset` | carried unless `none` | The known credential stores stay closed. On Linux the CLI ignores the preset while `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` is set; Signal's own secret deny rules still apply. |
| `credentials.awsPairs`, `allowPlaintextInject`, `sigv4` | dropped | They only serve masks. |
| `excludedCommands`, `allowAppleEvents` | dropped | They run commands or programs outside the sandbox. |
| `enableWeakerNestedSandbox`, `enableWeakerNetworkIsolation`, `allowNestedUserNamespaces`, `allowNewRepositories` | dropped | They weaken it. |
| `ignoreViolations` | dropped | It hides violations. |
| `ripgrep` | dropped | It runs the owner's own program; the bundled one is used. |
| `seccomp` (not in the types) | dropped | The owner's own paths to the Linux filter that blocks unix sockets; the CLI looks for its own instead. **If it finds none, a room's shell can reach unix sockets (Docker's, for example)**, so a Linux owner who needs these paths should check the filter's status in `/sandbox` without them. |
| `windows.backend` (not in the types) | dropped | It has no default: without it the CLI refuses sandboxed commands on Windows, so a room there gets no shell. |
| `enabledPlatforms` (not in the types) | dropped | It turns the sandbox off on the platforms it leaves out. Without it a room there needs the sandbox too, and gets no shell when it can't start. |

## When the CLI drops a value

One value the CLI rejects makes it ignore all flag settings (2.1.354 refuses to start when it's in the sandbox part, unless `failIfUnavailable` is false; otherwise it goes on without an error). We check the common ones here; `RoomClient` (`client.py`) asks the CLI what it loaded, stops the session when the settings are missing, and logs any single rule or key the CLI left out.

## What a room session may call and start

- `room_calls.py` (`room_input_refusal`): the inputs the room hook refuses of an allowed tool.
- `room_transport.py` (`RoomTransport`): the CLI transport that holds everything a room session
  starts, so it can be killed and proven gone.

Depends on: `models`, `roles`, `processes` and `claude_agent_sdk` (the two files above); the
rest on the standard library only.
