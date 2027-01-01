"""Finds postal addresses in Japanese text.

An address is found from its number, such as 1-2-3, 1丁目2番3号 or 123番地. The
text before the number has to be a town in a municipality, or a town of the
list places.txt.gz. The part from the town to the end of the address is
returned. The prefecture and the municipality do not belong to it. The name of
a building and the floor directly after the number belong to it. A postal code
is returned as well.

Not returned are a town without a number and a town with only a 丁目 (銀座4丁目),
because they are names of areas.
"""
from __future__ import annotations

import gzip
import re

DASHES = "‐‑‒–—―−ーｰ─━﹣⁃˗"
MAP = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)}
MAP[0x3000] = MAP[0x00A0] = 0x20
for _c in DASHES:
    MAP[ord(_c)] = 0x2D

# Variants of characters in names of places, one to one
PLAIN = str.maketrans({"ヶ": "ケ", "が": "ケ", "ガ": "ケ", "ｹ": "ケ", "ヵ": "カ",
                       "ノ": "の", "之": "の", "乃": "の", "ツ": "つ", "ッ": "つ",
                       "っ": "つ", "條": "条", "澤": "沢", "濱": "浜", "邊": "辺",
                       "邉": "辺", "渕": "淵", "塚": "塚", "櫻": "桜", "廣": "広",
                       "嶋": "島", "嶌": "島", "國": "国", "龍": "竜", "瀧": "滝",
                       "鶯": "鴬", "壽": "寿", "榮": "栄", "會": "会", "鐵": "鉄"})


def plain(name):
    """One way of writing for the variants of a name, character by
    character."""
    return name.translate(PLAIN)


PREFECTURES = ("北海道|青森県|岩手県|宮城県|秋田県|山形県|福島県|茨城県|栃木県|群馬県"
               "|埼玉県|千葉県|東京都|神奈川県|新潟県|富山県|石川県|福井県|山梨県|長野県"
               "|岐阜県|静岡県|愛知県|三重県|滋賀県|京都府|大阪府|兵庫県|奈良県|和歌山県"
               "|鳥取県|島根県|岡山県|広島県|山口県|徳島県|香川県|愛媛県|高知県|福岡県"
               "|佐賀県|長崎県|熊本県|大分県|宮崎県|鹿児島県|沖縄県")

_K = "一二三四五六七八九十百〇"
_M = "(?:[0-9]{1,5}|[" + _K + "]{1,5})"
# A chain of numbers with the words and signs of an address between them
CHAIN = re.compile(
    "(?<![0-9.,:/])(?<![0-9]-)" + _M +
    "(?: ?(?:丁目|番地の(?=" + _M + ")|番地|番|号(?!室)|の(?=" + _M + ")|-(?="
    + _M + ")) ?(?:" + _M + "(?![0-9]))?)*")
NUMBER = re.compile(_M)
DATE = re.compile("(?:19|20)[0-9]{2}-(?:0[1-9]|1[0-2])-"
                  "(?:0[1-9]|[12][0-9]|3[01])")
# What may stand between the municipality and the number
TOWN_CHARS = "一-鿿々〆ヶケヵカぁ-んァ-ヶーA-Za-zＡ-Ｚａ-ｚ0-9０-９"
REGION = re.compile("[" + TOWN_CHARS + " 　\\-－−]{1,40}$")
JO = "[東西南北]?(?:[0-9]{1,2}|[" + _K + "]{1,4})条[東西南北]?"
KYOTO = "(?:(?:上|下)(?:ル|る|ﾙ|がる|ガル)|(?:東|西)入(?:ル|る|ﾙ)?)"
# A town in a form that is not in the list: kanji, katakana, and few hiragana
PLAIN_TOWN = re.compile("(?:大字|字)?[一-鿿々〆ヶケヵカノの0-9ァ-ヶー]*(?:"
                        + KYOTO + "[一-鿿々〆ヶケヵカノの0-9ァ-ヶー]*)*")
