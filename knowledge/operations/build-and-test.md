---
type: Runbook
title: "Build and test"
description: "Every gate of this repository, where to run it, and the language servers."
status: stable
review_after: 2027-01-29
generated:
  by: claude-code/opus-5.6
  at: 2026-12-29
verified:
  - at: 2026-12-23
    what: "env AEION_PROFILE=factory python3 tools/agents/tests/test_hooks.py: 97 tests, OK (5 failures before the suite cleared the AEION_ variables it inherits) (AEI-94)"
  - at: 2026-12-23
    what: "tools/git-hooks/tests/test_host_hooks.py: 3 passed under a global pre-push that refuses every push; red without the fixtures' core.hooksPath override (6/6 pre-push and 26/26 loops tests error) and without the loops fixture's local config (3 loops tests fail) (AEI-93)"
  - at: 2026-12-20
    what: "env AEION_PROFILE=factory python3 .claude/hooks/test_hooks.py: 1452 passed, 0 failed (8 red before fix); wait Stop with background_tasks or fullyIdle:false leaves findings unseen and state-bound seen resets after edits (RETRO-20261219-02)"
sources:
  - id: ci
    resource: ../../.github/workflows/ci.yml
    title: "CI"
  - id: lsp
    resource: ../../tools/claude-plugins/native-lsp/.lsp.json
    title: "Language-server registrations"
  - resource: ../../.claude/hooks/after-edit.py
    title: "after-edit.py, which names this doc as its spec"
  - resource: ../../.claude/hooks/project_files.py
    title: "project_files.py, which names this doc as its spec"
  - resource: ../../.claude/hooks/session-start.py
    title: "session-start.py, which names this doc as its spec"
  - resource: ../../.claude/hooks/sign-off.py
    title: "sign-off.py, which names this doc as its spec"
  - resource: ../../tools/aeion-settings
    title: "aeion-settings sign-off, the factory receipt check"
  - resource: ../../tools/claude-plugins/deno-lsp/scripts/deno-lsp
    title: "deno-lsp, which names this doc as its spec"
  - resource: ../../tools/claude-plugins/native-lsp/scripts/jdtls-launch
    title: "jdtls-launch, which names this doc as its spec"
  - resource: ../../tools/claude-plugins/native-lsp/scripts/tsc-lsp
    title: "tsc-lsp, which names this doc as its spec"
  - resource: ../../tools/isolated_git.py
    title: "isolated_git.py, which names this doc as its spec"
  - resource: ../../.claude/hooks/test_command_effects.py
    title: "test_command_effects.py, the inverse mirror of the guard's table"
  - resource: ../../tools/template-tests
    title: "template-tests, which names this doc as its spec"
  - resource: ../../tools/semgrep/requirements.in
    title: "requirements.in, which names this doc as its spec"
  - resource: ../../tools/git-hooks/pre-commit
    title: "pre-commit, which names this doc as its spec"
  - resource: ../../tools/git-hooks/machine-hook
    title: "machine-hook, which names this doc as its spec"
  - resource: ../../tools/knowledge/orphans
    title: "orphans, which names this doc as its spec"
  - resource: ../../tools/knowledge/stale
    title: "stale, which names this doc as its spec"
---

# Build and test

CI action revisions are pinned to upstream commit SHAs; review upstream changes before updating them.

