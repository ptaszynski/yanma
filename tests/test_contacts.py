"""Tests of the first step (contacts.py). They need only the standard library.

All examples are invented. The addresses use the reserved example domains and
the reserved address block 192.0.2.0/24, and the telephone numbers are zeros or
other numbers that are not assigned, except in the tests of numbers that must
stay unchanged.
"""
import random
import time
import unittest

from yanma import contacts

U, E, T = "[[URL]]", "[[EMAIL]]", "[[TEL]]"
B = "[[BANK_ACCOUNT]]"
FW = {c: c + 0xFEE0 for c in range(0x21, 0x7F)}


def fw(s):
    """The full-width form of an ASCII string (spaces stay)."""
    return s.translate(FW)


class Base(unittest.TestCase):
    def check(self, pairs):
        for text, want in pairs:
            with self.subTest(text=text):
                self.assertEqual(contacts.mask(text), want)

    def unchanged(self, texts):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(contacts.mask(text), text)


class Urls(Base):
    def test_scheme(self):
        self.check([
            ("詳しくはhttp://www.example.com/abc/index.html?id=1&n=2を見てね",
             "詳しくは" + U + "を見てね"),
            ("https://example.co.jp", U),
            ("ftp://example.jp/pub/x.zip です", U + " です"),
            ("http://example.com:8080/x", U),
            ("http://192.0.2.1/x", U),
            ("http://example.com/a http://example.com/b", U + " " + U),
            ("http://example.com/a、http://example.com/b", U + "、" + U),
            ("→http://example.com/~user/", "→" + U),
            ("HTTP://EXAMPLE.COM/ABC", U),
        ])

    def test_forms_without_h_and_other_disguises(self):
        self.check([
            ("ttp://example.jp/a_b/", U),
            ("ttps://example.jp/a_b/", U),
            ("tp://example.jp/a_b/", U),
            ("hxxp://example.com/", U),
            ("http//example.com/x", U),
            ("http:/example.com/x", U),
            ("http;//example.com/x", U),
            ("http:// example.com/x", U),
            ("http：//example.com/x", U),
            ("ｈttp://example.com/x", U),
            ("hｔtp://example.com/x", U),
        ])

    def test_full_width(self):
        self.check([
            (fw("http://www.example.com/abc") + " です", U + " です"),
            (fw("ttp://example.ne.jp/abc") + "だよ", U + "だよ"),
            ("http://example.com/ｈｏｇｅを見て", U + "を見て"),
        ])

    def test_end_of_the_address(self):
        self.check([
            ("http://example.com/x。よろしく", U + "。よろしく"),
            ("http://example.com/x.", U + "."),
            ("(http://example.com/x)", "(" + U + ")"),
            ("（http://example.com/x）", "（" + U + "）"),
            ("「http://example.com/x」", "「" + U + "」"),
            ("http://example.com/wiki/A_(B) だよ", U + " だよ"),
            ("http://example.com/x（笑）", U + "（笑）"),
            ("http://example.com/x(笑)", U + "(笑)"),
            ("http://example.com/x！", U + "！"),
            ("http://example.com/x!", U + "!"),
            ("http://example.com/x？", U + "？"),
        ])

    def test_emoticon_after_the_address(self):
        self.check([
            ("http://example.com/x(^^)", U + "(^^)"),
            ("http://example.com/x(*^_^*)", U + "(*^_^*)"),
            ("http://example.com/x(=^・^=)", U + "(=^・^=)"),
            ("http://example.com/x(-_-)", U + "(-_-)"),
            ("http://example.com/x(T_T)", U + "(T_T)"),
            ("http://example.com/x（＾＾）", U + "（＾＾）"),
        ])

    def test_www(self):
        self.check([
            ("www.example.comです", U + "です"),
            (fw("www.example.jp") + "へ", U + "へ"),
            ("www.example.com/x/y?z=1へ", U + "へ"),
        ])

    def test_bare_host(self):
        self.check([
            ("example.co.jpで検索", U + "で検索"),
            ("abc-def.example.ne.jp/~hoge/index.htmlから", U + "から"),
            ("ブログはuser.example.comです", "ブログは" + U + "です"),
            (fw("user.example.com") + "です", U + "です"),
            ("m.example.com?a=b&c=dだって", U + "だって"),
            ("...example.com", "..." + U),
            ("bit.ly/abcDEF", U),
            ("example.tv/abc を見た", U + " を見た"),
            ("example.co.uk", U),
        ])

    def test_international_domain(self):
        self.check([("http://例え.jp/abcを見て", U + "を見て")])

    def test_no_address(self):
        self.unchanged([
            "http://", "http://〜", "http://○○○", "http://・・・",
            "wwwww", "ｗｗｗ", "www.そうだね", "そうだねwww.", "まじかw.w",
            "No.1", "vol.2", "Vol.3", "Mr.Children", "J.League", "etc.",
            "3.14", "Ver.2.0", "U.S.A.", "T.M.Revolution", "a.m.", "p.m",
            "Dr.コパ", "m.o.v.e", "S.H.E", "ASP.NET", "VB.NET",
            "IMG_0001.JPG", "index.html", "photo.jpg", "12.24", "1.5km/h",
            "p.s.元気？", "価格.com", "Thank you.またね", "and/or", "A/B",
            "1/2.5", "24.tv", "example.tvを見た", "Vol.II/III",
            "２．５次元", "ｖｏｌ．３", "Ｎｏ．１",
        ])


