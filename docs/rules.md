# Rules

yanma works in two steps. The first step finds web addresses, e-mail addresses, telephone numbers and bank accounts with regular expressions. The second step finds names of persons, names of accounts and postal addresses. All examples in this document are invented.

- [Names, accounts and postal addresses](#names-accounts-and-postal-addresses)
- [Contact data](#contact-data)
- [What stays in the text on purpose](#what-stays-in-the-text-on-purpose)

The tables below list the types with their reasons. The command `yanma text --list` and the attribute `reason` of a `Span` show the reason for each passage.

## Names, accounts and postal addresses

| Type | Reason | What is replaced | Example |
|---|---|---|---|
| `PERSON` | `found` | A name of a private person. The words in and around the passage point to a name. | `昨日は田中さんと遊んだ。` |
| `PERSON` | `near` | A name that is unclear in its own line. The same name in the lines nearby decided. | |
| `PUBLIC_PERSON` | `list` | A name in the list of public persons | `織田信長の本を読んだ。` |
| `PUBLIC_PERSON` | `office` | A name with a title of office directly after it | `田中首相が来日した。` |
| `PUBLIC_PERSON` | `part` | A part of a public name that stands in the same line | `川端康成の本を読んで、川端が好きになった。` |
| `PUBLIC_PERSON` | `near` | A name in the list or with a title of office. The same name in the lines nearby decided. | |
| `USER` | `at` | The name of an account after @ | `@taro_01さん、ありがとう!` |
| `ADDRESS` | `number` | The part of an address after the municipality | `千代田区丸の内9-9-9 山田ビル9F` |
| `ADDRESS` | `short` | The same with a single number | `千代田区丸の内9番` |
| `ADDRESS` | `town` | A town with a house number, without a municipality before it | `丸の内9丁目9番9号` |
| `ADDRESS` | `street` | Streets of Kyoto with a direction after them, also without a number | `京都市中京区烏丸通御池上る` |
| `ADDRESS` | `postal_code` | A postal code after 〒 or 郵便番号, or directly before the name of a prefecture | `〒100-0000` |

### Names of persons

The placeholder replaces only the name. Forms of address such as さん, ちゃん, 先生 or 社長 stay in the text, unless they are a fixed part of a nickname. A full name receives one placeholder. A nickname with signs, such as まみ☆, is mostly replaced as a whole. Names of pets are replaced like names of persons, because the text often does not show the difference. [method.md](method.md) describes how yanma finds the names.

### Public persons

A name counts as public when it is in the file `public_persons.txt.gz`. This list contains 91,471 names of persons whose articles in the Japanese Wikipedia were read often in 2009. Ordinary family names and first names are not in the list, because they do not show which person is meant. A name with a title of office such as 首相, 議員 or 市長 directly after it also counts as public. The list decides only between the two placeholders. For this reason, a private person who has the same name as a public person receives `[[PUBLIC_PERSON]]`, and a public person who can be recognized only from the context receives `[[PERSON]]`. To replace all persons with the same placeholder, use an empty list: `--persons empty.txt.gz`.

### Accounts

A word of 3 to 24 letters, digits and underscores after @ is replaced if it contains a letter. The sign @ stays in the text. yanma does not replace a word from a short list of places, shops and services, because @ also means "at" in Japanese texts, as in `ライブ@shibuya`.

### Postal addresses

yanma finds an address from its number, such as `9-9-9` or `9丁目9番9号`. The text before the number has to be a town in a municipality, or a town in the file `places.txt.gz`, which contains 2,991 municipalities and 77,467 towns. The names of the prefecture and the municipality stay in the text. The name of the building, the floor and the room directly after the number belong to the address. A town without a house number, such as `銀座4丁目`, is the name of an area and stays in the text.

## Contact data

| Type | Reason | What is replaced | Example |
|---|---|---|---|
| `URL` | `scheme` | An address with http, https or ftp, also in an incomplete form such as ttp or hxxp | `ttp://example.com/a` |
| `URL` | `www` | An address that starts with www | `www.example.com` |
| `URL` | `host` | The name of a server without http or www. For endings such as .jp, .com or .net, the name alone is enough. For rare endings such as .ly, a path has to follow. | `example.ly/abc` |
| `URL` | `idn` | An address after http with Japanese characters in the name of the server | `http://例.jp/` |
| `EMAIL` | `plain` | A complete address | `taro@example.co.jp` |
| `EMAIL` | `spaces` | An address with up to two spaces on each side of the @ | `taro @ example.co.jp` |
| `EMAIL` | `commas` | An address with commas in place of the full stops | `taro@example,co,jp` |
| `EMAIL` | `marks` | An address with two or three @, or with one or two signs directly before or after the @ | `taro★@example.com` |
| `EMAIL` | `provider` | A name and a known mail service without the rest of the address | `taro@docomo` |
| `EMAIL` | `name` | A name and any other word after the @, directly after a word such as メール, メアド or mail | `メール taro@example` |
| `EMAIL` | `word` | An address with a word in place of the @, such as (at), あっと or アットマーク | `taro(at)example.com` |
| `EMAIL` | `symbol` | An address with one to three signs such as ☆ in place of the @. The address has to belong to a known mail service, or the line has to contain a word such as メール. | `taro☆docomo.ne.jp` |
| `TEL` | `mobile` | Eleven digits that start with 090, 080, 070, 050 or 020 | `090-0000-0000` |
| `TEL` | `landline` | Ten digits that start with an area code | `(0166)00-0000` |
| `TEL` | `free` | Numbers with 0120, 0570, 0800, 0990, 0170 or 0180 | `0120-000-000` |
| `TEL` | `international` | A number with +81, or with another country code after a plus sign | `+81-90-0000-0000` |
| `TEL` | `after_cue` | A number without an area code after a word such as TEL, FAX, 電話, 携帯 or ☎ | `TEL 000-0000` |
| `TEL` | `after_cue_long` | A longer number in another form after the same words | `TEL 1234-56-7890` |
| `TEL` | `other` | Three groups of digits in the forms of older Japanese numbers or of other countries | `06-000-0000` |
| `TEL` | `cut` | A complete number with the digits of the next item directly after it, such as a time or a date. These digits stay in the text. | `03-0000-00009:00` |
| `BANK_ACCOUNT` | `postal` | A number in the form of a postal transfer account | `00100-0-000012` |
| `BANK_ACCOUNT` | `bank` | Seven digits after 普通, 当座, 貯蓄 or 口座, six to twelve digits after 口座番号, or the sign and number of an account of the post office after 記号 | `普通 0000000` |

### Forms of letters and signs

Each rule also applies to the full-width forms of letters, digits and signs. Between the groups of a telephone number, yanma accepts hyphens, 14 other characters that writers use as hyphens (such as ー, − and ‐), spaces, full stops, middle dots, slashes and brackets.

### The end of a passage

A web address ends before the first character that cannot belong to it, such as a kana, a kanji or a full-width bracket. A full stop, a comma or an unmatched bracket at the end stays in the text. An emoticon such as (^_^) directly after the address stays in the text as well.

### Items without a space between them

Texts from web pages often contain two items directly after each other, because the line breaks of the page were removed. yanma separates such items. For example, `taro@example.co.jphttp://example.com/` receives two placeholders. In `http://example.jp/a.html20:15`, the time stays in the text.

### Numbers that stay

The following numbers stay in the text:

- dates, times, prices, amounts and results of sports,
- codes with hyphens in other forms, such as parcel numbers with three groups of four digits, unless a word such as TEL stands before them,
- numbers after ISBN, ISSN, JAN, 伝票, 追跡 or 注文番号,
- a short number without an area code, unless a word such as TEL stands before it,
- the number of a bank account without one of the words in the table.

## What stays in the text on purpose

- names of cities, stations, companies, schools, shops, bands, teams and products, also when they contain the name of a person
- names of characters in novels, films, comics and games, and names of gods
- a town without a house number
- ages, dates and times
- words for relatives and roles, such as ママ or 店長

All other characters of the text stay unchanged. The number and the order of the lines stay the same as well.
