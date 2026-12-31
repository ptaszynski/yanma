# Installation

## What you need

- Python 3.11 or newer on Linux, macOS or Windows
- 200 MB on the disk for the dictionary
- about 500 MB of memory for each process that masks a large file, and 150 MB for a short text

A graphics card is not needed. The command `python --version` shows the version of Python.

## Installation with pip

```
python -m pip install https://github.com/ptaszynski/yanma/releases/download/v1.0.0/yanma-1.0.0-py3-none-any.whl
```

On macOS and Linux, the command is often `python3` in place of `python`. pip also installs the packages numpy and fugashi. fugashi contains MeCab, so you do not have to install MeCab.

If pip answers `externally-managed-environment`, or if you want to separate yanma from your other packages, make an environment for yanma first:

```
python3 -m venv yanma-env
source yanma-env/bin/activate
python -m pip install https://github.com/ptaszynski/yanma/releases/download/v1.0.0/yanma-1.0.0-py3-none-any.whl
```

On Windows, the second line is `yanma-env\Scripts\activate`. Activate the environment again in every new terminal before you use yanma.

The command `yanma info` shows the versions of all parts and the folder of the dictionary.

## The dictionary

When you use yanma for the first time, it downloads its dictionary (47 MB) from the [releases](https://github.com/ptaszynski/yanma/releases) of this repository. yanma compares the files with their checksums and stores them in a folder of your user account:

| System | Folder |
|---|---|
| Linux | `~/.local/share/yanma` (or `yanma` in `$XDG_DATA_HOME`) |
| macOS | `~/Library/Application Support/yanma` |
| Windows | `%LOCALAPPDATA%\yanma` |

This download is the only time when yanma uses the network. To download the dictionary at a time of your choice, use the command `yanma download`.

### A computer without a network connection

On another computer with the same system and the same version of Python, download these files:

- the package `yanma-1.0.0-py3-none-any.whl` and the dictionary `yanma-dictionary-1.0.0.tar.xz` from the [releases](https://github.com/ptaszynski/yanma/releases)
- the packages numpy and fugashi with the command `python -m pip download numpy fugashi`

Copy all files to the computer without a network connection, and use these commands in the folder with the files:

```
python -m pip install --no-index --find-links . yanma
yanma download --from yanma-dictionary-1.0.0.tar.xz
```

### Another folder

With the command `yanma download --to FOLDER`, you can store the dictionary in a folder of your choice, for example in a shared folder of a cluster. To use this folder, set the environment variable `YANMA_DICTIONARY` or add the option `--dictionary FOLDER`.

## Python 3.15 and other cases without fugashi

In December 2026, the package fugashi existed for Python 3.9 to 3.14 on Linux and macOS (x86-64 and ARM) and on Windows (x86-64). For Python 3.15 and newer, pip therefore installs yanma without fugashi. You have two choices:

- Use Python 3.14 or older for yanma.
- Install MeCab. yanma then uses this MeCab with the dictionary of yanma. On macOS, the command is `brew install mecab`. On Debian and Ubuntu, it is `sudo apt install libmecab2`.

The package mecab-python3 can be used in place of fugashi. All three ways lead to the same results.

## Installation without names

The types `URL`, `EMAIL`, `TEL` and `BANK_ACCOUNT` are found with rules that need only Python. The following commands install yanma without other packages and mask only these four types:

```
python -m pip install --no-deps https://github.com/ptaszynski/yanma/releases/download/v1.0.0/yanma-1.0.0-py3-none-any.whl
yanma text --no-names "電話は090-0000-0000です。"
```

## Removing yanma

Delete the folder of the dictionary (see the table above) and use `python -m pip uninstall yanma`.
