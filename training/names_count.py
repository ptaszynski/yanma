"""names_count.py: asks a corpus which words are used like names of persons.

Two things are counted for every word of the dictionary (names_dictionary.py):

  - how often it stands directly before a form of address (さん, ちゃん, くん,
    様, 氏, 先生 ...) compared with all its occurrences. まみ stands before
    ちゃん in many places, バレンタイン rarely.
  - whether the words before and after it are those that stand before and after
    names. The names for this comparison are words that are only names in the
    dictionary. The other words are ordinary nouns, places and brands. The
    result is the mean of log(share among names / share among other words)
    over all occurrences of the word.

names_train.py uses the result as signs. The corpus needs no labels.

With --nicknames, the program also looks for names and nicknames that are not
in the dictionary and that MeCab therefore cuts into pieces, for example
とーやま. They stand between the beginning of a sentence, a space or a sign and
a form of address, at least --often times and in at least --places different
blocks of the text. A block has about a million characters, so that different
blocks come from different blogs, and a name that only one blog uses does not
enter the dictionary. A beginning that stands before many different names, such
as 今日は in 今日はまみちゃんと, is not a part of the name. names_dictionary.py adds
the words with --extra.

Usage:
    names_count.py FILE ... --dic FOLDER --out words_corpus.tsv.gz
                   [--nicknames nicknames.tsv] [--often 5] [--places 5]
                   [--jobs N] [--min 5]

FILE is a text with one sentence in every line, also compressed (.gz). The
output has one line for every word: the word, its number of occurrences, the
number before a form of address, the same for five groups of forms (さん; ちゃん;
くん and 君; 様 and さま; 氏 and titles), and the two means (before, after).
"""
from __future__ import annotations

import argparse
import gzip
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter

import numpy as np

from yanma import finder as nf

GROUPS = (("さん", "サン", "さーん", "さんち"),
          ("ちゃん", "チャン", "ちゃーん", "ちゃま", "たん", "しゃん", "ちゃんち"),
          ("くん", "君", "クン", "くーん", "くんち"), ("様", "さま", "殿"),
          ("氏", "先生", "先輩", "選手", "監督", "部長", "課長", "社長", "店長", "教授",
           "容疑者", "被告", "投手", "議員", "アナ"))
SIZE = 1 << 20              # characters in one piece of work


def pieces(paths, k=0, n=1, limit=None):
    """Blocks of whole lines. Process k of n reads every n-th block."""
    i = total = 0
    for path in paths:
        if path.endswith(".gz"):
            tool = shutil.which("pigz") or "gzip"
            p = subprocess.Popen([tool, "-dc", path], stdout=subprocess.PIPE)
            f = p.stdout
        else:
            p, f = None, open(path, "rb")
        while True:
            b = f.readlines(3 * SIZE)
            if not b:
                break
            if i % n == k:
                yield b"".join(b).replace(b"\r\n", b"\n") \
                    .decode("utf-8", "replace").rstrip("\n")
            i += 1
            total += sum(map(len, b))
            if limit and total > 3 * limit:
                break
        f.close()
        if p:
            p.kill() if limit and total > 3 * limit else None
            p.wait()
        if limit and total > 3 * limit:
            return


class Numbers:
    """What the counting needs to know about the numbers of the words."""

    def __init__(self, folder):
        self.word, kind, only = [], [], []
        with gzip.open(os.path.join(folder, "words.tsv.gz"), "rt",
                       encoding="utf-8") as f:
            for line in f:
                n, w, c, kinds, _, x, y = line.rstrip("\n").split("\t")
                while len(self.word) < int(n):
                    self.word.append("")
                    kind.append("y")
                    only.append(0)
                self.word.append(w)
                kind.append(c[-1])
                many = int(x or 0) + int(y or 0)
                name = c in "SMKPN" and set(kinds) <= set("SMKPN")
                other = c in "COG" and not set(kinds) & set("SMKPN")
                only.append(1 if name and (many >= 10 or c in "PN")
                            else 2 if other else 0)
        self.kind = np.array(kind)
        self.only = np.array(only, np.int8)
        self.group = np.zeros(len(self.word), np.int8)
        where = {}
        for n, (w, c) in enumerate(zip(self.word, kind)):
            where.setdefault(w, []).append(n)
        for g, words in enumerate(GROUPS):
            for w in words:
                for n in where.get(w, ()):
                    self.group[n] = g + 1


def contexts(a):
    """First pass: how often every word stands before and after names, and
    before and after other words."""
    paths, folder, k, n, limit = a
    words, info = nf.Words(folder), INFO["numbers"]
    size = len(info.word)
    c = np.zeros((2, 2, size))              # [side, name or other, word]
    for text in pieces(paths, k, n, limit):
        number, _, _, line = words.cut(nf.normal(text)[0])
        same = line[1:] == line[:-1]
        left, right = number[:-1][same], number[1:][same]
        for side, mid, ctx in ((0, right, left), (1, left, right)):
            for j in (0, 1):
                at = info.only[mid] == j + 1
                c[side, j] += np.bincount(ctx[at], minlength=size)
    return c


