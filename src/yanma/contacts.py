"""The first step: web addresses, e-mail addresses, telephone numbers and
numbers of bank accounts.

The step uses only regular expressions and the standard library of Python.
All functions work on one line of text. docs/rules.md describes the rules.
"""
from __future__ import annotations

import re

MASK = {"URL": "[[URL]]", "EMAIL": "[[EMAIL]]", "TEL": "[[TEL]]",
        "BANK_ACCOUNT": "[[BANK_ACCOUNT]]"}
# What stands in place of an item that was replaced (U+0000: see find_spans)
REPLACED = ("\x00",) + tuple(MASK.values())

# --------------------------------------------------------------------------
# Maps of characters, used for matching only. Both maps are one to one, so a
# position in the mapped text is the same position in the original text.
# --------------------------------------------------------------------------

# Full-width ASCII forms, the small commercial at, and two wide spaces
FW_MAP = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)}
FW_MAP[0x3000] = 0x20
FW_MAP[0x00A0] = 0x20
FW_MAP[0xFE6B] = 0x40

# Characters that writers use as a hyphen between digits
DASHES = "‐‑‒–—―−ーｰ─━﹣⁃˗"
DASH_MAP = dict(FW_MAP)
for _c in DASHES:
    DASH_MAP[ord(_c)] = 0x2D

ALNUM = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
                  "0123456789")


def _w(word):
    """A pattern for an ASCII word in any case and any width."""
    out = []
    for ch in word:
        if ch.isalpha():
            a, b = ch.lower(), ch.upper()
            out.append("[" + a + b + chr(ord(a) + 0xFEE0)
                       + chr(ord(b) + 0xFEE0) + "]")
        elif ch == ".":
            out.append("[.．]")
        else:
            out.append(re.escape(ch))
    return "".join(out)


# --------------------------------------------------------------------------
# Web addresses
# --------------------------------------------------------------------------

# Endings that make a host name without http:// or www. (example.co.jp)
TLD_A = ("co\\.uk|ac\\.uk|org\\.uk|com\\.tw|com\\.cn|com\\.hk|com\\.au"
         "|com\\.sg|com\\.br|co\\.kr|co\\.nz|co\\.in|co\\.th|co\\.id"
         "|jp|com|net|org|info|biz|edu|gov|mobi|asia")
# Endings that count only with a path or a query after them (bit.ly/abc)
TLD_B = ("tv|cc|to|me|fm|us|uk|kr|cn|tw|hk|de|fr|it|eu|es|nl|be|ch|at|ru|pl"
         "|cz|se|no|dk|fi|br|mx|ca|au|nz|in|sg|th|vn|ph|my|id|ly|gl|gd|am|nu"
         "|la|ws|vc|st|tk|ms|im|is|mp|tl|io|sc|sh|ag|cx|ec|gs|vg|bz|name|pro"
         "|coop|aero|museum|travel|jobs|tel|cat|int|mil")
URLCH = r"A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%"
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9_\-]{0,61}[A-Za-z0-9])?"

SCHEME_RE = re.compile(
    r"(?:h{0,3}t{1,3}ps?|hxxps?|ftps?)\s?(?:[:;]\s?/{1,3}|//)\s?"
    r"|(?<![A-Za-z0-9])www\d?\.(?=[A-Za-z0-9][A-Za-z0-9\-]*\."
    r"[A-Za-z])", re.I)
BODY_RE = re.compile("[" + URLCH + "]+")
IDN_RE = re.compile(
    r"[^\s/:;,()\[\]「」『』【】。、…\x00]{1,40}?\.(?:" + TLD_A + "|" + TLD_B
    + r")(?![A-Za-z0-9])(?:/[" + URLCH + "]*)?", re.I)
BARE_RE = re.compile(
    r"(?<![A-Za-z0-9_\-])(?:" + _LABEL + r"\.){1,20}(?:"
    r"(?:" + TLD_A + r")(?![A-Za-z0-9_])(?::\d{2,5})?(?:[/?][" + URLCH
    + r"]*)?|(?:" + TLD_B + r")(?::\d{2,5})?[/?][" + URLCH + "]*)", re.I)
# The digits of a price directly before the name of a shop, as in
# ￥1,234Example.co.jp, do not belong to the name.
PRICE_BEFORE = re.compile(r"(?:[¥￥\\$] ?|[0-9],)$")
LEADING_DIGITS = re.compile(r"[0-9]+(?=[A-Za-z])")
# An address ends at .html when a letter or a digit follows directly.
HTML_END = re.compile(r"\.(?:html(?=[A-Za-z0-9])|htm(?=[0-9A-KM-Z]))", re.I)
# The name of a person and @ before a host name
NAME_BEFORE = re.compile(r"[A-Za-z0-9._%+\-] {0,2}@ {0,2}$")
# Product names that look like a host name
NOT_A_HOST = re.compile(r"(?:vb|asp|ado|c#|f#|j#)\.net$", re.I)

# Full-width marks that end an address
FW_STOP = frozenset("（）［］｛｝！，；：＇＂＊")
# Emoticons and other marks directly after an address: an opening bracket
# followed by marks only, a bracket pair with marks only, or (T_T)
KAO_OPEN = re.compile(r"[(\[][^A-Za-z0-9()\[\]]*$")
KAO_PAIR = re.compile(r"[(\[][^A-Za-z0-9()\[\]]*[)\]]+$")
KAO_LETTERS = re.compile(r"\(([A-Za-z])[_.\-]*\1\)$")


def _after_price(m, s):
    """The start of a name that begins at s, without the digits of a price
    before it."""
    digits = LEADING_DIGITS.match(m, s)
    if digits is not None and PRICE_BEFORE.search(m, max(0, s - 2), s):
        return digits.end()
    return s


def _url_end(orig, m, s, e):
    """The end of an address that starts at s in the mapped text m. The
    characters of m[s:e] are all allowed in an address."""
    html = HTML_END.search(m, s, e)
    if html is not None:
        e = html.end()
    for i in range(s, e):
        if orig[i] in FW_STOP or (orig[i] == "？" and
                                  (i + 1 >= e or m[i + 1] not in ALNUM)):
            e = i
            break
    while e > s:
        part = m[s:e]
        k = KAO_OPEN.search(part) or KAO_PAIR.search(part) \
            or KAO_LETTERS.search(part)
        if k is not None:
            e = s + k.start()
            continue
        ch = m[e - 1]
        if ch in ".,;:!?'\"*~&$@#":
            e -= 1
            continue
        if ch in ")]" and part.count("(" if ch == ")" else "[") < \
                part.count(ch):
            e -= 1
            continue
        break
    return e


def _has_alnum(m, s, e):
    for i in range(s, e):
        if m[i] in ALNUM:
            return True
    return False


# --------------------------------------------------------------------------
# E-mail addresses
# --------------------------------------------------------------------------

# The part before @ is read once from its first character to its last one
# (possessive quantifier), so that long runs of letters cost linear time.
_LC = r"A-Za-z0-9._%+\-"
_NAME = "(?=[._%+\\-]*[A-Za-z0-9])[" + _LC + "]++"
_LOCAL = "(?<![" + _LC + "])" + _NAME
_PLAIN = r"@(?:[A-Za-z0-9\-]++\.)+[A-Za-z]{2,}"
EMAIL_RE = re.compile(_LOCAL + _PLAIN)
EMAIL_NEXT_RE = re.compile(_NAME + _PLAIN)
EMAIL_SPACE_RE = re.compile(
    _LOCAL + r"\s{0,2}@\s{0,2}(?:" + _LABEL + r"\.)+(?:(?:" + TLD_A
    + r")|(?<=co\.|ne\.|or\.|ac\.|go\.)\s{1,2}jp)(?![A-Za-z0-9])", re.I)
