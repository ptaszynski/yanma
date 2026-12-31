"""The second step: names of persons, names of accounts after @ and postal
addresses.

    [[PERSON]]          a name of a private person: family name, first name or
                        nickname. Forms of address such as さん stay.
    [[PUBLIC_PERSON]]   a name of a public person: a name from the list
                        public_persons.txt.gz, or a name with a title of
                        office directly after it, such as 首相
    [[USER]]            the name of an account after @ (the @ stays)
    [[ADDRESS]]         the part of a postal address after the municipality,
                        and a postal code (addresses.py)

The names of persons are found by finder.py: MeCab cuts the text into words
with a dictionary of our own, and the weights that come with the dictionary
decide which words are names. The rules in this file then choose the type of
every name. All other text stays unchanged.
"""
from __future__ import annotations

import bisect
import functools
import gzip
import os
import re
import unicodedata

import numpy as np

from . import addresses, finder

HERE = os.path.dirname(os.path.abspath(__file__))
PERSONS = os.path.join(HERE, "data", "public_persons.txt.gz")
PLACES = os.path.join(HERE, "data", "places.txt.gz")

MASK = {"PERSON": "[[PERSON]]", "PUBLIC_PERSON": "[[PUBLIC_PERSON]]",
        "USER": "[[USER]]", "ADDRESS": "[[ADDRESS]]"}
PLACEHOLDER = re.compile(r"\[\[[A-Z_]+\]\]")
# Words with the probability FIRST form a passage of their own, and LOW is the
# smallest probability of a passage that is compared with the lines nearby
FIRST = 0.4
LOW = 0.03

# --------------------------------------------------------------------------
# Public persons
# --------------------------------------------------------------------------

FILLER = re.compile(r"[\s・･=＝.．'’,，_\-‐－♂♀☆★♪!！?？~〜～\"“”]")


@functools.lru_cache(maxsize=1 << 17)
def plain(name):
    """The form in which names of persons are compared: full-width letters
    become ordinary letters, and spaces and signs between the parts are left
    out."""
    if not name.isascii():
        out = []
        for c in name:
            n = unicodedata.normalize("NFKC", c)
            out.append(n if len(n) == 1 else c)
        name = "".join(out)
    return FILLER.sub("", name)


# A title of office. A name directly before it counts as public.
_POST = ("財務|外務|法務|防衛|総務|厚労|厚生|厚生労働|文科|文部科学|文部|環境|農水|農林水産|経産"
         "|経済産業|通産|国交|国土交通|運輸|建設|自治|郵政|郵政改革|行革|行政刷新|国家戦略|金融"
         "|少子化|消費者|沖縄北方|経財|経済財政|拉致|五輪")
OFFICE = re.compile(
    r"[ 　]?(?:[(（][^()（）\n]{1,8}[)）])?[ 　]?(?:元|前|現|新|副|両)?"
    "(?:首相|総理|大統領|国家主席|総書記|書記長|書記局長|国王|女王|法王|教皇|天皇|皇后|皇太子"
    "|親王|内親王|殿下|陛下|(?:" + _POST + ")(?:担当)?(?:大臣|相)|大臣"
    "|(?:外|法|蔵|農)相(?!談)|(?:官房|国務|国防)?長官|(?:事務)?次官|幹事長|党首|代議士"
    "|(?:衆院|参院|衆議院|参議院|国会)?議員|[市県都府道区町村]議(?:会議員)?(?!会)"
    "|(?:都|府|県)?知事|市長|町長|村長|(?:日銀)?総裁|横綱|大関|関脇|小結"
    "|内閣|政権|元帥|将軍|(?<![ァ-ヶー])アナ(?:ウンサー)?(?![ァ-ヶー]))")

# --------------------------------------------------------------------------
# Names of accounts
# --------------------------------------------------------------------------

_W = "A-Za-z0-9_Ａ-Ｚａ-ｚ０-９＿"
ACCOUNT = re.compile(
    "(?<![" + _W + ".．%+\\-＠@﹫])[@＠﹫](?=[" + _W + "]*[A-Za-zＡ-Ｚａ-ｚ])(["
    + _W + "]{3,24})(?![" + _W + "@＠﹫]|[.．][A-Za-z0-9])")
