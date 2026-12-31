"""Tests of the scripts in training/. All examples are invented.

They need the package fugashi or the program mecab-dict-index, and
python-crfsuite and scipy for some of them.
"""
import contextlib
import gzip
import importlib.util
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock
from urllib.parse import quote

import numpy as np
from small import NAME, TRAINING, Base, D, F, N, T, masked

import names_check
import names_contexts
import names_count
import names_data
import names_groups
import names_made_up
import names_rules
import names_score
import public_list
from yanma import contacts, dictionary

FORK = "fork" in __import__("multiprocessing").get_all_start_methods()


def sudachi_zips(folder, rows):
    """Files in the format of the sources of SudachiDict. A row has a word,
    its contexts, its cost and its part of speech, and may have its reading."""
    for name, part in (("small_lex", rows[::2]), ("core_lex", rows[1::2])):
        with zipfile.ZipFile(os.path.join(folder, name + ".zip"), "w") as z:
            z.writestr(name + ".csv", "".join(
                "%s,%d,%d,%d,%s,%s,*,*,%s,%s,*,A,*,*,*,*\n" % (
                    w, i, i, cost, w, pos, (*more, "ヨミ")[0], w)
                for w, i, cost, pos, *more in part))


class Dictionary(unittest.TestCase):
    """names_dictionary.py"""

    rows = [("田中", 10, 5000, "名詞,固有名詞,人名,姓", "タナカ"),
            ("田中", 11, 9000, "名詞,固有名詞,地名,一般"),
            ("Ｍａｍｉ", 12, 6000, "名詞,固有名詞,人名,名", "マミ"),
            ("本", 13, 4000, "名詞,普通名詞,一般,*"),
            ("本", 14, 4500, "名詞,普通名詞,助数詞可能,*"),
            ("つぐみ", 13, 4000, "名詞,普通名詞,一般,*"),
            ("ひばり", 13, 4000, "名詞,普通名詞,一般,*"),
            ("陽", 11, 6000, "名詞,固有名詞,人名,名", "ヨウ"),
            ("you", 13, 4000, "名詞,普通名詞,一般,*"),
            ("は", 15, 1000, "助詞,係助詞,*,*"),
            ("三", 16, 3000, "名詞,数詞,*,*"),
            ("田中角", -1, 3000, "名詞,固有名詞,人名,名"),
            ("\\u002c", 17, 2000, "補助記号,読点,*,*")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = self.tmp.name
        sudachi_zips(self.dir, self.rows)
        self.persons = os.path.join(self.dir, "persons.tsv.gz")
        with gzip.open(self.persons, "wt", encoding="utf-8") as f:
            f.write("田中\t120\t1\nmami\t0\t7\n田中太郎\t0\t0\n本\t0\t0\n"
                    "三本松太郎\t0\t0\n優斗\t0\t1\nつぐみ\t0\t3\nひばり\t0\t2\n"
                    "陽\t0\t9\n")
        self.extra = os.path.join(self.dir, "extra.tsv")
        with open(self.extra, "w", encoding="utf-8") as f:
            f.write("とーやま\tN\t9\nＭＡＭＩ\tN\t5\nまみりん\n")
        self.contexts = os.path.join(self.dir, "contexts.npz")
        n = 5981
        np.savez(self.contexts, before=np.zeros(n, np.uint16),
                 after=np.zeros(n, np.uint16),
                 add_before=np.zeros(n, np.int32),
                 add_after=np.full(n, 7, np.int32),
                 table=np.zeros((1, 1), np.int16))

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, name="dic"):
        out = os.path.join(self.dir, name)
        with contextlib.redirect_stdout(io.StringIO()):
            D.build(self.dir, out, self.persons, [self.extra], self.contexts)
        return out

    def test_words(self):
        out = self.make()
        got = {}
        with gzip.open(os.path.join(out, "words.tsv.gz"), "rt",
                       encoding="utf-8") as f:
            for line in f:
                n, w, c, *more = line.rstrip("\n").split("\t")
                if int(n) >= F.UNKNOWN:
                    got[w, c] = more
        self.assertEqual(got["田中", "S"], ["GS", "2", "120", "1"])
        self.assertEqual(got["田中", "G"], ["GS", "2", "120", "1"])
        self.assertEqual(got["mami", "M"], ["MN", "9", "0", "7"])
        self.assertEqual(got["mami", "N"], ["MN", "9", "0", "7"])
        self.assertEqual(got["本", "C"], ["CP", "", "", ""])
        self.assertEqual(got["三", "n"], ["n", "", "", ""])
        # names that the lexicon does not have
        self.assertEqual(got["優斗", "M"], ["M", "9", "0", "1"])
        self.assertEqual(got["たなか", "S"], ["S", "9", "", ""])
        self.assertEqual(got["タナカ", "K"], ["K", "9", "120", "0"])
        self.assertEqual(got["まみ", "M"], ["M", "9", "", ""])
        self.assertEqual(got["マミ", "K"], ["K", "9", "0", "7"])
        self.assertEqual(got["つぐみ", "M"], ["CM", "-1", "0", "3"])
        self.assertEqual(got["ひばり", "C"], ["C", "", "0", "2"])
        self.assertEqual(got["tanaka", "S"], ["S", "9", "120", "0"])
        self.assertEqual(got["you", "C"], ["C", "", "", ""])
        self.assertNotIn(("you", "M"), got)
        self.assertEqual(got["田中太郎", "P"], ["P", "9", "", ""])
        self.assertIn(("とーやま", "N"), got)
        self.assertIn(("まみりん", "N"), got)
        self.assertIn((",", "y"), got)
        self.assertNotIn(("田中角", "M"), got)
        self.assertNotIn(("本", "P"), got)      # an ordinary word
        with open(os.path.join(out, "about.json"),
                  encoding="utf-8") as f:
            info = json.load(f)
        self.assertEqual((info["words"], info["names"], info["full_names"],
                          info["words_added"]), (12, 10, 2, 3))

    def test_latin(self):
        """Names in Latin letters."""
        for name, want in (
                ("さとう", "sato satoh satou"), ("ゆうき", "yuki yuuki"),
                ("しょうた", "shohta shota shouta syohta syota syouta"),
                ("じゅん", "jun jyun zyun"), ("いっぺい", "ippei"),
                ("しゅん", "shun syun"), ("ふゆみ", "fuyumi huyumi"),
                ("ちゅうや", "chuuya chuya tyuuya tyuya"),
                ("ちづる", "chizuru tiduru"),
                ("ちえ", "chie tie"), ("い", ""), ("ゆ", "")):
            self.assertEqual(sorted(D.latin(name)), want.split())

    def test_cut(self):
        words = F.Words(self.make())
        for text, want in (("田中太郎は本", ["田中太郎", "は", "本"]),
                           ("とーやま,本", ["とーやま", ",", "本"]),
                           ("田中は三本", ["田中", "は", "三", "本"])):
            _, s, e, _ = words.cut(text)
            self.assertEqual([text[a:b] for a, b in zip(s, e)], want)

    def test_name_in_a_longer_name(self):
        """The full name of a known person does not cut the name of another
        person."""
        name = "名詞,固有名詞,人名,"
        sudachi_zips(self.dir, [
            ("小林", 10, 5000, name + "姓"), ("俊", 11, 7000, name + "名"),
            ("俊二", 11, 7000, name + "名"), ("二", 12, 3000, "名詞,数詞,*,*"),
            ("市橋", 10, 6000, name + "姓"), ("橋", 10, 7000, name + "姓"),
            ("達也", 11, 5000, name + "名"),
            ("市", 13, 4000, "名詞,普通名詞,一般,*"),
            ("は", 15, 1000, "助詞,係助詞,*,*")])
        with gzip.open(self.persons, "wt", encoding="utf-8") as f:
            f.write("小林俊\t0\t0\n橋達也\t0\t0\n市橋俊二\t0\t0\n")
        words = F.Words(self.make())
        for want in (["小林", "俊二", "は"], ["小林俊", "は"],
                     ["市橋", "達也", "は"], ["橋達也", "は"],
                     ["市橋俊二", "は"], ["は", "小林", "達也"]):
            text = "".join(want)
            _, s, e, _ = words.cut(text)
            self.assertEqual([text[a:b] for a, b in zip(s, e)], want)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "dic.parts")))

    def test_words_after_names(self):
        """まみっち, まみねーさん, まみちゃんち: the lexicon does not have the words
        after the name."""
        best = {("ちゃん", 4, 5, "s"): 5400, ("ちゃん", 6, 6, "s"): 9000,
                ("ちゃん", 7, 7, "J"): 100, ("たん", 4, 5, "s"): 3000}
        kinds = {"ちゃん": {"s", "J"}, "たん": {"s"}}
        D.add_after_names(best, kinds)
        self.assertEqual(best["っち", 4, 5, "s"], 6500)
        self.assertEqual(best["たん", 4, 5, "s"], 3000)
        self.assertEqual(kinds["んち"], {"s"})
        self.assertNotIn("ねーさん", kinds)         # 姉さん is missing
        self.assertFalse(F.HON & F.ROLES)
        after = {w for *_, ws in D.AFTER_NAMES for w in ws.split()}
        self.assertEqual(after - F.HON - F.ROLES, {"んち"})
        for w, n in (("さん", 1), ("ちゃんち", 1), ("姉", 2), ("っち", 2), ("本", 0)):
            self.assertIn("h=%d" % n, F.signs(w, "s", ())[0])
        noun = "名詞,普通名詞,一般,*"
        sudachi_zips(self.dir, [
            ("まみ", 10, 9000, "名詞,固有名詞,人名,名", "マミ"),
            ("みっち", 13, 5000, noun), ("ちゃん", 14, 5000, "接尾辞,名詞的,一般,*"),
            ("姉さん", 13, 6000, noun), ("ち", 13, 7000, noun),
            ("と", 15, 1000, "助詞,格助詞,*,*")])
        words = F.Words(self.make())
        for w in "っち ねーさん ちゃんち おばちゃん んち".split():
            _, s, e, _ = words.cut("まみ" + w + "と")
            self.assertEqual(list(zip(s, e)), [
                (0, 2), (2, 2 + len(w)), (2 + len(w), 3 + len(w))])

    def test_same_files(self):
        """Two processes write the same dictionary."""
        code = "import sys, names_dictionary as D; D.build(*sys.argv[1:4], " \
            "[sys.argv[4]], sys.argv[5])"
        for seed in "12":
            subprocess.run(
                [sys.executable, "-c", code, self.dir, os.path.join(
                    self.dir, seed), self.persons, self.extra, self.contexts],
                check=True, stdout=subprocess.DEVNULL, cwd=TRAINING,
                env=dict(os.environ, PYTHONHASHSEED=seed))
        for name in os.listdir(os.path.join(self.dir, "1")):
            with open(os.path.join(self.dir, "1", name), "rb") as f, \
                    open(os.path.join(self.dir, "2", name), "rb") as g:
                self.assertEqual(f.read(), g.read(), name)

    def test_both_programs(self):
        """mecab-dict-index and the package fugashi write the same files."""
        if importlib.util.find_spec("fugashi") is None:
            self.skipTest("fugashi is not installed")
        a = self.make("a")
        with mock.patch.object(D.shutil, "which", lambda x: None):
            b = self.make("b")
        for name in ("sys.dic", "matrix.bin", "char.bin", "unk.dic", "dicrc"):
            with open(os.path.join(a, name), "rb") as f, \
                    open(os.path.join(b, name), "rb") as g:
                self.assertEqual(f.read(), g.read(), name)

    def test_archive(self):
        """The same files always lead to the same archive."""
        dic = self.make()
        with open(os.path.join(dic, "weights.npz"), "wb") as f:
            f.write(b"x")
        sums = {x: D.sha256(os.path.join(dic, x)) for x in dictionary.FILES}
        a, b, to = (os.path.join(self.dir, x) for x in ("a", "b", "to"))
        out = io.StringIO()
        with mock.patch.object(dictionary, "FILES", sums), \
                mock.patch.object(dictionary, "say", lambda *x: None), \
                contextlib.redirect_stdout(out):
            D.main(["pack", dic, a])
            os.utime(os.path.join(dic, "sys.dic"), (1, 1))
            D.main(["pack", dic, b])
            dictionary.download(a, to)
        self.assertEqual(D.sha256(a), D.sha256(b))
        self.assertIn(D.sha256(a), out.getvalue())
        self.assertEqual(sorted(os.listdir(to)),
                         sorted([*sums, *dictionary.LICENSES]))
        with self.assertRaisesRegex(ValueError, "belongs to another version"):
            D.main(["pack", dic, a])

    def test_sources(self):
        """Other sources than those of the edition are refused."""
        with self.assertRaisesRegex(SystemExit, "another edition"):
            D.main(["fetch", self.dir])
        with mock.patch.object(D, "FILES", {
                x: D.sha256(os.path.join(self.dir, x)) for x in D.FILES}):
            D.main(["fetch", self.dir])

    def test_groups_of_contexts(self):
        """Rows that differ only by a constant come into one group."""
        g = np.random.default_rng(2)
        kinds = g.normal(size=(5, 200)) * 1000
        kind = g.integers(0, 5, 60)
        add = g.normal(size=60) * 500
        m = (kinds[kind] + add[:, None]).astype(np.float32)
        weight = np.ones(60)
        weight[:5] = 0
        for k in range(5):
            weight[np.flatnonzero(kind == k)[0]] = 9
        group, mean = names_contexts.groups(m, weight, np.ones(200), 5)
        self.assertEqual(group[0], 0)
        for k in range(5):
            self.assertEqual(len(set(group[kind == k])), 1)
        self.assertEqual(len(set(group)), 5)
        np.testing.assert_allclose((mean - m.mean(1)), 0, atol=0.1)