| Layer | Gate | From |
| --- | --- | --- |
| Knowledge | `tools/knowledge/knowledge-check` | the root |
| Knowledge freshness | `tools/knowledge/stale`: a `review_after` date that has passed | the root |
| Knowledge reachability | `tools/knowledge/orphans`: a document nothing links | the root |
| Docs and code links | `tools/knowledge/doc-links` (`--diff origin/develop` before a push) | the root |
| Public docs: every tool path, action and `#section` they name exists | `tools/knowledge/tests/test_public_docs.py` | the root |
| Odd events: every hook and every agent's adapter answers them, and a forbidden call stays refused | `tools/agents/tests/test_odd_events.py` | the root |
| What a command does to a secret file: the guard's table against commands a person wrote, every spelling, and the programs themselves | `.claude/hooks/test_command_effects.py` | the root |
| Comments, file size, caps | `tools/repo-health/repo-health` | the root |
| Cryptography in a change | `tools/security/crypto-check --diff BASE`: a forbidden algorithm, or a compatibility-only one without its ADR ([crypto policy](../policies/crypto.md); skill `security-scan`) | the root, in git |
| A repository from another account | `tools/security/repo-check FOLDER`, before any of its code runs ([untrusted repositories](../policies/untrusted-repositories.md)) | the root |
| The template's own test suites (hooks, tools, evals, push gate, release, context, the crypto and repository checks, the dependency scan's decisions, the owner's settings, packs, adapters including the OpenCode, Pi and dsh plugins and the Pi RPC bridge, connector drift, the tag-pinned desktop install, loops) | `tools/template-tests` (each suite also runs alone; the script lists them) | root; Node 18+ for the three JavaScript adapter suites, reported NOT RUN without it |
| Known vulnerabilities in the tracked dependency files | `tools/osv/osv-scan`, and `--self-test` for the proof that it refuses an empty scan ([what makes it red](../policies/security.md#scans-and-reviews)) | the root, in git; Linux x86-64 and network |
| Unsafe code patterns (OWASP Top Ten) | Semgrep, installed as [below](#the-two-scans-on-your-machine) | the root; network |
| Connector copies | `tools/agents/adapter-check` (`--root` for a project that adopted the template) | the root |
| Your code | add your build, lint and test commands here, copied from CI | |

`stale` and `orphans` reject a missing root or `knowledge/` directory with a nonzero exit;
`orphans` also requires `knowledge/index.md`. An absent tree is not a successful empty check.
A valid knowledge directory with no dated documents still passes `stale`.

The pre-commit (`git config core.hooksPath tools/git-hooks`) runs `knowledge-check`, `doc-links`,
and `repo-health`, then gitleaks on what is staged, where it is installed. It also names the docs that a change left behind since
the default branch of `origin`; a pull request refuses those, the commit does not. The pre-push refuses a push of `develop` without a recorded `Review: OK`
and any direct push to `main`. Each hook first runs the one of the same name in the folder your account or system
names in its own `core.hooksPath`, and refuses what that one refuses (`tools/git-hooks/machine-hook`); the clone's `.git/hooks` stays off.
This needs git 2.26 or newer: with an older one, the hooks refuse.
Left out: `reference-transaction` and `post-index-change`, which git starts several times per command, `fsmonitor-watchman`, which has
a setting of its own, and a server's `pre-receive`, `update`, `proc-receive`, `post-receive`, `post-update` and `push-to-checkout`.
CI runs those three checks, `template-tests` and security scans on pushes to `main` or `develop` and pull requests targeting either.
OSV-Scanner is pinned by its checksum in `tools/osv/osv-scan`, and Semgrep with all its packages by their hashes in
`tools/semgrep/requirements.txt`; no scan runs a container image.
`stale` and `orphans` remain manual checks; CI exercises their fixtures through `template-tests`.
The suites do not depend on the caller's environment. Those that run the guards (the two in `.claude/hooks/`,
`tools/agents/tests/test_hooks.py` and `tools/security/tests/test_repo_check.py`) set the profile each case needs, whatever
they inherit or this clone's settings hold; `template-tests` runs them with `AEION_PROFILE=factory` exported, as an agent
runner starts them. What asks a person in the `human` profile is judged again in `factory`, where it must be a refusal. The adapter suite also keeps the hooks' per-session files in a
temporary folder of its own per run, so another user's files in a shared `/tmp` cannot refuse them.
Every suite that creates a repository imports `tools/isolated_git.py`, which drops the settings a caller gives git for
one command (`GIT_CONFIG_COUNT` with its keys and values, `GIT_CONFIG_PARAMETERS`); `template-tests` exports a
`core.hooksPath` override whose hooks refuse everything, and signatures nobody can make, so a suite that lets them through fails.
The suites also pass in a project that adopted the template and in a plain folder: a case that needs a repository
creates its own, and what needs the template's own clone is skipped where `.aeion-template` exists, with a reason that says so.
The pre-push and loops suites set `core.hooksPath` to `/dev/null` in their disposable repositories, so a
host's global git hooks cannot refuse their pushes; `tools/git-hooks/tests/test_host_hooks.py` runs both
under a global pre-push that refuses every push.

`.claude/hooks/test_command_effects.py` is the inverse mirror of the
[guard's table](../policies/security.md#what-a-command-does-to-a-secret-file). It holds commands a person wrote with the
verdict each must have, and never reads the table for those. These commands need no file that only one
system has. It then writes each line of the table in every spelling,
for each kind of secret, with a harmless twin, and gives a sample to the real hook and to every adapter. Last, it runs
each installed program on a fake secret in a throwaway folder and compares what happened with what the line says. Git's
automatic maintenance is off there: it would change files in `.git` in the background while the suite reads them. It is
red when a dangerous command passes, a harmless one is stopped, a line has no case, or a line disagrees with its
program. It uses no network and no real home folder, and prints which programs it could not run and why: on Linux the
macOS ones, for instance. In a project that adopted the template (`.aeion-template` exists), a line that disagrees with
a program of that machine is printed and does not fail, since only the template can correct its table.

`tools/agents/tests/test_odd_events.py` draws its events from a fixed seed, so a failure repeats, and keeps the
events that once crashed a hook. A new hook joins its `HOOKS` list; a wider search changes `SEED` and `EVENTS`
in a copy, never in CI.
No suite of the template takes from Python's `random` anything but `random.Random(seed)`;
`tools/git-hooks/tests/test_host_hooks.py` refuses it, and is silent about the tests of a project that adopted the template.

CI runs every check on Python 3.14, the minimum. In Æion Template's own repository a second job runs the
suites on 3.15 and a third on macOS; a project made from the template does not pay for them.

The session start names a Python older than 3.14 and goes on: the guards still work there, and refusing to
start would turn them off. It also names the doc gate's mode and framework mode, and, when the code carries
`@req` IDs but no framework address is set, how the owner connects it
([framework mode](../components/framework-mode.md)).

Many people run Æion Template in a plain folder, without git. The link and health checks, the context
fingerprint, the session-start summary and its `@req` search then walk the files on disk (skipping `.git`, `.aeion`,
dependencies, caches, the root's build output such as `dist/` or `target/`, and desktop files such as
`.DS_Store`; `.claude/hooks/project_files.py`). Each folder's `.gitignore` applies to it and below for
its simple rules (a name or glob, optionally ending in `/`); negations and paths with a slash are not
read, so what they would hide stays listed. Git counts only when its top level is the project
root: a folder nested in another repository, even a monorepo subfolder that repository tracks, is plain,
and the Stop sign-off reminder, which compares branches, stays silent there. Every harness hook command
falls back from `git rev-parse --show-toplevel` to the current folder. A repository before its first commit
has no `HEAD`, so the context fingerprint is its files alone, as in a plain folder. Only `doc-links --diff`,
which compares commits, needs git. A folder whose `.git` git cannot read is a broken repository and fails, as does a
missing comparison base; a valid empty change set remains successful and an unavailable check is
never reported as clean.

Header traceability is extension-independent and bounded; see the discovery scope in
[specs-first](../policies/specs-first.md). The Stop reminder preserves spaces/Unicode in edited
paths and reports an unavailable link check once; unreadable input or a session id shaped like a
path has nothing recorded and passes. A Stop paused on in-flight background work — Claude Code's
`background_tasks` carrying a running or pending entry with an `id`, or Antigravity's `fullyIdle: false`
(malformed or already-finished entries fail closed) — neither interrupts the wait nor marks findings as
seen (the factory profile still writes its receipt), so the final Stop still checks them. Seen findings
in `<tmp>/claude-sign-off-<session>` are bound to a digest of the repository and session state
(`aeion_settings.sign_off_inputs`: `head`, `state`, `edited`, `base`, `handover`): repeated Stops on an
unchanged state never loop (and `stop_hook_active` still exits 0 immediately), while later work resets
the seen set so findings that remain true block again at the next Stop. It also says once per state when the session changed interface files
(the suffixes in `project_files.py`, which `knowledge-check` shares): the rendered-page evidence of
the [UI policy](../policies/ui-ux.md) is the agent's to produce, and no hook can judge it. The path guard and after-edit also cover MultiEdit and
NotebookEdit (`notebook_path`). `repo-health --json` exposes its source suffix
set and selected file count; its caps are not language-aware lint or security coverage.

Policy hooks require Claude Code 2.1.295+ for `onFailure: block`; the Bash/path guard and the [doc gate](../components/doc-gate.md) command timeout is three
seconds (context hooks use five; native adapter hooks use fifteen). Independently, the after-edit hook limits each checker to two seconds for fast feedback.
Nonzero exits, missing executables and timeouts produce exit 2 and at most 15 lines
of diagnostics. Direct script tests do not qualify live harness dispatch or runtime isolation.
After-edit checks require macOS, Linux or WSL: a timed-out check's process group is terminated
before capture pipes are drained, so ordinary descendants do not keep working after the timeout.

The same hook suite tests [bounded intake](../policies/bounded-intake.md), including file/range
thresholds, misleading limiters and preserved native edit/range fields. SessionStart adds two
short intake instructions and the flow mode within its existing 25-line cap. In the team flow it
names git hooks that are off and team work on `main`; hooks are on when the repository is configured with
`core.hooksPath` `tools/git-hooks`, whatever a runner overrides for each command (a git before 2.26 names no scope:
there, the value in force counts). Past
six changed paths or listed tasks it lists five and says how many more. It lists the moving tasks and
counts the `WAITING-OWNER` and `BACKLOG` ones with the oldest one's date. An entry's date is the latest
one its lines name, today at most, and an entry 30 days old shows it.

`work/` is ignored by git, so the task list never reaches a commit, a branch or a release (owner,
2026-12-25). Session start creates an empty `work/current.md` when the clone or worktree has none, in every
harness, and never touches one that exists; the sign-off creates it too. `knowledge-check` fails when git
tracks the file and names the fix. Git cannot say whether it changed, so the sign-off and the checkpoint
compare its save time with the base commit; a list nobody wrote in yet counts as not updated. Each clone,
worktree and cloud session has its own list: what others must know goes to an issue, `knowledge/` or the commit.
It also removes unfilled handover skeletons older than seven days and says when this session's
handover is behind ([context safety](context-safety.md)); the Stop sign-off says so once too.

The flow mode is a per-clone Git setting, read from the repository's local config only
(`git config --local`; includes and the global config do not count). Local mode is the default
(unset, or any value but `team`): commits stay local, the Stop sign-off asks at most one question per context in
the default `human` profile ([key docs](../components/doc-gate.md), changelog line), pre-push lets the user's push through, and the safety guards (secrets, Git
hook and force-push bypasses, large dumps) stay on. `git config aeion.mode team` turns on the team
flow: it works on `develop`, records a review before each push of it and reaches `main` only through
a reviewed release pull request with green CI. `git config --unset aeion.mode` returns to local mode.

In the `factory` execution profile (`tools/aeion-settings --profile factory` or `AEION_PROFILE=factory`),
the Stop sign-off hook runs headlessly on any active git branch without requiring `aeion.mode team`,
skips human-only `work/current.md`, `CHANGELOG.md` and interactive browser prompts, still enforces
stale-handover, `doc-links` and new top-level folder checks, and writes each session's own
machine-readable JSON receipt to `.aeion/sign-off/<session>.json` (including `spec`, the rules a change touches when the
repository has a [specification](../components/spec-signoff.md), `session`,
`ui_files_changed`, `status`, `checked_at`, UTC, for humans only, `run`, the id of the run that
wrote it, and every input of its verdict,
from `aeion_settings.sign_off_inputs()`: `head`, the commit `git rev-parse HEAD` named; `state`,
`aeion_settings.work_state()`, a digest of the tracked changes against HEAD and of every untracked,
non-ignored file by path and content, leaving out `.aeion/`, read through a copy of the index that
keeps its mtime so git's racy-entry check still applies; `edited`, a digest of this session's
sorted edited-files log, whose path `aeion_settings.edited_log()` builds and the edit hooks write;
`base`, the merge-base with the first of `origin/develop`, `develop`, `origin/main`, `main` that
exists, always resolved in this profile). The factory sign-off examines every file changed since that
base (committed since the merge-base, staged, unstaged and untracked, leaving out `.aeion/`), whether
an edit hook logged it or a shell command, a generator or a script wrote it: the receipt's
`edited_code` lists the code files examined and `ui_files_changed` the interface files among them,
changed by any means, and it runs `doc-links --worktree` whenever anything changed, docs alone included,
keeping every `RULE` line it prints (L1 to L4, about any path), because CI fails on any: an unchanged doc
whose source the change deleted, or an L4 the change introduced, is a finding. With `--worktree`,
`doc-links` compares the tree a commit would take with the merge base: the index when something is
staged, otherwise the tree `git add -A` would stage, built in a copy of the index; with
something staged the partly staged check below makes the two the same. So the `RULE` lines it prints are the ones
CI's `doc-links --diff` prints once that tree is committed: a doc reverted after its commit is an L3
here as in CI ([specs first](../policies/specs-first.md)). It reads the `Spec:` headers of untracked,
non-ignored files too, so a new file's broken header fails before it is added. The checks read the working tree but a commit takes the index, so when
something is staged (`git write-tree` of the index differs from HEAD's tree), the index tree is
compared with the working tree's, written by `git add -A` over the whole tree into a temporary copy
of the index (never an ignored file, the real index and the working tree untouched; git refuses a
pathspec that names the ignored `.aeion/`, so the diff leaves it out): each path
`git diff --no-renames` names between them (an edit made after staging, a doc removed from the index
but left untracked, a staged rename whose old path is back, a staged file deleted since, a mode
change) is a partly staged finding that says to stage it fully or unstage it. With nothing staged the
checked tree is what a later `git add -A` takes, so there is no such finding; a git call that fails is
the listing finding below. That set is a function of
`base`, `head` and `state`, so a receipt goes stale whenever it changes. The human team-flow reminder
still looks only at the files this session's edit hooks logged, and keeps only the L1 to L3 lines
about them. Only a session id of 1 to 100 letters, digits, `_` or `-` gets a receipt; any other
id, or none, gets none, and neither does the per-clone key a Devin, Droid or Antigravity session
falls back to without a native session id (Antigravity's `conversationId`) or a session nonce
(`aeion_settings.unbound_session()`, [compatibility](agent-compatibility.md)): every such session
shares it, so its sign-off is the finding `... is shared by every session of this clone`, never a
pass. Each run first writes a fresh random id to the
session's run marker, `aeion_settings.sign_off_run()`, `claude-signoff-run-<session>` in the temp
folder beside the edited-files log and outside `.aeion/sign-off/`, and records that id in its
receipt; a marker it cannot write is a finding (`this check cannot be recorded`). The hook then
removes the session's receipt before any check runs, and again if its write fails (saying so in one stderr line), so a failed check or write
never leaves an older pass standing; a receipt it cannot remove is a finding (`the previous receipt
could not be removed; this check cannot be recorded`), and one that survives no longer names the
latest run, so it is never current. If the marker and the receipt both fail in one run, the older
receipt reads as current while all its inputs are unchanged, and that run still blocks the stop and
names the failure. An edited-files log it cannot read is a finding too. A base is required, always
in the factory profile and in human team mode when the session edited files: no base ref, or a `git merge-base` that fails or prints nothing (an orphan branch,
a shallow clone without the common commit), is the finding `git could not name the base ...: fetch the
base branch or its history`, never an empty change; human team mode is told it once. A git listing
of the changes since that base that fails (its tree unreadable, as in a partial clone) is the finding
`git could not list the changes since the base ...`, never an empty change, and the checks that need
the whole list are skipped. Session start names the receipt, its check and the
on-demand run. The check is the one reader: `tools/aeion-settings sign-off <session> [--json]`,
read-only, exits 0 only when the receipt exists, names this session, says `pass`, its `run` equals
the run marker, and its `head`, `edited`, `base` and `state` equal the current ones; otherwise it
exits 1 with `missing`, `other session`, `needs_fix`, `stale: not the latest check` (the marker is
missing, unreadable or names another run), `stale: HEAD moved`, `stale: edited files changed`, `stale: base
moved` or `stale: tree changed`, `unbound session` for the shared per-clone key (whatever file it
names), and 2 for a malformed id, which it never reads. An idle session
cannot stand in for one that has findings, and no receipt vouches for a state that changed after it.

The Stop hook writes the receipt only as the session stops, too late for the agent to report it, so
`tools/aeion-settings sign-off <session> --run [--json]` runs the same hook now, with a synthesized
Stop event carrying `"on_demand": true`: the hook writes the receipt exactly as at a stop, prints
every finding (`finding: ...`, or a `findings` list in JSON) instead of blocking, and marks none as
seen, so the real Stop still blocks once on them. The command then prints the read-only check's
verdict and returns it, or 1 whenever this run reported a finding (a hook that could not run or
failed is one), even if the receipt reads current. It writes only ignored `.aeion/` state, never the owner's settings, and the guards
allow it. In the human profile it refuses with exit 2 and one line, and writes nothing; the hook
itself exits 0 on an `on_demand` event outside the factory, checking and marking nothing. `factory-run`
and `goldfish-spec` run it, fix its findings until it exits 0, put its output in the report, then
stop; the Stop hook re-checks at the stop.

## The two scans on your machine

CI runs the same commands. The dependency scan judges what git tracks, staged changes included:

```bash
tools/osv/osv-scan
```

Semgrep goes in a throwaway environment outside the project, with Python 3.14:

```bash
venv=$(mktemp -d)
python3 -m venv "$venv"
"$venv/bin/python" -m pip install --require-hashes --no-deps --only-binary :all: -r tools/semgrep/requirements.txt
PATH="$venv/bin:$PATH" semgrep scan --config p/owasp-top-ten --error
```

To update Semgrep, change its version in `tools/semgrep/requirements.in`, then run the command at the head of
`requirements.txt` with `--upgrade` and a date at least 14 days ago. Run the dependency scan next: an entry of
`osv-scanner.toml` that the new version no longer needs is listed as unused, and goes away.

## Language servers

`tools/claude-plugins/` is a local marketplace with `native-lsp`: TypeScript 7 (`tsc --lsp
--stdio`, the project's own compiler), Deno (`deno lsp`) and Java (Eclipse JDT LS on the project's
JDK, data outside the repository). One server per file extension: enable only those you use.

```bash
claude plugin marketplace add ./tools/claude-plugins --scope project
claude plugin install native-lsp@aeion-local --scope project
```

Check: an `initialize` answer, a definition and references through the `LSP` tool, a deliberate
type error reported then cleared, and the same after a fresh session. Roll back with
`claude plugin uninstall native-lsp@aeion-local --scope project`.

Agent-specific setup and qualification: [compatibility](agent-compatibility.md). Integration pins
require Python 3.14+ excluding 3.14.1. `knowledge-check` also validates public root/setup docs.

## Skill checks

`tools/skills/lint` checks the skills under `.agents/skills/`: `name` against its folder, a description of at most
1024 characters that names its trigger, a body of at most 150 lines and no duplicate name.
`tools/skills/tests/test_lint.py` is in `tools/template-tests`.