# Commas in place of the full stops
EMAIL_COMMA_RE = re.compile(
    _LOCAL + r"@(?=[A-Za-z0-9.\-]*,)(?:[A-Za-z0-9\-]++[.,])+"
    r"(?:jp|com|net|org)(?![A-Za-z0-9])", re.I)
# The next item directly after an address, as in user@example.jpwww.example.jp
# or user@example.commobile:
WWW_AFTER = re.compile(r"\.(?:jp|com|net|org|info|biz)(?=www\d?\.)", re.I)
_LAST_LABEL = re.compile(r"[A-Za-z]+$")
_GLUED = re.compile("jp|com|net|org|info|biz", re.I)
_TLDS = frozenset(x.split("\\.")[-1] for x in (TLD_A + "|" + TLD_B).split("|")
                  ) | frozenset(
    "company community computer compare comsec comcast commbank network "
    "netflix netbank organic jprs jpmorgan infosys".split())
# A complete telephone number directly before an address
TEL_BEFORE = re.compile(r"(?:0[0-9]-[0-9]{4}|0[0-9]{2}-[0-9]{3,4}"
                        r"|0[0-9]{3}-[0-9]{2}|0[0-9]{4}-[0-9])-[0-9]{4}"
                        r"(?=[A-Za-z])")


def _email_end(m, s, e):
    """The end of an address without the letters of the next item."""
    at = m.find("@", s, e)
    www = WWW_AFTER.search(m, at, e)
    if www is not None:
        return www.end()
    last = _LAST_LABEL.search(m, at, e)
    if last is None or last.group(0).lower() in _TLDS:
        return e
    known = _GLUED.match(m, last.start(), e)
    return known.end() if known is not None else e


def _plain_emails(m):
    """The addresses in the plain form as pairs (start, end). Another address
    may begin directly after an address, as in
    first@example.comsecond@example.ne.jp."""
    a = EMAIL_RE.search(m)
    while a is not None:
        s, e = a.start(), _email_end(m, a.start(), a.end())
        yield s, e
        a = EMAIL_NEXT_RE.match(m, e) or EMAIL_RE.search(m, e)


def _email_start(m, s):
    """The start of an address without a price or a complete telephone
    number directly before it."""
    tel = TEL_BEFORE.match(m, s)
    return tel.end() if tel is not None else _after_price(m, s)


# Mail services that writers name without the rest of the domain
PROVIDER = ("docomo|ezweb|softbank|vodafone|willcom|yahoo|ybb|hotmail|gmail"
            "|googlemail|nifty|biglobe|infoseek|excite|livedoor")
# The rest of a domain with other signs in place of the full stops, as in
# user@docomo ne jp
_REST = ("(?:[ .,・。、]{1,2}(?:co|ne|or|ac|go|ad|gr|jp|com|net|org|info|biz)"
         "(?![A-Za-z0-9]))*+")
# A word before @nifty is mostly the name of a service or a shop. It is
# replaced only after a word for mail (EMAIL_NAME_RE).
EMAIL_PROVIDER_RE = re.compile(
    "(?<![" + _LC + "])(?=[" + _LC + "]{3})[" + _LC + "]++@(?:"
    + PROVIDER.replace("|nifty", "") + r")(?![A-Za-z0-9])" + _REST, re.I)

# Words and symbols in place of @
_ATWORD = "(?:at|a|@|atmark|あっとまーく|アットマーク|ｱｯﾄﾏｰｸ|あっと|アット|ｱｯﾄ)"
_ATBR = r"\s?[(\[{<〈《【「『≪]\s?" + _ATWORD + r"\s?[)\]}>〉》】」』≫]\s?"
_ATKANA = r"\s?(?:あっとまーく|アットマーク|ｱｯﾄﾏｰｸ|あっと|アット|ｱｯﾄ)\s?"
_DOT = (r"(?:\.|\s?[(\[{<【]\s?(?:dot|ドット|どっと|ﾄﾞｯﾄ|\.)\s?[)\]}>】]\s?"
        r"|ドット|どっと)")
_DOMAIN = ("(?:" + _LABEL + _DOT + ")+(?:" + TLD_A.replace("\\.", _DOT)
           + r")(?![A-Za-z0-9])")
EMAIL_WORD_RE = re.compile(
    "(?:" + _LOCAL + "(?:" + _ATBR + "|" + _ATKANA + ")"
    "|(?<![" + _LC + "])[A-Za-z0-9][" + _LC + "]*?(?:_at_|-at-))"
    "(?:" + _DOMAIN + "|(?:" + PROVIDER + r")(?![A-Za-z0-9]))", re.I)
EMAIL_SPACED_AT_RE = re.compile(
    _LOCAL + r"\s+at\s+" + _DOMAIN, re.I)
_SYMBOLS = "★☆●○◎◆◇■□▲△▼▽♪♥♡❤※*#〒◯✩✪✿❀♀♂〓→⇒§¶♦♠♣×&"
_MAIL_HOST = (
    r"(?:(?:[A-Za-z0-9\-]+\.)*(?:docomo\.ne\.jp|ezweb\.ne\.jp"
    r"|softbank\.(?:ne\.)?jp|vodafone\.ne\.jp|willcom\.com|pdx\.ne\.jp"
    r"|disney\.ne\.jp|emnet\.ne\.jp|yahoo\.(?:co\.jp|com|ne\.jp)"
    r"|ybb\.ne\.jp|hotmail\.(?:co\.jp|com)|live\.(?:jp|com)|msn\.com"
    r"|gmail\.com|googlemail\.com|goo\.(?:ne\.)?jp|excite\.co\.jp"
    r"|nifty\.(?:com|ne\.jp)|biglobe\.ne\.jp|ocn\.ne\.jp|infoseek\.jp"
    r"|livedoor\.com|auone\.jp|auone-net\.jp|aol\.(?:com|jp)|mac\.com"
    r"|me\.com|so-net\.ne\.jp|plala\.or\.jp|dion\.ne\.jp|odn\.ne\.jp"
    r"|zaq\.ne\.jp|eonet\.ne\.jp|asahi-net\.or\.jp|dti\.ne\.jp"
    r"|wakwak\.com|mail\.com))")
# The next item can stand directly after the domain, as in docomo.ne.jp2009年
_BY_SYMBOL = r"\s?[" + re.escape(_SYMBOLS) + r"]{1,3}\s?" + _MAIL_HOST \
    + "(?:(?<=jp)|(?![A-Za-z]))"
EMAIL_SYMBOL_RE = re.compile(_LOCAL + _BY_SYMBOL, re.I)
EMAIL_SYMBOL_NEXT_RE = re.compile(_NAME + _BY_SYMBOL, re.I)
EMAIL_SYMBOL_CUE_RE = re.compile(
    _LOCAL + r"\s?[" + re.escape(_SYMBOLS) + r"]{1,3}\s?(?!www\.)(?:" + _LABEL
    + r"\.)+(?:" + TLD_A + r")(?![A-Za-z0-9])", re.I)
