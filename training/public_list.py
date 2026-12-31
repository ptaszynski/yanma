"""public_list.py: writes the list of public persons and the list of names for
the dictionary.

The list has the names of real persons whose article in the Japanese Wikipedia
was read often in 2009, when the blogs of the YACIS corpus were written. yanma
compares every name that it finds with this list. The list does not decide
what is a name, so a name in it that is also an ordinary word does no harm.

Which names are in the list:
  - Names of persons with at least --full views in the chosen hours: the title
    of the article, the titles of the pages that lead to it (redirects) and,
    for persons with 40 views or more, the Japanese names in Wikidata.
  - Short names (one word, for example a stage name) only with --short views.
    Nicknames of at most four kana or Latin letters are left out, because many
    private persons have the same nickname. The best known ones are in MORE.
  - Last names of foreigners in katakana, when one person has --short views
    and half of the views of all persons with this last name.
  - The names in MORE below, which are well known but missing in the sources
    or left out by these rules.
  - Ordinary Japanese family names and first names are not in the list,
    because they do not show which person is meant.

Input, all in one folder:
  from https://dumps.wikimedia.org/jawiki/latest/
    jawiki-latest-{page,redirect,linktarget,categorylinks,page_props}.sql.gz
  from https://dumps.wikimedia.org/other/pagecounts-raw/2009/
    some hours, only the lines of the Japanese Wikipedia, for example
    pigz -dc pagecounts-20090614-030000.gz | grep -a '^ja ' | gzip \\
        > ja-2009061403.txt.gz
and the CSV files of the package japanese-personal-name-dataset (MIT license).

Usage:
    public_list.py wikidata FOLDER              asks query.wikidata.org for the
                                                Japanese names of the persons,
                                                writes FOLDER/wikidata.json
    public_list.py build FOLDER NAMES_FOLDER --out public_persons.txt.gz
    public_list.py names FOLDER SOURCES --public public_persons.txt.gz
                         --out persons.tsv.gz

The last command writes the names of all persons with an article, whether it
was read often or not, for names_dictionary.py: first the family names and
first names with the number of persons who have them, then the full names.
SOURCES is the folder with the sources of the Sudachi dictionary, which shows
where a family name ends.
"""
from __future__ import annotations

import argparse
import csv
import glob
import gzip
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from urllib.parse import unquote_to_bytes, urlencode

from yanma.names import plain

PERSON = re.compile(r"存命人物|生年不明|没年不明|生没年不明|生年未記載|没年未記載"
                    r"|(紀元前)?\d+年代?[生没]|(紀元前)?\d+世紀[生没]")
STRING = rb"'((?:[^'\\]|\\.)*)'"
WIKIDATA_VIEWS = 40

# Names that everybody knows: first names of historical persons, nicknames of
# the years before 2010, and wrestlers of sumo, whose articles have a longer
# title (朝青龍明徳).
MORE = """
信長 秀吉 家康 信玄 謙信 政宗 龍馬 竜馬 義経 頼朝 弁慶 幸村 光秀 兼続 三成 利休 清盛 尊氏
義満 義政 秀忠 家光 綱吉 吉宗 慶喜 斉彬 海舟 隆盛 利通 晋作 歳三 諭吉 信繁 勝頼 元就 長政
北斎 広重 歌麿 写楽 芭蕉 一茶 蕪村 漱石 鴎外 啄木 子規 太宰 芥川 空海 最澄 親鸞 日蓮 法然
キムタク ゆうこりん しょこたん しょこタン 松潤 マツジュン まつじゅん 山P 山ピー ミキティ
のりピー ヨン様 ペ様 マー君 ハンカチ王子 ハニカミ王子 エビちゃん ガッキー あやや ゴマキ ごまき
あいぼん なっち ユーミン ヒッキー タッキー イノッチ トヨエツ とよえつ ゴクミ マチャミ ナベツネ
ブラピ ジョニデ レオ様 シュワちゃん クリロナ さんま 欽ちゃん 鶴瓶 たかじん ナイナイ岡村
ゴン中山 ミスチル桜井 小室哲哉 ダルビッシュ オバマ クリントン ブッシュ ヒラリー プーチン
サルコジ ヒトラー ベッカム マイケルジャクソン
朝青龍 白鵬 魁皇 琴欧洲 琴光喜 朝赤龍 把瑠都 高見盛 貴乃花 若乃花 武蔵丸 小錦 千代の富士
""".split()


