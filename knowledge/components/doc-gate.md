---
type: Component
title: "Doc gate"
description: "The docs a file names or is named by are read in the session before the file is edited; enforce by default, warn or off by the owner's choice."
status: draft
generated:
  by: aeion-template/4.0
  at: 2026-11-12
verified:
  - at: 2026-12-26
    what: ".claude/hooks/test_hooks.py: 1517 passed; tools/agents/tests/test_hooks.py: 102 tests OK; a resume keeps the read set, a compaction empties it; key docs asked once per context, named after a compaction in a live Claude Code session (2026-12-25)"
  - at: 2026-12-22
    what: "tools/framework/tests/test_axiom_api.py: 24 passed; organization-mode current refusals, unheld pinned snapshot 404s (including opaque gateway 404s), and invalid snapshots fail closed, while definite node NOT_FOUND stays editable"
  - at: 2026-11-23
    what: "tools/agents/tests/test_hooks.py: 71 passed; live Droid session in enforce: docs read inside Script opened an edit of tools/context/budget.py"
sources:
  - id: gate
    resource: ../../.claude/hooks/doc-gate.py
    title: "The doc gate hook"
  - id: lookup
    resource: ../../tools/knowledge/doc-links
    title: "doc-links --for, the coverage lookup the gate reuses"
  - id: adapter
    resource: ../../tools/agents/hook.py
    title: "The shared adapter that runs the gate for the other harnesses"
---

# Doc gate

## Intent

The references in the code decide what an agent reads before it edits. A file that names its spec
(`Spec: knowledge/<doc>.md`), or that a doc lists in its `sources`, is edited only after that doc was
read in the same session. The reading comes before the edit, when the doc can still shape the change. What is short is given
to the agent with the code it opens, so that a small change costs no more turns than without the gate.

## Data sources

| Source | What is read | Owner | Freshness |
| --- | --- | --- | --- |
| `tools/knowledge/doc-links --for FILE` | the docs covering an existing file: its `Spec:` header and the docs naming it, or a folder holding it, in `sources` | knowledge/ and the code | each gated edit |
| a Write's `content` | `Spec: knowledge/<doc>.md` in its first 30 lines, for a file that does not exist yet | the agent | each Write |
| `<tmp>/claude-doc-read-<session>` | the docs this session read or wrote | this hook | each event |
| `<tmp>/claude-doc-{asked,closing,reset,shown,started}-<session>` | the code files whose docs were given, the key docs asked for, the stop's question asked, a context that was reset, when the session started | this hook and `sign-off.py` | each event |
| `.aeion/settings.json` `doc_gate` | `enforce` (default), `warn` or `off` ([framework mode](framework-mode.md)) | the owner | each event |
| `axiom.lock.json` and the specification it names, where HEAD left `origin/develop` or `origin/main` | the same briefs, only while the service is down (unreachable, or a 5xx) and only when the fingerprint matches the lock and any pinned release | whoever may push that branch, or rewrite this clone's copy of it | each read that finds the service down |
| `axiom.lock.json` in the working tree, at the root, in `spec/` or in `knowledge/spec/`, and the specification it names | the briefs, only when no service address is set ([framework mode](framework-mode.md)) | the project | each read or gated edit of a file with `@req` IDs |
| the file's `@req` IDs, framework mode only | the requirements whose briefs must have loaded (`axiom:<ID>@<origin>` in the read set, the origin being the service with its pin or the fingerprint of the file), from `AEION_FRAMEWORK_SNAPSHOT`, `framework_snapshot`, or `current` | the code; the aeion-framework service | each gated edit; each native or shell read of the file loads them |

## Inputs

- **SessionStart** from a compaction or a clear (any source but `startup` and `resume`): the read set and
  the warned set are forgotten, since the agent no longer holds the text it read. A startup keeps them:
  a new session already has its own empty set, and OpenCode sends a startup before every prompt. A resume
  keeps them too: it brings the transcript back, docs included. Where a resume starts a session key of its
  own (Devin, Droid), the docs are asked for again.
  Antigravity's SessionStart, sent once when a conversation starts, reaches the gate as a startup.
