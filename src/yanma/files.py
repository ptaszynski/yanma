"""Files of any size with one sentence or one paragraph in every line.

The file is read in pieces of whole lines (4 MB). More than one process can
work on the pieces. The output has the same lines in the same order for every
number of processes. The same name in the lines nearby is searched only inside
of a piece.

One large file can also be divided among the jobs of a cluster (mask_part).
Every job reads the whole file, but works only on every N-th block of 256 MB.
Afterwards, join combines the blocks.
"""
from __future__ import annotations

import bz2
import gzip
import hashlib
import json
import lzma
import os
import platform
import shutil
import signal
import sys
import time
from collections import Counter, deque
from itertools import chain, islice

from . import dictionary
from .masker import TYPES, Masker

PIECE_MB = 4
BLOCK_MB = 256
MB = 1 << 20
LIST = ("line", "start", "end", "type", "reason", "passage")

# --------------------------------------------------------------------------
# Input and output
# --------------------------------------------------------------------------


def open_input(path):
    """A stream with the bytes of a file. "-" is the standard input. Files that
    end with .gz, .bz2 or .xz are unpacked."""
    if path == "-":
        return sys.stdin.buffer
    for end, module in ((".gz", gzip), (".bz2", bz2), (".xz", lzma)):
        if path.endswith(end):
            return module.open(path, "rb")
    return open(path, "rb")


def place(path):
    """The file that is written, and its name until it is complete. For a
    link, this is the file behind it. A device or a pipe such as /dev/null is
    written directly, because a new file must not replace it."""
    if os.path.exists(path) and not os.path.isfile(path):
        return path, path
    path = os.path.realpath(path)
    return path, path + ".part"


class Output:
    """A file that has its name only when it is complete. "-" is the standard
    output. Files that end with .gz, .bz2 or .xz are packed."""

    def __init__(self, path, tmp=None):
        self.sha, self.bytes = hashlib.sha256(), 0
        if path == "-":
            self.path = self.tmp = path
            self.raw = self.f = sys.stdout.buffer
            return
        self.path, self.tmp = (path, tmp) if tmp else place(path)
        self.raw = self.f = open(self.tmp, "wb")
        if path.endswith(".gz"):            # without the time and the name
            self.f = gzip.GzipFile("", "wb", 6, self.raw, 0)
        elif path.endswith(".bz2"):
            self.f = bz2.open(self.raw, "wb")
        elif path.endswith(".xz"):
            self.f = lzma.open(self.raw, "wb")

    def write(self, data):
        self.sha.update(data)
        self.bytes += len(data)
        self.f.write(data)

    def close(self):
        if self.path == "-":
            self.f.flush()
            return
        self.f.close()
        self.raw.close()
        if self.tmp != self.path:
            os.replace(self.tmp, self.path)

    def drop(self):
        """Closes and deletes an incomplete file."""
        if self.path != "-":
            self.f.close()
            self.raw.close()
            if self.tmp != self.path and os.path.exists(self.tmp):
                os.remove(self.tmp)


def pieces(stream, size, sha):
    """Pieces of whole lines."""
    rest = b""
    for buf in iter(lambda: stream.read(size), b""):
        sha.update(buf)
        buf = rest + buf
        cut = buf.rfind(b"\n") + 1
        rest = buf[cut:]
        if cut:
            yield buf[:cut]
    if rest:
        yield rest


def decode(data):
    """The text and the number of bytes that are not UTF-8. These bytes stay
    unchanged in the output."""
    try:
        return str(data, "utf-8"), 0
    except UnicodeDecodeError:
        text = str(data, "utf-8", "surrogateescape")
        return text, sum("\udc80" <= c <= "\udcff" for c in text)


def _write_json(path, value, tmp=None):
    path, tmp = (path, tmp) if tmp else place(path)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if tmp != path:
        os.replace(tmp, path)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


# --------------------------------------------------------------------------
# Work in more than one process
# --------------------------------------------------------------------------

_masker = None


def usual_workers():
    """One process less than the computer has processors, but at most eight."""
    count = getattr(os, "process_cpu_count", os.cpu_count)() or 1
    return max(1, min(8, count - 1))


def _start(options):
    """Every process uses one thread for numpy, because the pieces are already
    divided among the processes. This has to happen before numpy is loaded."""
    global _masker
    for x in ("OMP_NUM", "OPENBLAS_NUM", "MKL_NUM", "BLIS_NUM",
              "VECLIB_MAXIMUM"):
        os.environ[x + "_THREADS"] = "1"
    _masker = Masker(**options)


def _start_process(options):
    global _masker
    signal.signal(signal.SIGINT, signal.SIG_IGN)    # the main process stops
    try:
        _start(options)
    except Exception as e:              # _work raises it in the main process
        _masker = e