# Words that mostly name a service, a place or an event after @
NOT_AN_ACCOUNT = frozenset("""
cosme nifty home homes peps wiki pia tv lab labs work works office cafe caffe
bar club live hall house hotel shop shops store studio stadium arena dome
station airport park beach garden gallery museum theater theatre school
university univ campus room lounge kitchen restaurant market mall plaza tower
city town world japan nippon nihon asia usa america europe london paris
newyork hawaii guam korea seoul china taiwan hongkong bali
tokyo osaka kyoto kobe nagoya yokohama sapporo sendai hiroshima fukuoka hakata
okinawa naha hokkaido kyushu shikoku saitama chiba kanagawa niigata shizuoka
hamamatsu kanazawa okayama matsuyama takamatsu kumamoto kagoshima nagasaki
miyazaki oita kitakyushu kokura himeji nara wakayama gifu mie shiga toyama
nagano gunma tochigi ibaraki utsunomiya mito maebashi takasaki akita iwate
aomori morioka yamagata fukushima koriyama
shibuya shinjuku ikebukuro harajuku roppongi ebisu ginza akihabara akiba
odaiba shimokitazawa shimokita kichijoji omotesando daikanyama nakameguro
jiyugaoka machida tachikawa shinagawa shimbashi yurakucho marunouchi tsukiji
asakusa ueno kinshicho makuhari umeda namba nanba shinsaibashi tennoji
amemura sannomiya sakae tenjin susukino
zepp zepptokyo zepposaka zeppnagoya zeppfukuoka zeppsapporo blitz akasakablitz
ageha womb loft quattro clubquattro liquidroom unit coast studiocoast bigcat
antiknock shelter cyclone budokan bigsight bluenote cottonclub disney
disneyland disneysea usj
game games mail info web net net_shop docomo softbank ezweb willcom gmail
yahoo hotmail google amazon rakuten mixi ameba ameblo twitter youtube facebook
skype itunes ipod iphone ipad windows mac
the and for you with from new now today night morning summer winter spring
apple ask azure bay bgm birthday blog blogranking blue bleach cars
clannad cyber deco deep django don drop eight even fab fan four free gay
gemini giveup grand harlem heaven hilton hoiku job jobs joule kihachi
kinokuniya lee man maverick midtown mobile myspace naruto neo nhk noah ntt off
online organ organic party pent plus praha press prego pure ribbon rise room
rush salon seo sharp simple soho sound star team theroom tower treasure
tsutaya tully type venus vuenos ware wired woman women yes yoga zara
""".split())
VENUE = re.compile("(?:club|cafe|caffe|bar|studio|hotel|zepp|live|hall|shop)")


def accounts(text):
    """Spans of the names after @ in a text."""
    if "@" not in text and "＠" not in text and "﹫" not in text:
        return []
    out = []
    for m in ACCOUNT.finditer(text):
        w = m.group(1)
        w = (w if w.isascii() else w.translate(addresses.MAP)).lower()
        if w not in NOT_AN_ACCOUNT and VENUE.match(w) is None:
            out.append((m.start(1), m.end(1)))
    return out


# --------------------------------------------------------------------------
# All together
# --------------------------------------------------------------------------

# Forms of address and the like at the end of a passage
HON = ("さん", "ちゃん", "くん", "君", "さま", "様", "氏", "先生", "先輩", "選手",
       "監督", "たん", "殿", "嬢", "サン", "チャン", "クン")
NAME_CHAR = re.compile(r"[^\W\d_]")
PREFECTURE = re.compile(addresses.PREFECTURES)
KATAKANA = re.compile("[ァ-ヺーｦ-ﾟ]")


def honorific(text, e):
    """The end of a form of address that follows directly, or e."""
    for h in HON:
        if text.startswith(h, e):
            return e + len(h)
    return e


def whole_word(text, s, e, low, high):
    """A passage that begins or ends inside of a word in katakana is extended
    to the whole word, so that no part of a name stays in the text. The result
    stays between low and high."""
    is_kana = KATAKANA.match
    if is_kana(text, s):
        while s > low and is_kana(text, s - 1):
            s -= 1
    if is_kana(text, e - 1) or text[e:e + 1] == "ー":
        while e < high and is_kana(text, e):
            e += 1
    return s, e


