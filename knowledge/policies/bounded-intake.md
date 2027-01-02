---
type: Policy
title: "Bounded tool intake"
description: "Refuse obvious large dumps before execution; use targeted reads and summary commands."
status: stable
generated:
  by: claude-code/opus-5.6
  at: 2027-01-02
sources:
  - resource: ../../.claude/hooks/guard-path.py
  - resource: ../../.claude/hooks/guard-bash.py
  - resource: ../../.claude/hooks/session-start.py
  - resource: ../../tools/agents/hook.py
  - resource: ../../.claude/hooks/token-feedback.py
  - resource: https://developers.openai.com/api/docs/guides/reasoning-best-practices
    title: "Simple, direct instructions for reasoning models"
  - resource: https://learn.chatgpt.com/docs/agent-configuration/agents-md
    title: "Project instruction discovery and session loading"
  - resource: https://code.claude.com/docs/en/output-styles
    title: "Response style is instruction, not enforcement"
---

# Bounded tool intake

## Intent

Keep useful evidence in context. Prefer `head`, `tail`, `rg -n`, `wc` and `sed -n` with explicit
ranges. For counting/filtering/analysis, print the answer from a small command or script.
Extract errors and summaries from logs, builds and tests; avoid full dumps by default.

## Inputs and defaults

Shared PreToolUse guards inspect native Read/Grep arguments and recognizable Bash dumps.
Constants in the two guards set **64 KiB / 400 lines** for ordinary full-file intake.
Read windows use a positive `limit` and an `offset` of 0 or more (0 and 1 both mean the first
line), at most 400 lines and 64 KiB, with at most 1 MiB of local scanning. Use a bounded shell selection when a distant window exceeds that scan budget.
Large-file Grep uses an explicit positive `head_limit`/native `limit` of at most 400, or an
explicit count/file-name output mode. Directory searches are not pre-counted for intake, but an
explicit unlimited (`head_limit: 0`) content search is refused on any path. A recursive Bash `grep`
(or `rg -u` and `rg -g`), and a Grep tool search with a glob or outside a git work tree, are checked for secret
files by walking at most 10,000 entries; a larger tree is refused, and `git grep`, plain `rg` or a
Grep without a glob inside the git work tree stays available ([security](security.md)). The path guard sizes and
judges a symlink's target, not only its name.