# 北3条西 and the like, with the name of a town before it
JO_TOWN = re.compile("(?:[一-鿿]{1,4})?" + JO + "$")
JO_END = re.compile("条[東西南北]?$")
RUN = re.compile("[一-鿿々〆ヶケヵカノァ-ヶー]{2,8}$")
STREET_BEFORE = re.compile("(?:[一-鿿々ヶの]{2,12}" + KYOTO + ")+$|(?:大字|字)$")
# After these words, a number is something else
COUNTER = re.compile(
    " ?(?:年|月|日|時|分|秒|円|回|人|件|本|台|名|歳|才|位|組|班|番(?!地|号)|周|泊"
    "|週|点|個|箇|か所|ヶ所|カ所|ケ所|冊|枚|匹|頭|羽|杯|着|足|曲|話|章|巻|幕|軒|戸"
    "|世|代|級|段|度|倍|割|勝|敗|対|差|票|歩|万|千|百|億|兆|キロ|メートル|センチ|グラム"
    "|リットル|号車|号線|番線|番目|%|％|℃|[kKcCmM]?[mMgG](?![A-Za-z])|~|〜|\\+)")
FLOOR = ("(?:[ 　]?(?:B|Ｂ|地下)?[0-9０-９]{1,2}[ 　]?(?:F|Ｆ|階)(?![A-Za-z])"
         "|[ 　]?(?:B|Ｂ)[0-9０-９](?![0-9０-９A-Za-z]))")
ROOM = "(?:[ 　]?[A-ZＡ-Ｚ]?[0-9０-９]{1,4}[ 　]?(?:号室|室|号))"
_NAME = ("[ 　]?(?![にではがをのとからまでへもや])[^\\s、。，．,.!！?？:：;；「」『』【】（）()<>＜＞"
         "《》〔〕\\[\\]｛｝{}★☆●○◎◆◇■□▲△▼▽♪→←↑↓※…‥\"'~〜|｜/／=＝+＋*＊#＃@＠\x00]{1,24}?")
BUILDING = re.compile(
    "(?:" + _NAME + "(?=[ 　]?[A-ZＡ-Ｚ]?[0-9０-９]{3,4}[ 　]?号室)|" + _NAME +
    "(?:ビルディング|ビルヂング|ビル|ﾋﾞﾙ|(?:BLDG|BLD|Bldg|bldg|ＢＬＤＧ|ＢＬＤ)[.．]?|マンション"
    "|ハイツ|コーポラス|コーポ|アパート|会館|プラザ|タワー|センター|ハウス|メゾン|パレス"
    "|レジデンス|テラス|ヒルズ|スクエア|スクウェア|スクエアー|ガーデン|ハイム|荘|館|棟|号館))"
    "?(?:[ 　]?[東西南北新本別ABCＡＢＣ0-9０-９]{1,2}(?:棟|号館|号棟))?(?:" + FLOOR + "|"
    + ROOM + ")*")
POSTAL = re.compile(
    "〒[ :]?([0-9]{3}-?[0-9]{4})(?![0-9])"
    "|郵便番号[^0-9\n\x00]{0,4}([0-9]{3}-?[0-9]{4})(?![0-9])"
    "|(?<![0-9-])([0-9]{3}-[0-9]{4})(?![0-9-])(?= ?(?:" + PREFECTURES + "))")
KYOTO_STREET = re.compile(
    "京都市[一-鿿]{1,3}区[ 　]?([一-鿿々ヶァ-ヶーの]{2,24}?" + KYOTO
    + "(?:[ 　]?[一-鿿々ヶァ-ヶー]{1,8}町)?)")
# A municipality that is not in the list, after its prefecture
PREFECTURE_AND_CITY = re.compile(
    "(?:" + PREFECTURES + ")[ 　]?(?:[一-鿿ヶケのノぁ-ん]{1,5}郡)?"
    "[一-鿿ヶケのノぁ-んァ-ヶー]{1,6}?[市区町村]")
DISTRICT_BEFORE = re.compile("(?:郡|" + PREFECTURES + ")[ 　]?$")
KANJI_OR_KATAKANA = re.compile("[一-鿿ァ-ヶ]")
KANJI_OR_DIGIT_END = re.compile("[一-鿿0-9０-９]$")
KATAKANA_END = re.compile("[ァ-ヶー][ァ-ヶ]$")
HIRAGANA_PAIR = re.compile("[ぁ-ん]{2}")
# 番 in the meaning of "most" and the first number of another word. The number
# of a house with these characters ends with 号 (九番九号).
MOST = re.compile("[" + _K + "]+ ?番 ?の?[" + _K + "の -]*")
SPACES = re.compile("[ 　]")
# The cheap test, on the original text. A line without a match contains no
# address. The pattern starts with one set of characters, which lets the engine
# skip all other characters quickly. tests/test_names.py compares the pattern
# with find() on random lines.
_D = "0-9０-９"
_N = "[" + _D + _K + "]"
_S = "[ 　\xa0]"                 # the characters that MAP turns into a space
_H = "[\\-－" + DASHES + "]"      # and into a hyphen
CAND_RE = re.compile(
    "[〒郵丁番京市区町村" + _D + _K + "](?:(?<=〒)|(?<=郵)便番号|(?<=丁)目"
    "|(?<=番)(?:地|" + _S + "{0,2}の?" + _S + "?" + _N + ")"
    "|(?<=京)都市[一-鿿]{1,3}区"
    # a municipality and the first digit after it
    "|(?<=[市区町村])[" + TOWN_CHARS.replace(_D, "") + " 　\\-－−]{0,40}+["
    + _D + "]"
    # 9-9-9 and 9の9の9
    "|(?<=" + _N + ")" + _S + "?(?:" + _H + _N + "{1,5}" + _S + "?" + _H
    + "|の" + _N + "{1,5}" + _S + "?の)" + _N +
    # a postal code without a word before it
    "|(?<=[" + _D + "])[" + _D + "]{2}" + _H + "[" + _D + "]{4}" + _S + "?(?:"
    + PREFECTURES + "))")


