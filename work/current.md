# Current work

Task state only. One entry per open task, newest first. At most 150 lines, 10 per entry.
Finished tasks are deleted: the commit message and knowledge/ keep what matters.
Status: ACTIVE, WAITING-OWNER, MEASURING, BLOCKED, BACKLOG. An entry is `## <title> — <STATUS>`, then the
lines `- Owner decision:`, `- State:`, `- Next:` (with who), `- Blocker:`, `- Evidence:`.
`- Owner decision:` holds the latest decision only, dated, with its commit or PR; the history stays there.
A change to this file alone reaches `develop` without a review run (pre-push); session start lists the
moving entries and counts the waiting ones by the age of their heading line.

## Live aeion-framework 1.1.9 qualification of framework mode — WAITING-OWNER
- Owner decision: 2026-11-12, framework mode is a thin client of aeion-framework 1.1.9; installs only on the owner's yes.
- State: released in 4.0.0, qualified against a local stand-in only (tools/framework/tests/).
- Next: on the owner's yes, serve a release with aeion-framework 1.1.9 (Docker, or Python 3.14), then `tools/aeion-settings framework <url>`, `axiom-api node` and `context`, read an @req file (briefs), stop the service (edit refused) (who: owner, then agent).
- Blocker: needs Docker or Python 3.14 and the owner's yes.
- Evidence: knowledge/components/framework-mode.md (acceptance checks)

## Connector drift check across all harnesses — ACTIVE
- Owner decision: 2026-11-01, a stale or hand-edited connector must fail a check, not a session; a branch (`main`/`develop`) verifies too, and an adopted project gets an update path that keeps its own content.
- State: shipped through 1.9.1: `tools/agents/adapter-check` (any `--ref`), `tools/agents/dsh-install` and the dsh compaction fixes. 2026-11-03 (owner: smarter updates): `tools/agents/template-update` finds the baseline (`.aeion-template` or tag inference), updates every changed template file three-way, prints notes, MAJOR and migrations; live v1.9.4 → v2.0.0 update passed adapter-check and the project's tests.
- Next: v2.1.0 released 2026-11-06 (ub-mode build principles, template-update hint; 2.0.2/2.0.3 the security fixes). From the template clone, `tools/agents/template-update --ref v2.1.0 --root <project>` in every adopted project after committing its work (who: agent, owner approves merges; aeion-observability is on v2.0.3 as of 2026-11-05: 28/28 connectors match, its own session resolved the 7 merges, not committed there yet) and `tools/agents/dsh-install --tag v2.1.0 --trust <each project>` with a desktop restart (who: owner): from 2.0.2 the plugin refuses a project the profile does not trust.
- Blocker: none.
- Evidence: knowledge/operations/agent-compatibility.md; tools/agents/tests/test_adapter_check.py; tools/agents/tests/test_template_update.py; tools/agents/tests/test_dsh_install.py

## Golden task set — MEASURING
- Owner decision: 2026-10-31, start the local evaluation harness, then approve the twelve candidate tasks proposed with it.
- State: eleven tasks in `tools/evals/tasks/`, five implementation and six process, all at "not run yet"; the one Pi baseline (architecture-answer, 2026-10-31) stays in results.jsonl, its task left with the embedded engine in 4.0.0.
- Next: one baseline per harness on the same fixed commit, then compare (who: owner; an agent prepares each run).
- Blocker: one harness measured, so no across-harness comparison is possible yet.
- Evidence: knowledge/operations/evals.md; tools/evals/results.jsonl

## Live Pi TUI compaction — WAITING-OWNER
- Owner decision: 2026-10-28, support Pi 1.4.0; 2026-12-25, Devin, Droid, Antigravity and Grok work in the owner's own use, so their live runs are no longer pending.
- State: Pi guards ran live headless (2026-11-01); `tools/agents/run pi rpc` compacted and resumed live at 288,668 tokens (2026-11-02). Print mode keeps the clean stop.
- Next: a live settlement-compaction test in the Pi TUI (who: owner).
- Blocker: none.
- Evidence: knowledge/operations/agent-compatibility.md; .pi/README.md; tools/agents/pi-rpc

## Native strict context admission — BLOCKED
- Owner decision: 2026-10-26, attempt native 300k qualification using paid OpenCode Go DeepSeek V4.1 Flash.
- State: primary HTTP denial, 278k-input accounting and over-budget tool continuation exercised in isolation; strict launch still refuses.
- Next: qualify a portable counter, auxiliary calls and the full durable handover/compaction cycle before enabling strict admission.
- Blocker: the experimental counter/profile is not shipped; provider framing and complete native lifecycle coverage remain unqualified.
- Evidence: knowledge/references/opencode-context-qualification.md; knowledge/operations/context-safety.md

## Adapt Æion Template to this project — ACTIVE
- Owner decision: <date>, started from Æion Template (knowledge/decisions/ADR-001).
- State: the structure is in place; AGENTS.md still describes Æion Template, not the project.
- Next: write the project's paragraph and build commands in AGENTS.md; walk the adopt skill's phases 1 to 7 (who: agent, with the owner's yes per phase).
- Blocker: none.
- Evidence: .claude/skills/adopt/SKILL.md
