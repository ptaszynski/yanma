"""The folder with the dictionary for MeCab and the weights.

The dictionary is too large for the package. It belongs to the releases on
GitHub and is downloaded once, into a folder of the user.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tarfile
import tempfile

VERSION = "1.0.0"           # of the dictionary, not of the package
NAME = "yanma-dictionary-%s" % VERSION
URL = "https://github.com/ptaszynski/yanma/releases/download/v%s/%s.tar.xz" \
    % (VERSION, NAME)
FILES = {                   # with their checksums (sha256)
    "sys.dic":
    "6600c29575f1b79c054295edc36265a22b62d62419fbd503b05b2b0007c7fc45",
    "matrix.bin":
    "e2ed22418d3e39ad17ffb6f90281cd8f616a27c6677c3f2519ee4fb1f887bc61",
    "char.bin":
    "6dcf86f18ef676b48cb6954cf012c0eb04eed5a4d87cfdaa8c97d0192930ef79",
    "unk.dic":
    "e3ee81d0c6017e12c2a1b65c80b3322965ce3c11b286dbddab193780839359c6",
    "dicrc":
    "c800b5925c1962f29d5a529a6ecbf13278aab8c3cbba66b85153b15fe55895b5",
    "weights.npz":
    "3ebd18f14da8ab2d438de28087579206d35ee46f30484b552c8f6620f5af01a9",
    "about.json":
    "1e1af54712b3867e2145250fe409e122b7b483536ce27d7396cb0dc7b62f1b2f"}
LICENSES = "licenses.md", "Apache-2.0.txt"      # for the reader, not checked
MB = 1e6


def home():
    """The folder for the data of this program."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or \
            os.path.expanduser("~/.local/share")
    return os.path.join(base, "yanma")


def complete(path):
    return all(os.path.exists(os.path.join(path, x)) for x in FILES)


def folder(path=None):
    """The folder with the dictionary: `path`, the folder in the variable
    YANMA_DICTIONARY, or the folder of the user. In the last case, a missing
    dictionary is downloaded."""
    path = path or os.environ.get("YANMA_DICTIONARY")
    if path:
        if not complete(path):
            raise FileNotFoundError(
                "%s is not a complete dictionary. It needs these files: %s"
                % (path, ", ".join(FILES)))
        return path
    path = os.path.join(home(), NAME)
    if not complete(path):
        download()
    return path


def say(text, end="\n"):
    print(text, end=end, file=sys.stderr, flush=True)


def download(archive=None, to=None, force=False):
    """Downloads the dictionary and unpacks it. `archive` is a file that was
    downloaded before. Returns the folder."""
    to = to or os.path.join(home(), NAME)
    if complete(to) and not force:
        return to
    parent = os.path.dirname(os.path.abspath(to))
    os.makedirs(parent, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".yanma-") as tmp:
        if archive is None:
            archive = os.path.join(tmp, NAME + ".tar.xz")
            _fetch(URL, archive)
        say("Unpacking the dictionary (180 MB)")
        new = os.path.join(tmp, "new")
        os.makedirs(new)
        _unpack(archive, new)
        check(new)
        if os.path.exists(to):
            shutil.rmtree(to)
        os.replace(new, to)
    say("The dictionary is in " + to)
    return to


def check(path):
    """Raises an error when the files are not those of this version."""
    for name, sha in FILES.items():
        try:
            same = _sha256(os.path.join(path, name)) == sha
        except FileNotFoundError:
            raise ValueError("%s is missing in the dictionary" % name) \
                from None
        if not same:
            raise ValueError("%s in the dictionary is damaged or belongs to "
                             "another version" % name)


def _fetch(url, path):
    import urllib.error
    import urllib.request
    say("Downloading the dictionary (47 MB, only once) from\n" + url)
    request = urllib.request.Request(url, headers={"User-Agent": "yanma"})
    try:
        with urllib.request.urlopen(request, timeout=60) as r, \
                open(path, "wb") as f:
            size, done = int(r.headers.get("Content-Length") or 0), 0
            for buf in iter(lambda: r.read(1 << 20), b""):
                f.write(buf)
                done += len(buf)
                if sys.stderr.isatty():
                    say("\r%.0f of %.0f MB" % (done / MB, size / MB), "")
            if sys.stderr.isatty():
                say("")
    except urllib.error.URLError as e:
        raise RuntimeError(
            "The dictionary could not be downloaded (%s).\nDownload this file "
            "in a browser:\n  %s\nand give it to the program:\n  "
            "yanma download --from FILE" % (e, url)) from e


def _unpack(archive, to):
    """Only the known files, each as an ordinary file of the folder."""
    with tarfile.open(archive, "r:*") as t:
        for x in t:
            name = os.path.basename(x.name)
            if x.isfile() and (name in FILES or name in LICENSES):
                with t.extractfile(x) as f, \
                        open(os.path.join(to, name), "wb") as g:
                    shutil.copyfileobj(f, g, 1 << 20)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for buf in iter(lambda: f.read(1 << 24), b""):
            h.update(buf)
    return h.hexdigest()


def about(path, persons=None, places=None):
    """The checksums of the files that decide about the names."""
    data = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    files = {x: os.path.join(path, x)
             for x in ("sys.dic", "matrix.bin", "weights.npz")}
    files["public_persons"] = persons or \
        os.path.join(data, "public_persons.txt.gz")
    files["places"] = places or os.path.join(data, "places.txt.gz")
    return {k: _sha256(v) for k, v in files.items()}
