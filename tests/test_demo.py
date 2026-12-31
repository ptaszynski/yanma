"""The online demo has a second version of the program in JavaScript. These
tests run it with Node.js and compare it with the Python package.

With the variable YANMA_TEST_LINES, the last test compares more lines. With
YANMA_TEST_FILE, it writes the lines and their results into a file for
page.mjs.
"""
import ast
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

from small import HERE, Base

from yanma import Masker, dictionary

BUILD = os.path.join(HERE, "..", "demo", "build.py")
NODE = shutil.which("node")
ITEMS = """http://example.com/abc|www.example.co.jp|taro@example.ne.jp|さん
03-0000-0000|090-0000-0000|TEL0120-000-000|普通1234567|@taro_01|＠ｔａｒｏ|ちゃん
千代田区丸の内9-9-9|〒100-0000|1丁目2番3号| |　|首相|ー|・|メール|(株)|①|ｶﾞｯｷｰ|ﾌﾞﾗｳﾝ|ｱ
𠮷田|😀|📞|👨‍👩‍👧|𝟜|🈂|[[URL]]|[[PERSON]]|Ａ|㍻|ΑΒ|Привет|ﾞ|ﾟ|é|ß|²|々|ヶ|゛
ǅ|İ|K|ſ""".replace("\n", "|").split("|") + [
    "\t", "\r", "\x00", "\u200b", "\ufeff", "\u3099", "か\u3099", "\x85",
    "\u2028"]


def examples():
    """All texts in the tests of the rules."""
    out = []
    for name in ("test_contacts.py", "test_names.py", "test_masker.py"):
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        out += [x.value for x in ast.walk(tree) if isinstance(x, ast.Constant)
                and isinstance(x.value, str) and x.value.strip()]
    return list(dict.fromkeys(
        x.replace("\n", " ") for x in out
        if not any("\ud800" <= c <= "\udfff" for c in x) and len(x) < 1000))


def mixtures(texts, n, seed=7):
    """Random pieces of the texts with unusual characters between them."""
    r = random.Random(seed)
    for _ in range(n):
        x = ""
        for _ in range(r.randint(1, 5)):
            y = r.choice(texts)
            a = r.randrange(len(y))
            x += y[a:a + r.randint(1, 14)] + r.choice(["", *ITEMS[::3],
                                                       r.choice(ITEMS)])
        yield x


@unittest.skipIf(NODE is None, "Node.js is not installed")
class Engine(Base):
    def compare(self, folder, lines, path=None):
        m = Masker(dictionary=folder, near=0)
        with tempfile.TemporaryDirectory() as tmp:
            site, path = os.path.join(tmp, "site"), path or \
                os.path.join(tmp, "lines.jsonl")
            subprocess.run([sys.executable, BUILD, site, "--dictionary",
                            folder], check=True, stdout=subprocess.DEVNULL)
            with open(path, "w", encoding="utf-8") as f:
                for x in lines:
                    f.write(json.dumps([x, m.spans(x), m.words(x)]) + "\n")
            p = subprocess.run([NODE, os.path.join(HERE, "compare.mjs"), site,
                                path], stdout=subprocess.PIPE)
        out = p.stdout.decode()
        self.assertEqual(p.returncode, 0, out)
        got = json.loads(out.splitlines()[-1])
        self.assertEqual((got["lines"], got["wrong"]), (len(lines), 0))
        self.assertLess(got["most"], 1e-5)

    def test_small_dictionary(self):
        texts = examples()
        self.assertGreater(len(texts), 1400)
        words = "田中 鈴木 太郎 花子 まみ たなか さん ちゃん は が 本 猫 渋谷 行く".split()
        self.compare(self.dic, texts + list(mixtures(texts + words, 3000)))

    def test_complete_dictionary(self):
        folder = os.environ.get("YANMA_DICTIONARY") or \
            os.path.join(dictionary.home(), dictionary.NAME)
        if not dictionary.complete(folder):
            self.skipTest("the dictionary is not here")
        texts = examples()
        n = int(os.environ.get("YANMA_TEST_LINES") or 2000)
        self.compare(folder, texts + list(mixtures(texts, n)),
                     os.environ.get("YANMA_TEST_FILE"))


if __name__ == "__main__":
    unittest.main()
