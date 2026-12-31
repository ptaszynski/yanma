"""names_train.py: computes the weights with which yanma finds names of
persons, from labeled sentences.

The method is a conditional random field (Lafferty et al. 2001), trained with
CRFsuite (package python-crfsuite). The training needs about a minute for ten
thousand sentences on an ordinary computer.

Usage:
    names_train.py GOLD ... --dic FOLDER [--counts words_corpus.tsv.gz]
                   [--groups words_groups.tsv.gz] [--context LINES.jsonl]
                   [--blocks TEXT.jsonl] [--swap] [--introduce N]
                   [--folds 5] [--out FOLDER/weights.npz [--test GOLD ...]]
                   [--log LOG.json]

GOLD are files with labeled sentences, one JSON object in every line:
{"text": "...", "ents": [[first, after the last, type], ...]}. The types that
count as names are PERSON, PUBLIC, CONTEXT, ANIMAL and NAME (see
NAME_GUIDELINES.md). The program first divides the sentences into --folds
parts, finds the names of each part with weights from the other parts, and
prints the accuracy. With --out, it then computes the weights from all
sentences and writes them to this file. With --test, it also prints the
accuracy of these weights for other labeled sentences.

With --context, a logistic regression is computed as well. It decides about
every passage with the probabilities of the same name in the lines nearby.
With --blocks, the training has a second round: the weights and the regression
of the first round find names in lines without labels, and these lines are
added to the labeled sentences (self-training, Yarowsky 1995).

With --swap, the training uses a second copy of every sentence with a name, in
which other names from the dictionary stand in place of the names. The weights
then depend less on the names in the labeled sentences.

With --introduce N, the training uses N made-up greetings and signatures with a
name from the dictionary (こんばんは。まみです。 or by まみ), and the same N
sentences with another word of the labeled sentences in place of the name. In
such places, the authors of blogs mention their own names.
"""
from __future__ import annotations

import argparse
import gzip
import itertools
import json
import os
import random
import sys
import tempfile
import time
from collections import Counter

import numpy as np

from names_count import GROUPS as FORMS
from names_dictionary import HIRAGANA, latin, script
from names_score import NAME, in_sentences, read_gold, score, with_context
from yanma import finder as nf
from yanma import names

PLACES = ("", "-1", "1", "-2", "2")
SCALE = 1500
# with --swap: the shares of Chinese characters, hiragana, katakana and Latin
# letters among the new family names and first names
MIX = (.88, .06, .03, .03), (.45, .30, .13, .12)
# with --introduce: places in which bloggers mention a name
GIVEN = """\
by %s|by%s|By %s|by.%s|by:%s|from %s|From %s|written by %s|photo by %s
%sより|%sより♪|では、また。%s|それではまた明日。 %s|おやすみなさい。%s|以上、%sでした。|%s拝
こんにちは、%sです|こんにちは(^-^)%sです|こんばんは☆%sです|こんばんは。%sです。|おはようございます!%sです♪
おはよう、%sだよ|どーも、%sです|ども、%sです|はじめまして、%sです。|初めまして!%sと言います。
%sと申します。よろしくお願いします。|私は%sです。|僕の名前は%sです。|俺、%s|名前:%s|ニックネーム:%s
%sでした☆|%sでした!|%sですっ|%sでぇす|%sだよん|(%s)|[%s]|…(%s)|%s☆|★%s★|☆%s☆|%s♪|-%s-|*%s*
ブログ担当の%sです|スタッフの%sです|店長の%sです。|新人の%sです!|ママ友の%s|友人の%sが"""


def group(n):
    """A number of persons in six groups."""
    return 0 if n < 1 else 1 if n < 3 else 2 if n < 10 else 3 if n < 40 \
        else 4 if n < 200 else 5


