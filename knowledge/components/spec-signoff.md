---
type: Component
title: "Spec sign-off"
description: "tools/framework/spec-signoff: before a sign-off, which rules of the repository's own AxiomSpec a change touches, whether their tests ran and passed on this tree, and whether agents or the owner approve a changed specification."
status: draft
generated:
  by: aeion-template/4.9
  at: 2026-12-25
verified:
  - at: 2026-12-25
    what: "tools/framework/tests/test_spec_signoff.py: 32 passed, with a case for each attack of the second and third reviews that is not about a signature"
sources:
  - id: tool
    resource: ../../tools/framework/spec-signoff
    title: "The check"
  - id: tests
    resource: ../../tools/framework/tests/test_spec_signoff.py
    title: "Its tests, in throwaway repositories"
  - id: bands
    resource: ../../tools/framework/spec-change
    title: "Who approves the change of a rule"
---

# Spec sign-off

## Intent

A change that touches a written rule says so before it is signed off, and shows the test that proves the rule still
holds. A small change that touches none costs a few git reads and one line. The answer comes from the repository, so
a stopped aeion-framework service never blocks a merge or a deploy.

## Data sources

| Source | What is read | Owner | Freshness |
| --- | --- | --- | --- |
| `axiom.lock.json` at the root, under `spec/` or under `knowledge/spec/` | `spec_path`, relative to the lock's folder, and `spec_sha256` | the repository | each run |
| the specification it names | rules, their bands, tests, bindings | agents write; the owner approves what touches a core rule | each run |
| git | the files changed since the base, and their text there | the repository | each run |
| JUnit XML reports | which tests ran, and their result | CI or the session | newer than every changed file and bound test, else ignored |
| the aeion-framework service, only with `--instance` | the accepted release, and who imports the touched rules | the service | two seconds at most |

## Inputs

```bash
tools/framework/spec-signoff --diff origin/main --worktree --report target/surefire-reports
tools/framework/spec-signoff record .aeion/test-reports/x.xml ops/tests/test_x.sh -- bash ops/tests/test_x.sh
```

- `--diff BASE`: by default where HEAD left `develop`, or `main` without one. A branch is read by its whole name, the
  pushed one first: a local tag or branch called `origin/main` never stands for `refs/remotes/origin/main`. `--worktree` adds uncommitted and
  untracked files; without it the tree must be exactly HEAD. `--json` prints one document.
- `--report PATH`, repeated: a JUnit file or a folder. A file with a document type (`<!DOCTYPE`) is refused. Without it, `.aeion/test-reports` when that folder exists.
- `--import TEXT.json`, repeated: a specification this one imports, when it is not in this repository, now or on the base, nor in
  the `imports/` folder beside the specification, where `tools/framework/spec pull` writes it.
- `--allow-planned`: a test the specification marks `planned` does not change the exit code. It stays shown as unknown.

How each runner writes its report:

| Runner | Command |
| --- | --- |
| Maven | `target/surefire-reports`, written by every run |
| Bun | `bun test --reporter=junit --reporter-outfile=.aeion/test-reports/bun.xml` |
| Node | `node --test --test-reporter=junit --test-reporter-destination=.aeion/test-reports/node.xml` |
| pytest | `pytest --junitxml=.aeion/test-reports/pytest.xml`, from the top of the repository |
| A unittest script | `record`, above, with `python3 FILE -v -b`: one result for the file and one for each test it names |
| A shell test | `record`, above: one result for the whole file, so its binding has no symbol |
| A Python script with its own runner | the same, and its TestCase says so: `runner` is `python3`, not `unittest` |

A result counts for a binding when it names that very file:

- A file or suite is compared as a whole path from the top of the repository. An absolute path counts only inside it. A
  runner started in `apps/shop` names its files from there: put its report in `.aeion/test-reports/apps/shop/`.
- Java and Python reports may name the class alone: its whole name must be the one of the file (`src/<set>/java/` is
  left out), read from the folder its runner started in too. When the symbol is `Class.test`, that class must be the one
  that ran.
- `record` takes the whole path of the test file, then `python3 FILE [-v] [-b]` or `bash FILE` (`sh`, `zsh`), and refuses
  any other command: a filter, `bash -n` or `cat` would prove less than the file. It dates the report from the start of
  the run. A Python file passes only when unittest says `Ran N tests`, N above 0, with none skipped or expected to fail.
  One that says no number is unknown, unless the specification names its own runner for it.

