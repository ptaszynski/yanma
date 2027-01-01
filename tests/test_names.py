"""Tests of the second step: the rules for names (names.py), postal addresses
(addresses.py) and the search for names (finder.py).

All examples are invented. The house numbers do not exist, and the names of
private persons are very common names.
"""
import ctypes.util
import gzip
import os
import random
import re
import sys
import unittest
from unittest import mock

import numpy as np
from small import (ADDRESS, NAME, PUBLIC, USER, Base, F, N, T, masked,
                   save_weights)

from yanma import addresses

PLACES = addresses.Places(N.PLACES)


class Fake:
    """Stands for the finder and finds the given words."""
    cut = 0.5

    def __init__(self, *words, unsure=()):
        self.words, self.unsure = words, unsure

    def find(self, text, cut=None, low=None):
        words = [(w, True) for w in self.words]
        if low is not None:
            words += [(w, False) for w in self.unsure]
        got = []
        for w, sure in sorted(words, key=lambda x: -len(x[0])):
            for m in re.finditer(re.escape(w), text):
                if not any(m.start() < e and s < m.end() for s, e, _ in got):
                    got.append((m.start(), m.end(), sure))
        got.sort()
        a = np.array([x[:2] for x in got], np.int64).reshape(-1, 2)
        return (a[:, 0], a[:, 1], np.zeros(len(got), np.float32),
                np.array([x[2] for x in got], bool))


class Rules(Base):
    def use(self, *words, **more):
        self.step.finder = Fake(*words, **more)
        self.step.low = 0.2 if more else None
        self.step.near = 0

    def check(self, pairs):
        for text, want in pairs:
            with self.subTest(text=text):
                self.assertEqual(masked(self.step, text), want)


