"""Literal Markdown preservation contracts for the standalone formatter."""

import runpy
import unittest
from pathlib import Path


FORMAT = runpy.run_path(str(Path(__file__).with_name("md-fmt.py")))["format_markdown"]


class MarkdownSemanticsTest(unittest.TestCase):
    def test_indented_code_is_not_rewritten(self):
        source = '    x = 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1\n\tprint("a long code line")\n'
        self.assertEqual(FORMAT(source, 20, "\n"), source)

    def test_raw_preformatted_html_is_not_rewritten(self):
        source = '<pre>first  line with meaningful spaces\nsecond  line with meaningful spaces</pre>\n'
        self.assertEqual(FORMAT(source, 20, "\n"), source)

    def test_inline_code_is_an_indivisible_token(self):
        source = 'Words before `a  b  c  d  e` and after.\n'
        expected = 'Words before\n`a  b  c  d  e` and\nafter.\n'
        self.assertEqual(FORMAT(source, 20, "\n"), expected)

    def test_link_destination_and_title_are_preserved(self):
        source = 'See [the reference](https://example.test/a_(b) "a long title") for details.\n'
        expected = 'See\n[the reference](https://example.test/a_(b) "a long title")\nfor details.\n'
        self.assertEqual(FORMAT(source, 20, "\n"), expected)

    def test_blockquote_prose_wraps_with_its_marker(self):
        source = '> These words form an ordinary quoted paragraph.\n'
        expected = '> These words form\n> an ordinary quoted\n> paragraph.\n'
        self.assertEqual(FORMAT(source, 20, "\n"), expected)

    def test_longer_fence_does_not_close_on_a_shorter_fence(self):
        source = '````text\n```\na code line longer than twenty characters\n````\n'
        self.assertEqual(FORMAT(source, 20, "\n"), source)

    def test_quoted_fenced_code_is_not_rewritten(self):
        source = '> ```text\n> a code line longer than twenty characters\n> ```\n'
        self.assertEqual(FORMAT(source, 20, "\n"), source)

    def test_hard_break_suffix_is_preserved(self):
        self.assertEqual(FORMAT('Some ordinary words before a hard break.  \n', 20, "\n"),
                         'Some ordinary words\nbefore a hard break.  \n')


if __name__ == "__main__":
    unittest.main()
