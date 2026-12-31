"""names_dictionary.py: builds the MeCab dictionary with which yanma cuts a
text into words.

The words come from the open sources of SudachiDict (Works Applications,
Apache License 2.0, made from UniDic and NEologd). Instead of the usual
grammatical information, every word has a number, written with two characters
from the private planes 15 and 16 of Unicode. The table words.tsv.gz shows what
is known about the word with this number:

    number
    surface     the word, in ordinary width and in lower case
    class       S family name, M first name, K another name of a person,
                P full name of a person, N name or nickname from a corpus,
                G place, O another proper noun, C other noun, D pronoun,
                V verb, A adjective, R adverb, conjunction and the like,
                I interjection, J particle or auxiliary verb, p prefix,
                s suffix (such as さん), n number, y sign or space
    kinds       all classes that the word can have
    share       difference between the costs of the word as another word and
                as a name of a person (-4 to 4, 9: only a name, empty: no name)
    family      number of persons in the Japanese Wikipedia with this family
    first       name, and with this first name

Usage:
    names_dictionary.py fetch SOURCES
    names_dictionary.py build SOURCES OUT [--persons persons.tsv.gz]
                        [--extra words.tsv ...]
    names_dictionary.py pack FOLDER ARCHIVE.tar.xz

`fetch` downloads the sources (35 MB). `build` writes the folder OUT. It
needs the package fugashi or the program mecab-dict-index. With --extra, the
words of a file are added (a word and its class in every line), for example
the nicknames that names_count.py found in the corpus. `pack` writes the
archive for a release of yanma. It compares the files with the checksums in
yanma/dictionary.py.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import multiprocessing
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from collections import Counter

import numpy as np

from yanma import dictionary
from yanma.finder import BITS, PLANE_1, PLANE_2, SPACE, normal, open_mecab

EDITION = "20261015"
SITE = ("http://sudachi.s3-website-ap-northeast-1.amazonaws.com/"
        "sudachidict-raw/")
FILES = {                   # with their checksums (sha256)
    "small_lex.zip":
    "e14eb78decd7b059218735738a626c618388da3f1faedb62e5509a1ca1657041",
    "core_lex.zip":
    "32c1dc51db66218fdd68975ec3ecbd806628bc1f027ba4834baabd548fae2bae"}
HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXTS = os.path.join(HERE, "names_contexts.npz")
DOCS = os.path.join(HERE, "..", "docs")

CLASS = {("名詞", "固有名詞", "人名", "姓"): "S",
         ("名詞", "固有名詞", "人名", "名"): "M",
         ("名詞", "固有名詞", "人名", "一般"): "K",
         ("名詞", "固有名詞", "地名", "一般"): "G",
         ("名詞", "固有名詞", "地名", "国"): "G",
         ("名詞", "固有名詞", "一般", "*"): "O"}
SHORT = {"名詞": "C", "代名詞": "D", "動詞": "V", "形容詞": "A", "形状詞": "A",
         "副詞": "R", "連体詞": "R", "接続詞": "R", "感動詞": "I", "助詞": "J",
         "助動詞": "J", "接頭辞": "p", "接尾辞": "s", "補助記号": "y",
         "記号": "y", "空白": "y"}
# Context numbers of the class K, for full names and words of a corpus, and
# of a space
PERSON_ID, SPACE_ID = 4787, 5967

# Kinds of characters, and the costs of unknown words (both follow the files
# of Sudachi, Apache License 2.0, which were made from UniDic)
CHAR_DEF = """\
DEFAULT      0 1 0
SPACE        0 1 0
KANJI        0 0 2
SYMBOL       1 1 0
NUMERIC      1 1 0
ALPHA        1 1 0
HIRAGANA     0 1 2
KATAKANA     1 1 2
KANJINUMERIC 0 1 0
GREEK        1 1 0
CYRILLIC     1 1 0
0x0020 SPACE
0x0021..0x002F SYMBOL
0x0030..0x0039 NUMERIC
0x003A..0x0040 SYMBOL
0x0041..0x005A ALPHA
0x005B..0x0060 SYMBOL
0x0061..0x007A ALPHA
0x007B..0x007E SYMBOL
0x00A1..0x00BF SYMBOL
0x00C0..0x024F ALPHA
0x00D7 SYMBOL
0x00F7 SYMBOL
0x0300..0x036F SYMBOL
0x0370..0x03FF GREEK
0x0400..0x052F CYRILLIC
0x1AB0..0x1AFF SYMBOL
0x1DC0..0x1DFF SYMBOL
0x1E00..0x1EFF ALPHA
0x2000..0x2BFF SYMBOL
0x2E80..0x2FD5 KANJI
0x3000..0x303F SYMBOL
0x3005 KANJI
0x3041..0x309A HIRAGANA
0x309B..0x309C HIRAGANA KATAKANA
0x309D..0x309F HIRAGANA
0x30A0 SYMBOL
0x30A1..0x30FA KATAKANA
0x30FB SYMBOL
0x30FC..0x30FF KATAKANA
0x31F0..0x31FF KATAKANA
0x3200..0x33FF SYMBOL
0x3400..0x4DBF KANJI
0x4E00..0x9FFF KANJI
0xF900..0xFAFF KANJI
0xFE00..0xFE6F SYMBOL
0xFF00..0xFFEF SYMBOL
0x3007 SYMBOL KANJINUMERIC
""" + "".join("0x%04X KANJINUMERIC KANJI\n" % ord(c)
              for c in "一二三四五六七八九十百千万億兆")

UNKNOWN = """\
DEFAULT 5968 3857 y
SPACE 5966 6056 y
KANJI 5139 14657 C
KANJI 5129 17308 C
KANJI 4785 18181 O
KANJI 4787 18086 K
KANJI 4791 19198 G
SYMBOL 5129 17094 C
NUMERIC 4794 12450 n
ALPHA 5139 11633 C
ALPHA 4785 13620 O
ALPHA 4787 14228 K
ALPHA 4791 15793 G
ALPHA 5687 15246 I
HIRAGANA 5139 16012 C
HIRAGANA 5129 20012 C
HIRAGANA 4785 18282 O
HIRAGANA 4787 18269 K
HIRAGANA 4791 20474 G
HIRAGANA 5687 17786 I
KATAKANA 5139 10980 C
KATAKANA 5129 14802 C
KATAKANA 4785 13451 O
KATAKANA 4787 13759 K
KATAKANA 4791 14554 G
KATAKANA 5687 15272 I
KANJINUMERIC 4794 14170 n
GREEK 5139 11051 C
GREEK 4785 13353 O
GREEK 4787 13671 K
GREEK 4791 14862 G
CYRILLIC 5139 11140 C
CYRILLIC 4785 13174 O
CYRILLIC 4787 13495 K
CYRILLIC 4791 14700 G
"""
FIRST = 100                 # the numbers below are for unknown words
LESS = 5000, 2500           # see full_costs
# Words that blogs put after a name (まみっち, まみねーさん, まみんち) and that the
# lexicon does not have, or only with a high cost. They get the contexts of a
# similar word of the lexicon: (similar word, its class, cost, words).
AFTER_NAMES = (
    ("ちゃん", "s", 4500, "さんち ちゃんち くんち"),
    ("ちゃん", "s", 6500, "っち っぴ しゃん ぴょん にゃん たん"),
    ("ちゃん", "s", 7500, "りん んち"),
    ("姉さん", "C", 7000, "姐さん ねぇさん ねぇちゃん ねーさん ねーちゃん にぃさん にぃちゃん "
     "にーさん にーちゃん かーちゃん とーちゃん おばさん おばちゃん おじさん おじちゃん 婆ちゃん "
     "ばあちゃん ばぁちゃん ばーちゃん 爺ちゃん じいちゃん じぃちゃん じーちゃん"))
SCRIPTS = {"h": re.compile("[ぁ-ゖー]+"), "k": re.compile("[ァ-ヺー]+"),
           "c": re.compile("[一-鿿々〆ヶ]+"), "l": re.compile("[a-z]+")}
HIRAGANA = {i: i - 0x60 for i in range(0x30A1, 0x30F7)}
# hiragana in Latin letters
LATIN = {"や": "ya", "ゆ": "yu", "よ": "yo", "わ": "wa", "ん": "n", "ー": ""}
for x in ("あいうえお", "kかきくけこ", "gがぎぐげご", "sさしすせそ", "zざじずぜぞ",
          "tたちつてと", "dだぢづでど", "nなにぬねの", "hはひふへほ", "bばびぶべぼ",
          "pぱぴぷぺぽ", "mまみむめも", "rらりるれろ"):
    LATIN.update(zip(x[-5:], (x[:-5] + v for v in "aiueo")))
HEPBURN = (("hu", "fu"), ("sy", "sh"), ("si", "shi"), ("ty", "ch"),
           ("ti", "chi"), ("tu", "tsu"), ("zy", "j"), ("zi", "ji"),
           ("di", "ji"), ("du", "zu"))


def mark(number):
    """The two characters that stand for a number."""
    return chr(PLANE_1 + (number >> BITS)) + \
        chr(PLANE_2 + (number & (1 << BITS) - 1))


def word_class(pos):
    c = CLASS.get(tuple(pos[:4]))
    if c is None:
        c = "n" if pos[1] == "数詞" else SHORT[pos[0]]
    return c


def lexicon(src):
    """[(surface, left, right, cost, class, reading)] of the sources. The
    reading is written in katakana."""
    esc = re.compile(r"\\u([0-9A-Fa-f]{4})")
    rows = []
    for name in ("small_lex", "core_lex"):
        with zipfile.ZipFile(os.path.join(src, name + ".zip")) as z, \
                z.open(name + ".csv") as f:
            for r in csv.reader(io.TextIOWrapper(f, "utf-8", newline="")):
                if r[1] != "-1":            # -1: only a part of other words
                    rows.append((esc.sub(lambda m: chr(int(m.group(1), 16)),
                                         r[0]) if "\\" in r[0] else r[0],
                                 int(r[1]), int(r[2]), int(r[3]),
                                 word_class(r[5:9]), r[11]))
    words = normal("\n".join(r[0].replace("\n", " ") for r in rows))[0]
    return [(w,) + r[1:] for w, r in zip(words.split("\n"), rows)]


def persons(path):
    """{name: (persons with this family name, with this first name)} and the
    full names."""
    parts, full = {}, []
    if path:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                name, family, first = line.rstrip("\n").split("\t")
                if family == first == "0":
                    full.append(name)
                else:
                    parts[name] = int(family), int(first)
    return parts, full


def script(word):
    """h: hiragana, k: katakana, c: Chinese characters, l: Latin letters,
    o: others."""
    return next((k for k, x in SCRIPTS.items() if x.fullmatch(word)), "o")


def usual_costs(best):
    """{(class, script): (left, right, cost)}: the most frequent contexts and
    the median cost of the names of persons in the lexicon."""
    seen = {}
    for (w, left, right, c), cost in best.items():
        if c in "SMK":
            ids, costs = seen.setdefault((c, script(w)), (Counter(), []))
            ids[left, right] += 1
            costs.append(cost)
    return {k: (*ids.most_common(1)[0][0], sorted(costs)[len(costs) // 2])
            for k, (ids, costs) in seen.items()}


def latin(word):
    """The usual ways to write a name in hiragana with Latin letters: shouta,
    shota, shohta, syouta and so on for しょうた."""
    x = "".join(LATIN.get(c, c) for c in word)
    x = re.sub("i([ゃゅょ])", lambda m: "y" + "auo"["ゃゅょ".index(m[1])], x)
    x = re.sub("っ(.)", r"\1\1", x)
    y = x.replace("uu", "u")
    out = {x, y, re.sub("o[ou]", "o", y), re.sub("o[ou]", "oh", y)}
    for y in list(out):
        for a, b in HEPBURN:
            y = y.replace(a, b)
        out |= {y, re.sub("j([auo])", r"jy\1", re.sub("sh([auo])", r"sy\1",
                                                      y))}
    return {y for y in out if len(y) >= 3 and script(y) == "l"}


def readings(parts, said):
    """{reading: [persons with this family name, with this first name]}, in
    hiragana, in katakana and in Latin letters. `said` has the readings of
    the names of the lexicon. A name with two readings counts half for each of
    them."""
    out = {}
    for (w, c), rs in said.items():
        i = "SM".index(c)
        n = parts.get(w, (0, 0))[i] / len(rs)
        for r in sorted(rs) if n else ():   # the same order in every run
            h = r.translate(HIRAGANA)
            for x in sorted({r, h, *latin(h)} - {w}):
                out.setdefault(x, [0, 0])[i] += n
    return {w: (round(a), round(b)) for w, (a, b) in out.items()}


def add_names(best, kinds, usual, names):
    """Adds family names and first names that the lexicon does not have. A
    word that is known as something else, such as つぐみ, becomes a name as
    well when three persons have it. In Latin letters, five persons are
    needed, and words such as you and take do not become names."""
    n = 0
    for w, (family, first) in names.items():
        if not 2 <= len(w) <= 12:
            continue
        known, s = kinds.get(w, set()), script(w)
        if s == "l" and known & set("CDVARIJn"):
            continue
        least = 5 if s == "l" else 3 if known else 1
        if s == "k":                        # one class for both
            new = "" if known & set("SMK") or family + first < least else "K"
        else:
            new = ("" if known & set("MK") or first < least else "M") + \
                ("" if known & set("SK") or family < least else "S")
            if len(new) == 2 and not known:
                new = "M" if first > family else "S"
        for c in new:
            left, right, cost = usual.get((c, s)) or usual.get((c, "c")) \
                or (PERSON_ID, PERSON_ID, 10000)
            best[w, left, right, c] = cost
            kinds.setdefault(w, set()).add(c)
            n += 1
    return n


def add_after_names(best, kinds):
    """Adds the words of AFTER_NAMES."""
    known = {x[0] for x in AFTER_NAMES}
    similar = {}
    for cost, (w, left, right, c) in sorted(
            (cost, k) for k, cost in best.items() if k[0] in known):
        similar.setdefault((w, c), (left, right))
    for like, c, cost, words in AFTER_NAMES:
        if (like, c) in similar:
            for w in words.split():
                key = w, *similar[like, c], c
                best[key] = min(cost, best.get(key, cost))
                kinds.setdefault(w, set()).add(c)


def read_table(src):
    """The large table of Sudachi (matrix.def.zip, 128 MB, 72 MB in the
    dictionary)."""
    with zipfile.ZipFile(os.path.join(src, "matrix.def.zip")) as z, \
            z.open("matrix.def") as f:
        m = np.zeros(tuple(map(int, f.readline().split())), np.int16)
        rest = b""
        while True:
            x = f.read(1 << 26)
            if not x:
                return m
            x = rest + x
            cut = x.rfind(b"\n") + 1
            rest = x[cut:]
            v = np.array(x[:cut].split(), np.int32).reshape(-1, 3)
            m[v[:, 0], v[:, 1]] = v[:, 2]


def build(src, out, person_file, extra, contexts=CONTEXTS):
    t0 = time.time()
    best, kinds, said = {}, {}, {}
    for w, left, right, cost, c, reading in lexicon(src):
        if w and len(w.encode()) <= 250:
            key = w, left, right, c
            best[key] = min(cost, best.get(key, cost))
            kinds.setdefault(w, set()).add(c)
            if c in "SM":
                said.setdefault((w, c), set()).add(reading)
    n_words = len(best)
    add_after_names(best, kinds)
    usual = usual_costs(best)
    parts, full = persons(person_file)
    # names that the lexicon does not have, as they are written in Wikipedia
    # and as they are read (りこ, リコ, riko for 莉子)
    spoken = readings(parts, said)
    n_names = add_names(best, kinds, usual, parts) + \
        add_names(best, kinds, usual, spoken)
    for w, (a, b) in spoken.items():
        if script(w) in "kl" and kinds.get(w, set()) & set("SMK"):
            x, y = parts.get(w, (0, 0))
            parts[w] = x + a, y + b
    # full names of persons. When the word is known as something else, only
    # its kinds say that it is a name of a person as well.
    also = set(full) & set(kinds)
    full = [w for w in full if len(w) >= 3 and w not in kinds]
    kinds.update((w, {"P"}) for w in full)
    n_extra = 0
    for path in extra:
        with open(path, encoding="utf-8") as f:
            for line in f:
                w, c = (line.rstrip("\n").split("\t") + ["N"])[:2]
                w = normal(w)[0]
                if w and c not in kinds.get(w, ()):
                    best[w, PERSON_ID, PERSON_ID, c] = \
                        usual.get(("K", script(w)), (0, 0, 10000))[2]
                    kinds.setdefault(w, set()).add(c)
                    n_extra += 1
    best[chr(SPACE), SPACE_ID, SPACE_ID, "y"] = -5000
    unknown = [(k, int(i), int(i), int(cost), c) for k, i, cost, c in
               (x.split() for x in UNKNOWN.splitlines())]
    if contexts:                            # the small table
        with np.load(contexts) as z:
            z = {k: z[k] for k in z.files}
        after, before = z["after"].tolist(), z["before"].tolist()
        more_a, more_b = z["add_after"].tolist(), z["add_before"].tolist()
        unknown = [(k, after[x], before[y], cost + more_a[x] + more_b[y], c)
                   for k, x, y, cost, c in unknown]
        new = {}
        for (w, x, y, c), cost in best.items():
            key = w, after[x], before[y], c
            cost += more_a[x] + more_b[y]
            new[key] = min(cost, new.get(key, cost))
        best, table = new, z["table"]
        person = after[PERSON_ID], before[PERSON_ID]
    else:
        table, person = read_table(src), (PERSON_ID, PERSON_ID)
    costs = full_costs(out + ".parts", best, unknown, table, person,
                       full) if full else []
    best.update(((w, *person, "P"), cost) for w, cost in zip(full, costs))
    numbers = write(out, best, unknown, table, parts, also)
    info = {"sudachidict": EDITION, "words": n_words, "names": n_names,
            "full_names": len(full), "words_added": n_extra,
            "numbers": numbers,
            "sources_sha256": {
                x: sha256(os.path.join(src, x)) for x in sorted(FILES)}}
    with open(os.path.join(out, "about.json"), "w", encoding="utf-8",
              newline="\n") as f:
        json.dump(info, f, indent=1)
    print(json.dumps(info), "%.0f s" % (time.time() - t0))


def full_costs(folder, best, unknown, table, person, full):
    """The costs of full names. MeCab chooses the words with the smallest sum
    of costs. A full name costs LESS than its parts together, so it stays in
    one piece. The difference is smaller when the first or the last part has
    only one character, because such a name is often a part of a longer name
    (小林俊 in 小林俊二). A dictionary without full names, written to `folder`
    for a moment, is used to compute the costs of the parts."""
    trial = "\u25a1" * 3
    write(folder, {**best, (trial, *person, "P"): 0}, unknown, table, {})
    # In a process of its own: fugashi closes the files of a dictionary only
    # at the end of the process, and Windows does not delete open files.
    with multiprocessing.get_context("spawn").Pool(1) as pool:
        costs = pool.apply(name_costs, (folder, trial, full))
        pool.close()
        pool.join()
    shutil.rmtree(folder)
    return costs


def name_costs(folder, trial, full):
    """The costs of full names with the dictionary in `folder`."""
    parse = open_mecab(folder, '-F "%m " -U "%m " -E %pc')
    ends = int(parse(trial).split()[-1])    # the costs of both ends of a line
    costs = []
    for w in full:
        *cut, cost = parse(w).split()
        short = min(len(cut[0]), len(cut[-1])) == 1
        costs.append(int(cost) - ends - LESS[short])
    return costs


def write(out, best, unknown, table, parts, also=()):
    """Writes a dictionary. `best` has the costs of the words: {(word, left
    context, right context, class): cost}, `unknown` the unknown words: (kind
    of characters, left context, right context, cost, class), `table` the
    costs of neighbors: [right context of a word, left context of the next
    word], `parts` the numbers of persons with a family name and a first name,
    and `also` the words that are the name of a well-known person as well."""
    number, kinds, cheap = {}, {}, {}
    for (w, _, _, c), cost in best.items():
        number.setdefault((w, c), FIRST + len(number))
        kinds.setdefault(w, set()).add(c)
        a = cheap.setdefault(w, [None, None])
        i = c in "SMKPN"
        a[i] = cost if a[i] is None else min(a[i], cost)
    tmp = out + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)

    def file(name):
        return open(os.path.join(tmp, name), "w", encoding="utf-8",
                    newline="\n")

    with file("lex.csv") as f:
        for (w, left, right, c), cost in best.items():
            if "," in w or '"' in w:
                q = '"' + w.replace('"', '""') + '"'
            else:
                q = w
            f.write("%s,%d,%d,%d,%s\n" % (
                q, left, right, max(-32768, min(32767, cost)),
                mark(number[w, c])))
    with file("unk.def") as f:
        for i, (kind, left, right, cost, c) in enumerate(unknown):
            f.write("%s,%d,%d,%d,%s\n" % (kind, left, right, cost,
                                          mark(i + 1)))
    with file("matrix.def") as f:
        f.write("%d %d\n" % table.shape)
        for i, row in enumerate(table.tolist()):
            f.write("".join(["%d %d %d\n" % (i, j, x)
                             for j, x in enumerate(row)]))
    left, right = ("".join("%d X%d\n" % (i, i) for i in range(n))
                   for n in table.shape[::-1])
    one = "]\n*\t$1\n"
    for name, text in (
            ("char.def", CHAR_DEF),
            ("dicrc", "cost-factor = 700\nbos-feature = B\neval-size = 1\n"
             "unk-eval-size = 1\nconfig-charset = UTF-8\n"),
            ("left-id.def", left), ("right-id.def", right),
            ("pos-id.def", "* 0\n"),
            ("rewrite.def", "[unigram rewrite" + one + "[left rewrite" + one
             + "[right rewrite" + one),
            ("feature.def", "UNIGRAM U:%F[0]\nBIGRAM B:%L[0]/%R[0]\n")):
        with file(name) as f:
            f.write(text)
    os.makedirs(out, exist_ok=True)
    compile_dictionary(tmp, out)
    shutil.copy(os.path.join(tmp, "dicrc"), out)
    shutil.rmtree(tmp)
    # without the time, so that two runs write the same file
    with open(os.path.join(out, "words.tsv.gz"), "wb") as raw, \
            gzip.GzipFile("", "wb", 6, raw, mtime=0) as z, \
            io.TextIOWrapper(z, encoding="utf-8", newline="\n") as f:
        for i, (_, _, _, _, c) in enumerate(unknown):
            f.write("%d\t\tU%s\t\t\t\t\n" % (i + 1, c))
        for (w, c), n in number.items():
            a, b = cheap[w]                 # as another word, as a name
            share = "" if b is None else \
                9 if a is None else max(-4, min(4, round((a - b) / 2000)))
            k = kinds[w] | {"P"} if w in also else kinds[w]
            f.write("%d\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
                (n, w, c, "".join(sorted(k)), share)
                + tuple(parts.get(w, ("", "")))))
    return FIRST + len(number)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()


def compile_dictionary(src, out):
    args = ["-d", src, "-o", out, "-f", "utf-8", "-t", "utf-8"]
    for program in ("mecab-dict-index", "/usr/lib/mecab/mecab-dict-index",
                    "/opt/homebrew/opt/mecab/libexec/mecab/mecab-dict-index",
                    "/usr/local/opt/mecab/libexec/mecab/mecab-dict-index"):
        path = shutil.which(program)
        if path:
            subprocess.run([path] + args, check=True,
                           stdout=subprocess.DEVNULL)
            return
    # in a process of its own, because it prints the progress of every step
    subprocess.run([sys.executable, "-c", "import sys, fugashi; "
                    "fugashi.build_dictionary(sys.argv[1])",
                    shlex.join(["mecab-dict-index"] + args)], check=True,
                   stdout=subprocess.DEVNULL)


def fetch(src):
    import urllib.request
    os.makedirs(src, exist_ok=True)
    for name, sha in FILES.items():
        path = os.path.join(src, name)
        if not os.path.exists(path):
            url = SITE + EDITION + "/" + name
            print(url)
            r = urllib.request.Request(url, headers={"User-Agent": "yanma"})
            with urllib.request.urlopen(r, timeout=60) as f, \
                    open(path + ".tmp", "wb") as g:
                shutil.copyfileobj(f, g, 1 << 20)
            os.replace(path + ".tmp", path)
        if sha256(path) != sha:
            sys.exit("%s is damaged or belongs to another edition of "
                     "SudachiDict. Delete it and try again." % path)


def pack(folder, archive):
    """The archive that `yanma download` fetches. The same files always lead
    to the same archive."""
    dictionary.check(folder)
    files = [os.path.join(DOCS, x) for x in dictionary.LICENSES] + \
        [os.path.join(folder, x) for x in sorted(dictionary.FILES)]
    with tarfile.open(archive, "w:xz", preset=9) as t:
        for path in files:
            x = tarfile.TarInfo(
                dictionary.NAME + "/" + os.path.basename(path))
            x.size = os.path.getsize(path)
            with open(path, "rb") as f:
                t.addfile(x, f)
    print(sha256(archive), os.path.getsize(archive), archive)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("sources")
    p = sub.add_parser("build")
    p.add_argument("sources")
    p.add_argument("out")
    p.add_argument("--persons")
    p.add_argument("--extra", nargs="*", default=[])
    p.add_argument("--contexts", default=CONTEXTS,
                   help="small table of names_contexts.py, or an empty text "
                   "for the large table of Sudachi")
    p = sub.add_parser("pack")
    p.add_argument("folder")
    p.add_argument("archive")
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        fetch(a.sources)
    elif a.cmd == "pack":
        pack(a.folder, a.archive)
    else:
        build(a.sources, a.out.rstrip("/"), a.persons, a.extra, a.contexts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