class Lists(unittest.TestCase):
    """public_list.py, with invented files in the format of Wikipedia."""

    tables = {
        "linktarget": ["(5,14,'存命人物')", "(6,14,'1960年生')",
                       "(7,14,'日本の俳優')", "(8,0,'存命人物')"],
        "categorylinks": ["(%d,'X','2020-01-01 00:00:00','','','page',%d)" % x
                          for x in ((100, 5), (100, 6), (101, 7), (102, 6),
                                    (103, 6), (104, 5), (105, 6), (106, 6))],
        "page": ["(100,0,'見本太郎_(俳優)',0,1)", "(101,0,'見本の町',0,1)",
                 "(102,0,'ジョン・ミホン',0,1)", "(103,0,'見本川花子',0,1)",
                 "(104,0,'花子_(歌手)',0,1)", "(105,0,'O\\'Mihon',0,1)",
                 "(106,0,'見本の転送',1,1)", "(107,0,'ミホタロ',1,1)",
                 "(108,0,'見本家',1,1)"],
        "redirect": ["(107,0,'見本太郎_(俳優)',NULL,NULL)",
                     "(108,0,'見本太郎_(俳優)',NULL,'家族')"],
        "page_props": ["(100,'wikibase_item','Q1',NULL)",
                       "(100,'defaultsort','みほん たろう',NULL)",
                       "(102,'defaultsort','みほん しよん',NULL)",
                       "(103,'defaultsort','みほんかわ はなこ',NULL)",
                       "(104,'defaultsort','はなこ',NULL)",
                       "(104,'wikibase_item','Q2',NULL)"]}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        for name, rows in self.tables.items():
            path = "jawiki-latest-%s.sql.gz" % name
            with gzip.open(os.path.join(self.dir, path), "wt",
                           encoding="utf-8") as f:
                f.write("INSERT INTO `%s` VALUES\n" % name +
                        ",\n".join(rows) + ";\n")
        sudachi_zips(self.dir, [
            ("見本", 1, 1, "名詞,固有名詞,人名,姓"), ("見本川", 1, 1, "名詞,固有名詞,人名,姓"),
            ("太郎", 1, 1, "名詞,固有名詞,人名,名"), ("花子", 1, 1, "名詞,固有名詞,人名,名"),
            ("川花子", 1, 1, "名詞,固有名詞,人名,名")])

    def tearDown(self):
        self.tmp.cleanup()

    def test_persons(self):
        got = public_list.persons(self.dir)
        self.assertEqual(got, {
            "見本太郎 (俳優)": (["ミホタロ"], "Q1", "みほん たろう"),
            "ジョン・ミホン": ([], "", "みほん しよん"),
            "見本川花子": ([], "", "みほんかわ はなこ"),
            "花子 (歌手)": ([], "Q2", "はなこ"),
            "O'Mihon": ([], "", "")})

    def test_names(self):
        public = os.path.join(self.dir, "public.txt.gz")
        with gzip.open(public, "wt", encoding="utf-8") as f:
            f.write("ヨン様\nＪｏｈｎＭｉｈｏｎ\n")
        out = os.path.join(self.dir, "persons.tsv.gz")
        with contextlib.redirect_stdout(io.StringIO()):
            public_list.main(["names", self.dir, self.dir, "--public", public,
                              "--out", out])
        parts, full = D.persons(out)
        # 見本川花子 is divided where its sort key ends the family name
        self.assertEqual(parts, {
            "見本": (1, 0), "見本川": (1, 0), "太郎": (0, 1), "花子": (0, 1),
            "ジョン": (0, 1), "ミホン": (1, 0)})
        self.assertEqual(sorted(full), sorted([
            "見本太郎", "ミホタロ", "ジョン・ミホン", "見本川花子", "花子", "o'mihon",
            "ヨン様", "johnmihon"]))

    def test_public_persons(self):
        names = os.path.join(self.dir, "ordinary")
        os.mkdir(names)
        with open(os.path.join(names, "first_name_woman.csv"), "w",
                  encoding="utf-8") as f:
            f.write("花子,Hanako,はなこ\n")
        with open(os.path.join(self.dir, "wikidata.json"), "w",
                  encoding="utf-8") as f:
            f.write('{"Q1": ["見本太郎", "見本のたろちゃん"]}')
        with gzip.open(os.path.join(self.dir, "ja-2009061403.txt.gz"), "wt",
                       encoding="utf-8") as f:
            for title, n in (("見本太郎_(俳優)", 30), ("ミホタロ", 60),
                             ("花子_(歌手)", 500), ("見本川花子", 7),
                             ("ジョン・ミホン", 90), ("別の記事", 900)):
                f.write("ja %s %d 1000\n" % (quote(title), n))
        out = os.path.join(self.dir, "public_persons.txt.gz")
        with contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(public_list, "MORE", ["信長"]):
            public_list.main(["build", self.dir, names, "--out", out])
        with gzip.open(out, "rt", encoding="utf-8") as f:
            got = f.read().split()
        # 花子 is an ordinary first name, and 見本川花子 was read only 7 times
        self.assertEqual(sorted(got), sorted([
            "見本太郎", "見本のたろちゃん", "ジョンミホン", "ミホン", "信長"]))