class Persons(Rules):
    def test_private_persons(self):
        self.use("田中", "まみ", "太郎 ", "鈴木さん")
        self.check([
            ("昨日は田中さんと遊んだ", "昨日は" + NAME + "さんと遊んだ"),
            ("田中とまみちゃん", NAME + "と" + NAME + "ちゃん"),
            ("太郎 が来た", NAME + " が来た"),          # without the space
            ("鈴木さんが来た", NAME + "さんが来た"),     # without さん
            ("今日はいい天気", "今日はいい天気")])

    def test_public_persons(self):
        self.use("織田信長", "織田 信長", "信長", "麻生", "太郎", "田中", "岡田",
                 "Johnny Depp", "ＪＯＨＮＮＹ")
        self.check([
            ("織田信長の本", PUBLIC + "の本"),
            ("織田 信長の本", PUBLIC + "の本"),
            ("信長と田中", PUBLIC + "と" + NAME),
            ("Johnny Deppの映画", PUBLIC + "の映画"),
            # a family name alone is private, with a title of office public
            ("麻生が来た", NAME + "が来た"),
            ("麻生首相が来た", PUBLIC + "首相が来た"),
            ("田中元首相", PUBLIC + "元首相"),
            ("岡田外相", PUBLIC + "外相"),
            ("岡田（民主）議員", PUBLIC + "（民主）議員"),
            ("田中外相談窓口", NAME + "外相談窓口"),
            ("田中市議会", NAME + "市議会"),
            ("田中市議会議員", PUBLIC + "市議会議員"),
            ("田中市長", PUBLIC + "市長"),
            ("田中アナの番組", PUBLIC + "アナの番組"),
            ("田中アナログ", NAME + "アナログ"),
            ("田中社長", NAME + "社長")])

    def test_title_of_office_in_the_passage(self):
        self.use("麻生首相", "田中元首相", "岡田 外相", "前原国", "昭和天皇",
                 "ダイアナ", "田中アナ", "大関", "太郎首相夫人")
        self.check([
            ("麻生首相が来た", PUBLIC + "首相が来た"),
            ("田中元首相が来た", PUBLIC + "元首相が来た"),
            ("岡田 外相が来た", PUBLIC + " 外相が来た"),
            ("前原国交相が来た", PUBLIC + "国交相が来た"),
            ("昭和天皇の本", PUBLIC + "の本"),          # is in the list
            ("ダイアナの本", NAME + "の本"),
            ("田中アナの番組", PUBLIC + "アナの番組"),
            ("大関が来た", NAME + "が来た"),
            ("太郎首相夫人が来た", NAME + "が来た")])

    def test_name_with_a_form_of_address(self):
        self.use("ヨン")
        self.check([("ヨン様に会いたい", PUBLIC + "様に会いたい"),
                    ("ヨンさんに会いたい", NAME + "さんに会いたい")])
        self.use("ヨン様")
        self.check([("ヨン様に会いたい", PUBLIC + "様に会いたい")])

    def test_forms_of_address_at_the_end(self):
        """They stay in the text, also in other spellings."""
        for text, want in (
                ("まみさん", "まみ"), ("まみさ～ん", "まみ"), ("まみちゃーーん", "まみ"),
                ("まみﾁｬﾝ", "まみ"), ("まみちん", "まみ"), ("まみタン", "まみ"),
                ("まみ さん", "まみ"), ("田中社長さん", "田中"), ("まみ姉さん", "まみ"),
                ("まみ姫", "まみ"), ("まみchan", "まみ"), ("mami-san", "mami"),
                ("マミチャン", "マミ"),
                # parts of names, and forms of address alone
                ("真姫", "真姫"), ("ナタン", "ナタン"), ("susan", "susan"),
                ("ジャッキー・チャン", "ジャッキー・チャン"), ("ちゃん", "ちゃん"),
                ("社長", "社長"), ("さん", "さん")):
            with self.subTest(text=text):
                a, b = N.trim(text, 0, len(text))
                self.assertEqual(text[a:b], want)
        # the passage ends in the middle of a form of address
        for text, end in (("まみさんと", 3), ("まみちゃんと", 4), ("まみさまは", 3),
                          ("まみせんせい", 5), ("まみくん", 3)):
            with self.subTest(text=text):
                self.assertEqual(N.trim(text, 0, end), (0, 2))
        self.use("まみ閣下", "太郎閣下")
        self.step.public |= {"まみ閣下"}
        self.check([("まみ閣下が来た", PUBLIC + "が来た"),
                    ("太郎閣下が来た", NAME + "閣下が来た")])

    def test_part_of_a_public_name(self):
        self.use("織田信長", "織田", "信", "田中")
        self.check([
            ("織田信長、織田、田中", PUBLIC + "、" + PUBLIC + "、" + NAME),
            # only in the same line
            ("織田信長\n織田", PUBLIC + "\n" + NAME)])

    def test_names_that_touch_each_other(self):
        self.use("田中", "太郎", "麻生", "織田信長", "信長", "のり", "ピー")
        self.check([
            ("田中太郎が来た", NAME + "が来た"),
            ("のりピーが来た", NAME + "が来た"),
            ("田中 太郎が来た", NAME + " " + NAME + "が来た"),
            ("麻生太郎が来た", PUBLIC + "が来た"),   # together in the list
            ("麻生 太郎が来た", PUBLIC + "が来た"),
            ("麻生・太郎が来た", PUBLIC + "が来た"),
            ("麻生  太郎", NAME + "  " + NAME),
            ("麻生\n太郎", NAME + "\n" + NAME),
            ("田中太郎麻生", NAME),
            # a row of names
            ("織田信長田中", PUBLIC + NAME),
            ("田中織田信長太郎", NAME + PUBLIC + NAME),
            ("織田信長信長", PUBLIC + PUBLIC)])

    def test_places_stay(self):
        self.use("太田", "松山市", "石川", "大塚", "港区", "田中")
        self.check([(t, t) for t in (
            "太田市長に会った", "松山市の天気", "石川県知事", "大塚駅で", "港区の人")])
        self.use("東村", "田中", "石川", "太田")
        self.check([("東村の海", "東村の海"), ("東村さん", NAME + "さん"),
                    ("田中市長", PUBLIC + "市長"),
                    ("石川さん", NAME + "さん"), ("太田が来た", NAME + "が来た")])

    def test_whole_words(self):
        """No part of a name in katakana stays in the text."""
        self.use("マイケ", "タロ", "ハナコ", "ジロ", "ゆうき", "ｻﾄ", "リー")
        self.check([
            ("マイケルが来た", NAME + "が来た"),
            ("タロウさん", NAME + "さん"),
            ("タロウサン", NAME + "サン"),
            ("ヤマタロ", NAME),
            ("タロハナコ", NAME),                   # two names in one word
            ("タロウ・ジロウ", NAME + "・" + NAME),
            ("ゆうきー！", NAME + "！"),
            ("ゆうきスペシャル", NAME + "スペシャル"),
            ("ｻﾄｳさん", NAME + "さん")])
        self.step.whole = False
        self.check([("マイケルが来た", NAME + "ルが来た")])
        self.step.whole = True

    def test_nothing_without_a_letter(self):
        self.use("☆☆", "12", "＿＿")
        for t in ("☆☆です", "12です", "＿＿です"):
            self.assertEqual(masked(self.step, t), t)

    def test_placeholders_stay(self):
        self.use("PERSON", "TEL]] ", "[[UR", "田中")
        t = "[[PERSON]] [[TEL]] [[URL]] "
        self.assertEqual(masked(self.step, t), t)
        self.assertEqual(masked(self.step, t + "田中"), t + NAME)

    def test_near(self):
        """A less probable name counts when the same name is sure in a line
        nearby."""
        def find(text, cut=None, low=None):
            # まみ before さん is sure, たろ is almost sure, まみ alone is not
            at = [m.span() for m in re.finditer("まみ|たろ", text)
                  if low is not None or text[m.end():m.end() + 1] == "さ"]
            share = [.9 if text[e:e + 1] == "さ" else .2 for _, e in at]
            a = np.array(at, np.int64).reshape(-1, 2)
            return a[:, 0], a[:, 1], np.array(share), np.array(share) >= .4
        step = N.NameStep(self.dic, self.public)
        step.finder.find = find
        self.assertEqual((step.near, step.low), (0, None))
        text = "まみさん\nたろ\nまみ\nx\nx\nまみ"
        self.assertEqual(masked(step, text), text.replace("まみさ", NAME + "さ"))
        step.near, step.low, step.cut = 2, .1, .5
        step.weights = np.zeros(len(N.NEARBY))
        step.weights[:2] = 0, 1             # only the own probability
        self.assertEqual(masked(step, text), text.replace("まみさ", NAME + "さ"))
        step.weights[N.NEARBY.index("best")] = 1    # and the best one nearby
        self.assertEqual(masked(step, text), NAME + "さん\nたろ\n" + NAME +
                         "\nx\nx\nまみ")
        self.assertEqual([x[3] for x in step.spans(text)], ["found", "near"])
        # without a sure name nearby, or with a larger cut
        self.assertEqual(masked(step, "まみ\nまみ"), "まみ\nまみ")
        self.assertEqual(masked(step, "まみさん\nまみ").count(NAME), 2)
        step.cut = .8                       # .9 and .2 together are .69
        self.assertEqual(masked(step, "まみさん\nまみ").count(NAME), 0)
        # a text with fewer lines than `near`: only the CRF decides
        step.near = 3
        self.assertEqual(masked(step, "まみさん\nまみ"), NAME + "さん\nまみ")
        self.assertEqual(masked(step, "まみさん\nまみ\nx").count(NAME), 0)

    def test_what_is_known_about_the_lines_nearby(self):
        r = random.Random(1)
        for _ in range(100):
            n, lines = r.randint(0, 60), r.randint(1, 8)
            line = sorted(r.randint(0, 40) for _ in range(n))
            name = [r.choice(["a", "b", "cc", "dd", "e"]) for _ in range(n)]
            p = np.array([r.uniform(.01, .99) for _ in range(n)])
            form = [r.random() < .3 for _ in range(n)]
            own = np.log(p / (1 - p))
            got = N.nearby(name, line, p, form, lines)
            self.assertEqual(got.shape, (n, len(N.NEARBY)))
            for i in range(n):
                close = [j for j in range(n)
                         if abs(line[j] - line[i]) <= lines]
                same = [j for j in close if j != i and name[j] == name[i]]
                np.testing.assert_allclose(got[i], [
                    1, own[i], form[i], len(same) > 0,
                    max((own[j] for j in same), default=0),
                    np.mean(own[same]) if same else 0, np.log1p(len(same)),
                    np.log1p(sum(p[j] >= .7 for j in same)),
                    np.log1p(sum(form[j] for j in same)),
                    np.log1p(sum(p[j] >= .4 for j in close)),
                    len(name[i]) == 1, own[i] * (len(same) > 0)], atol=1e-9)