## Outputs

- A rule is touched when a changed file carries its `@req` (now or on the base), is named by a binding that leads to it
  (now or on the base), or when the specification changed it, one of its tests, its links or its bindings. A new
  specification touches all its rules.
- For each touched rule: its sentence, why it is touched, and each test as `pass`, `failed` or `unknown`, with the reason.
- Who approves a changed specification, in the words of [spec-change](spec-change.md): agents, or only the owner, by the
  merge with their one-time code, and why. The owner is needed at the merge, so a core change does not alter the exit
  code here. It also shows what each reviewer will be asked at the merge. One more line says that a run on the agent's own machine decides nothing.
- Exit 0: no specification, no rule touched, or every touched rule proven. Exit 1: stop. Exit 2: bad arguments. Exit 3:
  a touched rule is unknown.
- The Stop hook, in the factory profile and the team flow, runs it with `--allow-planned`. Its document goes in the
  receipt under `spec`; a stop, an unknown, a written test that did not run, and a git that cannot answer are findings.

## Invariants

1. A fingerprint that differs from the lock, an unreadable lock, a removed lock, a lock outside the three places, a failed
   test, an unknown base, a git that does not answer, a file git was told to ignore, or, without `--worktree`, a tree that
   is not HEAD stops.
2. A test that is absent from the code, did not run, was skipped, or ran before the last change is unknown, never a pass.
   So is one of another file, of another class, or one that is expected to fail.
3. A changed specification that nobody may approve as it is stops: it does not name the text it replaces, or cannot be read.
   The band of each rule on the base says who approves the rest.
4. Without `--instance` nothing leaves the machine, and the service's answer never changes the exit code.

| Invariant | Test in `test_spec_signoff.py` |
| --- | --- |
| 1 | `TouchedTests`: `test_a_tag_or_a_branch_never_stands_for_the_pushed_base`, `test_a_fingerprint_that_differs_from_the_lock_stops_even_when_nothing_is_touched`, `test_a_removed_lock_stops`, `test_a_lock_nobody_reads_stops`, `test_an_unknown_base_is_never_nothing_changed`, `test_git_that_cannot_answer_is_never_no_specification`, `test_a_file_git_was_told_to_ignore_stops` |
| 2 | `ProofTests`; `ReceiptTests` for the receipt |
| 3 | `ApprovalTests`; the attacks are in `test_spec_change.py` |
| 4 | `test_the_service_informs_and_never_decides` |

## Determinism

The same tree, base and reports give the same answer. Only a report's age reads the clock of the file system.

## Acceptance checks

- In a repository without a lock, `tools/framework/spec-signoff` prints `no spec` and exits 0.
- After a change to a file that carries an `@req`, it lists the rule and exits 3 until its test ran.

## On the server that merges

On an agent's machine, the agent can rewrite `refs/remotes/origin/main`, or write a report. No check that runs there can
close that. The program that merges runs the check again, with nothing taken from the change:

1. In a clone of its own that no agent can write: `git fetch` of the base branch and of the head of the pull request, by
   the address in its own configuration, then a checkout of that exact head.
2. The repository's own tests on that checkout, with their reports.
3. Its own copy of [spec-change](spec-change.md), never the one of the change, on the two texts it fetched. Exit 0: go on.
   Exit 10: ask the owner for their one-time code, with the sentences before and after. Anything else: refuse. Each reviewer
   gets the entries of `tests`, `rules` and `parts`, with the core rules.
4. Where it runs the repository's tests itself, its own copy of this tool on that checkout:
   `spec-signoff --root CHECKOUT --diff refs/remotes/origin/main --report REPORTS --allow-planned --json`. It refuses on
   any exit but 0: a rule nobody proved is not proven.

## Out of scope

- Running tests, or judging whether a test really proves its rule: that is the review of the specification.
- A file changed while a runner other than `record` ran: its report is dated from the end of the run.
- The comparison of two releases (patch, minor, major): `axiom.py compare` says it.
- A security boundary on the agent's machine: whoever can write the tree can write a report. The section above is the judge.