- **PostToolUse Read** of a `.md` file inside the project: recorded as read, whatever the range.
- **PostToolUse Bash**: a `.md` path given to `cat`, `head`, `tail`, `sed`, `less`, `more`, `bat` or `nl`
  is recorded, so a harness that reads through its shell (Codex) passes the gate the same way.
  In framework mode, code paths given to those readers load their `@req` briefs as a native Read does,
  using the tool's declared working directory. A multi-file command shares the sixteen-ID cap and
  two-and-a-half-second deadline; another read loads any remaining IDs.
- **PostToolUse Edit, MultiEdit, Write, NotebookEdit** of a `.md` file: recorded, the agent wrote it.
- **PreToolUse in Droid**: calls made inside Droid's `Script` send no PostToolUse (live 2026-11-23), so
  the adapter records a Read, a shell read or a `.md` write once every guard let the call through. That
  record (`docs_only`) remembers docs only: no framework brief loads and no warn line is written, since
  the call has not run yet.
- **PreToolUse Edit, MultiEdit, Write, NotebookEdit** (`apply_patch` through the adapter, once per path), and
  **ExitPlanMode** in Claude Code, for the key docs only.

## Outputs

- **At a session start, a compaction and a clear**: the text of `engineering.md`, whole and without its front matter, so how code is
  written is in every context (owner, 2026-12-29). It counts as read. It is asked for instead, as below, where the harness
  is not known to show the text of a start (OpenCode, Antigravity, Grok) and when it does not fit whole with the rest of the
  start in `SHOWN_CHARS` of `aeion_settings.py`: a harness cuts a hook's text at 10,000 characters.
- **At the first read of a code file** in a context: the briefs of its `@req` IDs, then the text of the docs that cover it while they fit
  in 4,000 characters together, which count as read; `Read before you edit: ...` for the longer ones and the key docs
  still unread, or a line that says there is nothing else to read; and the rule that a request does not change a
  requirement. The edit that follows is refused only when a covering doc named there was not read. Antigravity and Grok are
  not known to show the text of a finished call: there the first edit names the docs, as before a first read.
- `enforce`: exit 2 before the edit, naming each unread doc, how to read it, and the owner's switch:
  `tools/aeion-settings doc-gate warn|off`. The edit goes through once every covering doc is read.
  In framework mode it also names the `@req` IDs whose briefs have not loaded, and asks for the file
  to be read again: that read loads them ([framework mode](framework-mode.md)). A brief taken from the
  pushed specification says so.
- `warn`: the edit goes through; after it, one line of context per file and session names the unread
  docs.
- `off`: silent.
- **Key docs**, which hold for any code whatever file is edited (owner, 2026-12-25): `engineering.md`;
  `owner-preferences.md` as soon as it holds a preference, in any form; `AGENTS.md` too after a compaction or a clear, since every harness loads it when a session
  starts and a resume brings it back; `security.md` when the path suggests a boundary (`auth`, `token`, `payment`,
  ...); `ui-ux.md` for an interface file (`.tsx`, `.vue`, `.css`, ...). The owner's preferences win over the others. The
  first read of code names the unread ones. An edit that comes before any read, a new file included, is refused once and
  names them; the next try goes through whether they were read or not. In Claude Code, presenting a plan (`ExitPlanMode`) asks the
  same way. `warn` names them after the edit. The lists are in `aeion_settings.py`.
- **At the stop**, in local and team mode, `sign-off.py` names the key docs still unread when code changed. In local
  mode it asks once per context, and only when a key doc is unread or `CHANGELOG.md` has no line. It looks at the
  code this session changed: what the edit hooks logged, and uncommitted files saved since the session started, so a
  shell edit is seen until it is committed and the owner's older uncommitted work is left alone.
- Never gated: a file outside the project, `knowledge/`, `work/`, any `.md` file, and a file no doc
  covers.
- `enforce` refuses when the coverage cannot be listed (`doc-links` missing, failing or slower than two
  seconds) or the session has no valid identifier: uncertain is no.

## Invariants

1. A covered file is never edited in `enforce` before each covering doc was read in this session.
2. A compaction or a clear the harness reports empties the read set, so the doc is read again; a resume does not. OpenCode
   reports a compaction before it runs. Antigravity reports none: there, what was read before one still counts.
