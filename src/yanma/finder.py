"""Finds names of persons in Japanese text.

MeCab cuts the text into words with a dictionary of our own
(training/names_dictionary.py). A conditional random field, the statistical
method that MeCab itself uses, then decides for every word whether it begins a
name, continues a name or is no name. It adds up the weights of signs, for
example "the next word is さん" or "the word is a family name in the dictionary".
The weights were computed from labeled sentences (training/names_train.py).
There is no neural network.

The weights of all signs of a word are added up before the program starts, so
that every word of the dictionary has one row of a table. The program only
looks up the rows and adds them, so it is almost as fast as MeCab alone.

Needs numpy and one of the packages fugashi and mecab-python3, or an installed
MeCab.

    from yanma import dictionary, finder
    f = finder.Finder(dictionary.folder())
    start, stop, share, sure = f.find(text)
"""
from __future__ import annotations

import json
import os
import shlex
import sys
import unicodedata

import numpy as np

# --------------------------------------------------------------------------
# Characters
# --------------------------------------------------------------------------

SPACE = 0x2423              # ␣, because spaces get lost in MeCab and fugashi
OTHER = 0x25A1              # for characters outside of the basic plane
RARE = {0x20BB7: 0x5409, 0x20B9F: 0x53F1}       # other forms of 吉 and 叱
_HALF = "ｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾊﾋﾌﾍﾎｳ"
_VOICED = "ガギグゲゴザジズゼゾダヂヅデドバビブベボヴ"

# The number of a word stands in the output of MeCab as two characters from
# the private planes of Unicode
PLANE_1, PLANE_2, BITS = 0xF0000, 0x100000, 15


def _tables():
    """The ordinary form of every character of the basic plane: letters and
    digits become narrow, letters become lower case, half-width katakana
    become wide, and all spaces and control characters become one space."""
    t = np.arange(1 << 16, dtype=np.uint16)
    for i in range(1 << 16):
        c = chr(i)
        kind = unicodedata.category(c)
        if i == 10:
            continue
        if kind in ("Zs", "Zl", "Zp", "Cc"):
            t[i] = SPACE
        elif kind in ("Cs", "Co", "Cn"):
            t[i] = OTHER
        else:
            n = {"ﾞ": "゛", "ﾟ": "゜"}.get(c) or \
                unicodedata.normalize("NFKC", c).lower()
            if len(n) == 1 and n != " " and ord(n) < 1 << 16:
                t[i] = ord(n)
    v = np.zeros((2, 1 << 16), np.uint16)
    for a, b in zip(_HALF, _VOICED):
        v[0, ord(a)] = ord(b)
    for a, b in zip("ﾊﾋﾌﾍﾎ", "パピプペポ"):
        v[1, ord(a)] = ord(b)
    return t, v


TABLE, VOICE = _tables()


def codes(text):
    return np.frombuffer(text.encode("utf-32-le", "surrogatepass"), np.uint32)


def normal(text):
    """The text in its ordinary form, and the position in the text of every
    character of the ordinary form (None if nothing moves). Only a half-width
    letter with a sign for a voiced sound (ﾌﾞ) becomes shorter."""
    a = codes(text)
    if a.size and a.max() > 0xFFFF:
        a = a.copy()
        for x, y in RARE.items():
            a[a == x] = y
        a[a > 0xFFFF] = OTHER
    b, pos = TABLE[a], None
    sign = np.flatnonzero((a == 0xFF9E) | (a == 0xFF9F))
    sign = sign[sign > 0]
    if sign.size:
        to = VOICE[a[sign] - 0xFF9E, a[sign - 1]]
        sign, to = sign[to > 0], to[to > 0]
        b[sign - 1] = to
        keep = np.ones(b.size, bool)
        keep[sign] = False
        b, pos = b[keep], np.flatnonzero(keep)
    return b.astype("<u2").tobytes().decode("utf-16-le"), pos


# --------------------------------------------------------------------------
# Words
# --------------------------------------------------------------------------

UNKNOWN = 100               # smaller numbers are for unknown words


def open_mecab(folder, form='-F %H%m -U %H%m -E ""'):
    """The function that cuts one line. Its output is the line with the number
    of every word before the word, unless `form` asks for something else."""
    args = '-r %s -d "%s" %s' % (os.devnull, folder.replace(os.sep, "/"), form)
    try:
        import fugashi
        return fugashi.GenericTagger(args).parse
    except ImportError:
        pass
    try:
        import MeCab
        return MeCab.Tagger(args).parse
    except ImportError:
        return _installed_mecab(["mecab"] + shlex.split(args))


