# yanma

[![Tests](https://github.com/ptaszynski/yanma/actions/workflows/tests.yml/badge.svg)](https://github.com/ptaszynski/yanma/actions/workflows/tests.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25857535.svg)](https://doi.org/10.5281/zenodo.25857535)

yanma (Yet Another Name MAsker) finds names of persons and other personal information in Japanese text and replaces them with placeholders.

```
昨日は田中さんと渋谷で映画を見た。電話は090-0000-0000です。
昨日は[[PERSON]]さんと渋谷で映画を見た。電話は[[TEL]]です。
```

**[Try yanma in your browser](https://ptaszynski.github.io/yanma/)** | [日本語の説明](README.ja.md)

<a href="https://ptaszynski.github.io/yanma/"><img src="docs/demo.png" width="640" alt="The online demo with a sentence, the masked text and a table of the passages that were found"></a>

yanma was made for texts from the web, in which many persons have a nickname and many names stand without さん. It runs on an ordinary computer without a graphics card. Your text stays on this computer. With four processor cores, yanma masks about two million characters per second.

**The masked text is not anonymous.** In a test with random sentences of blogs, 85 of 100 names disappeared completely. A person can also be recognized from other information in a text. Please read the [limits](docs/accuracy.md#limits) before you share a masked text.

## What yanma replaces

| Placeholder | What is replaced | Example |
|---|---|---|
| `[[PERSON]]` | The name of a private person: a family name, a first name, a full name or a nickname | `まみちゃんと遊んだ` becomes `[[PERSON]]ちゃんと遊んだ` |
| `[[PUBLIC_PERSON]]` | The name of a public person | `織田信長の本` becomes `[[PUBLIC_PERSON]]の本` |
| `[[USER]]` | The name of an account after @ | `@taro_01` becomes `@[[USER]]` |
| `[[ADDRESS]]` | A postal code, and the part of a postal address after the municipality | `千代田区丸の内9-9-9` becomes `千代田区[[ADDRESS]]` |
| `[[URL]]` | A web address | `http://example.com/blog/` |
| `[[EMAIL]]` | An e-mail address | `taro@example.co.jp` |
| `[[TEL]]` | A telephone number | `090-0000-0000` |
| `[[BANK_ACCOUNT]]` | The number of a bank account | `口座番号は1234567です` becomes `口座番号は[[BANK_ACCOUNT]]です` |

Names of cities, stations, companies, schools, shops and fictional characters stay in the text on purpose, together with ages and dates. All types and rules are described in [docs/rules.md](docs/rules.md).

## Installation

You need Python 3.11 to 3.14 on Linux, macOS or Windows.

```
python -m pip install yanma
```

When you use yanma for the first time, it downloads its dictionary (47 MB). After that, yanma works without a network connection. For Python 3.15, for a computer without a network connection and for other cases, see [docs/installation.md](docs/installation.md).

## Use

On the command line:

```
yanma text "昨日は田中さんと遊んだ。"
yanma file blog.txt --out masked.txt
yanma demo
```

The first command masks a short text. The second command masks a file of any size with one sentence or one paragraph in every line. The third command opens the demo page on your own computer.

In Python:

```python
>>> import yanma
>>> yanma.mask("昨日は田中さんと遊んだ。")
'昨日は[[PERSON]]さんと遊んだ。'
>>> yanma.spans("昨日は田中さんと遊んだ。")
[Span(start=3, end=5, type='PERSON', reason='found')]
```

You can choose the types that are replaced and the form of the placeholders. All options are described in [docs/usage.md](docs/usage.md).

## Online demo and offline demo

| | [Online demo](https://ptaszynski.github.io/yanma/) | Offline demo (`yanma demo`) |
|---|---|---|
| Text | One sentence of up to 1,000 characters | Any length, also whole files |
| Installation | Not needed | Needed (see above) |
| Where the text is processed | In your browser | On your computer, by the installed program |

Both demos use the same page, the same dictionary and the same rules. [docs/demo.md](docs/demo.md) describes how they work.

## How yanma finds names

First, MeCab divides the text into words. For this step, we made a dictionary from the words of SudachiDict, 577,000 full names from the Japanese Wikipedia, and 164,000 further family names and first names. A conditional random field (CRF) then computes for each word the probability that the word is a part of a name. The CRF uses the word itself, its classes in the dictionary, its characters, and the two words before and after it. In a text with at least 300 lines, yanma also compares each possible name with the same name in the lines nearby. This step helps because a nickname that is unclear in one line is often clear in another line. Rules find the other types of personal information. yanma does not use a neural network.

[docs/method.md](docs/method.md) describes the method in detail.

## Accuracy

The table shows the results for 2,000 random sentences of Japanese blogs with 322 names.

| Program | Precision | Recall | F1 | Names of which no character is left |
|---|---|---|---|---|
| MeCab with IPADIC | 22.6% | 28.6% | 25.2% | 28.6% |
| yanma | 75.4% | 81.7% | 78.4% | 85.1% |

The labels of the training sentences and the test sentences were made by Claude, a large language model of Anthropic. For these results, the dictionary of yanma also contained 806 nicknames from the same blogs. They are not in the public dictionary, because they are names of private persons. [docs/accuracy.md](docs/accuracy.md) describes this test, the results of the public version on four other corpora, and the known limits.

## Documentation

- [Installation](docs/installation.md)
- [Use](docs/usage.md): commands, options, Python, large files and clusters
- [Rules](docs/rules.md): what is replaced and what stays in the text
- [Method](docs/method.md): how yanma finds names
- [Accuracy, speed and limits](docs/accuracy.md)
- [Online demo and offline demo](docs/demo.md)
- [New dictionary and new weights](docs/training.md): how to adapt yanma to other texts
- [Development](docs/development.md): tests and releases
- [Licenses of the data](docs/licenses.md)
- [Changes](CHANGELOG.md)

## Questions and errors

Please open an [issue](https://github.com/ptaszynski/yanma/issues) when you find an error. Issues are public, so please use invented names in your examples.

## Citation

If you use yanma in your research, please cite the version that you used:

> Ptaszynski, M. (2027). yanma: finding and masking personal names in Japanese text (version 1.0.1). Zenodo. https://doi.org/10.5281/zenodo.25857536

Each version has its own DOI on Zenodo. The DOI [10.5281/zenodo.25857535](https://doi.org/10.5281/zenodo.25857535) stands for all versions and leads to the newest one. The button "Cite this repository" on GitHub shows the citation in the formats APA and BibTeX. The data of this citation come from [CITATION.cff](CITATION.cff).

## Author and license

yanma was made by Michal Ptaszynski with the help of Claude (Anthropic).

The program is under the [BSD 3-Clause license](LICENSE). The dictionary and the lists of names contain data from the Japanese Wikipedia, SudachiDict and other sources. They are under CC BY-SA 4.0 and the licenses that are listed in [docs/licenses.md](docs/licenses.md).

ヤンマ (*yanma*) is also the Japanese word for a large dragonfly.