class Table:
    """What is known about the words of the dictionary."""

    def __init__(self, folder, counts=None, groups=None):
        self.word, self.kind, self.more = [], [], []
        with gzip.open(os.path.join(folder, "words.tsv.gz"), "rt",
                       encoding="utf-8") as f:
            at = 0
            for line in f:
                n, w, c, kinds, share, x, y = line.rstrip("\n").split("\t")
                n = int(n)
                while at < n:               # numbers that are not used
                    self.word.append("")
                    self.kind.append("Uy")
                    self.more.append(None)
                    at += 1
                self.word.append(w)
                self.kind.append(c)
                self.more.append((kinds, share, x, y))
                at += 1
        self.counts = corpus_counts(counts) if counts else None
        self.fine = None
        self.groups = {}
        if groups:
            with gzip.open(groups, "rt", encoding="utf-8") as f:
                for line in f:
                    n, w, _, *g = line.rstrip("\n").split("\t")
                    if self.word[int(n)] != w:
                        raise ValueError("%s was made with another "
                                         "dictionary" % groups)
                    self.groups[int(n)] = [
                        "%s=%s" % x for x in zip("uvz", g)]

    def about(self, n):
        """More signs of the word with this number."""
        kinds, share, x, y = self.more[n]
        x, y = group(int(x or 0)), group(int(y or 0))
        out = ["k=" + "".join(c for c in kinds if c in "SMKPNGOC"),
               "d=" + share, "F=%d" % x, "G=%d" % y, "FG=%d%d" % (x, y)]
        if self.counts is not None:
            out += self.counts.get(self.word[n], NOT_COUNTED)
        out += self.groups.get(n, ())
        return out

    def set_fine(self, numbers):
        """Fine classes for the pairs of neighbors: a frequent particle, sign
        or other word of grammar has a class of its own, a form of address
        that of its group, another word that of its group of similar words
        (names_groups.py). The rest have the classes of the dictionary."""
        n = np.bincount(numbers, minlength=len(self.word))
        form = {w: "form%d" % i for i, x in enumerate(FORMS) for w in x}
        often = Counter()
        for i in np.flatnonzero(n).tolist():
            if self.kind[i] in GRAMMAR:
                often[self.word[i], self.kind[i]] += int(n[i])
        names, fine = {"^": 0}, []
        for i, (w, c) in enumerate(zip(self.word, self.kind)):
            if w in form:
                x = form[w]
            elif often.get((w, c), 0) >= LEAST:
                x = "w=" + w
            elif i in self.groups:
                x = self.groups[i][0]
            else:
                x = c
            fine.append(names.setdefault(x, len(names)))
        self.fine = np.array(fine, np.uint16)
        self.n_fine = len(names)


NOT_COUNTED = ["n=0"]
ORDINARY = {"C", "O", "G", "A", "R", "I", "UC", "UO", "UK"}
GRAMMAR = frozenset(["p", "y", "V", "A", "R", "I", "s", "J", "Uy"])
LEAST = 60                  # occurrences of a word with its own fine class


def step(x, limits):
    """The number of limits that x reaches."""
    return sum(x >= y for y in limits)


def corpus_counts(path):
    """Signs of a word from a corpus (names_count.py): how often it occurs, how
    often it stands before a form of address and which form, and whether the
    words before and after it are those that stand next to names."""
    total = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            _, w, _, n, _, h, left, right = line.rstrip("\n").split("\t")
            n = int(n)
            x = total.setdefault(w, np.zeros(8))
            x += [n] + [int(y) for y in h.split(",")] + \
                [n * float(left), n * float(right)]
    out = {}
    for w, x in total.items():
        n, h = x[0], x[1:6]
        share = (h.sum() + .1) / (n + 5)
        r = step(share, (.01, .02, .05, .1, .2, .3, .5))
        k = step(n, (20, 100, 1000, 10000))
        out[w] = ["n=%d" % (k + 1), "r=%d" % r, "rn=%d,%d" % (r, k),
                  "L=%d" % step(x[6] / n, (-.6, -.3, 0, .3, .6)),
                  "R=%d" % step(x[7] / n, (-.6, -.2, .2, .6, 1, 1.5, 2.2, 3)),
                  "a=%d" % (h.argmax() + 1 if h.sum() > 0 else 0)]
    return out