class Emails(Base):
    def test_plain(self):
        self.check([
            ("example.user@example.com まで", E + " まで"),
            ("（user@example.com）", "（" + E + "）"),
            ("user+tag@example.org", E),
            ("a..b.-c_d@docomo.ne.jp", E),
            ("mailto:user@example.com", "mailto:" + E),
            ("user@example.comとuser2@example.net", E + "と" + E),
            ("アドレスはuser_01@example.ne.jpです。",
             "アドレスは" + E + "です。"),
            ("user@mail.example.co.jpまで", E + "まで"),
            ("user @ example.ne.jp", E),
        ])

    def test_full_width(self):
        self.check([
            (fw("user@example.co.jp"), E),
            ("user＠example.ne.jp", E),
            ("user＠ezweb．ne．jpまで", E + "まで"),
            ("ｕｓｅｒ-01＠ｄｏｃｏｍｏ．ｎｅ．ｊｐ", E),
            ("user﹫example.com", E),
        ])

    def test_provider_without_domain(self):
        self.check([
            ("アドはexample-user@docomoです", "アドは" + E + "です"),
            ("example-user＠ｅｚｗｅｂ", E),
            ("example-user@softbankまで", E + "まで"),
            ("メール example-user@nifty", "メール " + E),
            ("メアド：example-user@niftyまで", "メアド：" + E + "まで"),
        ])
        # the name of a service or a shop
        self.unchanged(["example@nifty", "お店example@niftyで"])
        # other signs in place of the full stops
        self.check([("メールはuser@docomo ne jpまで", "メールは" + E + "まで"),
                    ("メール：user@example。ne。jp", "メール：" + E),
                    ("user@docomo。ne。jpへ", E + "へ")])

    def test_symbols_next_to_the_at(self):
        self.check([
            ("user@@example.com", E),
            (fw("user@@example.co.jp"), E),
            ("user @@ example.comです", E + "です"),
            ("user@@@example.com", E),
            ("user★@example.com", E),
            ("user♪@☆example.com", E),
            ("user☆@☆example.comです", E + "です"),
            ("buy→@shop.example.jp", "buy→@" + U),
            ("user@★example.com", E),
            ("user☆＠docomo.ne.jp2009年", E + "2009年"),
            ("user-01…@example.ne.jp、", E + "、"),
            ("user@@example.com user2@@example.com", E + " " + E),
            # a web address or a word that is not a name
            ("LIVE@@example.com/path", "LIVE@@" + U),
            ("LIVE@@www.example.com", "LIVE@@" + U),
            ("mail:@example.com", "mail:@" + U),
            ("（ID）@example.com", "（ID）@" + U),
            ("ライブ★@example.com", "ライブ★@" + U),
        ])
        self.unchanged(["user@@example", "(@@)", "user★@home", "3★@100円"])

    def test_disguised_at(self):
        self.check([
            ("user★example.comに送ってね メールは★を@に変えて",
             E + "に送ってね メールは★を@に変えて"),
            ("user☆docomo.ne.jp", E),
            ("user●yahoo.co.jp", E),
            ("user（あっと）example.co.jp", E),
            ("user（アット）example.jp", E),
            ("user(at)example.com", E),
            ("user[at]example.com", E),
            ("user <at> example.com", E),
            ("user（＠）example.com", E),
            ("user（アットマーク）example.jp", E),
            ("userアットマークexample.jp", E),
            ("userあっとexample.jp", E),
            ("userあっとdocomoです", E + "です"),
            ("user(at)example(dot)com", E),
            ("user_at_example.com", E),
            ("メールは user at example.com まで", "メールは " + E + " まで"),
            (fw("user") + "★" + fw("docomo.ne.jp"), E),
            ("user-at-example.comです", E + "です"),
            ("user(atmark)example.com", E),
            ("user(a)example[.]com", E),
            ("user（ａ）example(ﾄﾞｯﾄ)com", E),
            ("user\xa0{at}\xa0example【どっと】com", E),
            ("メールは user at exampleドットcom", "メールは " + E),
            # the name of a mail service alone
            ("user(at)docomoです", E + "です"),
            ("user_at_gmail", E),
            ("user-at-softbankへ", E + "へ"),
            ("user（＠）ｙａｈｏｏ", E),
        ])
        self.unchanged(["(a)docomo (b)softbank", "looking at docomo",
                        "user(b)docomo"])

    def test_no_address(self):
        self.unchanged([
            "(＠_＠)", "(@_@;)", "(@^^)/~~~", "\\(@^o^)/", "@@@", "(*@ο@*)",
            "＠゚▽゚＠", "@100円", "＠500円", "単価@1,000×3", "３＠１５０円",
            "ライブ＠渋谷", "cafe@渋谷", "ABC@武道館", "3@150", "@home",
            "see you @ home", "see you @ home. Thanks", "12/24@大阪",
            "大阪@12/24", "あっという間", "あっと驚く", "アットホーム",
            "アットマーク", "HAPPY☆LIFE", "LOVE★PEACE", "cat at home",
            "XmasLIVE@LIVE", "＼(^o^)／＠", "@", "＠", "a@b", "A@B.C",
        ])

    def test_domain_without_a_name(self):
        # the domain of a mail service without the name of a person
        self.check([
            ("○○@docomo.ne.jp", "○○@" + U),
            ("＠ezweb.ne.jpの人", "＠" + U + "の人"),
            ("@example.jpから", "@" + U + "から"),
            ("なまえ＠mail.example.co.jpです", "なまえ＠" + U + "です"),
            ("○○@docomo.ne.jp と example.co.jp", "○○@" + U + " と " + U),
            ("@home。example.ne.jp", "@home。" + U),
            ("＠渋谷example.co.jp", "＠渋谷" + U),
            ("user@my_host.example.jp", E),
        ])

    def test_symbol_before_a_web_address(self):
        # an unknown domain without a word for mail in the sentence: only
        # the address of the site is replaced
        self.check([("HP☆example.com", "HP☆" + U)])


