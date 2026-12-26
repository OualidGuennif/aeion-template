---
type: Runbook
title: "Write the AxiomSpec of a repository"
description: "The short recipe an agent follows to turn a repository's rules into an AxiomSpec, and to change one later: numbers, bands, minimal nodes, bindings, lock, checks."
status: stable
review_after: 2027-03-25
generated:
  by: aeion-template/4.9
  at: 2026-12-25
sources:
  - resource: https://github.com/OualidGuennif/aeion-framework/blob/main/AxiomSpec/docs/03_CANONICAL_MODEL.md
    title: "The canonical model: every field, pattern and relation"
  - resource: ../../tools/framework/spec-change
    title: "Who approves the change of a rule"
  - resource: ../../tools/framework/spec-signoff
    title: "The check that reads the committed spec before a sign-off"
---

# Write the AxiomSpec of a repository

The first version is the owner's to approve, by the merge with their one-time code. After that, agents approve the change of
an ordinary rule, and the owner that of a core one ([spec change](../components/spec-change.md)).

## 1. Prepare

- A checkout of aeion-framework (`$FW` below), and Python 3.14 or later with its `AxiomSpec/qa/requirements-qa.txt`
  (`$PY` below).
- The project number: ask the agent that gave you the task, never pick one yourself.
- The rules. Read the repository's `AGENTS.md`, its component docs (section Invariants) and its tests.

## 2. Choose few rules

Five to eighteen, only those whose break costs money, data, access or trust. One obligation each, that a test can
observe. A rule the code does not hold today is a finding for the owner, not a rule to write down.

- `title`: one plain sentence, the one the owner reads before the merge. No jargon.
- `subject`, `trigger`, `conditions`, `response`: they are rendered as *While conditions, when trigger, the subject
  shall response.* Read the sentence aloud once.
- `weight_minor`: 1 to 100, how much the product depends on the rule. `risk` follows: 1-25 low, 26-50 medium, 51-75 high,
  76-100 critical. **Critical is core**: only the owner changes it. Keep it for money, secrets, who may enter or command,
  what only the owner decides, loss of data, and the merge gate itself. When in doubt, core.
- Nothing private: no address, user name, token, account number or server name. A public repository's spec is public.

## 3. Give each rule its test

| Today | `state` | `path` and `symbol` |
| --- | --- | --- |
| A test proves it and runs in CI | `implemented` | the test file, and the exact test name |
| A whole script proves it (shell, `python3 file.py`) | `implemented` | the script, no symbol |
| Nothing runs, or you could not find it | `planned` | where the test will be |

Open the test and read what it asserts. A name that sounds right is not a proof: when it covers part of the rule, say
so in `oracle`, mark it `implemented`, and add a second `planned` test for the rest. Never mark `implemented` what you
did not find in the code. Paths are relative to the repository, with `/`, never absolute.

## 4. Say where the rule lives in the code

Either a comment `@req` with the IDs beside the code that holds the rule, or a `[[component]]` that lists the files. Use
the component in a repository whose code you must not touch. Without one of them the sign-off cannot see that a change
touches the rule.

## 5. Draft, then read it

Write `spec.json` from one that exists, such as [this template's own](https://github.com/OualidGuennif/aeion-template/tree/main/knowledge/spec),
with every field of `$FW/AxiomSpec/schemas/spec.schema.json`: one Goal, one Requirement for each rule, its TestCases and
Components, their links and bindings. Then the lock beside it, or at the root:

```json
{"project_id": "PROJECT-002", "version": "1.0.0", "spec_path": "knowledge/spec/spec.json", "spec_sha256": "..."}
```

```bash
$PY $FW/AxiomSpec/axiom.py check knowledge/spec/spec.json         # must print pass
$PY $FW/AxiomSpec/axiom.py markdown knowledge/spec/spec.json      # read it once, as the owner would
tools/framework/spec-change --base - --head knowledge/spec/spec.json --lock axiom.lock.json
```

With Docker and no checkout, `tools/framework/serve check --spec knowledge/spec/spec.json` does the first check ([setups](setups.md)).

- The last command answers `invalid` and gives the fingerprint to write in the lock, then `core`: a first version.
- `approval.policy` asks for no approver in the four bands (`"approvers": 0, "methods": []`), and `approval.keys` is empty.
  The proof that the owner approved is the merge with their code. `project.description` ends with: "A core rule (risk
  critical) changes only when the owner merges it with their one-time code (TOTP); agents may change the others. When two
  rules disagree, the core rule wins."
- `spec_path` is relative to the folder of the lock. Where CI treats a file at the root as code and that must not happen,
  put the lock in `knowledge/spec/`.

## 6. Prove it

```bash
git add axiom.lock.json knowledge/spec
tools/framework/spec-signoff --diff origin/main --worktree --report REPORT_OR_FOLDER
```

It lists every rule with its test. An `implemented` test shows `pass` only when a JUnit report newer than the changed
files says so, about that very file; the [component doc](../components/spec-signoff.md) has the command for each runner. A
Python test with its own runner, not unittest or pytest, says `"runner": "python3"` in its TestCase.

Then run the repository's own checks, commit on your branch, and report: the number of rules, how many are `planned`,
what you could not verify, and any rule the code does not hold.

## 7. Change a rule

1. In `spec.json`, raise `release.version`, and write in `release.previous` the version and the fingerprint of the text on the
   branch you will merge into. Raise `revision` on each node you change. Never reuse an ID: set `status` to `retired`.
2. Write the new version and fingerprint in the lock.
3. Ask who approves it: `tools/framework/spec-signoff --worktree`. A pull request that changes ordinary rules and a core one
   waits for the owner as a whole: split it. Write with the letters of French and English only. A word of exception (`unless`,
   `except`, `instead of`, `no longer`...) in a rule you change, or in its decision, is the owner's: say what holds instead.
4. `axiom.py compare` with the old file says whether the step is patch, minor or major. New words for a `must` rule, or its
   retirement, need a Decision with its answer that `governs` the rule, and an entry in `release.compatibility` that names
   both. For an ordinary rule you write them yourself. A retired rule leaves `exports` and every link of an active node, so its
   decision has the entry alone.
5. Keep the tests of a core rule where they are: moved, renamed or skipped, they wait for the owner. New words in one of them
   go to the reviewers, who say whether it still proves the rule. They also read every ordinary rule you
   change, and every part that comes with it, with the whole list of core rules.
