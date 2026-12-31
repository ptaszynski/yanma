"""names_data.py: samples and labels for the training and the test.

Commands:
    names_data.py sample CORPUS --out DIR   draw the samples in one pass
    names_data.py show FILE FROM TO         print sentences for labeling
    names_data.py check FILE LABELS         check labels, list open cases
    names_data.py build FILE LABELS --out F labels as positions (JSON lines)
    names_data.py labels GOLD --out F       the opposite: the label file from
                                            the positions
    names_data.py compare FILE L1 L2        differences between two labelings
    names_data.py review FILE ...           differences between the labels and
                                            the names that were found with
                                            weights from other sentences (the
                                            file --held of names_train.py)
    names_data.py positions GOLD ... --out F
                                            the labels without the text: the
                                            number of the line in the corpus
                                            and the positions of the names
    names_data.py restore F CORPUS --out DIR
                                            the opposite: reads the sentences
                                            from the corpus again
    names_data.py context CORPUS FILE ... --out F
                                            the lines around the sentences of
                                            these files, for the option
                                            --context of names_train.py and
                                            names_score.py
    names_data.py blocks CORPUS --far FILE ... --out F
                                            random blocks of lines without
                                            labels, far from the sentences of
                                            these files, for the option
                                            --blocks of names_train.py

The command sample writes random samples without overlap. They depend only on
the seed and the number of the line:
    test.jsonl       sentences for the test set, a simple random sample
    test_cue.jsonl   a second test set, only from the sentences in which a
                     simple method finds a possible name (a cue). It contains
                     more names, because names are rare.
    train.jsonl      sentences for the training set, with and without a cue
    subset.txt.gz    about 1% of all sentences, the material for development.
                     Sentences of the test sets are left out here.
    blocks.txt.gz    blocks of 200 lines that follow each other, for tests of
                     the option near
CORPUS is a text in UTF-8 with one sentence in every line, also compressed
(.gz). Web addresses, e-mail addresses, telephone numbers and bank accounts are
replaced first (yanma.contacts), so that the training sees the same text as the
finished tool. With --unchanged, this step is left out.

All files contain text of the corpus, except those of the command positions.

Labels are a text file with one line for each sentence with a name:
    NUMBER<tab>CODE NAME;NAME<tab>CODE NAME
A name counts at every place of the sentence where it occurs. NAME#2 means
only the second place. The codes are explained in NAME_GUIDELINES.md. A
sentence without a line contains no name.

The page for a person who checks the labels is a separate program:
https://github.com/ptaszynski/offline-annotator
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter

import numpy as np

from yanma import contacts
from yanma.files import place

CODES = {"P": "PERSON", "F": "PUBLIC", "G": "CONTEXT", "C": "CHARACTER",
         "T": "ANIMAL", "I": "INITIAL", "X": "IN_OTHER_NAME", "U": "UNCLEAR",
         "@": "USER", "A": "ADDRESS", "B": "BANK"}

HON = "さん|ちゃん|くん|君|さま|様|氏|先生|先輩|選手|監督|社長|たん|っち|殿|嬢|サン|チャン|クン"
CUE = re.compile(r"[一-鿿々ヶァ-ヶー]{1,10}(?:" + HON + r")"
                 r"|[ぁ-ん]{2,8}(?:さん|ちゃん|くん|君|氏|様|たん)"
                 r"|[A-Za-zＡ-Ｚａ-ｚ]{2,15}(?:さん|ちゃん|くん|君|氏|様)"
                 r"|[@＠]")


def mix(n, seed):
    """Pseudorandom numbers between 0 and 1 for the line numbers n."""
    z = n.astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15) + \
        np.uint64((seed * 0xD1342543DE82EF95 + 0x632BE59BD9B4E019) % 2 ** 64)
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return (z ^ (z >> np.uint64(31))).astype(np.float64) / 2.0 ** 64


BLOCK = 200         # lines that follow each other in blocks.txt.gz


def whole_lines(stream, chunk=1 << 24):
    """Yield (number of the first line, text, positions of the line breaks)
    for pieces of whole lines."""
    rest = b""
    first = 0
    while True:
        buf = stream.read(chunk)
        data = rest + buf
        if buf:
            cut = data.rfind(b"\n") + 1
            data, rest = data[:cut], data[cut:]
        else:
            rest = b""
            if data and not data.endswith(b"\n"):
                data += b"\n"
        if data:
            ends = np.flatnonzero(np.frombuffer(data, np.uint8) == 10)
            yield first, data, ends
            first += len(ends)
        if not buf:
            return


def line_of(data, ends, k):
    r"""Line number k of a piece without its end (\n or \r\n)."""
    return data[int(ends[k - 1]) + 1 if k else 0:int(ends[k])] \
        .removesuffix(b"\r")


def lines_with_numbers(stream, seed, limit, blocks=0.0):
    """Yield (line number, random number, line, in a block) for every line
    whose random number is below the limit and for every line of the chosen
    blocks (a share of all blocks), and at the end the number of lines."""
    total = 0
    for first, data, ends in whole_lines(stream):
        no = np.arange(first, first + len(ends))
        r = mix(no, seed)
        inside = mix(no // BLOCK, seed + 1) < blocks
        for i in np.flatnonzero((r < limit) | inside).tolist():
            yield first + i, float(r[i]), line_of(data, ends, i), \
                bool(inside[i])
        total = first + len(ends)
    yield total, None, None, False


class Corpus:
    """The bytes of a corpus file, decompressed by a separate process."""

    def __init__(self, path):
        self.proc = None
        packed = path.endswith(".gz")
        tool = shutil.which("pigz") or shutil.which("gzip")
        if packed and tool:
            self.proc = subprocess.Popen(
                [tool, "-dc", path], stdout=subprocess.PIPE, bufsize=1 << 22)
            self.stream = self.proc.stdout
        else:
            self.stream = (gzip.open if packed else open)(path, "rb")

    def close(self):
        self.stream.close()
        if self.proc is not None and self.proc.wait() != 0:
            raise OSError("decompression failed")


def mecab_person(texts, dic=None):
    """For every text, True when MeCab with IPADIC finds a person."""
    cmd = ["mecab"] + (["-d", dic] if dic else []) + \
        ["-F", "%f[2] ", "-U", "? ", "-E", "\n"]
    text = "\n".join(t.replace("\n", " ") for t in texts) + "\n"
    p = subprocess.run(cmd, input=text.encode("utf-8"), check=True,
                       stdout=subprocess.PIPE)
    lines = p.stdout.decode("utf-8", "replace").split("\n")[:len(texts)]
    if len(lines) != len(texts):
        raise RuntimeError("MeCab returned %d lines for %d sentences"
                           % (len(lines), len(texts)))
    return ["人名" in x.split(" ") for x in lines]


def same(text):
    return text


def first_step(a):
    """The function that changes a line before anything else."""
    return same if a.unchanged else contacts.mask


def cues(texts, dic):
    """For every text, True when a simple method finds a possible name."""
    return [m or CUE.search(t) is not None
            for m, t in zip(mecab_person(texts, dic), texts)]


def sample(a):
    t0 = time.time()
    mask = first_step(a)
    corpus = Corpus(a.corpus)
    os.makedirs(a.out, exist_ok=True)
    # The random number of a line decides its sample: below `pool` it is
    # a candidate for the labels, and up to `pool + share` it belongs
    # to the subset.
    pool = a.pool_share
    picked, subset, blocks, total = [], [], [], 0
    for n, r, line, inside in lines_with_numbers(corpus.stream, a.seed,
                                                 pool + a.share, a.blocks):
        if inside:
            blocks.append((n, line))
        if r is None:
            total = n
        elif r >= pool + a.share:
            pass
        elif r < pool:
            picked.append((r, n, mask(line.decode("utf-8", "replace"))))
        else:
            subset.append(line)
    corpus.close()
    picked.sort()               # by the random number, so the order is random
    if len(picked) < a.test + a.test_cue + a.train:
        raise ValueError("only %d candidates, raise --pool-share"
                         % len(picked))
    test, rest = picked[:a.test], picked[a.test:]
    seen = {t.strip() for _, _, t in test}
    rest = [x for x in rest if x[2].strip() and x[2].strip() not in seen]
    cue = cues([t for _, _, t in rest], a.dic)
    test_cues = cues([t for _, _, t in test], a.dic)
    quiet = int(round(a.train * a.quiet))
    parts, texts = [], set()
    for want, size in ((True, a.test_cue), (True, a.train - quiet),
                       (False, quiet)):
        part = []
        for (r, n, t), c in zip(rest, cue):
            if len(part) >= size:
                break
            if c == want and t not in texts:
                texts.add(t)
                part.append((r, n, t, "cue" if c else "quiet"))
        if len(part) < size:
            raise ValueError("too few sentences, raise --pool-share")
        parts.append(part)
    chosen = sorted(parts[1] + parts[2])
    for name, rows in (("test", [x + ("cue" if c else "quiet",)
                                 for x, c in zip(test, test_cues)]),
                       ("test_cue", parts[0]), ("train", chosen)):
        with open(os.path.join(a.out, name + ".jsonl"), "w",
                  encoding="utf-8", newline="\n") as f:
            for i, (_, n, t, s) in enumerate(rows):
                f.write(json.dumps({"id": i, "line": n, "stratum": s,
                                    "text": t}, ensure_ascii=False) + "\n")
    seen.update(t.strip() for _, _, t, _ in parts[0])
    kept = 0
    path = os.path.join(a.out, "subset.txt.gz")
    with gzip.open(path + ".part", "wb", compresslevel=4) as f:
        for line in subset:
            line = mask(line.decode("utf-8", "replace"))
            if line.strip() not in seen or not line.strip():
                f.write(line.encode("utf-8") + b"\n")
                kept += 1
    os.replace(path + ".part", path)
    # blocks of lines that follow each other, with an empty line between them
    path = os.path.join(a.out, "blocks.txt.gz")
    with gzip.open(path + ".part", "wb", compresslevel=4) as f:
        last = None
        for n, line in blocks:
            if last is not None and n != last + 1:
                f.write(b"\n")
            last = n
            f.write(mask(line.decode("utf-8", "replace")).encode("utf-8")
                    + b"\n")
    os.replace(path + ".part", path)
    info = {"lines_of_the_corpus": total, "lines_in_blocks": len(blocks),
            "seed": a.seed, "test": len(test),
            "test_cue": len(parts[0]), "train": len(chosen),
            "train_quiet": quiet,
            "candidates": len(picked),
            "share_with_cue": round((sum(cue) + sum(test_cues)) /
                                    (len(cue) + len(test_cues)), 5),
            "subset_lines": kept, "subset_left_out": len(subset) - kept,
            "seconds": round(time.time() - t0, 1)}
    with open(os.path.join(a.out, "sample.json"), "w",
              encoding="utf-8", newline="\n") as f:
        json.dump(info, f, indent=1)
        f.write("\n")
    print(json.dumps(info, indent=1))


def context(a):
    """Write the lines before and after the sentences of some files, after
    the first step."""
    want = {r["line"] for path in a.files for r in read_rows(path)}
    near = {n + k for n in want for k in range(-a.around, a.around + 1)}
    near = np.array(sorted(x for x in near if x >= 0), np.int64)
    mask, lines = first_step(a), {}
    corpus = Corpus(a.corpus)
    for first, data, ends in whole_lines(corpus.stream):
        i, j = np.searchsorted(near, (first, first + len(ends)))
        for n in near[i:j].tolist():
            lines[n] = mask(line_of(data, ends, n - first)
                            .decode("utf-8", "replace"))
    corpus.close()
    path, tmp = place(a.out)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for n in sorted(want):
            f.write(json.dumps({
                "line": n,
                "before": [lines[x] for x in range(n - a.around, n)
                           if x in lines],
                "after": [lines[x] for x in range(n + 1, n + a.around + 1)
                          if x in lines]}, ensure_ascii=False) + "\n")
    if tmp != path:
        os.replace(tmp, path)
    print("sentences", len(want), "lines", len(lines))


def blocks(a):
    """Write random blocks of lines that follow each other, after the first
    step. A block is left out when one of the sentences in
    the files --far is in it or less than --away lines from it."""
    far = np.array(sorted({r["line"] for path in a.far
                           for r in read_rows(path)}), np.int64)
    mask = first_step(a)
    size, last, lines, count = a.lines, None, [], [0, 0]
    corpus = Corpus(a.corpus)
    path, tmp = place(a.out)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:

        def write():
            if lines:
                f.write(json.dumps({"line": last * size, "lines": lines},
                                   ensure_ascii=False) + "\n")
                count[0] += 1
                count[1] += len(lines)

        for first, data, ends in whole_lines(corpus.stream):
            block = np.arange(first, first + len(ends)) // size
            use = mix(block, a.seed) < a.share
            i, j = np.searchsorted(far, (block * size - a.away,
                                         (block + 1) * size + a.away))
            for k in np.flatnonzero(use & (i == j)).tolist():
                if block[k] != last:
                    write()
                    last, lines = int(block[k]), []
                lines.append(mask(line_of(data, ends, k)
                                  .decode("utf-8", "replace")))
        write()
    corpus.close()
    if tmp != path:
        os.replace(tmp, path)
    print("blocks %d, lines %d" % tuple(count))


def read_rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f]


def check_sum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def positions(a):
    """Labels without text. A sum over all sentences of a file (not over one
    sentence, which one could guess) shows later that they are the same."""
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for path in a.files:
            rows = read_rows(path)
            name = os.path.splitext(os.path.basename(path))[0]
            f.write(json.dumps({
                "file": name, "sentences": len(rows), "sha256": check_sum(
                    "\n".join(r["text"] for r in rows))}) + "\n")
            for r in rows:
                f.write(json.dumps([name, r["id"], r["line"], r["stratum"],
                                    r["ents"]]) + "\n")
            print(name, len(rows))


def restore(a):
    """The labeled sentences again, from the corpus."""
    files, rows = {}, {}
    for r in read_rows(a.positions):
        if isinstance(r, dict):
            files[r["file"]] = r
        else:
            rows.setdefault(r[2], []).append(r)
    want = np.array(sorted(rows), np.int64)
    mask = first_step(a)
    out = {name: [] for name in files}
    corpus = Corpus(a.corpus)
    for first, data, ends in whole_lines(corpus.stream):
        i, j = np.searchsorted(want, (first, first + len(ends)))
        for n in want[i:j].tolist():
            t = mask(line_of(data, ends, n - first)
                     .decode("utf-8", "replace"))
            for name, i_, _, stratum, ents in rows[n]:
                out[name].append({"id": i_, "line": n, "stratum": stratum,
                                  "text": t, "ents": ents})
    corpus.close()
    os.makedirs(a.out, exist_ok=True)
    bad = 0
    for name, found in out.items():
        found.sort(key=lambda r: r["id"])
        same = check_sum("\n".join(r["text"] for r in found)) == \
            files[name]["sha256"]
        bad += not same
        print(name, len(found), "the same sentences" if same else
              "NOT the same sentences")
        with open(os.path.join(a.out, name + ".jsonl"), "w",
                  encoding="utf-8", newline="\n") as f:
            for r in found:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return 1 if bad else 0


def places(text, name):
    """All places of a name in a text, or only the place after #."""
    m = re.fullmatch(r"(.+)#(\d+)", name)
    want = int(m.group(2)) if m else None
    word = m.group(1) if m else name
    out, at, k = [], text.find(word), 0
    while at >= 0:
        k += 1
        if want is None or k == want:
            out.append((at, at + len(word)))
        at = text.find(word, at + len(word))
    return out