class Sentences:
    """Labeled sentences, cut into words, with the signs of every word."""

    def __init__(self, rows, words, table):
        self.rows = rows
        texts = [r["text"].replace("\n", " ") for r in rows]
        norm, pos = nf.normal("\n".join(texts))
        self.number, self.start, self.stop, line = words.cut(norm)
        size = np.array([len(t) + 1 for t in texts], np.int64)
        self.begin = np.cumsum(size) - size
        # positions in the text, and the words of every sentence
        whole = np.arange(len(norm) + 1) if pos is None else \
            np.append(pos, len("\n".join(texts)))
        self.a, self.b = a, b = whole[self.start], whole[self.stop]
        self.first = np.searchsorted(line, np.arange(len(rows)), "left")
        self.last = np.searchsorted(line, np.arange(len(rows)), "right")
        self.x, self.y = [], []
        if table.fine is None:
            table.set_fine(self.number)
        cache = {}
        for i, r in enumerate(rows):
            at = range(self.first[i], self.last[i])
            info = []
            for j in at:
                n = int(self.number[j])
                w = norm[self.start[j]:self.stop[j]]
                key = n, w if n < nf.UNKNOWN else ""
                if key not in cache:
                    cache[key] = nf.signs(w, table.kind[n], () if n <
                                          nf.UNKNOWN else table.about(n))
                info.append((cache[key], table.kind[n], table.fine[n]))
            self.x.append(sentence_signs(info))
            y = ["O"] * len(info)
            o = int(self.begin[i])
            for s, e, c in r["ents"]:
                if c in NAME:
                    s, e = names.trim(r["text"], s, e)
                    new = "B"
                    for k, j in enumerate(at):
                        if a[j] - o < e and s < b[j] - o:
                            y[k] = new
                            new = "I"
            self.y.append(y)


class OtherNames:
    """Draws family names and first names from the dictionary. A name counts
    with the square root of its number of persons in Wikipedia."""

    def __init__(self, table, seed=1):
        self.rnd = random.Random(seed)
        lists = [{s: {} for s in "chkl"} for _ in MIX]
        known = {w for w, c in zip(table.word, table.kind) if c in "SM"}
        for w, c, more in zip(table.word, table.kind, table.more):
            if more is None or c not in "SMK":
                continue
            s = script(w)
            for x, own, n in zip(lists, "SM", more[2:]):
                n = int(n or 0) ** .5
                if n and s == "c" and c == own:
                    x["c"][w] = n
                elif n and s == "k" and w.translate(HIRAGANA) in known:
                    h = w.translate(HIRAGANA)   # not a foreign name
                    x["k"][w] = x["h"][h] = n
                    x["l"].update(dict.fromkeys(sorted(latin(h)), n))
        self.lists = [{s: (list(x), np.cumsum(list(x.values())).tolist())
                       for s, x in y.items() if x} for y in lists]
        self.mix = [[m if s in y else 0 for s, m in zip("chkl", mix)]
                    for y, mix in zip(self.lists, MIX)]

    def draw(self, i, s=None):
        """A family name (i = 0) or a first name (i = 1), and its script."""
        s = s or self.rnd.choices("chkl", self.mix[i])[0]
        names, sums = self.lists[i][s]
        w = self.rnd.choices(names, cum_weights=sums)[0]
        if s == "l":
            w = self.rnd.choice((w, w.capitalize(), w.upper()))
        return w, s

    def swap(self, r, words):
        """The sentence r with other names. `words` has the first position,
        the position after the end, and the class of every word."""
        text, ents, last = "", [], 0
        for s, e, c in sorted(r["ents"]):
            if s < last:
                return None
            w = r["text"][s:e]
            if c in NAME and "・" not in w:
                kinds = [k for a, b, k in words if a < e and s < b]
                if "P" in kinds or "S" in kinds[:-1]:
                    x, script_ = self.draw(0)
                    y = self.draw(1, None if script_ == "c" else script_)[0]
                    w = x + " " * (script_ == "l") + y
                else:
                    w = self.draw(kinds != ["S"] or r["text"][e:].startswith(
                        ("ちゃん", "たん")))[0]
            text += r["text"][last:s]
            ents.append([len(text), len(text) + len(w), c])
            text += w
            last = e
        return dict(r, text=text + r["text"][last:], ents=ents)


