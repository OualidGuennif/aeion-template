---
type: Runbook
title: "Write the AxiomSpec of a repository"
description: "From rules written as plain sentences to an AxiomSpec: make the file, name the rules in the code, give each one its test, and change one later."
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

The owner approves the first version by merging it. After that, agents approve the change of an ordinary rule, and the owner
that of a core one ([spec change](../components/spec-change.md)).

## 1. Write the rules as sentences

```markdown
# Shop

- A paid order is never deleted. The accounts need it for ten years.
- The discounts of one order never add up to more than 30 percent.
```

- Five to eighteen, only those whose break costs money, data, access or trust. `AGENTS.md`, the Invariants of the component
  docs and the tests already hold most of them.
- One obligation each, that a test can observe. The first sentence is the one the owner reads: no jargon.
- A rule the code does not hold today is a finding for the owner, not a rule to write down.
- Nothing private: no address, user name, token, account number or server name.

## 2. Make the file

With a checkout of aeion-framework 1.4.0 or later (`$FW`) and Python 3.14 or later with its
`AxiomSpec/qa/requirements-qa.txt` (`$PY`):

```bash
$PY $FW/AxiomSpec/axiom.py new rules.md --output spec/spec.json --lock axiom.lock.json
$PY $FW/AxiomSpec/axiom.py markdown spec/spec.json      # read it once, as the owner would
```

Each rule is now a requirement: `REQ-001`, `REQ-002`. From here `spec.json` is the only source, and `rules.md` can go. Every
rule starts at 90 points, critical: **critical is core**, only the owner changes it. For a rule that agents may change, lower
`weight_minor` and write the `risk` that goes with it: 1-25 low, 26-50 medium, 51-75 high. When in doubt, core.

## 3. Name each rule in the code

Write `@req` and the ID in a comment beside the code that holds the rule. An agent that opens the file then gets the rule, and the
sign-off sees that a change touches it. In a repository whose code you must not touch, a `[[component]]` lists the files instead.

## 4. Give each rule its test

Add a TestCase that `verifies` the requirement, and its binding, with the fields of `$FW/AxiomSpec/schemas/spec.schema.json`:

| Today | `state` | `path` and `symbol` |
| --- | --- | --- |
| A test proves it and runs in CI | `implemented` | the test file, and the exact test name |
| A whole script proves it (shell, `python3 file.py`) | `implemented` | the script, no symbol |
| Nothing runs, or you could not find it | `planned` | where the test will be |

Open the test and read what it asserts. When it covers part of the rule, say so in `oracle`, mark it `implemented`, and add a
second `planned` test for the rest. Never mark `implemented` what you did not find in the code. Paths are relative to the
repository, with `/`.

## 5. Check it

```bash
$PY $FW/AxiomSpec/axiom.py check spec/spec.json         # must print pass
tools/framework/spec-change --base - --head spec/spec.json --lock axiom.lock.json      # gives the fingerprint for the lock
git add axiom.lock.json spec
tools/framework/spec-signoff --diff origin/main --worktree --report REPORT_OR_FOLDER
```

With Docker and no checkout, `tools/framework/serve check --spec spec/spec.json` does the first check ([setups](setups.md)). The last
command lists every rule with its test. An `implemented` test shows `pass` only when a JUnit report newer than the changed files
says so, about that very file; the [component doc](../components/spec-signoff.md) has the command for each runner. A Python test
with its own runner, not unittest or pytest, says `"runner": "python3"` in its TestCase.

Then run the repository's own checks, commit on your branch, and report the number of rules, how many are `planned`, what you
could not verify, and any rule the code does not hold.

## 6. Change a rule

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