def read_labels(path, rows):
    """({id: [(start, end, type)]}, list of errors)."""
    text = {r["id"]: r["text"] for r in rows}
    spans, errors = {}, []
    with open(path, encoding="utf-8") as f:
        for no, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("//"):
                continue
            head, *groups = line.split("\t")
            if not head.strip().isdigit() or int(head) not in text:
                errors.append((no, "unknown number " + head))
                continue
            i = int(head)
            for g in groups:
                code, _, names = g.strip().partition(" ")
                if code not in CODES or not names:
                    errors.append((no, "wrong code in " + g))
                    continue
                for name in names.split(";"):
                    found = places(text[i], name)
                    if not found:
                        errors.append((no, "not in the sentence: " + name))
                    for s, e in found:
                        old = spans.setdefault(i, [])
                        if any(x < e and s < y for x, y, _ in old):
                            continue        # a longer name was given before
                        old.append((s, e, CODES[code]))
    return {i: sorted(v) for i, v in spans.items()}, errors


def labels(a):
    """Write the label file for sentences with positions."""
    code = {v: k for k, v in CODES.items()}
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for r in read_rows(a.file):
            groups = {}
            for s, e, what in r["ents"]:
                word = r["text"][s:e]
                at = places(r["text"], word)
                if (s, e) not in at or ";" in word or "\t" in word:
                    raise SystemExit("sentence %d: a name does not fit into "
                                     "the label file" % r["id"])
                groups.setdefault(code[what], []).append(
                    "%s#%d" % (word, at.index((s, e)) + 1))
            if groups:
                f.write("%d\t%s\n" % (r["id"], "\t".join(
                    c + " " + ";".join(x) for c, x in groups.items())))
    want = {r["id"]: sorted((s, e, c) for s, e, c in r["ents"])
            for r in read_rows(a.file) if r["ents"]}
    if read_labels(a.out, read_rows(a.file)) != (want, []):
        raise SystemExit("the label file does not lead to the same positions")
    print("sentences with labels", len(want))
    return 0


