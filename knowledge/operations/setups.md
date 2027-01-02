---
type: Runbook
title: "Setups: from local to the full potential"
description: "Three independent switches (team flow, factory profile, framework mode), the five setups they make, and when aeion-framework needs its service."
status: stable
review_after: 2027-03-31
generated:
  by: aeion-template/6.0
  at: 2026-12-29
verified:
  - at: 2026-12-26
    what: "Throwaway project with real Docker and aeion-framework 1.1.11: serve check, up, down; two projects at once, a taken port, a broken spec, a non-root owner; an edit refused, opened by the brief, and refused again with the service stopped"
sources:
  - id: serve
    resource: ../../tools/framework/serve
    title: "The Docker helper for aeion-framework"
  - id: mode
    resource: ../components/framework-mode.md
    title: "Framework mode, its settings and its limits"
---

# Setups: from local to the full potential

[Back to the overview](../../README.md)

The template has three switches. All are off by default, none needs another, and you can turn any of
them on later. The first two and the address of a service are yours to set: the agent's guard refuses to. Framework mode
also comes with a specification committed in the repository.

| Switch | Off (default) | On |
| --- | --- | --- |
| [Team flow](#team-git-flow) | The agent commits on your branch, you push | Work on `develop`, a recorded review before each push, releases by pull request |
| [Factory profile](#factory-profile) | You talk with the agent and it waits for your yes | A worker runs alone from a ticket and leaves a receipt |
| [Framework mode](#unlock-the-full-potential) | `knowledge/` says what the code must do | Requirements with IDs, in the format of [aeion-framework](https://github.com/OualidGuennif/aeion-framework) |

The safety hooks (secrets, doc gate, context limits) are the same in every setup.

## Pick your setup

| You want | Team flow | Factory | Framework |
| --- | :---: | :---: | :---: |
| An agent with guardrails on your machine, nothing to learn | | | |
| Reviews and releases with colleagues | ✓ | | |
| Agents that take tickets on their own | ✓ | ✓ | |
| People building against a strict specification | ✓ | | ✓ |
| Everything: agents that build alone against a strict specification | ✓ | ✓ | ✓ |

Working solo with a specification is fine too: turn on framework mode only. Start with the first row,
and add a switch when you feel its absence.

## Local

Nothing to turn on. [Getting started](getting-started.md) has the setup per agent. The pre-commit checks
are optional: `git config core.hooksPath tools/git-hooks`. The hooks your account or system already has keep running
([which ones](build-and-test.md)).

## Team git flow

```bash
git config aeion.mode team                  # turn the team flow on for this clone
git config core.hooksPath tools/git-hooks   # pre-commit checks and the pre-push review gate
git switch -c develop                       # or: git switch develop, when it already exists
git push -u origin develop
```

From then on the agent works and commits on `develop`. Before each push it runs the `pr-review` skill,
and the pre-push hook refuses `develop` without a `Review: OK`. Releases go through the `ship` skill: a
pull request `develop → main`, merged after a green CI, then tagged. Each colleague runs the first two
commands in their own clone. On GitHub, [protect `main`](github-protection.md).
[Agent workflow](../../Workflow_Agent.md) walks through the whole flow.

Back to local: `git config --unset aeion.mode`.

## Factory profile

For workers with nobody at the terminal. The worker stops asking for confirmation, hides the skills that
need a person, and ends with a receipt that says whether its checks passed. The guards stay on, and refuse what they would
ask a person elsewhere: the worker takes another way, or reports it as a blocker.

The template prepares the session; it does not start workers. Your orchestrator, a CI job or a terminal does:

```bash
AEION_PROFILE=factory tools/agents/run claude -p "Use the factory-run skill to do issue 42."
AEION_PROFILE=factory tools/agents/run codex exec "Use the factory-run skill to do issue 42."
```

Give each worker its own branch and worktree, and your agent's own permission flags. The variable covers one
worker; `tools/aeion-settings --profile factory` covers the whole clone, and `--profile human` goes back. That command, like
every change of a setting, is yours to run: it needs a terminal (over ssh, `ssh -t`), [whoever opened it](../policies/security.md#secrets). The variable needs none.

- What the profile changes here: `AEION_PROFILE=factory tools/aeion-settings` and `… tools/aeion-settings skills`.
- Did a worker pass? `tools/aeion-settings sign-off <session>` exits 0 only for a current pass
  ([how it is computed](build-and-test.md)). The `factory-run` skill has the worker run that check and report it.
- With the team flow, a worker's branch still needs its review before it reaches `develop`.

[Scheduled loops](loops.md) are the other way to run agents unattended: recurring jobs the template starts itself.

## Unlock the full potential

The template makes an agent follow your rules. [aeion-framework](https://github.com/OualidGuennif/aeion-framework)
makes what you ask for exact. Used together:

- **One vocabulary.** Each domain term is defined once, with its unit and its context, so "captured amount"
  means the same thing in the request, the code and the tests.
- **Requirements with IDs.** Goals, requirements, constraints, scenarios and tests link to each other in one
  `spec/spec.json`, and a program checks the links. A question nobody answered stays an open decision.
- **The agent cannot skip them.** Code names what it implements (`@req REQ-001`). The agent gets that
  requirement when it reads the file, and cannot edit the file before.

It is worth it when a misunderstanding is expensive: money, rights, health, several teams on one domain. For
a prototype, `knowledge/` alone is enough.

### 1. Write the specification

Give your agent this request:

> Clone https://github.com/OualidGuennif/aeion-framework next to this project, outside it, and check out its
> latest release tag. Read playbooks/01_NEW_PROJECT_AXIOMSPEC.md, AxiomSpec/docs/03_CANONICAL_MODEL.md and
> AxiomSpec/docs/04_AUTHORING_WORKFLOW.md there. Then write spec/spec.json in this project with me, for its
> first feature only: the domain terms first, then the goals, the requirements and the constraints. Ask me one
> question at a time. Keep what I have not decided as an open Decision, and never answer it for me. Run
> its AxiomSpec/axiom.py check on the file until it passes, then write axiom.lock.json at the root as
> knowledge/operations/write-an-axiomspec.md says. Do not write product code.

Commit both files. The lock holds the fingerprint of the specification: with it, framework mode is on in every clone,
with nothing to run and nothing to configure. A file its lock does not vouch for closes the code instead.

### 2. Link the code

Put the requirement's ID above the code that decides the behaviour; your agent does it from then on:

```python
# @req REQ-001
def reserve(captured, reserved, amount):
```

When the agent reads that file, this lands in its context, and only then can it edit:

```text
REQ-001 — Requirement, draft: Refuse an over-capacity reservation. If a reservation request would exceed
the available captured capacity, then the ledger shall refuse the request without changing persistent
ledger state. Linked: DEC-001, GOAL-001, TERM-001. In the code: src/ledger.py:1.
```

### 3. Do you need the service?

Most projects do not. The service is the same specification behind HTTP and MCP:

| Your case | Use |
| --- | --- |
| One repository, its specification inside | The file. Nothing to start |
| Agents that cannot see the file, or an MCP client | The service: `tools/framework/serve up` |
| The specification lives elsewhere, or several projects share it | The file again: [take it from your registry](#one-registry-for-many-programs) |

With [Docker](https://docs.docker.com/get-started/get-docker/) started:

```bash
tools/framework/serve check                             # is the specification valid?
tools/framework/serve up                                # serve it on this machine only
tools/aeion-settings framework http://127.0.0.1:8787    # connect this clone, once
```

The first run builds the image, which takes a few minutes. Code outside `src/`? Name the folders:
`tools/framework/serve up apps packages`. The container sees the spec's folder and those folders, read-only,
and nothing else of your project. Once connected, the service answers and the file does not.

### One registry for many programs

In an organization the specifications have a home of their own: a Git repository with one folder per program, reviewed by the
people who own it. One aeion-framework container serves that folder to everybody, read-only. A product repository takes the
program it builds:

```bash
export AEION_REGISTRY=https://spec.example.com     # and AEION_FRAMEWORK_TOKEN, when the registry asks for one
tools/framework/spec list                          # the programs it holds
tools/framework/spec pull PROJECT-010              # writes spec/, its imports and axiom.lock.json
```

Commit what it writes. Agents and CI then read the files, so the registry can be away and nobody waits for it. Later,
`tools/framework/spec pull` takes the accepted release of the day, and its pull request shows exactly which rules changed.
It refuses a release that is not accepted, one whose content is not what its fingerprint says, and it never replaces a
specification somebody edited here. To run a registry: [aeion-core](https://github.com/OualidGuennif/aeion-core), or the framework's
[deployment guide](https://github.com/OualidGuennif/aeion-framework/blob/main/server/DEPLOYMENT.md#one-registry-for-an-organization).

### Day to day

`$FW` is your checkout of aeion-framework, and its Python has the packages of `AxiomSpec/qa/requirements-qa.txt`.

| When | From the file | With the service |
| --- | --- | --- |
| What does one requirement say? | `tools/framework/axiom-api node REQ-001` | the same |
| What does a change to it touch? | `$FW/AxiomSpec/axiom.py context spec/spec.json REQ-001 --scope change` | `tools/framework/axiom-api context REQ-001 --scope change` |
| Which requirements have no code yet? | `$FW/AxiomSpec/axiom.py gaps spec/spec.json --phase implementation --repo .` | `tools/framework/axiom-api gaps --phase implementation` |
| A picture for people | `$FW/AxiomSpec/axiom.py diagram spec/spec.json --view map` | the same command |
| The specification changed | check it, then write its new fingerprint in the lock | `tools/framework/serve check`, then `serve up` again |
| A second project at the same time | nothing to do | `tools/framework/serve up --port 8788`, then connect that clone to that port |
| A factory worker | nothing to do | the same settings, or `AEION_FRAMEWORK_URL=http://127.0.0.1:8787` for that worker only |
| Stop | remove `axiom.lock.json` | `tools/framework/serve down` · `tools/aeion-settings framework off` |

### When something is wrong

| You see | Why, and what to do |
| --- | --- |
| `off, and @req files stay closed: …` at the session start | The lock does not vouch for the file, or the settings are broken: the line says which |
| `Docker is installed but does not answer` | Start Docker Desktop, or the Docker service |
| `the service did not start` | The specification is not valid: `tools/framework/serve check` names each problem |
| The agent gets an old requirement from the service | It keeps the specification it started with: `tools/framework/serve up` |
| Edits of `@req` files are refused while connected | The service is down: `tools/framework/serve up`. To read the file instead: `tools/aeion-settings framework off` |
| `NOT_FOUND` beside an ID | The code names an ID the specification does not hold: fix one or the other |

`tools/framework/serve` listens on your machine only. To share specifications between machines, use
[a registry](#one-registry-for-many-programs).
CI never needs it. Details and limits: [framework mode](../components/framework-mode.md).