def count(a):
    """Second pass: the counts, the sums of the weights of the contexts, and
    the words before forms of address."""
    paths, folder, k, n, _ = a
    words, info, w = nf.Words(folder), INFO["numbers"], INFO["weights"]
    size = len(info.word)
    c = np.zeros((1 + len(GROUPS) + 2, size))
    before, places = Counter(), Counter()
    for text in pieces(paths, k, n):
        norm = nf.normal(text)[0]
        number, start, stop, line = words.cut(norm)
        if INFO["nicknames"]:
            here = Counter()
            before_forms(norm, number, start, stop, line, info, here)
            before.update(here)
            places.update({"".join(x) for x in here})
        c[0] += np.bincount(number, minlength=size)
        same = line[1:] == line[:-1]
        left, right = number[:-1][same], number[1:][same]
        g = info.group[right]
        for j in range(len(GROUPS)):
            c[1 + j] += np.bincount(left[g == j + 1], minlength=size)
        c[-2] += np.bincount(right, weights=w[0][left], minlength=size)
        c[-1] += np.bincount(left, weights=w[1][right], minlength=size)
        edge = np.flatnonzero(np.diff(line, prepend=-1))
        c[-2] += np.bincount(number[edge], minlength=size) * w[2][0]
        edge = np.flatnonzero(np.diff(line, append=line[-1:] + 1))
        c[-1] += np.bincount(number[edge], minlength=size) * w[2][1]
    return c, before, places


def before_forms(norm, number, start, stop, line, info, out):
    """Counts the words between a clear beginning and a form of address."""
    kind = info.kind[number]
    # a place where a name can begin without doubt: a new line, a space or a
    # sign before the word
    clear = np.ones(len(number), bool)
    clear[1:] = (line[1:] != line[:-1]) | (kind[:-1] == "y")
    begin = np.maximum.accumulate(np.where(clear, np.arange(len(number)), 0))
    at = np.flatnonzero((info.group[number] > 0) & (info.group[number] < 5))
    at = at[begin[at] < at]
    b = begin[at]
    use = (start[at] - start[b] <= 10) & (at - b <= 6)
    for i, j in zip(at[use].tolist(), b[use].tolist()):
        out[tuple([norm[start[x]:stop[x]] for x in range(j, i)])] += 1


# Groups of words before a form of address that are not one name: rules for
# the words of MeCab, and single words (services, breeds, roles and phrases)
BETWEEN = frozenset("の と を は が に で も や って から まで など しか".split())
AFTER = frozenset("は を です ます ない で の が に も や から ません".split())
FORMS = frozenset("さん ちゃん くん 君 たん さま 様".split())
FAMILY = frozenset("ママ パパ まま ぱぱ mama papa".split())
NO_NAME = frozenset("""
皆 みな 苦労 ご苦労 医者 獣医 嫁 旦那 芸人 委員 主婦 新婦 新郎 スタッフ ブロガー 登録者 登録 友達 仲間
おば おじ お姉 お兄 サンタ 預かり 猫 犬 ねこ ネコ メイク ブログ ホール プラザ ナビ
社長 店長 組長 番長 会長 部長 課長 係長 院長 園長 校長 所長 局長 隊長 団長 駅長 議長 館長
""".split())
NOT_NAMES = frozenset("""
モラタメ モニプラ ぷれこ サイバーバズ ブロ友 トイプー アメンバー アメブロガー ブロコミ ブロ とまと トマト
しらたま きじとら キジトラ 三毛 チワ フレンチブル キャバリア ゴル ダックス ミニチュア ねんかつ
何名 ご新規 おちかれ おめっと あたた 匿名希望 とおりすがり 通りすがり ごちそー いちまんえん いうたった
お伊勢 はなまる 甘えた 困った うたたね 令嬢 宇宙人 どんぐりん にくきう 肉球 ひょん がんばりや がんばり屋
エーユー もんぶらん しなもん うに バイアリー ご当地 b型 笑い 焼肉や 雑貨や 神 お気楽
""".split())
KANJI = re.compile("[一-鿿々]")


def phrase(x, known):
    """True when the words before a form of address are not one name: a phrase
    (早く治ります), two or more names (花子さんと太郎), a role (受験生の皆), or a
    full name."""
    w = "".join(x)
    if w in NOT_NAMES or x[-1] in NO_NAME or w.endswith(("の皆", "ご苦労")):
        return True
    # A family name with a first name is the full name of one person. It does
    # not enter a dictionary that is given to others.
    k = [set(known.get(y, "")) for y in x]
    for i in range(1, len(x)):
        if "S" in k[i - 1] and len(x[i]) > 1 and (
                "M" in k[i] or k[i - 1] == {"S"}):
            return True
    if any("P" in a and len(y) > 2 and KANJI.match(y)
           for a, y in zip(k, x)):
        return True

    def whole(y):                           # a word and not a part of a name
        return len(y) > 1 or KANJI.match(y) is not None
    for i in range(1, len(x)):
        a, b, last = x[i - 1], x[i], i == len(x) - 1
        if last and b in AFTER and whole(a):
            return True                     # 僕 + は
        if last and b in ("た", "て") and KANJI.match(a) and k[i - 1] & {
                "V", "A"}:
            return True                     # 困っ + た
        if not last and b in BETWEEN and whole(a) and whole(x[i + 1]):
            return True                     # 星 + の + 王子
        if not last and b in FORMS and x[i + 1] not in FAMILY:
            return True                     # 花子 + さん + 美香
    return False


