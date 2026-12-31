"""names_check.py: checks of yanma on a sample of a corpus. The output contains
text of the corpus.

Commands:
    names_check.py run TEXT --out DIR        masks a text with one sentence per
                                             line and writes counts, the speed
                                             and random samples of each kind of
                                             replacement
    names_check.py at TEXT --out FILE        the frequent words after @
    names_check.py near TEXT --out DIR       what the lines nearby change:
                                             samples of the passages that are
                                             names only with them, and of those
                                             that are names only without them
    names_check.py explain "TEXT" ...
                                             the words of a sentence, their
                                             classes and probabilities, and the
                                             signs with the largest weights

TEXT is a sample that went through the first step: a text with one sentence
per line (subset.txt.gz of names_data.py) or, for the option near, blocks of
lines that follow each other in the corpus (a file .jsonl of names_data.py
blocks). A sample has one line for each replacement:
    NUMBER<tab>sentence with 【the replaced passage】
Read it and write the numbers of the wrong ones into a file.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict

import names_train
from yanma import addresses, dictionary, names
from yanma import finder as nf

APART = 1000        # empty lines between two blocks


def pieces(path, size=4000000, limit=0):
    """The text in pieces of whole lines."""
    op = gzip.open if path.endswith(".gz") else open
    n = 0
    if ".jsonl" in path:
        part = []
        with op(path, "rt", encoding="utf-8") as f:
            for row in f:
                part += [x.replace("\n", " ") + "\n"
                         for x in json.loads(row)["lines"]] + ["\n"] * APART
                if sum(map(len, part)) >= size:
                    yield "".join(part)
                    n += sum(map(len, part))
                    part = []
                    if limit and n >= limit:
                        return
        if part:
            yield "".join(part)
        return
    with op(path, "rt", encoding="utf-8", newline="\n") as f:
        while not limit or n < limit:
            part = "".join(f.readlines(size))
            if not part:
                return
            n += len(part)
            yield part.replace("\r\n", "\n")


def step(a, **more):
    return names.NameStep(dictionary.folder(a.dic), cut=a.cut, **more)


class Sample:
    """A random sample of up to `size` rows for every kind."""

    def __init__(self, size, seed):
        self.size, self.r = size, random.Random(seed)
        self.rows, self.seen = defaultdict(list), Counter()

    def add(self, kind, row):
        self.seen[kind] += 1
        rows = self.rows[kind]
        if len(rows) < self.size:
            rows.append(row)
        else:
            i = self.r.randrange(self.seen[kind])
            if i < self.size:
                rows[i] = row

    def write(self, folder):
        os.makedirs(folder, exist_ok=True)
        for kind, rows in self.rows.items():
            self.r.shuffle(rows)
            with open(os.path.join(folder, kind + ".txt"), "w",
                      encoding="utf-8", newline="\n") as f:
                for i, row in enumerate(rows):
                    f.write("%d\t%s\n" % (i, row))


def show(text, s, e):
    a = text.rfind("\n", 0, s) + 1
    b = text.find("\n", e)
    b = len(text) if b < 0 else b
    return text[a:s] + "【" + text[s:e] + "】" + text[e:b]


def run(a):
    names_ = step(a)
    sample, C = Sample(a.size, 1), Counter()
    size = lines = named = 0
    seconds = 0.0
    for text in pieces(a.text, limit=a.chars):
        t0 = time.process_time()
        spans = names_.spans(text)
        seconds += time.process_time() - t0
        # without the empty lines between two blocks
        rows = [len(x) + 1 for x in text.split("\n") if x]
        size += sum(rows)
        lines += len(rows)
        end = -1
        for s, e, what, kind in spans:
            C[what + "_" + kind] += 1
            sample.add(what + "_" + kind, show(text, s, e))
            if s > end:
                end = text.find("\n", s)
                named += 1
    sample.write(a.out)
    rep = {"characters": size, "sentences": lines,
           "sentences_with_a_replacement": named,
           "seconds": round(seconds, 1),
           "million_characters_per_second": round(size / seconds / 1e6, 2),
           "counts": dict(sorted(C.items()))}
    with open(os.path.join(a.out, "counts.json"), "w",
              encoding="utf-8", newline="\n") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps(rep, indent=1))


def at(a):
    """Words after @ that are frequent, replaced ones and others."""
    word = re.compile("[@＠﹫]([" + names._W + "]{3,24})")
    n, done = Counter(), Counter()
    for text in pieces(a.text):
        spans = set(names.accounts(text))
        for m in word.finditer(text):
            w = m.group(1).translate(addresses.MAP).lower()
            n[w] += 1
            done[w] += m.span(1) in spans
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for w, k in n.most_common():
            if k >= a.least:
                f.write("%d\t%d\t%s\n" % (k, done[w], w))
    print("words", len(n), "places", sum(n.values()), "replaced",
          sum(done.values()))


def near(a):
    """What the lines nearby change."""
    with_, without = step(a), step(a, near=0)
    sample = Sample(a.size, 2)
    both = 0
    for text in pieces(a.text, limit=a.chars):
        new, old = ({x[:2] for x in s.spans(text)
                     if x[2] in ("PERSON", "PUBLIC_PERSON")}
                    for s in (with_, without))
        both += len(new & old)
        for kind, spans in ("new", new - old), ("gone", old - new):
            for s, e in sorted(spans):
                sample.add(kind, show(text, s, e))
    sample.write(a.out)
    print(json.dumps({"in_both": both, **sample.seen}, indent=1))


def explain(a):
    """Why a word is a name or not."""
    folder = dictionary.folder(a.dic)
    finder = nf.Finder(folder, a.weights)
    table = names_train.Table(folder, a.counts, a.groups)
    text = [t.replace("\n", " ") for t in a.text]
    norm, _ = nf.normal("\n".join(text))
    number, start, stop, line = finder.words.cut(norm)
    row, kind = finder.rows(norm, number, start, stop)
    share, _ = finder.shares(finder.scores(row, kind, line,
                                           finder.fine[number]), line)
    data = names_train.Sentences([{"text": t, "ents": []} for t in text],
                                 finder.words, table)
    get, j = finder.weight.get, 0
    for x in data.x:
        for signs in x:
            n = int(number[j])
            w = sorted(((s, get(s)) for s in signs if get(s) is not None),
                       key=lambda v: -abs(v[1]).max())[:a.signs]
            print("%s\t%s\t%.3f\t%s" % (
                norm[start[j]:stop[j]], table.kind[n], share[j],
                "  ".join("%s %.1f/%.1f" % (s, *v) for s, v in w)))
            j += 1
        print()


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "at", "near"):
        p = sub.add_parser(name)
        p.add_argument("text")
        p.add_argument("--out", required=True)
        p.add_argument("--dic")
        p.add_argument("--cut", type=float)
        p.add_argument("--size", type=int, default=200)
        p.add_argument("--chars", type=int, default=0)
        p.add_argument("--least", type=int, default=5)
    p = sub.add_parser("explain")
    p.add_argument("text", nargs="+")
    p.add_argument("--dic")
    p.add_argument("--weights")
    p.add_argument("--counts", help="the same file as for the training")
    p.add_argument("--groups", help="the same file as for the training")
    p.add_argument("--signs", type=int, default=6)
    a = ap.parse_args(argv)
    {"run": run, "at": at, "near": near, "explain": explain}[a.cmd](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
