# Contributing

Bug reports, fixes and ideas are welcome. English in code, comments, docs and commits.

## Report a problem

Open an issue with the bug form: what you ran, what you expected, what happened, your agent and its
version. Remove secrets and personal data from any output. A vulnerability goes through
[the security policy](SECURITY.md), never an issue.

## Propose a change

1. For anything bigger than a small fix, open an issue first, so we agree on the scope.
2. Fork, then branch from `develop` when it exists, else from the default branch.
3. Make the smallest change that solves it. Read the doc that owns the area first
   (`tools/knowledge/doc-links --for FILE` names it), and update it when a fact changes.
4. Add or update a test for a change in behaviour, and a line under `## [Unreleased]` in
   [CHANGELOG.md](CHANGELOG.md) for what users will notice. It starts with `- New: `, `- Improved: ` or
   `- Fixed: `, its first sentence has 140 characters at most, and `(#12)`, the pull request, ends it
   ([release notes](knowledge/policies/release-notes.md)).
5. Run the checks, then open a pull request to the branch you started from.

```bash
tools/knowledge/knowledge-check && tools/knowledge/doc-links && tools/repo-health/repo-health
tools/template-tests
```

They need Python 3.12+; the three JavaScript adapter suites also need Node. CI runs the same checks and scans
for secrets, vulnerable dependencies and risky code.

## With a coding agent

The rules in [AGENTS.md](AGENTS.md) apply to agents and people alike. You answer for the change: read the diff
before you open the pull request, and report only checks that ran. `work/` is local to your machine and never
committed.

## More

- [How code is written here](knowledge/policies/engineering.md)
- [Build, tests and hooks](knowledge/operations/build-and-test.md)
- [The team flow, step by step](Workflow_Agent.md)
