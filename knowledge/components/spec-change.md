---
type: Component
title: "Spec change"
description: "tools/framework/spec-change: from the two texts of an AxiomSpec, whether a change is ordinary (an agent may approve it), core (only the owner, by the merge with their one-time code) or invalid."
status: draft
generated:
  by: aeion-template/4.9
  at: 2026-12-25
verified:
  - at: 2026-12-25
    what: "tools/framework/tests/test_spec_change.py: 27 passed on Python 3.12 and 3.15, one case for each rule below; ten real specifications read"
sources:
  - id: tool
    resource: ../../tools/framework/spec-change
    title: "The tool"
  - id: tests
    resource: ../../tools/framework/tests/test_spec_change.py
    title: "Its tests, which are attacks"
  - id: policy
    resource: https://github.com/OualidGuennif/aeion-framework/blob/main/AxiomSpec/docs/03_CANONICAL_MODEL.md
    title: "Approval policy by risk band, zero approvers allowed (AX-M-020)"
---

# Spec change

## Intent

Agents change the ordinary rules of a specification themselves. The owner approves only what touches a core rule, by the
merge with their one-time code. A program decides which of the two it is, the same way each time, without a model.

## Data sources

| Source | What is read | Owner | Freshness |
| --- | --- | --- | --- |
| `--base` | the specification of the branch the change goes to; `-` when it has none | the caller, who read it itself | each run |
| `--head` and `--lock` | the specification of the change, and its `axiom.lock.json` | whoever wrote the change | each run |
| `--import`, once for each | each specification the head imports, found by its fingerprint | the caller | each run |
| `--files` | the paths the change touches, one per line, a renamed file under both names | the caller | each run |
| `--before` and `--after` | two folders with those test files, at their own path, as they were and as they become | the caller, who read them itself | each run |

## Inputs

```bash
python3 -I spec-change --base BASE.json --head HEAD.json --lock LOCK.json --import TEXT.json --files FILES.txt \
  --before DIR --after DIR --json
```

It is one file, with Python's standard library only: no git, no network, no other file of the repository. A program that
merges keeps its own copy and never runs the one of the change. It reads `HEAD.json` at the `spec_path` of the lock, and
refuses a change with more than one lock. The caller also sets its own time limit, and takes a late answer as invalid. A core
rule of an imported text counts here like a core rule of the text itself.

A core rule is one whose `risk` is `critical`, or whose weight is above 75, in the base **or** in the head. So a rule is
judged by the band it had: one that leaves core is core.

## Outputs

| Exit | Verdict | Who approves |
| --- | --- | --- |
| 0 | `ordinary`, or nothing changed | an agent |
| 10 | `core` | the owner |
| 20 | `invalid` | nobody: the change must be repaired. Any other code is to be taken as this one, the 2 of `--help` too |

With `--json`, `why` holds the reasons and `changes` one entry for each rule: `id`, `kind` (`added`, `changed`, `removed`,
`status`), `core`, and its sentence `before` and `after`, or null. Three lists hold what a program cannot judge. They never
change the verdict: the program that merges asks each reviewer about each entry, and the owner when one of them does not
clearly say yes. `core_rules` is what they read to answer: each core rule in force, of this text and of those it imports, with
its `id`, `project`, `title` and `text`. Every answer has the four lists; those of an invalid text are empty.

| List | One entry for | Fields | The question |
| --- | --- | --- | --- |
| `tests` | a test file of a core rule whose words changed | `path`, `rules`, `why` (`its body changed`, `it is new`) | does it still prove these rules? |
| `rules` | an ordinary rule that is new, changed or gone, whatever its subject | `id`, `change` (`added`, `changed`, `removed`), `title`, `text` (its sentence, empty when it is gone or retired), `before` (the one of before, empty when it is new) | does every core rule stay as it is? |
| `parts` | what is new, changed or gone and is no rule: a decision, a migration note (`Note`, under the rule it is about), a component, a test, a link, a binding, a source | `id`, `kind`, `change` (`added`, `changed`, `removed`), `text` (whole, one field on each line; empty when it is gone) | the same |

A character that is not ASCII, a Latin letter or usual punctuation is spelled out (`\u0435`), and a line break too, inside a
field.

## Invariants

1. Ordinary is a short list: a rule in an ordinary band, its tests, components, bindings and sources, the decision that
   governs it with its entry in `release.compatibility` (aeion-framework asks for both when a `must` rule changes), its place
   in `exports`, and the links `satisfies`, `verifies`, `implements` and `governs`, when no core rule is linked to them. Any
   other difference is core, one in a section or a field this tool does not know included.
2. Core covers what a core rule relies on: its test and the state of it, its bindings, its component, its goal, its sources,
   a rule it depends on, the decision about it. A decision that was about no ordinary rule stays the owner's, and so does a part
   written in the name of a person. So are the policy, the keys, the imports, a core rule or an unknown name in the
   exports, the actors, the flags and the description, and so is a first version, or a base that cannot be read.
3. A change of an ordinary rule, or of the words of a part about one, is core when it names a core rule by its title or its
   number (`REQ-001`, `req 1`), or when its words change and hold a word of exception (`unless`, `instead of`, `takes
   precedence`...), new or not. So is a rule with the subject and the moment of a core one. A number that is core in an imported
   text names that rule; only the words about the very rule of that number here may use it, without the other project's name.
4. A changed text raises `release.version` and names the text of before in `release.previous`. It matches its lock, gives no
   name twice, links to nothing absent, hides no character, uses the letters of French and English only, and every text it
   imports is given. Else it is invalid.
5. Order and layout say nothing: the same objects in another order are no change.
6. A test file of a core rule that changes is core when its test is gone, renamed or no longer collected, when a skip touches
   that test, its group or the whole file, or when the file cannot be read: a link, more than 1 MB, another kind than Python, Java, Kotlin, JavaScript,
   TypeScript or shell. When only its words change, it is in `tests`, and never silent. Without the two folders, any such
   change is core.

`tools/framework/tests/test_spec_change.py` tries to break each of them.

## Determinism

The same files give the same answer. Nothing else is read, not even the clock. One thing can differ between two machines: a
Python test written for a newer Python than the one that runs the tool cannot be read, so it is core.

## Acceptance checks

- The base given as the head, with its own lock, answers `ordinary` with no change.
- The same text with a core rule set to `high` answers `core` and `REQ-… leaves core`.

## Out of scope

- The core rules of a text that imports this one: they are not in `core_rules`. The program that merges knows these texts and
  adds their rules to the list.
- Whether two sentences contradict each other, beyond the cases of invariant 3: `rules` and `parts` give them to the reviewers,
  and each specification says that the core rule wins.
- Whether the text is a sound AxiomSpec: `axiom.py check` of aeion-framework says it.
- Whether a test still proves its rule: `tests` gives it to the reviewers.
- How the tests are run: the workflows, the settings of a runner, a `conftest.py`.
- A change of the code, or of a test file when `--files` is not given.
- Whether the owner's code was given: the program that merges asks for it.
