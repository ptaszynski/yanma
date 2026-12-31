"""names_groups.py: divides words into groups with similar neighbors.

Words that stand between the same words often have a similar meaning: names of
animals, stations, brands, jobs or persons. This program counts in a corpus
without labels which words stand directly before and after every word of the
dictionary (names_dictionary.py), reduces the table of these counts
(singular value decomposition, as in latent semantic analysis) and divides the
words into groups (k-means). There is no neural network. names_train.py uses
the numbers of the groups as signs, so that a word that does not occur in the
labeled sentences is treated like the other words of its groups.

Usage:
    names_groups.py FILE ... --dic FOLDER --out words_groups.tsv.gz
                    [--groups 64 256 1024] [--min 10] [--jobs N]

FILE is a text with one sentence in every line, also compressed (.gz). The
output has one line for every word with at least --min occurrences: the number
of the word, the word, its class, and its groups. Needs numpy and scipy.
"""
from __future__ import annotations

import argparse
import gzip
import multiprocessing
import os
import sys
import time

import numpy as np

from names_count import pieces
from yanma import finder as nf

FREQUENT = 4000             # neighbors that are counted one by one


def cut(a):
    """The numbers of all words of every n-th block, with 0 between lines."""
    paths, folder, k, n = a
    words, out = nf.Words(folder), []
    for text in pieces(paths, k, n):
        number, _, _, line = words.cut(nf.normal(text)[0])
        if not len(number):
            continue
        at = np.flatnonzero(np.diff(line)) + 1
        out.append(np.insert(number.astype(np.int32), at, 0))
        out.append(np.zeros(1, np.int32))
    return np.concatenate(out) if out else np.zeros(0, np.int32)


def all_words(paths, folder, jobs):
    """The numbers of all words of a corpus in one array."""
    fork = multiprocessing.get_context("fork")
    with fork.Pool(jobs) as pool:
        parts = pool.map(cut, [(paths, folder, k, jobs) for k in range(jobs)])
    return np.concatenate([np.zeros(1, np.int32)] + parts)


def read_words(folder):
    """The word and the class of every number."""
    word, kind = [], []
    with gzip.open(os.path.join(folder, "words.tsv.gz"), "rt",
                   encoding="utf-8") as f:
        for line in f:
            n, w, c = line.split("\t")[:3]
            while len(word) < int(n):
                word.append("")
                kind.append("Uy")
            word.append(w)
            kind.append(c)
    return word, kind


def neighbors(number, kind, least):
    """A sparse table: how often every word with at least `least` occurrences
    has a neighbor of each kind. Kinds are the frequent words, the classes of
    the other words, and the edge of a line, for four places."""
    from scipy.sparse import csr_matrix, hstack
    size = len(kind)
    n = np.bincount(number, minlength=size)
    n[0] = 0
    rows = np.flatnonzero(n >= least)
    rows = rows[rows >= nf.UNKNOWN]
    row = np.full(size, -1, np.int64)
    row[rows] = np.arange(len(rows))
    names = sorted(set(kind))
    col = np.array([names.index(c) for c in kind], np.int64) + 1
    col[0] = 0                              # the edge
    top = np.argsort(-n, kind="stable")[:FREQUENT]
    col[top] = np.arange(len(top)) + len(names) + 1
    width = len(names) + 1 + len(top)
    r, c = row[number], col[number]
    empty = number == 0
    parts = []
    for d, w in ((-1, 1.0), (1, 1.0), (-2, .5), (2, .5)):
        a, b = (r[-d:], c[:d]) if d < 0 else (r[:-d], c[d:])
        use = a >= 0
        if abs(d) == 2:                     # not across the end of a line
            use &= ~empty[1:-1]
        key, count = np.unique(a[use] * width + b[use], return_counts=True)
        m = csr_matrix((count.astype(np.float64), (key // width, key % width)),
                       (len(rows), width))
        parts.append((m, w))
    return rows, n[rows], parts, hstack


def vectors(parts, hstack, size):
    """Short vectors for the words: the positive logarithms of (share of a
    neighbor for this word / share for all words), made smaller with a
    singular value decomposition."""
    from scipy.sparse.linalg import svds
    out = []
    for m, w in parts:
        m = m.tocsr()
        total = np.asarray(m.sum(1)).ravel().clip(1)
        c = np.asarray(m.sum(0)).ravel() ** .75
        c = c / c.sum()
        m = m.tocoo()
        v = np.log(m.data / total[m.row] / c[m.col])
        # rare words: draw the values to 0
        v = np.maximum(v, 0) * w * (m.data / (m.data + 1))
        m.data = v
        out.append(m.tocsr())
    m = hstack(out).tocsr().astype(np.float32)
    u, s, _ = svds(m, k=size, random_state=np.random.default_rng(1))
    x = u * np.sqrt(s)
    return x / np.maximum(np.sqrt((x ** 2).sum(1, keepdims=True)), 1e-9)


def kmeans(x, weight, k, seed, rounds=25):
    """The group of every row of x."""
    r = np.random.default_rng(seed)
    p = weight / weight.sum()
    middle = x[r.choice(len(x), k, replace=False, p=p)].copy()
    g = np.zeros(len(x), np.int64)
    for _ in range(rounds):
        for i in range(0, len(x), 20000):
            g[i:i + 20000] = (x[i:i + 20000] @ middle.T).argmax(1)
        new = np.zeros_like(middle)
        np.add.at(new, g, x * weight[:, None])
        size = np.sqrt((new ** 2).sum(1))
        empty = size < 1e-9
        new[empty] = x[r.choice(len(x), int(empty.sum()), p=p)]
        middle = new / np.maximum(np.sqrt((new ** 2).sum(1, keepdims=True)),
                                  1e-9)
    return g


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--dic", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--groups", type=int, nargs="+", default=[64, 256, 1024])
    ap.add_argument("--size", type=int, default=120,
                    help="numbers in the vector of a word")
    ap.add_argument("--min", type=int, default=10)
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    a = ap.parse_args(argv)
    t0 = time.time()
    number = all_words(a.files, a.dic, a.jobs)
    print("%d words, %.0f s" % ((number > 0).sum(), time.time() - t0),
          flush=True)
    word, kind = read_words(a.dic)
    rows, n, parts, hstack = neighbors(number, kind, a.min)
    print("%d words with %d occurrences, %.0f s" % (
        len(rows), a.min, time.time() - t0), flush=True)
    x = vectors(parts, hstack, a.size)
    print("vectors: %.0f s" % (time.time() - t0), flush=True)
    weight = np.sqrt(n.astype(np.float64))
    g = [kmeans(x, weight, k, 5) for k in a.groups]
    with gzip.open(a.out, "wt", encoding="utf-8", newline="\n") as f:
        for i, r in enumerate(rows.tolist()):
            f.write("%d\t%s\t%s\t%s\n" % (r, word[r], kind[r], "\t".join(
                str(int(y[i])) for y in g)))
    print("groups: %.0f s" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