def _installed_mecab(args):
    """The same with an installed MeCab, for versions of Python for which the
    packages do not exist."""
    import ctypes
    from ctypes.util import find_library
    places = [os.path.join(folder, name) for folder in (
        os.path.join(sys.prefix, "lib"), "/opt/homebrew/lib",
        "/usr/local/lib", "") for name in ("libmecab.dylib", "libmecab.so.2")]
    args = [os.fsencode(x) for x in args]
    for path in filter(None, places + [find_library("mecab")]):
        try:
            lib = ctypes.CDLL(path)
        except OSError:
            continue
        new, parse = lib.mecab_new, lib.mecab_sparse_tostr2
        new.argtypes = ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)
        new.restype = ctypes.c_void_p
        parse.argtypes = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t
        parse.restype = ctypes.c_char_p
        mecab = new(len(args), (ctypes.c_char_p * len(args))(*args))
        if not mecab:
            raise RuntimeError("MeCab cannot open the dictionary")

        def cut(line):
            line = line.encode("utf-8")
            return parse(mecab, line, len(line)).decode("utf-8")
        # macOS has a library of its own with this name (/usr/lib), which
        # returns empty lines
        if "あ" in cut("あ"):
            return cut
    raise ImportError("MeCab is missing")


class Words:
    """The words of a text as arrays."""

    def __init__(self, folder):
        self.parse = open_mecab(folder)

    def cut(self, norm):
        """(number, start, stop, line) of all words of a text in ordinary
        form. The positions are positions in this text."""
        parse = self.parse
        out = "\n".join([parse(x) if x else "" for x in norm.split("\n")])
        a = codes(out)
        first = (a >= PLANE_1) & (a < PLANE_2)
        end = a == 10
        p = np.flatnonzero(first)
        number = ((a[p] - PLANE_1) << BITS) + (a[p + 1] - PLANE_2)
        start = p - 2 * np.arange(p.size)
        both = np.flatnonzero(first | end)          # where words can end
        k = np.searchsorted(both, p)
        nxt = np.append(both, a.size)[k + 1]
        stop = start + (nxt - p - 2)
        line = np.cumsum(end)[p]
        if a.size - 2 * p.size != len(norm):
            raise ValueError("MeCab lost characters of the text")
        return number.astype(np.int64), start, stop, line


# --------------------------------------------------------------------------
# Signs
# --------------------------------------------------------------------------

HON = frozenset("""さん ちゃん くん 君 様 さま 氏 たん ちゃま さーん ちゃーん くーん サン
チャン クン さんち ちゃんち くんち ちん はん 嬢 殿 先生 先輩 選手 監督 部長 課長 社長 店長 教授 容疑者 被告 投手 アナ
議員""".split())
# words for relatives, roles and endings of nicknames, which often stand
# directly after a name (まみ姉, たけしパパ, まみっち)
ROLES = frozenset("""姉 姉さん 姉ちゃん 姐さん ねえさん ねえちゃん ねぇさん ねぇちゃん ねーさん ねーちゃん ねぇ ねえ
兄 兄さん 兄ちゃん にいさん にいちゃん にぃさん にぃちゃん にーさん にーちゃん にぃ
母 母さん 母ちゃん お母さん かあちゃん かーちゃん ママ 父 父さん 父ちゃん お父さん とうちゃん とーちゃん パパ
おばさん おばちゃん 叔母さん 伯母さん おじさん おじちゃん 叔父さん 伯父さん
婆ちゃん ばあちゃん ばぁちゃん ばーちゃん おばあちゃん お婆ちゃん 爺ちゃん じいちゃん じぃちゃん じーちゃん
おじいちゃん お爺ちゃん 夫妻 夫婦 一家 家 宅
師匠 隊長 コーチ 後輩 会長 専務 常務 係長 主任 校長 博士 画伯 女史 王子 姫 大先生 サマ センパイ センセー
っち っぴ っぺ りん リン ぴょん ぽん にゃん やん しゃん タン""".split())
CLASSES = ["^"] + list("SMKPNGOCDVARIJpsny") + \
    ["U" + x for x in "CKOGIny"]            # ^ is the edge of a line


def shape(word):
    """The kinds of characters of a word."""
    s = set()
    for c in word:
        if "ぁ" <= c <= "ゖ":
            s.add("h")
        elif "ァ" <= c <= "ヺ":
            s.add("k")
        elif c == "ー":
            s.add("ー")
        elif "一" <= c <= "鿿" or c in "々ヶ":
            s.add("K")
        elif c.isdigit():
            s.add("0")
        elif c.isalpha():
            s.add("a" if c.isascii() else "z")
        else:
            s.add("x")
    return "".join(sorted(s))


