"""Tests of both steps together (masker.py)."""
import random
import unittest

from small import ADDRESS, NAME, PUBLIC, USER, Base

import yanma
from yanma import TYPES, Masker

U, E, T, B = "[[URL]]", "[[EMAIL]]", "[[TEL]]", "[[BANK_ACCOUNT]]"


class Both(Base):
    def masker(self, **more):
        return Masker(dictionary=self.dic, persons=self.public, **more)

    def test_all_types(self):
        text = ("田中さんと鈴木首相の本\nhttp://example.com/本 user@example.com\n"
                "TEL 03-0000-0000 @taro_01\n千代田区丸の内9-9-9\n普通預金 口座番号 0000000")
        want = (NAME + "さんと" + PUBLIC + "首相の本\n" + U + "本 " + E + "\n"
                "TEL " + T + " @" + USER + "\n千代田区" + ADDRESS +
                "\n普通預金 口座番号 " + B)
        m = self.masker(near=0)
        spans = m.spans(text)
        self.assertEqual({x.type for x in spans}, set(TYPES))
        self.assertEqual(spans, sorted(spans))
        self.assertEqual(m.mask(text), want)
        self.assertEqual([text[x.start:x.end] for x in spans
                          if x.type in ("EMAIL", "TEL", "USER")],
                         ["user@example.com", "03-0000-0000", "taro_01"])

    def test_positions(self):
        """The passages of both steps are positions in the original text, and
        everything outside of them stays."""
        r = random.Random(4)
        words = ["田中", "太郎", "花子", "さん", "は", "の", "です", "。", " ", "　",
                 "http://example.com/a", "user@example.com", "03-0000-0000",
                 "@taro_01", "千代田区丸の内9-9-9", "ﾀﾛｳ", "ﾌﾞ", "😀", "𠮷田", "\r",
                 "\u200b", "[[URL]]", "]]", "[[", "\t", "１２３"]
        m = self.masker(near=0)
        text = "\n".join("".join(r.choices(words, k=r.randint(0, 12)))
                         for _ in range(1500))
        spans = m.spans(text)
        self.assertGreater(len({x.type for x in spans}), 4)
        out, pos = [], 0
        for s, e, what, reason in spans:
            self.assertLessEqual(pos, s)
            self.assertLess(s, e)
            self.assertNotIn("\n", text[s:e])
            self.assertTrue(reason)
            out += text[pos:s], "[[%s]]" % what
            pos = e
        self.assertEqual("".join(out) + text[pos:], m.mask(text))
        # line by line the same, because near is 0
        lines = text.split("\n")
        self.assertEqual("\n".join(map(m.mask, lines)), m.mask(text))
        # the words stand between the passages of the first step
        first = [(s, e) for s, e, what, _ in spans
                 if what in ("URL", "EMAIL", "TEL")]
        for s, e, kind, p in m.words(text):
            self.assertLess(s, e)
            self.assertTrue(0 <= p <= 1 and kind)
            self.assertNotIn("\n", text[s:e])
        begin = {s for s, _ in first}
        self.assertFalse(any(begin & set(range(s + 1, e))
                             for s, e, *_ in m.words(text)))

    def test_line_ends(self):
        r"""Lines that end with \r\n have the same passages and the same words
        as lines that end with \n."""
        lines = ["田中さんと太郎", "", "user@example.com", "花子", "雨 田中", "本",
                 "http://example.com/a", "TEL 03-0000-0000", "@taro_01", "田中"]
        m = self.masker(near=0)

        def found(text):
            out = []
            for s, e, *more in m.spans(text) + m.words(text):
                begin = text.rfind("\n", 0, s) + 1
                out.append([text.count("\n", 0, s), s - begin, e - begin,
                            *more])
            return out
        text = "\r\n".join(lines)
        self.assertEqual(found(text), found("\n".join(lines)))
        self.assertEqual(found(text + "\r"), found(text))
        self.assertEqual(m.mask(text),
                         m.mask("\n".join(lines)).replace("\n", "\r\n"))

    def test_options(self):
        text = "田中さん 03-0000-0000 @taro_01"
        for more, want in (
                ({"names": False}, "田中さん " + T + " @taro_01"),
                ({"contacts": False}, NAME + "さん 03-0000-0000 @" + USER),
                ({"keep": ["PERSON"]}, "田中さん " + T + " @" + USER),
                ({"keep": "TEL"}, NAME + "さん 03-0000-0000 @" + USER),
                ({"placeholder": "＊"}, "＊さん ＊ @＊"),
                ({"placeholder": "<{}>"}, "<PERSON>さん <TEL> @<USER>"),
                ({"cut": .9999999}, "田中さん " + T + " @" + USER)):
            with self.subTest(more=more):
                self.assertEqual(self.masker(**more).mask(text), want)
        with self.assertRaisesRegex(ValueError, "unknown type NAME"):
            self.masker(keep=["NAME"])
        with self.assertRaisesRegex(ValueError, "do not support"):
            self.masker(near=300)
        with self.assertRaisesRegex(FileNotFoundError, "complete dictionary"):
            Masker(dictionary=self.dir.name)

    def test_without_names(self):
        """The first step alone works without a dictionary."""
        m = Masker(names=False)
        self.assertIsNone(m.step)
        self.assertEqual(m.words("田中さん"), [])
        self.assertEqual(m.mask("田中さん\nuser@example.com"), "田中さん\n" + E)

    def test_usual_masker(self):
        old = yanma._usual
        yanma._usual = self.masker()
        try:
            self.assertEqual(yanma.mask("田中さん"), NAME + "さん")
            self.assertEqual(yanma.spans("田中さん"),
                             [(0, 2, "PERSON", "found")])
        finally:
            yanma._usual = old

    def test_empty_texts(self):
        m = self.masker()
        for text in ("", "\n", " ", "\n\n", "。"):
            self.assertEqual(m.mask(text), text)
            self.assertEqual(m.spans(text), [])


if __name__ == "__main__":
    unittest.main()