Images in Droid get their own budget. Droid's Read re-encodes an image before it enters the
context: on 2026-11-24, previews of 18 to 57 KB on disk arrived as 52 to 152 KB each, so the file
size check never applied, and every image is resent with each later call. A Droid session therefore
admits at most **4 image Reads** (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`) per context epoch; the
count restarts with the epoch at the compact `SessionStart`. A read that another guard or the
context gate refused is not counted, and one over 64 KiB is refused. In the other harnesses a Read of an image of at
most 5 MiB passes the size check: a picture costs what it shows, not its bytes, and the [UI policy](ui-ux.md) asks for
rendered screens.

## Outputs and refusals

An oversized full read/dump exits 2 with a short alternative. Edit/Write/patch operations retain
their existing secret guards; editing a large file is not a full read. Known large `cat`, `less`
and `more` calls, dynamic/glob dumps and `find -exec cat` are refused without a bounded terminal
pipeline. Use `head -n 80` (or `-80`, `-n80`), `head -c 65536`, `tail -n 80` or a summary such as `wc -l`.
The limiter ends the pipeline of the `cat` it bounds, wherever that pipeline stands in the command; it does not
bound what goes around the pipe (`1>&2`), nor another `cat`. A `cat` in a substitution is sized like any other. Use `cp` for file copies. The refusal names its
cause: the file over the limit, a variable, backtick or glob path, or a `cat` of a relative path after a `cd` or
`pushd` that may lead anywhere (a variable, `~`, `-`, missing or unreadable target, over eight folders, or a relative
target in a line with a loop, a function or `CDPATH`). After a `cd` to a literal folder that exists, a relative path
is sized in each folder the shell may be in, the earlier ones included, and refused when one of these files is too
large. An absolute path is sized whatever
the directory; a `cat` of a small literal heredoc names no path, so `cd <dir> && cat > file <<'EOF'` is allowed
as it is without the `cd`. A `cat`, `less` or `more` that a pipe feeds, with no path and no redirected input,
prints what the command before it prints, and that command is judged by itself (`git diff --stat | cat`);
behind `xargs`, or alone, it is refused. One whose first input is a `<( )` cannot be sized and is refused too, also
before a limiter: give the limiter the command itself.
Tests remain runnable; quiet/fail-fast flags and error summaries are guidance in this version.
The fifth image Read in one Droid epoch is refused with the reason: the budget is spent, each image
is resent with every call, so check pages with a script that prints the numbers and leave the visual
review to the owner; the budget restarts at the next compaction.

Prompt defense (`.claude/hooks/prompt-defense.py`) never refuses either: it reads at most 256 KiB in
total of a tool result the harness forwards, flags the shapes listed in [the security policy](security.md#prompt-defense-baseline)
in one line, and stays silent when no result arrives. The dsh, Pi and OpenCode
plugins forward a result under 256 KiB; Claude Code and Codex pass it through, and the scan still
stops at 256 KiB.

Token feedback (`.claude/hooks/token-feedback.py`) never refuses. Keep reasoning private and use
tools directly; do not emit optional progress narration or intermediate JSON notes. After a tool
call the hook adds one line of context, at most once per turn, when the turn holds visible prose
or JSON notes before or between tool calls. It tolerates a status line of at most 100 characters:
the turn's first one, then one per five minutes by the transcript's timestamps, because a harness
may ask for one and the Claude app asks again on a long step. It excludes the final answer. It also names a
Write that resent 200+ lines of an existing file where Edit would send only the change. Stop records
each turn's narration in `.aeion/context/narration-<session>.json`. It reads Claude Code and Codex
transcript shapes from a bounded tail, never through a symlink; any other shape or error is silence.
A measured session spent 2% of its transcript on narration and 65% on tool inputs and results, so
the rewrite note and the read limits above carry most of the saving.

Use clear output instructions rather than prescribing a private reasoning format. Project
instructions and advisory feedback cannot guarantee silence across harnesses or override higher
priority instructions. Start a new Codex session to load edited `AGENTS.md` instructions. This
policy changes no model, reasoning-effort or provider setting and claims no measured reasoning-token saving.

## Invariants

Secrets remain refused even with a limiter. Native adapters preserve tool kind and range/count
arguments, so bounded reads work and large-file edits remain available. Droid fires PreToolUse for
the calls inside its `Script` tool, so the intake guards refuse oversized reads there too (live 2026-11-23). A Droid
epoch never holds more than 4 image Reads, whatever the session's age. Guard regressions cover
thresholds, long lines, explicit ranges, real native fields and misleading limiter placement.

## Determinism

Local regular-file metadata and bounded reads establish the decision; no model or new package
is involved. Owner tuning changes the checked-in constants and tests, not an ambient override.
Durable facts belong in Knowledge; session noise stays out of AGENTS.md and handovers.
The session start shows these intake limits first, then a Python older than the minimum, the flow mode, the
doc gate's mode and framework mode, and after a compaction the [key docs](../components/doc-gate.md) to read again; the owner's settings never change an intake limit. Antigravity's start message is the
exception: a system message carries only the adapter's own text, so it shows none of these, and the
guards still enforce the limits ([agent compatibility](../operations/agent-compatibility.md)).

## Acceptance

Run `python3 .claude/hooks/test_hooks.py` and `python3 tools/agents/tests/test_hooks.py`
(`test_droid_reads_at_most_four_images_per_context_epoch` for the image budget), then the
existing Knowledge, context and native-plugin checks. Check real workflow friction
before extending the recognized command patterns.

## Out of scope

**Intake bounds are not output virtualization.** No output is rewritten, no MCP/SQLite/router or
dependency is added. Native tools, line lengths, changing files, shell semantics and arbitrary
commands can still produce large results. This is a conservative accidental-dump safeguard, not
an absolute byte/token ceiling or a complete shell parser. Whole-file work that needs larger
inputs should use task-specific analysis/viewers; no silent guard bypass is introduced.