class Telephones(Base):
    def test_mobile(self):
        for n in ["090-0000-0000", "080-0000-0000", "070-0000-0000",
                  "050-0000-0000", "09000000000", "090 0000 0000",
                  "090(0000)0000", "(090)0000-0000", "090.0000.0000",
                  "090・0000・0000", "090 - 0000 - 0000", "090/0000/0000",
                  "090-00000000", "0900000-0000", "090_0000_0000"]:
            self.check([("電話は" + n + "まで", "電話は" + T + "まで"),
                        (fw(n), T)])

    def test_dash_like_characters(self):
        for d in "‐‑‒–—―−ー－ｰ─━":
            self.check([("090" + d + "0000" + d + "0000です", T + "です"),
                        (fw("03") + d + fw("0000") + d + fw("0000"), T)])

    def test_landline(self):
        for n in ["03-0000-0000", "(03)0000-0000", "03(0000)0000",
                  "03 0000 0000", "03.0000.0000", "06-0000-0000",
                  "011-000-0000", "0157-00-0000", "(0157)00-0000",
                  "01547-0-0000", "0300000000", "0157000000",
                  "03-00000000", "011-0000000", "0157-000000"]:
            self.check([(n + "へどうぞ", T + "へどうぞ"),
                        (fw(n), T)])

    def test_any_space(self):
        self.check([
            ("03\xa00000\xa00000", T),
            (fw("090\xa00000\xa00000") + "です", T + "です"),
            ("TEL\xa022-0000", "TEL\xa0" + T),
            ("電話　0157\xa000\xa00000", "電話　" + T),
            ("ケ−タイ：090　0000　0000", "ケ−タイ：" + T),
            # also directly before another item
            ("03 - 0000 - 0000user@example.com", T + E),
            ("(0157)\xa000 - 0000www.example.com", T + U),
        ])

    def test_toll_free(self):
        for n in ["0120-000-000", "0120-00-0000", "0120000000",
                  "0120-000000", "0120-0000-00", "0570-000-000",
                  "0800-000-0000", "08000000000", "0120(000)000"]:
            self.check([(n, T), (fw(n), T)])

    def test_international(self):
        for n in ["+81-90-0000-0000", "+81 3 0000 0000",
                  "+81(0)90-0000-0000", "+819000000000",
                  "81-90-0000-0000", "+1-808-000-0000", "+1 808 000 0000",
                  "+81 90-0000-0000", "+81 3-0000-0000", "+81 (0)3-0000-0000",
                  "+1 808-000-0000", "+1 (808) 000-0000", "+1.808.000.0000",
                  "+1.808-000-0000", "(+81)90-0000-0000", "(+1)808-000-0000",
                  "+33 1 00 00 00 00", "+33(0)1 00 00 00 00",
                  "+44 (0)20 0000 0000", "+82 10-0000-0000",
                  "+82-2-000-0000", "+86 138 0000 0000", "+852 0000 0000",
                  "+886-2-0000-0000", "+49 30/000000", "+971 4 000 0000"]:
            self.check([("tel " + n, "tel " + T), (n + "です", T + "です"),
                        (fw(n), T)])
        self.check([
            ("+1 808 000 0000 2009年", T + " 2009年"),
            ("+33 1 00 00 00 00 10:00～", T + " 10:00～"),
            ("+1 808-000-0000 +1 808-000-0001", T + " " + T),
            ("+1 808-000-0000 03-0000-0000", T + " " + T),
            ("+82-2-000-0000/+82-2-000-0001", T + "/" + T),
            ("+971-4-000-0000 +971-4-000-0001", T + " " + T),
        ])

    def test_country_code_before_a_time_or_a_date(self):
        self.check([
            ("+1-808-000-00009:00", T + "9:00"),
            ("+1 808-000-000012:00～", T + "12:00～"),
            ("+82-2-000-00002009年", T + "2009年"),
            ("+971-4-000-00002009/12/05", T + "2009/12/05"),
            ("+33 1 00 00 00 0010:00～", T + "10:00～"),
            ("+44 (0)20 0000 000012月", T + "12月"),
            ("+81-90-0000-00009:00", T + "9:00"),
            ("+81 3-0000-000010:00", T + "10:00"),
            ("81-90-0000-00009:00", T + "9:00"),
            ("+180800000009:00", T + "9:00"),
            ("+1-808-000-0000: 9:00", T + ": 9:00"),
            # another complete number
            ("+1 808-000-0000090-0000-0000", T + T),
            ("+852 0000 000003-0000-0000", T + T),
        ])

    def test_numbers_that_are_no_telephone_numbers(self):
        self.unchanged([
            "結果 +1234567/89", "+100 200 300", "+15-20-30-40-50",
            "+123 456 789円", "+234 567 890円", "+100.000.000",
            "+200.000.000", "+2009/12/24/10", "+2009.12.24.1200",
            "+250/300/350", "+25-30-35-40-45", "+5000000000",
            "+12345678円 +987654321円", "(+123456)-789012",
            "+39/45/50/22/11", "+62.100.200.300", "+1234567890 12:00",
        ])

    def test_numbers_with_a_country_code_after_a_word(self):
        self.check([
            ("TEL +41 00 000 00 00", "TEL " + T),
            ("+90 212 000 00 00", T),
            ("Tel: +32 2 000 00 00", "Tel: " + T),
            ("電話：+60 000.000-0000", "電話：" + T),
            ("連絡先 +6560000000", "連絡先 " + T),
            ("Info:+55-00/00000000fax", "Info:" + T + "fax"),
            ("Info +86-00-0000 0000", "Info " + T),
            ("81-90-0000-0000", T),
            ("81-(0)90-0000-0000", T),
        ])

    def test_amounts_after_a_plus_sign(self):
        self.unchanged([
            "平均 +234.56 12345.67", "+234.5  12345  -1234.5",
            "12345.67890.81  12345.6789.12345", "+2345 678 -9012 345 -6789",
            "+(12-34 567 890)", "+12*34*56*789", "+123 -456 -7890",
            "81.234.56.789", "81-90-00000000", "+6560000000",
            "abc+121255501000312345678xyz",
        ])

    def test_after_a_digit_and_a_full_stop(self):
        self.check([("1-2-3.03-0000-0000", "1-2-3." + T),
                    ("本町81-3 011-000-0010月曜定休",
                     "本町81-3 " + T + "月曜定休")])
        self.unchanged(["1.03-0000-0000-1", "12.02-0000-0000"])

    def test_local_number_after_a_cue(self):
        self.check([
            ("TEL:22-0000", "TEL:" + T),
            ("電話 222-0000", "電話 " + T),
            ("℡22-0000", "℡" + T),
            ("TEL 〒060-0000 札幌市 011-000-0000",
             "TEL 〒060-0000 札幌市 " + T),
            ("☎ 2222-0000", "☎ " + T),
            ("ＴＥＬ：２２−００００", "ＴＥＬ：" + T),
            ("電話番号は222-0000です", "電話番号は" + T + "です"),
        ])

    def test_other_countries_and_older_numbers(self):
        for n in ["02-0000-0000", "(02)0000-0000", "010-0000-0000",
                  "0900-000-000", "0900-000-0000", "06-000-0000",
                  "(06)000-0000", "011-00-0000", "+03-0000-0000",
                  "03--0000--0000"]:
            self.check([("店は" + n + "です", "店は" + T + "です"),
                        (fw(n), T)])
        self.unchanged([
            "02 0000 0000", "09-1224-1530", "0100-0000-0000",
            "0123-4567-8901", "09-12-24123", "01-234-567", "012-345-678",
            "00-0000-0000", "1-02-0000-0000", "ISBN 04-000-0000",
        ])

    def test_hyphen_with_spaces_around_it(self):
        self.check([
            ("03-0000-0000 - 0001", T + " - 0001"),
            ("住所1-2-3 - 03-0000-0000", "住所1-2-3 - " + T),
            ("03-0000-0000. 12345", T + ". 12345"),
            ("03-0000-0000--0001", T + "--0001"),
            ("1ーー03-0000-0000", "1ーー" + T),
            ("TEL 22-0000 - 0001", "TEL " + T + " - 0001"),
            ("TEL 22-0000--0001", "TEL " + T + "--0001"),
            ("TEL 22 - 0000-0000", "TEL " + T),
        ])
        self.unchanged(["1-2-03-0000-0000", "03-0000-0000-1"])

    def test_a_number_after_other_digits(self):
        self.check([
            ("12/05-090-0000-0000", "12/05-" + T),
            ("12/05-090-0000-00009:00", "12/05-" + T + "9:00"),
            ("0120 090-0000-0000", "0120 " + T),
            ("0157 03-0000-0000", "0157 " + T),
            ("0157 03-0000-00009:00", "0157 " + T + "9:00"),
            ("01570000000120-000-0000166-00-0000", T + T + T),
        ])

    def test_two_numbers(self):
        self.check([
            ("TEL/FAX 03-0000-0000/03-0000-0001",
             "TEL/FAX " + T + "/" + T),
            ("090-0000-0000 080-0000-0000", T + " " + T),
            ("0157-00-0000、0157-00-0001", T + "、" + T),
        ])

    def test_space_and_hyphen(self):
        self.check([
            ("TEL 03 0000-0000", "TEL " + T),
            ("0157 00-0000です", T + "です"),
            ("090 0000-0000", T),
            ("090-0000 0000", T),
            ("03-0000 0000", T),
            ("011 000-0000 10:00～", T + " 10:00～"),
            (fw("0157") + "　" + fw("00-0000"), T),
            ("0120 000-000", T),
            ("01547 0-0000", T),
            ("011 000-0000 011 000-0001", T + " " + T),
            ("0157 00-00009:00～", T + "9:00～"),
        ])
        self.unchanged([
            "2009 12-24", "0 12-24", "001 060-0814", "12 0900-1800",
            "00 0000-0000", "01 02-03", "〒090-0000 0000",
        ])

    def test_postal_code_before_the_number(self):
        self.check([
            ("〒090-8507 0157 00-0000", "〒090-8507 " + T),
            ("〒090-8507 0157-00-0000", "〒090-8507 " + T),
            ("090-8507 0157-00-0000", "090-8507 " + T),
            ("〒０９０−８５０７　０１５７−００−００００",
             "〒０９０−８５０７　" + T),
        ])

    def test_no_number(self):
        self.unchanged([
            "2009-12-24", "2009.12.24", "09-12-24", "09/12/24",
            "2009/12/24 09:30", "２００９−１２−２４", "03/12/2009",
            "12:00-18:00", "0900-1800", "10:00〜18:00", "09:30-10:30",
            "〒060-0814", "060-0814", "〒０６０−０８１４",
            "1,000,000円", "100000000000", "4901234567890",
            "ISBN 0123456789", "ISBN4-00-000000-0", "0.0123456789",
            "3.1415926535", "00:00:00", "01-02-03-04-05-06",
            "03 12 15 22 31 40", "1234-5678-9012-3456",
            "2009-12-24 0900-1800", "0対0", "000", "No.0123", "電話 10時",
            "電話 2回", "電話で12/24 1800円", "0-0", "10-0", "007",
            "0123", "100-200-300", "5000000000", "12-24", "TEL",
        ])


