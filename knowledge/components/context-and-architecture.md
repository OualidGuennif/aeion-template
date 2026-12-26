---
type: Reference
title: "Æion Template integration choices"
description: "The narrow upstream practices retained for context safety and skills."
status: stable
generated:
  by: aeion-template/3.0
  at: 2026-11-10
sources:
  - id: context
    resource: ../operations/context-safety.md
    title: "Actual context contract"
  - id: architecture
    resource: template-architecture.md
    title: "Complete architecture specification"
---

# Integration choices

The approved plan preserves Doc / OKF / Knowledge, frontmatter/tags, Æion Template skill entry points,
existing hooks and the reviewed task flow. Current behavior belongs to the linked runbooks and
architecture specification; this file records the integration choices rather than a second policy.

## Context-mode

[Inspected source](https://github.com/mksglu/context-mode/tree/8b74cbba68a79e45170dd5866dee949fd6ddd8e1).
Retain bounded output, processing large results in code, file artifacts and handover restoration.
No upstream code/MCP/memory store is installed. Its best-effort snapshot is not a deterministic
450k/500k token guard. Æion Template uses native compaction at 450k, explicit closure and a verified
checkpoint; the 500k forced compaction is not qualified pre-request admission. Strict execution
refuses instead of claiming an unsupported guarantee.

## Superpowers

[Inspected source](https://github.com/obra/superpowers/tree/2ce8aa15d05bd57213e6f746f953aafb7ded7a8b).
Add focused debugging; strengthen the existing plan, test, sign-off and review procedures.
Reproduction, one falsifiable hypothesis, meaningful regression evidence and fresh verification
add value. Existing build/spec/review/ship behavior already covers much of the rest. Do not add
the global bootstrap, mandatory implementer/reviewer rounds or a second task ledger. Worktrees
and additional agents remain justified by actual independent work, not enabled by default.
Adapted material retains its MIT attribution in CREDITS and the accompanying notice.
