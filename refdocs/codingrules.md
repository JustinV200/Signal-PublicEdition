# Coding Rules

Every agent that writes or reviews code in this repo follows these rules. Reviewers flag work that breaks them, as blocking or small ([refdocs/agents/reviewing.md](agents/reviewing.md)). If a rule truly doesn't fit a case, say why in a code comment and in your result report. The manager carries it into the commit message.

## 1. Small files, small functions

- One file, one responsibility. If describing the file needs the word "and", split it.
- Aim for under 200 lines per file. Past 300 lines, split the file before adding anything else.
- Functions do one thing and stay under ~40 lines.
- Max 3 levels of nesting. Use early returns or extract a helper instead of going deeper.
- Max ~4 parameters. Beyond that, pass an options object / struct.

## 2. Smallest complete change, reuse before you write

- Build what the task needs and stop. No option, wrapper, config or "for later" code nobody asked for; name what you left out in your report.
- Finish every part the change touches: callers, tests, fixtures, config, exports. Check what it could break: data it would destroy or expose, callers that stop working.
- Search for an existing helper first, then take the first that fully works: an existing helper, the standard library or a platform feature, a dependency already installed, then the least new code a reader gets at a glance.
- Fix a bug at its root: find every caller of the function first, then fix the shared code once.
- Code you move or merge keeps its error handling and validation. Between two options of equal size, take the one that's right on edge cases.
- Never cut these to save code: validation at boundaries, error handling that prevents data loss, security, accessibility, calibration real hardware needs, or anything the user asked for.
- If the same logic shows up twice, extract it into a shared module. No copy-paste.
- Write functions so they can be reused: inputs come in as parameters, no hidden global state, return values instead of mutating arguments.
- Shared code lives in a shared package (e.g. `shared/`, `common/`, `core/`), not buried inside one feature's folder.
- Extract on real reuse, not imagined future reuse. Don't build abstractions nobody calls yet.

## 3. Many packages, clear boundaries

- Split the code into many small packages/modules by feature or domain, each with a single purpose.
- Each package exposes a small public API through one entry point (`index.ts`, `__init__.py`, `mod.rs`, etc.). Other packages import from that entry point only and never reach into its internals.
- Dependencies point one way: features depend on shared/core code, never the reverse. No circular imports.
- Each package has a short `README.md` covering what it does, its public API, and what it depends on.

## 4. Folder hygiene

- No more than ~10 source files in one folder. When a folder passes that, group the files into subfolders by concern.
- Keep nesting reasonable: no more than ~5 levels below the source root.
- Folder names say what's inside. No `misc/`, `stuff/`, `temp/`, `new/`. A `utils/` folder is fine only if it's split by topic (`utils/strings/`, `utils/dates/`).
- Tests mirror the source structure so a file's tests are easy to find.

## 5. Comments

- Every source file starts with a header comment: what the file is for and where it fits in the system.
- Every public function, class, and method gets a doc comment: purpose, parameters, return value, and errors it can throw.
- Comment non-obvious logic inline, especially the *why*: business rules, workarounds, edge cases, performance tricks.
- Update comments in the same change as the code they describe. A stale comment is a bug.
- Known gaps get a `TODO:` with enough context for someone else to act on it.
- No commented-out code. Delete it; git remembers.

## 6. Naming

- Descriptive names over short ones: `retryDelayMs`, not `rd`.
- Functions are verbs (`loadConfig`), booleans read as yes/no questions (`isReady`, `hasAccess`), collections are plural (`users`).
- Follow the language's casing conventions and stay consistent across the repo.
- No magic numbers or strings. Name them as constants; keep tunable values in config files.

## 7. Errors and safety

- Handle an error where you can actually do something about it. Otherwise let it propagate with added context.
- Never swallow an error silently.
- Validate input at the boundaries: user input, network responses, files, environment variables.
- Secrets come from environment variables or a secrets manager, never from source code.
- Local servers (TCP, HTTP, WebSocket) bind to 127.0.0.1 only and require a per-user random token, which they write to a gitignored state file and check with a constant-time compare. Any web page can reach localhost, so close the connection on the first malformed or unauthenticated request.

## 8. Testing

Tests and test runs cost time and tokens, so spend them where they catch real bugs. If a bug wouldn't cost data, money, safety or a broken main flow, don't test it.

**What to test**

- The key things: core logic, edge cases that would really bite, security boundaries, and anything that talks to hardware, networks or other processes (use fakes). Every bug fix gets one regression test that would have caught it.
- Skip the trivial: pass-through wrappers, simple glue, and what the type checker or linter already catches. No tests that just assert defaults or constants (checking that the example config matches the code defaults is fine if it guards real drift). No exhaustive permutation tests on normal tasks, and no five tests where one good one does the job.
- Aim for about 3-6 tests per new module, and justify more. Several cases of one behaviour go in one `parametrize`. One test covers a whole fallback family. Test the public API, not private helpers or message wording. Security-boundary tables (permission, bypass, redaction, path checks) and a hard task's randomized rule tests are exempt from the count, but stay parametrized.
- Tests are small, independent of each other, and named for the behaviour they check.
- When you touch a module, merge or drop its redundant tests instead of adding more.

**Randomized rule tests (hard tasks, as marked in the plan)**

- Generate random sequences of actions with members or processes that lie, stall, drop out or act at the same time, and assert what must always hold. Where there's no sequence to randomize, such as a path or permission check, a parametrized table of hostile inputs does the job.
- Simulate time and ordering (fake clock, scripted scheduler) so a seed replays exactly. Use fixed seeds and a small default run (seconds, not minutes), print the failing seed, and keep every sequence that ever failed as a fixed case.

**What to run**

- Only the tests a change can affect: its own package's, plus those of code that imports it. The implementer runs them before review, and they pass; the reviewer reruns only what it needs to verify.
- The manager runs the full suite (the suites of the tools the batch changes) once per landing batch, before the push.
- After a fix to a batch that already passed its full suite, rerun only the affected tests and live checks. Rerun the full suite only if the fix touches shared code: a core rule or storage layer, a wire or file format, config, test helpers or dependencies.
- New commits on main after a suite ran are no reason to rerun it, unless they changed code or tests that the batch's own packages or their importers use. Then rerun the affected tests.
- When you can't tell what a change affects, run the full suite.

## 9. Style and tooling

- Use the formatter and linter configured for the language. Code is lint-clean before review.
- Use static types where the language supports them (TypeScript over plain JS, type hints in Python).
- Prefer the standard library. Every new dependency needs a reason stated in your result report (the manager carries it into the commit message), and versions are pinned.
- No dead code, unused imports, or leftover debug prints.

### Rust

- Small single-purpose modules, under the same file and function limits as above.
- `cargo fmt` clean, and `cargo clippy` clean with warnings denied (`-D warnings`).
- `cargo test` covers key behavior only (section 8).
- Doc comments (`///`) on public items.
- A Rust tool gets a CI workflow that builds and tests it on each target it ships for.

## Reviewer checklist

- [ ] Each changed file has one responsibility and is under 300 lines
- [ ] No duplicated logic; existing helpers were reused where they exist
- [ ] Package boundaries respected: imports go through entry points, no circular deps
- [ ] No folder over 10 source files
- [ ] Header comment on every source file, doc comments on public APIs, inline comments on non-obvious logic
- [ ] Clear names, no magic values
- [ ] Errors handled or propagated, never swallowed; inputs validated at boundaries
- [ ] Key behavior tested (not everything), and tests passing
- [ ] Lint-clean, no dead code