class Accounts(Base):
    def test_postal_transfer(self):
        self.check([
            ("郵便振替 00100-0-123456 まで", "郵便振替 " + B + " まで"),
            (fw("00100-0-123456"), B),
            ("口座番号：00120-1-1234 加入者名", "口座番号：" + B + " 加入者名"),
            ("口座01050-5-12", "口座" + B),
            ("00100-0-12", B),
            ("振替口座 01267-2-0000", "振替口座 " + B),
            # the telephone number of a small town
            ("01267-2-0000", T),
            ("TEL 01547-0-0000 普通車", "TEL " + T + " 普通車"),
        ])
        self.unchanged(["00100-0-123456-1", "1-00100-0-1", "00100-00-12",
                        "00300-0-12345678", "03100-0-12"])

    def test_bank(self):
        self.check([
            ("○○銀行 本店 普通 1234567 タナカ",
             "○○銀行 本店 普通 " + B + " タナカ"),
            ("例銀行 例支店（普）1234567", "例銀行 例支店（普）" + B),
            ("（普）" + fw("1234567"), "（普）" + B),
            ("例支店 普 1234567", "例支店 普 " + B),
            ("普通預金　口座番号 1234567", "普通預金　口座番号 " + B),
            ("口座番号は1234567です", "口座番号は" + B + "です"),
            ("口座は 1234567 です", "口座は " + B + " です"),
            ("口座番号 123-4567890", "口座番号 " + B),
            ("口座番号 1-234567", "口座番号 " + B),
            ("口座番号は１‐２３４５６です", "口座番号は" + B + "です"),
            ("当座 7654321", "当座 " + B),
            ("記号 10120 番号 12345671", "記号 " + B),
            ("記号：１０１２０－１　番号：１２３４５６７１", "記号：" + B),
            ("電話番号 0157-00-0000 口座番号 1234567",
             "電話番号 " + T + " 口座番号 " + B),
            ("例銀行 例支店（当）7654321", "例銀行 例支店（当）" + B),
            ("例銀行 当 7654321", "例銀行 当 " + B),
            ("貯蓄預金 1234567", "貯蓄預金 " + B),
            ("貯蓄:" + fw("1234567"), "貯蓄:" + B),
            ("口座" + "　" * 40 + "No. 1234567", "口座" + "　" * 40 + "No. " + B),
        ])
        self.unchanged([
            "普通1000円", "普通 1234567円", "普通の人が1234567人",
            "当選番号 1234567", "記号 12345", "口座に1000円",
            "普通電車で10分、1234567歩", "日記123456789", "人口1234567人",
            "普通 12345678", "貯蓄1234567円", "貯蓄 1,234,567", "本当 1234567",
        ])


