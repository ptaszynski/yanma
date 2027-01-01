# Development

## Folders

| Folder | Content |
|---|---|
| `src/yanma` | the Python package |
| `src/yanma/data` | the list of public persons and the list of towns |
| `src/yanma/page` | the page of both demos |
| `demo` | the program of the online demo in JavaScript, and the script that builds the page |
| `training` | the scripts for the dictionary, the weights and the lists |
| `tests` | the tests |
| `docs` | the documentation |

The most important modules of the package are:

| Module | Content |
|---|---|
| `contacts.py` | the first step: web addresses, e-mail addresses, telephone numbers and bank accounts |
| `finder.py` | words, features and probabilities (MeCab and the CRF) |
| `names.py` | the second step: names, the lines nearby and the choice of the placeholder |
| `addresses.py` | postal addresses |
| `masker.py` | the class `Masker`, which combines both steps |
| `files.py` | files of any size with more than one process |
| `dictionary.py` | the download of the dictionary |
| `server.py` | the offline demo |
| `cli.py` | the command `yanma` |

## Tests

```
git clone https://github.com/ptaszynski/yanma.git
cd yanma
python -m pip install -e ".[training]"
python -m unittest discover -s tests
```

Most tests use a small dictionary that the tests build themselves. The following tests need more:

- The tests of the online demo need [Node.js](https://nodejs.org/) 20 or newer.
- One test of the online demo and the tests of the examples in the documentation need the complete dictionary. They use the folder in the variable `YANMA_DICTIONARY` or the dictionary that `yanma download` has stored.

A test is skipped if one of these parts is missing. All examples in the tests are invented. Please do not add sentences from real texts.

GitHub runs all tests after each change on Linux, macOS and Windows with Python 3.11 to 3.15 (see `.github/workflows/tests.yml`).

## Changing the rules

When you change a regular expression or a list in the Python modules, the online demo uses the change after the next build. When you change the program itself, for example the order of two rules, please make the same change in `demo/engine`. The test `tests/test_demo.py` shows the differences between both versions.

The rules in `contacts.py` and `addresses.py` read only the lines that match the pattern `CAND_RE` of the same module. When you add a form to a rule, please add it to this pattern as well. Also add the form to the function that writes random lines for the tests (`random_line` in `tests/test_contacts.py` or `random_address` in `tests/test_names.py`). The tests then show whether the pattern matches all lines that the rules change.

## Releases

1. Change the number of the version in `src/yanma/__init__.py`. Change the version and the date in `CITATION.cff` as well, and describe the changes in `CHANGELOG.md`.
2. If the dictionary or the weights have changed, change `VERSION` and the checksums `FILES` in `src/yanma/dictionary.py` as well. The version of the dictionary is the number of the first release with this dictionary.
3. Open the workflow [Release](https://github.com/ptaszynski/yanma/actions/workflows/release.yml) and press "Run workflow". This workflow builds the dictionary from its sources, compares it with the checksums, and runs all tests. Then it publishes the package on [PyPI](https://pypi.org/project/yanma/). After that, it publishes the release on GitHub and adds a tag with the number of the version, for example `v1.0.1`. A new dictionary is a part of the release on GitHub. PyPI accepts every version only once, so a correction needs a new number. For a trial without a release, remove the mark at "Publish the release".
4. Zenodo archives each release on GitHub and assigns a DOI to the new version. After the release, change the version and the DOI of the citation in `README.md` and `README.ja.md`. The DOI in `CITATION.cff` stands for all versions, so it stays the same.
5. The workflow `demo.yml` builds the online demo after each change of the branch `main`, tests it in three browsers and publishes it.
