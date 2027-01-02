# Changelog

Every notable change, newest first ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
[SemVer](https://semver.org/)). Each change adds its line under Unreleased; `tools/release/release`
dates them at release time. Spec: knowledge/policies/engineering.md

## [Unreleased]

## [6.5.4] - 2027-01-02

- Improved: The security page lists the places where the command guard follows a value of the line (#152)

## [6.5.3] - 2027-01-02

- Fixed: The command guard allows an `ls` of a folder it cannot read, and still stops what would use its names (#150)
- Improved: The command guard says which kind of failure stopped a command, without quoting the command (#150)

## [6.5.2] - 2027-01-02

- Fixed: The command guard judges a command with the values its own line gives to variables (#148)
- Fixed: The command guard keeps the words after a `<( )` or a `>( )` with their command (#148)
- Improved: The docs say what the guards and the terminal check of `tools/aeion-settings` stop, and what only a sandbox does (#148)

## [6.5.1] - 2027-01-02

- Fixed: The command guard judges a command the same way in every substitution bash runs (#146)

## [6.5.0] - 2027-01-01

- Improved: To sign, the advice is now P-384, then ML-DSA: NIST ends P-256 and Ed25519 for new use after 2027 (#145)
- Improved: A vulnerability `main` already has no longer stops the other pull requests; one that a change adds still does (#142)
- Improved: The dependency scan refuses each line of a requirements file that gives no exact version, and names the line (#142)
- Improved: The pre-commit names the docs your change left behind, and looks for secrets where gitleaks is installed (#142)
- Improved: The development container takes no npm package published after a fixed day, and runs one install script, Claude Code's (#142)
- Fixed: The command guard reads the words of a line as the shell does, and judges a renamed git section by its new name (#142)
- Fixed: `repo-check` reads tags with `<` in a quoted value, and the text of a picture that holds another (#142)
- Improved: Semgrep 1.190.0, and the test suites also run on a Mac in CI (#142)
- Improved: The command guard accepts `cat file | head -n 80` beside other commands, and sizes a file after `cd folder` (#143)
- Fixed: The command guard judges a command the same way in every compound form of bash (#144)

## [6.4.4] - 2026-12-31

- Fixed: In the team mode, the pre-push checks every push, whatever the name of the branch it comes from (#140)
- Improved: After the update, `tools/aeion-settings` changes a setting only from your own terminal (over ssh: `ssh -t`) (#137)
- Fixed: The guards refuse more of the ways an agent could change your settings or skip a Git hook (#137)
- Fixed: The file guard refuses a call when it cannot tell which file the tool will open (#138)
- Fixed: A guard that answers just before its time limit gives its answer, instead of stopping with an error (#139)

## [6.4.3] - 2026-12-30

- Fixed: On a Mac, the test suite of the command guard passes: it now gives `base64` its file the way macOS wants it (#135)

## [6.4.2] - 2026-12-30

- Fixed: On a Mac, the test suite of the command guard no longer fails on a file that only Linux has (#133)

## [6.4.1] - 2026-12-29

- Improved: The question about “Untrusted code” gives the line that stops it for your own GitHub accounts, and `AGENTS.md` and
  the getting-started guide explain it (#131)

## [6.4.0] - 2026-12-29

- New: A request no longer overrides a rule. The agent keeps the rule, leaves out what breaks it and tells you which rule it is (#129)
- New: Name your own GitHub accounts once with `tools/aeion-settings accounts github.com/NAME`. Agents then run the code of your
  other repositories without asking you each time (#129)
- Improved: A small change takes far fewer steps. The rules and the page of a file come with it when the agent opens it, and its
  first edit is no longer refused (#129)
- Improved: `engineering.md` comes with the start of a session and after a compaction, without a file to open. OpenCode,
  Antigravity and Grok do not show that text, so they are asked to read it (#129)
- Fixed: After a compaction in OpenCode, the agent is asked again for the pages it no longer has in its context (#129)
- Improved: `AGENTS.md` starts with the five steps of a change. Plans, skills and longer guides are for larger work (#129)
- Improved: The guide to write an AxiomSpec starts from plain sentences, with aeion-framework 1.4.0 or later (#129)
- Improved: A new project starts with an empty page of owner's preferences (#129)
- Fixed: On a Mac with the system's Python 3.9, commands with `*` or `[ ]` are judged again instead of all being refused (#129)
- Fixed: The first check of the hooks asks for `.env.check`, so nothing is shown when the hooks are off (#129)

## [6.3.3] - 2026-12-29

- Fixed: Turning on the project's git hooks keeps the hooks your account or system already had, such as one that protects `main` (#127)

- Fixed: In the factory profile the guards refuse what they would ask, so a worker no longer waits for an answer nobody gives.
  The reason says so, and the worker takes another way or reports a blocker (#126)
- Fixed: A clone of the project itself, from its folder, a worktree or another clone, runs without a question. A local copy of
  another account's repository is now recognized as theirs (#126)

## [6.3.2] - 2026-12-29

- fix(tests): give the reality test two fixed markers, and refuse a suite that draws without a seed (Closes AEI-231) (#124)

## [6.3.1] - 2026-12-28

- New: The dependency scan now fails when it scans nothing, or when it cannot read a dependency file. Each CI log first
  shows that it refuses an empty scan. Run it yourself with `tools/osv/osv-scan` (#122)
- New: A vulnerability without a fix yet can be accepted in `osv-scanner.toml`, for one named file, with a reason and an
  end date at most six months away. The scan prints each one, and fails again from that date (#122)
- Improved: The code scan installs Semgrep 1.189.0 from PyPI, each package checked by its hash. It needs no container image
  any more (#122)
- Improved: After the update, commit a lockfile for each file the dependency scan names. The security policy says what to do
  when the scanner cannot read yours (#122)
- Improved: The optional outer loop uses claude-code-action 1.0.298 (#122)

## [6.3.0] - 2026-12-28

- New: The guard judges what a command does to a secret file, not only its name. A copy or a search of a whole folder that
  holds one is refused, and the reason names the file and how to leave it out (#120)
- New: A command that would change, move or delete a secret file asks a person first, also when it takes the whole folder.
  `git clean`, `git stash` and `find` are judged by the files they would really take (#120)
- New: The guard asks before an agent changes a file that opens your account, such as `~/.bashrc` or `~/.ssh/authorized_keys`.
  Reading them stays allowed (#120)
- New: The table of commands is one file, `.claude/hooks/command_effects.py`. Add a program with one line; a test suite checks
  each line against the program itself (#120)
- Improved: Everyday commands that only mention a secret file pass, such as a commit message, a pull request text or `echo`.
  So does a copy that leaves the file out with `--exclude` (#120)
- Improved: A Grep or `rg` with a glob is checked for the secret files the glob would reach, in every session. A glob such as
  `*.py` passes as before (#120)
- Improved: The guards answer within two seconds, and say why when a command is too long to check (#120)

## [6.2.2] - 2026-12-28

- Fixed: An agent can search for a secret file's name with an escaped dot, such as `rg "\.env" docs`. The guard refused it
  as a read of the file. The file itself stays closed, also in the same command (#118)
- Fixed: `cd /project && cat README.md`, `git diff --stat | cat` and `head -80` are no longer refused as unbounded output. After
  a `cd` to a literal folder, the file is measured in each folder the shell may be in. A large file is still refused (#118)
- Fixed: When a guard asks for a person's decision, every agent now shows why. Codex, Droid, OpenCode and the others got a
  refusal without its reason (#118)
- Fixed: The question about untrusted code names both accounts and says what follows a STOP. The update guide says who runs
  the commands when the agent may not. On a machine without git, the guard no longer asks about every command (#118)
- Fixed: The template's own tests pass in a project that adopted it, and in a folder without git. Those that need the
  template's clone are skipped there, with the reason (#118)
- Fixed: The session start no longer calls the Git hooks off when a runner such as Droid-Shield overrides them for each
  command. The test suites ignore such an override too, and a setting that signs every commit or tag (#118)

## [6.2.1] - 2026-12-28

- Fixed: `tools/release/release` refuses a changelog where a code or HTML block could cut the release notes short. It printed
  the cut notes before. The message names the line; an example goes in the pull request (#116)
- Fixed: `tools/release/release` no longer takes a finished release for a stopped one when `VERSION` was put back. The same
  command still finishes a stopped release, now on any day and without `--date` (#116)

## [6.2.0] - 2026-12-26

- New: The prompt-defense hook sees four more traps: a JSON value that imitates more fields, a text that asks the agent for a
  secret or an action, an approval claimed inside a text, and sentences written in characters no screen shows. It also reads
  what `gh` and `glab` print, and 256 KiB instead of 64.
- Improved: A second trap in the same session gets its own warning. The first one used to silence it.
- New: `tools/security/repo-check` names what a person does not see in a repository's files: invisible text, terminal codes, hidden
  comments written for an agent, rules that say to run a file without reading it, and settings that act by themselves. The shapes
  live in `tools/security/unseen.py`, which a program that merges can ask about the lines a pull request adds.
- Docs: The security policy says to read a field with a program, and that a text never carries the owner's approval.

## [6.1.0] - 2026-12-26

- New: A specification committed with its lock works without a service. The agent gets each requirement when it opens the
  code, and cannot edit it before. Docker is now only for agents that cannot see the file, or for several projects.
- Improved: One read gives up to 16 requirements, it was 8. Places named twice are named once.
- Fixed: Another service, another pinned release or a changed specification is read again before an edit. The doc gate kept
  the first answer.
- Fixed: The stop's question no longer replaces the agent's answer: the agent is asked to give it again after. A headless run
  prints only the last message.
- Fixed: `tools/release/release --new-project` removes the template's own specification. A new project inherited rules that
  are not its own.
- New: `tools/framework/spec pull PROJECT-010` takes a program's accepted specification from your organization's registry. It
  writes the file, its imports and its lock; you commit them, and nobody needs the registry afterwards.
- New: `.devcontainer/` has everything in one container: Git, Python 3.14, Node, Claude Code, Codex and Pi. It works with Docker
  alone, in VS Code and in GitHub Codespaces, and the agent sees only the project's folder.
- Improved: `tools/agents/run codex` says when Codex will skip the hooks because nobody approved them. Codex itself says almost
  nothing, and `.env` was then readable.
- Improved: The template is five times smaller. The `skills/` library of 1,297 copied files and its `skill-route` selector are gone;
  the template's own skills stay. A project that edited a copied file keeps it when it updates.
- Fixed: The first tool call of a session is no longer refused while Claude Code writes its first usage record.
- Docs: the setups say when a project needs the service, and most do not.

## [6.0.0] - 2026-12-26

- New: `knowledge/operations/setups.md` explains every setup: local, team, factory, and with aeion-framework. The factory
  profile had no user guide before.
- New: `tools/framework/serve` runs aeion-framework in Docker on your own specification, on your machine only. Its actions
  are `check`, `up` and `down`; the tested framework release is now 1.1.11.
- New: The agent is asked once to read the key policies before its first code edit or plan, after a compaction and before it
  says it is done. `engineering.md` and `owner-preferences.md` hold for any code, `AGENTS.md` comes back after a compaction,
  `security.md` goes with a sensitive path and `ui-ux.md` with an interface file. Then the agent goes on.
  `tools/aeion-settings doc-gate warn|off` softens or silences it (owner, 2026-12-25).
- New: `tools/framework/spec-signoff` and `tools/framework/spec-change` name the rules a change touches and who may approve it.
  A result they cannot read is unknown, never a pass; the network is asked only with `--instance`. A core rule, one whose risk
  is critical, is the owner's, and so is a test of it that is gone, renamed or skipped. Recipe:
  `knowledge/operations/write-an-axiomspec.md` (#110)
- New: `tools/release/release --notes` writes every release note in one short format. What it leaves out or cuts is named on
  the error output, and `CHANGELOG.md` keeps its lines. They now start with `- New: `, `- Improved: ` or `- Fixed: `, and their
  first sentence, 140 characters at most, becomes the note; older lines still work (`knowledge/policies/release-notes.md`) (#110)
- Improved: After the update, install Python 3.14, the new minimum, and put it first in your `PATH`. It was 3.12; aeion-framework
  asks for the same (owner, 2026-12-26). The session start names an older one without stopping.
- Improved: The README is shorter and opens with a demo, and the `docs/` folder is removed. The reference tables moved to the
  setups, the architecture and `command.md`, the Superpowers license notice to `CREDITS.md`. An update leaves a project's own
  `docs/` files alone.
- Fixed: Hooks and agent adapters no longer crash on an event or a session file they cannot read. The adapter refuses the call
  when a transcript or a saved state is damaged. A command naming an unknown `~user` no longer crashes the doc gate.
- Fixed: The shell guard no longer takes a push followed by another command for a force push. `git push && rm -f x` passes (#111)
- Fixed: A resumed session is not asked again for the docs it has read. Its transcript still holds them (#111)
- Fixed: An agent can open a screenshot over 64 KiB, except in Droid, which resends it whole. The intake guard sized pictures as
  if they were text.
- Fixed: The shell guard checks a 128,000 character command in time. It took four seconds, past its three-second limit.
- Fixed: `tools/knowledge/doc-links --for` a file outside the project names no doc instead of crashing.
- Improved: While the framework's service is down, the doc gate reads the rules of the pushed branch when their fingerprint is right (#110)
- Docs: the rules of the template are written down in `knowledge/spec/spec.json`, each with the tests that check it (#110)
- Docs: `AGENTS.md` gives the one shape of a release note, the shape every published release has (owner, 2026-12-26) (#111)
- Docs: `command.md` named `tools/aeion-settings show`, which does not exist, and left out four skills.
- Tests: `tools/agents/tests/test_odd_events.py` sends every hook and every agent's adapter hundreds of odd events and checks
  that each gets an answer, and that a forbidden call stays refused. CI runs on Python 3.14, and on 3.15 in this repository.
- Tests: every command, action and section the public docs name exists.

## [5.0.1] - 2026-12-25

- Docs: the README drops its link to the Æion modules, which visitors could not open.

## [5.0.0] - 2026-12-25

- Changed: `work/` is ignored by git, so the open tasks in `work/current.md` stay on each machine (owner, 2026-12-25).
  Session start creates an empty list when a clone or worktree has none, `knowledge-check` fails when git tracks it, and
  `--new-project` adds the adapt task without dropping yours. A `develop` push that changes only that file no longer
  skips the review. **In a project that tracks it:** `template-update` names the step. Copy the file aside in every other
  clone first, since pulling the change deletes it there; then run `git rm --cached work/current.md` and commit.
- Changed: the passive skill pool is sorted into folders, `skills/<source>/[<plugin>/]<name>/`, instead of 525 folders
  side by side; catalog ids and `pool.py search` are unchanged. agent-skills moves to 0.6.19, and the two Anthropic
  plugin repositories to their latest commit at least 14 days old; ECC v2.2.3 is still the latest release.
- Added: `CONTRIBUTING.md`, issue forms and a pull request template, and `SECURITY.md` points to GitHub's private
  vulnerability reports.

## [4.9.2] - 2026-12-25

- Docs: Agent compatibility no longer calls Devin, Droid and Antigravity untested: the owner uses them and Grok with the
  template and reports no bug (2026-12-25). The README says so, and drops its link to `aeion-core`.

## [4.9.1] - 2026-12-25

- Fixed: `tools/release/release` took the first text that looks like a heading for the heading, so a changelog that
  names `## [Unreleased]` in its introduction was cut at the wrong place, and so were the release notes. Only a line
  that starts with it counts now. A second such line, even in an example, or a section cut by a code block is refused
  and nothing changes; indent the example by one space. Each file is replaced in one step: a full disk no longer leaves
  half a changelog, and the same command finishes a release or a `--new-project` that stopped on the way (AEI-133).

## [4.9.0] - 2026-12-25

- Security: protection against booby-trapped repositories (owner, 2026-12-25, after the Hermes study).
  `tools/security/repo-check <folder>` reads a foreign repository without running any of it and stops on code
  that runs at import, decoded or downloaded text that is run, compiled files, files an editor or an agent
  starts by itself, and more. What it could not read is never cleared. `guard-bash` (new module
  `.claude/hooks/foreign_repo.py`) asks a person before a command runs code from another account's repository that
  was not checked or has changed since (a commit, an edit, a patch), clones and runs in one go, or pipes a
  download into a shell. Spec: `knowledge/policies/untrusted-repositories.md`.

## [4.8.0] - 2026-12-24

- Changed: the context rule moves to 450k/500k (was 340k/390k) in every harness, with the notice at 410k: the
  handover and compaction at 450k, both forced at 500k. Native windows follow: Claude Code and Codex compact
  at 450k, Droid at 465k, Antigravity's managed launch at 450k. Codex declares a 620k context window (was 500k), so
  500k stays inside its 589k effective window. OpenCode's own compaction, at 85% of the input window and so often
  before 450k, is no longer refused without a verified handover, which failed the step and every prompt after it: it
  runs, and the next tool result asks once for the handover and checkpoint it owes. Its plugin also reads the end or
  failure of a compaction, so one that finishes without the hook no longer stops later ones.

## [4.7.7] - 2026-12-23

- Fixed: `tools/agents/tests/test_hooks.py` clears the `AEION_` variables it inherits, so it passes in a shell
  that exports `AEION_PROFILE=factory`; `tools/template-tests` now runs it that way (AEI-94).

## [4.7.6] - 2026-12-23

- Fixed: the pre-push and loops test suites no longer fail on a host whose global `core.hooksPath` refuses
  pushes to `main`; `tools/git-hooks/tests/test_host_hooks.py` runs both under such a hook (AEI-93).

## [4.7.5] - 2026-12-22

- Fixed: `.claude/hooks/doc-gate.py` now also fails closed when a pinned snapshot digest is not held by
  the `aeion-framework` service (or behind a zero-oracle gateway returning opaque `404 NOT_FOUND`),
  instead of misclassifying the snapshot refusal as an unknown `@req` ID (detected during PR #89 review).

## [4.7.4] - 2026-12-22

- Fixed: `.claude/hooks/doc-gate.py` no longer treats an organization-mode `aeion-framework` refusal of
  `current` (including `404 NOT_FOUND` asking for a digest and `SNAPSHOT_REQUIRED`) as an unknown `@req`
  ID, failing closed instead of telling agents to remove valid annotations. Added optional
  `AEION_FRAMEWORK_SNAPSHOT` / `.aeion/settings.json` `framework_snapshot` support (validated 64-hex
  digest or `current`, also used by `tools/framework/axiom-api` and `tools/aeion-settings framework --snapshot`).
- Added: concise `Transitions and coherence` engineering rules in `knowledge/policies/engineering.md`
  (finish transitions, one transition per scope, subtract before adding, keep code human-readable).

## [4.7.3] - 2026-12-20

- Fixed: `.claude/hooks/sign-off.py` no longer consumes findings during an intermediate wait Stop
  (RETRO-20261219-02). A Stop paused on in-flight background work (Claude Code's `background_tasks`
  with a running/pending entry carrying an `id`, or Antigravity's `fullyIdle: false`; malformed or
  finished entries fail closed) exits 0 without marking findings seen (writing the factory JSON receipt
  as before). Seen findings are also bound to the repo and session state (`aeion_settings.sign_off_inputs`),
  so repeated Stops on an unchanged state never loop while subsequent edits re-enable reminders at the
  final Stop.
- Fixed: Codex context configuration now sets `model_context_window = 500000` in `.codex/config.toml`
  and `tools/agents/run codex` alongside `model_auto_compact_token_limit = 340000`. Compatible models
  whose catalog default is 272k (such as `gpt-6.3-astra`, 872k max) get a 475k effective window so
  Æion's 340k/390k thresholds are reachable, while Codex clamps smaller catalog models and unknown
  models to their native limits; callers on custom models without `max_context_window` can override with
  `-c`/`--config model_context_window=<N>`.
- Added: adaptive Antigravity 340k/390k context safety in `tools/agents/hook.py`, `.agents/hooks.json`
  (`PreInvocation`), `tools/context/budget.py` and `tools/agents/run antigravity`
  (`AGY_CLI_AUTO_COMPACT_OVERRIDE=340000`). The adapter reads live token usage (`PLANNER_RESPONSE`
  `input_tokens + cache_read_tokens + output_tokens`, reset at `CHECKPOINT`) from `transcriptPath` and
  delivers AEI-24-safe 300k/340k/390k notices via `PreInvocation`. Managed `tools/agents/run antigravity`
  sessions enforce hard 340k/390k closure alongside native 340k auto-compaction; Desktop App / IDE and
  raw `agy` runs stay advisory (`compaction_unavailable`) so sessions keep a fresh handover without
  stalling for a manual `/compact`.

## [4.7.2] - 2026-12-18

- Security: a Grep glob is read as ripgrep and the Grep tool read it (F39 follow-up). ripgrep reads every
  brace group as an alternation, so `{results}.jsonl` and `{.env}` are refused like the bare name; the
  secret-name check reads each piece the Grep tool splits the glob into (whitespace, then commas), so
  `*.md,id_rsa` is refused too. `*.md,*.py` and `{*.md,*.py}` stay allowed. A `**/` opening a brace
  alternative and a `/**` closing one keep ripgrep's recursive reading, so `tools{**/results.jsonl}` and
  `{tools/**}.jsonl` are refused too.

## [4.7.1] - 2026-12-18

- Security: the jobs that read outside text and publish refuse `tools/evals/results.jsonl` by name, and a
  Grep of a folder that holds it while git does not ignore it, so the F39 protection no longer depends on
  the project's `.gitignore` entry (a consumer that never merged the entry let them read it). They also
  refuse a Grep whose glob could reach an ignored or local-state entry (ripgrep's `--glob` wins over
  `.gitignore`; `**/evals/*` and `[!R]esults.jsonl` too, `**/*.md` stays allowed), and a Grep of a folder under an `.ignore` or `.rgignore`. The local-state checks are
  case folded (`Tools/Evals` on APFS); a glob is matched case-sensitively as well, so folding never narrows
  a negated class. Outside git, a Grep glob such as `.[!E]nv` no longer slips past the secret check.

## [4.7.0] - 2026-12-15

- fix(packs): the merge waits for every gate, releases merge with a merge commit, and typed fields fail closed (#81)
- feat(packs): add declarative Aeion Packs v1 (human-dev, autonomous-factory) and CLI validator (#80)

## [4.6.7] - 2026-12-14

- Security: the shared guards refuse the CLIs' credential stores and the commands that print a stored
  credential, in every harness (AEI-27). The secret names add `oauth_creds.json` (Gemini CLI, Qwen Code)
  and gcloud's `application_default_credentials.json`, `credentials.db` and `access_tokens.db`;
  `.config/gh/hosts.yml`, `.docker/config.json` and `.kube/config`, ordinary names only their folders make
  secret, are matched as the end of a path, so `inventory/hosts.yml` and a project's `config.json` stay
  readable. Bash also refuses `gh auth token`, `gh auth status --show-token`, `git credential fill`,
  credential helpers' `get`, `secret-tool lookup`, `security find-*-password -w`, gcloud's token printers
  and `kubectl config view --raw`. `security.md` says the `.claude/settings.json` Read deny covers
  Claude Code's Read tool only.

## [4.6.6] - 2026-12-14

- Security: Antigravity's two system messages carry only text the adapter owns, never repository data
  (AEI-24). The SessionStart `injectSteps` no longer holds the `session-start.py` context (branch name,
  `git status` paths, commit subjects, `work/current.md` titles, repo-health output). It holds the
  profile sentence, in the factory profile the receipt and `tools/aeion-settings sign-off <session> --run`,
  and a pointer to read `git status`, `git log -5 --oneline`, `work/current.md` and
  `tools/repo-health/repo-health` as data. A Stop `continue` reason is a fixed sentence: the sign-off
  findings go to `.aeion/stop-findings/<session>.txt`, which the reason names, with the receipt and
  `--run` in the factory profile. `session-start.py` and the doc gate still run at SessionStart.

## [4.6.5] - 2026-12-14

- Fixed: `doc-links --diff BASE --worktree` compares the tree a commit would take with the merge base,
  not a union of the committed, staged and unstaged diffs: the index when something is staged
  (`git diff --cached <merge-base>`, untracked files left out), otherwise the tree `git add -A` would
  stage, built in a copy of the index, so a spec a commit deleted and the working tree restored
  unchanged is unchanged and a file moved without git is a rename, as in CI. A doc reverted after its
  commit is now an L3 before the commit, as CI reports it after, so the factory sign-off no longer
  passes a tree CI rejects. Code
  reverted after its commit no longer asks for its doc; code staged and then reverted in the working
  tree still does, since a commit of the index carries it (AEI-22).
- Fixed: Antigravity registers SessionStart, and the adapter answers it with the start context in
  `injectSteps`. In the factory profile that context names the session's receipt and
  `tools/aeion-settings sign-off <session> --run`. A Stop with sign-off findings now answers
  `decision: continue` (Antigravity ignored Claude's `block`), once and only after a normal finish
  (`NO_TOOL_CALL`, no `continuationActive`); in the factory profile the receipt is written on every Stop.
  After a cancel, an error or a limit, the human and team profiles skip the sign-off (`sign-off.py`
  exits early on an `on_demand` event outside the factory), so the next normal finish still raises
  its findings (AEI-22).

## [4.6.4] - 2026-12-14

- Fixed: the hook test suite no longer inherits the caller's `AEION_` settings, so its human-profile
  sign-off and session-start cases pass when an agent runner exports `AEION_PROFILE=factory`;
  `tools/template-tests` now runs it with that profile exported. The adapter test suite keeps the
  hooks' per-session files in a temporary folder of its own per run, so another user's files in a
  shared `/tmp` no longer make its Droid tests error (AEI-21).

## [4.6.3] - 2026-12-14

- Fixed: the factory sign-off's working-tree index no longer names the ignored `.aeion/` in a
  `git add` pathspec, which git refuses, so a factory sign-off no longer always gets the listing
  finding in a repository that ignores `.aeion/` (a regression in 4.6.2). The test fixture now ignores
  `.aeion/`, as the template does (AEI-19).

## [4.6.2] - 2026-12-14

- Fixed: the factory sign-off examines every file changed since the base (committed, staged,
  unstaged, untracked), not only those an edit hook logged, so code changed through the shell (a
  generator, `sed`, a script) is checked and listed in `edited_code` and `ui_files_changed`; the base
  is always required in the factory profile, and none is a finding, never a pass; `doc-links` runs
  for a change of docs alone too. Devin and Droid sessions without a native `session_id` are keyed by
  a random nonce minted on each SessionStart but `compact` under `.aeion/sessions/`, so successive
  sessions no longer share an edited-files log, run marker or receipt; the per-clone fallback key (no
  native id and no nonce) gets a finding and no receipt, and `tools/aeion-settings sign-off` answers
  `unbound session` (AEI-19).
- Fixed: Antigravity sessions are keyed on the `conversationId` every hook sends, so each
  conversation gets its own edited-files log and factory receipt instead of the shared per-clone key;
  a present but unusable `conversationId` is refused (AEI-19).
- Fixed: a Devin or Droid `resume` mints a fresh session nonce instead of keeping the last one, which
  another session may have replaced: a resumed session never reads or replaces another session's
  receipt. In the human profile its sign-off reminder sees only edits made after the resume (AEI-19).
- Fixed: the factory sign-off keeps every `RULE` line `doc-links` prints (L1 to L4, any path), as CI
  does, so a deleted source of an unchanged doc or a new L4 is a finding; when something is staged,
  every path where the index tree differs from the working tree's (written by `git add -A` into a
  temporary index, leaving out `.aeion/`) is a partly staged finding, so a doc removed from the index
  but left untracked, a staged rename whose old path is back, a staged file deleted since or a mode
  change is caught too; and `doc-links --worktree` reads the `Spec:` headers of untracked, non-ignored
  files too (AEI-19).

## [4.6.1] - 2026-12-13

- Fixed: `.claude/hooks/guard-path.py` allows the `retro` loop to read Claude session transcripts
  under `~/.claude/projects/` for both the main checkout and the current linked git worktree, so
  running `retro` or `test_hooks.py` inside a linked worktree no longer fails with a path mismatch.

## [4.6.0] - 2026-12-13

- Added: headless `factory` execution profile (`tools/aeion-settings --profile factory` /
  `AEION_PROFILE=factory`, default `human`). Keeps the shared 340k/390k handover engine, guards and
  multi-CLI adapters intact while switching the active native skill set (`tools/aeion-settings skills`,
  adding `factory-run` and `goldfish-spec` and muting human-only skills) and running `sign-off.py`
  headlessly with a machine-readable receipt per session, `.aeion/sign-off/<session>.json`, bound to
  every input of its verdict (`head`, working-tree `state`, a digest of the session's `edited` files
  and the `base`) and to the `run` id of the run that wrote it, removed before the checks run, so a
  failed check or write never leaves an older pass, and a receipt that cannot be removed is a finding.
  Edits with no base git can name (no base ref, an orphan branch, a shallow clone), or a git listing
  of the changes since it that fails (an unreadable base tree), are a finding, never a pass. `tools/aeion-settings sign-off <session>` is its one read-only check: exit 0 only for this
  session's `pass` from its latest run (the run marker) of the current inputs, else `missing`,
  `other session`, `needs_fix` or `stale`. `tools/aeion-settings sign-off <session> --run`
  (factory profile only) runs the Stop hook's checks on demand, writes the receipt and prints the
  findings without marking them seen, exiting 1 whenever that run reported one, so the agent can fix
  and report before it stops.

## [4.5.2] - 2026-12-11

- Fixed: an interactive Codex or OpenCode session started by `tools/agents/run` keeps its terminal
  when a word of its prompt or an option value reads `exec`, `e` or `run`; only the subcommand
  itself (`codex exec`, `opencode run`) makes a run one-shot and gives it an empty input.

## [4.5.1] - 2026-12-11

- Fixed: a headless run started by `tools/agents/run` (Pi `-p`/`--print`/`--mode json`, `codex exec`,
  `opencode run`) no longer waits on an open standard input, so a review launched from a background
  shell starts at once instead of hanging until its deadline; `--stdin` keeps a piped input on
  purpose. A headless Pi run that has written no session two minutes after launch never started,
  and is stopped then (exit 124) rather than at the 30-minute deadline.

## [4.5.0] - 2026-12-11

- Security: the optional loops (off by default) run with narrower rights. Every loop reads text it
  did not write, so the Bash guard now applies loop rules (`.claude/hooks/loop_rules.py`) to its
  git and gh calls, and the loops that publish read no ignored or local-state file. The writing
  jobs run in a worktree of their own with exact commands. Projects that turned the loops on should
  update. Changed behaviour:
  - the retro writes proposals under `.aeion/retro-proposals/`, which the owner reviews and moves;
    it no longer edits skills, rules or knowledge, nor opens a pull request;
  - the watch fetches only the domains of the new `tech-watch/fetch-domains.txt`, and the
    orchestrator commits its package and opens the pull request;
  - inner works on `task/issue-N`, gets the issue's title and body in its prompt, runs the one
    `INNER_TEST_COMMAND` (default `tools/template-tests`), and starts only when a person with write
    access set `agent-ready`;
  - a loop sets only `loop:outer`, `needs-owner`, `severity:medium` and `severity:low`;
  - the outer loop reads CI runs as fixed JSON fields;
  - the path guard now also runs on Glob, in every session.

## [4.4.0] - 2026-12-08

- Added: a cryptography policy, `knowledge/policies/crypto.md`. It names one choice per job:
  argon2id for passwords, a SHA-256 or HMAC-SHA-256 digest for random tokens, and Ed25519 or ES256
  for new signatures. RSA signatures, bcrypt, scrypt and PBKDF2 are for compatibility only, each
  with an ADR. MD5, SHA-1 and `alg: none` are never used, and the token never chooses its algorithm.
  A shared HMAC key never signs what another party only verifies; a provider's webhook HMAC is
  verified as that provider specifies. Every stored hash or signature names its algorithm, so a
  migration rehashes or re-signs on use. Only an attack on the full algorithm or an official
  recommendation moves a choice.
- Added: `tools/security/crypto-check --diff BASE` reads the lines a change adds and refuses a
  forbidden algorithm (C1) or a compatibility-only one that no ADR covers (C2). A
  `crypto-check: <why>` comment declares a non-security use. Skill `security-scan` runs it.
- Added: the technical watch has a standing cryptography topic. It follows SHA-2, RSA, elliptic
  curves and ML-KEM/ML-DSA in IACR ePrint, NIST and ANSSI, and acts only on a full-algorithm attack
  or an official recommendation.
- Fixed: closure could still deadlock when code was staged before the alert. Closure can neither
  commit nor unstage code, so the `Docs-Checked:` trailer commit was refused. Closure now admits
  `git commit --only --allow-empty` with trailers and no path, whatever is staged: git records the
  trailers alone and the staged code stays staged.
- Fixed: closure read commands treated quoted text as shell operators, so `grep -E 'a|b' file` was
  refused. Quotes are now read as the shell reads them; `$` and backticks inside double quotes, a
  newline and an unclosed quote stay refused.
- Fixed: the first tool call after a compaction was denied ("native usage temporarily unavailable"),
  even a task-list update, because the new transcript holds no count until the first answer persists.
  In RECOVERING the first 20 calls pass unmeasured and the first count ends that grace; a call
  closure admits passes at any size.
- Fixed: a headless `tools/agents/run pi -p` stopped at its deadline printed nothing and lost the
  review. `run` now gives the run a session id (`--session-id`), Pi saves each finished turn there, and
  the overrun message names the session with the commands to open it or to ask it to finish.

## [4.3.0] - 2026-12-07

- Fixed: closure could not be left when the checkpoint's doc-links L3 asked for `Docs-Checked:`
  trailers. Those name docs that did not change, so nothing was staged, and closure refused every
  commit with an empty index. Closure now admits `git commit --allow-empty` when every `-m` is exactly
  one trailer that doc-links accepts; each `-m` is its own paragraph, so one commit carries them all.
- Fixed: a manual `/compact` (Claude and Droid) is never refused. Without a verified checkpoint it
  compacts, says no receipt exists and owes the closure, as the 390k stopgap does; Stop still
  refuses until a receipt settles it. An automatic compaction keeps its rule.
- Added: closure admits `TaskStop` and `KillShell`, so a session can stop its own hung background run.
- Added: `tools/agents/run pi` gives a headless run (`-p`, `--print`, `--mode json`) an 1800 s
  deadline, changed with `--timeout SECONDS`. On overrun it stops Pi's process group and exits 124,
  so a hung review fails closed.

## [4.2.1] - 2026-12-06

- Security: the optional pull-request review workflow is no longer installed. It moves from
  `.github/workflows/` to `.github/workflow-examples/pr-review.yml`, where GitHub does not run it,
  and the example is hardened: it checks out the base branch, so a pull request cannot rewrite its
  reviewer's rules; the change arrives as a diff file; the agent has no shell and its only write is
  the verdict a workflow step posts; a fork's pull request is skipped and the `id-token` permission
  is gone. `template-update` removes an untouched copy from an adopted project, also where the
  review was enabled (the secret and the variable leave the file untouched): such a project copies
  the example back into `.github/workflows/`. An edited copy is listed for review, never removed.

## [4.2.0] - 2026-11-30

- The UI policy says what a good interface is here, so the owner need not ask: one centred column
  with its width tokens, one grid, navigation that works on a phone (a way in and back, nothing on
  hover only, a URL per screen, no horizontal scroll at 375 px), designed empty, loading and error
  states, motion and wording rules, and the Apple HIG page and Chrome Modern Web Guidance guides a
  change reads first. A report says code verified, browser verified or not observed.
- A component with screens gets a ninth spec section, `## Interface`, before any screen is built:
  the screens, how each is reached and left on a phone and a desktop, its empty, loading and error
  states. `knowledge-check` warns, and never fails, when a component lists interface files in its
  `sources` without it. A plan for a first feature, a new app or a new package carries its layout,
  and adoption lists the interface folder in the UI policy so the doc gate asks for it.
- The repository policy decides the layout before the first feature (applications in `apps/`,
  shared code in `packages/`, folders by role, server and client code apart), names one dependency
  direction and says what keeps a growing repository readable. `repo-health` adds three warnings
  that never fail, shown at session start: a source file over 600 lines, a folder with more than 25
  source files, and an `apps/<name>` or `packages/<name>` without a `README.md`.
- A screen is signed off on the rendered page: the sign-off opens each changed screen in a real
  browser at 375 px and 1440 px and walks its navigation, or reports it NOT OBSERVED; the review
  checklist reads the screenshots against the UI policy; and in the team flow the Stop reminder
  says once when the session changed interface files.
- The `security-scan` skill carries OWASP checklists for its manual review, one question per
  category: the Top 10 2025 for a web application, the API Security Top 10 2023 for an HTTP API and
  the Top 10 for LLM Applications for code that calls a model. The reviewer uses the lens the diff
  touches and names the ones skipped; a category name alone is never a finding.

## [4.1.1] - 2026-11-27

- The README opens with badges, what the template does and why, a table of the nine agents and their
  hook sources, a flow diagram, a worked doc-gate example and the Æion family; the commands, links and
  anchors are unchanged, and the update example names v4.1.0.
- The README corrects three claims: Devin and Antigravity have no compaction checkpoint and Grok cannot
  refuse a compaction; `guard-bash` follows links only inside recursive searches; `template-update`
  proposes only for `AGENTS.md`, the merged agent settings and conflicts, lists an edited knowledge doc
  for review, and never touches `VERSION`, `CHANGELOG.md` or `work/`.

## [4.1.0] - 2026-11-27

- A 300k notice asks for the handover while the detail is still in context, once per climb, and
  refuses nothing. Claude compacts natively at the same 340k that raises the alert, so before this
  the handover was written after the compaction, from the summary.
- Closure keeps reads open: background task output, plain `git status`/`log`/`show`/`diff`, and browser
  reads of the open page (find, page text, console, screenshots). Writes, navigation, clicks,
  `--output`, `--ext-diff` and `--no-index` stay closed.
- The handover skeleton names what each section wants (the owner's rules, the exact next commands,
  evidence ids): what a compaction summary drops, not what it already holds.
- A handover is reported as behind when HEAD or `work/current.md` moved after it was saved: at session
  start, and once at the Stop sign-off. Unfilled skeletons older than seven days are removed at session
  start, and `repo-health` warns past 20 of them without failing.
- Session start lists the moving tasks of `work/current.md` and counts the waiting ones, with the date
  each was last changed (by `git blame` of its heading); entries unchanged for 30 days show that date.
- A push of `develop` that only fast-forwards `work/current.md` needs no review run.
- `- Owner decision:` holds the latest decision only, with its commit or PR (header of `work/current.md`).
- Token feedback tolerates a short status line again every five minutes, so the Claude app's request
  for a word on a long step no longer draws a narration warning.
- Clearer refusals: an environment dump in a heredoc names the Write/Edit tool, and a knowledge doc
  over 600 lines says by how many.
- The Claude 340k path is reported live once, from the desktop app; the runbook says so, and that
  the 390k path stays unverified.

- The Pi, OpenCode and dsh test suites no longer leave handover skeletons in the real `work/handovers/`
  (five per run). Their closure tests drive the real hook against this repository. A shared guard
  (`tools/agents/tests/leak-guard.mjs`) now removes what the suite's own sessions wrote, and fails the
  suite when any other new skeleton of its provider appears.
- Droid shares the 340k/390k rule with native auto-compaction and auto-resume: `lastCallTokenUsage`
  drives the gate, Stop allows continuation into `compactionTokenLimit: 355000` once the 340k
  handover verifies, and compact `SessionStart` injects an auto-resume directive pointing to the handover.
- Fix a Droid session deadlocking at 340k: every tool runs inside Droid's `Script`, which closure
  refused, so not even the handover could be written. `Script`, `WaitForScript` and `TodoWrite` now
  pass closure (each inner call still meets the gate; `Task` stays closed), and the adapter records the
  docs a Droid call reads or writes at PreToolUse, since inner calls send no PostToolUse; that record
  loads no framework brief.
- Fix a Droid session refreezing at 340k after its verified handover: the receipt pinned the whole
  tree, so the first edit (its own or another session's) closed code again. A handover verified inside
  the 340k closure now keeps code open until Droid's native compaction, which owes no closure and names
  the files changed since the receipt; 390k keeps the strict receipt.
- Fix guard-bash refusing `cd <dir> && cat > file <<'EOF'`: a `cat` of a small literal heredoc
  names no path, so the `cd` no longer makes it unsizable.
- Droid sessions admit at most 4 image Reads per context epoch: Droid re-encodes each image larger
  than its file and resends it with every call, which the file-size intake check never bounded. The
  context docs note that Droid's meter can read past 100% from images while `lastCallTokenUsage`
  and the 355k compaction agree.
- Closure no longer loops on a commit: the receipt hashes the tree's bytes, not HEAD, so committing
  verified docs keeps it, and closure admits `git add` of doc files and `git commit -m` while only docs
  are staged. A refused call lists what closure admits and the paths changed since the last receipt.
- The checkpoint refuses a handover over 32 KiB or with a line over 1,000 characters, so the next
  context reads it whole under bounded intake (an adopter's had grown to 70 KB).
- A folder in a doc's `sources` covers the files under it for the doc gate (`doc-links --for`); L3
  still follows listed files only.
- `repo-health` counts untracked, unignored files too, so local mode's uncommitted work is measured.
- guard-bash names the word that reaches a secret (a dot glob, say) instead of listing every secret
  name it knows.
- `.aeion/tmp/` is the in-project scratch folder (AGENTS.md); the adopt skill carries over only the
  "Adapt" entry of `work/current.md`; the Droid notes ask for one fresh, bounded task per subagent.

## [4.0.3] - 2026-11-15

- A refused checkpoint lists every `RULE …`/`FAIL …` line of the failing check, whole and one per line
  (past 50 the rest are counted), instead of an 800-character tail that dropped the first `doc-links`
  violations and cut one mid-path.

- At 390k closure keeps the 340k set: docs, `work/current.md` and the fixed checks (`doc-links`,
  `knowledge-check`, `repo-health`, `git status`/`diff`) stay open, because the checkpoint verifies
  them. Before, only the handover could change, so a doc that `doc-links` named could not be fixed
  before compaction. Code stays frozen.

## [4.0.2] - 2026-11-13

- `tools/aeion-settings framework URL` clears the cached readiness probe, so the next session start no
  longer reports a service that was down at the previous start as still unreachable.

## [4.0.1] - 2026-11-12

- `template-update` checks the full destination of every merge/conflict proposal and its `.gitignore`
  before the first project write. A linked release folder or proposal file, or a file occupying a
  required directory, is refused, preserving both the project and any file outside it.

- Framework briefs load after shell reads of annotated code (`sed`, `head`, `cat`, …), so Codex can
  satisfy the doc gate. A multi-file read shares one eight-ID budget and deadline; further reads
  load the remaining briefs, and an unserved requirement still keeps its file closed.

- Framework addresses with a malformed IPv6 host are refused with a diagnostic instead of a
  traceback, whether given to connect or read from the settings or environment.

- `template-update` refuses a linked `.aeion-template` marker before writing any project file,
  including a dangling link, so recording the update never overwrites a file outside the project.

## [4.0.0] - 2026-11-12

- `tools/release/release --new-project` also refuses in a template clone whose origin still names
  `aeion-factory`, so a clone made before the rename is never reset as a new project.

- Framework mode keeps the gateway token on its path: a redirect from the service is reported, never
  followed (urllib would have copied the token to its target), and `AEION_FRAMEWORK_TOKEN` goes only
  over https or to this machine, which is reached directly, never through a proxy from the
  environment. An address with a port that is not a number is refused, and a port that answers
  something other than HTTP, or breaks the body of an error, no longer ends the hook. The `@req` briefs are
  framed as data and stay one line each.

- **Security fix in the skill pool refresh.** The rename had moved the paths of the reviewed security
  patches to a source folder that does not exist, and a refresh would have shipped the eval viewer
  and the instinct import unpatched without a word. The paths name the real folder again, and a patch
  or annotation that matches no source file now stops the refresh. The published pool was never
  affected; its patched lines now say "Æion Template security patch".

- The README states the template's four principles (from the former `efficiency/`) and how the OKF
  docs drive the doc gate; the README, `AGENTS.md`, `command.md` and getting-started name
  `tools/aeion-settings`, framework mode and the doc gate. The technical watch now owns the framework
  version range. Mentions of the architecture baseline the launchers no longer check are removed.

- Framework mode reads the spec from aeion-framework 1.1.9. `tools/framework/axiom-api` (`ready`, `node`,
  `context`, `trace`, `gaps`) prints the service's answers, pages bounded at 16 KiB by default and four
  pages at most, problems as `CODE (status): detail`; it exits 3 when framework mode is off. Reading a
  file annotated with `@req` loads the briefs of its requirements, and the doc gate waits for them as it
  waits for a doc: an unreachable service keeps the file closed in `enforce`, an unknown ID never does.
  New skill `framework` (the agent protocol: context before a change, `@req` kept true, disagreements to
  `axiom-proposals.md`); `plan`, `spec`, `build` and `sign-off` point to it. ADR-002 records the decision.

- **Breaking: the doc gate.** An edit of a file a doc covers (its `Spec:` header, or a doc listing it in
  `sources`) is refused until each covering doc was read in the session, through the read tool or a
  shell reader (`cat`, `head`, `tail`, `sed -n`, …). A compaction or a resume asks for the reading again;
  docs, `knowledge/` and `work/` are never gated. Every harness gets it through the shared adapter. The
  owner chooses `enforce` (default), `warn` or `off` with `tools/aeion-settings doc-gate`
  (`knowledge/components/doc-gate.md`).

- The owner's per-clone settings: `tools/aeion-settings` shows and sets the doc gate's mode
  (`enforce`, the default, `warn`, `off`) and framework mode, which is on only while an aeion-framework
  API address is set (`.aeion/settings.json`, never committed, or `AEION_FRAMEWORK_URL`). Connecting
  probes `/health/ready` and accepts aeion-framework 1.1 up to 2.0 (tested 1.1.9). The guards refuse an
  agent's write of the settings; session start names both, and hints when the code carries `@req` IDs
  but no address is set.

- **Breaking: Æion Factory is now Æion Template (`aeion-template`), with no compatibility for the old
  names.** The repository is `OualidGuennif/aeion-template`; the release marker is `.aeion-template`;
  the test runner is `tools/template-tests`; the harness folders are `.dsh/plugins/template/`,
  `.dsh/template.patch.yml`, `.opencode/plugins/template/`, `.pi/extensions/template/` and
  `.grok/hooks/template.json`; the launchd label is `com.aeion.template.outer`; the evals field is
  `template`. Droid's `.factory/` is unchanged (it belongs to factory.ai). After updating an existing
  project, by hand: rename `.aeion-factory` to `.aeion-template` (without it, template-update falls
  back to the closest tag); run `tools/agents/dsh-install --tag <tag> --trust <project>` again and
  restart the desktop; reinstall a loaded launchd schedule under its new label; start headless Pi with
  `-e .pi/extensions/template/index.js`.

- **Breaking: the embedded AxiomSpec engine is removed.** `tools/axiom/`, `knowledge/axiomspec/`, the
  template's own `knowledge/spec/`, the generated cockpit (`docs/README.md`, `docs/generated/`,
  `docs/views/`, the catalogs) and the `axiom` skill are gone, and nothing runs `axiom check` any more
  (pre-commit, CI, the loops). AxiomSpec lives in aeion-framework; the engine here read format
  `axiomspec/0.1`, which the framework no longer serves. Component docs in the OKF format are the spec
  again (`knowledge/policies/specs-first.md`); the architecture diagrams are hand-written Mermaid.
- `template-update` from 3.0.0 removes the engine and the vendored package a project never edited,
  keeps the project's `knowledge/spec/` and `docs/` cockpit byte for byte, and names the
  aeion-framework migration when the project has a spec.
- **Breaking: `demo/` and `efficiency/` are removed.** The Holiday Planner stays readable at tag
  v3.0.0. The adopt skill now carries the four promises and the seven adoption phases with their
  checks; `tools/efficiency/bundle` and its CI step are gone, and so is the `architecture-answer` eval
  task, which needed the engine.

- **Breaking: the context rule moves to 340k/390k** (was 250k/300k) in every harness: the handover and
  compaction at 340k, both forced at 390k. Native compaction windows follow (`.claude/settings.json`,
  `.codex/config.toml`, `tools/context/run`); the Python hooks' messages name the thresholds from
  `tools/context/budget.py`'s two constants, and the Pi and dsh plugins state the same values. A model
  window under about 400k keeps native compaction.

## [3.0.0] - 2026-11-10

- **Breaking: Graphify and Archify are removed.** The factory now needs only Python 3 and a coding
  agent: no virtual environment, Node or browser install for analysis or diagrams. `tools/architecture/`,
  its CI workflow, the `graph` skill and the Bash guard's Graphify rules are gone; the `axiom` skill and
  `tools/axiom/axiom query` replace `tools/architecture/ask`.
- **AxiomSpec is built in.** The AxiomSpec package (edition 0.3.0) and its two playbooks are vendored in
  `knowledge/axiomspec/`. Each project has one canonical `knowledge/spec/spec.json` (goals, terms,
  requirements, decisions, constraints, scenarios, tests, bindings); `tools/release/release --new-project`
  and `tools/axiom/axiom init` create it.
- `tools/axiom/axiom` (standard library only): strict validation and gates G01-G07 (BCIR constraints
  evaluated on scenarios), a knowledge graph joining spec, docs and code, bounded queries, context
  packets for a change, the generated cockpit `docs/README.md` with SVG diagrams (system, process,
  sequence, use case, state), an eight-section feature export for a build factory, and test evidence
  receipts through a unittest adapter (G09-G11). Unknown is never reported as pass.
- `tools/axiom/axiom check` runs in the pre-commit hook and CI: the spec parses and links, docs cite
  only real IDs, generated docs are current. Docs name the IDs they cover in frontmatter `spec_ids`.
- The factory specifies itself in `knowledge/spec/spec.json`; its architecture diagrams are in the cockpit.
- New demo: the Holiday Planner, a 20-feature AxiomSpec product built in ten rounds, with `demo/check`
  replaying every AxiomSpec step on a fresh copy in seconds. The Idea Board runs stay readable at v2.1.1.
- Hardened after an independent review (15 findings, each with a regression test in
  `tools/axiom/tests/test_hardening.py`): `init` never replaces docs the generator did not write;
  `template-update` carries the vendored AxiomSpec package with the toolkit and a missing schema is a G01
  error; effective windows are applied to `--evaluated-at` (out of window is not pass); gates that did not
  run are unknown; only `knowledge/` and `docs/` cite the spec; malformed environments, observation files,
  sequence steps, huge integers and null binding symbols give diagnostics, never tracebacks; the unittest
  adapter runs isolated so a project's modules are never shadowed; receipts count for their own test only;
  `--spec` reaches every gate; an export profile cannot rename or relocate the exported file.
- A second independent review found six more, each with a regression test (classes `Second*` in
  `test_hardening.py`): `evaluate` keeps an environment G03 rejected unknown instead of crashing;
  `views` and `check` never overwrite, delete or flag a diagram the generator did not write (generated
  SVGs carry `data-generator="tools/axiom"`), and `views` before the first `docs` no longer blocks it;
  bound tests run with `python -P`, so `PYTHONPATH` applies again; `init` reports a missing schema
  (exit 4) and a failed first generation (exit 1); a witness binds only an applicable hard invariant.
  `--spec` also works after the command, as AxiomSpec's interface writes it (`axiom validate --spec`).
  A third review pass: `docs` never deletes a project's dot-files under `docs/generated/` (it refuses,
  like any file it did not write; desktop files such as `Thumbs.db` and an editor's swap or backup of a
  generated file are ignored), written files are no longer left `0600`, and the context gate works
  in a repository before its first commit (it failed closed, so `factory-tests` failed after `git init`).
- **Updating from 2.x works end to end** (`tools/agents/template-update`, tested from the v2.1.1 tag):
  a factory knowledge doc the project never edited now follows the release (updated, removed or added),
  while an edited one is listed for review and kept byte for byte; `knowledge/spec/` and the cockpit
  are never written. Folders new in the factory (`tools/axiom/`, `knowledge/axiomspec/`) come in whole,
  a removed factory skill link is removed, a renamed file moves (the old path was never removed before)
  and a folder a removal empties goes too. A `migrate` line names `tools/axiom/axiom init` for a project
  without a spec.
- `template-update` never writes a project's spec, cockpit, views or catalogs; repo-health no longer
  counts a folder releases leave out (`export-ignore`); `factory-tests` reports the JavaScript adapter
  suites as not run when Node is absent.

## [2.1.1] - 2026-11-06

- Fixed: Grok's hook transcript is `updates.jsonl` (older sessions still use `chat_history.jsonl`). The 250k/300k size is `signals.json` `contextTokensUsed`, which falls after compaction. `usage.json` is the billed ledger and only grows, so it does not drive the gate. The shared path guard accepts Grok's `target_file` and `target_directory`.

- Grok runs the shared guards through `.grok/hooks/factory.json`. The Claude budget hook no longer
  latches STOPPED when Grok loads `.claude/settings.json`: a `hookEventName` envelope or an
  `updates.jsonl` or `chat_history.jsonl` transcript is left to the Grok adapter, which reads
  `contextTokensUsed` in `signals.json` for the 250k/300k rule. Compaction cannot be refused, so a compaction before the
  verified handover owes that closure.

## [2.1.0] - 2026-11-06

- The engineering policy and the `build` skill add four principles adapted from ub-mode: the data's
  shape before the logic, a pinned behaviour before a restructuring, a design fitted to the change
  (first principles for new code, the smallest fitting change in a running system), and state that
  survives retries and concurrent writers.
- `template-update` run from a project's own copy says to run it from the factory clone even when
  `--root` names no folder, instead of `no such project`.

## [2.0.3] - 2026-11-04

- Security: the pooled skill-creator eval viewer page escapes quotes and every benchmark value it
  writes, so grader evidence quoting an eval output can no longer add an event handler to the page
  (Claude Security sweep of 2026-11-04, F1).

## [2.0.2] - 2026-11-04

- Fixed: `template-update` also brings forward the factory files a project still holds as an older
  release left them (updates before 2.0.1 moved only the connectors), instead of reporting false
  conflicts or never updating them.
- `template-update` says to run it from the factory clone when started from a project's own copy, and
  its proposal folder ignores itself, so proposals never show up as files to commit.
- Security (Claude Security scans of 2026-11-03): secret file names match in any case and also cover
  `.git-credentials`, `.credentials.json`, `*.env`, `.dev.vars`, `*.ppk`, `*.jks`, `id_*_sk` and
  `terraform.tfstate`; a Grep over a folder outside git checks every file it would read; Claude Code
  settings deny reads of SSH, AWS, GitHub CLI, git and Claude credentials.
- Security: read-only loops refuse `gh` output templates (`--jq`, `--template`) and `--repo`; git
  settings that run a program (`core.fsmonitor`, pagers, editors) are refused through `git config`,
  `-c`, `--config-env` and `GIT_CONFIG_*`.
- Security: loop file tools stay inside the project (`AEION_LOOP`); writing loops get named git
  subcommands, not `git *`; the retro has no `gh api` and writes only hookify rules and skills; the
  inner loop takes only an issue a maintainer wrote; the workflows no longer keep the checkout token.
- Security: an `apply_patch` header padded with spaces or in another case is guarded as the harness
  reads it, and an unknown header is refused; a grep file filter is checked for every harness.
- Fixed: Antigravity 2.0 shell calls carrying `toolSummary` were all refused; its `read_file`,
  `write_file` and `edit_file` tools are now guarded.
- Security: the OpenCode and Pi plugins run only their own checkout's hooks, never a
  `tools/agents/hook.py` found above the session folder. The dsh plugin runs a project's hooks only
  for a project its profile trusts, and refuses tools elsewhere: after installing 2.0.2, run
  `tools/agents/dsh-install --trust <project>` once per project.
- Fixed: `adapter-check` read a `.json` path in a config as a `.js` script, and its repair line could
  name that path instead of the reference.
- Security: two pooled skill scripts are patched (`tools/skills/patches.json`): the skill-creator
  eval viewer answers only its own localhost page and escapes the outputs it embeds, and the
  continuous-learning-v2 instinct import refuses redirects.

## [2.0.1] - 2026-11-03

- `template-update` updates every factory file a release changed, not only the connectors: files you
  left untouched take the release, files you edited are merged, and a conflict keeps your file with a
  proposal under `.aeion/template-update/`. Your instructions, settings, knowledge and changelog stay yours.
- Fixed: a project updated to 2.0.0 kept the old team-default `pre-push` hook.
- `template-update` finds the release your project came from (`.aeion-factory`, else the closest tag),
  so `--from-ref` is optional; it shows the release notes, flags a major version and names migration
  steps such as `git config aeion.mode team`; it refuses to write over uncommitted changes.
- `tools/release/release --new-project` records the factory release in `.aeion-factory`.

## [2.0.0] - 2026-11-03

- Changed: the git lifecycle is off by default. A clone starts in local mode (safety hooks on, no
  develop, review or release gate); `git config aeion.mode team` turns the team flow on.
  **Projects that use the team flow: run `git config aeion.mode team` once in each clone.**
- README reorganized: new project, existing project, optional tools, skills, then every hook.
- In the team flow, session start says when you are on `main` instead of `develop`.

## [1.9.4] - 2026-11-03

- Security: a recursive search that would read a secret file is refused (`grep -r`, `rg -u`, `ack`,
  `ag`, and `rg` outside a git repository); a secret's name is allowed as a search pattern
  (`grep -rn env.local docs`).
- Security: the path guard judges a symlink by its target, so a link to `.env` or `.git/config` is refused.
- `tools/agents/run` and `tools/context/run` name a missing agent binary in one line, not a traceback.
- `tools/agents/pi-rpc` reports a Pi that exits before reading the prompt in one line.
- Session start says when git hooks are off, and how many tasks or changes it left unlisted.
- CI also runs on pushes to `develop`; the Semgrep container is pinned by digest.
- `tools/release/release --new-project` removes the factory's `demo/` from a new project.

## [1.9.3] - 2026-11-02

- Added `tools/agents/run pi rpc`: headless Pi that compacts at 250k and continues in the same process.
- Project updates ship the Pi RPC runner along with the launcher that calls it.

## [1.9.2] - 2026-11-02

- Fixed: headless Pi (`pi -p`) no longer crashes at 250k; it stops cleanly with a verified handover.
- Documented the live 250k runs: dsh and OpenCode compact with a verified handover.

## [1.9.1] - 2026-11-02

- Fixed: a handover verified before a later edit no longer blocks compaction on dsh, Pi and OpenCode.
- dsh: when compaction does not run, the messages say to stop and resume from the handover.
- `template-update` takes the source release as `--from-ref` and never touches your `VERSION`.
- `template-update` and `adapter-check` refuse symlinked connector files and restore launcher permissions.

## [1.9.0] - 2026-11-01

- Fixed the 250k gate staying shut after a second compaction or after a verified handover.
- dsh compacts reliably: handover, compact, keep going.

## [1.8.9] - 2026-11-01

- Fixed: the 250k gate releases once the context falls back under 250k (dsh).

## [1.8.8] - 2026-11-01

- Fixed: a verified handover releases the 250k/300k gate (dsh web).

## [1.8.7] - 2026-11-01

- dsh web compacts through its `/compact` command.

## [1.8.6] - 2026-11-01

- dsh web compacts at the gate instead of waiting for its own pressure compaction.

## [1.8.5] - 2026-11-01

- Fixed: dsh sessions no longer become unopenable after a guard message.
- `adapter-check` flags a connector message sent without a role.

## [1.8.4] - 2026-11-01

- The 250k gate is advisory where the harness cannot compact (dsh web), so it no longer stalls.
- Pi compacts at its model window even before the handover is verified, and owes it after.
- Added `tools/agents/dsh-install`: installs the dsh desktop plugin pinned to a release tag.
- `adapter-check --ref <tag|branch>` checks connectors against any git reference.
- Added `tools/agents/template-update` and its skill: move an adopted project to a new release.
- Headless Pi needs `-e .pi/extensions/factory/index.js`; without it no guard loads.

## [1.8.3] - 2026-11-01

- Added `tools/agents/adapter-check`: catches connector copies that drifted from the factory.
- Added prompt-injection warnings on fetched and tool results (`prompt-defense.py`); they never block.
- dsh, Pi, OpenCode and Codex show that warning.
- The security and engineering policies state the prompt-defense baseline and the three passes.

## [1.8.2] - 2026-10-31

- Fixed: dsh and Pi end the turn on a terminal stop instead of looping.
- Fixed: at 300k a failing check no longer blocks the compaction; the handover stays owed.

## [1.8.1] - 2026-10-31

- Pi: the 250k messages name the checkpoint command, and closure retries stop after three.
- The checkpoint shows why a check failed and suggests a base that exists.

## [1.8.0] - 2026-10-31

- Added `tools/knowledge/stale` and `tools/knowledge/orphans`.
- Added the golden task set: twelve evaluation tasks with a local record and report.
- Added `tools/skills/lint` to check every native skill.
- `AGENTS.md` is now a short procedure: self-check, stop-and-ask, rules.
- Stricter input checks in the knowledge and evaluation tools.

## [1.7.0] - 2026-10-31

- Stronger native skills, plus `skill-route` to pick guidance from an optional pool.
- Added an offline pool of 525 skills and 99 agent profiles, with licenses and integrity checks.

## [1.6.2] - 2026-10-29

- Token feedback also flags JSON progress notes; keep reasoning private and use tools directly.

## [1.6.1] - 2026-10-29

- Simpler README; setup details moved to the getting-started guide.

## [1.6.0] - 2026-10-29

- Droid: compaction before a verified handover runs, and the handover is owed after it.
- dsh: the guards run in its `web` profile; one background server guards every factory project.
- Added `tools/architecture/gallery`: one offline page with every Archify diagram.
- Fixes from the first demo run: fewer false refusals in the bash guard, clearer gate messages,
  and `doc-links` checks that each spec lists the files it covers.
- demo: a dsh run; run 1 archived with a comparison table.

## [1.5.0] - 2026-10-29

- Added DeepSeek Harness (dsh) support: `tools/agents/run dsh`.
- Added `tools/release/release --new-project` to start a project from a copy of the factory.
- One context rule for every harness: 250k handover then compaction, 300k forces both.
- Fixed closure stalls around compaction in OpenCode, Codex and Pi.
- Devin and Droid hooks still guard a payload with no event name or session id.

## [1.4.0] - 2026-10-28

- Added `tools/architecture/ask` and the skill `graph`: exact code answers with no LLM.
- Added `ask callers` through the project's language server.
- Added Pi support (1.4.0+) and `tools/factory-tests`, which runs every suite as CI does.
- Added `demo/`, a playground for building a real app with each harness.
- The bash guard refuses Graphify's LLM and installer commands.
- Graphify and Archify pinned to release tags; release archives leave out `demo/`.
- Fixed false refusals and unclear messages in the bash guard, and the checkpoint from any folder.
- Fixed OpenCode in a subfolder, nested projects in `doc-links`, and `repo-health` without git.

## [1.3.0] - 2026-10-28

- Added the `develop` branch flow: a recorded review before each push, releases by PR to `main`.
- Added versioning: `VERSION`, this changelog and `tools/release/release`.
- Added token feedback (advisory) and support for plain folders without git.
- Local mode pushes `main` without the team gate.
- Workflow agents (such as a Claude Security scan) are no longer refused every tool call.