# A form of address at the end of a passage, also with a long vowel (さーん, さ～ん).
# Words that can also be the end of a name count only after other letters:
# タン in ナタン, 姫 in 真姫 and san in susan belong to the name. Titles of
# office have rules of their own (OFFICE).
_LONG = "[ーぁァぅゥっ～〜~]*"
FORM = re.compile(
    "(?<=.)(?:さ" + _LONG + "ん+|ち[ゃゎ]" + _LONG + "ん+|く" + _LONG + "ん+"
    "|さ" + _LONG + "ま|しゃ" + _LONG + "ん|た" + _LONG + "ん|ちん|はん|君|様|殿|嬢|氏"
    "|(?<=[^ 　・=＝])(?:サ" + _LONG + "ン+|チャ" + _LONG + "ン+|ク" + _LONG + "ン+)"
    "|ｻﾝ|ﾁｬﾝ|ｸﾝ|ﾀﾝ|ﾁﾝ|ｻﾏ|ニム"
    "|先生|せんせい?|センセイ?|先輩|せんぱい|選手|監督|投手|捕手|騎手|[社部課係店院園校隊船会]長"
    "|教授|師匠|老師|親方|容疑者|被告|閣下|卿"
    "|[姐姉兄](?:さん|貴)?|ね[えぇ]さん|にいさん"
    "|(?<=[^ァ-ヺー])(?:タン|チン|サマ|プロ)|(?<=[ぁ-ゖァ-ヺー])姫"
    "|(?:(?<=[^A-Za-zＡ-Ｚａ-ｚ])|[ 　-])(?:[Ss][Aa][Nn]|[Cc][Hh][Aa][Nn]"
    "|[Kk][Uu][Nn]|[Ss][Aa][Mm][Aa]))$")
# The first part of a form of address at the end of a passage. The rest can
# stand after the passage, because MeCab reads まみさ as a word.
HALF = re.compile("(?:さ|ちゃ|く|しゃ|サ|チャ|ク|ｻ|ﾁｬ|ｸ)(?=[んンﾝ])|[さサ](?=[まマ])"
                  "|せんせ(?=い)")


def trim(text, s, e):
    """A passage without a form of address and without spaces at its ends."""
    for p in range(max(s + 1, e - 3), e):
        m = HALF.match(text, p)
        if m is not None and m.end() == e:
            e = p
            break
    for _ in range(2):                      # 田中社長さん
        m = FORM.search(text[s:e])
        if m is None:
            break
        e = s + m.start()
    while e > s + 1 and text[e - 1].isspace():
        e -= 1
    while s < e - 1 and text[s].isspace():
        s += 1
    return s, e


# --------------------------------------------------------------------------
# The same name in the lines nearby
# --------------------------------------------------------------------------

NEARBY = ("one", "own", "form", "other", "best", "mean", "count", "sure",
          "forms", "names", "short", "own and other")


def _best(value, a, b):
    """The largest value in every range from a to b (without b), or -inf."""
    n = np.maximum(b - a, 0)
    out = np.full(len(a), -np.inf)
    level, size = value, 1
    while size <= n.max(initial=0):
        at = np.flatnonzero((n >= size) & (n < 2 * size))
        out[at] = np.maximum(level[a[at]], level[b[at] - size])
        level = np.maximum(level[:-size], level[size:]) \
            if len(level) > size else level[:0]
        size *= 2
    return out