# Two or three @, or one or two symbols next to the @, as in
# invented@@example.com and invented★@example.com. Brackets, colons and full
# stops are not symbols of this kind, so mail:@example.com stays. An arrow is
# not a mark either: buy→@shop.example.jp names a shop.
_MARK = ("[^\\w\\s@()\\[\\]{}<>「」『』【】〈〉《》≪≫〔〕“”/:;,、。.\x00"
         "←-⇿➔-➾⟰-⟿⤴⤵⬅-⬇]")
EMAIL_MARKS_RE = re.compile(
    _LOCAL + r"\s?(?:@{2,3}|" + _MARK + r"{1,2}\s?@{1,2}(?:\s?" + _MARK
    + r"{1,2})?|@{1,2}\s?" + _MARK
    + r"{1,2})\s?(?!www\d?\.)(?:" + _LABEL + r"\.)+(?:" + TLD_A
    + r")(?:(?<=jp)|(?![A-Za-z]))(?![/:][A-Za-z0-9])", re.I)
# A name without a complete domain, only directly after a word for mail
EMAIL_NAME_RE = re.compile(
    r"(?:メール|ﾒｰﾙ|メアド|アドレス|ｱﾄﾞﾚｽ|(?<!\[\[)(?<![A-Za-z])e?-?mail)"
    r"[^A-Za-z0-9@\n。！!？?]{0,6}(?<![" + _LC + "])((?=[" + _LC + "]{3})["
    + _LC + "]++@[A-Za-z][A-Za-z0-9\\-]++" + _REST
    + ")(?![.,]?[A-Za-z0-9@])", re.I)
MAIL_CUE = re.compile("メール|めーる|ﾒｰﾙ|メアド|アドレス|ｱﾄﾞﾚｽ|アド[はレ:：]|mail|@", re.I)

# --------------------------------------------------------------------------
# Telephone numbers
# --------------------------------------------------------------------------

_SEP = r"[ \-.()・･/_*]"
DIGIT_RUN_RE = re.compile(r"\+?\(?[0-9](?:" + _SEP + r"{0,3}[0-9])+")
GROUP_RE = re.compile("[0-9]+")
MOBILE = frozenset(("090", "080", "070", "050", "020"))
FREE = frozenset(("0120", "0570", "0990", "0180", "0170"))
TWO_DIGIT_AREA = frozenset(("03", "04", "06"))
# A word that announces a telephone number, up to ten characters before the
# number. Spans that were found before (the character U+0000, see find_spans)
# may stand in between, as in TEL 03-0000-0000, 000-0000. A postal code may
# not (〒). In the mapped text, the long vowel mark is a hyphen (ケ-タイ).
_CUES = "電話|でんわ|℡|☎|☏|✆|📞|ファックス|ファクス|携帯|ケ[-イ]タイ"
CUE_RE = re.compile(
    r"(?:(?<![a-z])(?<!\[\[)(?:tel|fax)|" + _CUES
    + r")[^0-9\n\x00〒]{0,10}(?:\x00++[^0-9\n\x00〒]{0,4})*$", re.I)
CUE_WORD = re.compile(r"(?<![a-z])(?<!\[\[)(?:tel|fax)|" + _CUES, re.I)
# Before a number with a plus sign, these words count as well
CONTACT_RE = re.compile(r"(?:連絡先|問い?合わ?せ先?|(?<![a-z])(?:info|contact|phone"
                        r"|call|mobile|cell))[^0-9\n\x00〒]{0,6}$", re.I)
# Words before a code that is not a telephone number. After the word for an
# order alone, only a number without hyphens is taken for a code.
CODE_BEFORE = re.compile(
    r"(?:isbn|issn|(?<![a-z])jan(?![a-z])|伝票|追跡"
    r"|(?:注文|受注)\s?(?:番号|ナンバ-|コ-ド|№"
    r"|no(?![a-z])|id(?![a-z])))[^0-9\n\x00]{0,10}$", re.I)
ORDER_BEFORE = re.compile(r"(?:注文|受注)[^0-9\n\x00]{0,10}$")
# What may follow directly after a complete telephone number. Texts from the
# web often lack the line break between a number and the next item, so the
# digits of a time or a date can stand directly after it: 03-0000-00009:00.
TIME_AFTER = re.compile(r"(?:[01]?[0-9]|2[0-9])(?=:[0-5][0-9]|時(?!間))")
DATE_AFTER = re.compile(r"(?:19|20)[0-9]{2}(?=年|[/.\-][0-9]{1,2}[/.\-])"
                        r"|(?:0?[1-9]|1[0-2])(?=月(?!曜)|/[0-9])"
                        r"|(?:0?[1-9]|[12][0-9]|3[01])(?=日)")
# The next part of a code, as in 02-1234-5678-ab
LETTER_AFTER = re.compile("-[A-Za-z]")
# A part of a postal address, up to 40 characters before a house number
HOUSE_BEFORE = re.compile("(?:[都道府県市区郡町村条]|丁目|番地)[^\n〒]{0,40}$")
# A time, an amount, a postal code or a date directly before a number
ITEM_BEFORE = re.compile(
    "(?:(?<![0-9])[0-9]{1,2}:[0-5][0-9]|[0-9\x00],[0-9]{3}"
    "|〒 ?[0-9]{3}-[0-9]{4}"
    r"|(?:19|20)[0-9]{2}([./\-])[0-9]{1,2}\1(?:0?[1-9]|[12][0-9]|3[01]))$")
# Two times without colons, as in 0900-1800
TWO_TIMES = re.compile(r"[01][0-9][0-5][0-9]-[0-2][0-9][0-5][0-9]$")
DATE_FIRST = re.compile(r"(?:19|20)[0-9]{2}-(?:0?[1-9]|1[0-2])-")


# The end of a number with spaces directly before a letter, as in
# 03 0000 0000www.example.com
BEFORE_LETTER = re.compile(" [0-9" + _SEP[1:] + "{1,30}+(?<=[0-9])[A-Za-z]")
# The names of photographs of mobile telephones contain the date and the time
# in ten or twelve digits, from 2004 to 2009.
DATE_TIME = re.compile("0[4-9](?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])"
                       "(?:[01][0-9]|2[0-3])[0-5][0-9](?:[0-5][0-9])?$")


def _just_before(rx, d, end):
    """Search a pattern that ends in $ in the text before the position end.
    The search starts at most 2,000 characters before it, so that long lines
    with many numbers cost linear time."""
    return rx.search(d, max(0, end - 2000), end)


def _sep_kind(sep):
    s = sep.replace(" ", "")
    return (s if s.strip("-") else "-") if s else " "


def _joint(d, start, end, a, b):
    """The kind of the separator d[a:b] between the number d[start:end] and
    the digits next to it, or None when these digits are separate. A hyphen
    or a full stop with a space, and two hyphens, separate other digits from
    a number that has no such separator itself, as in 03-0000-0000 - 0001
    and 03-0000-0000--0001."""
    sep = d[a:b]
    mark = sep.replace(" ", "")
    if not sep or " " in sep and mark in ("-", ".") and \
            d.find(" ", start, end) < 0 or \
            len(mark) > 1 and not mark.strip("-") and \
            d.find("--", start, end) < 0:
        return None
    return _sep_kind(sep)


def _mixed(kinds):
    """True for a number with one space and one hyphen, as in 012 345-6789
    and 012-345 6789."""
    return kinds in ([" ", "-"], ["-", " "])