def rows(path, size=1 << 24):
    """The bytes of a compressed file in blocks of whole lines."""
    p = subprocess.Popen(["gzip", "-dc", path], stdout=subprocess.PIPE)
    rest = b""
    while True:
        b = p.stdout.read(size)
        if not b:
            break
        b = rest + b
        cut = b.rfind(b"\n") + 1
        rest = b[cut:]
        yield b[:cut]
    if rest:
        yield rest
    p.stdout.close()
    if p.wait():
        raise OSError("cannot read " + path)


def text(b):
    return re.sub(rb"\\(.)", rb"\1", b).decode("utf-8", "replace") \
        .replace("_", " ")


def persons(folder):
    """{title: ([other names], Wikidata id, sort key)} of all articles about
    persons: articles in a category for the year of birth or death or for
    living persons."""
    f = os.path.join(folder, "jawiki-latest-%s.sql.gz")
    pat = re.compile(rb"^\((\d+),14," + STRING + rb"\)", re.M)
    cats = set()
    for b in rows(f % "linktarget"):
        cats.update(int(i) for i, t in pat.findall(b)
                    if PERSON.fullmatch(text(t)))
    pat = re.compile(rb"^\((\d+),.*,(\d+)\)[,;]\r?$", re.M)
    found = set()
    for b in rows(f % "categorylinks"):
        found.update(int(p) for p, c in pat.findall(b) if int(c) in cats)
    pat = re.compile(rb"^\((\d+),0," + STRING + rb",(\d),", re.M)
    title = {}
    for b in rows(f % "page"):
        for i, t, r in pat.findall(b):
            title[int(i)] = (text(t), r == b"1")
    out = {title[p][0]: ([], "", "") for p in found
           if p in title and not title[p][1]}
    pat = re.compile(rb"^\((\d+),0," + STRING + rb",(?:" + STRING +
                     rb"|NULL),(?:" + STRING + rb"|NULL)\)", re.M)
    for b in rows(f % "redirect"):
        for i, t, wiki, part in pat.findall(b):
            t = text(t)
            if t in out and not wiki and not part and int(i) in title:
                out[t][0].append(title[int(i)][0])
    pat = re.compile(rb"^\((\d+),'(wikibase_item|defaultsort)'," + STRING,
                     re.M)
    for b in rows(f % "page_props"):
        for i, what, x in pat.findall(b):
            t, other = title.get(int(i), ("", True))
            if t in out and not other:
                a, q, key = out[t]
                out[t] = (a, text(x), key) if what[0] == 119 else \
                    (a, q, text(x))
    return out


def page_views(folder):
    """Views of the pages of the Japanese Wikipedia in the given hours."""
    views = Counter()
    files = sorted(glob.glob(os.path.join(folder, "ja-*.txt.gz")))
    for path in files:
        for b in rows(path):
            for t, n in re.findall(rb"^ja (\S+) (\d+) ", b, re.M):
                try:
                    t = unquote_to_bytes(t).decode("utf-8")
                except UnicodeDecodeError:
                    continue
                views[t.replace("_", " ").split("#")[0]] += int(n)
    return views, files


def all_views(people, views):
    """{title: views of the article and of the pages that lead to it}"""
    return {t: views[t] + sum(views[a] for a in other)
            for t, (other, _, _) in people.items()}