class Places:
    """The municipalities and towns of the list."""

    def __init__(self, path):
        self.cities, self.towns = set(), set()
        op = gzip.open if path.endswith(".gz") else open
        with op(path, "rt", encoding="utf-8") as f:
            for line in f:
                kind, name = line.rstrip("\n").split("\t")
                (self.cities if kind == "C" else self.towns).add(name)
        self.long = max(map(len, self.cities))

    def cities_in(self, region):
        """The municipalities in the text before a number, from left to
        right, as (start, end). A city is returned together with its ward."""
        r = plain(region)
        out, i = [], 0
        while i < len(r) - 1:
            for n in range(min(self.long, len(r) - i), 1, -1):
                if r[i + n - 1] in "市区町村" and r[i:i + n] in self.cities:
                    out.append((i, i + n))
                    break
            i += 1
        return out

    def town_start(self, region):
        """The start of the longest town at the end of the region."""
        r = plain(region)
        for n in range(min(16, len(r)), 0, -1):
            if r[len(r) - n:] in self.towns:
                return len(r) - n
        m = JO_TOWN.search(r)
        return m.start() if m else None

    def is_town(self, name):
        return plain(name) in self.towns

    def begins_with_town(self, name):
        """True for a town with the name of a smaller area after it, as in
        寄住町洲田."""
        r = plain(name)
        return any(r[:n] in self.towns for n in range(len(r) - 1, 1, -1))


def _skeleton(chain):
    return NUMBER.sub("n", chain).replace(" ", "")


STRONG = re.compile(
    "n丁目(?:n番地?(?:の?n)?(?:-n)*号?(?:の?n)?|n(?:-n|のn)*(?:番地?|号)?(?:n号?)?)"
    "|n番地?の?n(?:-n|のn)*号?|n番地|n(?:-n){2,3}(?:号|番地)?(?:n)?"
    "|n(?:のn){2,3}号?|n号n番地|n-n番地")
LOOSE = re.compile("n-n号?|nのn|n番n")


def find(line, places):
    """Spans (start, end, kind) of the addresses in one line."""
    d = line.translate(MAP)
    out = []
    for m in POSTAL.finditer(d):
        k = m.lastindex
        out.append((m.start(k), m.end(k), "postal_code"))
    for m in KYOTO_STREET.finditer(line):
        out.append((m.start(1), m.end(1), "street"))
    pos = 0
    while True:
        m = CHAIN.search(d, pos)
        if m is None:
            break
        pos = max(m.end(), m.start() + 1)
        found = _one(line, d, m, places)
        if found is None:
            continue
        s, e, kind = found
        e = max(e, _building(line, e))
        out.append((s, e, kind))
        pos = e
    if len(out) < 2:
        return out
    out.sort()
    merged = [out[0]]
    for s, e, k in out[1:]:
        if s < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(e, merged[-1][1]), merged[-1][2])
        else:
            merged.append((s, e, k))
    return merged


def _building(line, e):
    m = BUILDING.match(line, e)
    return m.end() if m else e


def _town(town, places):
    """(known, possible) for the text between a municipality and a number."""
    if not town:
        return False, True
    if town[0] == "の":
        return False, False
    parts = SPACES.split(town)
    if len(parts) > 1:                  # 大字近永 新町
        if len(parts) > 3 or not all(PLAIN_TOWN.fullmatch(x) for x in parts):
            return False, False
        town = "".join(parts)
    if places.is_town(town) or JO_TOWN.fullmatch(town):
        return True, True
    fits = len(town) <= 25 and PLAIN_TOWN.fullmatch(town) is not None and \
        not town[-1].isdigit()
    known = fits and ("字" in town or places.begins_with_town(town))
    return known, fits


