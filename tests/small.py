"""A small dictionary with weights written by hand, for the tests.

It is written with the scripts in training/, so these tests also need the
package fugashi or the program mecab-dict-index.
"""
import gzip
import os
import sys
import tempfile
import unittest

import numpy as np

from yanma import finder as F
from yanma import names as N

HERE = os.path.dirname(os.path.abspath(__file__))
TRAINING = os.path.join(HERE, "..", "training")
sys.path.insert(0, TRAINING)
import names_dictionary as D  # noqa: E402
import names_train as T  # noqa: E402

NAME, PUBLIC = "[[PERSON]]", "[[PUBLIC_PERSON]]"
USER, ADDRESS = "[[USER]]", "[[ADDRESS]]"

WORDS = {"S": "田中 鈴木 佐藤 たなか", "M": "太郎 花子 まみ タロウ 田中",
         "s": "さん ちゃん くん 様", "J": "は の が と に を です ので",
         "C": "本 猫 天気 雨", "G": "渋谷 太郎", "V": "行く 来た", "I": "おはよう",
         "R": "今日 昨日"}
# Weights written by hand: [begins a name, continues a name]
WEIGHTS = {"c=S": [3, 1], "c=M": [2, 3], "c=UK": [1, 1], "c=J": [-4, -4],
           "c=s": [-5, -5], "c=y": [-6, -6], "1h=1": [2.5, 2], "h=1": [-3, -3],
           "-1c=S": [-1, 2], "t=x": [-3, -3], "f=田": [.5, 0], "2-S-M": [0, 1],
           "3^-S-J": [-.5, 0], "-1edge": [.2, 0], "w=花子": [.5, .5],
           "1w=の": [-.4, 0], "2c=V": [.1, .1], "-2edge": [0, .1]}
STEPS = np.array([[1, -.5, -9], [0, -2, 1], [0, -2, .5]])


def unknown_words():
    """The unknown words of the dictionary with only one kind of context."""
    return [(k, 0, 0, int(cost), c) for k, _, cost, c in
            (x.split() for x in D.UNKNOWN.splitlines())]


def tiny_dictionary(folder, weights=WEIGHTS, steps=STEPS):
    best = {(w, 0, 0, c): (5000 if c in "SMK" else 4000) - 500 * len(w)
            for c, ws in WORDS.items() for w in ws.split()}
    best[chr(F.SPACE), 0, 0, "y"] = -5000
    D.write(folder, best, unknown_words(), np.zeros((1, 1), np.int16),
            {"田中": (50, 0), "太郎": (0, 30)})
    save_weights(folder, os.path.join(folder, "weights.npz"), weights, steps)
    with open(os.path.join(folder, "about.json"), "w",
              encoding="utf-8") as f:
        f.write("{}")


def save_weights(folder, path, weights, steps=STEPS, table=None):
    T.save(path, T.tables(weights, steps, table or T.Table(folder)),
           {"cut": 0.5})


def masked(step, text):
    """The text with a placeholder for every passage that a step finds."""
    out, pos = [], 0
    for s, e, what, _ in step.spans(text):
        out += text[pos:s], "[[%s]]" % what
        pos = e
    return "".join(out) + text[pos:]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # fugashi closes the files of a dictionary only at the end of the
        # process, and Windows does not delete open files
        cls.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.dic = os.path.join(cls.dir.name, "a folder (1)")
        tiny_dictionary(cls.dic)
        cls.public = os.path.join(cls.dir.name, "public.txt.gz")
        with gzip.open(cls.public, "wt", encoding="utf-8") as f:
            f.write("織田信長\n信長\n麻生太郎\nJohnnyDepp\nヨン様\n昭和天皇\n")
        cls.step = N.NameStep(cls.dic, cls.public)

    @classmethod
    def tearDownClass(cls):
        cls.step = None
        cls.dir.cleanup()
