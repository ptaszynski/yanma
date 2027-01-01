"""Tests of the command yanma (cli.py), of the server for the demo (server.py)
and of the download of the dictionary (dictionary.py)."""
import contextlib
import gzip
import http.client
import io
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock

from small import NAME, USER, Base

import yanma
from yanma import cli, dictionary, server

TEXT = "昨日は田中さんと遊んだ。\n電話は 03-0000-0000 @taro_01\n"
WANT = "昨日は" + NAME + "さんと遊んだ。\n電話は [[TEL]] @" + USER + "\n"
SRC = os.path.dirname(os.path.dirname(os.path.abspath(yanma.__file__)))
ENV = dict(os.environ, PYTHONPATH=SRC, PYTHONIOENCODING="ascii")


class Program(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.more = ["--dictionary", cls.dic, "--persons", cls.public]

    def setUp(self):
        self.work = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.work.cleanup)

    def path(self, name):
        return os.path.join(self.work.name, name)

    def run_main(self, *args, text=None):
        """(exit code, standard output, standard error)"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "stdin", io.StringIO(text or "")):
            try:
                code = cli.main(list(args))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()


class Commands(Program):
    def test_text(self):
        self.assertEqual(self.run_main("text", *self.more, "田中さん", "と本")[:2],
                         (0, NAME + "さん と本\n"))
        self.assertEqual(self.run_main("text", *self.more, text=TEXT)[:2],
                         (0, WANT))
        code, out, _ = self.run_main("text", *self.more, "--list", "--keep",
                                     "TEL", "--placeholder", "<{}>", text=TEXT)
        self.assertEqual(code, 0)
        self.assertEqual(out, WANT.replace(NAME, "<PERSON>").replace(
            "[[TEL]]", "03-0000-0000").replace(USER, "<USER>") +
            "3\t5\tPERSON\tfound\t田中\n31\t38\tUSER\tat\ttaro_01\n")
        self.assertEqual(self.run_main("text", "--no-names", "田中 a@b.jp")[:2],
                         (0, "田中 [[EMAIL]]\n"))

    def test_file(self):
        src, out, log, table = map(self.path, (
            "a.txt", "b.txt.gz", "log.json", "list.tsv"))
        with open(src, "w", encoding="utf-8", newline="") as f:
            f.write(TEXT)
        code, printed, err = self.run_main(
            "file", src, "--out", out, "--log", log, "--list", table,
            *self.more)
        self.assertEqual((code, printed), (0, ""))
        self.assertIn("2 of 2 lines changed", err)
        with gzip.open(out, "rt", encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), WANT)
        with open(log, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["counts"]["PERSON"], 1)
        with open(table, encoding="utf-8") as f:
            self.assertEqual(len(f.readlines()), 4)

    def test_parts(self):
        src, out = map(self.path, ("a.txt", "b.txt"))
        with open(src, "w", encoding="utf-8", newline="") as f:
            f.write(TEXT * 3000)
        for i in "01":
            code, _, err = self.run_main(
                "file", src, "--out", out, "--part", i + "/2", "--workers",
                "1", "--piece-mb", "0.05", "--block-mb", "0.05", *self.more)
            self.assertEqual(code, 0, err)
        code, _, err = self.run_main("join", out)
        self.assertEqual(code, 0, err)
        with open(out, encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), WANT * 3000)

    def test_errors(self):
        for args, code, text in (
                (["file", self.path("x"), "--out", self.path("y"),
                  "--no-names"], 1, "No such file"),
                (["file", "x", "--out", "y", "--part", "2/2"], 2, "I/N"),
                (["file", "x", "--out", "y", "--part", "0/2", "--log", "z"],
                 2, "logs of its own"),
                (["text", "--dictionary", self.work.name, "a"], 1,
                 "not a complete dictionary"),
                (["text", "--keep", "NAME", "a"], 2, "invalid choice"),
                (["join", self.path("x")], 1, "no part"), ([], 2, "command")):
            with self.subTest(args=args):
                got = self.run_main(*args)
                self.assertEqual(got[0], code)
                self.assertIn(text, got[2])

    def test_process(self):
        """As a program, with streams that are not set to UTF-8."""
        def run(*args, data=b""):
            return subprocess.run([sys.executable, "-m", "yanma", *args],
                                  input=data, env=ENV, check=True,
                                  stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE).stdout
        self.assertEqual(run("--version").decode().split(),
                         ["yanma", yanma.__version__])
        self.assertEqual(run("text", *self.more, data=TEXT.encode())
                         .decode().replace("\r\n", "\n"), WANT)
        self.assertEqual(run("file", "-", "--out", "-", *self.more,
                             data=TEXT.encode()).decode(), WANT)
        self.assertIn(b"numpy", run("info"))

    @unittest.skipIf(os.name == "nt", "the pipes of Windows are different")
    def test_reader_ends_first(self):
        """No message when the next program in a pipe ends, as in
        yanma text < FILE | head."""
        with open(self.path("a.txt"), "wb") as f:
            f.write(b"a@b.jp\n" * 100000)
        for args in (["text"], ["file", "-", "--out", "-", "--workers", "1"]):
            with self.subTest(args=args), open(self.path("a.txt"), "rb") as f:
                p = subprocess.Popen(
                    [sys.executable, "-m", "yanma", *args, "--no-names"],
                    stdin=f, env=dict(ENV, PYTHONUNBUFFERED=""),
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual(p.stdout.readline(), b"[[EMAIL]]\n")
                p.stdout.close()
                self.assertEqual((p.stderr.read(), p.wait(60)), (b"", 1))
                p.stderr.close()


class Demo(Program):
    """The server of `yanma demo`."""

    def setUp(self):
        super().setUp()
        self.server = server.Server(0, 1, {"dictionary": self.dic,
                                           "persons": self.public})
        self.folder = self.server.folder.name
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, how, path, data=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port,
                                       timeout=20)
        try:
            c.request(how, path, data, {k.replace("_", "-"): v
                                        for k, v in head.items()})
            r = c.getresponse()
            return r.status, r.read(), dict(r.getheaders())
        finally:
            c.close()

    def test_page(self):
        """The page has all its files and does not load other files."""
        code, page, head = self.ask("GET", "/")
        self.assertEqual((code, head["Content-Type"]),
                         (200, "text/html; charset=utf-8"))
        names = re.findall(r'(?:src|href)="([^"#]+)"', page.decode())
        names = {x for x in names if "://" not in x}
        self.assertGreater(len(names), 2)
        for name in sorted(names | {"texts.js", "config.js"}):
            with self.subTest(name=name):
                self.assertEqual(self.ask("GET", "/" + name)[0], 200)
        self.assertIn(b'MODE = "local"', self.ask("GET", "/config.js")[1])
        for name in ("/x.js", "/../server.py", "/%2e%2e/server.py", "/page",
                     "/api/result/x"):
            self.assertEqual(self.ask("GET", name)[0], 404)
        self.assertEqual(self.ask("POST", "/x", b"")[0], 404)

    def test_text(self):
        code, data, _ = self.ask("POST", "/api/text",
                                 json.dumps({"text": TEXT}).encode())
        x = json.loads(data)
        self.assertEqual(code, 200)
        self.assertEqual([y[2] for y in x["spans"]], ["PERSON", "TEL", "USER"])
        self.assertEqual(TEXT[slice(*x["words"][0][:2])], "昨日")
        long = json.dumps({"text": TEXT * 200}).encode()
        x = json.loads(self.ask("POST", "/api/text", long)[1])
        self.assertEqual((len(x["spans"]), x["words"]), (600, None))

    def test_file(self):
        for name, data, masked in (
                ("blog 1.txt", TEXT.encode(), "blog 1.masked.txt"),
                ("a.txt.gz", gzip.compress(TEXT.encode()), "a.masked.txt.gz"),
                ("..%2Fx", TEXT.encode(), "x.masked")):
            code, got, _ = self.ask("POST", "/api/file?keep=TEL,X&name=" +
                                    name.replace(" ", "%20"), data)
            *steps, last = map(json.loads, got.decode().splitlines())
            self.assertEqual((code, last["name"]), (200, masked), last)
            self.assertGreaterEqual(len(steps), 1)
            self.assertEqual(last["counts"]["PERSON"], 1)
            self.assertNotIn("TEL", last["counts"])
            self.assertEqual([x["text"] for x in last["lines"]],
                             TEXT.splitlines())
            self.assertEqual(last["lines"][0]["spans"],
                             [[3, 5, "PERSON", "found"]])
            code, new, head = self.ask("GET", "/api/result/" + last["id"])
            self.assertEqual(code, 200)
            self.assertIn("attachment", head["Content-Disposition"])
            new = gzip.decompress(new) if name.endswith("gz") else new
            self.assertEqual(new.decode(),
                             WANT.replace("[[TEL]]", "03-0000-0000"))
        # only the results are left, until the program ends
        self.assertEqual(len(os.listdir(self.folder)), 3)
        code, got, _ = self.ask("POST", "/api/file?name=a.txt.gz", b"no gzip")
        self.assertIn("error", json.loads(got.decode().splitlines()[-1]))
        self.assertEqual(len(os.listdir(self.folder)), 3)

    def test_other_pages(self):
        """Another page in the browser cannot use the server."""
        port = self.server.server_port
        for head, code in (
                ({}, 200), ({"Origin": "http://127.0.0.1:%d" % port}, 200),
                ({"Origin": "http://localhost:%d" % port}, 200),
                ({"Origin": "https://example.com"}, 403),
                ({"Origin": "null"}, 403), ({"Host": "example.com"}, 403),
                ({"Host": "127.0.0.1:1"}, 403)):
            with self.subTest(head=head):
                self.assertEqual(self.ask("GET", "/", **head)[0], code)
                self.assertEqual(self.ask("POST", "/api/text",
                                          b'{"text": "a"}', **head)[0], code)


class End(Program):
    @unittest.skipIf(os.name == "nt", "Windows has no such signals")
    def test_temporary_files(self):
        """They are deleted, also when the terminal is closed."""
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(number=number):
                p = subprocess.Popen(
                    [sys.executable, "-m", "yanma", "demo", "--no-browser",
                     "--port", "0", *self.more], stderr=subprocess.PIPE,
                    env=dict(ENV, TMPDIR=self.work.name))
                try:
                    lines = [p.stderr.readline() for _ in range(3)]
                    self.assertIn(b"http://127.0.0.1:", lines[1])
                    self.assertEqual(len(os.listdir(self.work.name)), 1)
                    time.sleep(.3)
                    p.send_signal(number)
                    self.assertEqual(p.wait(20), 130)
                finally:
                    p.kill()
                    p.stderr.close()
                self.assertEqual(os.listdir(self.work.name), [])


class Download(Program):
    """The dictionary comes as an archive."""

    def archive(self, name, files):
        with tarfile.open(self.path(name), "w:xz") as t:
            for name_, data in files.items():
                x = tarfile.TarInfo(name_)
                if data is None:
                    x.type, x.linkname = tarfile.SYMTYPE, "/etc/passwd"
                    t.addfile(x)
                else:
                    x.size = len(data)
                    t.addfile(x, io.BytesIO(data))
        return self.path(name)

    def setUp(self):
        super().setUp()
        self.data = {}
        for name in dictionary.FILES:
            with open(os.path.join(self.dic, name), "rb") as f:
                self.data["yanma-dictionary/" + name] = f.read()
        self.good = self.archive("good.tar.xz", {
            **self.data, "../outside": b"x", "/absolute": b"x",
            "yanma-dictionary/more.txt": b"x"})
        self.home = self.path("home")
        env = mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.home,
                                           "LOCALAPPDATA": self.home})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("YANMA_DICTIONARY", None)
        for name, x in (
                ("home", lambda: self.home), ("say", lambda *x: None),
                ("FILES", {x: dictionary._sha256(os.path.join(self.dic, x))
                           for x in dictionary.FILES})):
            x = mock.patch.object(dictionary, name, x)
            x.start()
            self.addCleanup(x.stop)

    def test_archive(self):
        to = os.path.join(self.home, dictionary.NAME)
        code, out, _ = self.run_main("download", "--from", self.good)
        self.assertEqual((code, out.strip()), (0, to))
        self.assertEqual(sorted(os.listdir(to)), sorted(dictionary.FILES))
        self.assertEqual(os.listdir(self.home), [dictionary.NAME])
        self.assertEqual(dictionary.folder(), to)
        self.assertEqual(yanma.Masker(persons=self.public).mask("田中さん"),
                         NAME + "さん")
        # a second time: nothing to do, unless --force is given
        self.assertEqual(self.run_main("download", "--from", "x")[0], 0)
        self.assertEqual(self.run_main("download", "--from", "x",
                                       "--force")[0], 1)
        other = self.path("other")
        self.assertEqual(self.run_main("download", "--from", self.good,
                                       "--to", other)[0], 0)
        self.assertTrue(dictionary.complete(other))

    def test_wrong_archives(self):
        first = next(iter(self.data))
        for name, files, text in (
                ("short", dict(list(self.data.items())[1:]), "is missing"),
                ("link", {**self.data, first: None}, "is missing"),
                ("other", {**self.data, first: b"x"}, "is damaged")):
            path = self.archive(name + ".tar.xz", files)
            code, _, err = self.run_main("download", "--from", path)
            self.assertEqual(code, 1)
            self.assertIn(os.path.basename(first) + " ", err)
            self.assertIn(text, err)
            self.assertEqual(os.listdir(self.home), [])

    def test_fetch(self):
        """The first use of the program downloads the archive once."""
        with mock.patch.object(dictionary, "URL",
                               pathlib.Path(self.good).as_uri()):
            self.assertTrue(dictionary.complete(dictionary.folder()))
        with mock.patch.object(dictionary, "_fetch", None):
            self.assertTrue(dictionary.complete(dictionary.folder()))
        with mock.patch.object(dictionary, "URL", "file:///x/y.tar.xz"):
            code, _, err = self.run_main("download", "--force")
        self.assertEqual(code, 1)
        self.assertIn("yanma download --from FILE", err)
        self.assertTrue(dictionary.complete(dictionary.folder()))

    def test_variable(self):
        with mock.patch.dict(os.environ, {"YANMA_DICTIONARY": self.dic}):
            self.assertEqual(dictionary.folder(), self.dic)
            self.assertIn(self.dic, self.run_main("info")[1])
        self.assertIn("not downloaded yet", self.run_main("info")[1])


if __name__ == "__main__":
    unittest.main()