class Mixed(Base):
    def test_all_types(self):
        self.check([
            ("TEL 090-0000-0000 user@example.com http://example.com/",
             "TEL " + T + " " + E + " " + U),
            ("http://example.com/03-0000-0000/", U),
            ("http://example.com/?m=user@example.com", U),
        ])

    def test_placeholders_stay(self):
        self.unchanged([U, E, T, "連絡は" + E + "か" + T + "へ"])

    def test_the_rest_of_the_line_stays(self):
        # full-width letters, half-width katakana, compatibility characters
        # and composed characters outside the masked spans stay the same
        rest = "ＡＢＣ　ｱｲｳ㈱①ガ…～−ー"
        self.check([(rest + " user@example.com " + rest,
                     rest + " " + E + " " + rest)])

    def test_random_lines(self):
        # The output is the input with some spans replaced.
        pool = ["http://", "example", ".com", ".jp", "@", "＠", "(^o^)",
                "090", "-", "0000", "03", " ", "　", "。", "あ", "ー", "/",
                "www.", "w", "★", "(", ")", "TEL", "電話", "1", "２", "user",
                "a", "．", "ttp", ":", "[[", "]]", "\\", "?", "+81", "𠮷",
                "\u200b", "\ufeff", "é", "〒", ",", "'", "\"", "%", "&"]
        rng = random.Random(20261226)
        for _ in range(20000):
            text = "".join(rng.choice(pool) for _ in range(rng.randint(1, 14)))
            spans = contacts.find_spans(text)
            last = 0
            for s, e, kind, sub in spans:
                self.assertLessEqual(last, s, text)
                self.assertLess(s, e, text)
                last = e
            self.assertLessEqual(last, len(text))
            out = contacts.mask(text)
            want, pos = [], 0
            for s, e, kind, sub in spans:
                want += [text[pos:s], contacts.MASK[kind]]
                pos = e
            want.append(text[pos:])
            self.assertEqual(out, "".join(want))

    def test_items_side_by_side(self):
        # Text from a web page can lose its line breaks, so the parts of a
        # signature can stand directly next to each other.
        self.check([
            ("user@example.co.jphttp://example.com/", E + U),
            ("user☆docomo.ne.jphttp://example.com/x", E + U),
            (fw("user@example.com") + "http://example.com/x", E + U),
            ("example.jp090-0000-0000", U + T),
            ("example.co.jp03-0000-0000です", U + T + "です"),
            # one long name of an address, so one placeholder
            ("example.co.jp03-0000-0000user@example.com", E),
            ("TEL 03-0000-0000、000-0000", "TEL " + T + "、" + T),
            ("TEL/FAX 03-0000-0000(000-0000)", "TEL/FAX " + T + "(" + T + ")"),
        ])
        # without a word such as TEL, a short number stays
        self.check([("03-0000-0000、000-0000", T + "、000-0000")])

    def test_second_run_finds_nothing(self):
        items = ["http://example.com/a?b=1", "ttp://example.co.jp/",
                 "www.example.com", "example.jp", "bit.ly/ab12",
                 "user-1@example.ne.jp", fw("user@example.com"),
                 "user☆docomo.ne.jp", "user(at)example.com",
                 "090-0000-0000", fw("09000000000"), "03-0000-0000",
                 "(0166)00-0000", "0120-000-000", "+81-90-0000-0000",
                 "TEL", "電話", "メール", "000-0000", "12-3456", "(^_^)",
                 "(＠_＠)", "@100円", "☆", "★", "。", "、", "です", "www",
                 " ", "　", "-", "/", ".", "(", ")", "@", "_", "+", "0",
                 "2009-12-24", "21:30", "0912241530", "ISBN", "http", "://",
                 "ドット", "あっと", "jp", "com", "10:00～", "9時", "12月",
                 "￥1,234", "Example.co.jp", ".html", "注文", "番号",
                 "1234-56-7890", "mail", "mobile", ",jp", "#yahoo.co.jp",
                 "03 0000-0000", "090-0000 0000", "01547-0-0000", " - ",
                 "a@example.combb@example.ne.jp", "01234-5-67890",
                 "02-0000-0000", "0900-000-000", "01 23 45 67 89", "ケータイ",
                 "060-0000", "808 000 0000", "06-000-0000", "@@", "★@",
                 "@nifty", "+1 808-000-0000", "+33 1 00 00 00 00", "+",
                 "150-0000", "+1234567/89", "user", "example.com",
                 "+1-808-000-0000", "9:00", "2009年", "81-90-0000-0000",
                 "03 0000 0000", "+44 (0)20 0000 0000"]
        rng = random.Random(20261226)
        for _ in range(20000):
            text = "".join(rng.choice(items) for _ in range(rng.randint(1, 9)))
            out = contacts.mask(text)
            self.assertEqual(contacts.mask(out), out, text)


