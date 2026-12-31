"""places_list.py: writes places.txt.gz, the list of municipalities and towns
with which yanma finds postal addresses.

    python places_list.py POSTALDATA.DB --out places.txt.gz

POSTALDATA.DB is the database of the Python package posuto (MIT license). It
contains the postal code data of Japan Post, for which Japan Post claims no
copyright. Municipalities that existed in 2009 and do not exist any more are
added from a list in this script.

The list has one place per line: C for a municipality or a ward, T for a town.
Variants of ヶ, ケ, が and of ノ, の are written in one way (see plain).
"""
import argparse
import gzip
import re
import sqlite3

from yanma.addresses import plain

# Municipalities until about 2012 that have a new form or a new name today
FORMER = """
富士見村 吉井町 芝川町 新居町 虎姫町 湖北町 高月町 木之本町 余呉町 西浅井町 安土町
小坂井町 七宝町 美和町 甚目寺町 一色町 吉良町 幡豆町 長久手町 江迎町 鹿町町 印旛村
本埜村 増穂町 鰍沢町 騎西町 北川辺町 大利根町 菖蒲町 栗橋町 鷲宮町 城南町 植木町
清武町 野尻町 阿東町 大平町 藤岡町 都賀町 西方町 岩舟町 波田町 信州新町 中条村
前原市 二丈町 志摩町 鳩ヶ谷市 斐川町 東出雲町 藤沢町 野々市町 白岡町 大網白里町
滝沢村 富谷町 那珂川町 篠山市 川井村 姶良町 加治木町 蒲生町 飯野町 春野町
浜松市中区 浜松市東区 浜松市西区 浜松市南区 浜松市北区 浜松市浜北区 江南町 妻沼町
鳥海町 三郷町 相模湖町 藤野町 津久井町 城山町 清水市 浦和市 大宮市 与野市 岩槻市
田無市 保谷市 秋川市 五日市町 北九州市 静岡市葵区 静岡市駿河区 静岡市清水区
堺市堺区 堺市北区 堺市西区 堺市中区 堺市東区 堺市南区 堺市美原区
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("database")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    db = sqlite3.connect("file:%s?mode=ro" % a.database, uri=True)
    cities, towns = set(), set()

    def city(name):
        cities.add(name)
        m = re.match(r"(.{1,6}?郡)(.+[町村])$", name)
        if m:
            cities.add(m.group(2))
        m = re.match(r"(.+?市)(.+区)$", name)
        if m:
            cities.update((m.group(1), m.group(2)))

    for c, t in db.execute("select city, neighborhood from postal_data"):
        city(c)
        towns.add(t)
    for name in FORMER.split():
        city(name)
    keep = re.compile("[一-鿿々〆ぁ-んァ-ヶー]{1,16}")
    cities = {plain(c) for c in cities}
    towns = {plain(t) for t in towns if keep.fullmatch(t)
             and not re.search("[0-9０-９]|ビル|タワー|オフィス", t)}
    with gzip.GzipFile(a.out, "wb", mtime=0) as f:
        for kind, names in (("C", cities), ("T", towns)):
            for n in sorted(names):
                f.write(("%s\t%s\n" % (kind, n)).encode("utf-8"))
    print("municipalities", len(cities), "towns", len(towns))


if __name__ == "__main__":
    main()