def nearby(name, line, share, form, lines):
    """What is known about every passage that may be a name, one row for each
    with the values of NEARBY: its own probability `share` (as a logit), and
    the probabilities of the same name in up to `lines` lines before and after
    it. `line` has the numbers of the lines. `form` is true where a form of
    address follows."""
    n = len(name)
    ids = {}
    word = np.array([ids.setdefault(x, len(ids)) for x in name], np.int64)
    line, form = np.asarray(line, np.int64), np.asarray(form, float)
    own = np.clip(share, 1e-4, 1 - 1e-4)
    own = np.log(own / (1 - own))
    space = int(line.max(initial=0)) + 2 * lines + 2
    key = word * space + line
    order = np.argsort(key, kind="stable")
    k = key[order]
    a = np.searchsorted(k, k - lines, "left")
    b = np.searchsorted(k, k + lines, "right")
    i = np.arange(n)

    def total(x):                           # of the others in the range
        x = x[order]
        c = np.concatenate(([0.0], np.cumsum(x)))
        return c[b] - c[a] - x

    count = b - a - 1.0
    best = np.maximum(_best(own[order], a, i), _best(own[order], i + 1, b))
    other = count > 0
    out = np.zeros((n, len(NEARBY)))
    out[order, 3] = other
    out[order, 4] = np.where(other, best, 0)
    out[order, 5] = np.where(other, total(own) / np.maximum(count, 1), 0)
    out[order, 6] = np.log1p(count)
    out[order, 7] = np.log1p(total((np.asarray(share) >= .7).astype(float)))
    out[order, 8] = np.log1p(total(form))
    by = np.sort(line[np.asarray(share) >= .4])
    out[:, 9] = np.log1p(np.searchsorted(by, line + lines, "right")
                         - np.searchsorted(by, line - lines, "left"))
    out[:, 0], out[:, 1], out[:, 2] = 1, own, form
    out[:, 10] = [len(x) == 1 for x in name]
    out[:, 11] = own * out[:, 3]
    return out


def passages(find, text, lines, low=LOW):
    """All passages of a text that may be names: first position, position
    after the last character, probability, and what is known about each of
    them (see nearby). `find` is the method of a Finder."""
    start, stop, share, _ = find(text, FIRST, low)
    ends = np.array([m.start() for m in re.finditer("\n", text)], np.int64)
    line = np.searchsorted(ends, start)
    name, form = [], []
    for s, e in zip(start.tolist(), stop.tolist()):
        a, b = trim(text, s, e)
        name.append(plain(text[a:b]))
        form.append(b < e or honorific(text, b) > b)
    return start, stop, share, nearby(name, line, share, form, lines)


