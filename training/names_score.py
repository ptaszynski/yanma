"""names_score.py: the accuracy of yanma on labeled sentences.

    names_score.py GOLD ... [--dic FOLDER] --log SCORES.json
    names_score.py --table "NAME=SCORES.json" ...

The second form prints a table (Markdown) from the logs of this script and
of names_rules.py.

GOLD are files written by names_data.py build. When they contain one sample of
all sentences and one more sample of sentences with a cue for a name, --share
is the share of sentences with a cue in the corpus. The scores are then
estimates for the whole corpus. The intervals (95%) come from 1,000 samples of
the sentences with replacement.

A name counts as found when the tool replaces exactly the labeled passage,
apart from forms of address and spaces at its ends. `hidden` is the share of
the names of which no character is left, and `partly` the share of the names of
which at least one character was replaced. Names of pets, initials and unclear
cases are left out of the scores.

The option near of the tool needs the lines around a sentence. They come from
the command `names_data.py context` and are given with --context.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

import numpy as np

from yanma import dictionary, names
from yanma.names import trim

NAME = {"PERSON", "PUBLIC", "CONTEXT", "ANIMAL", "NAME"}  # to be marked
SKIP = {"UNCLEAR", "INITIAL"}                        # left out of the scores
KNOWN = {"PUBLIC": 1, "CONTEXT": 1, "PERSON": 0, "ANIMAL": 0}


def read_gold(paths, twice=False):
    """Labeled sentences, with the name of their file. A sentence that occurs
    again is left out, unless `twice` is true."""
    out, seen = [], set()
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if twice or r["text"] not in seen:
                    seen.add(r["text"])
                    r.setdefault("file", os.path.basename(path))
                    out.append(r)
    return out


def count(r, spans):
    """Right and wrong names of one sentence."""
    t, c = r["text"], Counter()
    gold = {trim(t, s, e): k for s, e, k in r["ents"]
            if k in NAME and k != "ANIMAL"}
    free = [(s, e) for s, e, k in r["ents"] if k in SKIP or k == "ANIMAL"]
    pred = {trim(t, s, e) for s, e in spans}
    pred = {x for x in pred if x in gold or
            not any(x[0] < e and s < x[1] for s, e in free)}
    hidden = {i for s, e in pred for i in range(s, e)}
    c["tp"] = len(pred & set(gold))
    c["pred"] = len(pred)
    c["wrong"] = sum(not any(p[0] < e and s < p[1] for s, e in gold)
                     for p in pred)
    for (s, e), k in gold.items():
        full = all(i in hidden for i in range(s, e))
        some = any(i in hidden for i in range(s, e))
        group = "public" if KNOWN.get(k) else "private"
        for x in ("", group + "_"):
            c[x + "gold"] += 1
            c[x + "full"] += full
            c[x + "some"] += some
    return c


KEYS = ("tp", "pred", "wrong", "gold", "full", "some", "private_gold",
        "private_full", "private_some", "public_gold", "public_full",
        "public_some")


def _values(x):
    """The scores for sums of counts (one row for every sample)."""
    x = dict(zip(KEYS, x.T))
    with np.errstate(divide="ignore", invalid="ignore"):
        p, r = x["tp"] / x["pred"], x["tp"] / x["gold"]
        return {"precision": p, "recall": r, "f1": 2 * p * r / (p + r),
                "hidden": x["full"] / x["gold"],
                "partly": x["some"] / x["gold"],
                "hidden_private": x["private_full"] / x["private_gold"],
                "hidden_public": x["public_full"] / x["public_gold"],
                "wrong_share": x["wrong"] / x["pred"]}


def score(rows, found, weights=None, samples=0):
    """Scores for names. With `samples`, also intervals."""
    x = np.array([[c[k] for k in KEYS] for c in map(count, rows, found)],
                 float).reshape(-1, len(KEYS))
    w = np.ones(len(rows)) if weights is None else np.array(weights, float)
    out = {"names": int(x[:, KEYS.index("gold")].sum()),
           "marked": int(x[:, KEYS.index("pred")].sum())}
    for k, v in _values((w @ x)[None]).items():
        v = float(v[0])
        out[k] = round(v, 4) if v == v else (0 if k in (
            "precision", "recall", "f1") else None)
    if samples:
        r = np.random.default_rng(1)
        group = np.array([row.get("stratum", "") for row in rows])
        sums = np.zeros((samples, len(KEYS)))
        for g in np.unique(group):          # the sizes of the groups stay
            i = np.flatnonzero(group == g)
            y = x[i] * w[i, None]
            for a in range(samples):
                sums[a] += y[r.integers(0, len(i), len(i))].sum(0)
        out["intervals"] = {
            k: [round(float(q), 4) for q in np.nanpercentile(v, (2.5, 97.5))]
            for k, v in _values(sums).items() if not np.isnan(v).all()}
    return out


def stratum_weights(rows, share):
    """Weights with which both groups of sentences (with and without a cue)
    have the same share as in the corpus."""
    n = Counter(r["stratum"] for r in rows)
    want = {"cue": share, "quiet": 1 - share}
    return [want[r["stratum"]] * len(rows) / n[r["stratum"]] for r in rows]


def with_context(rows, path=None, near=0, size=100):
    """Texts with up to `size` sentences and the lines around them. The empty
    lines between the sentences keep them apart for the option near of the
    tool. Every text comes as (numbers of the rows, text, first position of
    every sentence)."""
    at, begin, parts, long = [], [], [], 0
    for i, before, after in _around(rows, path):
        head = "".join(x + "\n" for x in before)
        at.append(i)
        begin.append(long + len(head))
        parts.append(head + rows[i]["text"].replace("\n", " ") + "\n" +
                     "".join(x + "\n" for x in after) + "\n" * near)
        long += len(parts[-1])
        if len(at) == size:
            yield at, "".join(parts), np.array(begin, np.int64)
            at, begin, parts, long = [], [], [], 0
    if at:
        yield at, "".join(parts), np.array(begin, np.int64)


def _around(rows, path):
    """(number of a row, lines before it, lines after it)"""
    if not path:
        yield from ((i, [], []) for i in range(len(rows)))
        return
    where = {}
    for i, r in enumerate(rows):
        where.setdefault(r["line"], []).append(i)
    with open(path, encoding="utf-8") as f:
        for x in f:
            # the number of the line is the first value of the object
            for i in where.pop(int(x[x.index(":") + 1:x.index(",")]), ()):
                r = json.loads(x)
                yield i, r["before"], r["after"]
    if where:
        raise ValueError("%d sentences are not in %s" % (len(where), path))


def in_sentences(rows, at, begin, start, stop):
    """Which passages of a text of with_context are in the sentences: (their
    numbers, numbers of the rows, first and last position in the sentence)."""
    k = np.searchsorted(begin, start, "right") - 1
    size = np.array([len(rows[i]["text"]) for i in at], np.int64)
    use = np.flatnonzero((k >= 0) & (start < begin[k] + size[k]))
    k = k[use]
    return use, np.array(at, np.int64)[k], start[use] - begin[k], \
        stop[use] - begin[k]


COLUMNS = (("Precision", "precision"), ("Recall", "recall"), ("F1", "f1"),
           ("Names hidden completely", "hidden"),
           ("Replacements without a name", "wrong_share"))


def table(logs):
    """The scores of a number of logs as a table, in percent with intervals."""
    rows = [["Tool"] + [x for x, _ in COLUMNS]]
    for log in logs:
        name, _, path = log.rpartition("=")
        with open(path, encoding="utf-8") as f:
            log = json.load(f)
        found = log["tools"] if "tools" in log else {
            "" if len(log["scores"]) == 1 else "threshold " + k: v
            for k, v in log["scores"].items()}
        for k, x in found.items():
            row = [" ".join(filter(None, (name, k)))]
            for _, y in COLUMNS:
                row.append("%.1f" % (100 * x[y]))
                if y in x.get("intervals", ()):
                    row[-1] += " (%.1f to %.1f)" % tuple(
                        100 * z for z in x["intervals"][y])
            rows.append(row)
    rows.insert(1, ["---"] * len(rows[0]))
    return "\n".join("| " + " | ".join(r) + " |" for r in rows)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("gold", nargs="*")
    ap.add_argument("--table", nargs="+", metavar="NAME=LOG")
    ap.add_argument("--dic", help="folder with the dictionary and the weights "
                    "(usual: the one that yanma uses)")
    ap.add_argument("--share", type=float, default=0,
                    help="share of the sentences with a cue in the corpus")
    ap.add_argument("--cuts", type=float, nargs="+",
                    help="other values than the one in weights.npz")
    ap.add_argument("--parts-of-words", action="store_true",
                    help="do not extend a name to a whole word in katakana")
    ap.add_argument("--context", help="the lines around the sentences")
    ap.add_argument("--near", type=int, help="lines nearby: the number that "
                    "belongs to weights.npz\n(usual with --context) or 0 "
                    "(usual without --context)")
    ap.add_argument("--samples", type=int, default=1000)
    ap.add_argument("--found", metavar="FILE",
                    help="write the sentences and the names that were found, "
                    "for\n`names_data.py review` (text of the corpus)")
    ap.add_argument("--log")
    a = ap.parse_args(argv)
    if a.table:
        print(table(a.table))
        return 0
    if not a.gold:
        ap.error("files with labels are missing")
    step = names.NameStep(dictionary.folder(a.dic),
                          whole=not a.parts_of_words,
                          near=a.near if a.context else 0)
    rows = read_gold(a.gold, True)
    weights = stratum_weights(rows, a.share) if a.share else None
    out = {"gold": a.gold, "sentences": len(rows), "share_with_cue": a.share,
           "whole_words_in_katakana": not a.parts_of_words, "near": step.near,
           "scores": {}}
    for cut in a.cuts or [step.cut]:
        step.cut = cut
        found, tags = [[] for _ in rows], [{} for _ in rows]
        for at, text, begin in with_context(rows, a.context, step.near):
            got = [x for x in step.spans(text)
                   if x[2] in ("PERSON", "PUBLIC_PERSON")]
            pos = np.array([x[:2] for x in got], np.int64).reshape(-1, 2)
            for j, i, s, e in zip(*(x.tolist() for x in in_sentences(
                    rows, at, begin, pos[:, 0], pos[:, 1]))):
                found[i].append((s, e))
                tags[i][trim(rows[i]["text"], s, e)] = got[j][2]
        x = out["scores"][cut] = score(rows, found, weights, a.samples)
        # the two placeholders, for the names that were found exactly
        n = Counter()
        for r, t in zip(rows, tags):
            for s, e, k in r["ents"]:
                what = t.get(trim(r["text"], s, e))
                if what and k in ("PERSON", "PUBLIC", "CONTEXT"):
                    n[k + " as " + what] += 1
        x["placeholders"] = dict(sorted(n.items()))
        print("cut", cut, json.dumps(x))
        if a.found:
            with open(a.found, "w", encoding="utf-8", newline="\n") as f:
                for r, t in zip(rows, tags):
                    ents = [[*trim(r["text"], *x[:2]), x[2]]
                            for x in r["ents"]]
                    f.write(json.dumps({**r, "ents": ents, "found": sorted(t)},
                                       ensure_ascii=False) + "\n")
    if a.log:
        with open(a.log, "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, indent=1)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