def with_other_names(data, table):
    """The labeled sentences and a copy of all sentences with a name, in which
    the names are others. "of" is the number of the sentence of a copy."""
    other, out = OtherNames(table), list(data.rows)
    for i, r in enumerate(data.rows):
        if any(c in NAME for _, _, c in r["ents"]):
            at = slice(data.first[i], data.last[i])
            o = data.begin[i]
            new = other.swap(r, list(zip(
                (data.a[at] - o).tolist(), (data.b[at] - o).tolist(),
                [table.kind[n] for n in data.number[at].tolist()])))
            if new and new["text"] != r["text"]:
                out.append(dict(new, of=i))
    return out


def introductions(data, table, n):
    """2 n made-up sentences: n sentences with a name, and the same with
    another word in place of the name. "of" is the number of the labeled
    sentence with the other word."""
    other = OtherNames(table, 2)
    rnd = other.rnd
    places = GIVEN.replace("\n", "|").split("|")
    words = [(i, j) for i, y in enumerate(data.y)
             for j, label in zip(range(data.first[i], data.last[i]), y)
             if label == "O" and table.kind[data.number[j]] in ORDINARY]
    out = []
    for k in range(n if words else 0):
        s = places[k % len(places)]
        i, j = rnd.choice(words)
        a, b = data.a[j] - data.begin[i], data.b[j] - data.begin[i]
        out.append({"text": s % data.rows[i]["text"][a:b], "ents": [],
                    "of": i})
        x = rnd.random()                    # 70% first names, 15% full names
        w, script_ = other.draw(int(x < .7))
        if x > .85:
            w += " " * (script_ == "l") + other.draw(
                1, None if script_ == "c" else script_)[0]
        at = s.index("%s")
        out.append({"text": s % w, "ents": [[at, at + len(w), "PERSON"]],
                    "of": i})
    return out


def sentence_signs(info):
    """The signs that count for every word of a sentence."""
    out = []
    n = len(info)
    for i in range(n):
        own, c = info[i][0][0], info[i][1]
        f = list(own)
        for d, which in ((-1, 1), (1, 1), (-2, 2), (2, 2)):
            j = i + d
            f += ["%d%s" % (d, q) for q in info[j][0][which]] \
                if 0 <= j < n else ["%dedge" % d]
        a = info[i - 1][1] if i else "^"
        b = info[i + 1][1] if i + 1 < n else "^"
        f += ["2-%s-%s" % (a, c), "2+%s-%s" % (c, b),
              "3%s-%s-%s" % (a, c, b)]
        a = info[i - 1][2] if i else 0
        b = info[i + 1][2] if i + 1 < n else 0
        c = info[i][2]
        f += ["4-%d-%d" % (a, c), "4+%d-%d" % (c, b)]
        out.append(f)
    return out


def fit(sentences, c1, c2, rounds):
    """The weights: {sign: (begins, goes on)}, compared with "no name", and
    the weights of the steps from label to label."""
    import pycrfsuite
    t = pycrfsuite.Trainer(verbose=False)
    for x, y in sentences:
        if x:
            t.append(pycrfsuite.ItemSequence(x), y)
    t.set_params({"c1": c1, "c2": c2, "max_iterations": rounds,
                  "feature.possible_transitions": True})
    fd, path = tempfile.mkstemp()
    os.close(fd)
    t.train(path)
    g = pycrfsuite.Tagger()
    g.open(path)
    info = g.info()
    os.remove(path)
    w = {}
    at = {"B": (1, 0), "I": (0, 1), "O": (-1, -1)}
    for (sign, label), x in info.state_features.items():
        v = w.setdefault(sign, [0.0, 0.0])
        v[0] += at[label][0] * x
        v[1] += at[label][1] * x
    step = np.zeros((3, 3))
    for (a, b), x in info.transitions.items():
        step["OBI".index(a), "OBI".index(b)] = x
    return w, step