class NameStep:
    """The step for names with all its data. `folder` has the dictionary and
    the weights. With `near`, the probability of a passage also depends on the
    same name in up to `near` lines before and after it. The usual number of
    lines comes with the weights, and near=0 switches this off. A text with
    fewer lines than that is decided by the CRF alone, because the few names
    in it would count as a sign against every name. `cut` is the smallest
    probability of a name."""

    def __init__(self, folder, persons=PERSONS, places=PLACES, cut=None,
                 low=None, near=None, whole=True):
        self.finder = finder.Finder(folder)
        self.alone = settings(self.finder.head, cut, low, 0)[0]
        cut, self.low, self.near, self.weights = settings(
            self.finder.head, cut, low, near)
        with gzip.open(persons, "rt", encoding="utf-8") as f:
            self.public = frozenset(f.read().split("\n")) - {""}
        self.places = addresses.Places(places)
        self.cut, self.whole = cut, whole

    def _is_place(self, text, s, e):
        """True for the name of a municipality, a prefecture or a station,
        with 市, 県 or 駅 in the passage or directly after it. 東村 is a village,
        but 東村さん is a person."""
        if honorific(text, e) > e:
            return False
        for b in (e, e + 1):
            c = text[b - 1:b]
            if c == "駅" and b - s > 1:
                return True
            if c and c in "市区町村都府県" and (
                    addresses.plain(text[s:b]) in self.places.cities
                    or PREFECTURE.fullmatch(text, s, b)):
                return True
        return False

    def _title(self, text, s, e):
        """The end of a passage without a title of office. 麻生首相 becomes
        麻生, but a passage that is in the list, such as 昭和天皇, stays."""
        if e - s > 2 and plain(text[s:e]) not in self.public:
            for p in range(max(s + 1, e - 8), e):
                m = OFFICE.match(text, p)
                if m is not None and m.end() >= e:
                    return p
        return e

    def _kind(self, text, s, e, line):
        """PUBLIC_PERSON or PERSON, and the reason."""
        name = plain(text[s:e])
        # ヨン様 and しょこたん are names together with the form of address
        if name in self.public or \
                plain(text[s:honorific(text, e)]) in self.public:
            line[name] = 1
            return "PUBLIC_PERSON", "list"
        if OFFICE.match(text, e) is not None:
            line[name] = 1
            return "PUBLIC_PERSON", "office"
        # a part of a public name that stands in the same line
        for other in line:
            if name and (other.startswith(name) or other.endswith(name)):
                return "PUBLIC_PERSON", "part"
        return "PERSON", "found"

    def spans(self, text):
        """All passages to replace: (start, end, type, kind), sorted and
        without overlaps."""
        fixed = []
        pos, size = 0, len(text)
        while True:                         # lines that may hold an address
            m = addresses.CAND_RE.search(text, pos)
            if m is None:
                break
            a = text.rfind("\n", 0, m.start()) + 1
            b = text.find("\n", m.start())
            b = size if b < 0 else b
            for s, e, kind in addresses.find(text[a:b], self.places):
                fixed.append((a + s, a + e, "ADDRESS", kind))
            pos = b + 1
        fixed += [(s, e, "USER", "at") for s, e in accounts(text)]
        blocked = [(s, e) for s, e, _, _ in fixed]
        if "[[" in text:
            blocked += [m.span() for m in PLACEHOLDER.finditer(text)]
        blocked.sort()
        starts = [x[0] for x in blocked]
        if self.near and text.count("\n") + 1 >= self.near:
            start, stop, share, x = passages(self.finder.find, text,
                                             self.near, self.low)
            use = x @ self.weights >= np.log(self.cut / (1 - self.cut))
            start, stop, sure = start[use], stop[use], share[use] >= FIRST
        else:
            start, stop, _, sure = self.finder.find(
                text, self.alone if self.near else self.cut)
        found = []
        start, stop, sure = start.tolist(), stop.tolist(), sure.tolist()
        pos = 0
        for i, (s, e, ok) in enumerate(zip(start, stop, sure)):
            if self.whole:
                s, e = whole_word(text, s, e, pos, start[i + 1]
                                  if i + 1 < len(start) else size)
                pos = e
            a, b = trim(text, s, e)
            # デーモン閣下 is in the list as a whole
            if b < e and text[b:e].strip() not in HON and \
                    plain(text[a:e]) in self.public:
                b = e
            s, e = a, self._title(text, a, b)
            k = bisect.bisect_left(starts, e) - 1
            if k >= 0 and blocked[k][1] > s:
                continue
            if NAME_CHAR.search(text, s, e) is not None and \
                    not self._is_place(text, s, e):
                found.append((s, e, ok))
        found = self._join(text, found)
        # public persons are decided line by line
        end, line = -1, {}
        for s, e, ok in found:
            if s > end:
                end = text.find("\n", s)
                end = size if end < 0 else end
                line = {}
            what, kind = self._kind(text, s, e, line)
            fixed.append((s, e, what, kind if ok else "near"))
        fixed.sort()
        return fixed

    def _join(self, text, found):
        """Two passages without a space between them are one name, as in
        のりピー. They stay apart when a part of them is a name from the
        list and the whole is not, as in a row of names of actors. Two
        passages with one space or sign between them are one name only when
        it is in the list."""
        out = []
        for s, e, ok in found:
            if out:
                a, b, sure = out[-1]
                if b == s or b == s - 1 and text[b] != "\n" and \
                        FILLER.match(text, b):
                    if plain(text[a:e]) in self.public or b == s and not (
                            plain(text[a:b]) in self.public
                            or plain(text[s:e]) in self.public):
                        out[-1] = a, e, ok or sure
                        continue
            out.append((s, e, ok))
        return out


def settings(head, cut=None, low=None, near=None):
    """(smallest probability of a name, smallest probability of a passage that
    is looked at, lines nearby, weights for them) from the description of the
    weights and the options."""
    model = head.get("near")
    if near is None:
        near = model["lines"] if model else 0
    if not near:
        return head["cut"] if cut is None else cut, None, 0, None
    if not model:
        raise ValueError("these weights do not support the option near")
    if near != model["lines"]:              # the weights belong to one number
        raise ValueError("the number of lines nearby can only be %d, as in "
                         "the weights, or 0" % model["lines"])
    return (model["cut"] if cut is None else cut,
            model["low"] if low is None else low, near,
            np.array(model["weights"]))