def _same_style(kinds, opened):
    """True when the separators inside a number belong to one style: all
    equal, one pair of round brackets around a group, or one space and one
    hyphen."""
    if len(kinds) <= 1:
        k = kinds[0] if kinds else ""
        return k in ("", "-", " ", ".", "・", "･", "/", "_", "*", ")", ")-",
                     "(")
    if len(set(kinds)) == 1:
        return kinds[0] in ("-", " ", ".", "・", "･", "/", "_", "*")
    if _mixed(kinds):
        return True
    if kinds[0] in ("(", "-(") and kinds[1] in (")", ")-"):
        return all(k == "-" for k in kinds[2:])
    if opened and kinds[0] in (")", ")-"):
        return all(k == kinds[1] for k in kinds[1:]) and \
            kinds[1] in ("-", " ", ".")
    return False


def _national(groups):
    """The kind of a Japanese number in the national form, from the list of
    its groups of digits, or None."""
    g0 = groups[0]
    if g0[0] != "0" or len(g0) > 11:
        return None
    digits = "".join(groups)
    n = len(digits)
    sizes = [len(g) for g in groups]
    if n == 11:
        if digits[:3] in MOBILE and sizes in ([3, 4, 4], [11], [3, 8], [7, 4]):
            return "mobile"
        if digits[:4] == "0800" and sizes in ([4, 3, 4], [4, 7], [7, 4]):
            return "free"
        return None
    if n != 10 or digits[1] == "0":
        return None
    if len(sizes) < 3 and DATE_TIME.match(digits):
        return None             # 0912241530 or 091224_1530, a date and time
    if digits[:4] in FREE and (sizes[0] == 4 or sizes == [10]):
        return "free"
    if sizes == [2, 4, 4]:
        return "landline" if g0 in TWO_DIGIT_AREA else None
    if sizes in ([3, 3, 4], [4, 2, 4], [5, 1, 4], [3, 7], [4, 6], [6, 4],
                 [10]):
        return "landline"
    if sizes == [2, 8] and g0 in TWO_DIGIT_AREA:
        return "landline"
    return None


# Groups of digits of telephone numbers in the forms of other countries, as in
# 02-0000-0000, 010-0000-0000 and 0900-000-000, and of older Japanese numbers,
# such as 06-000-0000
_OTHER_SIZES = ([2, 4, 4], [3, 4, 4], [4, 3, 3], [4, 3, 4], [2, 3, 4],
                [3, 2, 4])


def _other_form(groups):
    """The kind of a number in another form with hyphens or brackets, or
    None. The number of a mobile telephone may start in a later group, as in
    12/05-090-0000-0000."""
    digits = "".join(groups)
    if digits[0] != "0" or digits[1] == "0" or digits[:4] in FREE or \
            [len(g) for g in groups] not in _OTHER_SIZES or \
            DATE_TIME.match(digits) or not MOBILE.isdisjoint(groups[1:]):
        return None
    return "other"


# The digits of a complete number with its country code, from the shortest to
# the longest form, for 28 codes. The length shows whether a passage is a
# number or an amount such as +1234567/89. Other codes are accepted when the
# number does not look like an amount or a date (see _amount).
COUNTRY = {"1": (11, 11), "7": (11, 11), "32": (10, 11), "33": (11, 11),
           "34": (11, 11), "39": (9, 13), "41": (11, 11), "44": (11, 12),
           "45": (10, 10), "47": (10, 10),
           "49": (9, 13), "60": (10, 12), "61": (11, 11), "62": (9, 14),
           "63": (10, 12), "64": (10, 12), "65": (10, 10), "66": (10, 11),
           "82": (9, 12), "84": (10, 12), "86": (10, 13), "90": (12, 12),
           "91": (12, 12), "357": (11, 11), "358": (10, 13),
           "852": (11, 11), "853": (10, 11), "886": (10, 12)}


def _country(digits):
    """True or False when the length of the number fits its country code or
    not, None for a code that is not in the table. A 0 after the code may be
    added, as in +44 (0)20 0000 0000."""
    for n in (3, 2, 1):
        size = COUNTRY.get(digits[:n])
        if size is not None:
            return size[0] <= len(digits) <= size[1] or \
                digits[n:n + 1] == "0" and len(digits) - 1 == size[1]
    return None


YEAR = re.compile("(?:19|20)[0-9]{2}$")
HYPHEN_AFTER_SPACE = re.compile(" -[0-9]")


def _amount(d, groups, kinds, end, fits):
    """True for digits after a plus sign that look like an amount, a result
    or a date. `fits` is the result of _country."""
    sizes = [len(g) for g in groups]
    # +49 30/000000 is a form of telephone numbers, +10/20/30/40/50 is not
    if "".join(kinds).count("/") > bool(fits) or \
            "." in kinds and set(sizes[1:]) == {3}:
        return True
    return not fits and (
        fits is False or max(sizes) <= 2 or
        YEAR.match(groups[0]) is not None or
        d[end:end + 1] == ":" or _COUNTER_AFTER.match(d, end) is not None)


def _international(groups, plus, cue=False):
    """The kind of a number with a country code, or None. After a word such
    as TEL (cue), ten digits in one piece are enough."""
    digits = "".join(groups)
    if digits.startswith("81"):
        rest = digits[2:]
        if groups[0] != "81" and len(groups) > 1:
            return None
        if rest.startswith("0"):
            rest = rest[1:]
        # without a plus sign, only 81-90-0000-0000 and 81-(0)90-0000-0000
        if not plus and len(groups) - (groups[1:2] == ["0"]) != 4:
            return None
        if len(rest) == 10 and rest[:2] in ("90", "80", "70", "50") or \
                len(rest) == 9 and rest[:1] != "0":
            return "international"
        return None
    if plus and 9 <= len(digits) <= 15 and digits[0] != "0" and \
            (len(groups) > 1 or len(digits) >= (10 if cue else 11)):
        return "international"
    return None


_LOCAL_SIZES = ([1, 4], [2, 4], [3, 4], [4, 4])
_COUNTER_AFTER = re.compile(r"\s?(?:年|月|日|時|分|秒|円|回|人|件|本|台|名|歳|才|番(?!号)"
                            r"|通|つ|階|丁目|代(?!表)|%|％|ヶ|か月)")


def _telephones(d):
    """Spans (start, end, kind) of the telephone numbers of the mapped text
    d. The rules for a number see the numbers before it as already
    replaced."""
    out = []
    for run in DIGIT_RUN_RE.finditer(d):
        base = run.start()
        groups = [(g.start() + base, g.end() + base)
                  for g in GROUP_RE.finditer(run.group(0))]
        ndig = sum(b - a for a, b in groups)
        if ndig < 5:
            continue
        hit = None
        if ndig >= 9:
            before = groups
            groups = _cut_groups(d, groups)
            hit = _scan(d, groups, True) or _scan(d, groups, False)
            if hit and groups != before:
                ends = {b for a, b in before}
                hit = [(s, e, kind if e in ends else "cut")
                       for s, e, kind in hit]
        for s, e, kind in hit or _after_cue(d, groups):
            out.append((s, e, kind))
            d = d[:s] + "\x00" * (e - s) + d[e:]
    return out


def _before_letters(d):
    """Complete numbers with spaces directly before a letter. They are found
    before the addresses, because their last group of digits would be taken
    for the start of an address, as in 03 0000 0000user@example.com."""
    for run in DIGIT_RUN_RE.finditer(d):
        base, end = run.span()
        if d[end:end + 1] not in ALNUM or " " not in run.group(0):
            continue
        groups = [(g.start() + base, g.end() + base)
                  for g in GROUP_RE.finditer(run.group(0))]
        for s, e, kind in _scan(d, groups, True):
            if e == end and " " in d[s:e]:
                yield s, e, kind