def wikidata(ids, out, size=400):
    """Japanese labels and other names of the persons with these ids."""
    import urllib.request
    head = {"Accept": "application/sparql-results+json",
            "User-Agent": "names-list-builder/0.2 (python-urllib)"}
    names = defaultdict(list)
    for k in range(0, len(ids), size):
        q = ("SELECT ?i ?l WHERE { VALUES ?i { %s } "
             "?i (skos:altLabel|rdfs:label|wdt:P742) ?l "
             "FILTER(LANG(?l)='ja') }"
             % " ".join("wd:" + x for x in ids[k:k + size]))
        r = urllib.request.Request(
            "https://query.wikidata.org/sparql", headers=head,
            data=urlencode({"query": q}).encode())
        for wait in (10, 20, 40, None):
            try:
                with urllib.request.urlopen(r, timeout=60) as f:
                    found = json.load(f)
                break
            except OSError:
                if wait is None:
                    raise
                time.sleep(wait)
        for b in found["results"]["bindings"]:
            names[b["i"]["value"].rsplit("/", 1)[1]].append(b["l"]["value"])
        time.sleep(1)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({k: sorted(set(v)) for k, v in sorted(names.items())}, f,
                  ensure_ascii=False, indent=0)


def ordinary_names(folder):
    """Family names and first names: (in Japanese letters, in Latin letters),
    the kana also in katakana."""
    japanese, latin = set(), set()
    kata = {i: i + 0x60 for i in range(0x3041, 0x3097)}
    for path in glob.glob(os.path.join(folder, "*.csv")):
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.reader(f):
                if "last_name" in path:
                    forms, roman = [row[0], row[2]], row[3]
                else:
                    forms, roman = [row[0]] + row[2:], row[1]
                for x in forms:
                    x = plain(x.strip())
                    japanese.update((x, x.translate(kata)))
                latin.add(roman.strip().lower())
    return japanese - {""}, latin - {""}


def build(people, seen, more, ordinary, full, short):
    """{name: views}. `full` and `short` are the smallest numbers of views for
    names with more than one part and for all other names. `more` has
    the names of Wikidata."""
    japanese, latin = ordinary
    last = defaultdict(list)
    out = defaultdict(int)
    for title, (other, q, _) in people.items():
        n = seen[title]
        if n < min(full, short):
            continue
        base = re.sub(r"\s*\([^()]*\)$", "", title)
        parts = [x for x in re.split(r"[・=＝]", base) if x]
        if len(parts) > 1 and re.fullmatch(r"[ァ-ヶー]{3,}", parts[-1]):
            last[plain(parts[-1])].append(n)
        forms = {base}
        for x in other + more.get(q, []):
            forms.add(re.sub(r"\s*[(（][^()（）]*[)）]$", "", x))
        for name in forms:
            key = plain(name)
            if len(key) < 2 or key.isdigit() or key in japanese:
                continue
            kanji = sum("一" <= c <= "鿿" or c == "々" for c in key)
            if kanji == len(key) and len(key) <= 3 and key != plain(base) \
                    and plain(base).startswith(key):
                continue                    # a rare family name alone
            if len(key) <= 4 and key != plain(base) and \
                    re.fullmatch(r"[ぁ-ゖァ-ヺー゛゜A-Za-z]+", key):
                continue                    # a short nickname
            if re.fullmatch(r"[A-Za-z]+", key):
                if " " in name.strip():     # Crystal Kay
                    if n >= full:
                        for x in (key, key.lower(), key.upper()):
                            out[x] = max(out[x], n)
                elif len(key) >= 3 and n >= short:
                    out[key] = max(out[key], n)
                    if len(key) >= 4 and key.lower() not in latin:
                        for x in (key.lower(), key.upper()):
                            out[x] = max(out[x], n)
                continue
            whole = (kanji >= 2 and len(key) >= 3) or len(key) >= 6 or \
                " " in name.strip()
            if n >= (full if whole else short):
                out[key] = max(out[key], n)
    for name, ns in last.items():
        n = max(ns)
        if n >= short and 2 * n >= sum(ns) and name not in japanese:
            out[name] = max(out[name], n)
    for name in MORE:
        out[plain(name)] = max(out[plain(name)], short)
    return dict(out)


