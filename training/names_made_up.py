"""names_made_up.py: tests yanma with made-up names in constructed sentences.

    names_made_up.py [--dic FOLDER] [--persons persons.tsv.gz] [--complete]
                     [--cut CUT] [--log FILE.json] [--missed N]

Family names and first names are drawn from the list of persons in the
Japanese Wikipedia, frequent names more often than rare ones, and a full name
is put together from both by chance. Two rows of the table have only rare
names (one to five persons with this name), because a rare name can identify
a person. Every kind of name is tested in sentences with a form of
address (さん, ちゃん, くん, 先生, たん), before other words that blogs put after a
name (姉, ママ, っち), in sentences without such a word, and in greetings and
signatures, where the authors of blogs mention their own names.

The table shows the share of the names of which no character is left. The test
needs no text of the corpus, so everybody can repeat it. It does not replace
the test on labeled sentences: the sentences are short and simple, and wrong
replacements are not counted. --missed prints the N most frequent names that
were missed for every row.

Without --complete, the names come from the CRF alone (yanma.finder). With it,
they come from the complete step for names (yanma.names.NameStep), as if the
same name did not stand in any other line, but --others N other names (100 is
the median in the YACIS corpus).
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import re
import sys
from collections import Counter

import numpy as np

from names_dictionary import latin
from yanma import dictionary, names
from yanma.finder import Finder

HERE = os.path.dirname(os.path.abspath(__file__))
SENTENCES = {
    "before さん, ちゃん": (
        "昨日、%sさんと会った。", "%sちゃんと遊んだ♪", "%sくんの誕生日", "%s先生の授業は楽しい",
        "%sさんちに行ってきました", "今日も%sたんはかわいい"),
    "before 姉, ママ, っち": (
        "昨日は%s姉と会ったよ", "%sママは元気かな", "%sパパが車で来た", "%sっちと遊んだ☆",
        "%sおばちゃんにもらった", "%sんちに行った"),
    "in a sentence": (
        "%sが来た。", "今日は%sと買い物に行きました", "%sへ", "%s、おめでとう!", "久しぶりに%sに会った",
        "うちの%sは元気です", "担当は%sでした。", "友達の%sと一緒に遊んだ"),
    "greeting, signature": (
        "どうも%sです☆", "こんばんは、%sです。今日は寒い!", "今日の日記は%sでした♪", "はじめまして、%sと申します。",
        "以上、%sがお送りしました", "ではまたね by %s", "おしまい。%sより", "また遊ぼうね(%s)")}
KANJI, KANA = re.compile("[一-鿿々]+"), re.compile("[ぁ-ゖー]{2,}")
KATAKANA = {i: i + 0x60 for i in range(0x3041, 0x3097)}


def read(path):
    """({family name: persons}, {first name: persons})."""
    out = {}, {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            w, *n = line.rstrip("\n").split("\t")
            for table, k in zip(out, map(int, n)):
                if k:
                    table[w] = k
    return out


def make(family, first, n, seed=1):
    """{kind: n made-up names}."""
    rnd = random.Random(seed)

    def draw(names, ok, rare=False):
        names = {w: k for w, k in names.items() if ok(w)
                 and (not rare or k <= 5)}
        return rnd.choices(list(names), None if rare else names.values(), k=n)

    def kanji_or_kana(w):
        return KANJI.fullmatch(w) or KANA.fullmatch(w)

    kana = draw(first, KANA.fullmatch)
    letters = [rnd.choice(sorted(latin(w))) for w in
               draw(first, lambda w: KANA.fullmatch(w) and latin(w))]
    return {
        "full name": [a + b for a, b in zip(draw(family, KANJI.fullmatch),
                                            draw(first, kanji_or_kana))],
        "full name, rare": [
            a + b for a, b in zip(draw(family, KANJI.fullmatch, True),
                                  draw(first, kanji_or_kana, True))],
        "family name": draw(family, KANJI.fullmatch),
        "family name, rare": draw(family, KANJI.fullmatch, True),
        "first name in kanji": draw(first, KANJI.fullmatch),
        "first name in hiragana": kana,
        "first name in katakana": [w.translate(KATAKANA) for w in kana],
        "first name in Latin letters": [
            rnd.choice((str.lower, str.capitalize, str.upper))(w)
            for w in letters]}


def hidden(find_lines, names, sentence, cut):
    """For every name: is no character of it left?"""
    at = sentence.index("%s")
    out = []
    for w, found in zip(names, find_lines([sentence % w for w in names],
                                          cut)):
        gone = {i for s, e, *_ in found for i in range(s, e)}
        out.append(gone.issuperset(range(at, at + len(w))))
    return out


def complete(folder, cut, others):
    """A function like Finder.find_lines for the complete step."""
    step = names.NameStep(folder, cut=cut)
    # with an empty line between two sentences, no sentence sees another one
    step.near = min(step.near, 1)
    if step.near:                       # `others` names in the lines nearby
        w = step.weights = step.weights.copy()
        i = names.NEARBY.index("names")
        w[names.NEARBY.index("one")] += w[i] * np.log1p(others)
        w[i] = 0

    def find_lines(texts, _):
        begin = np.cumsum([0] + [len(t) + 2 for t in texts])
        out = [[] for _ in texts]
        for s, e, *_ in step.spans("\n\n".join(texts)):
            i = int(np.searchsorted(begin, s, "right")) - 1
            out[i].append((s - int(begin[i]), e - int(begin[i])))
        return out
    return find_lines, step.cut


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--dic", help="folder with the dictionary and the weights "
                    "(usual: the one that yanma uses)")
    ap.add_argument("--persons", default=os.path.join(HERE, "persons.tsv.gz"))
    ap.add_argument("--cut", type=float,
                    help="lowest probability of a name (default: the one that "
                    "is stored with the weights)")
    ap.add_argument("--n", type=int, default=2000,
                    help="names of each kind in each sentence (default 2000)")
    ap.add_argument("--complete", action="store_true")
    ap.add_argument("--others", type=int, default=100, metavar="N")
    ap.add_argument("--log")
    ap.add_argument("--missed", type=int, default=0)
    a = ap.parse_args(argv)
    folder = dictionary.folder(a.dic)
    if a.complete:
        find_lines, cut = complete(folder, a.cut, a.others)
    else:
        finder = Finder(folder)
        find_lines, cut = finder.find_lines, a.cut or finder.cut
    log = {}
    print("| made-up names | %s |\n%s" % (
        " | ".join(SENTENCES), "|---" * (len(SENTENCES) + 1) + "|"))
    for kind, made in make(*read(a.persons), a.n).items():
        row, missed = log.setdefault(kind, {}), Counter()
        for sentence in sum(SENTENCES.values(), ()):
            ok = hidden(find_lines, made, sentence, cut)
            row[sentence] = sum(ok) / len(ok)
            missed.update(w for w, x in zip(made, ok) if not x)
        print("| %s |" % kind, " | ".join(
            "%.1f%%" % (100 * sum(row[s] for s in group) / len(group))
            for group in SENTENCES.values()), "|")
        if a.missed:
            print("   missed:", " ".join(
                w for w, _ in missed.most_common(a.missed)))
    if a.log:
        with open(a.log, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"cut": cut, "complete": a.complete, "n": a.n,
                       "hidden": log}, f, indent=1, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