def tables(w, step, table, numbers=None):
    """The arrays of weights.npz. With `numbers`, only the rows of these words
    are computed."""
    k = {c: i for i, c in enumerate(nf.CLASSES)}
    size = len(k)
    if table.fine is None:
        table.set_fine(np.zeros(0, np.int64))
    pair, three = np.zeros((size, size, 4)), np.zeros((size, size, size, 2))
    pair2 = np.zeros((table.n_fine, table.n_fine, 4))
    plain = {}
    for sign, v in w.items():
        if sign.startswith("2-") or sign.startswith("2+"):
            a, b = sign[2:].split("-")
            o = 0 if sign[1] == "-" else 2
            pair[k[a], k[b], o:o + 2] = v
        elif sign.startswith("4-") or sign.startswith("4+"):
            a, b = map(int, sign[2:].split("-"))
            o = 0 if sign[1] == "-" else 2
            pair2[a, b, o:o + 2] = v
        elif sign[0] == "3":
            a, b, c = sign[1:].split("-")
            three[k[a], k[b], k[c]] = v
        else:
            plain[sign] = v
    edge = np.array([plain.pop("%dedge" % d, [0, 0]) for d in (-1, 1, -2, 2)])
    by = [{} for _ in PLACES]
    for sign, v in plain.items():
        p = 2 if sign[0] == "-" else 1 if sign[0] in "12" else 0
        by[PLACES.index(sign[:p])][sign[p:]] = v
    total = len(table.word)
    rows = np.zeros((total, 10), np.float32)
    for n in (range(nf.UNKNOWN, total) if numbers is None else numbers):
        if n < nf.UNKNOWN or table.more[n] is None:
            continue
        own, near, far = nf.signs(table.word[n], table.kind[n],
                                  table.about(n))
        r = [0.0] * 10
        for i, xs in ((0, own), (1, near), (2, near), (3, far), (4, far)):
            get = by[i].get
            for x in xs:
                v = get(x)
                if v is not None:
                    r[2 * i] += v[0]
                    r[2 * i + 1] += v[1]
        rows[n] = r
    kind = np.array([k[c] for c in table.kind], np.uint8)
    return dict(rows=rows, kind=kind, edge=edge, pair=pair, three=three,
                step=step, plain=plain, fine=table.fine, pair2=pair2)


def save(path, t, head):
    q = np.clip(np.rint(t["rows"] * SCALE), -32767, 32767).astype(np.int16)
    q = np.ascontiguousarray(q)
    v = q.view([("", np.int16)] * q.shape[1]).ravel()
    _, first, row = np.unique(v, return_index=True, return_inverse=True)
    names = "\n".join(t["plain"])
    np.savez_compressed(
        path, table=q[first], row=row.astype(np.uint32).ravel(),
        kind=t["kind"], edge=t["edge"].astype(np.float32),
        pair=t["pair"].astype(np.float32),
        three=t["three"].astype(np.float32), fine=t["fine"],
        pair2=t["pair2"].astype(np.float32),
        step=t["step"].astype(np.float32),
        signs=np.frombuffer(names.encode("utf-8"), np.uint8),
        weights=np.array(list(t["plain"].values()), np.float32),
        head=np.frombuffer(json.dumps(dict(head, scale=SCALE)).encode(),
                           np.uint8))


def near_signs(finder, rows, path, lines):
    """All passages of the sentences that may be names, with the signs of the
    lines nearby: (numbers of the rows, first and last positions, signs)."""
    out = []
    for at, text, begin in with_context(rows, path, lines):
        start, stop, _, x = names.passages(finder.find, text, lines)
        use, i, s, e = in_sentences(rows, at, begin, start, stop)
        out.append((i, s, e, x[use]))
    return [np.concatenate(x) for x in zip(*out)]