class Accounts(Rules):
    def test_names_after_the_at(self):
        self.use()
        self.check([
            ("@taro_01 おはよう", "@" + USER + " おはよう"),
            ("RT @hanako99: いいね", "RT @" + USER + ": いいね"),
            ("＠ｔａｒｏ＿０１さん", "＠" + USER + "さん")])

    def test_other_words(self):
        self.use()
        for t in ("@cosmeで人気", "ライブ@ZeppTokyo", "@渋谷", "飲み会@shibuya",
                  "@2000円", "user@example", "a@b", "@example.com",
                  "５個＠１００円"):
            with self.subTest(text=t):
                self.assertEqual(masked(self.step, t), t)


def random_address(rng):
    """An invented address in one of many forms."""
    pick = rng.choice

    def space():
        return pick(("", "", "", " ", "　", "\xa0"))

    def n():
        x = str(rng.randrange(1, 10 ** pick((1, 1, 2, 3, 5))))
        k = rng.random()
        return x if k < .7 else "".join(
            "〇一二三四五六七八九"[int(c)] for c in x) if k < .85 else \
            "".join(chr(ord(c) + 0xFEE0) for c in x)

    kind = rng.randrange(6)
    if kind == 0:
        text = pick(("", "", "〒", "郵便番号")) + "%03d" % rng.randrange(1000) + \
            pick("-－ー−") + "%04d" % rng.randrange(10000) + space() + \
            pick(("北海道", "東京都千代田区", "京都府", "見本"))
    elif kind == 1:
        text = "京都市" + pick(("中京", "上京", "東山")) + "区" + space() + pick(
            ("烏丸通御池", "寺町", "四条通")) + pick((
                "上る", "上がる", "上ガル", "下ル", "下がる", "下ﾙ", "東入", "西入る")) + \
            pick(("", "", "見本町", n() + "番地"))
    else:
        hyphen = pick(("-", "-", "－", "ー", "−", "–", "の"))
        text = pick(("", "東京都", "北海道　", "〒000-0000 ")) + pick((
            "", "", "千代田区", "軽井沢町", "札幌市中央区", "架空市", "架空郡見本町", "見本村")) + \
            space() + pick(("丸の内", "丸の内", "みなみ", "大字長倉", "北9条西", "見本町",
                            "中央通り", "", "大字見本字とても長い名前の見本ヶ丘団地前")) + \
            space() + pick((
                hyphen.join((n(), n(), n())), hyphen.join((n(), n())),
                hyphen.join((n(), n(), n(), n())), n(), n() + "番",
                n() + space() + "番地" + pick(("", "の")) + n(),
                n() + space() + "番" + space() + n() + space() + pick(("", "号")),
                n() + "番の" + n(), n() + space() + "丁目" + n() + hyphen + n(),
                n() + "丁目" + space() + n() + "番" + space() + n() + "号"))
    return pick(("", "", "住所:", "【", "例 ", "12-")) + text + pick(
        ("", "", "です", "。", " 見本ビル9F", "　見本荘99号室", "円"))