def _cut_groups(d, groups):
    """Cut a group of digits where a complete telephone number ends and the
    next item begins, as in 03-0000-00009:00 or 03-0000-000003-0000-0001."""
    out = list(groups)
    cue = _just_before(CUE_RE, d, groups[0][0]) is not None
    i = 0
    while i < len(out):
        if out[i][1] - out[i][0] > 24:
            i += 1
            continue
        if d[out[i][0]] != "0":
            cut = _cut_with_code(d, out, i) or _cut_before(d, out, i, cue)
            if cut is not None:
                i, at = cut
                out[i:i + 1] = [(out[i][0], at), (at, out[i][1])]
            i += 1
            continue
        hit = _number_at(d, out, i)
        if hit is not None:
            j = hit[3]
            i = i + 1 if j < len(out) and _joint(
                d, hit[0], hit[1], out[j - 1][1], out[j][0]) == "-" else j
            continue
        cut = _cut_at(d, out, i, cue) or _cut_before(d, out, i, cue)
        if cut is None:
            i += 1
            continue
        j, at = cut
        out[j:j + 1] = [(out[j][0], at), (at, out[j][1])]
        i = j + 1
    return out


def _cuts(d, groups, i):
    """Every way to cut one of the groups after group i so that a complete
    number ends there: (index of the group, position of the cut, True for a
    number of three groups with hyphens or brackets)."""
    opened = groups[i][0] > 0 and d[groups[i][0] - 1] == "("
    first = d[groups[i][0]:groups[i][0] + 3]
    for k in (3, 2, 1):
        j = i + k - 1
        if j >= len(groups):
            continue
        a, b = groups[j]
        head = [d[x:y] for x, y in groups[i:j]]
        kinds = [_sep_kind(d[groups[x][1]:groups[x + 1][0]])
                 for x in range(i, j)]
        if not _same_style(kinds, opened):
            continue
        used = sum(len(x) for x in head)
        for total in (11, 10) if first in MOBILE else (10, 11):
            at = a + total - used
            if a + 3 <= at < b and \
                    _national(head + [d[a:at]]) is not None:
                yield j, at, k == 3 and set(kinds) <= {"-", "(", ")", ")-"}


def _cut_at(d, groups, i, cue):
    """(index of the group to cut, position of the cut), or None. `cue` is
    True after a word such as TEL."""
    for j, at, hyphens in _cuts(d, groups, i):
        b = groups[j][1]
        if b - at <= 2 and TIME_AFTER.match(d, at) or \
                b - at <= 4 and DATE_AFTER.match(d, at):
            return j, at
        # 01234-5-67890 is the form of an account
        if not cue and [y - x for x, y in groups[i:j]] == [5, 1]:
            hyphens = False
        # Another number may follow. The parts of a longer code can look like
        # two numbers without hyphens, so the rest must be a complete number
        # when both have no hyphens.
        rest = [(at, b)] + groups[j + 1:j + 6]
        if d[at] == "0" and (
                _number_at(d, rest, 0) is not None or
                any(x or hyphens or cue for _, _, x in _cuts(d, rest, 0))):
            return j, at
        # Up to four other digits may follow after a number with hyphens, and
        # any digits after the number of a mobile telephone. They may not be
        # a part of a longer code, but a postal code may follow, as in
        # 03-0000-0000060-0000.
        if not hyphens or b - at > 4 and \
                d[groups[i][0]:groups[i][1]] not in MOBILE:
            continue
        joined = [x for x in range(j, min(j + 2, len(groups) - 1))
                  if _joint(d, groups[i][0], at, groups[x][1],
                            groups[x + 1][0]) == "-"]
        if b - at == 1 or j not in joined or joined == [j] and \
                b - at == 3 and groups[j + 1][1] - groups[j + 1][0] == 4:
            return j, at
    return None


def _cut_with_code(d, groups, i):
    """The same for a number with a country code, as in +1-808-000-00009:00:
    (index of the group to cut, position of the cut) before a time, a date or
    another complete number, or None."""
    first = groups[i][0]
    plus = "+" in d[max(0, first - 2):first]
    if not plus and d[first:groups[i][1]] != "81" or \
            groups[i][1] - first > 15:
        return None
    head = []
    for j in range(i, min(i + 8, len(groups))):
        a, b = groups[j]
        for at in [a + 4, b, a + 3, a + 2, *range(a + 5, min(b, a + 14))]:
            if at > b:
                continue
            digits = head + [d[a:at]]
            number = "".join(digits)
            if _international(digits, plus) is None or len(number) > 13 or \
                    number[:2] != "81" and _country(number) is False:
                continue
            if at == b:
                return None     # a complete number
            if b - at <= 2 and TIME_AFTER.match(d, at) or \
                    b - at <= 4 and DATE_AFTER.match(d, at) or \
                    d[at] == "0" and _number_at(
                        d, [(at, b)] + groups[j + 1:j + 6], 0) is not None:
                return j, at
        head.append(d[a:b])
    return None


def _cut_before(d, groups, i, cue):
    """The end of another item directly before a telephone number: (index of
    the group to cut, position of the cut), or None. The item is a house
    number, as in 丸の内9-9-903-0000-0000, or a time, an amount, a date or a
    postal code, as in 18:0003-0000-0000. A house number has three or four
    groups, or a part of an address stands before it."""
    a, b = groups[i]
    at = a
    while True:
        at = d.find("0", at + 1, min(b - 1, a + 5))
        if at < 0:
            return None
        rest = [(at, b)] + groups[i + 1:i + 6]
        hit = _number_at(d, rest, 0)
        if hit is None:
            if _cut_at(d, rest, 0, cue) is None:
                continue
            kinds = ["-"]
        else:
            _, end, kind, j, kinds = hit
            if kind not in ("landline", "mobile", "free") or \
                    not set(kinds) <= {"-", "(", ")", ")-"} or \
                    j < len(rest) and d[end:rest[j][0]] == "-":
                continue
        if ITEM_BEFORE.search(d, max(0, at - 14), at) is not None:
            return i, at
        k = i                   # the first group of the house number
        while k and i - k < 3 and d[groups[k - 1][1]:groups[k][0]] == "-" \
                and groups[k - 1][1] - groups[k - 1][0] < 5:
            k -= 1
        first = groups[k][0]
        if d[first] != "0" and d[max(0, first - 1):first] not in ("+", "-") \
                and not _is_code(d, first, kinds) and (
                    i - k > 1 and kinds or
                    HOUSE_BEFORE.search(d, max(0, first - 42), first)
                    is not None):
            return i, at


def _long_after_cue(d, groups):
    """The number of groups of a number with nine to fifteen digits in any
    form, directly after a word such as TEL, or 0. The first digit is 0, or
    the groups have three, three and four digits."""
    n = ndig = 0
    for a, b in groups:
        gap = d[groups[n - 1][1]:a] if n else ""
        if "/" in gap or ndig >= 9 and " " in gap:
            break
        n += 1
        ndig += b - a
    start, end = groups[0][0], groups[n - 1][1]
    digits = "".join(d[a:b] for a, b in groups[:n])
    sizes = [b - a for a, b in groups[:n]]
    if not 9 <= ndig <= 15 or n > 5 or DATE_TIME.match(digits) or \
            d[start] != "0" and sizes != [3, 3, 4] or \
            _COUNTER_AFTER.match(d, end) or d[end:end + 1] == ":":
        return 0
    return n


