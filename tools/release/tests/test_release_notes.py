#!/usr/bin/env python3
"""Release notes from changelog sections of every shape: always one format, never a word that was not meant."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release_notes  # noqa: E402

PAGE = "https://github.com/octo/shop"
LAST = f"**Full Changelog**: {PAGE}/compare/v1.0.0...v1.1.0"


class ReleaseNotesTests(unittest.TestCase):
    def made(self, section, page=PAGE):
        """The notes and what was told; whatever the section holds, they follow the format and survive a second pass."""
        told = []
        text = release_notes.notes(page, "v1.1.0", "v1.0.0", section, told.append)
        self.assertEqual(release_notes.problems(text, page, "v1.1.0", "v1.0.0"), [], text)
        lines = text.split("**Full Changelog**")[0]
        self.assertEqual(release_notes.notes(page, "v1.1.0", "v1.0.0", lines), text)
        return text, told

    def lines(self, section, page=PAGE):
        return [line for line in self.made(section, page)[0].splitlines() if line.startswith("- ")]

    def test_the_whole_shape(self):
        text, told = self.made("- Fixed: a click is lost (AB-56, #12).\n- New: A sign-in page. It has two fields.\n"
                               "- Changed: longer\n  labels wrap (#14)\n")
        self.assertEqual(text, f"## New\n\n- New: A sign-in page.\n\n"
                               f"## Improvements\n\n- Improved: Longer labels wrap. ({PAGE}/pull/14)\n\n"
                               f"## Bug fixes\n\n- Fixed: A click is lost. ({PAGE}/pull/12)\n\n{LAST}\n")
        self.assertEqual(told, [])

    def test_the_kind_comes_from_the_line_then_from_its_heading(self):
        for section, line in (
                ("- feat(gate): pin a tag", "- New: Pin a tag."),
                ("- **Added:** a page", "- New: A page."),
                ("- Fixed the door in a subfolder.", "- Fixed: The door in a subfolder."),
                ("- ✨ Security: keys stay local", "- Improved: Keys stay local."),
                ("- [AB-12] Fixed: AB-13: the door", "- Fixed: The door."),
                ("### Bug Fixes\n* The door closes.", "- Fixed: The door closes."),
                ("### 🚀 Features\n+ A door", "- New: A door."),
                ("- Fixes the door", "- Improved: Fixes the door."),
                # A line about something that went away still says so.
                ("### Removed\n- The `graph` skill.", "- Improved: Removed: The `graph` skill."),
                ("- Removed: the `graph` skill.", "- Improved: Removed: the `graph` skill.")):
            with self.subTest(section=section):
                self.assertEqual(self.lines(section), [line])

    def test_nothing_to_say(self):
        self.assertEqual(self.made("")[0], LAST + "\n")
        self.assertEqual(self.lines("- chore: bump\n- docs: a page"), ["- Improved: Tests, documents and dependencies."])
        # A line that was refused is not "tests, documents and dependencies": it is told.
        text, told = self.made("- Fixed: the click AB-12 lost\n")
        self.assertEqual((text, len(told)), (LAST + "\n", 1))
        self.assertIn("a ticket ('AB-12')", told[0])
        self.assertIn("no line of the section starts with", self.made("Only a paragraph.\n")[1][0])

    def test_the_first_release_and_a_project_without_an_address(self):
        text = release_notes.notes(PAGE, "v1.0.0", None, "- Added: a page.")
        self.assertTrue(text.endswith(f"\n**Full Changelog**: {PAGE}/commits/v1.0.0\n"))
        self.assertEqual(release_notes.problems(text, PAGE, "v1.0.0", None), [])
        self.assertEqual(self.made("- Added: a page (#3).", "")[0], "## New\n\n- New: A page.\n")
        self.assertEqual(self.made("", "")[0], "")

    def test_ten_lines_at_most_and_the_rest_is_told(self):
        text, told = self.made("\n".join(f"- Added: page {number}" for number in range(12)))
        self.assertEqual(text.count("- New: "), 10)
        self.assertEqual([said.partition(": ")[0] for said in told], ["left out, more than 10 lines"] * 2)

    def test_the_link_is_never_a_guess(self):
        long = "word " * 40
        for text, number in (
                ("a loss in the #84 squash", None),
                ("a loss in the #84 squash (#87)", 87),
                ("a loss of (#84) is gone (#87).", 87),
                ("a loss (#87). It came with an old change (#84).", 87),
                ("a loss. It has a test (AB-5, #87)", 87),
                ("a loss (#87, #88)", 87),
                ("a loss (found in the review of #84)", None),
                ("a loss ([#87](https://github.com/octo/shop/pull/87))", 87),
                (f"a loss ({PAGE}/pull/87)", 87),
                (f"a loss {long}(#87)", 87),
                # A line cut before the reference that ends it, with another one inside: which is it?
                (f"a loss (#84), {long}(#87)", None)):
            with self.subTest(text=text):
                line, = self.lines(f"- Fixed: {text}")
                self.assertTrue(line.startswith("- Fixed: A loss"), line)
                self.assertEqual(line.partition(" (http")[2], f"s://github.com/octo/shop/pull/{number})" if number else "")

    def test_a_long_sentence_is_cut_at_a_pause_and_told(self):
        end = " and more words that say too much for a single line of a release note, which nobody reads"
        for text, kept in (
                (f"The gate reads the tree a commit would take, not the sum of the staged, unstaged and new{end}",
                 "The gate reads the tree a commit would take."),
                (f"The gate reads the tree a commit would take: the index, the files{end}",
                 "The gate reads the tree a commit would take."),
                (f"The gate reads the tree a commit would take (the index, or the files{end})",
                 "The gate reads the tree a commit would take."),
                (f"The gate reads the tree `git add -A, then: a very long command line, with (all, of) its options{end}`",
                 "The gate reads the tree."),
                (f"The gate reads the tree (the index, or the files{end}) before a commit", "The gate reads the tree."),
                # Too little stands before the only pause: the last whole word it is.
                (f"The gate, {'reads and ' * 15}waits", "The gate, " + "reads and " * 12 + "reads.")):
            with self.subTest(text=text):
                text, told = self.made(f"- Changed: {text}")
                self.assertIn(f"- Improved: {kept}\n", text)
                self.assertIn("cut to 140 characters", told[0])
        # 140 characters with the full stop are the longest sentence, and it is kept whole.
        self.assertEqual(self.made("- New: " + "a" * 139)[1], [])

    def test_code_is_kept_letter_by_letter(self):
        for code in ("`grep -E 'a|b' x.py`", "`__init__.py`", "`tool --date 2026-10-28`", "`{**a, **b}`", "`a. B; C`",
                     "``a ` b. C``", "`[a](b)`", "`@scope/name`", "`git show a1b2c3d`"):
            with self.subTest(code=code):
                self.assertEqual(self.lines(f"- Fixed: {code} works. Then more."), [f"- Fixed: {code} works."])

    def test_only_the_first_sentence_and_only_first_level_lines(self):
        section = ("Introduction.\n\n- Fixed: the first\n  line, e.g. wrapped. ripgrep reads the rest.\n  - Added: nested\n"
                   "    and wrapped.\n\nA paragraph.\n\n- Added: a page\n\n```md\n# no heading\n- Added: an example.\n```\n\n"
                   "<!--\n- Added: hidden.\n-->\n- See [the guide](docs/guide.md) (merged as `a1b2c3d`) **now** ✅\n")
        self.assertEqual(self.lines(section), ["- New: A page.", "- Improved: See the guide now.",
                                               "- Fixed: The first line, e.g. wrapped."])

    def test_a_name_keeps_its_small_letter(self):
        for name in ("iOS", "setup.py", "max_age"):
            self.assertEqual(self.lines(f"- Fixed: {name} is read."), [f"- Fixed: {name} is read."])
        # A standard is no ticket, and neither an agent nor a sound format is a model.
        for text in ("Texts in UTF-8 under GPL-3 are read.", "Codex, Claude Code and Gemini CLI play Opus files."):
            self.assertEqual(self.lines(f"- Fixed: {text}"), [f"- Fixed: {text}"])

    def test_what_problems_refuses(self):
        good = f"## New\n\n- New: A page. ({PAGE}/pull/3)\n\n{LAST}\n"
        self.assertEqual(release_notes.problems(good, PAGE, "v1.1.0", "v1.0.0"), [])
        for old, new in (
                ("## New", "## Added"), ("## New\n\n", ""), ("## New\n", "## New\n\n## New\n"), ("- New:", "- Fixed:"),
                (f"- New: A page. ({PAGE}/pull/3)\n", ""), ("- New: A", "- New: A page.\n- New: a"),
                ("page.", "page"), ("page.", "page. And a door."), ("page.", "page; `b` too."), ("page.", "page 🚀."),
                ("page.", "**page**."), ("page.", "page AB-12."), ("page.", "page of 2026-12-25."), ("page.", "page by @octo."),
                ("page.", "page of a1b2c3d."), ("page.", "page for gpt-9."), ("page.", "page for Opus 9.1."), ("page.", "page https://x.example."),
                ("page.", "page" + " very" * 30 + "."), ("page. (", "page. More ("), ("/pull/3)", "/pull/3)."),
                ("octo/shop/pull", "octo/other/pull"), (")\n", ")\n  - A line below.\n"), ("v1.0.0...", "v0.9.0..."),
                (f"\n{LAST}", ""), (f"{LAST}\n", f"{LAST}\n\nMore.\n"),
                ("- New: A page.", "\n".join(f"- New: Page {number}." for number in range(11)))):
            with self.subTest(new=new):
                self.assertNotEqual(good.replace(old, new, 1), good)
                self.assertTrue(release_notes.problems(good.replace(old, new, 1), PAGE, "v1.1.0", "v1.0.0"))

    def test_the_address_comes_from_any_form_of_the_origin(self):
        for origin in ("https://github.com/octo/shop", "https://github.com/octo/shop.git", "git@github.com:octo/shop.git",
                       "ssh://git@github.com/octo/shop.git", "ssh://git@ssh.github.com:443/octo/shop.git",
                       "https://name:word@github.com/octo/shop.git/"):
            self.assertEqual(release_notes.github_page(origin), PAGE, origin)
        for origin in ("", "/srv/github.com/octo/shop.git", "https://example.org/octo/shop.git",
                       "https://github.com.example.org/octo/shop", "https://github.com/octo", "work:octo/shop.git"):
            self.assertEqual(release_notes.github_page(origin), "", origin)


if __name__ == "__main__":
    unittest.main()