def _work(data, listed):
    """One piece: (new text or None when nothing changed, counts, rows of the
    list, seconds)."""
    if isinstance(_masker, Exception):
        raise _masker
    t0 = time.process_time()
    text, bad = decode(data)
    counts = Counter(lines=text.count("\n") + (not text.endswith("\n")),
                     characters=len(text), invalid_bytes=bad)
    for x in TYPES:
        counts["placeholders_before"] += text.count("[[%s]]" % x)
    spans = _masker.spans(text)
    rows, line, begin, last = [], 0, 0, -1
    for s, e, what, reason in spans:
        counts[what] += 1
        counts["%s: %s" % (what, reason)] += 1
        counts["characters_replaced"] += e - s
        line += text.count("\n", begin, s)
        begin = max(begin, text.rfind("\n", begin, s) + 1)
        counts["lines_changed"] += line != last
        last = line
        if listed:
            rows.append((line, s - begin, e - begin, what, reason,
                         text[s:e].replace("\t", " ").replace("\r", " ")))
    new = _masker.replace(text, spans).encode("utf-8", "surrogateescape") \
        if spans else None
    return new, counts, rows, time.process_time() - t0


def _results(jobs, workers, options, listed=False):
    """The results of _work in the order of the pieces. At most two pieces for
    every process wait in the memory."""
    if workers <= 1:
        _start(options)
        for data in jobs:
            yield (data,) + _work(data, listed)
        return
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    pool = ProcessPoolExecutor(workers, get_context("spawn"), _start_process,
                               (options,))
    waiting = deque()
    try:
        for data in chain(jobs, [None]):
            if data is not None:
                waiting.append((data, pool.submit(_work, data, listed)))
            while waiting and (data is None or len(waiting) > 2 * workers):
                old, result = waiting.popleft()
                yield (old,) + result.result()
    finally:
        pool.shutdown(cancel_futures=True)


def _settings(options, piece_mb):
    """What decides about the output, for the log."""
    from . import __version__
    out = {"yanma": __version__, "piece_mb": piece_mb,
           "options": {k: sorted(v) if isinstance(v, (set, frozenset, tuple))
                       else v for k, v in sorted(options.items())
                       if k not in ("dictionary", "persons", "places")}}
    if options.get("names", True):
        out["files_sha256"] = dictionary.about(
            dictionary.folder(options.get("dictionary")),
            options.get("persons"), options.get("places"))
    return out


def _counts(total):
    return {k: v for k, v in sorted(total.items()) if v}


def mask_file(path, out, log=None, passages=None, workers=None,
              piece_mb=PIECE_MB, progress=None, **options):
    """Masks a file. `log` is a file for the settings, the checksums and the
    counts, and `passages` a file for the list of all passages that were
    replaced. The options are those of Masker. Returns the content of the log.
    `progress` is called with the number of bytes that were read and the
    counts."""
    t0 = time.time()
    settings = _settings(options, piece_mb)
    stream, sha = open_input(path), hashlib.sha256()
    total, read, seconds = Counter(), 0, 0.0
    target = listing = None
    try:
        jobs = pieces(stream, int(piece_mb * MB), sha)
        first = list(islice(jobs, 2))       # one piece needs one process
        workers = usual_workers() if workers is None else workers
        workers = 1 if len(first) < 2 else workers
        target = Output(out)
        if passages:
            listing = Output(passages)
            listing.write(("\t".join(LIST) + "\n").encode())
        for old, new, counts, rows, sec in _results(
                chain(first, jobs), workers, options, listing is not None):
            if listing:
                listing.write("".join(
                    "%d\t%d\t%d\t%s\t%s\t%s\n" % (
                        (total["lines"] + r[0] + 1,) + r[1:])
                    for r in rows).encode("utf-8", "surrogateescape"))
            target.write(old if new is None else new)
            total.update(counts)
            read += len(old)
            seconds += sec
            if progress:
                progress(read, total)
        target.close()
        if listing:
            listing.close()
    except BaseException:
        for x in (target, listing):
            if x:
                x.drop()
        raise
    finally:
        if path != "-":
            stream.close()
    report = {**settings, "input": os.path.basename(path),
              "input_bytes": read, "input_sha256": sha.hexdigest(),
              "output": os.path.basename(out), "output_bytes": target.bytes,
              "output_sha256": target.sha.hexdigest(), "processes": workers,
              "seconds": round(time.time() - t0, 1),
              "processor_seconds": round(seconds, 1),
              "python": platform.python_version(),
              "machine": platform.machine(), "counts": _counts(total)}
    if log:
        _write_json(log, report)
    return report


# --------------------------------------------------------------------------
# One large file in parts, for a cluster
# --------------------------------------------------------------------------


def _block(out, number):
    end = next((x for x in (".gz", ".bz2", ".xz") if out.endswith(x)), "")
    return os.path.join(out + ".parts", "block_%05d%s" % (number, end))


def _own(path):
    """A temporary name that no other process on any computer uses."""
    return "%s.%s.%d.part" % (path, platform.node().split(".")[0] or "x",
                              os.getpid())