class Glued(Base):
    """The crawl of 2009 removed single line breaks, so two items often stand
    next to each other without a space."""

    def test_price_before_a_shop(self):
        self.check([
            ("定価￥1,234Example.co.jpで見る", "定価￥1,234" + U + "で見る"),
            ("価格:￥12,345example.comで詳細を見る",
             "価格:￥12,345" + U + "で詳細を見る"),
            ("¥980example.jp", "¥980" + U),
            ("￥ 980example.jp", "￥ 980" + U),
            ("$1,234,567example.com", "$1,234,567" + U),
            (fw("$1,234") + fw("example.com"), fw("$1,234") + U),
            ("1,980円example.jp", "1,980円" + U),
            ("￥1,234info@example.com", "￥1,234" + E),
            # digits without the mark of a price belong to the host name
            ("5example.jp", U),
            ("123example.com", U),
            ("第3,2example.com", "第3,2" + U),
        ])

    def test_two_addresses(self):
        self.check([
            ("invented1@example.ne.jpsecondname234@example.com", E + E),
            ("pc:info@example.co.jpmobile:info@example.ne.jp",
             "pc:" + E + "mobile:" + E),
            ("user@example.comTEL 03-0000-0000", E + "TEL " + T),
            ("user@example.jpwww.example.jp", E + U),
            ("user@example.co.jpwww.example.co.jp/abc を見て",
             E + U + " を見て"),
            ("user@example.comhttp://example.com/", E + U),
            ("user@example.jp2009年", E + "2009年"),
            (fw("user@example.co.jp") + fw("mobile") + "：" +
             fw("user@example.ne.jp"), E + fw("mobile") + "：" + E),
            ("first#mail.goo.ne.jpsecondname12#yahoo.co.jp（#を@に）",
             E + E + "（#を@に）"),
            ("first★docomo.ne.jpsecond★ezweb.ne.jp", E + E),
            ("user★docomo.ne.jp2009年", E + "2009年"),
            ("user★docomo.ne.jpTEL 03-0000-0000", E + "TEL " + T),
            ("user☆gmail.com12月5日", E + "12月5日"),
            ("a1★docomo.ne.jpb2★ezweb.ne.jpc3★docomo.ne.jp", E + E + E),
            ("first@example.comsecond@example.ne.jp", E + E),
            ("first@example.netsecond@mail.example.co.jp です",
             E + E + " です"),
            ("a1@example.comb2@example.ne.jpc3@example.or.jp", E + E + E),
            ("first@example.ne.jp0second@example.com", E + E),
            ("first@example.ne.jp1234-56-7890b@example.co.jp", E + E),
            ("first@example.ne.jp03-0000-0000b@example.co.jp", E + T + E),
            ("http://example.jp/a.htmluser@example.ne.jp", U + E),
            ("http://example.jp/a.htmluser @ example.ne.jp", U + E),
            ("LIVE @ example.tv/x", "LIVE @ " + U),
            # the name of the host contains the name of a domain
            ("user@example.company", E),
            ("user@mail.jpexample.com", E),
            ("user@comexample.jp", E),
        ])

    def test_item_before_a_telephone_number(self):
        # house numbers. No house has these numbers.
        self.check([
            ("東京都千代田区丸の内9-9-903-0000-0000",
             "東京都千代田区丸の内9-9-9" + T),
            ("東京都千代田区丸の内" + fw("9-9-903-0000-0000"),
             "東京都千代田区丸の内" + fw("9-9-9") + T),
            ("東京都千代田区丸の内9-9-9090-0000-0000です",
             "東京都千代田区丸の内9-9-9" + T + "です"),
            ("東京都千代田区丸の内9-9-90120-000-000",
             "東京都千代田区丸の内9-9-9" + T),
            ("東京都千代田区丸の内9-9-1003(0000)0000",
             "東京都千代田区丸の内9-9-10" + T),
            ("東京都千代田区丸の内9-9-90300000000",
             "東京都千代田区丸の内9-9-9" + T),
            ("札幌市中央区南99条西99丁目99-9011-000-0000",
             "札幌市中央区南99条西99丁目99-9" + T),
            ("港区赤坂9-9-9-90903-0000-0000", "港区赤坂9-9-9-909" + T),
            ("架空市架空町99903-0000-0000", "架空市架空町999" + T),
            ("赤坂9-9-903-0000-0000", "赤坂9-9-9" + T),
            ("港区赤坂9-9-903-0000-000003-0000-0001",
             "港区赤坂9-9-9" + T + T),
        ])
        # a time, an amount, a date and a postal code
        self.check([
            ("9:00-18:0003-0000-0000", "9:00-18:00" + T),
            ("9:00～18:30090-0000-0000", "9:00～18:30" + T),
            ("参加費1,00003-0000-0000", "参加費1,000" + T),
            ("2009.12.2703-0000-0000", "2009.12.27" + T),
            ("2009/12/203-0000-0000", "2009/12/2" + T),
            ("〒100-000003-0000-0000", "〒100-0000" + T),
        ])
        # not clear, or no telephone number
        self.unchanged([
            "丸の内9903-0000-0000", "会員番号903-0000-0000",
            "1234-5603-1234-5678", "2009-10-03-1234-5678",
            "9-9-903-0000-0000-1", "注文番号9-9-903-0000-0000",
            "港区赤坂9-9-9000-0000-0000", "港区赤坂9-9-903-0000-000"])

    def test_number_before_an_address(self):
        self.check([
            ("架空の店tel　03-0000-0000invented@example.com",
             "架空の店tel　" + T + E),
            ("090-0000-0000invented@example.com", T + E),
            # the address contains the number
            ("09000000000@docomo.ne.jp", E),
            ("090-0000-0000@docomo.ne.jp", E),
            ("a090-0000-0000b@docomo.ne.jp", E),
        ])

    def test_address_ends_at_html(self):
        self.check([
            ("http://example.jp/entry-10000000001.html20：15：00",
             U + "20：15：00"),
            ("http://example.jp/entry-10000000001.html20:15:00",
             U + "20:15:00"),
            ("http://example.jp/a.htm2009年", U + "2009年"),
            ("http://example.jp/a.htmlhttp://example.jp/b.html", U + U),
            ("example.jp/a.html3月", U + "3月"),
            ("http://example.jp/a.html?id=20:15", U),
            ("http://example.jp/a.html#b", U),
            ("http://example.jp/a.shtml", U),
            ("http://example.jp/html5/", U),
            ("http://example.jp/a.html/b", U),
            ("http://example.jp/a.html。", U + "。"),
        ])

    def test_number_before_a_time(self):
        self.check([
            ("電話03-0000-00009:00～17:00", "電話" + T + "9:00～17:00"),
            ("電話03-0000-000011:00-20:00", "電話" + T + "11:00-20:00"),
            ("090-0000-000010:00～", T + "10:00～"),
            ("0166-00-000010時から", T + "10時から"),
            ("TEL 03-0000-00009時から18時", "TEL " + T + "9時から18時"),
            ("0120-000-0009:00-18:00", T + "9:00-18:00"),
            ("0120-000-00009:00-18:00", T + "09:00-18:00"),
            ("0120-000-00010:00-18:00", T + "10:00-18:00"),
            ("0120-00-000010:00-18:00", T + "10:00-18:00"),
            ("(03)0000-000010：00", T + "10：00"),
            ("090000000009:00～", T + "9:00～"),
            ("0300000000" + "10:00～", T + "10:00～"),
            (fw("03-0000-0000") + fw("9:00"), T + fw("9:00")),
            ("TEL 22-00009:00～", "TEL " + T + "9:00～"),
            ("03 0000 00009:00～", T + "9:00～"),
        ])

    def test_two_numbers_without_a_gap(self):
        self.check([
            ("03-0000-000003-0000-0001", T + T),
            ("0166-00-00000120-000-000", T + T),
            ("0120-000-000090-0000-0000", T + T),
            ("03-0000-000003-0000-000103-0000-0002", T + T + T),
            ("TEL0166-00-0000FAX0166-00-0001", "TEL" + T + "FAX" + T),
            ("03-0000-00000300000001", T + T),
        ])

    def test_number_with_spaces_before_an_address(self):
        for n in ["03 0000 0000", "090 0000 0000", "0120 000 000",
                  "0157 00 0000", "090 0000-0000", "(03) 0000 0000",
                  "+33 1 00 00 00 00", "+44 (0)20 0000 0000",
                  "+1 808 000 0000", "+81 90 0000 0000"]:
            self.check([
                (n + "user@example.com", T + E),
                ("TEL " + n + "www.example.com/x", "TEL " + T + U),
                (n + "example.co.jp", T + U),
                (n + "http://example.com/", T + U),
                (fw(n + "user@example.com"), T + E),
            ])
        self.check([
            ("2009 12 24 1800example.com", "2009 12 24 " + U),
            ("03-0000-0000example.com", U),
        ])

    def test_postal_code_after_a_number(self):
        self.check([
            ("TEL 03-0000-0000150-0000", "TEL " + T + "150-0000"),
            ("TEL 090-0000-0000150-0000", "TEL " + T + "150-0000"),
            ("TEL 03-0000-0000 150-0000", "TEL " + T + " " + T),
            ("TEL user@example.com150-0000", "TEL " + E + "150-0000"),
            ("TEL [[TEL]]150-0000", "TEL [[TEL]]150-0000"),
        ])

    def test_number_before_other_digits(self):
        self.check([
            # a postal code or a number without an area code
            ("03-0000-0000060-0000", T + "060-0000"),
            ("0157-00-0000123-4567 北見市", T + "123-4567 北見市"),
            ("090-0000-000012345", T + "12345"),
            ("(0157)-00-000012", T + "12"),
            ("TEL 030000000012", "TEL " + T),
            ("TEL 03000000001234", "TEL " + T),
            ("TEL 030000000003-0000-00019:00", "TEL " + T + T + "9:00"),
            ("03-0000-00002009年12月", T + "2009年12月"),
            ("03-0000-000012月5日", T + "12月5日"),
            ("03-0000-00002009/12/05", T + "2009/12/05"),
            ("03-0000-00001-2-3", T + "1-2-3"),
            ("090-0000-0000123", T + "123"),
            ("TEL 03-0000-0000123", "TEL " + T + "123"),
        ])

    def test_accounts_and_telephones(self):
        """The number of a postal transfer account has five digits, one digit
        and up to seven digits, so its first ten digits look like a telephone
        number."""
        self.check([
            ("口座番号01234-5-67890", "口座番号" + B),
            ("郵便振替 01234-5-678901", "郵便振替 " + B),
            (fw("01234-5-67890"), B),
            ("口座番号00123-4-567890", "口座番号" + B),
            ("01547-0-0000", T),
            ("TEL 01547-0-000012", "TEL " + T + "12"),
            ("01547-0-00009:00～", T + "9:00～"),
        ])

    def test_long_codes_stay(self):
        self.unchanged([
            "------------050407030503080103010907",
            "--------------012345612304561234567891",
            "0123456123045612345678", "012345612304561234567",
        ])
        self.check([
            ("03000000000300000001", T + T),
            ("090000000000300000001", T + T),
        ])

    def test_codes_stay(self):
        self.unchanged([
            "0123-4567-8901-2345", "4-04-123456-7", "012-345-678901-2",
            "0912241530123", "03000000000123", "09:0010:00", "01-02-030405",
            "09-12-2412:00", "060-081410:00", "03-0000-0000123-4567-8",
            "0-0-00000", "05-12-05123", "id=ab12cd02-1234-5678-abcd",
        ])
        self.check([
            ("TEL02-1234-5678", "TEL" + T),
            ("TEL02-1234-5678-FAX", "TEL" + T + "-FAX"),
            ("02-1234-5678-ab", T + "-ab"),
        ])


