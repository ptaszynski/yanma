# Changes

## 1.0.2 (January 2027)

In versions 1.0.0 and 1.0.1, some passages stayed in the text although the [rules](https://github.com/ptaszynski/yanma/blob/main/docs/rules.md) describe them. The cause was a fast test that selects the lines for the rules, because this test left out some forms that the rules accept. The test now accepts all of these forms. Therefore, yanma also replaces:

- telephone numbers with no-break spaces between the groups
- e-mail addresses with a word in place of the @ in further forms, such as `taro(a)example[.]com` and `taro(at)docomo`
- numbers of bank accounts after 貯蓄 or （当）
- postal codes directly before the name of a prefecture in lines without a house number
- streets of Kyoto with 上がる, 下がる, 東入 or 西入
- house numbers in further forms after a town without a municipality, such as `丸の内9の9の9`, `丸の内9番9` and `みなみ9-9-9`

Other corrections:

- Phrases such as 渋谷一番の一押し stay in the text, also in a line with an address.
- Commands such as `yanma info | head` end without an error message.

The dictionary is the same as in version 1.0.0.

## 1.0.1 (January 2027)

- installation from [PyPI](https://pypi.org/project/yanma/) with `pip install yanma`

The program and the dictionary are the same as in version 1.0.0.

## 1.0.0 (January 2027)

First public version.

- Python package with the command `yanma` for texts and files
- types `PERSON`, `PUBLIC_PERSON`, `USER`, `ADDRESS`, `URL`, `EMAIL`, `TEL` and `BANK_ACCOUNT`
- dictionary with 577,000 full names and 164,000 further names from public sources
- online demo and offline demo in English and Japanese
- scripts for a new dictionary and new weights
