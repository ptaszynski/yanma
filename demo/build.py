"""Builds the demo page, which runs the whole program in a browser.

    python demo/build.py OUT [--dictionary FOLDER] [--sentences FILE]

The page has the same files as the page of `yanma demo` (src/yanma/page), but
in place of the program it uses engine/, a second version of the program in
JavaScript. This file writes the data for it:

    rules.js     the patterns and lists of the Python modules
    base.bin     tables of MeCab, the weights for pairs of words and for
                 unknown words, and the words with one character
    common.bin   the 120 parts of the dictionary that most sentences need. The
                 list common.txt has a word of each of them. With --sentences,
                 the list is made again from a file with a sentence in every
                 line.
    persons.bin  the list of public persons
    places.bin   the list of municipalities and towns
    words/       all other words, sorted and divided into about 4,200 parts.
                 The page loads only the parts that a sentence needs.

All .bin files are compressed with gzip. The data goes into a folder with a
name of its own, so that a new version is not mixed with files that a browser
kept from the old one.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "src")]

from bisect import bisect_right  # noqa: E402

from patterns import javascript, ranges  # noqa: E402

import yanma  # noqa: E402
from yanma import addresses, contacts, dictionary, finder, names  # noqa: E402

SIZE = 500                  # words in one part of the dictionary
COMMON = 120                # parts in common.bin
LIST = os.path.join(HERE, "common.txt")
PAGE = os.path.join(HERE, "..", "src", "yanma", "page")


def compress(data):
    return gzip.compress(data, 9, mtime=0)


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------

def rules():
    """The content of rules.js."""
    found = {}
    for module in (contacts, addresses, names):
        for name, x in vars(module).items():
            if isinstance(x, re.Pattern):
                found[module.__name__.split(".")[1] + "." + name] = \
                    javascript(x)
    plane = [chr(i) for i in range(0x10000) if not 0xD800 <= i < 0xE000]
    for name, test in (("DIGIT", str.isdigit), ("SPACE", str.isspace)):
        found["text." + name] = \
            "[" + ranges(c for c in plane if test(c)) + "]", {}
    tables = {
        x: sorted(getattr(contacts, x)) for x in (
            "FW_STOP", "_TLDS", "MOBILE", "FREE", "TWO_DIGIT_AREA", "AREA5")}
    tables.update(
        DASHES=contacts.DASHES, REPLACED=contacts.REPLACED,
        COUNTRY=contacts.COUNTRY, _LOCAL_SIZES=contacts._LOCAL_SIZES,
        _OTHER_SIZES=contacts._OTHER_SIZES,
        PLAIN={chr(a): b for a, b in addresses.PLAIN.items()},
        ADDRESS_DASHES=addresses.DASHES,
        NOT_AN_ACCOUNT=sorted(names.NOT_AN_ACCOUNT), HON=names.HON,
        FORMS=sorted(finder.HON), ROLES=sorted(finder.ROLES),
        CLASSES=finder.CLASSES)

    def js(x):
        return json.dumps(x, ensure_ascii=False, separators=(",", ":")) \
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    return ("// Written by demo/build.py from the modules of the Python "
            "package. Do not edit.\nexport const RULES = {\n%s\n};\n"
            "export const TABLES = %s;\n" % (
                ",\n".join("%s:%s" % (js(k), js(v))
                           for k, v in sorted(found.items())), js(tables)))


# --------------------------------------------------------------------------
# The dictionary
# --------------------------------------------------------------------------

TOKEN = np.dtype([("left", "<u2"), ("right", "<u2"), ("pos", "<u2"),
                  ("cost", "<i2"), ("feature", "<u4"), ("compound", "<u4")])


def read_dictionary(path):
    """The words of a dictionary of MeCab in the order of their characters,
    the number of the first entry of each word, and the entries with the
    number of the word in our tables."""
    data = np.fromfile(path, np.uint8)
    _, _, _, _, _, _, array, tokens, _, _, _ = struct.unpack(
        "<10I32s", data[:72].tobytes())
    units = data[72:72 + array].view(np.int32).reshape(-1, 2)
    entries = data[72 + array:72 + array + tokens].view(TOKEN)
    features = data[72 + array + tokens:]
    # The words form a tree. A node with the base b has its next nodes at the
    # places b + 1 + byte, and the end of a word at the place b.
    base, check = units[:, 0], units[:, 1].astype(np.int64)
    at = np.arange(len(units))
    used = check > 0
    end = at[used & (base < 0) & (check == at)]
    inner = at[used & (base >= 0)]
    node = np.zeros(int(base.max()) + 1, np.int64)     # base: its place
    node[base[inner]] = inner
    value = -base[end].astype(np.int64) - 1
    b, size = end.copy(), np.zeros(len(end), np.int64)
    alive, letters = np.arange(len(end)), []    # from the last to the first
    while True:
        alive = alive[b[alive] != base[0]]
        if not len(alive):
            break
        place = node[b[alive]]
        b[alive] = check[place]
        size[alive] += 1
        letters.append((alive, (place - b[alive] - 1).astype(np.uint8)))
    stop = np.cumsum(size)
    text = np.zeros(stop[-1], np.uint8)
    for i, (word, letter) in enumerate(letters):
        text[stop[word] - 1 - i] = letter
    text = text.tobytes()
    words = [text[j - n:j].decode("utf-8")
             for j, n in zip(stop.tolist(), size.tolist())]
    order = sorted(range(len(words)), key=words.__getitem__)
    first, count = value >> 8, value & 255
    first, count = first[order], count[order]
    index = np.repeat(first - np.cumsum(count) + count, count) + \
        np.arange(count.sum())
    entries = entries[index]
    # two characters of four bytes: the number of the word
    x = features[entries["feature"].astype(np.int64)[:, None]
                 + np.arange(8)].astype(np.int64)
    code = [((x[:, i] & 7) << 18) | ((x[:, i + 1] & 63) << 12)
            | ((x[:, i + 2] & 63) << 6) | (x[:, i + 3] & 63) for i in (0, 4)]
    number = ((code[0] - finder.PLANE_1) << finder.BITS) + \
        code[1] - finder.PLANE_2
    return [words[i] for i in order], np.append(0, np.cumsum(count)), \
        entries, number


def part(words, begin, entries, number, weights, a, b):
    """The words a to b in the form of a part (see Part in dictionary.js)."""
    shared, rest, before = [], [], ""
    for w in words[a:b]:
        n = 0
        for x, y in zip(w, before):
            if x != y:
                break
            n += 1
        shared.append(n)
        rest.append(w[n:])
        before = w
    i, j = int(begin[a]), int(begin[b])
    n = number[i:j]
    rows, which = np.unique(weights["table"][weights["row"][n]], axis=0,
                            return_inverse=True)
    rest = "\n".join(rest).encode()
    e = entries[i:j]
    return b"".join([
        struct.pack("<4I", b - a, j - i, len(rows), len(rest)),
        np.array(shared, np.uint8).tobytes(),
        np.diff(begin[a:b + 1]).astype(np.uint8).tobytes(), rest,
        e["left"].astype("<u2").tobytes(), e["right"].astype("<u2").tobytes(),
        e["cost"].astype("<i2").tobytes(),
        weights["kind"][n].astype(np.uint8).tobytes(),
        weights["fine"][n].astype("<u2").tobytes(),
        which.reshape(-1).astype("<u2").tobytes(),
        rows.T.astype("<i2").tobytes()])


def pack(head, arrays):
    """One file with a description in JSON and a number of arrays."""
    where, data = {}, b""
    for name, x in arrays.items():
        x = x if isinstance(x, bytes) else np.ascontiguousarray(x)
        kind = "text" if isinstance(x, bytes) else x.dtype.name
        x = x if isinstance(x, bytes) else x.tobytes()
        where[name] = kind, len(data), len(x)
        data += x + b"\0" * (-len(x) % 8)
    head = json.dumps(dict(head, arrays=where), ensure_ascii=False).encode()
    head += b" " * (-(len(head) + 4) % 8)
    return struct.pack("<I", len(head)) + head + data


def base(folder, weights, heads, ones):
    """The content of base.bin."""
    info = json.loads(weights["head"].tobytes().decode("utf-8"))
    # characters
    raw = np.fromfile(os.path.join(folder, "char.bin"), np.uint8)
    n = int(raw[:4].view("<u4")[0])
    kinds = [raw[4 + 32 * i:36 + 32 * i].tobytes().split(b"\0")[0].decode()
             for i in range(n)]
    infos, which = np.unique(raw[4 + 32 * n:].view("<u4"), return_inverse=True)
    form = (finder.TABLE.astype(np.int64) - np.arange(1 << 16)) & 0xFFFF
    voiced = [[int(c), i, int(finder.VOICE[i, c])] for i in (0, 1)
              for c in np.flatnonzero(finder.VOICE[i])]
    # unknown words
    words, begin, entries, number = read_dictionary(
        os.path.join(folder, "unk.dic"))
    unknown = [[[int(entries[x][i]) for x in ("left", "right", "cost")]
                + [int(weights["kind"][number[i]]),
                   int(weights["fine"][number[i]])]
                for i in range(begin[k], begin[k + 1])]
               for k in map(words.index, kinds)]
    # the weights of the signs that an unknown word can have
    names_ = weights["signs"].tobytes().decode("utf-8").split("\n")
    use = [i for i, x in enumerate(names_) if re.match(
        "[cthlfe]=|[fe]2=|-?1[cth]=|-?2[ct]=", x)]
    matrix = np.fromfile(os.path.join(folder, "matrix.bin"), "<u2")
    pair2 = weights["pair2"]
    at = np.flatnonzero(np.any(pair2.reshape(-1, 4) != 0, axis=1))
    return pack({
        "version": yanma.__version__, "cut": info["cut"],
        "scale": info["scale"], "size": SIZE, "parts": len(heads),
        "infos": [int(x) for x in infos], "voiced": voiced,
        "unknown": unknown, "left": int(matrix[0]), "right": int(matrix[1]),
        "fine": pair2.shape[0], "classes": weights["pair"].shape[0],
    }, {
        "matrix": matrix[2:].astype("<i2"), "edge": weights["edge"],
        "pair": weights["pair"], "three": weights["three"],
        "step": weights["step"], "pair2_at": at.astype("<u4"),
        "pair2": pair2.reshape(-1, 4)[at],
        "sign_weights": weights["weights"][use],
        "signs": "\n".join(names_[i] for i in use).encode(),
        "form": form.astype("<u2"), "kind": which.reshape(-1).astype(np.uint8),
        "heads": "\n".join(heads).encode(), "ones": ones})


def usual_parts(heads, texts):
    """The parts of the dictionary in the order in which these texts need
    them most often."""
    from collections import Counter
    c = Counter()
    for t in finder.normal("\n".join(texts))[0].split("\n"):
        need = set()
        for i in range(len(t) - 1):
            last = bisect_right(heads, t[i:])
            for n in range(2, len(t) - i + 1):
                k = bisect_right(heads, t[i:i + n])
                need.add(k - 1)
                if k == last:
                    break
        c.update(need)
    return [k for k, _ in c.most_common() if k >= 0]


# --------------------------------------------------------------------------
# All files
# --------------------------------------------------------------------------

def build(out, folder, sentences=None):
    t0 = time.time()

    def say(*x):
        print("%4.0f s" % (time.time() - t0), *x, flush=True)

    with np.load(os.path.join(folder, "weights.npz")) as z:
        weights = {k: z[k] for k in z.files}
    words, begin, entries, number = read_dictionary(
        os.path.join(folder, "sys.dic"))
    say(len(words), "words with", len(number), "entries")
    short = [i for i, w in enumerate(words) if len(w) == 1]
    long = [i for i, w in enumerate(words) if len(w) > 1]

    def choose(at):
        """The same tables for some of the words."""
        count = np.diff(begin)[at]
        index = np.repeat(begin[:-1][at] - np.cumsum(count) + count, count) + \
            np.arange(count.sum())
        return [words[i] for i in at], np.append(0, np.cumsum(count)), \
            entries[index], number[index]

    ones, table = choose(short), choose(long)
    ones = part(*ones, weights, 0, len(ones[0]))
    cuts = list(range(0, len(long), SIZE)) + [len(long)]
    parts = [part(*table, weights, a, b) for a, b in zip(cuts, cuts[1:])]
    heads = [table[0][a] for a in cuts[:-1]]
    say(len(parts), "parts")
    if sentences:
        common = sorted(usual_parts(heads, sentences)[:COMMON])
        with open(LIST, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(heads[k] + "\n" for k in common)
    with open(LIST, encoding="utf-8") as f:
        common = sorted({max(0, bisect_right(heads, w) - 1)
                         for w in f.read().split("\n") if w})
    files = {
        "base.bin": base(folder, weights, heads, ones),
        "common.bin": pack({"parts": common}, {
            str(k): np.frombuffer(parts[k], np.uint8) for k in common})}
    for name, path in (("persons", names.PERSONS), ("places", names.PLACES)):
        with gzip.open(path) as f:
            files[name + ".bin"] = f.read()
    sha = hashlib.sha256()
    for x in list(files.values()) + parts:
        sha.update(x)
    name = sha.hexdigest()[:12]

    shutil.copytree(PAGE, out, dirs_exist_ok=True)
    engine = os.path.join(out, "engine")
    shutil.copytree(os.path.join(HERE, "engine"), engine, dirs_exist_ok=True)
    data = os.path.join(out, "data", name)
    os.makedirs(os.path.join(data, "words"))
    size = 0
    for path, x in [*files.items(), *(("words/%04d.bin" % k, x)
                                      for k, x in enumerate(parts)
                                      if k not in set(common))]:
        x = compress(x)
        size += len(x)
        with open(os.path.join(data, path), "wb") as f:
            f.write(x)
        if not path.startswith("words/"):
            say(path, len(x))
    with open(os.path.join(engine, "rules.js"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(rules())
    with open(os.path.join(out, "config.js"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write('export const MODE = "browser";\nexport const DATA = '
                '"data/%s/";\nexport const VERSION = "%s";\n'
                % (name, yanma.__version__))
    say("%.1f MB in %s" % (size / 1e6, data))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", help="a new folder for the page")
    ap.add_argument("--dictionary", help="folder with the dictionary (usual: "
                    "the one that the program uses)")
    ap.add_argument("--sentences", help="make the list common.txt again")
    a = ap.parse_args(argv)
    texts = None
    if a.sentences:
        with open(a.sentences, encoding="utf-8") as f:
            texts = f.read().split("\n")
    build(a.out, dictionary.folder(a.dictionary), texts)


if __name__ == "__main__":
    main()