class OrderNumbers(Base):
    def test_after_the_word_for_order(self):
        self.check([
            ("ご注文は03-0000-0000まで", "ご注文は" + T + "まで"),
            ("ご注文は電話03-0000-0000まで", "ご注文は電話" + T + "まで"),
            ("ご注文は電話0300000000まで", "ご注文は電話" + T + "まで"),
            ("受注センター 0120-000-000", "受注センター " + T),
            ("ご注文はFAX(03)0000-0000へ", "ご注文はFAX" + T + "へ"),
            ("ninjan090-0000-0000", "ninjan" + T),
            ("January 03-0000-0000", "January " + T),
        ])
        self.unchanged([
            "注文番号 03-0000-0000", "ご注文番号：0166-00-0000",
            "注文No.03-0000-0000", "注文0300000000", "受注 0300000000",
            "伝票番号 0120-000-000", "伝票 0166-00-0000", "追跡 0300000000",
            "ISBN 03-0000-0000", "注文[[TEL]]受注0300000000",
            "JAN 0300000000", "JANコード：03-0000-0000",
        ])


class AfterCue(Base):
    def test_other_forms(self):
        self.check([
            ("TEL 0123-0-0000", "TEL " + T),
            ("FAX 0123-4-5678", "FAX " + T),
            ("電話 1234-56-7890", "電話 " + T),
            ("電話 0000-0000-0000まで", "電話 " + T + "まで"),
            ("電話番号は86-10-0000-0000です", "電話番号は" + T + "です"),
            ("TEL 0123-45-678", "TEL " + T),
            ("TEL：" + fw("1234-56-7890"), "TEL：" + T),
            ("ケータイ 1234-5678", "ケータイ " + T),
            ("ケイタイ 1234-5678", "ケイタイ " + T),
        ])
        self.unchanged([
            "1234-56-7890", "0123-4-5678", "0000-0000-0000",
            "電話 2009-12-24", "電話 2009-12-24-1800", "電話 12-24-1800",
            "電話で 10-20-30", "電話は 2009-12-2409:00", "TEL 1-2-3",
            "電話 0900-1800", "電話した2009-12-24-21",
        ])

    def test_long_numbers_in_any_form(self):
        for n in ["01 23 45 67 89", "01-23-45-67-89", "01.23.45.67.89",
                  "01-2345678", "0157-0000000", "011-00000000", "015700000",
                  "(07) 0000 0000", "(07)0000-0000", "0123-45 67 89",
                  "0123-456-789012", "02 0000 0000", "808 000 0000",
                  "(808)000-0000", "(808) 000-0000", "808.000.0000"]:
            self.check([
                ("TEL " + n + "まで", "TEL " + T + "まで"),
                (fw("FAX:" + n), fw("FAX:") + T),
                ("電話 " + n + " 9:00～", "電話 " + T + " 9:00～"),
                ("TEL " + n + "/" + n, "TEL " + T + "/" + T),
            ])
        self.unchanged([
            "電話 09 12 24 1530", "携帯 091224153045", "携帯 0912241530",
            "電話 09/12/24 1530", "電話 012345678円", "電話 0123456789回",
            "TEL 0-1-2-3-4-5-6-7-8", "電話 2009 12 24 1530",
            "TEL 0123456789012345", "01 23 45 67 89", "01-2345678",
            "015700000", "808 000 0000", "電話 0900-1800 0900-1700",
            "注文ナンバー 03-0000-0000", "受注コード 0157-00-0000",
        ])

    def test_address_with_commas(self):
        self.check([
            ("user@example,co,jp", E),
            ("user@example，co．jpまで", E + "まで"),
            ("user@example,com", E),
            ("user @ example.co. jp", E),
            ("メールはuser-01@example まで", "メールは" + E + " まで"),
            ("メアド→user01@example", "メアド→" + E),
        ])
        self.unchanged([
            "see you @ home, com", "taro@home, net", "cafe@渋谷, com",
            "user@example, tag, tag", "LIVE@EXAMPLEHALL",
            "メール ￥3000＠mail", "メール 1000@mail", "アドレス 1,000@example",
            "メールください！LIVEは来週、場所はLIVE@EXAMPLEHALL",
        ])


class Kinds(unittest.TestCase):
    """The kinds in the log."""

    def test_kinds(self):
        for text, want in [
                ("03-0000-00009:00", ["TEL_cut"]),
                ("03-0000-0000 9:00", ["TEL_landline"]),
                ("03-0000-0000090-0000-0000", ["TEL_cut", "TEL_mobile"]),
                ("011 000-0000", ["TEL_landline"]),
                ("090-0000 0000", ["TEL_mobile"]),
                ("TEL 1234-56-7890", ["TEL_after_cue_long"]),
                ("TEL 01 23 45 67 89", ["TEL_after_cue_long"]),
                ("02-0000-0000", ["TEL_other"]),
                ("TEL 22-0000", ["TEL_after_cue"]),
                ("user@example,co,jp", ["EMAIL_commas"]),
                ("メール user@example", ["EMAIL_name"]),
                ("user@example.commobile", ["EMAIL_plain"]),
                ("user@@example.com", ["EMAIL_marks"]),
                ("user☆@example.com", ["EMAIL_marks"]),
                ("メール user@nifty", ["EMAIL_name"]),
                ("+1 808-000-0000", ["TEL_international"]),
                ("+1 808-000-00009:00", ["TEL_cut"]),
                ("￥1,234example.com", ["URL_host"])]:
            with self.subTest(text=text):
                self.assertEqual([x[2] + "_" + x[3]
                                  for x in contacts.find_spans(text)], want)