class Addresses(unittest.TestCase):
    def check(self, pairs):
        for text, want in pairs:
            with self.subTest(text=text):
                out, pos = [], 0
                self.assertTrue(want == text
                                or addresses.CAND_RE.search(text))
                for s, e, _ in addresses.find(text, PLACES):
                    out += [text[pos:s], ADDRESS]
                    pos = e
                self.assertEqual("".join(out) + text[pos:], want)

    def test_forms(self):
        A = ADDRESS
        self.check([
            ("東京都千代田区丸の内9-9-9", "東京都千代田区" + A),
            ("東京都千代田区丸の内９－９－９です", "東京都千代田区" + A + "です"),
            ("千代田区丸の内9丁目9番9号に集合", "千代田区" + A + "に集合"),
            ("丸の内九丁目九番九号", A),
            ("丸の内9-9-9", A),
            ("東京都 千代田区 丸の内 9-9-9", "東京都 千代田区 " + A),
            ("〒000-0000 千代田区丸の内9-9-9", "〒" + A + " 千代田区" + A),
            ("札幌市中央区南99条西99丁目9-9", "札幌市中央区" + A),
            ("長野県軽井沢町大字長倉99999番地", "長野県軽井沢町" + A),
            ("みなみ9-9-9", A), ("丸の内9の9の9", A), ("丸の内9番9", A),
            ("千代田区丸の内九の九の九", "千代田区" + A),
            ("丸の内九番九号", A), ("港区麻布十番9-9-9", "港区" + A),
            ("丸の内99999-9-9", A),
            ("千代田区丸の内 9番\xa09号", "千代田区" + A)])

    def test_postal_code(self):
        A = ADDRESS
        self.check([
            ("〒000-0000", "〒" + A), ("郵便番号:0000000", "郵便番号:" + A),
            ("000-0000 東京都千代田区", A + " 東京都千代田区"),
            ("０００ー００００　北海道へ", A + "　北海道へ"),
            ("000-0000 渋谷", "000-0000 渋谷"),
            ("10000-0000東京都", "10000-0000東京都")])

    def test_streets_of_kyoto(self):
        for street in ("烏丸通御池上る", "烏丸通御池下ル", "烏丸通御池上がる", "烏丸通御池下ガル",
                       "御池通烏丸東入", "御池通烏丸西入ル", "御池通烏丸東入る"):
            self.check([("京都市中京区" + street + "へ", "京都市中京区" + ADDRESS +
                         "へ")])

    def test_building(self):
        self.check([
            ("千代田区丸の内9-9-9 山田ビル9F 電話", "千代田区" + ADDRESS +
             " 電話"),
            ("千代田区丸の内9-9-9 メゾン山田999号室",
             "千代田区" + ADDRESS)])

    def test_results_of_sports(self):
        """A town without its municipality needs numbers of an address."""
        A = ADDRESS
        same = ["丸の内4-4-2", "丸の内3-4-2-1", "丸の内0-0-3-1",
                "丸の内2001-01-0122:10:10", "9,900円3-5-7", "９００円３－５－７"]
        self.check([(t, t) for t in same] + [
            ("丸の内4-4-3", A), ("千代田区丸の内4-4-2", "千代田区" + A)])

    def test_no_address(self):
        self.check([(t, t) for t in (
            "銀座4丁目の交差点", "中央区銀座4丁目", "2009-10-10に渋谷区でライブ",
            "通算成績2-1-3", "町田1-0で勝利", "渋谷区で2時に集合", "国道99号",
            "背番号3番", "3月4日5時", "市内2-3か所", "区民ホール2階",
            "丸の内2001-01-01売り上げ", "渋谷区2009-12-01",
            # 一番 mostly means "most", and さい is also a town
            "渋谷一番の一押し", "渋谷区一番の一等地に10年", "丸の内で一番一生懸命",
            "ください9-9-9", "坂の上がる所")])

    def test_random_lines(self):
        """The fast test accepts every line in which find() finds an
        address."""
        rng = random.Random(20270101)
        found = 0
        for _ in range(20000):
            text = random_address(rng)
            if addresses.find(text, PLACES):
                found += 1
                self.assertTrue(addresses.CAND_RE.search(text), text)
        self.assertGreater(found, 10000)


