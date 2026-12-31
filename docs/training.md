# New dictionary and new weights

The folder `training` contains all scripts with which the dictionary, the weights and the lists of yanma were made. You need them if you want to change the dictionary, or if you want to compute new weights from your own texts. Everything runs on an ordinary computer with Linux or macOS. On Windows, you can build the dictionary, but the scripts for the weights need the Windows Subsystem for Linux (WSL).

- [Preparation](#preparation)
- [The dictionary](#the-dictionary)
- [Samples](#samples)
- [Labels](#labels)
- [Weights](#weights)
- [Testing](#testing)
- [Using the new weights](#using-the-new-weights)
- [Other lists](#other-lists)

The published weights were computed from labeled sentences of blogs that are not public. You can therefore build the dictionary again, but you cannot compute the same weights again.

## Preparation

Download the repository and install yanma with the packages for the training:

```
git clone https://github.com/ptaszynski/yanma.git
cd yanma
python -m pip install ".[training]"
```

The command `sample` below also needs the program MeCab with the dictionary IPADIC. On macOS, the command is `brew install mecab mecab-ipadic`. On Debian and Ubuntu, it is `sudo apt install mecab mecab-ipadic-utf8`.

The examples use a folder `work` for all new files. Each script describes its options with `--help`.

## The dictionary

The following commands download the sources of the dictionary (35 MB) and build the dictionary. The second command needs about one minute.

```
python training/names_dictionary.py fetch work/sources
python training/names_dictionary.py build work/sources work/dic --persons training/persons.tsv.gz
```

Copy the file `training/weights.npz` into the folder `work/dic` if you want to use the published weights. The files in the folder then have the same checksums as the files in the release.

You can add words of your own with the option `--extra words.tsv`. Each line of this file contains a word, a tab and the class of the word (see [method.md](method.md#classes-of-words)). A new word changes the numbers of the other words, so the published weights do not fit the changed dictionary. In this case, you have to compute new weights.

## Samples

`corpus.txt.gz` is your collection of texts in UTF-8 with one sentence in every line. If neighboring lines belong to the same writer, keep them in this order.

```
python training/names_data.py sample corpus.txt.gz --out work/samples
```

This command writes the following random samples, which do not overlap. The types `URL`, `EMAIL`, `TEL` and `BANK_ACCOUNT` are already replaced in the samples.

| File | Content |
|---|---|
| `test.jsonl` | 2,000 random sentences for the test |
| `test_cue.jsonl` | 1,500 random sentences for the test in which a simple method finds a possible name (a cue) |
| `train.jsonl` | 4,000 sentences for the training. 60% of them have a cue. |
| `subset.txt.gz` | 1% of all sentences, for the counts below |
| `blocks.txt.gz` | blocks of 200 neighboring lines, for reading |
| `sample.json` | the settings and the share of the sentences with a cue |

The sizes can be changed with the options `--test`, `--test-cue`, `--train` and `--share`. In a small corpus, a larger value for `--pool-share` is needed. This value is the share of the corpus from which the sentences are drawn (usual: 0.0002).

## Labels

The rules for the labels are described in [NAME_GUIDELINES.md](../training/NAME_GUIDELINES.md). The first command shows the sentences with their numbers. In a text file, write one line for each sentence that contains a name: the number of the sentence, a tab, and the names with their codes. Separate names with the same code by a semicolon, and different codes by a tab.

```
python training/names_data.py show work/samples/train.jsonl 0 200
```

For example, these sentences

```
0	昨日は田中さんと遊んだ。
1	今日は寒かった。
2	まみと優子と一緒に、織田信長の映画を見た。
```

have the following labels:

```
0	P 田中
2	P まみ;優子	F 織田信長
```

The next commands check the labels and combine them with the sentences:

```
python training/names_data.py check work/samples/train.jsonl labels_train.tsv
python training/names_data.py build work/samples/train.jsonl labels_train.tsv --out work/train.jsonl
```

Use the same commands for `test.jsonl` and `test_cue.jsonl`. We recommend that a second person labels a part of the sentences. The command `names_data.py compare` shows the differences between two label files. The labels can also be checked on a page in the browser with the [offline-annotator](https://github.com/ptaszynski/offline-annotator).

With twice as many labeled sentences, the F1 increased by about 0.02 in our tests.

## Weights

First, count how the words are used in your corpus, and divide the words into groups:

```
python training/names_count.py work/samples/subset.txt.gz --dic work/dic --out work/counts.tsv.gz
python training/names_groups.py work/samples/subset.txt.gz --dic work/dic --out work/groups.tsv.gz
```

With the next commands, you collect the lines around the labeled sentences and blocks of lines without labels:

```
python training/names_data.py context corpus.txt.gz work/train.jsonl --out work/context.jsonl
python training/names_data.py blocks corpus.txt.gz --far work/train.jsonl work/test.jsonl --out work/blocks.jsonl
```

The last command computes the weights and writes them to `work/dic/weights.npz`:

```
python training/names_train.py work/train.jsonl --dic work/dic --counts work/counts.tsv.gz --groups work/groups.tsv.gz --context work/context.jsonl --blocks work/blocks.jsonl --swap --introduce 500 --out work/dic/weights.npz
```

Before that, the program divides the sentences into five parts and shows the accuracy for each part with weights from the other parts. For the 14,400 sentences of yanma, the training needed 24 minutes on a MacBook Air with an M4 processor.

If neighboring lines of your corpus come from different writers, leave out the options `--context` and `--blocks`. The weights are then computed for the CRF alone.

### Nicknames

The option `--nicknames work/nicknames.tsv` of `names_count.py` writes a list of names that are not in the dictionary and often stand before a form of address. To add these names to the dictionary, build it again with `--extra work/nicknames.tsv`, and repeat the steps of this section.

**Such a list can contain the names of private persons.** Please do not publish a dictionary that was made with such a list. For this reason, the public dictionary of yanma does not contain any nicknames from our corpus.

## Testing

Take the lines around the test sentences and compute the scores:

```
python training/names_data.py context corpus.txt.gz work/test.jsonl --out work/test_context.jsonl
python training/names_score.py work/test.jsonl --dic work/dic --context work/test_context.jsonl --log work/scores.json
python training/names_score.py --table "new weights=work/scores.json"
```

The scores are defined in [accuracy.md](accuracy.md#how-we-measured-the-accuracy). Use the test sentences only after all decisions about the method. With the option `--share`, both test samples together lead to an estimate for the whole corpus.

The test with made-up names does not need any labels. Use the first command for the published version and the second command for the new weights:

```
python training/names_made_up.py --complete
python training/names_made_up.py --complete --dic work/dic
```

The script `names_check.py` masks a longer text and draws random samples of the replacements, so that a person can read them.

## Using the new weights

The folder `work/dic` contains the new dictionary with the new weights. Use it with the option `--dictionary` or with the environment variable `YANMA_DICTIONARY`:

```
yanma text --dictionary work/dic "昨日は田中さんと遊んだ。"
```

## Other lists

The list of public persons (`src/yanma/data/public_persons.txt.gz`) and the names of all persons with an article in the Japanese Wikipedia (`training/persons.tsv.gz`) were made with `public_list.py`. The list of municipalities and towns (`src/yanma/data/places.txt.gz`) was made with `places_list.py`. The descriptions at the beginning of these scripts list the source files and the commands.

For texts from other years, a new list of public persons is useful. You can choose the hours of the page views yourself. With the option `--persons FILE`, yanma uses another list.