@unittest.skipUnless(FORK, "needs Linux or macOS")
class Corpus(Base):
    """names_count.py."""

    def test_counts_and_nicknames(self):
        r = random.Random(4)
        lines = ["まみちゃんと行く", "まみさんは", "まみは来た", "本は本です", "天気です",
                 "今日は雨"] * 40
        for name in ("やまぴー", "ミキティ", "ゆっきー"):
            lines += [r.choice(["", "今日は", "昨日は"]) + name +
                      r.choice(["さん", "ちゃん"]) + "と行く" for _ in range(60)]
        # 今日は stands before many names that also occur without it
        lines += [a + x + "さんと" for x in
                  ("花子", "太郎", "鈴木", "佐藤", "田中")
                  for a in ("今日は", "昨日は", "")] * 4
        r.shuffle(lines)
        # a nickname that stands in one or two blocks only, as in one blog,
        # and words that are not one name
        lines += ["ポコニャンさんと行く"] * 30
        lines += ["本の本さんと行く"] * 30
        path = os.path.join(self.dir.name, "corpus.txt.gz")
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        out = os.path.join(self.dir.name, "counts.tsv.gz")
        nick = os.path.join(self.dir.name, "nicknames.tsv")
        results = []
        for jobs in "12":
            with contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(names_count, "SIZE", 500):
                names_count.main([path, "--dic", self.dic, "--out", out,
                                  "--nicknames", nick, "--jobs", jobs])
            with gzip.open(out, "rt", encoding="utf-8") as f, \
                    open(nick, encoding="utf-8") as g:
                results.append((f.read(), g.read()))
        self.assertEqual(results[0], results[1])
        got = {tuple(x.split("\t")[1:3]): x.split("\t")[3:]
               for x in results[0][0].splitlines()}
        self.assertEqual(got["まみ", "M"][:3], ["120", "80", "40,40,0,0,0"])
        self.assertEqual(got["本", "C"][:3], ["140", "30", "30,0,0,0,0"])
        # まみ stands where names stand, more often than 本
        self.assertGreater(float(got["まみ", "M"][4]),
                           float(got["本", "C"][4]) + 0.5)
        names = [x.split("\t")[0] for x in results[0][1].splitlines()]
        self.assertEqual(sorted(names), ["やまぴー", "ゆっきー", "ミキティ"])
        with contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(names_count, "SIZE", 500):
            names_count.main([path, "--dic", self.dic, "--out", out,
                              "--nicknames", nick, "--places", "1"])
        with open(nick, encoding="utf-8") as f:
            names = [x.split("\t")[0] for x in f]
        self.assertEqual(sorted(names), ["やまぴー", "ゆっきー", "ポコニャン",
                                         "ミキティ"])
        # the signs that the training computes from the counts
        signs = T.Table(self.dic, out)
        n = signs.word.index("まみ")
        self.assertIn("r=7", signs.about(n))
        self.assertIn("n=0", signs.about(signs.word.index("渋谷")))