def check(a):
    rows = read_rows(a.file)
    spans, errors = read_labels(a.labels, rows)
    for no, what in errors:
        print("line %d: %s" % (no, what))
    print("errors", len(errors))
    print("sentences", len(rows), "with a label", len(spans))
    print(dict(Counter(t for v in spans.values() for _, _, t in v)))
    if a.open:
        person = mecab_person([r["text"] for r in rows], a.dic)
        n = 0
        for r, p in zip(rows, person):
            if a.start <= r["id"] < a.stop and r["id"] not in spans and \
                    (p or CUE.search(r["text"])):
                print("%d\t%s" % (r["id"], r["text"]))
                n += 1
        print("sentences with a cue and without a label", n)
    return 1 if errors else 0


def build(a):
    rows = read_rows(a.file)
    spans, errors = read_labels(a.labels, rows)
    if errors:
        print("The labels contain %d errors. Run the command check." %
              len(errors))
        return 1
    path, tmp = place(a.out)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            r["ents"] = spans.get(r["id"], [])
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if tmp != path:
        os.replace(tmp, path)
    print("written", len(rows), "sentences")
    return 0


def compare(a):
    rows = read_rows(a.file)
    one, err1 = read_labels(a.labels, rows)
    two, err2 = read_labels(a.other, rows)
    for no, what in err1 + err2:
        print("line %d: %s" % (no, what))
    names = {"PERSON", "PUBLIC", "CONTEXT"}
    same = only1 = only2 = differ = 0
    for r in rows:
        x, y = one.get(r["id"], []), two.get(r["id"], [])
        p = {s[:2] for s in x if s[2] in names}
        q = {s[:2] for s in y if s[2] in names}
        same += len(p & q)
        only1 += len(p - q)
        only2 += len(q - p)
        if x != y:
            differ += 1
            show = ["; ".join("%s %s" % (c, r["text"][s:e]) for s, e, c in v)
                    for v in (x, y)]
            print("%d\t%s\n\t1: %s\n\t2: %s" % (r["id"], r["text"], *show))
    total = 2 * same + only1 + only2
    print("names in both", same, "only in 1", only1, "only in 2", only2,
          "agreement (F1) %.4f" % (2 * same / total if total else 1),
          "sentences that differ", differ)
    return 0