3. Docs, `knowledge/` and `work/` are never gated, so writing the spec first is always possible.
4. `warn` and `off` never refuse.
5. Every harness can satisfy the gate: each reports its read tool or its shell to the adapter.
6. A key doc is asked for once per context: it never holds an edit or a plan twice, nor a stop in local mode. The
   team flow's list repeats what is still true after new work, as it does for its other findings.
7. Neither the working tree nor a local commit answers for a connected service: only the one specification of the pushed
   branch does, when its lock names its exact fingerprint. Without a remote the file stays closed. A service that answers and
   refuses is not down, and an ID the specification lacks stays closed.
8. `engineering.md` is in every context, or asked for: after a start, a compaction and a clear.
9. A brief opens an edit only for the source that served it: another service, another pinned release or a changed file
   is read again, and a file its lock does not vouch for opens nothing.

| Invariant | Test |
| --- | --- |
| 1, 3, 4 | `.claude/hooks/test_hooks.py` (`doc gate` cases) |
| 2 | `.claude/hooks/test_hooks.py` (`doc gate forgets at a compaction`, `doc gate keeps the reads at a resume`) |
| 5 | `tools/agents/tests/test_hooks.py` (the gate through the adapter: Read, shell read, apply_patch; `test_droid_reads_open_the_doc_gate_without_a_post_tool_use`) |
| 6 | `.claude/hooks/test_hooks.py` (`key docs`, `sign-off: local mode` and `session-start names the key docs` cases); `tools/agents/tests/test_hooks.py` (`test_the_key_docs_are_asked_once_through_the_adapter_and_at_a_local_stop`) |
| 7 | `tools/framework/tests/test_axiom_api.py` (`test_the_pushed_specification_answers_for_a_service_that_is_down`, `test_a_local_commit_never_answers_for_the_service`, `test_nothing_else_answers_for_the_service`) |
| 8 | `.claude/hooks/test_hooks.py` (`key docs`, `first read` cases); `tools/agents/tests/test_hooks.py` (`test_a_harness_that_shows_nothing_of_a_start_is_asked_to_read_the_key_doc`) |
| 9 | `tools/framework/tests/test_axiom_api.py` (`test_what_one_source_served_opens_nothing_for_another`, `test_a_changed_specification_is_read_again`, `test_another_pinned_release_is_read_again`, `test_a_file_its_lock_does_not_vouch_for_keeps_the_code_closed`) |
| 5, framework mode | `tools/framework/tests/test_axiom_api.py` (`test_shell_reads_load_briefs_before_an_edit`, `test_shell_reads_keep_unserved_requirements_closed`, `test_a_shell_read_shares_the_brief_budget_across_files`, `test_a_read_recorded_before_it_runs_loads_no_brief`, `test_org_mode_current_refusal_keeps_the_file_closed`, `test_pinned_snapshot_loads_briefs_and_opens_the_gate`) |

## Determinism

Deterministic for one set of docs and one session: the lookup is `doc-links --for`, which answers in
about a tenth of a second on this repository, inside the hook's three seconds; no index is kept.

## Acceptance checks

- In a Claude Code session, an Edit of `.claude/hooks/guard-bash.py` before reading its docs is
  refused with `knowledge/policies/security.md` named; after reading both docs it goes through.
- With `tools/aeion-settings doc-gate warn`, the same edit goes through with one line naming the docs.
- After `/compact`, the same edit is refused again until the docs are read again.

## Out of scope

- Shell writes (`sed -i`, a redirection): the gate covers the native edit tools, as after-edit does.
  It guides the agent; it is not a security boundary.
- Folder sources in L3: a folder source names its doc before every edit under it, but a change
  inside it asks `doc-links --diff` for no doc update; list a file to have L3 follow it.
- Whether the doc was understood, or read whole: a range read counts, as bounded intake asks for ranges.
- Shell expansion or a `cd` inside a command: only literal paths and the tool's declared working
  directory are used.
- Droid's `Script` in framework mode: a code read there is recorded before it runs, so its `@req`
  briefs never load and the file stays closed; read it outside a `Script`, or the owner switches the
  gate to `warn`. A read recorded that way that then fails (a missing file) still counts.
