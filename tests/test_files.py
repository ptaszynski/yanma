"""Tests of the commands for whole files (files.py)."""
import bz2
import gzip
import hashlib
import json
import lzma
import os
import random
import stat
import tempfile
import threading
import unittest

from small import NAME, USER, Base

from yanma import Masker, files

OPEN = {"": open, ".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}
SMALL = 0.03                # megabytes in one piece


class Files(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        r = random.Random(3)
        cls.lines = "".join(
            "".join(r.choices("田中太郎花子さんはのですあいう ", k=r.randint(0, 60))) +
            r.choice(["", "", " http://example.com/a", " @taro_01"]) +
            r.choice(["\n", "\n", "\r\n"]) for _ in range(6000))
        cls.options = {"dictionary": cls.dic, "persons": cls.public}

    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.src = self.path("in.txt.gz")
        self.write("in.txt.gz", self.lines)

    def tearDown(self):
        self.work.cleanup()

    def path(self, name):
        return os.path.join(self.work.name, name)

    def write(self, name, text):
        f = OPEN.get(os.path.splitext(name)[1], open)
        with f(self.path(name), "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))
        return self.path(name)

    def read(self, name):
        f = OPEN.get(os.path.splitext(name)[1], open)
        with f(self.path(name), "rb") as f:
            return f.read().decode("utf-8")

    def test_processes(self):
        """The same output for every number of processes, and the same as from
        Masker, with counts and with a list of all passages."""
        logs = []
        for n in (1, 3):
            seen = []
            logs.append(files.mask_file(
                self.src, self.path("%d.txt" % n), self.path("%d.json" % n),
                self.path("%d.tsv" % n), n, SMALL,
                lambda size, c: seen.append((size, c["lines"])),
                **self.options))
            self.assertEqual(seen, sorted(seen))
            self.assertEqual(seen[-1], (len(self.lines.encode()), 6000))
            with open(self.path("%d.json" % n), encoding="utf-8") as f:
                self.assertEqual(json.load(f), logs[-1])
        one, three = self.read("1.txt"), self.read("3.txt")
        self.assertEqual(one, three)
        self.assertEqual(self.read("1.tsv"), self.read("3.tsv"))
        m = Masker(**self.options)
        self.assertEqual(one, m.mask(self.lines))
        spans = m.spans(self.lines)
        c = logs[0]["counts"]
        self.assertEqual(c, logs[1]["counts"])
        self.assertGreater(c["PERSON"], 1000)
        self.assertEqual(c["PERSON"], one.count(NAME))
        self.assertEqual(c["URL"], self.lines.count("http://example.com/a"))
        self.assertEqual(c["USER"], one.count(USER))
        self.assertEqual(c["lines"], one.count("\n"))
        self.assertEqual(c["characters"], len(self.lines))
        self.assertEqual(c["characters_replaced"],
                         sum(x.end - x.start for x in spans))
        self.assertEqual(c["lines_changed"], sum(a != b for a, b in zip(
            one.split("\n"), self.lines.split("\n"))))
        self.assertEqual((logs[0]["processes"], logs[1]["processes"]), (1, 3))
        for x in logs:
            self.assertEqual(x["output_sha256"], hashlib.sha256(
                one.encode()).hexdigest())
            self.assertEqual(x["input_sha256"], hashlib.sha256(
                self.lines.encode()).hexdigest())
            self.assertEqual(set(x["files_sha256"]), {
                "sys.dic", "matrix.bin", "weights.npz", "public_persons",
                "places"})
        # the rows of the list
        head, *rows = self.read("1.tsv").rstrip("\n").split("\n")
        self.assertEqual(head.split("\t"), list(files.LIST))
        self.assertEqual(len(rows), len(spans))
        lines = self.lines.split("\n")
        for row, x in zip(rows, spans):
            n, s, e, what, reason, text = row.split("\t")
            self.assertEqual(lines[int(n) - 1][int(s):int(e)], text)
            self.assertEqual((what, reason), (x.type, x.reason))

    def test_packed_files(self):
        text = self.lines[:9000]
        want = Masker(names=False).mask(text)
        for end in OPEN:
            src = self.write("a.txt" + end, text)
            for name in ("b.txt" + end, "c.txt" + end):
                files.mask_file(src, self.path(name), names=False)
                self.assertEqual(self.read(name), want)
            with open(self.path("b.txt" + end), "rb") as f, \
                    open(self.path("c.txt" + end), "rb") as g:
                self.assertEqual(f.read(), g.read())    # no time in it
        self.assertFalse([x for x in os.listdir(self.work.name)
                          if x.endswith(".part")])

    def test_unusual_files(self):
        m = Masker(names=False)
        for data in (b"", b"\n", b"user@example.com", b"\n\nuser@example.com",
                     b"a\r\nuser@example.com\r\n", b"\xef\xbb\xbfuser@a.jp\n",
                     b"\x82\xa0 user@example.com \xff\xfe\n\xe3\x81",
                     "[[URL]] [[X]]\u2028a\x85b\x0b\x0c\n".encode()):
            with self.subTest(data=data):
                src = self.write("a.txt", data)
                for size in (files.PIECE_MB, 1e-6):
                    rep = files.mask_file(src, self.path("b.txt"), workers=1,
                                          piece_mb=size, names=False)
                    with open(self.path("b.txt"), "rb") as f:
                        new = f.read()
                    self.assertEqual(new, m.mask(data.decode(
                        "utf-8", "surrogateescape")).encode(
                            "utf-8", "surrogateescape"))
                    self.assertEqual(rep["counts"].get("lines", 0), data.count(
                        b"\n") + (data[-1:] not in (b"", b"\n")))
        src = self.write("a.txt", b"\x82\xa0 [[URL]] user@a.jp \xff\n")
        rep = files.mask_file(src, self.path("b.txt"), names=False)
        self.assertEqual(rep["counts"], {
            "EMAIL": 1, "EMAIL: plain": 1, "characters": 23,
            "characters_replaced": 9, "invalid_bytes": 3, "lines": 1,
            "lines_changed": 1, "placeholders_before": 1})

    def test_links_and_pipes(self):
        """A new file must not replace a link, a pipe or a device."""
        self.write("small.txt", "http://example.com/a\n")
        how = {"workers": 1, "names": False}
        real, link = self.path("real.txt"), self.path("link.txt")
        try:
            os.symlink(real, link)
        except OSError:                     # Windows without the permission
            link = real
        for _ in range(2):                  # a new file and an old one
            files.mask_file(self.path("small.txt"), link, **how)
            self.assertEqual(os.path.realpath(link), os.path.realpath(real))
            self.assertEqual(self.read("real.txt"), "[[URL]]\n")
        if hasattr(os, "mkfifo"):
            pipe, got = self.path("pipe"), []
            os.mkfifo(pipe)

            def reader():
                with open(pipe, "rb") as f:
                    got.append(f.read())

            t = threading.Thread(target=reader)
            t.start()
            files.mask_file(self.path("small.txt"), pipe, **how)
            t.join(10)
            self.assertEqual(got, [b"[[URL]]\n"])
            self.assertTrue(stat.S_ISFIFO(os.stat(pipe).st_mode))
        files.mask_file(self.path("small.txt"), os.devnull, **how)
        self.assertFalse(os.path.isfile(os.devnull))
        with self.assertRaises(OSError):    # a folder, before the work starts
            files.mask_file(self.path("small.txt"), self.work.name, **how)
        self.assertFalse(any(x.endswith(".part")
                             for x in os.listdir(self.work.name)))

    def test_errors(self):
        """After an error, no incomplete file is left."""
        def progress(*_):
            raise RuntimeError("stop")
        for error, more in (
                (FileNotFoundError, {"dictionary": self.work.name}),
                (RuntimeError, {"progress": progress}),
                (ValueError, {"keep": ["NAME"]}),
                (Exception, {"cut": "x"})):
            for n in (1, 2):
                with self.subTest(more=more, n=n), \
                        self.assertRaises(error):
                    files.mask_file(self.src, self.path("out.txt"), workers=n,
                                    passages=self.path("list.tsv"),
                                    piece_mb=SMALL,
                                    **{**self.options, **more})
                self.assertEqual(os.listdir(self.work.name), ["in.txt.gz"])
        with self.assertRaises(FileNotFoundError):
            files.mask_file(self.path("x"), self.path("out.txt"), names=False)
        with self.assertRaises(FileNotFoundError):  # no folder for the list
            files.mask_file(self.src, self.path("out.txt"), names=False,
                            passages=self.path("x/list.tsv"))
        self.assertEqual(os.listdir(self.work.name), ["in.txt.gz"])

    def test_parts(self):
        whole = files.mask_file(self.src, self.path("whole.txt.gz"),
                                workers=1, piece_mb=SMALL, **self.options)
        out = self.path("parts.txt.gz")
        how = dict(workers=1, piece_mb=SMALL, block_mb=2 * SMALL,
                   **self.options)
        with self.assertRaisesRegex(ValueError, "no part"):
            files.join(out)
        first = files.mask_part(self.src, out, 1, 3, **how)
        self.assertGreater(first["blocks_written"], 1)
        with self.assertRaisesRegex(ValueError, "are missing"):
            files.join(out)
        for i, n in ((0, 2), (2, 1)):
            files.mask_part(self.src, out, i, 3, **dict(how, workers=n))
        rep = files.join(out, self.path("log.json"))
        self.assertEqual(self.read("parts.txt.gz"), self.read("whole.txt.gz"))
        for k in ("counts", "input_sha256", "output_sha256", "output_bytes",
                  "files_sha256", "options"):
            self.assertEqual(rep[k], whole[k], k)
        with open(self.path("log.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), rep)

        # finished blocks are left out, a lost block is made again
        again = files.mask_part(self.src, out, 1, 3, **how)
        self.assertEqual((again["blocks_written"],
                          again["blocks_finished_before"]),
                         (0, first["blocks_written"]))
        os.remove(files._block(out, 1))
        with self.assertRaisesRegex(ValueError, "1 of .* missing.*: 1"):
            files.join(out)
        self.assertEqual(files.mask_part(
            self.src, out, 1, 3, **how)["blocks_written"], 1)
        files.join(out)
        self.assertEqual(self.read("parts.txt.gz"), self.read("whole.txt.gz"))

        # a block that was changed after its run is found
        with gzip.open(files._block(out, 2), "at", encoding="utf-8") as f:
            f.write("x\n")
        with self.assertRaisesRegex(ValueError, "block 2 is damaged"):
            files.join(out)

        # blocks with other settings, or of another input, do not fit
        files.mask_part(self.src, out, 1, 3, **how, cut=0.9)
        with self.assertRaisesRegex(ValueError, "other settings"):
            files.join(out)
        for i in (0, 1, 2):
            files.mask_part(self.src, out, i, 3, **how)
        self.write("in.txt.gz", self.lines.replace("田中", "中田"))
        os.truncate(self.src, os.path.getsize(self.src))
        with self.assertRaises(ValueError):
            files.mask_part(self.src, out, 0, 3, **how)
            files.join(out)

    def test_more_parts_than_blocks(self):
        out = self.path("many.txt")
        for i in range(12):
            files.mask_part(self.src, out, i, 12, workers=1, piece_mb=SMALL,
                            block_mb=2 * SMALL, names=False)
        files.join(out)
        self.assertEqual(self.read("many.txt"), self.lines.replace(
            "http://example.com/a", "[[URL]]"))
        for part, of in ((2, 2), (-1, 2)):
            with self.assertRaisesRegex(ValueError, "between"):
                files.mask_part(self.src, out, part, of)
        with self.assertRaisesRegex(ValueError, "needs files"):
            files.mask_part("-", out, 0, 2)


if __name__ == "__main__":
    unittest.main()