def _after_cue(d, groups):
    """Numbers in other forms, only after a word such as TEL: numbers without
    an area code, three or four groups with hyphens and 9 to 13 digits, and
    other forms of long numbers. More numbers may follow after a slash or a
    space."""
    if not _just_before(CUE_RE, d, groups[0][0]):
        return []
    groups = list(groups)
    out = []
    i = 0
    while i < len(groups):
        found = 0
        for k in (4, 3, 0, 2, 1):
            if k == 0:
                found = _long_after_cue(d, groups[i:i + 13])
                if found:
                    s, e = groups[i][0], groups[i + found - 1][1]
                    if s and d[s - 1] == "(" and ")" in d[s:e]:
                        s -= 1
                    out.append((s, e, "after_cue_long"))
                    break
                continue
            n = len(groups)
            if i + k > n:
                continue
            gs = groups[i:i + k]
            sizes = [b - a for a, b in gs]
            seps = [d[gs[x][1]:gs[x + 1][0]] for x in range(k - 1)]
            if k > 2 and (not 9 <= sum(sizes) <= 13 or max(sizes) > 5 or
                          sizes[-1] < 3 or
                          any(_sep_kind(x) != "-" for x in seps) or
                          seps[-1] != "-" and "-" in seps or
                          DATE_FIRST.match(d, gs[0][0])):
                continue
            if k == 2 and sizes[1] in (5, 6) and \
                    TIME_AFTER.match(d, gs[1][0] + 4):
                # 22-00009:00, a number directly before a time
                at = gs[1][0] + 4
                groups[i + 1:i + 2] = [(gs[1][0], at), (at, gs[1][1])]
                gs = groups[i:i + 2]
                sizes[1] = 4
                n += 1
            if k == 2 and (sizes not in _LOCAL_SIZES or
                           _sep_kind(seps[0]) != "-" or
                           TWO_TIMES.match(d, gs[0][0], gs[1][1])):
                continue
            if sizes == [3, 4] and d.endswith(REPLACED, 0, gs[0][0]):
                continue        # a postal code directly after a number
            if k == 1 and sizes != [7]:
                continue
            if i + k < n and _joint(d, gs[0][0], gs[-1][1], gs[-1][1],
                                    groups[i + k][0]) in ("-", "."):
                continue
            if _COUNTER_AFTER.match(d, gs[-1][1]):
                continue
            out.append((gs[0][0], gs[-1][1],
                        "after_cue" if k < 3 else "after_cue_long"))
            found = k
            break
        if not found:
            break
        i += found
    return out


def _with_code(d, digits, kinds, plus, first, end, fitting):
    """The kind of the number d[first:end] with a country code, or None. With
    fitting=True, only a number whose length fits its country code counts.
    Without a word for telephone before the number, the separators must be
    equal, but the first one may differ, as in +81 90-0000-0000. Brackets do
    not count, as in +81(0)90-0000-0000. These numbers are not telephone
    numbers: +234.56 12345-678, +12*34*56*789, +123 -456 -7890,
    +(12-34 567 890), 81.234.56.789 and other amounts (see _amount)."""
    kind = _international(digits, plus, True)
    if kind is None:
        return None
    number = "".join(digits)
    home = number.startswith("81")
    fits = home or _country(number)
    if fitting and not fits:
        return None
    ks = [x for x in kinds if x not in ("(", ")", ")-", "-(")]
    doubtful = len(set(ks)) > 1 and (
        len(set(ks[1:])) > 1 or kinds[0] not in (" ", "-", ".")) or \
        kinds[:1] == ["."] and not {" ", "-"}.isdisjoint(kinds) and \
        [len(x) for x in digits] != [1, 3, 3, 4] or \
        "*" in "".join(kinds) or \
        HYPHEN_AFTER_SPACE.search(d, first, end) or \
        d[max(0, first - 2):first] == "+(" and \
        (not kinds or kinds[0][:1] != ")") or \
        not plus and set(kinds) == {"."} or \
        len(digits) == 1 and len(number) < 11 or \
        not home and _amount(d, digits, kinds, end, fits)
    if doubtful and _just_before(CUE_RE, d, first) is None and not (
            plus and _just_before(CONTACT_RE, d, first) is not None):
        return None
    return kind


def _number_at(d, groups, i):
    """The number that starts at group i: (start, end, kind, index of the
    next group, separators), or None."""
    first = groups[i][0]
    plus = d[max(0, first - 1):first] == "+" or \
        d[max(0, first - 2):first] == "+("
    opened = first > 0 and d[first - 1] == "("
    lead = d[first:groups[i][1]]
    if not (plus or lead[0] == "0" or lead == "81"):
        return None
    # the longest form that fits a country code first, as in
    # +33 1 00 00 00 00, and then the other forms
    order = [(k, False) for k in (4, 3, 2, 1, 5)]
    if lead[0] != "0":
        order = [(k, True) for k in range(8, 0, -1)] + order
    for k, fitting in order:
        j = i + k
        if j > len(groups):
            continue
        gs = groups[i:j]
        digits = [d[a:b] for a, b in gs]
        kinds = [_sep_kind(d[gs[x][1]:gs[x + 1][0]]) for x in range(k - 1)]
        if lead[0] == "0":
            kind = _national(digits) if _same_style(kinds, opened) else None
            if kind is None and k == 3 and _same_style(kinds, opened) and \
                    set(kinds) <= {"-", "(", ")", ")-"}:
                kind = _other_form(digits)
                if kind and LETTER_AFTER.match(d, gs[-1][1]) and \
                        d[max(0, first - 1):first] in ALNUM:
                    kind = None     # a piece of a code: ab12cd02-1234-5678-ab
        else:
            kind = _with_code(d, digits, kinds, plus, first, gs[-1][1],
                              fitting)
        if kind is None or (k == 1 and digits[0] in
                            ("0123456789", "0987654321")):
            continue
        if kinds[:1] == [" "] and set(kinds[1:]) == {"-"}:
            kinds = kinds[1:]   # a space after the number does not join it
        elif kinds == ["-", " "] and "〒" in d[max(0, first - 2):first]:
            continue            # 〒090-0000 and another number
        s, e = first, gs[-1][1]
        if opened and kinds and kinds[0] in (")", ")-"):
            s -= 1
        if s > 0 and d[s - 1] == "+":
            s -= 1
            if s > 0 and d[s - 1] == "(" and \
                    d.count(")", s, e) > d.count("(", s, e):
                s -= 1          # (+81)90-0000-0000
        return s, e, kind, j, kinds
    return None


def _is_code(d, start, kinds):
    """True when a word before the number shows that it is a code, such as
    the number of an order, and no word for telephone stands in between."""
    code = _just_before(CODE_BEFORE, d, start)
    if code is None and not kinds:
        code = _just_before(ORDER_BEFORE, d, start)
    return code is not None and \
        CUE_WORD.search(d, code.start(), start) is None