def signs(word, kind, about=()):
    """The signs of a word: those that count for the word itself, for the
    words next to it, and for the words two places away. `about` has more
    signs from the table of the dictionary and from a corpus. A word that is
    not in the dictionary does not become a sign itself, so that the weights
    contain no rare names from the labeled sentences."""
    own = ["c=" + kind, "t=" + shape(word), "l=%d" % min(len(word), 6),
           "h=%d" % (1 if word in HON else 2 if word in ROLES else 0)]
    if kind[0] != "U":
        own.append("w=" + word)
    own += about
    near = [x for x in own if x[0] in "cwthkrFGdRuvz"]
    far = [x for x in own if x[0] in "cwtFGu"]
    own += ["f=" + word[0], "e=" + word[-1], "f2=" + word[:2],
            "e2=" + word[-2:]]
    return own, near, far


# --------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------

def read_head(folder):
    """The description of the weights in a folder."""
    with np.load(os.path.join(folder, "weights.npz")) as z:
        return json.loads(z["head"].tobytes().decode("utf-8"))


class Finder:
    """Finds names with the dictionary and the weights in a folder."""

    ROOM = 1 << 16                          # rows for unknown words
    floor = 0.02                            # see shares

    def __init__(self, folder, weights=None, words=None):
        self.words = words or Words(folder)
        with np.load(weights or os.path.join(folder, "weights.npz")) as z:
            self.head = json.loads(z["head"].tobytes().decode("utf-8"))
            self.row = z["row"]             # number of a word: row
            self.kind = z["kind"]           # number of a word: class
            table = z["table"].astype(np.float32) / self.head["scale"]
            self.edge = z["edge"]           # [place 1 to 4, begin or go on]
            self.pair = z["pair"]           # [class, next class, 4 values]
            self.three = z["three"]
            self.fine = z["fine"]           # number of a word: fine class
            self.pair2 = z["pair2"]         # the same as pair for these
            self.step = z["step"]           # [label before, label]
            names, weights = z["signs"], z["weights"]
        self.table = np.concatenate(
            [table, np.zeros((self.ROOM, table.shape[1]), np.float32)])
        self.base = len(table)
        self.weight = {k: w for k, w in zip(
            names.tobytes().decode("utf-8").split("\n"), weights)}
        self.seen = {}
        self.cut = self.head["cut"]

    def _new_word(self, word, kind):
        """The row of an unknown word."""
        r = np.zeros(self.table.shape[1], np.float32)
        own, near, far = signs(word, CLASSES[kind])
        get = self.weight.get
        for place, xs in (("", own), ("-1", near), ("1", near), ("-2", far),
                          ("2", far)):
            k = ("", "-1", "1", "-2", "2").index(place) * 2
            for x in xs:
                w = get(place + x)
                if w is not None:
                    r[k:k + 2] += w
        return r

    def rows(self, norm, number, start, stop):
        """The rows of the words, and their classes."""
        row, kind = self.row[number].astype(np.int64), self.kind[number]
        new = np.flatnonzero(number < UNKNOWN)
        if new.size:
            room = len(self.table) - self.base
            if len(self.seen) + new.size > room:
                self.seen = {}
                if new.size > room:         # a text with very many of them
                    self.table = np.concatenate([self.table, np.zeros(
                        (new.size - room, self.table.shape[1]), np.float32)])
            seen, to = self.seen, []
            for k, s, e in zip(kind[new].tolist(), start[new].tolist(),
                               stop[new].tolist()):
                key = k, norm[s:e]
                r = seen.get(key)
                if r is None:
                    r = seen[key] = self.base + len(seen)
                    self.table[r] = self._new_word(key[1], k)
                to.append(r)
            row[new] = to
        return row, kind

    def scores(self, row, kind, line, fine):
        """For every word the sum of the weights of its signs, for "begins a
        name" and "continues a name", compared with "no name"."""
        r = self.table[row]
        n = len(row)
        s = r[:, 0:2].copy()
        same1 = line[1:] == line[:-1]
        same2 = line[2:] == line[:-2]
        before, after = np.ones(n, bool), np.ones(n, bool)  # at the edge?
        before[1:], after[:-1] = ~same1, ~same1
        before2, after2 = np.ones(n, bool), np.ones(n, bool)
        before2[2:], after2[:-2] = ~same2, ~same2
        s[1:] += r[:-1, 2:4] * same1[:, None]
        s[:-1] += r[1:, 4:6] * same1[:, None]
        s[2:] += r[:-2, 6:8] * same2[:, None]
        s[:-2] += r[2:, 8:10] * same2[:, None]
        for at, w in zip((before, after, before2, after2), self.edge):
            s[at] += w
        for k, pair, three in ((kind, self.pair, self.three),
                               (fine, self.pair2, None)):
            k = k.astype(np.int64)          # the class 0 is the edge
            left, right = np.zeros(n, np.int64), np.zeros(n, np.int64)
            left[1:] = np.where(same1, k[:-1], 0)
            right[:-1] = np.where(same1, k[1:], 0)
            s += pair[left, k, 0:2]
            s += pair[k, right, 2:4]
            if three is not None:
                s += three[left, k, right]
        return s

    def shares(self, s, line):
        """The probability of every word to be in a name, and the probability
        to be the first word of a name."""
        n = len(s)
        inside, begin = np.zeros(n), np.zeros(n)
        if not n:
            return inside, begin
        first = np.flatnonzero(np.diff(line, prepend=-1))
        w = np.ones((n, 3))
        w[:, 1:] = np.exp(np.clip(s, -40, 40))
        m = np.exp(self.step - self.step[0, 0])
        m[0, 2] = 0                         # nothing to continue
        # Lines in which any name has a probability below `floor` are left
        # out. The product is at least this probability: beginnings, their
        # transitions, and all ways to continue a name.
        a, b = np.add.reduceat(w[:, 1:], first).T
        most = a * max(1, m[:, 1].max()) * max(1, m[1:, 0].max()) * \
            np.exp(np.minimum(b * m[1:, 2].max(), 50))
        use = most >= self.floor
        count = np.diff(np.append(first, n))[use]
        first = first[use]
        if not len(first):
            return inside, begin
        order = np.argsort(-count, kind="stable")
        first, count = first[order], count[order]
        size = int(count[0])
        active = np.searchsorted(-count, -np.arange(size), "left")
        f = np.empty((n, 3))
        x = None
        for i in range(size):
            at = first[:active[i]] + i
            x = w[at] * (1, 1, 0) if x is None else x[:len(at)] @ m * w[at]
            x /= x.sum(1, keepdims=True)
            f[at] = x
        g = np.ones((len(first), 3))
        for i in range(size - 1, -1, -1):
            k = active[i]
            at = first[:k] + i
            p = f[at] * g[:k]
            p /= p.sum(1, keepdims=True)
            inside[at], begin[at] = 1 - p[:, 0], p[:, 1]
            h = (w[at] * g[:k]) @ m.T
            g[:k] = h / h.sum(1, keepdims=True)
        return inside, begin

    def read(self, text):
        """The words of a text as five arrays: first position, position after
        the last character, class (see CLASSES), line, and the probability to
        be a part of a name. The positions of the first two arrays belong to
        the ordinary form of the text. The last result maps them to the text
        itself (see normal)."""
        norm, pos = normal(text)
        number, start, stop, line = self.words.cut(norm)
        row, kind = self.rows(norm, number, start, stop)
        inside, _ = self.shares(
            self.scores(row, kind, line, self.fine[number]), line)
        return start, stop, kind, line, inside, pos

    def find(self, text, cut=None, low=None):
        """All names in a text with any number of lines. Returns four arrays:
        first position, position after the last character, probability, and
        True when the name is sure (probability of at least `cut`). With
        `low`, passages with a probability between low and cut are returned
        as well, as names that are not sure."""
        cut = self.cut if cut is None else cut
        start, stop, _, line, inside, pos = self.read(text)
        hit = inside >= cut
        s, e, p = _runs(hit, line, inside)
        sure = np.ones(len(s), bool)
        if low is not None and low < cut:
            s2, e2, p2 = _runs((inside >= low) & ~hit, line, inside)
            order = np.argsort(np.concatenate((s, s2)), kind="stable")
            s, e, p = (np.concatenate(x)[order]
                       for x in ((s, s2), (e, e2), (p, p2)))
            sure = np.concatenate((sure, np.zeros(len(s2), bool)))[order]
        s, e = start[s], stop[e]
        if pos is not None:
            pos = np.append(pos, len(text))
            s, e = pos[s], pos[e]
        return s, e, p, sure

    def find_lines(self, texts, cut=None):
        """For every text the list of names as (first, after the last)."""
        clean = [t.replace("\n", " ") for t in texts]
        start, stop, _, _ = self.find("\n".join(clean), cut)
        out = [[] for _ in texts]
        size = np.array([len(t) + 1 for t in clean], np.int64)
        begin = np.cumsum(size) - size
        for s, e, i in zip(start.tolist(), stop.tolist(), (np.searchsorted(
                begin, start, "right") - 1).tolist()):
            out[i].append((s - int(begin[i]), e - int(begin[i])))
        return out


def _runs(hit, line, share):
    """First and last word of all runs of words in a name, and the largest
    probability in the run."""
    first, last = hit.copy(), hit.copy()
    if not hit.any():
        nothing = np.empty(0, np.int64)
        return nothing, nothing, np.empty(0)
    same = line[1:] == line[:-1]
    first[1:] &= ~(hit[:-1] & same)
    last[:-1] &= ~(hit[1:] & same)
    s, e = np.flatnonzero(first), np.flatnonzero(last)
    return s, e, np.maximum.reduceat(np.where(hit, share, 0), s)