def regression(x, y, l2=1.0):
    """The weights of a logistic regression (Newton's method)."""
    w = np.zeros(x.shape[1])
    for _ in range(50):
        p = 1 / (1 + np.exp(-x @ w))
        h = (x * (p * (1 - p))[:, None]).T @ x + l2 * np.eye(len(w))
        d = np.linalg.solve(h, x.T @ (p - y) + l2 * w)
        w -= d
        if abs(d).max() < 1e-7:
            break
    return w


# Lines without labels: a passage with at least the probability SURE is taken
# as a name, one with at most NO is not, and a line with a passage between them
# is left out.
SURE, NO = .7, .12
KINDS = ("changed", "names", "none")


def second_text(finder, near, path, sizes, seed=0, batch=50):
    """Sentences without labels (names_data.py blocks) with the names that the
    weights find there together with the lines nearby. `sizes` has the
    numbers of sentences of three kinds: the lines nearby changed the decision
    about a passage, other sentences with names, sentences without names."""
    lines, weights = near["lines"], np.array(near["weights"])
    got, seen = [[], [], []], set()
    rnd = random.Random(seed)
    with open(path, encoding="utf-8") as f:
        while True:
            texts = []
            for x in itertools.islice(f, batch):
                texts += [t.replace("\n", " ") for t in json.loads(x)["lines"]]
                texts += [""] * lines
            if not texts:
                break
            begin = np.cumsum([0] + [len(t) + 1 for t in texts])
            text = "\n".join(texts) + "\n"
            start, stop, share, x = names.passages(finder.find, text, lines)
            p = 1 / (1 + np.exp(-x @ weights))
            line = np.searchsorted(begin, start, "right") - 1
            unsure = set(line[(p > NO) & (p < SURE)].tolist())
            changed = set(line[((p >= SURE) & (share < SURE)) |
                               ((p <= NO) & (share > .2))].tolist())
            ents = {}
            for i in np.flatnonzero(p >= SURE).tolist():
                n = int(line[i])
                ents.setdefault(n, []).append(
                    [int(start[i] - begin[n]), int(stop[i] - begin[n]),
                     "NAME"])
            for n, t in enumerate(texts):
                if len(t) < 4 or n in unsure or t in seen:
                    continue
                kind = 0 if n in changed else 1 if n in ents else 2
                if kind == 2 and rnd.random() > .02:
                    continue
                seen.add(t)
                got[kind].append({"text": t, "ents": ents.get(n, []),
                                  "file": KINDS[kind]})
    out = []
    for x, n in zip(got, sizes):
        rnd.shuffle(x)
        out += x[:n]
    return out, [len(x) for x in got]


def near_model(rows, found, folds, lines, log):
    """The weights for the signs of the lines nearby. `found` has the output
    of near_signs for the parts of the sentences. The scores come from weights
    that were computed without the part itself. These weights and the names
    are given back as well."""
    part = np.concatenate([np.full(len(x[0]), k) for k, x in found.items()])
    i, s, e, x = (np.concatenate([v[j] for v in found.values()])
                  for j in range(4))
    gold = [{names.trim(r["text"], a, b) for a, b, c in r["ents"]
             if c in NAME} for r in rows]
    spans = list(zip(i.tolist(), s.tolist(), e.tolist()))
    y = np.array([names.trim(rows[k]["text"], a, b) in gold[k]
                  for k, a, b in spans], float)
    p, without = np.zeros(len(y)), []
    for k in range(folds):
        at = part == k
        without.append({"lines": lines, "weights": regression(x[~at], y[~at])})
        p[at] = 1 / (1 + np.exp(-x[at] @ without[k]["weights"]))
    log["near"] = {"lines": lines, "passages": len(y), "cuts": {}}
    f1, marked = {}, {}
    for cut in [round(.05 * n, 2) for n in range(2, 13)]:
        names_ = marked[cut] = [[] for _ in rows]
        for j in np.flatnonzero(p >= cut).tolist():
            names_[spans[j][0]].append(spans[j][1:])
        out = {}
        files = sorted({r["file"] for r in rows})
        for f in files + (["all"] if len(files) > 1 else []):
            at = [k for k, r in enumerate(rows) if f in ("all", r["file"])]
            out[f] = score([rows[k] for k in at], [names_[k] for k in at])
        log["near"]["cuts"][cut] = out
        f1[cut] = out[f]["f1"]
        show("near %.2f " % cut, out)
    # a missed name is worse than a wrong one: the smallest cut that is almost
    # as good as the best
    cut = min(c for c, v in f1.items() if v >= max(f1.values()) - .01)
    return {"lines": lines, "low": names.LOW, "cut": cut,
            "signs": list(names.NEARBY),
            "weights": [round(float(v), 4) for v in regression(x, y)]}, \
        without, marked[cut]


