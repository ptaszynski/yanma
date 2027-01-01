"""The command yanma."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

from . import __version__, dictionary
from .masker import TYPES, Masker

ABOUT = """\
yanma (Yet Another Name MAsker) finds names of persons, account names, postal
addresses, web and e-mail addresses, telephone numbers and bank accounts in
Japanese text and replaces them with placeholders such as [[PERSON]].

  yanma text "昨日は田中さんと遊んだ。"
  yanma file blog.txt --out masked.txt
  yanma demo
"""
OPTIONS = ("names", "contacts", "keep", "placeholder", "dictionary",
           "persons", "places", "cut", "near", "low")


def _parser():
    ap = argparse.ArgumentParser(
        prog="yanma", description=ABOUT,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version",
                    version="yanma " + __version__)
    sub = ap.add_subparsers(dest="command", required=True, metavar="command")

    how = argparse.ArgumentParser(add_help=False)
    g = how.add_argument_group("what is replaced")
    g.add_argument("--no-names", dest="names", action="store_false",
                   help="mask only web and e-mail addresses, telephone "
                   "numbers and bank accounts. This works without the "
                   "dictionary and without numpy")
    g.add_argument("--no-contacts", dest="contacts", action="store_false",
                   help="mask only names, account names and postal "
                   "addresses")
    g.add_argument("--keep", action="append", default=[], metavar="TYPE",
                   choices=TYPES, help="a type that stays in the text, for "
                   "example PUBLIC_PERSON. The option can be repeated. Types: "
                   + ", ".join(TYPES))
    g.add_argument("--placeholder", default="[[{}]]", metavar="TEXT",
                   help="the text in place of a passage. The type replaces "
                   "{} (usual: [[{}]])")
    g = how.add_argument_group("how names are found")
    g.add_argument("--cut", type=float, metavar="P",
                   help="the smallest probability of a name (usual: 0.25, and "
                   "0.4 for a text with fewer than 300 lines). With a "
                   "smaller number, the program finds more names and makes "
                   "more mistakes")
    g.add_argument("--near", type=int, metavar="LINES",
                   help="lines before and after a line in which the same name "
                   "is searched (300, or 0 for lines in random order)")
    g.add_argument("--low", type=float, metavar="P",
                   help="the smallest probability of a passage that is "
                   "compared with the lines nearby (usual: 0.03)")
    g.add_argument("--dictionary", metavar="FOLDER",
                   help="another dictionary with its weights")
    g.add_argument("--persons", metavar="FILE",
                   help="another list of public persons")
    g.add_argument("--places", metavar="FILE", help="another list of towns")

    p = sub.add_parser("text", parents=[how], help="mask a short text",
                       description="Masks the given text, or the text from "
                       "the standard input.")
    p.add_argument("text", nargs="*")
    p.add_argument("--list", action="store_true",
                   help="print the passages with their types as well")

    p = sub.add_parser("file", parents=[how], help="mask a file of any size",
                       description="Masks a file in UTF-8 with one sentence "
                       "or one paragraph in every line. Files that end with "
                       ".gz, .bz2 or .xz are unpacked and packed.")
    p.add_argument("input", help="- for the standard input")
    p.add_argument("--out", required=True, help="- for the standard output")
    p.add_argument("--log", metavar="FILE",
                   help="write the settings, checksums and counts as JSON")
    p.add_argument("--list", metavar="FILE",
                   help="write a table of all passages that were replaced. It "
                   "contains the names")
    p.add_argument("--workers", type=int, metavar="N",
                   help="processes (usual: one less than the computer has, "
                   "at most 8)")
    p.add_argument("--piece-mb", type=float, default=4, metavar="MB",
                   help="size of the pieces that a process works on")
    p.add_argument("--part", metavar="I/N",
                   help="for a cluster: do only one of N parts of the work, I "
                   "= 0 to N-1. Afterwards, use the command join")
    p.add_argument("--block-mb", type=float, default=256, metavar="MB",
                   help="size of the blocks for --part")

    p = sub.add_parser("join", help="combine the parts of a file")
    p.add_argument("out", help="the name that was given with --out")
    p.add_argument("--log", metavar="FILE")

    p = sub.add_parser("demo", parents=[how],
                       help="open a page in the browser to try the program",
                       description="Opens a page in the browser. The text "
                       "stays on this computer and can have any length.")
    p.add_argument("--port", type=int, default=8017)
    p.add_argument("--no-browser", action="store_true",
                   help="only print the address of the page")
    p.add_argument("--workers", type=int, metavar="N")

    p = sub.add_parser("download", help="download the dictionary (47 MB)",
                       description="Downloads the dictionary. The other "
                       "commands do this as well when it is missing.")
    p.add_argument("--from", dest="archive", metavar="FILE",
                   help="use an archive that was downloaded before")
    p.add_argument("--to", metavar="FOLDER",
                   help="another folder (use it with --dictionary or the "
                   "variable YANMA_DICTIONARY)")
    p.add_argument("--force", action="store_true",
                   help="replace the dictionary")

    sub.add_parser("info", help="print versions and folders")
    return ap


def _utf8():
    """Japanese text needs UTF-8, which is not the usual setting of the
    console on Windows."""
    for f in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure") and \
                (f.encoding or "").lower().replace("-", "") != "utf8":
            f.reconfigure(encoding="utf-8")


def _text(a, options):
    text = " ".join(a.text) if a.text else sys.stdin.read()
    masker = Masker(**options)
    spans = masker.spans(text)
    out = masker.replace(text, spans)
    print(out, end="" if out.endswith("\n") else "\n")
    for s, e, what, reason in spans if a.list else ():
        print("%d\t%d\t%s\t%s\t%s" % (s, e, what, reason,
                                      text[s:e].replace("\n", " ")))


def _show_progress(read, counts):
    print("\r%.1f MB, %d lines, %d passages replaced" % (
        read / 1e6, counts["lines"], sum(counts[x] for x in TYPES)),
        end="", file=sys.stderr, flush=True)


def _file(a, options, ap):
    from . import files
    if a.part:
        m = re.fullmatch(r"(\d+)/(\d+)", a.part)
        if m is None or int(m[1]) >= int(m[2]):
            ap.error("--part needs the form I/N with I from 0 to N-1")
        if a.log or a.list:
            ap.error("--part writes logs of its own and no list")
        rep = files.mask_part(a.input, a.out, int(m[1]), int(m[2]), a.workers,
                              a.piece_mb, a.block_mb, **options)
        print("part %(part)d of %(of)d: %(blocks_written)d of %(blocks)d "
              "blocks written, %(blocks_finished_before)d were finished "
              "before, %(seconds).1f s" % rep, file=sys.stderr)
        return
    live = sys.stderr.isatty()
    rep = files.mask_file(a.input, a.out, a.log, a.list, a.workers,
                          a.piece_mb, _show_progress if live else None,
                          **options)
    if live:
        print(file=sys.stderr)
    _print_counts(rep)


def _print_counts(rep):
    c = rep["counts"]
    print("%d of %d lines changed" % (c.get("lines_changed", 0),
                                      c.get("lines", 0)), file=sys.stderr)
    for x in TYPES:
        if x in c:
            print("%10d  %s" % (c[x], x), file=sys.stderr)


def _info():
    import platform
    from importlib.metadata import PackageNotFoundError, version
    folder = os.environ.get("YANMA_DICTIONARY") or \
        os.path.join(dictionary.home(), dictionary.NAME)
    print("yanma", __version__)
    print("Python", platform.python_version(), platform.system(),
          platform.machine())
    for name in ("numpy", "fugashi", "mecab-python3"):
        try:
            print(name, version(name))
        except PackageNotFoundError:
            print(name, "is not installed")
    print("dictionary:", folder,
          "" if dictionary.complete(folder) else "(not downloaded yet)")
    try:
        with open(os.path.join(folder, "about.json"), encoding="utf-8") as f:
            print(json.dumps(json.load(f), indent=1))
    except OSError:
        pass


def main(argv=None):
    _utf8()
    ap = _parser()
    a = ap.parse_args(argv)
    options = {k: v for k, v in vars(a).items()
               if k in OPTIONS and v is not None}
    try:
        if a.command == "text":
            _text(a, options)
        elif a.command == "file":
            _file(a, options, ap)
        elif a.command == "join":
            from . import files
            _print_counts(files.join(a.out, a.log))
        elif a.command == "demo":
            from . import server
            server.run(a.port, not a.no_browser, a.workers, options)
        elif a.command == "download":
            print(dictionary.download(a.archive, a.to, a.force))
        else:
            _info()
        print(end="", flush=True)
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130
    except BrokenPipeError as e:
        if a.command == "file" and a.out != "-":
            print("yanma: %s" % e, file=sys.stderr)
        else:
            # The program that reads the output has ended, as in
            # yanma info | head. Python would print a message when it ends.
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except ImportError as e:
        print("yanma: %s\nNames of persons need two packages:\n"
              "    python -m pip install numpy fugashi\n"
              "The option --no-names works without them." % e,
              file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError) as e:
        print("yanma: %s" % e, file=sys.stderr)
        return 1
    return 0