def _scan(d, groups, strict):
    """The numbers in one run of groups of digits. A number may not be a part
    of a longer code. In the strict pass, no other group of digits may stand
    next to it with a hyphen, a full stop or the separator of the number
    itself. The second pass runs when the strict pass finds no number. It
    accepts numbers of mobile telephones and international numbers next to
    other digits."""
    out = []
    n = len(groups)
    i = 0
    last = -1                   # index after the last number found
    while i < n:
        hit = _number_at(d, groups, i)
        if hit is None or _is_code(d, groups[i][0], hit[4]):
            i += 1
            continue
        s, e, kind, j, kinds = hit
        # a group that was cut stands directly next to the number
        before = _joint(d, s, e, groups[i - 1][1], groups[i][0]) \
            if i else None
        after = _joint(d, s, e, groups[j - 1][1], groups[j][0]) \
            if j < n else None
        if before == "." and kinds == ["-", "-"] and kind != "other":
            before = None
        joined = []
        for sep, other in ((before, last == i),
                           (after, j < n and _number_at(d, groups, j)
                            is not None)):
            if sep is None:
                continue
            if sep in "-." or sep[-1] == "-":
                joined.append(sep)
            elif sep in kinds and not (sep == " " and other):
                # 03 0000 0000 0000, but not two numbers with a space
                joined.append(sep)
        if joined and (strict or kind not in ("mobile", "international")
                       or (len(kinds) == 0 and "." in joined)
                       or _mixed(kinds)):
            i += 1
            continue
        out.append((s, e, kind))
        i = last = j
    return out


# --------------------------------------------------------------------------
# Bank accounts
# --------------------------------------------------------------------------

# The number of a postal transfer account: five digits, one digit and up to
# seven digits, as in 00100-0-000000. In some small towns, telephone numbers
# have the same form (five, one and four digits). They begin with one of the
# area codes of AREA5.
POSTAL_ACCOUNT_RE = re.compile(
    r"(?<![0-9])(?<![0-9]-)(0[0-2][0-9]{3})-[0-9]-([0-9]{1,7})"
    r"(?![0-9])(?!-[0-9])")
AREA5 = frozenset(
    "01267 01372 01374 01377 01392 01397 01398 01456 01457 01466 01547 01558 "
    "01564 01586 01587 01632 01634 01635 01648 01654 01655 01656 01658"
    .split())
ACCOUNT_WORD = re.compile("振替|振込|振り込|払込|払い込|口座|加入者|普通|当座")
_NO = r"[ :.、・()\[\]「」【】<>《》/-]*(?:(?:番号|no|№|は)[ :.、・()\[\]「」【】<>/-]*)?"
# The numbers of other accounts, only after a word for an account: seven
# digits, or any number of six to twelve digits after 口座番号. Accounts of
# the post office have a sign (記号) with five digits and a number.
ACCOUNT_RE = re.compile(
    r"(?:普通|当座|貯蓄)(?:預金|貯金)?(?:口座)?" + _NO + "([0-9]{7})(?![0-9])"
    r"|(?:(?:銀行|信金|金庫|信組|農協|支店|店|[0-9]{3}\)?) ?(?:普|当)|\((?:普|当)\))"
    "[ .:]*([0-9]{7})(?![0-9])"
    "|口座番号[^0-9\n\x00]{0,8}([0-9](?:[0-9]|-(?=[0-9])){4,10}[0-9])(?![0-9])"
    "|口座" + _NO + "([0-9]{7})(?![0-9])"
    "|記号[^0-9\n\x00]{0,6}([01][0-9]{4}(?:-[0-9])?[^0-9\n\x00]{1,8}"
    "[0-9]{5,8})(?![0-9])", re.I)
# One of these characters stands before every number that ACCOUNT_RE finds.
ACCOUNT_FIRST = re.compile("[普当貯口記]")


def _accounts(d):
    """Spans (start, end, kind) of the numbers of accounts in the mapped text
    d. The kind `maybe` stands for a number that begins with one of the area
    codes of AREA5, without a word for an account before it. It is an account
    only if it is not a telephone number."""
    for a in POSTAL_ACCOUNT_RE.finditer(d):
        if len(a.group(2)) >= 4 and a.group(1) in AREA5 and \
                _just_before(ACCOUNT_WORD_BEFORE, d, a.start()) is None:
            yield a.start(), a.end(), "maybe"
            continue
        yield a.start(), a.end(), "postal"
    if ACCOUNT_FIRST.search(d) is not None:
        for a in ACCOUNT_RE.finditer(d):
            s, e = a.span(a.lastindex)
            if _COUNTER_AFTER.match(d, e) is None:
                yield s, e, "bank"


ACCOUNT_WORD_BEFORE = re.compile("(?:" + ACCOUNT_WORD.pattern
                                 + ")[^0-9\n]{0,20}$")

# --------------------------------------------------------------------------
# The cheap test, on the original text. A line without a match cannot change.
# The pattern starts with one set of characters, which lets the engine skip
# all other characters quickly. tests/test_contacts.py compares the pattern
# with the rules on examples and on random lines.
# --------------------------------------------------------------------------


def _forms(chars):
    """A class with all characters that DASH_MAP turns into one of these."""
    return "[" + "".join(re.escape(c) for c in sorted(
        {*chars, *(chr(a) for a, b in DASH_MAP.items() if chr(b) in chars)})
        ) + "]"


_AT = "@＠﹫"
_D = "0-9０-９"
_L = "A-Za-zＡ-Ｚａ-ｚ"
_AL = _L + _D
_TLD_ALT = "|".join(sorted(
    {_w(t.split("\\.")[-1]) for t in (TLD_A + "|" + TLD_B).split("|")},
    key=lambda x: (-len(x), x)))
_SP = "[^\\S\n]"             # any space, as \s in the rules
_CLOSE = _SP + "?" + _forms(")]}>〉》】」』≫") + _SP + "?[" + _L + "]"
_SEPW = _forms(" -.()・･/_*")
_CUE_DIGITS = "[^" + _D + "\n]{0,10}[" + _D + "](?:" + _SEPW + "{0,3}[" \
    + _D + "]){4}"
# From the first character of a word for an account to the number
_NOW = _forms(" :.、・()[]「」【】<>《》/-") + "*+"
_TO_NUMBER = "[^" + _D + "\n]{0,11}" + _NOW + "(?:(?:番号|" + _w("no") \
    + "|№|は)" + _NOW + ")?"
_FIRST = _AT + "pPｐＰwWｗＷ.．ドどﾄ+＋0０8８電℡☎☏✆📞tTｔＴfFｆＦ携ケフでアあｱaAａＡ_＿" \
    "口普当貯記"