def show(title, out):
    print(title + "  ".join(
        "%s P%.3f R%.3f F%.3f h%.3f" % (
            f.split(".")[0], x["precision"], x["recall"], x["f1"],
            x["hidden"]) for f, x in out.items()), flush=True)


CUTS = [.1, .2, .3, .4, .5, .6]
WORK = {}


def compute(use, path, finder=None, near=None, seed=0):
    """Compute the weights from the sentences `use` and write them to `path`.
    With the weights of the first round (finder, near), sentences without
    labels are added."""
    a, data, table = WORK["args"], WORK["data"], WORK["table"]
    sentences = [(data.x[i], data.y[i]) for i in use]
    more, counts = [], []
    if finder is not None:
        more, counts = second_text(finder, near, a.blocks, a.sizes, seed)
        more = Sentences(more, WORK["words"], table)
        more = list(zip(more.x, more.y))
    w, step = fit(sentences + more, a.c1, a.c2, a.rounds)
    save(path, tables(w, step, table), dict(WORK["head"], signs=len(w)))
    return len(w), counts


def one_part(k):
    """Weights from all parts except k, and the names of part k."""
    a, data, first = WORK["args"], WORK["data"], WORK.get("first")
    use = [i for i, r in enumerate(data.rows) if r.get("of", i) % a.folds != k]
    held = [i for i, r in enumerate(data.rows) if "of" not in r and
            i % a.folds == k]
    path = os.path.join(WORK["folder"], "%d.npz" % k)
    if first:
        compute(use, path, nf.Finder(a.dic, path), first[k], k)
    else:
        compute(use, path)
    finder = nf.Finder(a.dic, path)
    rows = [data.rows[i] for i in held]
    near = None
    if a.context:
        i, *rest = near_signs(finder, rows, a.context, a.near)
        near = [np.array(held, np.int64)[i], *rest]
    return k, held, [finder.find_lines([r["text"] for r in rows], cut)
                     for cut in CUTS], near


