"""names_rules.py: finds names of persons with fixed rules, for the comparison
with the weights that yanma uses.

MeCab cuts the text into words with the dictionary of names_dictionary.py.
These words are names:
  - words that MeCab marks as a family name, a first name or another name of a
    person. MeCab decides this with the costs of the words and of their
    neighbors.
  - words before a form of address such as さん or ちゃん, unless they name a role
    (お客さん, 看護師さん) or are an ordinary noun that cannot be a name.
Words of a name that stand next to each other become one name.

Usage:
    names_rules.py GOLD ... --dic FOLDER [--share SHARE] [--log SCORES.json]
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys

import numpy as np

from names_score import read_gold, score, stratum_weights
from yanma import finder as nf

FORMS = frozenset("""さん ちゃん くん 君 様 さま 氏 たん ちゃま さーん ちゃーん くーん サン チャン
クン ちん はん 嬢 殿 さんち ちゃんち くんち""".split())
TITLES = frozenset("""先生 先輩 選手 監督 部長 課長 社長 店長 教授 容疑者 被告 投手 アナ 議員
首相 大統領 大臣 知事 市長""".split())
ROLES = frozenset("""皆 みな みんな お客 客 お母 母 お父 父 お兄 兄 お姉 姉 お婆 お爺 お祖母 お祖父
奥 旦那 赤 お嬢 嬢 お子 子 お孫 孫 娘 息子 嫁 婿 叔母 叔父 伯母 伯父 姪 甥 看護師 看護婦 神 仏
お疲れ 疲れ 苦労 ご苦労 世話 お世話 王 お姫 姫 殿 業者 職人 店員 大工 芸人 おっ おばあ おじい
おかあ おとう おねえ おにい おば おじ ばあ じい ねえ にい かあ とう おねー おにー おかー おとー
にー ねー かー とー ばー じー ばぁ じぃ ねぇ にぃ かぁ とぉ 婆 爺 祖母 祖父 わん ワン ニャン
にゃん 猫 犬 兎 うさぎ ママ パパ 住人 住民 管理人 スタッフ 運転手 受付 婦人 主人 ご主人 ご 一般
本 外 若 新人 素人 どちら どなた どこ 何 誰 たく 沢 あちら こちら お 同僚 友達 友 隣 お隣 近所
オーナー マスター 女将 大家 坊 お坊 坊主 巫女 巡査 警官 お巡り おまわり 達 仲間 閲覧者 読者
ファン""".split())


class Rules:
    def __init__(self, folder):
        self.words = nf.Words(folder)
        kind, can = {}, {}
        with gzip.open(os.path.join(folder, "words.tsv.gz"), "rt",
                       encoding="utf-8") as f:
            for line in f:
                n, _, c, kinds = line.split("\t")[:4]
                kind[int(n)] = c
                can[int(n)] = bool(set(kinds) & set("SMKPN"))
        size = max(kind) + 1
        self.kind = [kind.get(i, "y") for i in range(size)]
        self.can = [can.get(i, False) for i in range(size)]

    def find_lines(self, texts):
        """For every text the list of names as (first, after the last)."""
        clean = [t.replace("\n", " ") for t in texts]
        norm, pos = nf.normal("\n".join(clean))
        number, start, stop, line = self.words.cut(norm)
        kind = [self.kind[n] for n in number.tolist()]
        word = [norm[s:e] for s, e in zip(start.tolist(), stop.tolist())]
        line = line.tolist()
        name = [c in "SMKPN" or c == "UK" for c in kind]
        for i in range(1, len(word)):
            form = word[i] in FORMS
            if (not form and word[i] not in TITLES) or line[i] != line[i - 1]:
                continue
            c, w = kind[i - 1], word[i - 1]
            if w in ROLES or c[-1] in "ysp" or c == "n":
                name[i - 1] = False
            elif c[0] == "U" or self.can[number[i - 1]]:
                name[i - 1] = True
            elif form and c not in "CG":
                name[i - 1] = True
        first, _, _ = hit = nf._runs(
            np.array(name, bool), np.array(line), np.ones(len(name)))
        s, e = start[first], stop[hit[1]]
        if pos is not None:
            pos = np.append(pos, sum(map(len, clean)) + len(clean) - 1)
            s, e = pos[s], pos[e]
        out = [[] for _ in texts]
        size = np.array([len(t) + 1 for t in clean], np.int64)
        begin = np.cumsum(size) - size
        for a, b, i in zip(s.tolist(), e.tolist(), (np.searchsorted(
                begin, s, "right") - 1).tolist()):
            out[i].append((a - int(begin[i]), b - int(begin[i])))
        return out


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("gold", nargs="+")
    ap.add_argument("--dic", required=True)
    ap.add_argument("--share", type=float, default=0,
                    help="share of the sentences with a cue in the corpus "
                    "(one score for all\nfiles, see names_score.py)")
    ap.add_argument("--samples", type=int, default=1000)
    ap.add_argument("--log")
    a = ap.parse_args(argv)
    rules, log = Rules(a.dic), {}
    for paths in [a.gold] if a.share else [[path] for path in a.gold]:
        rows = read_gold(paths, True)
        weights = stratum_weights(rows, a.share) if a.share else None
        x = score(rows, rules.find_lines([r["text"] for r in rows]), weights,
                  a.samples)
        name = " + ".join(map(os.path.basename, paths))
        log[name] = x
        print(name, json.dumps(x), flush=True)
    if a.log:
        with open(a.log, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"tools": log}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