_DASHW = _forms("-")
CAND_RE = re.compile(
    "[" + _FIRST + "](?:"
    "(?<=[" + _AT + "])"
    "|(?<=[pPｐＰ])[sSｓＳ]?" + _SP + "?[:：;；/／]"
    "|(?<=[wWｗＷ])\\d?[.．][" + _AL + "]"
    "|(?<=[.．])(?:" + _w("jp") + "|(?:" + _TLD_ALT + ")(?![" + _L + "])|"
    + _CLOSE + ")"
    "|(?<=[ドど])(?:ット|っと)(?:[" + _L + "]|" + _CLOSE + ")"
    "|(?<=ﾄ)ﾞｯﾄ" + _CLOSE +
    "|(?<=[+＋])[(（]?[1-9１-９]"
    "|(?<=[0０])(?:" + _SEPW + "{0,3}[" + _D + "]){8}"
    "|(?<=[8８])[1１]" + _SEPW + "{1,3}[" + _D + "]"
    "|(?<=[℡☎☏✆📞])" + _CUE_DIGITS +
    "|(?<=電)話" + _CUE_DIGITS +
    "|(?<=携)帯" + _CUE_DIGITS +
    "|(?<=ケ)(?:イ|" + _DASHW + ")タイ" + _CUE_DIGITS +
    "|(?<=フ)ァッ?クス" + _CUE_DIGITS +
    "|(?<=で)んわ" + _CUE_DIGITS +
    "|(?<=[tTｔＴ])[eEｅＥ][lLｌＬ]" + _CUE_DIGITS +
    "|(?<=[tTｔＴ])(?:" + _w("mark") + ")?" + _CLOSE +
    "|(?<=[aAａＡ])" + _CLOSE +
    "|(?<=[fFｆＦ])[aAａＡ][xXｘＸ]" + _CUE_DIGITS +
    "|(?<=[アあｱ])(?:っと|ット|ｯﾄ)[^\n]{0,8}?[" + _L + "]"
    "|(?<=[_＿])" + _w("at") + "[_＿]"
    "|(?<=[\\-－]" + _w("at") + ")[\\-－]"
    "|(?<=[0０])[0-2０-２][" + _D + "]{3}" + _DASHW + "[" + _D + "]" + _DASHW
    + "[" + _D + "]"
    "|(?<=口)座" + _TO_NUMBER + "[" + _D + "]" + _DASHW + "?[" + _D + "]"
    "|(?<=[普当貯])" + _TO_NUMBER + "[" + _D + "]{7}"
    "|(?<=記)号[^" + _D + "\n]{0,6}[01０１][" + _D + "]{4}"
    ")")


# --------------------------------------------------------------------------
# One line
# --------------------------------------------------------------------------

def find_spans(line):
    """The spans to replace in one line: a sorted list of (start, end, type,
    kind) without overlaps. The search is repeated on the text around the
    spans that were found, until no other span is found. In this way, it also
    finds an address that stands directly before another one, as in
    invented@example.co.jphttp://example.com/. A host name after a name and @
    waits until no complete address is left."""
    spans, waiting = _find_once(line)
    more = spans
    while more or waiting:
        rest = list(line)
        for s, e, _, _ in spans:
            rest[s:e] = "\x00" * (e - s)
        more, waiting = _find_once("".join(rest), bool(more), any(
            x[2] == "EMAIL" for x in spans))
        spans = spans + more
    spans.sort()
    return spans


def _find_once(line, wait=True, mail=False):
    """(spans, True when a host name after a name and @ was left out). With
    wait=False, such host names are spans as well. With mail=True, an address
    was found in this line before."""
    m = line.translate(FW_MAP)
    spans = []
    waiting = False
    used = bytearray(len(line))     # 1 for each character of a span

    def add(s, e, what, kind):
        """Keep a span that does not overlap with an earlier one."""
        if 1 not in used[s:e]:
            used[s:e] = b"\x01" * (e - s)
            spans.append((s, e, what, kind))

    low = m.lower()
    # 1. addresses that start with http, ttp, www and the like
    if "tp" in low or "xxp" in low or "www" in low:
        pos = 0
        while True:
            a = SCHEME_RE.search(m, pos)
            if a is None:
                break
            s, b = a.start(), a.end()
            body = BODY_RE.match(m, b)
            e = _url_end(line, m, b, body.end()) if body else b
            kind = "www" if m[s] in "wW" else "scheme"
            if not _has_alnum(m, b, e):
                idn = IDN_RE.match(m, b) if kind == "scheme" else None
                if idn is None:
                    pos = max(b, s + 1)
                    continue
                e = _url_end(line, m, b, idn.end()) \
                    if m[idn.end() - 1] != "/" else idn.end()
                kind = "idn"
            elif e == body.end() and e < len(m) and ord(m[e]) > 0x7F \
                    and "." not in m[b:e]:
                idn = IDN_RE.match(m, b)
                if idn is not None:
                    e = idn.end()
                    kind = "idn"
            add(s, e, "URL", kind)
            pos = e
    d = line.translate(DASH_MAP)
    if BEFORE_LETTER.search(d) is not None:
        for s, e, kind in _before_letters(d):
            add(s, e, "TEL", kind)
    # 2. e-mail addresses
    if "@" in m:
        for rx, kind in ((None, "plain"), (EMAIL_SPACE_RE, "spaces"),
                         (EMAIL_COMMA_RE, "commas"),
                         (EMAIL_PROVIDER_RE, "provider"),
                         (EMAIL_MARKS_RE, "marks")):
            for s, e in _plain_emails(m) if rx is None else (
                    a.span() for a in rx.finditer(m)):
                while m[s] in ".%+":
                    s += 1
                add(_email_start(m, s), e, "EMAIL", kind)
        for a in EMAIL_NAME_RE.finditer(m):
            # a name with digits only is a price or an amount
            if not a.group(1).partition("@")[0].isdigit():
                add(a.start(1), a.end(1), "EMAIL", "name")
    # one of these stands in every word in place of @ (_ATWORD)
    if "a" in low or "@" in m or "っと" in m or "ット" in m or "ｯﾄ" in m:
        for a in EMAIL_WORD_RE.finditer(m):
            add(a.start(), a.end(), "EMAIL", "word")
    dot = "." in m
    if dot:
        a = EMAIL_SYMBOL_RE.search(m)
        while a is not None:
            add(a.start(), a.end(), "EMAIL", "symbol")
            a = EMAIL_SYMBOL_NEXT_RE.match(m, a.end()) or \
                EMAIL_SYMBOL_RE.search(m, a.end())
    if (dot or "at" in low) and (mail or MAIL_CUE.search(m) is not None):
        for rx, kind in ((EMAIL_SYMBOL_CUE_RE, "symbol"),
                         (EMAIL_SPACED_AT_RE, "word")):
            for a in rx.finditer(m):
                add(a.start(), a.end(), "EMAIL", kind)
    # 3. host names without http:// or www.
    if dot:
        for a in BARE_RE.finditer(m):
            s = _after_price(m, a.start())
            e = _url_end(line, m, s, a.end())
            if e <= s or NOT_A_HOST.search(m, s, e):
                continue
            if wait and "@" in m[max(0, s - 3):s] and \
                    1 not in used[s:e] and _just_before(NAME_BEFORE, m, s):
                waiting = True
                continue
            add(s, e, "URL", "host")
    # 4. accounts and telephone numbers
    maybe = []
    for s, e, kind in _accounts(d):
        if kind == "maybe":
            maybe.append((s, e))
        else:
            add(s, e, "BANK_ACCOUNT", kind)
    for s, e, kind in _telephones(d):
        add(s, e, "TEL", kind)
    for s, e in maybe:
        add(s, e, "BANK_ACCOUNT", "postal")
    return spans, waiting


# --------------------------------------------------------------------------
# A text with any number of lines
# --------------------------------------------------------------------------

def find_all(text):
    """The spans of all lines of a text: a sorted list of (start, end, type,
    kind). Only the lines that pass the cheap test are read one by one."""
    out, pos, search = [], 0, CAND_RE.search
    while True:
        m = search(text, pos)
        if m is None:
            return out
        a = text.rfind("\n", 0, m.start()) + 1
        b = text.find("\n", m.start())
        if b < 0:
            b = len(text)
        for s, e, what, kind in find_spans(text[a:b]):
            out.append((a + s, a + e, what, kind))
        pos = b + 1


def mask(text):
    """The text with a placeholder for every span."""
    out, pos = [], 0
    for s, e, what, _ in find_all(text):
        out += text[pos:s], MASK[what]
        pos = e
    return "".join(out) + text[pos:]