def all_parts(rows, log):
    """The names of every sentence, found with weights from the other parts,
    and the weights for the lines nearby."""
    import multiprocessing
    a = WORK["args"]
    files = sorted({r["file"] for r in rows})
    found, near = {}, {}
    with multiprocessing.get_context("fork").Pool(a.jobs) as pool:
        for k, held, got, x in pool.imap_unordered(one_part, range(a.folds)):
            for j, i in enumerate(held):
                found[i] = [y[j] for y in got]
            near[k] = x
    log["cuts"] = {}
    for c, cut in enumerate(CUTS):
        out = {}
        for f in files + (["all"] if len(files) > 1 else []):
            at = [i for i, r in enumerate(rows) if f in ("all", r["file"])]
            out[f] = score([rows[i] for i in at], [found[i][c] for i in at])
        log["cuts"][cut] = out
        show("cut %.2f  " % cut, out)
    if not a.context:
        c = CUTS.index(a.held_cut)
        return None, None, [found[i][c] for i in range(len(rows))]
    return near_model(rows, dict(sorted(near.items())), a.folds, a.near, log)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("gold", nargs="+")
    ap.add_argument("--dic", required=True)
    ap.add_argument("--counts", help="output of names_count.py")
    ap.add_argument("--groups", help="output of names_groups.py")
    ap.add_argument("--swap", action="store_true",
                    help="a second copy of the sentences with other names")
    ap.add_argument("--introduce", type=int, default=0, metavar="N",
                    help="N made-up greetings and signatures with a name, and "
                    "N with\nanother word")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--c1", type=float, default=0.05)
    ap.add_argument("--c2", type=float, default=0.5)
    ap.add_argument("--rounds", type=int, default=80)
    ap.add_argument("--cut", type=float, help="smallest probability of a "
                    "name when the lines nearby\nare not used")
    ap.add_argument("--context", help="the lines around the sentences "
                    "(names_data.py context): compute\nweights for the same "
                    "name in the lines nearby as well")
    ap.add_argument("--near", type=int, default=300,
                    help="how many lines before and after")
    ap.add_argument("--jobs", type=int, default=min(5, os.cpu_count() or 1))
    ap.add_argument("--test", nargs="*", default=[])
    ap.add_argument("--out")
    ap.add_argument("--log")
    ap.add_argument("--held", metavar="FILE",
                    help="the labeled sentences with the names that were "
                    "found\nwith weights from the other parts (for "
                    "names_data.py review)")
    ap.add_argument("--held-cut", type=float, default=.4, choices=CUTS)
    ap.add_argument("--blocks", help="blocks of lines without labels "
                    "(names_data.py blocks): a second\nround of the training "
                    "with the names that the first round finds\nthere "
                    "together with the lines nearby (needs --context)")
    ap.add_argument("--sizes", type=int, nargs=3, default=[6000, 4000, 2000],
                    metavar="N", help="numbers of sentences without labels: "
                    "changed by the lines\nnearby, with other names, without "
                    "names")
    a = ap.parse_args(argv)
    if a.blocks and not (a.context and a.folds > 1):
        ap.error("--blocks needs --context and --folds")
    if a.test and not a.out:
        ap.error("--test needs --out")
    t0 = time.time()
    rows = read_gold(a.gold)
    table = Table(a.dic, a.counts, a.groups)
    words = nf.Words(a.dic)
    data = Sentences(rows, words, table)
    if a.swap or a.introduce:
        more = introductions(data, table, a.introduce)
        data = Sentences((with_other_names(data, table) if a.swap else rows)
                         + more, words, table)
    head = {"cut": a.cut or .4, "sentences": len(rows), "swap": a.swap,
            "introduce": a.introduce, "second_round": bool(a.blocks)}
    print("%d sentences, %d words, %.0f s" % (
        len(data.rows), len(data.number), time.time() - t0), flush=True)
    log = {"sentences": len(rows)}
    first = near = None
    with tempfile.TemporaryDirectory() as folder:
        WORK.clear()
        WORK.update(args=a, data=data, table=table, words=words, head=head,
                    folder=folder)
        if a.folds > 1:
            near, without, found = all_parts(rows, log)
            print("%.0f s" % (time.time() - t0), flush=True)
        if a.blocks:
            path = os.path.join(folder, "first.npz")
            compute(range(len(data.rows)), path)
            first = nf.Finder(a.dic, path), near
            WORK["first"] = without
            log = {"sentences": len(rows), "first_round": log}
            print("second round", flush=True)
            near, _, found = all_parts(rows, log)
            print("%.0f s" % (time.time() - t0), flush=True)
    if near:
        head["near"] = near
    if a.held:
        with open(a.held, "w", encoding="utf-8", newline="\n") as f:
            for i, r in enumerate(rows):
                r = dict(r, id=r.get("id", i), found=found[i])
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if a.out:
        path = a.out
        n, counts = compute(range(len(data.rows)), path, *(first or ()))
        if counts:
            log["sentences_without_labels"] = dict(zip(KINDS, [
                {"found": x, "used": min(x, y)}
                for x, y in zip(counts, a.sizes)]))
        print("%s: %d signs, %.0f s" % (path, n, time.time() - t0),
              flush=True)
        if a.test:
            finder = nf.Finder(a.dic, path)
            for f in a.test:
                test = read_gold([f])
                x = score(test, finder.find_lines([r["text"] for r in test]))
                print(os.path.basename(f), x, flush=True)
                log[os.path.basename(f)] = x
    if a.log:
        with open(a.log, "w", encoding="utf-8", newline="\n") as f:
            json.dump(log, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
