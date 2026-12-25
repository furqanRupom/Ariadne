"""Tests for the .gitignore matcher."""

from __future__ import annotations

import unittest

from ariadne.gitignore import GitIgnoreMatcher, parse_gitignore


class GitIgnoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.matcher = GitIgnoreMatcher(
            parse_gitignore(
                """
# comment
*.log
!important.log
build/
/docs
**/cache/
src/**/generated.py
"""
            )
        )

    def test_basename_and_negation(self) -> None:
        self.assertTrue(self.matcher.matches("debug.log"))
        self.assertTrue(self.matcher.matches("nested/debug.log"))
        self.assertFalse(self.matcher.matches("important.log"))

    def test_directory_only_rule(self) -> None:
        self.assertTrue(self.matcher.matches("build", is_dir=True))
        self.assertFalse(self.matcher.matches("build", is_dir=False))
        self.assertTrue(self.matcher.matches("src/build", is_dir=True))
        self.assertTrue(self.matcher.matches("src/build/output.txt"))

    def test_anchored_rule(self) -> None:
        self.assertTrue(self.matcher.matches("docs/readme.md"))
        self.assertFalse(self.matcher.matches("src/docs/readme.md"))

    def test_globstar(self) -> None:
        self.assertTrue(self.matcher.matches("cache/tmp", is_dir=True))
        self.assertTrue(self.matcher.matches("a/b/cache/tmp", is_dir=True))
        self.assertTrue(self.matcher.matches("src/generated.py"))
        self.assertTrue(self.matcher.matches("src/app/generated.py"))
        self.assertFalse(self.matcher.matches("lib/generated.py"))

    def test_nested_gitignore_base(self) -> None:
        rules = parse_gitignore("*.tmp\n", base="packages/web")
        matcher = GitIgnoreMatcher(rules)
        self.assertTrue(matcher.matches("packages/web/file.tmp"))
        self.assertFalse(matcher.matches("file.tmp"))

    def test_escaped_characters(self) -> None:
        matcher = GitIgnoreMatcher(parse_gitignore(r"\#draft.md"))
        self.assertTrue(matcher.matches("#draft.md"))
        self.assertFalse(matcher.matches("draft.md"))


if __name__ == "__main__":
    unittest.main()
