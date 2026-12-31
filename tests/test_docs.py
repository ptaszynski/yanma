"""Tests of the documentation: the examples, the tables of the rules, and the
links. The examples need the complete dictionary."""
import doctest
import glob
import os
import re
import unittest

from small import HERE

from yanma import Masker, dictionary

ROOT = os.path.join(HERE, "..")
FILES = sorted(glob.glob(os.path.join(ROOT, "*.md"))
               + glob.glob(os.path.join(ROOT, "docs", "*.md")))


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Documents(unittest.TestCase):
    def folder(self):
        folder = os.environ.get("YANMA_DICTIONARY") or \
            os.path.join(dictionary.home(), dictionary.NAME)
        if not dictionary.complete(folder):
            self.skipTest("the dictionary is not here")
        return folder

    def test_python(self):
        self.folder()
        count = 0
        for path in FILES:
            # the end of a block is not a part of the expected output
            test = doctest.DocTestParser().get_doctest(
                re.sub(r"(?m)^```.*$", "", text(path)), {},
                os.path.basename(path), path, 0)
            with self.subTest(path=os.path.basename(path)):
                result = doctest.DocTestRunner(verbose=False).run(test)
                self.assertEqual(result.failed, 0)
                count += result.attempted
        self.assertGreater(count, 5)

    def test_rules(self):
        """The tables of docs/rules.md list all types with their reasons."""
        rows = re.findall(r"(?m)^\| `([A-Z_]+)` \| `(\w+)` \|.*\| ?(.*?) ?\|$",
                          text(os.path.join(ROOT, "docs", "rules.md")))
        with open(os.path.join(ROOT, "src", "yanma", "page", "texts.js"),
                  encoding="utf-8") as f:
            page = re.findall(r'"([A-Z_]+) (\w+)":', f.read())
        self.assertEqual(sorted({x[:2] for x in rows}), sorted(set(page)))
        self.assertEqual(len(page), 2 * len(rows))      # two languages
        masker = Masker(dictionary=self.folder())
        for what, reason, example in rows:
            if example:
                with self.subTest(what=what, reason=reason):
                    self.assertIn((what, reason), [
                        x[2:] for x in masker.spans(example.strip("`"))])

    def test_links(self):
        """Links to files and headings of this repository."""
        for path in FILES:
            for link in re.findall(r"""(?:\]\(|src=")([^)"\s]+)[)"]""",
                                   text(path)):
                if re.match("[a-z]+:", link):
                    continue
                name, _, part = link.partition("#")
                target = os.path.normpath(os.path.join(
                    os.path.dirname(path), name)) if name else path
                with self.subTest(path=os.path.basename(path), link=link):
                    self.assertTrue(os.path.exists(target))
                    if part:
                        heads = re.findall(r"(?m)^#+ (.*)$", text(target))
                        self.assertIn(part, [
                            re.sub(r"[^\w -]", "", x.lower()).replace(" ", "-")
                            for x in heads])


if __name__ == "__main__":
    unittest.main()
