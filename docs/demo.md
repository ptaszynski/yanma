# Online demo and offline demo

yanma has a demo page in English and Japanese. The online demo runs on GitHub and does not need any installation. The offline demo runs on your own computer after the installation.

| | Online demo | Offline demo |
|---|---|---|
| Address | <https://ptaszynski.github.io/yanma/> | command `yanma demo` |
| Text | one sentence of up to 1,000 characters | any length, also whole files |
| The same name in the lines nearby | not used | used for texts with at least 300 lines |
| Where the text is processed | in your browser | on your computer, by the installed program |

Both demos show the masked text and a list of all passages that were found, with their types and [reasons](rules.md). For a short text, the section "How the program read the text" also shows the words, their [classes](method.md#classes-of-words), and the probability that a word is a part of a name. You can select the types that are replaced.

## Online demo

The page works in Chrome, Edge, Firefox and Safari from 2023 or later, also on a phone. If you enter more than one sentence, the page uses only the first one.

Your text stays in the browser. The page loads the program (2.8 MB) and the parts of the dictionary that the sentence needs. Each part contains about 500 words. GitHub can see which parts were loaded, so please use the offline demo for confidential texts. The page does not load anything from other servers, does not use cookies and does not count its visitors.

## Offline demo

```
yanma demo
```

This command opens the page in your browser. The page is available only on your own computer, at the address `http://127.0.0.1:8017/`. The demo stops when you press Ctrl+C in the terminal.

With the button "Open a file", you can mask a whole file with one sentence or one paragraph in every line. The page shows the first 200 lines, while the download contains the complete file. The program deletes its copies of the files when it stops.

| Option | Meaning |
|---|---|
| `--port N` | Another port. If the usual port 8017 is in use, yanma uses a free port. |
| `--no-browser` | Shows the address of the page, but does not open the browser |
| `--workers N` | The number of processes for files |

The [options](usage.md#options) of `yanma text` can also be used here, such as `--keep`, `--cut` and `--dictionary`.

To use a demo that runs on another computer, connect to that computer with `ssh -L 8017:127.0.0.1:8017 COMPUTER`, start `yanma demo --no-browser` there, and open the address `http://127.0.0.1:8017/` in your own browser.

## How the online demo works

GitHub Pages provides only files and cannot run Python. For this reason, the program for the page was written a second time in JavaScript (folder `demo/engine`). The regular expressions and the lists come from the Python modules. They are converted by `demo/build.py`, so both versions use the same rules. The dictionary is divided into about 4,200 small files.

The test `tests/test_demo.py` compares both versions. For each line, the passages, the types and the reasons have to be the same. In our tests with more than 60,000 constructed lines, we did not find any difference in the final version.

You can build the page yourself. The first command writes the page to the folder `site` (40 MB). The second command shows it at `http://localhost:8000/`:

```
python demo/build.py site
python -m http.server 8000 --directory site
```

To build the page with another dictionary and its weights, use the option `--dictionary FOLDER`.
