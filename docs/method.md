# Method

yanma masks a text in two steps. The first step finds web addresses, e-mail addresses, telephone numbers and bank accounts with regular expressions, which are listed in [rules.md](rules.md). This document describes the second step, which finds names of persons. The second step does not use a neural network, so it runs on every ordinary computer.

1. [Words](#1-words)
2. [Probabilities](#2-probabilities)
3. [Features from texts without labels](#3-features-from-texts-without-labels)
4. [The same name in the lines nearby](#4-the-same-name-in-the-lines-nearby)
5. [Rules](#5-rules)

## 1. Words

yanma divides a text into words with MeCab (Kudo et al. 2004) and a dictionary that was made for this task. Most words of the dictionary come from the open sources of SudachiDict (Takaoka et al. 2018), which contain 88,800 different family names and 112,000 different first names. We added three groups of words:

- 577,000 full names from the Japanese Wikipedia. They are the titles of its 447,000 articles about persons and the titles of the pages that lead to these articles. The names were also added in the forms that bloggers use, such as マイケルジャクソン without the dot.
- 164,000 family names and first names that SudachiDict does not contain. A part of them are names of the same persons. The other part are readings of names in hiragana, katakana and Latin letters, such as りこ, リコ and riko for 莉子.
- 34 words that often follow a name in blogs, such as っち in まみっち, ねーさん in まみねーさん and ちゃんち in まみちゃんち. Without these words, MeCab divides such names in the wrong place.

MeCab selects the sequence of words with the lowest sum of costs. The cost of a full name is a little lower than the cost of its parts, so a known full name stays together.

Before MeCab reads the text, yanma changes all letters to the same form. Full-width letters become narrow, half-width katakana become wide, and capital letters become small. Every character is replaced by exactly one character, so the position of each word in the original text is known.

### Classes of words

In this dictionary, each word has a number in place of the usual grammatical information. The file `words.tsv.gz` in the [release 1.0.0](https://github.com/ptaszynski/yanma/releases/tag/v1.0.0) is a table of these numbers. For each number, the table shows the word, its class, all classes that the word can have, and how many persons in the Japanese Wikipedia have this family name or first name.

| Class | Words |
|---|---|
| `S`, `M` | family names, first names |
| `P`, `K` | full names of persons, other names of persons |
| `N` | names from a corpus (the public dictionary does not contain this class) |
| `G`, `O` | places, other proper nouns |
| `C`, `D` | other nouns, pronouns |
| `V`, `A` | verbs, adjectives |
| `R`, `I` | adverbs, conjunctions and similar words, interjections |
| `J` | particles and auxiliary verbs |
| `p`, `s` | prefixes, suffixes such as さん |
| `n`, `y` | numbers, signs and spaces |
| `UC`, `UK`, `UO` and others | words that are not in the dictionary, with a class that MeCab chose from their characters |

## 2. Probabilities

A linear-chain conditional random field (CRF, Lafferty et al. 2001) computes for each word the probability that the word begins or continues a name. MeCab itself uses the same statistical method. The CRF adds the weights of all features of a word. Examples of features are:

- The next word is さん.
- The word is a family name in the dictionary.
- The word is written in katakana.
- The word before it is a particle.

The features describe the word itself, the two words before it, the two words after it, and pairs of neighboring words. The CRF also considers the decisions about the neighboring words.

We computed the weights with CRFsuite (Okazaki 2007) from 14,400 sentences with 8,616 labeled names. The sentences come from YACIS, a corpus of Japanese blogs from 2009 (Ptaszynski et al. 2012, 2014). The labels were made by Claude, a large language model of Anthropic, which read every sentence and followed the rules in [NAME_GUIDELINES.md](../training/NAME_GUIDELINES.md). The labeled sentences are not public.

We added three groups of sentences to the training, so that the weights depend less on the names in the labeled sentences:

1. Every sentence with a name was used a second time with other names from the dictionary.
2. Writers of blogs often mention their own name in greetings and signatures, such as こんばんは。まみです。 or by まみ. We constructed 500 such sentences with a name from the dictionary, and 500 sentences with another word in place of the name.
3. With the first weights, we searched for names in 939,000 lines without labels. We then added 12,000 of these lines to the training (self-training, Yarowsky 1995). For each passage in them, the first weights had computed a probability of at least 0.7 or at most 0.12.

## 3. Features from texts without labels

Some features come from a random sample of 1% of the sentences of YACIS without labels. They were computed once for every word of the dictionary, so they do not cost time when yanma runs.

### Forms of address

We counted how often each word stands directly before さん, ちゃん, くん, 様 and similar words, compared with all its occurrences. For example, まみ often stands before ちゃん, while バレンタイン rarely does. We also measured whether the words before and after a word are typical neighbors of names.

### Groups of similar words

Words that stand between the same words often have a similar meaning. We counted the neighbors of each word and divided the words into 64, 256 and 1,024 groups with similar neighbors (singular value decomposition and k-means). A word that does not occur in the labeled sentences is then treated like the other words of its groups.

## 4. The same name in the lines nearby

A nickname that is unclear in one line is often clear in another line of the same blog, for example when さん follows it there. For this reason, a small logistic regression with 12 values decides about each passage with a probability of at least 0.03. One of the values is the probability of the passage itself. Others are the highest and the mean probability of the same name in the 300 lines before and after it, and the number of places where a form of address follows the name.

yanma replaces a passage if the regression computes a probability of at least 0.25. A missed name is worse than a wrong replacement. We therefore chose the smallest limit for which the F1 is at most 0.01 below the best F1.

yanma compares the lines only in texts with at least 300 lines. The regression was trained on blogs, in which the lines nearby contain about 100 names. In a short text with few names, the regression would therefore count the small number of names as a sign against every name. In such a text, the CRF decides alone, with the limit 0.4.

## 5. Rules

The rules in `names.py` choose the placeholder and correct some of the results:

- A name with a title of office such as 首相 directly after it counts as public.
- A municipality or a station such as 松山市 or 大塚駅 is not a person.
- A form of address at the end of a passage stays in the text.
- A word in katakana is replaced as a whole.

The lists for public persons, accounts and postal addresses are described in [rules.md](rules.md).

## What each part contributes

The table shows the accuracy for the labeled training sentences. We divided the sentences into five parts and searched for the names of each part with weights from the other four parts. Many of the training sentences are difficult cases that were chosen on purpose, so the values are lower than those for random sentences in [accuracy.md](accuracy.md). In these tests, the dictionary also contained 806 nicknames from YACIS (see below).

| Step | Precision | Recall | F1 | Names of which no character is left |
|---|---|---|---|---|
| MeCab with IPADIC, for comparison | 24.1% | 26.6% | 25.3% | 27.2% |
| Our dictionary with fixed rules (`names_rules.py`) | 54.9% | 57.4% | 56.1% | 58.3% |
| CRF with the counts of forms of address, limit 0.4 | 75.1% | 75.3% | 75.2% | 79.0% |
| and with groups of similar words and pairs of words, limit 0.4 | 77.7% | 77.0% | 77.4% | 79.7% |
| and with the lines nearby, limit 0.3 | 80.8% | 79.7% | 80.2% | 82.7% |
| and with self-training, limit 0.3 | 80.7% | 80.3% | 80.5% | 82.9% |
| and with other names, greetings and signatures, limit 0.3 | 80.8% | 80.6% | 80.7% | 82.9% |
| **yanma** (the same with the limit 0.25) | 78.6% | 82.2% | 80.4% | 84.6% |

The other names, the greetings and the signatures hardly change these values, but they help with names that do not occur in the labeled sentences. In a test with made-up names, 91% of the full names in ordinary sentences disappeared with these additions, compared with 59% without them.

## Why yanma is fast

The weights of all features that depend only on the word itself were added in advance, so there is one row of numbers for each word of the dictionary. When yanma runs, it looks up the rows for all words of a block of text and adds them with numpy. Python handles single passages only where a name is possible.

The original dictionary of Sudachi has a table with the costs for all pairs of 5,981 contexts. We combined similar contexts into 400 groups, so the table is about 200 times smaller and fits into the fast memory of a processor. With this table, MeCab is 14% faster and has the same accuracy.

## Personal information in the files of yanma

The dictionary and the list of public persons contain names from public sources, which are listed in [licenses.md](licenses.md).

The weights do not contain any sentences. If a word of the labeled sentences is not in the dictionary, only its first one or two characters and its last one or two characters are used as features. For this reason, a longer rare name cannot be read from the weights.

The dictionary for our tests with YACIS also contained 806 nicknames that we had found in at least five different parts of the corpus. We left these nicknames out of the public dictionary, because they are names of private persons. [accuracy.md](accuracy.md) shows the results of the public version.

## References

- Kudo, T., Yamamoto, K., Matsumoto, Y. (2004). [Applying conditional random fields to Japanese morphological analysis](https://aclanthology.org/W04-3230/). EMNLP 2004, 230–237.
- Lafferty, J., McCallum, A., Pereira, F. (2001). [Conditional random fields: probabilistic models for segmenting and labeling sequence data](https://repository.upenn.edu/handle/20.500.14332/6188). ICML 2001, 282–289.
- Okazaki, N. (2007). [CRFsuite: a fast implementation of conditional random fields (CRFs)](http://www.chokkan.org/software/crfsuite/).
- Ptaszynski, M., Dybala, P., Rzepka, R., Araki, K., Momouchi, Y. (2012). YACIS: a five-billion-word corpus of Japanese blogs fully annotated with syntactic and affective information. AISB/IACAP World Congress 2012, LaCATODA 2012, 40–49.
- Ptaszynski, M., Rzepka, R., Araki, K., Momouchi, Y. (2014). [Automatically annotating a five-billion-word corpus of Japanese blogs for sentiment and affect analysis](https://doi.org/10.1016/j.csl.2013.04.010). Computer Speech & Language 28(1), 38–55.
- Takaoka, K., Hisamoto, S., Kawahara, N., Sakamoto, M., Uchida, Y., Matsumoto, Y. (2018). [Sudachi: a Japanese tokenizer for business](https://aclanthology.org/L18-1355/). LREC 2018, 2246–2249.
- Yarowsky, D. (1995). [Unsupervised word sense disambiguation rivaling supervised methods](https://aclanthology.org/P95-1026/). ACL 1995, 189–196.
