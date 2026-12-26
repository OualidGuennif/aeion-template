---
type: Policy
title: "Release notes and changelog lines"
description: "One short format for every GitHub release, and how a CHANGELOG.md line is written so that the release tool can make it."
status: stable
generated:
  by: aeion-template/5.0.1
  at: 2026-12-26
sources:
  - resource: ../../tools/release/release_notes.py
    title: "The format in code: notes writes it, problems checks it"
  - resource: ../../tools/release/release
    title: "release --notes, which prints it"
  - resource: ../../tools/release/tests/test_release_notes.py
    title: "Its tests"
  - resource: owner-message:2026-12-26
    title: "The owner asked for one format in every repository"
  - resource: https://github.com/Adyen/adyen-web/releases
    title: "Where the three sections and the one-sentence lines come from"
  - resource: https://github.com/Dokploy/dokploy/releases
    title: "Where the title and the last line come from"
---

# Release notes and changelog lines

A person who uses the project reads the release notes, so they are short and always look the same.

## A changelog line

```text
- New: Built-in MCP server with sign-in. Any detail follows in more sentences, for whoever wants it (#12)
```

- It starts with `- New: `, `- Improved: ` or `- Fixed: `, under `## [Unreleased]` in `CHANGELOG.md`.
- Its first sentence has 140 characters at most and stands alone: only that sentence reaches the release notes.
- `(#12)`, the pull request, ends the line once it is known.
- An update that asks for something says so in a line of its own: `- Improved: After the update, run ...`.
- Work that only people inside the repository notice starts with `- Docs: `, `- Tests: ` or `- Chore: `. It stays
  in the changelog.

## The release notes

`tools/release/release --notes 1.3.0` makes them from that version's section. Nobody edits them.

```text
## New

- New: Built-in MCP server with sign-in. (https://github.com/OWNER/REPO/pull/12)

## Improvements

- Improved: Long button labels wrap onto two lines. (https://github.com/OWNER/REPO/pull/14)

## Bug fixes

- Fixed: A click on a card is no longer lost while the page loads. (https://github.com/OWNER/REPO/pull/15)

**Full Changelog**: https://github.com/OWNER/REPO/compare/v1.2.0...v1.3.0
```

1. The title is the tag, `v1.3.0`, and nothing else.
2. Three sections in this order; an empty one is left out, and there is no other heading.
3. One line for one change: one sentence with a capital and a full stop, and nothing under it.
4. The pull request comes last, only when it is certain.
5. Ten lines at most. The comparison at the end holds everything else.
6. What changed for the person who uses the project, not how it was done. No ticket, date, commit, person, model,
   emoji, bold text or table. A name is in backticks when the reader types it or sees it.
7. A security fix says what is safer now, never what was possible before.
8. The first release links its commits instead of a comparison. A release with nothing to say has only the last line.

## What the tool does with other lines

Lines written another way still give the format: `feat:`, `Added:`, `Changed:` or a heading such as `### Fixed` name
the section. A first sentence that is too long is cut at a pause. A line that holds a ticket, a date, a commit, a
person, a model or an address is left out, and so is the eleventh. The tool names each one on the error output:
correct the changelog and run it again.

The addresses come from the GitHub `origin`, without any password in it. A plain folder, or an `origin` elsewhere,
gives the same notes without links and without the comparison.