def bare(title):
    """A title without the words in brackets at its end."""
    return re.sub(r"\s*[(（][^()（）]*[)）]$", "", title).strip()


def all_names(people, public, sources):
    """({name: [persons with this family name, with this first name]}, full
    names with 2 to 30 characters), all in the ordinary form of
    yanma.finder."""
    from names_dictionary import lexicon
    from yanma.finder import normal
    kinds = defaultdict(set)
    for w, _, _, _, c, _ in lexicon(sources):
        if c in "SM":
            kinds[w].add(c)
    parts, full = defaultdict(lambda: [0, 0]), set(public)
    for title, (other, _, key) in people.items():
        full.update(map(bare, [title] + other))
        x = normal(bare(title))[0]
        if re.search("[・=]", x):           # first name・last name
            p = [y for y in re.split("[・=]", x) if y]
            if len(p) > 1:
                parts[p[-1]][0] += 1
                parts[p[0]][1] += 1
            continue
        key = key.replace("\u3000", " ").split(" ")
        if len(key) != 2 or not all(key) or re.search("[a-z␣]", x):
            continue
        # The sort key shows that the name has two parts, and how long the
        # reading of each part is.
        cuts = range(1, len(x))
        best = [i for i in cuts if "S" in kinds.get(x[:i], ()) and
                "M" in kinds.get(x[i:], ())]
        share = len(key[0]) / len("".join(key))
        i = min(best, key=lambda i: abs(i / len(x) - share), default=0) or \
            max([i for i in cuts if "S" in kinds.get(x[:i], ())] or
                [i for i in cuts if "M" in kinds.get(x[i:], ())], default=0)
        if i:
            parts[x[:i]][0] += 1
            parts[x[i:]][1] += 1
    full = normal("\n".join(sorted(full)))[0].split("\n")
    return ({w: n for w, n in parts.items() if "␣" not in w},
            {w for w in full if 1 < len(w) <= 30})


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cmd", choices=("wikidata", "build", "names"))
    ap.add_argument("folder")
    ap.add_argument("names", nargs="?")
    ap.add_argument("--full", type=int, default=8,
                    help="views in all hours together, for full names")
    ap.add_argument("--short", type=int, default=80,
                    help="views in all hours together, for single names")
    ap.add_argument("--public")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.cmd != "wikidata" and not (a.names and a.out):
        ap.error("this command needs a second folder and --out")
    people = persons(a.folder)
    if a.cmd == "names":
        with gzip.open(a.public, "rt", encoding="utf-8") as f:
            public = f.read().split("\n")
        parts, full = all_names(people, public, a.names)
        with open(a.out, "wb") as raw, \
                gzip.GzipFile("", "wb", 9, raw, mtime=0) as f:
            for w in sorted(parts):
                f.write(("%s\t%d\t%d\n" % (w, *parts[w])).encode("utf-8"))
            for w in sorted(full):
                f.write((w + "\t0\t0\n").encode("utf-8"))
        print("parts of names: %d, full names: %d" % (len(parts), len(full)))
        return 0
    views, hours = page_views(a.folder)
    seen = all_views(people, views)
    where = os.path.join(a.folder, "wikidata.json")
    if a.cmd == "wikidata":
        ids = [people[t][1] for t in sorted(seen, key=lambda t: (-seen[t], t))
               if seen[t] >= WIKIDATA_VIEWS and people[t][1]]
        wikidata(ids, where)
        return 0
    with open(where, encoding="utf-8") as f:
        more = json.load(f)
    names = build(people, seen, more, ordinary_names(a.names), a.full,
                  a.short)
    with open(a.out, "wb") as raw, \
            gzip.GzipFile("", "wb", 9, raw, mtime=0) as f:
        for x in sorted(names, key=lambda x: (-names[x], x)):
            f.write((x + "\n").encode("utf-8"))
    print("articles about persons: %d, with at least %d views in %d hours: "
          "%d, names in the list: %d" % (
              len(people), a.full, len(hours),
              sum(n >= a.full for n in seen.values()), len(names)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
