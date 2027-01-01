# Licenses of the data

The program is under the [BSD 3-Clause license](../LICENSE). This includes the Python package, the demo page, and the scripts for the training and the tests. The data files contain data from other sources. The following table lists these sources with their licenses.

The files `sys.dic`, `matrix.bin`, `char.bin`, `unk.dic` and `weights.npz` belong to the dictionary that yanma downloads (`yanma-dictionary-1.0.0.tar.xz` in the [release 1.0.0](https://github.com/ptaszynski/yanma/releases/tag/v1.0.0)). The online demo contains the same data in another form.

| File | Source | License of the source |
|---|---|---|
| `sys.dic`, `words.tsv.gz` | words of [SudachiDict](https://github.com/WorksApplications/SudachiDict) (`small_lex.csv` and `core_lex.csv`, edition 20261015) | Apache License 2.0. The words contain a part of UniDic and a part of NEologd, see below. |
| | names of persons from the Japanese Wikipedia (`training/persons.tsv.gz`) | CC BY-SA 4.0 |
| `matrix.bin`, `training/names_contexts.npz` | costs of neighboring words of SudachiDict (`matrix.def`), which are a part of UniDic | BSD 3-Clause, see below |
| `char.bin`, `unk.dic` | kinds of characters and unknown words of Sudachi (`char.def`, `unk.def`) | Apache License 2.0 |
| `weights.npz` | computed with `training/names_train.py` from labeled sentences of blogs. The file does not contain any sentences. | made for yanma |
| `training/persons.tsv.gz` | titles and sort keys of articles about persons, and titles of redirects, from the [Japanese Wikipedia](https://ja.wikipedia.org) | CC BY-SA 4.0 |
| `src/yanma/data/public_persons.txt.gz` | titles of articles and redirects from the Japanese Wikipedia | CC BY-SA 4.0 |
| | [hourly page views](https://dumps.wikimedia.org/other/pagecounts-raw/) of the Wikimedia Foundation | CC0 1.0 |
| | Japanese names of persons in [Wikidata](https://www.wikidata.org) | CC0 1.0 |
| | [japanese-personal-name-dataset](https://github.com/shuheilocale/japanese-personal-name-dataset), used to leave out ordinary names | MIT, see below |
| `src/yanma/data/places.txt.gz` | postal code data of Japan Post, from the Python package [posuto](https://github.com/polm/posuto) | Japan Post does not claim a copyright for these data. The package is under the MIT license. |

The files that were made from the Japanese Wikipedia (`training/persons.tsv.gz`, `src/yanma/data/public_persons.txt.gz`, `sys.dic` and `words.tsv.gz`) are distributed under the license [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). If you change and publish these files, please use the same license and mention yanma and the Japanese Wikipedia as the sources. The authors of the articles are listed in the version history of each article.

## SudachiDict

Copyright (c) 2017-2023 Works Applications Co., Ltd. Licensed under the Apache License, Version 2.0. A copy of the license is in the file [Apache-2.0.txt](Apache-2.0.txt) and at http://www.apache.org/licenses/LICENSE-2.0.

We changed the words, their costs and the table of costs for yanma. The grammatical information was replaced by a number, all letters were changed to the same form, and the table was made smaller. The file `LEGAL` of SudachiDict contains the following notices for its parts.

### UniDic

```
Copyright (c) 2011-2013, The UniDic Consortium
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

 * Redistributions of source code must retain the above copyright
   notice, this list of conditions and the following disclaimer.

 * Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the
   distribution.

 * Neither the name of the UniDic Consortium nor the names of its
   contributors may be used to endorse or promote products derived
   from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### NEologd

`core_lex.csv` contains a part of mecab-unidic-NEologd, https://github.com/neologd/mecab-unidic-neologd, Copyright (C) 2015-2019 Toshinori Sato (@overlast), licensed under the Apache License, Version 2.0. According to its notice, NEologd was made with the following sources:

- the list of keywords of Hatena (http://hatenacorp.jp/information/outline)
- the postal code data of Japan Post
- the list of Japanese station names by Snafkin (http://www5a.biglobe.ne.jp/~harako/data/station.htm)
- the names of persons published by Taku Kudo (http://chasen.org/~taku/software/misc/personal_name.zip)
- documents from the web

The original notice in Japanese is in the file `LEGAL` of SudachiDict.

## japanese-personal-name-dataset

https://github.com/shuheilocale/japanese-personal-name-dataset

```
MIT License

Copyright (c) 2022 shuheilocale

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Programs

yanma uses numpy (BSD 3-Clause) and MeCab. MeCab was made by Taku Kudo and Nippon Telegraph and Telephone Corporation. It can be used under the BSD license, the LGPL or the GPL. yanma uses MeCab through the Python package fugashi (MIT and BSD 3-Clause) or mecab-python3 (BSD). The training uses CRFsuite (BSD 3-Clause) through the Python package python-crfsuite (MIT), and scipy (BSD 3-Clause). These programs are not part of this repository.
