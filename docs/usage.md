# Use

- [Commands](#commands)
- [Options](#options)
- [Files](#files)
- [Texts from different writers and lines in random order](#texts-from-different-writers-and-lines-in-random-order)
- [Large files on a cluster](#large-files-on-a-cluster)
- [Python](#python)

## Commands

| Command | What it does |
|---|---|
| `yanma text "TEXT"` | Masks a short text. Without `"TEXT"`, it reads the standard input. |
| `yanma file IN --out OUT` | Masks a file of any size |
| `yanma demo` | Opens the demo page on your computer (see [demo.md](demo.md)) |
| `yanma join OUT` | Combines the parts of a file that were made with `--part` |
| `yanma download` | Downloads the dictionary (see [installation.md](installation.md)) |
| `yanma info` | Shows the versions and the folder of the dictionary |

Each command describes its options with `--help`. If the terminal does not find the command `yanma`, use `python -m yanma` in its place.

With the option `--list`, the command `yanma text` also shows each passage that was replaced: its first position, the position after its last character, its type, the [reason](rules.md) and the passage itself.

```
$ yanma text --list "昨日は田中さんと遊んだ。"
昨日は[[PERSON]]さんと遊んだ。
3	5	PERSON	found	田中
```

## Options

The commands `text`, `file` and `demo` have the following options.

| Option | Meaning |
|---|---|
| `--keep TYPE` | This type stays in the text, for example `--keep PUBLIC_PERSON`. The option can be repeated. The types are `PERSON`, `PUBLIC_PERSON`, `USER`, `ADDRESS`, `URL`, `EMAIL`, `TEL` and `BANK_ACCOUNT`. |
| `--placeholder TEXT` | The text in place of a passage. The type replaces `{}`. The usual form is `[[{}]]`. |
| `--no-names` | Masks only web addresses, e-mail addresses, telephone numbers and bank accounts. In this case, yanma works without the dictionary and without other packages. |
| `--no-contacts` | Masks only names, account names and postal addresses |
| `--cut P` | The smallest probability of a name. The usual value is 0.25, or 0.4 for a text with fewer than 300 lines. With a smaller value, yanma finds more names and replaces more words that are not names. |
| `--near 0` | Does not compare a name with the lines nearby (see [below](#texts-from-different-writers-and-lines-in-random-order)) |
| `--low P` | The smallest probability of a passage that is compared with the lines nearby. The usual value is 0.03. |
| `--dictionary FOLDER` | Another folder with a dictionary and weights |
| `--persons FILE`, `--places FILE` | Other lists of public persons and of towns, in the format of the files in `src/yanma/data` |

Examples:

```
yanma text --placeholder "<{}>" "昨日は田中さんと遊んだ。"
yanma text --keep PUBLIC_PERSON "田中さんに織田信長の本を借りた。"
```

The results are `昨日は<PERSON>さんと遊んだ。` and `[[PERSON]]さんに織田信長の本を借りた。`

## Files

```
yanma file blog.txt --out masked.txt --log log.json --list list.tsv
```

The input is a text in UTF-8 with one sentence or one paragraph in every line. The output has the same lines in the same order. The lines can end with `\n` or, as in many files from Windows, with `\r\n`. Files with the endings `.gz`, `.bz2` and `.xz` are unpacked and packed automatically. The sign `-` stands for the standard input and the standard output.

| Option | Meaning |
|---|---|
| `--log FILE` | Writes a JSON file with the settings, the checksums of all files, and the number of passages of each type and reason. The log does not contain any text of the input. |
| `--list FILE` | Writes a table of all passages that were replaced, with the line, the positions, the type, the reason and the passage. This table contains the names, so please store it as carefully as the original text. |
| `--workers N` | The number of processes. The usual number is one less than the number of processors, but at most 8. The output is the same for every number of processes. |
| `--piece-mb MB` | The size of the pieces that a process works on (usual: 4). yanma compares a name with other lines only inside of one piece, so another size can change the result for a few names. |

The placeholders of an earlier run stay unchanged, so you can use a masked file as the input again. Bytes that are not valid UTF-8 stay unchanged as well. The log contains the number of such bytes.

If you want to analyze the masked text with another program, such as a parser, run this program on the masked text. The result of a parser for the original text contains the names again.

## Texts from different writers and lines in random order

In a text with at least 300 lines, yanma compares each possible name with the same name in the 300 lines before and after it. This comparison was developed for blogs, in which neighboring lines come from the same writer. It has two consequences:

- Mask a file before you change the order of its lines.
- Use the option `--near 0` when neighboring lines come from different writers, for example in a file with single sentences in random order or with single short messages of many persons.

With `--near 0`, only the conditional random field decides. The [accuracy](accuracy.md) is then slightly lower than for whole blogs. The same applies to a text with fewer than 300 lines.

## Large files on a cluster

The jobs of a cluster can divide one large file among them. Each job reads the whole file, but masks only its own blocks of 256 MB. With the option `--part I/N`, yanma masks part number `I` of `N` parts. The first part has the number 0.

The following example for Slurm uses 4 jobs with 16 processors each:

```bash
#!/bin/bash
#SBATCH --job-name=yanma
#SBATCH --array=0-3
#SBATCH --cpus-per-task=16
#SBATCH --mem=24G
#SBATCH --time=02:00:00

yanma file corpus.txt.gz --out masked.txt.gz \
    --part "$SLURM_ARRAY_TASK_ID/4" --workers "$SLURM_CPUS_PER_TASK"
```

Download the dictionary with `yanma download` before you start the jobs. After all jobs are finished, put the blocks together:

```
yanma join masked.txt.gz --log log.json
```

The command `join` checks that all blocks are there, that they are not damaged, and that they were made from the same file with the same settings. If a job stopped early, start the jobs again. Finished blocks are not made again. After `join`, you can delete the folder `masked.txt.gz.parts`.

## Python

The function `yanma.mask` returns the masked text. The function `yanma.spans` returns the passages. Both functions use the usual options.

```python
>>> import yanma
>>> text = "昨日は田中さんと渋谷で映画を見た。電話は090-0000-0000です。"
>>> yanma.mask(text)
'昨日は[[PERSON]]さんと渋谷で映画を見た。電話は[[TEL]]です。'
>>> for s in yanma.spans(text):
...     print(s.type, text[s.start:s.end])
PERSON 田中
TEL 090-0000-0000
```

The class `yanma.Masker` has all options. Make one object and use it for all texts, because it loads the dictionary.

```python
>>> masker = yanma.Masker(keep=["PUBLIC_PERSON"], placeholder="<{}>")
>>> masker.mask("田中さんに織田信長の本を借りた。")
'<PERSON>さんに織田信長の本を借りた。'
```

| Argument of `Masker` | Option of the command |
|---|---|
| `names=False` | `--no-names` |
| `contacts=False` | `--no-contacts` |
| `keep=[...]` | `--keep` |
| `placeholder="..."` | `--placeholder` |
| `cut`, `near`, `low` | `--cut`, `--near`, `--low` |
| `dictionary`, `persons`, `places` | `--dictionary`, `--persons`, `--places` |

A `Masker` has these methods:

- `mask(text)` returns the masked text.
- `spans(text)` returns a list of passages. A `Span` has the attributes `start`, `end`, `type` and `reason`.
- `replace(text, spans)` replaces only the passages in `spans`, for example after a person has checked the list.
- `words(text)` returns the words into which MeCab divided the text. A `Word` has the attributes `start`, `end`, `kind` (its [class](method.md#classes-of-words)) and `probability` (the probability that it is a part of a name).

The positions count characters, as in Python strings. A text can have any number of lines.

### Numbers for names

The following function assigns the same number to all places with the same name, so that a reader can see which sentences mention the same person:

```python
>>> def numbered(text):
...     numbers, out, pos = {}, [], 0
...     for s in yanma.spans(text):
...         key = s.type, text[s.start:s.end]
...         n = numbers.setdefault(key, len(numbers) + 1)
...         out += text[pos:s.start], f"[[{s.type}_{n}]]"
...         pos = s.end
...     return "".join(out) + text[pos:]
>>> numbered("田中さんと佐藤さんが来た。田中さんは先に帰った。")
'[[PERSON_1]]さんと[[PERSON_2]]さんが来た。[[PERSON_1]]さんは先に帰った。'
```

### Files in Python

The function `yanma.files.mask_file(path, out, log=None, passages=None, workers=None, **options)` masks a file like the command `yanma file` and returns the content of the log. On Windows and macOS, a script that uses more than one process needs the line `if __name__ == "__main__":` before its first command.