def _counter(d, e, sk, strong, loose):
    """True when the number belongs to a time, an amount and the like."""
    if sk.endswith(("号", "地")):
        return False
    if loose and d[e:e + 1] == " ":
        return False
    m = COUNTER.match(d, e)
    if m is None:
        return False
    # 本 in 本郷ビル or 日 in 日本生命 is not a counter
    return not (loose and KANJI_OR_KATAKANA.match(d, m.end())
                and d[m.end() - 1] not in "時分秒円")


def _result(chain):
    """True for numbers that stand after a name in the news of sports, but
    not in an address: a formation (4-4-2) and results with a zero (0-0-3-1).
    """
    n = chain.split("-")
    if not all(x.isascii() and x.isdigit() for x in n):
        return False
    return any(x[0] == "0" for x in n) or \
        len(n) in (3, 4) and n[0] in ("3", "4", "5") and \
        sum(map(int, n)) == 10


def _one(line, d, m, places):
    """The address whose numbers are the match m, or None."""
    s, e = m.span()
    while d[e - 1] == " ":
        e -= 1
    sk = _skeleton(d[s:e])
    strong = STRONG.fullmatch(sk) is not None
    digits = d[s] in "0123456789"
    if not strong and LOOSE.fullmatch(sk) is None and \
            sk not in ("n", "n番", "n丁目"):
        return None
    if sk in ("n", "n番") and not digits:
        return None
    if MOST.fullmatch(d, s, e):             # 一番の一押し, 一番一生懸命
        return None
    if e < len(d) and d[e] == "-" and d[e + 1:e + 2].isdigit():
        return None
    if DATE.fullmatch(d, s, e):             # 丸の内2001-01-01
        return None
    r = REGION.search(line, max(0, s - 40), s)
    if r is None:
        return None
    region = r.group().rstrip(" 　")
    if not region or s - r.start() - len(region) > 1:
        return None
    a = r.start()
    letter = d[e:e + 1].isascii() and d[e:e + 1].isalpha() and \
        d[e:e + 1] not in "FB"
    ends = [(i, j, region[i:j]) for i, j in places.cities_in(region)]
    if not ends:
        for p in PREFECTURE_AND_CITY.finditer(region):
            ends.append((p.start(), p.end(), p.group()))
    for i, j, city in ends:
        rest = region[j:]
        k = len(rest) - len(rest.lstrip(" 　"))
        town = rest[k:]
        known, fits = _town(town, places)
        if not fits:
            continue
        whole = city[-1] in "市区" or "郡" in city[:-3] or \
            DISTRICT_BEFORE.search(region[:i]) is not None
        if not town and not whole:      # 栄町3-3-21: here 栄町 is a town
            break
        start = a + j + k
        if strong:
            if _counter(d, e, sk, strong, True):
                return None
            return start, e, "number"
        if sk == "n丁目":
            if JO_END.search(town):
                return start, e, "number"
            return None
        if letter:
            return None
        if sk in ("n", "n番"):
            end = d[e:e + 1]
            if known and (end == "" or end in " )」、。,(/[<\x00"):
                return start, e, "short"
            return None
        if _counter(d, e, sk, strong, known):
            return None
        if digits and (known or len(town) >= 2
                       or not town and city[-1] in "町村" and whole):
            return start, e, "short"
        return None
    if not strong or letter:
        return None
    chome = "丁目" in sk
    if not chome and (_counter(d, e, sk, strong, False) or _result(d[s:e])):
        return None
    t = places.town_start(region)
    if t is not None and len(region) - t == 1 and not chome and (
            region[t] in "中大東西南北上下前後町表平台作流関界原島林森"
            or KANJI_OR_DIGIT_END.search(region[:t])        # 500円3-5-7
            or KATAKANA_END.search(region)):
        t = None
    if t and not chome and not sk.startswith("n番地") and \
            HIRAGANA_PAIR.match(region, t - 1):         # ください9-9-9
        t = None
    if t is None:
        if (chome and digits) or sk.startswith("n番地"):
            q = RUN.search(region)
            if q is not None:
                t = q.start()
            elif chome:
                return s, e, "town"
    if t is None:
        return None
    q = STREET_BEFORE.search(region[:t])
    return a + (q.start() if q else t), e, "town"
