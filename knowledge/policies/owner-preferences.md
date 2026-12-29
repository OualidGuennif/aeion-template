---
type: Policy
title: "The owner's preferences"
description: "Durable preferences the owner stated in chat or on pull requests, one line each with its source; the skill pr-taste adds to it. On a conflict with another policy, these win."
status: stable
generated:
  by: aeion-template/1.6.2
  at: 2026-10-29
sources:
  - id: skill
    resource: ../../.claude/skills/pr-taste/SKILL.md
    title: "How entries are captured"
---

# The owner's preferences

What the owner asked for that a reviewer should not have to ask again. One line each, newest last
under its heading: `- <preference> (<source>, YYYY-MM-DD)`.

## Workflow

- Never install anything outside the repository's existing tools without the user's explicit yes;
  ask whether the machine is a work computer first (chat, 2026-10-27)
- The template runs on Python 3 and a coding agent only: no virtual environment, browser or Node
  install for analysis or diagrams; Graphify and Archify are gone (chat, 2026-11-09)
- AxiomSpec is optional and lives in aeion-framework: the template embeds no spec engine; framework
  mode is off by default and turns on when the owner gives the API address (chat, 2026-11-12)
- Colleagues may play locally without a Git/CI cycle: local mode commits on `main` (chat, 2026-10-27)
- The git lifecycle is off by default: local mode unless the owner sets `aeion.mode team`; the README
  opens with new project, existing project, optional tools, skills and hooks (chat, 2026-11-03)
- Devin is a supported agent alongside Claude Code, Codex and OpenCode (chat, 2026-10-27)
- The product is always "Æion Template" (renamed from Æion Factory on 2026-11-12, chat), never a bare
  "Factory": Factory (factory.ai) is another company's harness. Its Droid CLI owns `.factory/`; Æion state lives in `.aeion/`, the mode switch
  is `aeion.mode` and internal variables use `AEION_` (chat, 2026-10-27)
- No compatibility for the old name, except refusals: `--new-project` still refuses in a clone whose
  origin names `aeion-factory` (chat, 2026-11-12)
- Google Antigravity is a supported agent as well (chat, 2026-10-27)
- Work on `develop`: a review before every push of it, another on the release PR `develop → main`;
  CI only for `main`. Replaces Æion Template's one-branch-and-PR-per-task flow (chat, 2026-10-28)
- Versioned releases: SemVer `VERSION`, `CHANGELOG.md`, tags `vX.Y.Z`, first release v1.3.0 (chat, 2026-10-28)
- Many people use Æion Template without git: every git step applies only when git is active (chat, 2026-10-28)
- No narration between tool calls: a hook warns, never blocks (chat, 2026-10-28)
- Keep reasoning private and omit optional progress narration, including JSON notes; speak only
  for necessary user decisions and concise final results (chat, 2026-10-29).
- `work/current.md` is never committed; every clone gets its own, created and checked at session start
  (chat, 2026-12-25)
- The key docs (AGENTS.md, engineering, security, UI and UX, these preferences) are hooked at the right moments, above
  all after a compaction and before "done", in every mode; ask once, never force; no mandatory review (chat, 2026-12-25)
- An agent with the template takes less than 1.5 times the time of one without it on a small request, and never breaks a rule
  because the request asks for it. `engineering.md` stays in the context all the same, after a compaction too (chat, 2026-12-29)
- The template is for everyone: no name, account or habit of its owner in what a new project receives (chat, 2026-12-29)
- The repository reads as professional, clear and simple for everyone: each setup, from local alone to team, factory and
  aeion-framework, is documented and works; the README makes people want to try it (chat, 2026-12-26)
- Python 3.14 is the minimum of aeion-template and aeion-framework, a final decision: one version for everyone, the
  hosting servers included (chat, 2026-12-26)
- Every repository's GitHub release notes have one short format, the one in `AGENTS.md`, made from `CHANGELOG.md` lines that
  start with `- New: `, `- Improved: ` or `- Fixed: `, first sentence 140 characters at most, `(#12)` at the end
  ([release notes](release-notes.md)); no "Generated with Claude Code" line (chat, 2026-11-04 and 2026-12-26)

## Engineering

- Keep the minimum active native skills, with no automatic agent launching, imposed model or generic source-derived
  thresholds. No library of copied skills: models no longer need one (chat, 2026-10-31 and 2026-12-26).
- Avoid overengineering: design a new feature or service from first principles, but in an existing
  or production-critical system the smallest fitting change wins, a redesign needs a concrete gain
  and the owner's yes, and the author's design preference comes first; take from ub-mode only what
  is clearly useful (chat, 2026-11-06).

## UI

- (none yet)

## Checkable, no hook yet

- (none yet)
