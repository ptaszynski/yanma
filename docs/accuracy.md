# Accuracy, speed and limits

- [How we measured the accuracy](#how-we-measured-the-accuracy)
- [Blogs](#blogs)
- [Other Japanese texts](#other-japanese-texts)
- [Made-up names](#made-up-names)
- [Wrong replacements](#wrong-replacements)
- [Speed](#speed)
- [Limits](#limits)

This document covers the names of persons. The rules for web addresses, e-mail addresses, telephone numbers and bank accounts are tested with the examples in `tests/test_contacts.py`.

## How we measured the accuracy

A name counts as found if yanma replaces exactly the labeled passage. Forms of address and spaces at the ends of the passage are ignored. We left names of pets, initials and unclear cases out of the scores.

- *Precision* is the share of the replaced passages that are names.
- *Recall* is the share of the names that are found.
- *F1* is the harmonic mean of precision and recall.
- The last column of each table shows the share of the names of which no character is left. This value is the most important one for the protection of persons.

The intervals (95%) come from 1,000 random samples of the test sentences with replacement. For comparison, the tables also show the results of MeCab with the dictionary IPADIC. In this case, a name is a word, or a sequence of words, that MeCab marks as the name of a person (人名).

## Blogs

The test sentences come from YACIS, a corpus of Japanese blogs from 2009. We used them only once, after all decisions about the method.

- *Random sentences:* 2,000 random sentences with 322 names.
- *Sentences with a cue:* 1,500 random sentences in which a simple method finds a possible name, such as a word before さん. They contain 908 names.

| 2,000 random sentences | Precision | Recall | F1 | Names of which no character is left |
|---|---|---|---|---|
| MeCab with IPADIC | 22.6% | 28.6% | 25.2% (20.4 to 29.8) | 28.6% (23.1 to 33.9) |
| Our dictionary with fixed rules | 45.8% | 62.4% | 52.8% (48.2 to 57.7) | 64.6% (59.3 to 69.9) |
| yanma without the lines nearby (`--near 0`) | 75.0% | 78.3% | 76.6% (72.5 to 80.6) | 81.7% (77.6 to 85.6) |
| **yanma** | 75.4% | 81.7% | **78.4%** (74.4 to 82.2) | **85.1%** (81.1 to 88.8) |

The second table is an estimate for the whole corpus from both groups of sentences. In this estimate, the sentences with and without a cue have the same share as in the corpus.

| Estimate for the corpus | Precision | Recall | F1 | Names of which no character is left |
|---|---|---|---|---|
| MeCab with IPADIC | 24.1% | 29.9% | 26.7% (24.4 to 29.0) | 30.2% (27.3 to 33.1) |
| Our dictionary with fixed rules | 51.4% | 66.4% | 57.9% (54.9 to 60.9) | 67.4% (63.9 to 70.9) |
| yanma without the lines nearby (`--near 0`) | 78.4% | 80.2% | 79.3% (76.7 to 81.6) | 82.1% (78.9 to 85.1) |
| **yanma** | 78.8% | 84.1% | **81.4%** (79.1 to 83.7) | **85.9%** (83.0 to 88.6) |

According to this estimate, about 86 of 100 names disappear completely, 4 lose a part, and 10 stay in the text. Names with a form of address are found much better than other names. Of 838 names with a form of address, 92% are found exactly. Of 392 names without a form of address, 76% are found exactly. Most names that stay in the text are nicknames.

### Labels

The labels of these sentences were made by Claude, a large language model of Anthropic, with the rules in [NAME_GUIDELINES.md](../training/NAME_GUIDELINES.md). Claude labeled the 2,000 random sentences twice. The two versions agree with an F1 of 95.7%, so the accuracy of a program cannot be measured more exactly than this.

The author of yanma then checked the labels of 500 test sentences and changed the labels of 4 sentences. These 4 sentences belong to the sentences with a cue, so the first table stays the same. In the second table, the changes are at most 0.3 percentage points. The labels before and after the check agree with an F1 of 99.0%.

### Difference from the public version

For the tests with blogs, the dictionary also contained 806 nicknames that we had found in the same corpus. We left them out of the public dictionary, because they are names of private persons. We did not repeat the test on blogs with the public dictionary. Because the public dictionary does not contain these nicknames, it can miss more nicknames than the tables show.

All results in the following sections, except for "Wrong replacements", were measured with the public version.

## Other Japanese texts

We tested the public version on four published corpora with labels for names of persons. From each corpus, we took all sentences with the name of a person and a number of other sentences. Each sentence was masked alone, so the lines nearby were not used. We had looked for errors of yanma in these sentences during the development, but we did not compute the weights from them. The authors of the corpora used their own rules for the labels, which differ from our rules in some cases.

| Corpus | Sentences (names) | Program | Precision | Recall | F1 | Names of which no character is left |
|---|---|---|---|---|---|---|
| [UD Japanese GSD](https://github.com/megagonlabs/UD_Japanese-GSD) with the labels of Megagon Labs, mostly Wikipedia | 2,872 (2,163) | MeCab with IPADIC | 61.0% | 37.9% | 46.8% | 39.7% |
| | | **yanma** | 88.9% | 67.0% | **76.4%** (74.7 to 78.1) | **68.6%** (66.4 to 70.7) |
| [KNB Corpus](https://doi.org/10.5715/jnlp.18.175), blogs of students | 360 (71) | MeCab with IPADIC | 58.3% | 59.2% | 58.7% | 60.6% |
| | | **yanma** | 73.1% | 69.0% | **71.0%** (60.9 to 80.3) | **71.8%** (61.2 to 82.0) |
| [KWDLC](https://github.com/ku-nlp/KWDLC), beginnings of web pages | 1,566 (1,010) | MeCab with IPADIC | 64.0% | 44.0% | 52.1% | 44.4% |
| | | **yanma** | 90.2% | 72.4% | **80.3%** (77.9 to 82.6) | **73.9%** (70.9 to 76.7) |
| [Data set of Stockmark](https://github.com/stockmarkteam/ner-wikipedia-dataset), Wikipedia | 3,478 (2,980) | MeCab with IPADIC | 50.2% | 36.3% | 42.1% | 38.3% |
| | | **yanma** | 85.1% | 74.6% | **79.5%** (78.1 to 80.9) | **75.7%** (73.8 to 77.4) |

These sentences were chosen because they contain names, so the precision is higher than for random sentences. The recall is lower than for blogs, because 84% to 97% of the names in these corpora do not have a form of address after them. If a form of address follows, 86% to 95% of the names disappear completely. In the three larger corpora, 39% to 46% of the names are written in katakana, like most names of foreigners. Of these names, 55% to 65% disappear completely.

## Made-up names

For this test, we put made-up names into 28 constructed sentences. The family names and first names were drawn from the persons in the Japanese Wikipedia, frequent names more often than rare names. "Rare" means a name of at most five persons. The table shows how many of 2,000 names of each kind disappear completely.

| Made-up names | before さん, ちゃん | before 姉, ママ, っち | in a sentence | greeting, signature |
|---|---|---|---|---|
| full name | 99.2% | 95.5% | 91.4% | 94.3% |
| full name, rare | 97.3% | 93.9% | 90.3% | 93.4% |
| family name | 98.4% | 87.6% | 64.8% | 79.3% |
| family name, rare | 98.6% | 92.9% | 75.3% | 87.8% |
| first name in kanji | 97.6% | 89.9% | 79.9% | 83.8% |
| first name in hiragana | 99.0% | 90.9% | 74.8% | 83.2% |
| first name in katakana | 99.2% | 85.4% | 71.2% | 77.1% |
| first name in Latin letters | 99.9% | 95.9% | 89.1% | 92.3% |

This test cannot replace the tests with labeled sentences, because the sentences are short and simple, and because wrong replacements are not counted. The names that stay most often are also ordinary words, places or names with a single character, such as 森, 金, 村上, 実, はじめ and サクラ.

This test does not need any corpus, so you can repeat it (see [training.md](training.md#testing)).

## Wrong replacements

yanma masked 1.8 million sentences of YACIS, with the 806 nicknames in the dictionary. Claude then read up to 200 random replacements of each kind. "Wrong" means that the passage does not contain the name of a person.

| Type and reason | Replacements | Read | Wrong |
|---|---|---|---|
| `PERSON`, `found` | 258,329 | 200 | 14 (7%) |
| `PERSON`, `near` | 24,078 | 200 | 51 (26%) |
| `PUBLIC_PERSON`, `list` | 32,298 | 200 | 7 (4%) |
| `PUBLIC_PERSON`, `near` | 1,212 | 200 | 23 (12%) |
| `PUBLIC_PERSON`, `office` | 624 | 200 | 3 (2%) |
| `PUBLIC_PERSON`, `part` | 280 | 200 | 3 (2%) |

Of the 200 passages with the type `PUBLIC_PERSON` and the reason `list`, another 18 (9%) belong to a private person or a pet with the same name as a public person.

## Speed

We measured the speed of the public version on a cloud computer with four cores of an Intel Xeon processor (2.1 GHz) and Python 3.13. The text had 504,836 lines with 24.3 million characters from public corpora.

| Processes | Time | Million characters per second |
|---|---|---|
| 1 | 38.5 seconds | 0.63 |
| 2 | 22.8 seconds | 1.07 |
| 4 | 11.3 seconds | 2.15 |

yanma needs about 0.5 seconds to start and about 0.5 milliseconds for a single sentence. A process needs about 150 MB of memory after the start and up to 500 MB for a large file.

## Limits

**The masked text is not anonymous.** Please read the following points before you share a masked text.

- About 10 of 100 names in blogs stay in the text, and 4 others lose only a part. The largest groups are nicknames without a form of address, unusual nicknames, and family names alone in a sentence.
- A person can also be recognized from other information, such as a job, a school, a place and a date in the same text.
- If the original text is on the web, a search for a sentence can lead to its writer.
- The same name can be replaced in one line and stay in another line.
- About 16 of 100 replaced passages in blogs do not contain the name of a person. They are, for example, fictional characters, ordinary words and shops, because shops are also called さん in Japanese (花屋さん).
- The placeholder `[[PUBLIC_PERSON]]` is chosen with a list of names. A private person with the same name also receives this placeholder. The list was made from the page views of the Japanese Wikipedia in 2009, so persons who became known later receive `[[PERSON]]`.
- Names of accounts are replaced after @. In other places, yanma treats them like nicknames, so a part of them stays.
- An initial with a form of address, such as Kさん, can stay or be replaced.
- An address without a number, or with a number in another form, stays in the text.
- The weights were computed from blogs of 2009. For other kinds of texts, please test yanma on a sample of your own data.

Before you share a masked text, we recommend that a person reads a sample of it. In the terms of use, you can also forbid attempts to identify persons and searches for sentences of the text.
