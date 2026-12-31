# Guidelines for marking names

These rules were used for the labels of the training sentences and the test sentences of yanma. Use them, or rules of your own, when you label sentences for new weights (see [docs/training.md](../docs/training.md)). All example sentences are invented.

## What is marked

Mark every passage that names one person or one being that is treated like a person. The passage contains only the name.

| Code | Meaning | Example (marked part in brackets) |
|---|---|---|
| P | A private person, or a person about whom the sentence does not show more: family name, first name, full name, nickname, name on the web | 昨日[田中]さんと遊んだ, [まみ]ちゃん, [たっくん] |
| F | A public person who is obvious from the name itself or from a title: full name, stage name or well-known nickname of an artist, athlete, politician or historical person, or a family name with a title of office | [織田信長]の本, [小泉]首相 |
| G | A public person who is recognizable only from the rest of the sentence, for example a family name alone in a sentence about a television show | [田中]のホームランで勝った |
| C | A character of a novel, film, comic or game | [桃太郎]の絵本 |
| T | An animal with a name | うちの犬の[ポチ] |
| I | One or two initials, or a name that the writer has already hidden | [Ｍ]さん, [田○]君 |
| X | The name of a person as part of the name of a work, company, shop, school, place, product or event | [山田]うどん |
| U | It is unclear whether this is a name | |
| @ | An account name after the sign @, without the sign | @[taro_01] |
| A | A postal address with a street or house number, from the first to the last character of the address | [東京都千代田区丸の内9-9-9] |
| B | A bank account number or postal transfer account number | [00100-0-000000] |

When you hesitate between P and F or G, choose P. When you hesitate between a name and no name, choose U only if the sentence allows both readings, not because the name is unusual.

## Boundaries

1. The words after a name are not marked: さん, ちゃん, くん, 君, 様, 氏, 先生, 先輩, 選手, 社長 and the like. In たっくん and みっちゃん the short form cannot be separated, so the whole word is marked.
2. A full name is one passage, also with a space, a full stop or a middle dot between its parts: [田中 太郎], [ジョン・スミス]. A nickname with symbols is one passage: [まみ☆].
3. The name of a family (田中家, 田中夫妻) is marked without 家 or 夫妻.
4. Two persons are two passages: [太郎]と[花子].
5. In [Ｍ]さん and [田○]君 the mark covers the letters or signs that stand for the name.

## What is not marked

- Words for relatives and roles: ママ, 姉ちゃん, 旦那, 店長, 先生, お客さん
- Pronouns, and words such as 本人 or 友人
- Groups, bands, teams, companies, schools, shops, brands and places
- Kinds of animals and things with ちゃん or さん: ネコちゃん, お豆ちゃん, パン屋さん
- Names of works and events, unless the sentence speaks about the character itself
- Gods and saints as objects of worship: 仏様, キリスト in the name of a feast

## How to work

- Decide only from the sentence itself. Do not search the web for a sentence or a name.
- Read every sentence, also those that look as if they contain no name. Names are often short, are often written in hiragana or katakana, and often stand without さん: まみと買い物.
- A name that occurs more than once in a sentence is written once. The label then counts for every place. NAME#2 marks only the second place.
- Write longer names before shorter ones that are part of them: 田中太郎;田中.