class Text(Base):
    def test_only_the_marked_passages_change(self):
        """With arbitrary marks, everything outside of them stays."""
        r = random.Random(7)
        words = ["田中", "太郎", "花子", "さん", "は", "の", "です", "。", "、", " ",
                 "　", "[[URL]]", "[[TEL]]", "\t", "ﾀﾛｳ", "Ｔａｒｏ", "taro", "@",
                 "123", "\u200b", "\u0301", "😀", "\r", "東京都千代田区", "9-9-9"]
        step = N.NameStep(self.dic, self.public)
        text = "\n".join("".join(r.choices(words, k=r.randint(0, 30)))
                         for _ in range(3000))
        spans = step.spans(text)
        self.assertGreater(len(spans), 1000)
        new = masked(step, text)
        pattern = "".join(
            re.escape(x) if i % 2 == 0 else r"\[\[[A-Z_]+\]\]"
            for i, x in enumerate(self._pieces(text, spans)))
        self.assertTrue(re.fullmatch(pattern, new))
        self.assertEqual(new.count("\n"), text.count("\n"))
        for what in ("[[URL]]", "[[TEL]]"):
            self.assertEqual(new.count(what), text.count(what))
        last = 0
        for s, e, what, _ in spans:
            self.assertLess(s, e)
            self.assertGreaterEqual(s, last)
            self.assertNotIn("\n", text[s:e])
            last = e

    @staticmethod
    def _pieces(text, spans):
        pos = 0
        for s, e, _, _ in spans:
            yield text[pos:s]
            yield text[s:e]
            pos = e
        yield text[pos:]

    def test_lines_do_not_influence_each_other(self):
        r = random.Random(8)
        lines = ["".join(r.choices("田中太郎花子さんはのですあいう", k=r.randint(1, 40)))
                 for _ in range(400)]
        step = N.NameStep(self.dic, self.public)
        whole = masked(step, "\n".join(lines)).split("\n")
        self.assertEqual(whole, [masked(step, x) for x in lines])
        self.assertNotEqual(whole, lines)