ODD = re.compile("[ーっゃゅょぁぃぅぇぉんッャュョァィゥェォン々0-9]")


def nicknames(before, info, often, places=None, least=1, left_out=None):
    """The names among the words before forms of address that are not in the
    dictionary: [(name, how often)]. `places` has the number of blocks in which
    a word stands before a form of address. A word with fewer than `least`
    blocks goes to the list `left_out`."""
    whole = Counter()                       # the same letters, cut anyhow
    follow = {}                             # beginning: the different rests
    for x, n in before.items():
        whole["".join(x)] += n
    for x in before:
        for i in range(1, len(x)):
            rest = "".join(x[i:])
            if whole[rest] >= 2:
                follow.setdefault("".join(x[:i]), set()).add(rest)
    known = {}
    for w, k in zip(info.word, info.kind.tolist()):
        known[w] = known.get(w, "") + k
    done, out = set(), []
    for x in sorted(before, key=lambda x: -before[x]):
        w = "".join(x)
        n = whole[w]
        if n < often or w in done or not 2 <= len(w) <= 8 or w in known:
            continue
        done.add(w)
        if ODD.match(w) or nf.shape(w).strip("hkKaー"):
            continue
        if "s" in known.get(x[-1], "") and len(x) > 1:
            continue                        # a job: 運転 + 手
        if "p" in known.get(x[0], "") and len(x[0]) == 1 and \
                "C" in known.get("".join(x[1:]), ""):
            continue                        # a polite word: お + 隣
        if phrase(x, known):
            continue
        cut = False
        for i in range(1, len(x)):
            rest = "".join(x[i:])
            if whole[rest] >= 2 and len(follow["".join(x[:i])]) >= 5:
                cut = True                  # 今日は + まみ
        if cut:
            continue
        if places is not None and places[w] < least:
            if left_out is not None:
                left_out.append((w, n))     # perhaps only one blog uses it
            continue
        out.append((w, n))
    return out


INFO = {}


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--dic", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    ap.add_argument("--min", type=int, default=5)
    ap.add_argument("--nicknames")
    ap.add_argument("--often", type=int, default=5)
    ap.add_argument("--places", type=int, default=5,
                    help="smallest number of blocks of the text in which a "
                    "nickname\nstands before a form of address")
    ap.add_argument("--first", type=int, default=50_000_000,
                    help="characters for the first pass")
    a = ap.parse_args(argv)
    t0 = time.time()
    INFO["numbers"] = info = Numbers(a.dic)
    INFO["nicknames"] = a.nicknames
    work = [(a.files, a.dic, k, a.jobs, a.first) for k in range(a.jobs)]
    fork = multiprocessing.get_context("fork")
    with fork.Pool(a.jobs) as pool:
        c = sum(pool.imap_unordered(contexts, work))
    # weight of a context: log of its share among the neighbors of names,
    # divided by its share among the neighbors of other words. 20 more
    # neighbors, divided like those of both together, draw rare ones to 0.
    size = c.sum(2, keepdims=True)
    both = c.sum(1, keepdims=True)
    more = 20 * size / both.clip(1) * both / size.sum(1, keepdims=True)
    share = (c + more) / size
    w = np.log((share[:, 0] + 1e-9) / (share[:, 1] + 1e-9))
    INFO["weights"] = (w[0], w[1], (0.0, 0.0))
    print("contexts: %.0f s" % (time.time() - t0), flush=True)
    c, before, places = 0, Counter(), Counter()
    with fork.Pool(a.jobs) as pool:
        for x, y, z in pool.imap_unordered(count, work):
            c = c + x
            before.update(y)
            places.update(z)
    n = c[0]
    with gzip.open(a.out, "wt", encoding="utf-8", newline="\n") as f:
        for i in np.flatnonzero(n >= a.min).tolist():
            if i >= nf.UNKNOWN and info.kind[i] != "y":
                h = c[1:1 + len(GROUPS), i].astype(int)
                f.write("%d\t%s\t%s\t%d\t%d\t%s\t%.2f\t%.2f\n" % (
                    i, info.word[i], info.kind[i], n[i], h.sum(),
                    ",".join(map(str, h)), c[-2, i] / n[i], c[-1, i] / n[i]))
    print("%d words, %.0f s" % (n.sum(), time.time() - t0))
    if a.nicknames:
        few = []
        found = nicknames(before, info, a.often, places, a.places, few)
        with open(a.nicknames, "w", encoding="utf-8", newline="\n") as f:
            f.writelines("%s\tN\t%d\t%d\n" % (w, n, places[w])
                         for w, n in found)
        print("%d names and nicknames that are not in the dictionary, %d more "
              "stand in fewer than %d blocks and are left out"
              % (len(found), len(few), a.places))
    return 0


if __name__ == "__main__":
    sys.exit(main())