def mask_part(path, out, part, of, workers=None, piece_mb=PIECE_MB,
              block_mb=BLOCK_MB, **options):
    """Masks the blocks part, part + of, part + 2 * of and so on of a file.
    Every block has its own file and its own log in the folder OUT.parts.
    Finished blocks are left out, so an interrupted part continues where it
    stopped."""
    if not 0 <= part < of:
        raise ValueError("the part has to be between 0 and %d" % (of - 1))
    if "-" in (path, out):
        raise ValueError("a part needs files for the input and the output")
    t0 = time.time()
    os.makedirs(out + ".parts", exist_ok=True)
    per_block = max(1, round(block_mb / piece_mb))
    settings = dict(_settings(options, piece_mb), pieces_in_block=per_block,
                    input_file_bytes=os.path.getsize(path))
    sha = hashlib.sha256()
    read = count = left_out = 0
    done, sent = {}, deque()

    def finished(b):
        if b not in done:
            log = _read_json(_block(out, b) + ".json")
            done[b] = log is not None and log["settings"] == settings and \
                os.path.exists(_block(out, b))
        return done[b]

    def jobs(stream):
        nonlocal read, count, left_out
        for data in pieces(stream, int(piece_mb * MB), sha):
            b = count // per_block
            count += 1
            read += len(data)
            if b % of == part:
                if finished(b):
                    left_out += count % per_block == 1 or per_block == 1
                else:
                    sent.append(b)
                    yield data

    block = target = None
    total, size, seconds, written = Counter(), 0, 0.0, 0

    def close():
        target.close()
        name = _block(out, block) + ".json"
        _write_json(name, {
            "settings": settings, "block": block, "input_bytes": size,
            "output_bytes": target.bytes,
            "output_sha256": target.sha.hexdigest(),
            "processor_seconds": round(seconds, 1),
            "counts": _counts(total)}, _own(name))

    workers = usual_workers() if workers is None else workers
    with open_input(path) as stream:
        try:
            for old, new, counts, _, sec in _results(jobs(stream), workers,
                                                     options):
                b = sent.popleft()
                if b != block:
                    if target:
                        close()
                    name = _block(out, b)
                    block, target = b, Output(name, _own(name))
                    total, size, seconds = Counter(), 0, 0.0
                    written += 1
                target.write(old if new is None else new)
                total.update(counts)
                size += len(old)
                seconds += sec
        except BaseException:
            if target:
                target.drop()
            raise
    if target:
        close()
    whole = {"settings": settings, "input": os.path.basename(path),
             "input_bytes": read, "input_sha256": sha.hexdigest(),
             "blocks": (count + per_block - 1) // per_block}
    name = os.path.join(out + ".parts", "total.json")
    old = _read_json(name)
    if old and old != whole and old["settings"] == settings:
        raise ValueError("another part has read another input")
    if old != whole:
        _write_json(name, whole, _own(name))
    return {"part": part, "of": of, "blocks": whole["blocks"],
            "blocks_written": written, "blocks_finished_before": left_out,
            "seconds": round(time.time() - t0, 1)}


def join(out, log=None):
    """Combines the blocks of all parts. Every block has to be there,
    made with the same settings from the same input. The folder OUT.parts can
    be deleted afterwards."""
    whole = _read_json(os.path.join(out + ".parts", "total.json"))
    if whole is None:
        raise ValueError("no part of %s is finished" % out)
    logs = [_read_json(_block(out, b) + ".json")
            for b in range(whole["blocks"])]
    missing = [b for b, x in enumerate(logs)
               if x is None or x["settings"] != whole["settings"]
               or not os.path.exists(_block(out, b))]
    if missing:
        raise ValueError(
            "%d of %d blocks are missing or were made with other settings: "
            "%s. Run the parts again. Finished blocks are left out." % (
                len(missing), whole["blocks"],
                ", ".join(map(str, missing[:20]))
                + (" ..." if len(missing) > 20 else "")))
    if sum(x["input_bytes"] for x in logs) != whole["input_bytes"]:
        raise ValueError("the blocks do not contain the whole input")
    # packed blocks one after another are a valid packed file
    sha, size = hashlib.sha256(), 0
    path, tmp = place(out)
    with open(tmp, "wb") as f:
        for b, x in enumerate(logs):
            with open(_block(out, b), "rb") as g:
                shutil.copyfileobj(g, f, MB)
            one = hashlib.sha256()
            with open_input(_block(out, b)) as g:
                for buf in iter(lambda: g.read(MB), b""):
                    sha.update(buf)
                    one.update(buf)
                    size += len(buf)
            if one.hexdigest() != x["output_sha256"]:
                raise ValueError("block %d is damaged. Delete %s and run its "
                                 "part again." % (b, _block(out, b)))
    if tmp != path:
        os.replace(tmp, path)
    total = Counter()
    for x in logs:
        total.update(x["counts"])
    report = {**whole["settings"], "input": whole["input"],
              "input_bytes": whole["input_bytes"],
              "input_sha256": whole["input_sha256"],
              "blocks": whole["blocks"], "output": os.path.basename(out),
              "output_bytes": size, "output_sha256": sha.hexdigest(),
              "processor_seconds": round(sum(x["processor_seconds"]
                                             for x in logs), 1),
              "counts": _counts(total)}
    if log:
        _write_json(log, report)
    return report