ODD = ["田中", "太郎", "花子", "さん", "は", "の", "です", "。", "、", " ", "　",
       "\t", "ﾀﾛｳ", "ﾌﾞﾀﾞ", "ﾞ", "ｱﾞ", "Ｔａｒｏ", "taro", "123", "１２", "\u200b",
       "\u0301", "😀", "\r", "𠮷田", "㍿", "ｶﾞ", "\x00", "\ue000", "ー", "々", "一",
       "\U000f0001\U00100005", "鿿", "ﬁ", "\u3099", "Ⅳ", "\ud800"]


class Finder(Base):
    """The steps of finder.py."""

    def test_ordinary_form(self):
        for text, want in (
                ("Ｔａｒｏ TARO", "taro␣taro"), ("ﾀﾛｳ", "タロウ"),
                ("ﾌﾞﾀﾞﾊﾟ", "ブダパ"), ("ｱﾞﾟﾞ", "ア゛゜゛"), ("ﾞａ", "゛a"),
                ("𠮷田😀", "吉田□"), ("a\tb\u200b\r", "a␣b\u200b␣"),
                ("a\nb", "a\nb"), ("", "")):
            with self.subTest(text=text):
                new, pos = F.normal(text)
                self.assertEqual(new, want)
                if pos is not None:
                    self.assertEqual(len(pos), len(new))
                else:
                    self.assertEqual(len(text), len(new))
        self.assertEqual(F.normal("xﾌﾞyﾊﾟ")[1].tolist(), [0, 1, 3, 4])

    def test_words_cover_the_text(self):
        r = random.Random(1)
        lines = ["".join(r.choices(ODD, k=r.randint(0, 12)))
                 for _ in range(2000)]
        text = "\n".join(lines)
        norm, _ = F.normal(text)
        words = F.Words(self.dic)
        number, start, stop, line = words.cut(norm)
        self.assertGreater(len(number), 5000)
        begin = np.cumsum([0] + [len(x) + 1 for x in norm.split("\n")])
        pos = -1
        for s, e, k in zip(start.tolist(), stop.tolist(), line.tolist()):
            self.assertLess(s, e)
            if s != pos:                    # the first word of a line
                self.assertEqual(s, begin[k])
            self.assertLess(e, begin[k + 1])
            pos = e if e < begin[k + 1] - 1 else -1
        known = {}
        with gzip.open(os.path.join(self.dic, "words.tsv.gz"), "rt",
                       encoding="utf-8") as f:
            for x in f:
                n, w = x.split("\t")[:2]
                known[int(n)] = w
        for n, s, e in zip(number.tolist(), start.tolist(), stop.tolist()):
            if n >= F.UNKNOWN:
                self.assertEqual(norm[s:e], known[n])

    def random_finder(self, seed=1, scale=1.0):
        """A finder with random weights for all signs of random sentences."""
        r = random.Random(seed)
        table = T.Table(self.dic)
        # groups of similar words, and a class of its own for frequent ones
        table.groups = {n: ["u=%d" % (n % 3), "v=%d" % (n % 7)]
                        for n in range(F.UNKNOWN, len(table.word)) if n % 5}
        rows = [{"text": "".join(r.choices(ODD[:20], k=r.randint(0, 12))),
                 "ents": []} for _ in range(500)]
        rows = [x for x in rows if "\r" not in x["text"]]
        with mock.patch.object(T, "LEAST", 5):
            table.set_fine(F.Words(self.dic).cut(F.normal("\n".join(
                x["text"] for x in rows))[0])[0])
        data = T.Sentences(rows, F.Words(self.dic), table)
        g = np.random.default_rng(seed)
        found = sorted({s for x in data.x for w in x for s in w})
        weights = {s: g.normal(size=2) * 0.3 * scale for s in found}
        steps = g.normal(size=(3, 3))
        path = os.path.join(self.dir.name, "random%d.npz" % seed)
        save_weights(self.dic, path, weights, steps, table)
        return F.Finder(self.dic, path), data, weights, steps

    def test_table_and_signs(self):
        """The sum from the table is the sum of the weights of the signs with
        which the training works."""
        finder, data, weights, _ = self.random_finder()
        norm, _ = F.normal("\n".join(x["text"] for x in data.rows))
        number, start, stop, line = finder.words.cut(norm)
        row, kind = finder.rows(norm, number, start, stop)
        fine = finder.fine[number]
        self.assertGreater(len(np.unique(fine)), 8)
        got = finder.scores(row, kind, line, fine)
        want = np.array([sum(weights[s] for s in w)
                         for x in data.x for w in x])
        self.assertGreater(len(want), 1500)
        self.assertTrue((number < F.UNKNOWN).sum() > 100)
        np.testing.assert_allclose(got, want, atol=0.01)

    def test_probabilities(self):
        """The same as adding up all sequences of labels one by one."""
        g = np.random.default_rng(5)
        finder = F.Finder(self.dic)
        finder.floor = 0
        finder.step = t = g.normal(size=(3, 3))
        size = g.integers(1, 6, 60)
        line = np.repeat(np.arange(60) * 2, size)       # with empty lines
        s = g.normal(size=(len(line), 2)) * 2
        inside, begin = finder.shares(s, line)
        for k in np.unique(line):
            at = np.flatnonzero(line == k)
            n = len(at)
            sums = np.zeros((n, 3))
            for y in np.ndindex(*[3] * n):
                if y[0] == 2 or any(a == 0 and b == 2
                                    for a, b in zip(y, y[1:])):
                    continue                # nothing to continue
                x = sum(s[at[i], c - 1] if c else 0 for i, c in enumerate(y))
                x += sum(t[a, b] for a, b in zip(y, y[1:]))
                for i, c in enumerate(y):
                    sums[i, c] += np.exp(x)
            p = sums / sums.sum(1, keepdims=True)
            np.testing.assert_allclose(inside[at], 1 - p[:, 0], atol=1e-6)
            np.testing.assert_allclose(begin[at], p[:, 1], atol=1e-6)

    def test_lines_that_are_left_out(self):
        """They have no name with a probability above 2%."""
        g = np.random.default_rng(6)
        finder = F.Finder(self.dic)
        out = 0
        for _ in range(20):
            finder.step = g.normal(size=(3, 3))
            line = np.repeat(np.arange(500), 4)
            s = g.normal(size=(len(line), 2)) - 6
            finder.floor = 0
            a = finder.shares(s, line)[0]
            finder.floor = F.Finder.floor
            b = finder.shares(s, line)[0]
            left = (a > 0) & (b == 0)
            out += left.sum()
            self.assertLess(a[left].max(initial=0), 0.02)
            np.testing.assert_allclose(a[~left], b[~left], atol=1e-9)
        self.assertGreater(out, 20)

    def test_one_line_or_many(self):
        finder, data, _, _ = self.random_finder(2)
        texts = [x["text"] for x in data.rows]
        a = finder.find_lines(texts, 0.4)
        self.assertGreater(sum(map(len, a)), 200)
        self.assertEqual(a, [finder.find_lines([x], 0.4)[0] for x in texts])

    def test_unsure_names(self):
        finder, data, _, _ = self.random_finder(3)
        text = "\n".join(x["text"] for x in data.rows)
        s, e, p, sure = finder.find(text, 0.6)
        self.assertTrue(sure.all() and (p >= 0.6).all())
        s2, e2, p2, sure2 = finder.find(text, 0.6, 0.3)
        self.assertEqual(s2[sure2].tolist(), s.tolist())
        self.assertGreater((~sure2).sum(), 20)
        self.assertTrue(((p2[~sure2] < 0.6) & (p2[~sure2] >= 0.3)).all())
        self.assertTrue((np.diff(s2) > 0).all())

    def test_many_unknown_words(self):
        """The room for unknown words is used again when it is full."""
        r = random.Random(8)
        lines = ["".join(r.choices("アイウエオカキクケコ", k=6)) + "さん"
                 for _ in range(300)]
        a = F.Finder(self.dic)
        with mock.patch.object(F.Finder, "ROOM", 40):
            b, c = F.Finder(self.dic), F.Finder(self.dic)
        got = [b.find_lines([x]) for x in lines]
        self.assertEqual(got, [[x] for x in a.find_lines(lines)])
        # more unknown words in one text than there is room for
        self.assertEqual(c.find_lines(lines), a.find_lines(lines))
        self.assertGreater(len(c.seen), 40)

    def test_installed_mecab(self):
        """An installed MeCab without a package for Python cuts the text into
        the same words. A library that returns empty lines, as the one of
        macOS does, is not used."""
        real, paths = ctypes.CDLL, []

        def load(path):
            paths.append(path)
            if len(paths) > 1:
                return real(path)
            empty = mock.Mock()
            empty.mecab_sparse_tostr2.return_value = b""
            return empty

        with mock.patch.dict(sys.modules, {"fugashi": None, "MeCab": None}):
            with mock.patch.object(ctypes, "CDLL", load):
                try:
                    words = F.Words(self.dic)
                except ImportError:
                    self.skipTest("MeCab is not installed")
            self.assertRaises(RuntimeError, F.Words, self.dic + "x")
        self.assertGreater(len(paths), 1)
        r = random.Random(3)
        norm, _ = F.normal("\n".join(
            "".join(r.choices(ODD, k=r.randint(0, 12))) for _ in range(2000)))
        for a, b in zip(words.cut(norm), F.Words(self.dic).cut(norm)):
            self.assertEqual(a.tolist(), b.tolist())

    def test_short_texts(self):
        finder = F.Finder(self.dic)
        for text in ("", "\n", "\n\n", "田", "田\n", "\n田中", " "):
            for x in finder.find(text):
                self.assertEqual(len(x), len(finder.find(text)[0]))
        self.assertEqual(finder.find_lines([]), [])

    def test_easy_sentences(self):
        finder = F.Finder(self.dic)
        for text, want in (
                ("田中さんは来た", ["田中"]), ("昨日はまみちゃんと本", ["まみ"]),
                ("田中太郎です", ["田中太郎"]), ("今日は天気です", []),
                ("ﾀﾛｳさん", ["ﾀﾛｳ"]), ("ミキティさんと", ["ミキティ"]),
                ("渋谷の雨", [])):
            with self.subTest(text=text):
                self.assertEqual([text[s:e] for s, e in
                                  finder.find_lines([text])[0]], want)


if __name__ == "__main__":
    unittest.main()
