# Æion Template

[![CI](https://github.com/OualidGuennif/aeion-template/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/OualidGuennif/aeion-template/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/OualidGuennif/aeion-template)](https://github.com/OualidGuennif/aeion-template/releases)
![agents](https://img.shields.io/badge/agents-9-6f42c1)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**A repository template that makes your coding agent follow your project's rules, and stops it when it doesn't.**

<p align="center">
  <img src=".github/assets/demo.svg" width="860" alt="A coding agent tries to read .env and is refused. It tries to edit a file before reading its doc and is refused. It reads the doc, edits, runs the tests, and is reminded of the changelog before it says it is done.">
</p>

Works with **Claude Code, Codex, OpenCode, Pi, DeepSeek Harness, Devin, Droid, Antigravity and Grok**.
Needs Git, Python 3.14+ and your agent. Or only Docker: [everything is in the container](#no-install-use-the-container).

## Why

Agents write code faster than you can review it, and forget your instructions when their context fills up. Here
the rules live in hooks, so they hold for the whole session:

- 🔒 **Secrets stay secret.** Reading or printing `.env`, a key or a credential is refused.
- 📖 **It reads before it edits.** An edit waits until the agent has read the doc that covers the file.
- 🧠 **It remembers.** After a compaction it reads your rules again and picks up from its written handover.
- ✅ **"Done" means checked.** It reports the checks it ran, not the ones it meant to run.

Your own rules always win over the template's. Some agents expose less to hooks than others:
[the differences are listed](knowledge/operations/agent-compatibility.md).

## Start

[Create your repository from this template](https://github.com/OualidGuennif/aeion-template/generate), then:

```bash
git clone https://github.com/<you>/<your-project>.git && cd <your-project>
tools/release/release --new-project    # reset the version, the changelog and the tasks
tools/agents/run claude                # or codex, opencode, pi, dsh, devin, droid, antigravity, grok
```

Ask your agent to run `cat .env.check`. If it is refused, the hooks are on. Then give it the
[setup prompt](knowledge/operations/getting-started.md#new-project), and it adapts the template to your project.

### No install? Use the container

It has Git, Python, Node, Claude Code, Codex and Pi. The agent sees your project's folder and nothing else of your machine:

```bash
docker compose --project-directory . -f .devcontainer/compose.yaml run --rm dev
```

VS Code (*Reopen in Container*) and GitHub Codespaces (*Create codespace*) open the same container.

**Already have a project?** Your agent [adopts the template step by step](knowledge/operations/getting-started.md#existing-project),
keeps what you have, and changes nothing before your yes.

## Unlock the full potential

It works alone, on your machine, with nothing to configure. When you want more, turn on what you need:

| You want | Turn on |
| --- | --- |
| An agent with guardrails, on your machine | Nothing, you have it |
| Reviews and releases with colleagues | [Team flow](knowledge/operations/setups.md#team-git-flow) |
| Agents that take tickets on their own | Team flow + [factory profile](knowledge/operations/setups.md#factory-profile) |
| Code built against a strict specification | [aeion-framework](knowledge/operations/setups.md#unlock-the-full-potential), with or without the two above |

The best results come from the last one. The template makes an agent follow your rules;
[aeion-framework](https://github.com/OualidGuennif/aeion-framework) makes what you ask for exact. Each domain term is
defined once, each requirement has an ID, and an agent cannot edit the code of `REQ-001` before it has read what
`REQ-001` demands. Commit `spec/spec.json` and its lock, and it is on in every clone. No server, no Docker.

Want the two together with a documentation site and a chat that answers from it? That is
[aeion-core](https://github.com/OualidGuennif/aeion-core): one command.

**[Choose your setup →](knowledge/operations/setups.md)**

## How it works

```mermaid
flowchart LR
  ask["Your request"] --> plan["Plan"] --> yes{{"Your yes"}} --> build["Small, tested changes"] --> checks["Checks that ran"] --> done["Done"]
  docs[("knowledge/<br/>what the code must do")] -.-> build
  hooks{{"Hooks<br/>secrets · docs first · context"}} -.-> build

  classDef source fill:#ede9fe,stroke:#6f42c1,color:#1e1b4b
  classDef gate fill:#fef3c7,stroke:#b45309,color:#451a03
  classDef proof fill:#dcfce7,stroke:#15803d,color:#052e16
  class docs source
  class yes,hooks gate
  class checks,done proof
```

| Piece | Its job |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | The rules, short enough to be read every time |
| [`knowledge/`](knowledge/index.md) | What the code must do, one doc per component, linked to the files it covers |
| [Skills](command.md#skills) | A procedure per task: plan, build, test, debug, review, ship. Say "use the plan skill" |
| [Hooks](knowledge/components/template-architecture.md#hooks) | Check the work as it happens, and refuse what must not happen |

## Documentation

| Looking for | Read |
| --- | --- |
| Setup per agent, existing projects | [Getting started](knowledge/operations/getting-started.md) |
| Local, team, factory, framework | [Setups](knowledge/operations/setups.md) |
| Every command and skill | [Command reference](command.md) |
| A task from request to release | [Agent workflow](Workflow_Agent.md) |
| Moving to a new release | [Updating a project](knowledge/operations/template-update.md) |
| What differs between agents | [Agent compatibility](knowledge/operations/agent-compatibility.md) |
| Everything else | [Knowledge index](knowledge/index.md) |

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Credits](CREDITS.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