@unittest.skipUnless(FORK, "needs Linux or macOS")
@unittest.skipIf(importlib.util.find_spec("pycrfsuite") is None,
                 "python-crfsuite is not installed")
class Training(Base):
    """names_train.py."""

    def test_training(self):
        r = random.Random(12)
        rows = []
        for i in range(400):
            name = r.choice(["田中", "鈴木", "佐藤", "まみ", "花子", "ミキティ", "タロウ"])
            a = r.choice(["", "今日は", "昨日の", "本と"])
            b = r.choice(["さんと行く", "ちゃんは来た", "くんの本", "は来た"])
            rows.append({"text": a + name + b, "ents": [
                [len(a), len(a) + len(name), "PERSON"]]})
            rows.append({"text": r.choice(["今日は", "渋谷の"]) + r.choice(
                ["雨です", "天気は本", "猫と本%d" % i, "カレーです"]), "ents": []})
        gold = os.path.join(self.dir.name, "gold.jsonl")
        with open(gold, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in rows)
        out, log = (os.path.join(self.dir.name, x)
                    for x in ("trained.npz", "log.json"))
        with contextlib.redirect_stdout(io.StringIO()):
            T.main([gold, "--dic", self.dic, "--folds", "3", "--jobs", "2",
                    "--out", out, "--log", log, "--test", gold])
        with open(log, encoding="utf-8") as f:
            x = json.load(f)
        self.assertGreater(x["cuts"]["0.5"]["gold.jsonl"]["f1"], 0.95)
        self.assertGreater(x["gold.jsonl"]["f1"], 0.97)
        finder = F.Finder(self.dic, out)
        self.assertEqual(finder.find_lines(["鈴木さんの猫", "猫の天気"]),
                         [[(0, 2)], []])
        self.assertEqual(finder.head["cut"], 0.4)
        self.assertNotIn("near", finder.head)

        # with the lines around the sentences: a word is a name when it is
        # one in the next line
        rows = [dict(x, line=10 * i) for i, x in enumerate(rows)]
        context = os.path.join(self.dir.name, "context.jsonl")
        with open(context, "w", encoding="utf-8") as f:
            for i, x in enumerate(rows):
                word = r.choice(["ボボ", "ミミ", "カカ", "ソソ"])
                named = i % 2 == 0
                a, b = ("今日は", "さんと行く") if i % 4 == 2 else \
                    ("", r.choice(["は来た", "と本", "の猫です"]))
                x["text"] = a + word + b + str(i)
                x["ents"] = [[len(a), len(a) + 2, "PERSON"]] if named else []
                f.write(json.dumps({
                    "line": 10 * i, "after": ["今日は" + word + "さんと行く"]
                    if named else ["今日は雨です"], "before": ["雨"]}) + "\n")
        with open(gold, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in rows)
        with contextlib.redirect_stdout(io.StringIO()):
            T.main([gold, "--dic", self.dic, "--folds", "3", "--jobs", "2",
                    "--out", out, "--log", log, "--context", context,
                    "--near", "2"])
        with open(log, encoding="utf-8") as f:
            x = json.load(f)["near"]
        self.assertEqual(x["lines"], 2)
        self.assertGreater(x["cuts"]["0.5"]["gold.jsonl"]["f1"], 0.9)
        self.assertGreaterEqual(x["passages"], 750)
        head = F.read_head(self._with_weights(out))["near"]
        self.assertEqual((head["lines"], len(head["weights"])),
                         (2, len(N.NEARBY)))
        step = N.NameStep(self._with_weights(out), self.public)
        self.assertEqual((step.near, step.cut), (2, head["cut"]))
        self.assertEqual(masked(step, "ミミと本\n今日はミミさんと行く"),
                         NAME + "と本\n今日は" + NAME + "さんと行く")
        self.assertEqual(masked(step, "ミミと本\n今日は雨です"),
                         "ミミと本\n今日は雨です")
        self.assertEqual(N.NameStep(self._with_weights(out), self.public,
                                    near=0).cut, 0.4)
        with self.assertRaisesRegex(ValueError, "do not support"):
            N.NameStep(self.dic, self.public, near=5)
        with self.assertRaisesRegex(ValueError, "can only be 2"):
            N.NameStep(self._with_weights(out), self.public, near=5)

        # the score with the lines around, and the names that were found
        out2 = io.StringIO()
        found = os.path.join(self.dir.name, "found.jsonl")
        with contextlib.redirect_stdout(out2):
            names_score.main([gold, "--dic", self._with_weights(out),
                              "--context", context, "--samples", "0",
                              "--found", found])
        x = json.loads(out2.getvalue().split(" ", 2)[2])
        self.assertGreater(x["f1"], 0.9)
        with open(found, encoding="utf-8") as f:
            x = [json.loads(line) for line in f]
        self.assertEqual(len(x), len(rows))
        self.assertGreater(sum([z[:2] for z in y["ents"]] == y["found"]
                               for y in x), .9 * len(x))

        # what the lines nearby change in a sample
        sample = os.path.join(self.dir.name, "sample.jsonl")
        with open(sample, "w", encoding="utf-8") as f:
            for lines in ["ミミと本", "今日はミミさんと行く"], ["カカと本"]:
                f.write(json.dumps({"line": 0, "lines": lines}) + "\n")
        checks, printed = os.path.join(self.dir.name, "checks"), io.StringIO()
        with contextlib.redirect_stdout(printed):
            names_check.main(["near", sample, "--dic", self._with_weights(out),
                              "--out", checks])
        self.assertEqual(json.loads(printed.getvalue()),
                         {"in_both": 1, "new": 1})
        with open(os.path.join(checks, "new.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "0\t【ミミ】と本\n")

        # a second round with lines without labels
        blocks, held = (os.path.join(self.dir.name, x)
                        for x in ("blocks.jsonl", "held.jsonl"))
        with open(blocks, "w", encoding="utf-8") as f:
            for i in range(60):
                word = r.choice(["ボボ", "ミミ", "カカ", "ソソ"])
                f.write(json.dumps({"line": 50 * i, "lines": [
                    "今日は%sさんと行く%d" % (word, i), "%sと本%d" % (word, i),
                    "雨", "昨日の雨%d" % i, "", "天気は本%d" % i]}) + "\n")
        with contextlib.redirect_stdout(io.StringIO()):
            T.main([gold, "--dic", self.dic, "--folds", "3", "--jobs", "2",
                    "--out", out, "--log", log, "--context", context,
                    "--near", "2", "--blocks", blocks, "--sizes", "50", "30",
                    "10", "--held", held, "--swap", "--introduce", "20"])
        with open(log, encoding="utf-8") as f:
            x = json.load(f)
        for y in x["near"], x["first_round"]["near"]:
            self.assertGreater(y["cuts"]["0.5"]["gold.jsonl"]["f1"], 0.9)
        x = x["sentences_without_labels"]
        self.assertEqual(sorted(x), ["changed", "names", "none"])
        self.assertGreater(x["changed"]["found"] + x["names"]["found"], 60)
        self.assertLessEqual(x["changed"]["used"], 50)
        with open(held, encoding="utf-8") as f:
            x = [json.loads(line) for line in f]
        self.assertEqual(len(x), len(rows))
        self.assertGreater(sum([list(z[:2]) for z in y["ents"]] == y["found"]
                               for y in x), .9 * len(x))

    def test_copies_with_other_names(self):
        """The copies of sentences for --swap. In the small dictionary, only
        田中 is a family name of known persons and only 太郎 a first name."""
        rows = [{"text": a, "ents": [[a.index(w), a.index(w) + len(w), c]
                                     for w, c in e]}
                for a, e in (
                    ("Ａ 鈴木さんと花子ちゃん", [("鈴木", "PERSON"), ("花子", "NAME")]),
                    ("猫と行く", []), ("佐藤まみです", [("佐藤まみ", "PUBLIC")]),
                    ("たなかちゃんと", [("たなか", "PERSON")]),
                    ("マリー・フォードの本", [("マリー・フォード", "PERSON")]),
                    ("花子の猫はタマ", [("花子", "CHARACTER")]))]
        table = T.Table(self.dic)
        data = T.Sentences(rows, F.Words(self.dic), table)
        new = T.with_other_names(data, table)
        self.assertEqual(new[:len(rows)], rows)
        self.assertEqual(
            [(r["of"], r["text"], [r["text"][s:e] for s, e, _ in r["ents"]])
             for r in new[len(rows):]],
            [(0, "Ａ 田中さんと太郎ちゃん", ["田中", "太郎"]),
             (2, "田中太郎です", ["田中太郎"]), (3, "太郎ちゃんと", ["太郎"])])
        self.assertEqual(new[len(rows)]["ents"][1][2], "NAME")

    def test_other_names(self):
        """The copy of a sentence with other names has the right positions."""
        class Table:
            word = ["", "田中", "鈴木", "花子", "太郎", "ハナコ", "タロウ", "はなこ", "たろう",
                    "ジョン"]
            kind = ["Uy"] + list("SSMMKKMMK")
            more = [None] + [("", "", str(a), str(b)) for a, b in (
                (9, 0), (4, 0), (0, 9), (0, 4), (0, 4), (0, 1), (0, 1),
                (0, 1), (0, 50))]
        other = T.OtherNames(Table)
        # ジョン has no Japanese form in hiragana, so it is not drawn
        self.assertEqual(sorted(other.lists[1]["k"][0]), ["タロウ", "ハナコ"])
        seen = set()
        for _ in range(300):
            x = other.swap({"text": "昨日田中さんとリカちゃん、山田太郎の本", "ents": [
                [2, 4, "PERSON"], [7, 9, "PERSON"], [9, 12, "CHARACTER"],
                [13, 17, "PUBLIC"]], "id": 7},
                [(0, 2, "D"), (2, 4, "S"), (4, 6, "s"), (7, 9, "K"),
                 (13, 15, "S"), (15, 17, "M")])
            t = x["text"]
            a, b, c, d = [t[s:e] for s, e, _ in x["ents"]]
            self.assertEqual(t, "昨日%sさんと%s%s、%sの本" % (a, b, c, d))
            self.assertEqual(c, "ちゃん")
            self.assertIn(a, ("田中", "鈴木"))
            self.assertNotEqual(b, "ジョン")
            self.assertTrue(d.startswith(("田中", "鈴木")), d)
            self.assertEqual(x["id"], 7)
            seen.add(b)
        self.assertTrue({"花子", "はなこ", "ハナコ", "hanako"} <= seen, seen)
        self.assertIsNone(other.swap({"text": "田中田中", "ents": [
            [0, 3, "PERSON"], [2, 4, "PERSON"]]}, []))

    def test_introductions(self):
        """Made-up greetings, half of them with a name."""
        rows = [{"text": "今日は猫と本", "ents": []},
                {"text": "渋谷でカレーと田中さん", "ents": [[7, 9, "PERSON"]]}]
        table = T.Table(self.dic)
        for n in range(len(table.word)):    # the small one has no persons
            if table.more[n] and table.kind[n] in "SM":
                table.more[n] = table.more[n][:2] + (
                    str(5 * (table.kind[n] == "S")),
                    str(5 * (table.kind[n] == "M")))
        data = T.Sentences(rows, F.Words(self.dic), table)
        x = T.introductions(data, table, 120)
        self.assertEqual(len(x), 240)
        with_name, without = x[1::2], x[::2]
        for y in with_name:
            (s, e, c), = y["ents"]
            self.assertEqual(c, "PERSON")
            self.assertGreaterEqual(e - s, 1)
            self.assertNotIn("%", y["text"])
        for y in without:
            self.assertEqual(y["ents"], [])
            self.assertNotIn("田中", y["text"])
            self.assertIn(y["of"], (0, 1))
        self.assertEqual(len({y["text"].replace(y["text"][
            y["ents"][0][0]:y["ents"][0][1]], "%") for y in with_name}),
            len(T.GIVEN.replace("\n", "|").split("|")))
        self.assertEqual(T.introductions(data, table, 0), [])

    def test_lines_without_labels(self):
        """Which lines the second round uses, and with which names."""
        def find(text, cut=None, low=None):
            at = [m.span() for m in re.finditer("まみ|たろ|じろ", text)]
            share = [{"さ": .9, "は": .5, "と": .3}.get(text[e:e + 1], .05)
                     for _, e in at]
            a = np.array(at, np.int64).reshape(-1, 2)
            return a[:, 0], a[:, 1], np.array(share), np.array(share) >= .4
        finder = F.Finder(self.dic)
        finder.find = find
        weights = np.zeros(len(N.NEARBY))
        weights[[N.NEARBY.index(k) for k in ("own", "best")]] = 1
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "blocks.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                for x in (["まみさんと本", "まみは来た", "まみは来た", "雨の日です"],
                          ["まみは来なかった", "たろが来ました"],
                          ["じろさんとたろは本", "短い"], ["たろさんの家", "じろの家です"]):
                    f.write(json.dumps({"line": 0, "lines": x}) + "\n")
            rows, counts = T.second_text(
                finder, {"lines": 3, "weights": weights}, path, (9, 9, 9),
                batch=3)
        got = {k: sorted((x["text"], [tuple(y[:2]) for y in x["ents"]])
                         for x in rows if x["file"] == k) for k in T.KINDS}
        # まみは is sure only because of まみさん in the same block. たろは and まみは
        # in the other blocks stay unsure.
        self.assertEqual(got["changed"], [("まみは来た", [(0, 2)])])
        self.assertEqual(got["names"], [("たろさんの家", [(0, 2)]),
                                        ("まみさんと本", [(0, 2)])])
        self.assertEqual(counts[:2], [1, 2])
        self.assertLessEqual(counts[2], 3)

    def _with_weights(self, path):
        """The small dictionary with other weights."""
        new = os.path.join(self.dir.name, "other")
        if not os.path.exists(new):
            shutil.copytree(self.dic, new)
        shutil.copy(path, os.path.join(new, "weights.npz"))
        return new


class Scores(unittest.TestCase):
    """The values of names_score.py for examples that were counted by hand."""

    rows = [
        # found completely, with a form of address in the label
        {"text": "田中さんと行く", "ents": [(0, 4, "PERSON")], "stratum": "cue"},
        # a part of a public name, and one name that is missed
        {"text": "織田信長と花子", "ents": [(0, 4, "PUBLIC"), (5, 7, "PERSON")],
         "stratum": "cue"},
        # a wrong name, and one in a place that does not count
        {"text": "今日は太郎丸だ", "ents": [(3, 6, "UNCLEAR")],
         "stratum": "quiet"},
        # the name of a pet, not found: left out of the scores
        {"text": "ポチが来た", "ents": [(0, 2, "ANIMAL")], "stratum": "quiet"}]
    found = [[(0, 2)], [(0, 2)], [(0, 2), (3, 5)], []]

    def test_scores(self):
        x = names_score.score(self.rows, self.found)
        self.assertEqual((x["names"], x["marked"]), (3, 3))
        self.assertEqual(x["precision"], round(1 / 3, 4))
        self.assertEqual(x["recall"], round(1 / 3, 4))
        self.assertEqual(x["hidden"], round(1 / 3, 4))
        self.assertEqual(x["partly"], round(2 / 3, 4))
        self.assertEqual(x["hidden_private"], 0.5)
        self.assertEqual(x["hidden_public"], 0)
        self.assertEqual(x["wrong_share"], round(1 / 3, 4))

    def test_weights(self):
        """Sentences with a cue are 10% of the corpus and 50% of the labels."""
        w = names_score.stratum_weights(self.rows, 0.1)
        self.assertEqual([round(x, 6) for x in w], [0.2, 0.2, 1.8, 1.8])
        x = names_score.score(self.rows, self.found, w)
        self.assertEqual(x["precision"], round(0.2 / (0.2 + 0.2 + 1.8), 4))
        self.assertEqual(x["recall"], round(0.2 / 0.6, 4))

    def test_intervals(self):
        x = names_score.score(self.rows * 50, self.found * 50, None, 200)
        for k, (a, b) in x["intervals"].items():
            self.assertTrue(a <= x[k] <= b, (k, a, x[k], b))
        self.assertLess(x["intervals"]["recall"][0], x["recall"] - 0.02)
        self.assertGreater(x["intervals"]["recall"][0], x["recall"] - 0.2)

    def test_table(self):
        x = {"precision": .5, "recall": .25, "f1": 1 / 3, "hidden": .3,
             "wrong_share": .1, "intervals": {"f1": [.2, .456]}}
        with tempfile.TemporaryDirectory() as tmp:
            one, two = (os.path.join(tmp, k) for k in ("1.json", "2.json"))
            with open(one, "w", encoding="utf-8") as f:
                json.dump({"scores": {"0.3": x}}, f)
            with open(two, "w", encoding="utf-8") as f:
                json.dump({"tools": {"mecab": x, "spacy": x}}, f)
            lines = names_score.table(["This tool=" + one, two]).split("\n")
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[2], "| This tool | 50.0 | 25.0 | "
                         "33.3 (20.0 to 45.6) | 30.0 | 10.0 |")
        self.assertTrue(lines[4].startswith("| spacy | 50.0 |"))

    def test_lines_around(self):
        rows = [{"line": 3, "text": "一二"}, {"line": 9, "text": "三"},
                {"line": 3, "text": "四"}]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "context.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                for r in ({"line": 9, "before": ["あ", "い"], "after": []},
                          {"line": 5, "before": [], "after": []},
                          {"line": 3, "before": [], "after": ["う"]}):
                    f.write(json.dumps(r) + "\n")
            got = list(names_score.with_context(rows, path, 2, 2))
            self.assertEqual([x[:2] for x in got], [
                ([1, 0], "あ\nい\n三\n\n\n一二\nう\n\n\n"),
                ([2], "四\nう\n\n\n")])
            with self.assertRaisesRegex(ValueError, "1 sentences are not"):
                list(names_score.with_context(
                    rows + [{"line": 4, "text": "x"}], path, 2))
        at, text, begin = got[0]
        self.assertEqual([text[i] for i in begin], ["三", "一"])
        # passages in あ, in 三, from 二, and in う
        start = np.array([0, 4, 9, 11])
        self.assertEqual([x.tolist() for x in names_score.in_sentences(
            rows, at, begin, start, start + 1)],
            [[1, 2], [1, 0], [0, 1], [1, 2]])
        at, text, begin = next(names_score.with_context(rows))
        self.assertEqual((at, text, begin.tolist()),
                         ([0, 1, 2], "一二\n三\n四\n", [0, 3, 5]))


