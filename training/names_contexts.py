"""names_contexts.py: reduces the table of the costs of neighboring words.

The dictionary of Sudachi has 5,981 kinds of contexts, so that its table has
36 million numbers (72 MB). This is much larger than the fast memory of a
processor, so MeCab has to wait for it. This program combines contexts with
similar rows and similar columns. A row may differ from the row of its group
by a constant, which is then added to the costs of the words with this
context.

Usage:
    names_contexts.py TEXT --sources SOURCES --dic FOLDER --groups 400
                      --out contexts.npz

SOURCES needs the file matrix.def.zip as well, from the same site as the other
sources (SITE in names_dictionary.py). TEXT is any Japanese text with one
sentence per line. It only shows how often the contexts occur.
names_dictionary.py uses contexts.npz in place of the large table.
"""
from __future__ import annotations

import argparse
import gzip
import os
import sys
import time

import numpy as np

import names_dictionary as nd
from yanma import finder as nf


def frequencies(text, dic, best, size):
    """How often every context occurs in a text: (right context of a word,
    left context of a word)."""
    words = nf.Words(dic)
    number = words.cut(nf.normal(text)[0])[0]
    count = np.bincount(number, minlength=1)
    right, left = np.zeros(size), np.zeros(size)
    seen = {}
    with gzip.open(os.path.join(dic, "words.tsv.gz"), "rt",
                   encoding="utf-8") as f:
        for line in f:
            n, w, c = line.split("\t")[:3]
            n = int(n)
            if n < len(count) and count[n]:
                seen[w, c] = count[n]
    # a word with more than one context: divided by the costs
    by = {}
    for (w, a, b, c), cost in best.items():
        if (w, c) in seen:
            by.setdefault((w, c), []).append((a, b, cost))
    for k, v in by.items():
        p = np.exp(-(np.array([x[2] for x in v]) - min(x[2] for x in v))
                   / 700)
        for (a, b, _), q in zip(v, p / p.sum() * seen[k]):
            left[a] += q
            right[b] += q
    return right, left


def groups(m, weight, other, k, rounds=12):
    """Divides the rows of m into k groups. Returns the group of every row
    and the constant of every row."""
    top = np.argsort(-other)[:1200]
    w = other[top] / other[top].sum()
    x = m[:, top].astype(np.float32)
    mean = x @ w.astype(np.float32)
    x -= mean[:, None]
    x *= np.sqrt(w).astype(np.float32)
    f = weight + 1e-3
    middle = x[np.argsort(-f)[:k]].copy()
    for _ in range(rounds):
        d = (middle ** 2).sum(1)[None] - 2 * x @ middle.T
        g = d.argmin(1)
        for i in np.unique(g):
            at = g == i
            middle[i] = np.average(x[at], axis=0, weights=f[at])
    # in MeCab, the beginning and the end of a sentence have the number 0
    swap = np.arange(k)
    swap[g[0]], swap[0] = 0, g[0]
    return swap[g], mean


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("text")
    ap.add_argument("--sources", required=True)
    ap.add_argument("--dic", required=True)
    ap.add_argument("--groups", type=int, default=400)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    t = time.time()
    m = nd.read_table(a.sources)
    print("table: %.0f s" % (time.time() - t), flush=True)
    best = {}
    for w, left, right, cost, c, _ in nd.lexicon(a.sources):
        key = w, left, right, c
        best[key] = min(cost, best.get(key, cost))
    with open(a.text, encoding="utf-8") as f:
        right, left = frequencies(f.read(), a.dic, best, len(m))
    print("frequencies: %.0f s" % (time.time() - t), flush=True)
    m = m.astype(np.float32)
    gr, cr = groups(m, right, left, a.groups)       # rows: the word before
    gl, cl = groups(m.T, left, right, a.groups)     # columns: the word after
    # the small table: the mean of the costs without the constants
    base = float((right / right.sum()) @ m @ (left / left.sum()))
    y = m - cr[:, None] - cl[None] + base
    fr, fl = right + 1e-3, left + 1e-3
    pr = np.zeros((a.groups, len(m)), np.float32)
    pr[gr, np.arange(len(m))] = fr / np.bincount(
        gr, weights=fr, minlength=a.groups)[gr]
    pl = np.zeros((a.groups, len(m)), np.float32)
    pl[gl, np.arange(len(m))] = fl / np.bincount(
        gl, weights=fl, minlength=a.groups)[gl]
    small = pr @ y @ pl.T
    # what changes: the mean difference, weighted by the frequencies
    back = small[gr][:, gl]
    p = np.outer(fr / fr.sum(), fl / fl.sum())
    print("mean difference of the costs: %.0f, %.0f s" % (
        float((p * np.abs(back - y)).sum()), time.time() - t))
    np.savez_compressed(
        a.out, before=gr.astype(np.uint16), after=gl.astype(np.uint16),
        add_before=np.rint(cr - base / 2).astype(np.int32),
        add_after=np.rint(cl - base / 2).astype(np.int32),
        table=np.clip(np.rint(small), -32767, 32767).astype(np.int16))
    return 0


if __name__ == "__main__":
    sys.exit(main())
