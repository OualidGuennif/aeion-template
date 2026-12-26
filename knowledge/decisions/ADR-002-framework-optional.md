---
type: Decision
title: "ADR-002 AxiomSpec comes from aeion-framework, and only when the owner connects it"
description: "The embedded AxiomSpec engine is removed; framework mode is off by default. The address of an aeion-framework service turns it on, and since 2026-12-26 so does a specification committed with its lock."
status: stable
generated:
  by: aeion-template/4.0
  at: 2026-11-12
sources:
  - id: owner
    resource: "owner-message:2026-11-12 4.0.0 request"
    title: "Rename, remove the engine, framework optional and off by default, the address as the switch"
  - id: mode
    resource: ../components/framework-mode.md
    title: "Framework mode, its client and its briefs"
---

# ADR-002 — AxiomSpec comes from aeion-framework, and only when the owner connects it

## Context
Release 3.0.0 embedded an AxiomSpec engine (format `axiomspec/0.1`), a self-spec, a generated
cockpit and a demo, wired into pre-commit, CI, new projects and updates. The owner judged that this
went too fast: most projects start with uncodified specs. Meanwhile aeion-framework 1.1.9 serves
AxiomSpec over REST (`/v1`) and MCP (`/mcp/`) and no longer reads format 0.1, so the embedded engine
had already drifted from the framework it copied.

## Decision
The template carries no AxiomSpec engine. Component docs in the OKF format are the spec of every
project. A project specified with aeion-framework connects its service: framework mode is on if and
only if an API address is known, from `AEION_FRAMEWORK_URL` or the ignored `.aeion/settings.json`,
which only the owner writes (`tools/aeion-settings`). There is no separate boolean and no committed
switch; the committed `@req` annotations tell a teammate's clone that the code is specified, and
session start says how to connect. Agents read requirements through `tools/framework/axiom-api` and
the briefs the doc gate loads on a Read; they never edit requirements.

## Consequences
New projects start with nothing to install or learn; CI never needs the service. A 3.0.0 project
keeps its `knowledge/spec/` byte for byte and migrates it with the framework's scripts. The
supported range (1.1 up to 2.0) and the tested release live in two constants the tech-watch moves. With
framework mode on and the service down, annotated files stay closed in `enforce` until it answers;
the owner can switch the gate to `warn`.

## Amended 2026-12-26: the file of the repository answers without a service
The decision above asked for a running service even when the specification sits in the same repository. Measured
on eleven setups: with the file and no service, session start said `off` and an agent edited code carrying ten
requirements without seeing one. A clone without Docker had the rules and could not read them.

A committed `axiom.lock.json` (at the root, in `spec/` or in `knowledge/spec/`) now turns on the reads from the file it
names, when the fingerprint, the project and the version match. The lock is the switch: it states a fact about the
repository, the same in every clone, which an address is not. An address still wins, and a broken address, another pinned
release or a file its lock does not vouch for is an error that closes the annotated code, never a reason to read
something else. The template still carries no engine: it looks one object up. The graph questions (`context`, `trace`,
`gaps`) belong to the framework, as a command on the file or as a service.

## Alternatives considered
- Keep the engine and follow the framework's format: two implementations of one spec, always behind.
- A committed `framework.json`: one clone's service address is not every clone's; it would also turn
  framework mode on in CI and for contributors without the service.
- Vendor the framework's package: its command line needs Python 3.14, and its service already gives agents
  bounded, paged answers.
- A boolean beside the address: two facts that can disagree; the address alone cannot.