class Labels(unittest.TestCase):
    """names_data.py: labels without text."""

    def test_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            corpus, far, out = (os.path.join(tmp, x) for x in (
                "corpus.txt", "far.jsonl", "blocks.jsonl"))
            with open(corpus, "w", encoding="utf-8") as f:
                f.writelines("Zeile %d a@example.com\n" % i
                             for i in range(100000))
            with open(far, "w", encoding="utf-8") as f:
                f.write('{"line": 50010}\n')
            with contextlib.redirect_stdout(io.StringIO()):
                names_data.main([
                    "blocks", corpus, "--far", far, "--away", "2000",
                    "--lines", "100", "--share", "0.5", "--out", out])
            with open(out, encoding="utf-8") as f:
                x = [json.loads(line) for line in f]
        self.assertTrue(400 < len(x) < 550, len(x))
        for y in x:
            n = y["line"]
            self.assertEqual(n % 100, 0)
            self.assertEqual(len(y["lines"]), 100)
            self.assertEqual(y["lines"][7], "Zeile %d [[EMAIL]]" % (n + 7))
            self.assertFalse(48000 < n + 100 and n < 52000, n)

    def test_label_file(self):
        """The positions of the labels as a label file, and back."""
        rows = [{"id": 3, "text": "田中と田中さん、猫の田中", "ents": [
                    [3, 5, "PERSON"], [10, 12, "ANIMAL"]]},
                {"id": 5, "text": "雨", "ents": []},
                {"id": 9, "text": "花子", "ents": [[0, 2, "PUBLIC"]]}]
        with tempfile.TemporaryDirectory() as tmp:
            gold, out = (os.path.join(tmp, x) for x in ("g.jsonl", "g.txt"))

            def write():
                with open(gold, "w", encoding="utf-8") as f:
                    f.writelines(json.dumps(r) + "\n" for r in rows)
            write()
            with contextlib.redirect_stdout(io.StringIO()):
                names_data.main(["labels", gold, "--out", out])
            with open(out, encoding="utf-8") as f:
                self.assertEqual(f.read(), "3\tP 田中#2\tT 田中#3\n9\tF 花子#1\n")
            rows[1]["text"], rows[1]["ents"] = "あ;い", [[0, 3, "PERSON"]]
            write()
            with self.assertRaisesRegex(SystemExit, "sentence 5"):
                names_data.main(["labels", gold, "--out", out])

    def test_blocks_for_the_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "b.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                for x in (["一", "二"], ["三"], ["四"]):
                    f.write(json.dumps({"line": 0, "lines": x}) + "\n")
            got = list(names_check.pieces(path, 2 * names_check.APART + 1))
        gap = "\n" * names_check.APART
        self.assertEqual(got, ["一\n二\n" + gap + "三\n" + gap, "四\n" + gap])

    def test_positions_and_back(self):
        r = random.Random(2)
        lines = ["今日は%sさんと%d http://example.com/%d" % (
            r.choice(["田中", "まみ"]), i, i) for i in range(3000)]
        with tempfile.TemporaryDirectory() as tmp:
            def path(x):
                return os.path.join(tmp, x)
            with open(path("corpus.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            for name in "ab":
                with open(path(name + ".jsonl"), "w", encoding="utf-8") as f:
                    for k, i in enumerate(r.sample(range(3000), 30)):
                        f.write(json.dumps({
                            "id": k, "line": i, "stratum": "cue",
                            "text": contacts.mask(lines[i]),
                            "ents": [[3, 5, "PERSON"]]},
                            ensure_ascii=False) + "\n")
            with contextlib.redirect_stdout(io.StringIO()):
                names_data.main(["positions", path("a.jsonl"),
                                 path("b.jsonl"), "--out", path("p.jsonl")])
                done = names_data.main([
                    "restore", path("p.jsonl"), path("corpus.txt"), "--out",
                    path("back")])
            self.assertEqual(done, 0)
            with open(path("p.jsonl"), encoding="utf-8") as f:
                text = f.read()
            self.assertTrue(text.isascii())
            self.assertNotIn("URL", text)
            for name in "ab":
                with open(path(name + ".jsonl"), encoding="utf-8") as f, \
                        open(path("back/" + name + ".jsonl"),
                             encoding="utf-8") as g:
                    self.assertEqual(f.read(), g.read())


class Samples(Base):
    """names_data.py: the samples for the labels, and the lines around them;
    names_check.py: reading a sample."""

    def test_samples(self):
        r = random.Random(6)
        lines = ["%s%d番 http://example.com/%d" % (r.choice([
            "田中さんと", "まみちゃんの", "本は", "雨の日"]), i, i) for i in range(20000)]
        folder = tempfile.mkdtemp(dir=self.dir.name)
        corpus = os.path.join(folder, "corpus.txt.gz")
        with gzip.open(corpus, "wb") as f:
            f.write("".join(x + r.choice(["\n", "\r\n"])
                            for x in lines).encode("utf-8"))

        def run(*args):
            with contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(names_data, "mecab_person",
                                      lambda texts, dic: ["田中" in t
                                                          for t in texts]):
                names_data.main(list(args))
        run("sample", corpus, "--out", folder, "--test", "50", "--test-cue",
            "30", "--train", "60", "--pool-share", "0.05", "--share", ".1",
            "--blocks", "0.05")
        rows = {k: names_data.read_rows(os.path.join(folder, k + ".jsonl"))
                for k in ("test", "test_cue", "train")}
        self.assertEqual({k: len(x) for k, x in rows.items()},
                         {"test": 50, "test_cue": 30, "train": 60})
        self.assertEqual({x["stratum"] for x in rows["test_cue"]}, {"cue"})
        self.assertEqual(sum(x["stratum"] == "quiet" for x in rows["train"]),
                         24)
        chosen = [x for v in rows.values() for x in v]
        for x in chosen:
            self.assertEqual(x["text"], contacts.mask(lines[x["line"]]))
            self.assertIn("[[URL]]", x["text"])
        self.assertEqual(len({x["line"] for x in chosen}), 140)
        with gzip.open(os.path.join(folder, "subset.txt.gz"), "rt",
                       encoding="utf-8") as f:
            subset = f.read().split("\n")
        self.assertTrue(1700 < len(subset) < 2300, len(subset))
        self.assertFalse({x["text"] for x in rows["test"]} & set(subset))

        out = os.path.join(folder, "context.jsonl")
        run("context", corpus, os.path.join(folder, "test.jsonl"), "--around",
            "3", "--unchanged", "--out", out)
        for x in names_data.read_rows(out):
            n = x["line"]
            self.assertEqual(x["before"] + [lines[n]] + x["after"],
                             lines[max(0, n - 3):n + 4])

        # what is replaced in a sample
        text = os.path.join(folder, "text.txt.gz")
        with gzip.open(text, "wt", encoding="utf-8") as f:
            f.write("\n".join(contacts.mask(x) + " @taro_01"
                              for x in lines[:3000]) + "\n")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            names_check.main(["run", text, "--dic", self.dic, "--out", folder,
                              "--size", "20"])
            names_check.main(["at", text, "--out", out])
            names_check.main(["explain", "田中さんと本", "--dic", self.dic])
        with open(os.path.join(folder, "PERSON_found.txt"),
                  encoding="utf-8") as f:
            found = f.read().splitlines()
        self.assertEqual(len(found), 20)
        self.assertTrue(all(re.search("【(田中|まみ)】", x) for x in found))
        with open(out, encoding="utf-8") as f:
            self.assertEqual(f.read(), "3000\t3000\ttaro_01\n")
        self.assertRegex(printed.getvalue(), "\n田中\tS\t[01][.][0-9]+\t")

    @unittest.skipUnless(FORK, "needs Linux or macOS")
    def test_groups_of_words(self):
        """Words with the same neighbors come into the same group."""
        r = random.Random(3)
        names = "田中 鈴木 佐藤 まみ".split()
        things = "本 猫 天気 雨".split()
        text = os.path.join(self.dir.name, "text.txt")
        with open(text, "w", encoding="utf-8") as f:
            for _ in range(2000):
                f.write("%sさんと%sが来た\n昨日の%sは%s\n" % (
                    r.choice(names), r.choice(names), r.choice(things),
                    r.choice(things)))
        out = os.path.join(self.dir.name, "groups.tsv.gz")
        with contextlib.redirect_stdout(io.StringIO()):
            names_groups.main([text, "--dic", self.dic, "--out", out, "--size",
                               "3", "--groups", "3", "4", "--jobs", "2"])
        group = {}
        with gzip.open(out, "rt", encoding="utf-8") as f:
            for line in f:
                _, w, _, g, _ = line.rstrip("\n").split("\t")
                group[w] = g
        self.assertEqual(len({group[w] for w in names}), 1, group)
        self.assertEqual(len({group[w] for w in things}), 1, group)
        self.assertNotEqual(group["田中"], group["本"])
        # the training accepts the file
        self.assertTrue(any(x.startswith("u=") for x in T.Table(
            self.dic, None, out).about(T.Table(self.dic).word.index("田中"))))


class MadeUp(Base):
    """names_made_up.py."""

    def test_names(self):
        names = names_made_up.make(
            {"田中": 120, "沙魚川": 2, "たなか": 1},
            {"太郎": 30, "はなこ": 9, "樹乃": 1, "い": 3}, 50)
        self.assertEqual({len(x) for x in names.values()}, {50})
        self.assertLessEqual(set(names["family name"]), {"田中", "沙魚川"})
        self.assertEqual(set(names["family name, rare"]), {"沙魚川"})
        self.assertEqual(set(names["full name, rare"]), {"沙魚川樹乃"})
        self.assertEqual(set(names["first name in hiragana"]), {"はなこ"})
        self.assertEqual(set(names["first name in katakana"]), {"ハナコ"})
        self.assertEqual(set(names["first name in Latin letters"]),
                         {"hanako", "Hanako", "HANAKO"})

    def test_table(self):
        persons = os.path.join(self.dir.name, "persons.tsv.gz")
        with gzip.open(persons, "wt", encoding="utf-8") as f:
            f.write("田中\t9\t0\n鈴木\t3\t0\n花子\t0\t9\n太郎\t0\t2\nまみ\t0\t3\n")
        for more in [], ["--complete"]:
            log = os.path.join(self.dir.name, "made_up.json")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                names_made_up.main([
                    "--dic", self.dic, "--persons", persons, "--n", "20",
                    "--log", log, "--missed", "2", *more])
            with open(log, encoding="utf-8") as f:
                x = json.load(f)
            self.assertEqual(len(x["hidden"]), 8)
            self.assertEqual(x["complete"], bool(more))
            row = x["hidden"]["family name"]
            self.assertEqual(len(row), sum(map(
                len, names_made_up.SENTENCES.values())))
            self.assertEqual(row["昨日、%sさんと会った。"], 1)
            self.assertIn("| family name | ", out.getvalue())

    def test_hidden(self):
        def find(texts, cut):
            return [[(3, 4), (4, 5)] for _ in texts]
        for sentence, want in (("昨日、%sさんと会った。", [True, False]),
                               ("友達の%sと", [True, False]),
                               ("%sが来た。", [False, False])):
            self.assertEqual(names_made_up.hidden(
                find, ["田中", "田中丸"], sentence, .3), want)


class Rules(Base):
    """names_rules.py"""

    def test_scores(self):
        gold = {"a.jsonl": {"text": "田中さんと行く", "stratum": "cue",
                            "ents": [[0, 2, "PERSON"]]},
                "b.jsonl": {"text": "今日は雨", "stratum": "quiet", "ents": []}}
        paths = []
        for name, r in gold.items():
            paths.append(os.path.join(self.dir.name, name))
            with open(paths[-1], "w", encoding="utf-8") as f:
                f.write(json.dumps(r) + "\n")
        log = os.path.join(self.dir.name, "rules.json")
        for more, files in (([], list(gold)),
                            (["--share", ".2"], ["a.jsonl + b.jsonl"])):
            with contextlib.redirect_stdout(io.StringIO()):
                names_rules.main([*paths, "--dic", self.dic, "--samples", "0",
                                  "--log", log, *more])
            with open(log, encoding="utf-8") as f:
                x = json.load(f)["tools"]
            self.assertEqual(list(x), files)
            self.assertEqual(x[files[0]]["recall"], 1)
            self.assertEqual(x[files[0]]["precision"], 1)


if __name__ == "__main__":
    unittest.main()