class LongLines(unittest.TestCase):
    """The time grows with the length of a line, not with its square."""
    PIECES = ["長い文 user@example.com ", "http://example.com/x ",
              "03-0000-0000、", "0 1-2 3.4 ", "(", "a.", "a@", "www.", "0-",
              "ｗ", "ア", "tel ", "http:", "@", "(^o^)", "a ", "0000000000",
              "03-0000-0000", "03-0000-00009:00", "03-0000-000003-0000-0000",
              "注文", "1,234", "a.html1", "a@b,", "mail ", "user@a.jpmobile",
              "a#mail.com", "0-0-", "0 0000 ", "@a.a.jp", "a.a.jp",
              "01234-5-67890", "0 000-0000 ", "TEL 0 ", "TEL 01 23 45 67 89",
              "03-0000-0000060-0000", "01 23 45 67 89 ", "02-0000-0000 - ",
              "a@@a.jp", "★@", "a★@a.", "a★", "+1 808-000-0000 ", "+1 1-1 ",
              "+0-0 ", "+33 1 00 00 00 00 ", "+2 1 1 1 1 1 1 1 ",
              "+1-808-000-00009:00", "81-90-0000-00009:00 ", "+9-9999999",
              "+1-1-1-1-1-1-1-1-1", "+123456789012345678901234 ",
              "03 0000 0000a", "0 0 0 0a", "+1 808 000 0000a@a.jp",
              "18:0003-0000-0000", "9-9-903-0000-0000", "9-9-9 03-0000-0000",
              "1,00003-0000-0000", "丸の内9-903-0000-0000", "丸の内9-9-9",
              "2009/01/0103-0000-0000", "〒000-000003-0000-0000", "9-9-90"]

    def test_time(self):
        for piece in self.PIECES:
            text = piece * (50000 // len(piece))
            t0 = time.process_time()
            contacts.mask(text)
            seconds = time.process_time() - t0
            with self.subTest(piece=piece):
                self.assertLess(seconds, 5)


def random_line(rng):
    """A line with an invented number or address in one of the forms of the
    rules, with any kind of space, hyphen and bracket."""
    pick = rng.choice

    def n(*sizes):
        return "".join(pick("0123456789") for _ in range(pick(sizes)))

    def space():
        return pick(("", "", "", " ", "　", "\xa0", "\t"))

    def mark():
        return space() + pick(("", "", ":", "：", "番号は", "・", "/", "」")) + \
            space()

    hyphen = pick("-－ー−‐–―ｰ")
    kind = rng.randrange(4)
    if kind == 0:
        sep = pick((hyphen, hyphen, " ", "　", "\xa0", ".", "・", "/", "_", "",
                    " " + hyphen + " "))
        text = pick(("", "", "TEL", "Fax", "電話", "でんわ", "℡", "☎", "携帯", "ケータイ",
                     "ケ−タイ", "ファックス", "ファクス")) + mark() + sep.join(pick((
                         ("090", n(4), n(4)), ("03", n(4), n(4)),
                         ("0166", n(2), n(4)), ("0120", n(3), n(3)),
                         ("0900", n(3), n(3)), ("+1", n(3), n(3), n(4)),
                         ("81", "90", n(4), n(4)), (n(2, 3), n(4)),
                         (n(4), n(2), n(4)))))
    elif kind == 1:
        text = pick((
            pick(("普通", "当座預金", "貯蓄貯金", "（普）", "（当）", "支店 当", "口座"))
            + mark() + n(7),
            "口座番号" + mark() + n(1, 2, 3) + hyphen + n(4, 5, 6),
            "記号" + space() + "1" + n(4) + "番号" + space() + n(8),
            "00" + n(3) + hyphen + n(1) + hyphen + n(*range(1, 8))))
    elif kind == 2:
        a, b = pick(("()", "[]", "（）", "【】", "<>", "《》", "『』"))
        at = pick(("@", "＠", "a", "at", "atmark", "あっと", "アットマーク", "ｱｯﾄ"))
        dot = pick((".", ".", "ドット", "どっと", a + "ドット" + b, a + "ﾄﾞｯﾄ" + b,
                    a + "dot" + b, a + space() + "." + b))
        text = pick(("", "", "メール:", "mail ")) + "user" + pick((
            space() + a + space() + at + space() + b + space(), "あっと", "＿at＿",
            "-at-", "－ａｔ－", "★", "☆@", "@@", " at ")) + pick((
                "docomo", "gmail", "example" + dot + "com",
                "example" + dot + "ne" + dot + "jp", "softbank.ne.jp"))
    else:
        text = pick(("http", "ttp", "ttps", "ftp", "www", "WWW2")) + space()
        text += pick(("://", ":/", "//", ".")) + space() + pick((
            "example.com/a", "192.0.2.1/", "localhost/a", "例.jp", "a.example"))
    if rng.random() < .2:
        text = fw(text)
    return pick(("", "", "○", "例 ", "1、")) + text + pick(
        ("", "", "です", "。", " 9", " ok.", "user@example.com"))


class Pretest(unittest.TestCase):
    """Fast tests decide which rules read a line. They may not leave out a
    passage that the rules find."""
    # contains no passage, but with these characters every rule is used
    END = "、。 記 a. at っと 1a"

    def check(self, text):
        """The result is the same when every rule reads the line. Returns
        True when it contains a passage."""
        spans = contacts.find_spans(text)
        self.assertEqual(spans, contacts.find_spans(text + self.END), text)
        if spans:
            self.assertTrue(contacts.CAND_RE.search(text), text)
        return bool(spans)

    def test_all_examples(self):
        loader = unittest.defaultTestLoader
        texts = []

        class Collect(Base):
            def runTest(self):
                pass

            def check(self, pairs):
                texts.extend(a for a, b in pairs)

            def unchanged(self, pairs):
                texts.extend(pairs)
        for cls in (Urls, Emails, Telephones, Accounts, Mixed, Glued,
                    OrderNumbers, AfterCue):
            for name in loader.getTestCaseNames(cls):
                if name in ("test_random_lines",
                            "test_second_run_finds_nothing"):
                    continue
                getattr(cls, name)(Collect())
        self.assertGreater(sum(map(self.check, texts)), 300)

    def test_random_lines(self):
        self.assertEqual(contacts.find_spans(self.END), [])
        rng = random.Random(20270101)
        found = sum(self.check(random_line(rng)) for _ in range(20000))
        self.assertGreater(found, 12000)


if __name__ == "__main__":
    unittest.main()
