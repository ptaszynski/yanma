#!/bin/sh
# Writes the complete dictionary into the folder "dictionary". It comes from the
# release or, when the release does not exist yet, from the sources.
set -eu
version=$(python -c "from yanma import dictionary; print(dictionary.VERSION)")
if gh release download "v$version" --pattern "yanma-dictionary-$version.tar.xz" --dir download; then
    yanma download --from "download/yanma-dictionary-$version.tar.xz" --to dictionary
else
    python training/names_dictionary.py fetch sources
    python training/names_dictionary.py build sources dictionary --persons training/persons.tsv.gz
    cp training/weights.npz dictionary/
fi
python -c "from yanma import dictionary; dictionary.check('dictionary')"