def review(a):
    """Sentences in which the program marks other passages than the labels."""
    names = {"PERSON", "PUBLIC", "CONTEXT", "ANIMAL"}
    n = 0
    for path in a.files:
        for r in read_rows(path):
            t = r["text"]
            free = [x[:2] for x in r["ents"] if x[2] not in names]
            gold = {(s, e) for s, e, k in r["ents"] if k in names}
            found = {tuple(x) for x in r["found"]}
            found = {x for x in found if x in gold or not any(
                x[0] < e and s < x[1] for s, e in free)}
            if gold != found:
                n += 1
                print("%s %s\t%s\n\tlabels: %s\n\tfound: %s" % (
                    r.get("file", ""), r["id"], t,
                    "; ".join(t[s:e] for s, e in sorted(gold)),
                    "; ".join(t[s:e] for s, e in sorted(found))))
    print("sentences that differ", n)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def unchanged(p):
        p.add_argument("--unchanged", action="store_true",
                       help="do not replace web addresses and the like")

    p = sub.add_parser("sample")
    p.add_argument("corpus")
    p.add_argument("--out", required=True)
    p.add_argument("--test", type=int, default=2000)
    p.add_argument("--test-cue", type=int, default=1500)
    p.add_argument("--train", type=int, default=4000)
    p.add_argument("--quiet", type=float, default=0.4,
                   help="share of the training set without a cue")
    unchanged(p)
    p.add_argument("--share", type=float, default=0.01,
                   help="share of the corpus in the subset")
    p.add_argument("--pool-share", type=float, default=0.0002)
    p.add_argument("--blocks", type=float, default=0.0003,
                   help="share of the blocks of 200 lines in blocks.txt.gz")
    p.add_argument("--dic", help="folder of the MeCab dictionary (IPADIC)")
    p.add_argument("--seed", type=int, default=20261227)
    p = sub.add_parser("context")
    p.add_argument("corpus")
    p.add_argument("files", nargs="+")
    p.add_argument("--around", type=int, default=300)
    unchanged(p)
    p.add_argument("--out", required=True)
    p = sub.add_parser("blocks")
    p.add_argument("corpus")
    p.add_argument("--far", nargs="*", default=[])
    p.add_argument("--away", type=int, default=1000)
    p.add_argument("--lines", type=int, default=600,
                   help="size of a block")
    p.add_argument("--share", type=float, default=0.003,
                   help="share of the blocks that are drawn")
    p.add_argument("--seed", type=int, default=20261231)
    unchanged(p)
    p.add_argument("--out", required=True)
    p = sub.add_parser("positions")
    p.add_argument("files", nargs="+")
    p.add_argument("--out", required=True)
    p = sub.add_parser("restore")
    p.add_argument("positions")
    p.add_argument("corpus")
    unchanged(p)
    p.add_argument("--out", required=True)
    p = sub.add_parser("show")
    p.add_argument("file")
    p.add_argument("start", type=int)
    p.add_argument("stop", type=int)
    p = sub.add_parser("check")
    p.add_argument("file")
    p.add_argument("labels")
    p.add_argument("--open", action="store_true",
                   help="print the sentences with a cue and without a label")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--stop", type=int, default=1 << 60)
    p.add_argument("--dic")
    p = sub.add_parser("build")
    p.add_argument("file")
    p.add_argument("labels")
    p.add_argument("--out", required=True)
    p = sub.add_parser("labels")
    p.add_argument("file")
    p.add_argument("--out", required=True)
    p = sub.add_parser("compare")
    p.add_argument("file")
    p.add_argument("labels")
    p.add_argument("other")
    p = sub.add_parser("review")
    p.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "show":
        for r in read_rows(a.file)[a.start:a.stop]:
            print("%d\t%s" % (r["id"], r["text"]))
        return 0
    return {"sample": sample, "context": context, "blocks": blocks,
            "positions": positions, "restore": restore, "check": check,
            "build": build, "labels": labels, "compare": compare,
            "review": review}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
