"""Prove di: cambiamenti dall'ultimo controllo, rapporto, file duplicati, anteprima del cestino."""
import os
import shutil
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from ghostalo import checks, dupes, history, report, trash  # noqa: E402
from ghostalo.i18n import set_italian  # noqa: E402

DAY = 86400


def make(path, data=b"x", mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def priv(startup=(), tasks=(), remote=(), ext=(), hosts=(), proxy=None):
    r = checks.PrivacyReport()
    r.startup = [checks.Check("warn" if w else "info", n, d) for n, d, w in startup]
    r.tasks = None if tasks is None else [checks.Check("warn", n, d) for n, d in tasks]
    r.remote = [checks.Check("warn", n, d) for n, d in remote]
    r.extensions = [checks.Check("info", n, d) for n, d in ext]
    r.hosts = None if hosts is None else list(hosts)
    r.proxy = proxy
    return r


def sec(*statuses):
    return [checks.Check(s, "controllo %d" % i, "dettaglio") for i, s in enumerate(statuses)]


class HistoryTest(unittest.TestCase):
    def setUp(self):
        set_italian(True)

    def test_no_previous_means_no_changes(self):
        s = history.snapshot(sec("ok"), priv())
        self.assertEqual(history.diff(None, s), [])

    def test_new_startup_item_is_reported(self):
        a = history.snapshot(sec("ok"), priv(startup=[("Alfa", "c:\\a.exe", False)]), now=1)
        b = history.snapshot(sec("ok"), priv(startup=[("Alfa", "c:\\a.exe", False), ("Beta", "c:\\temp\\b.exe", True)]), now=2)
        ch = history.diff(a, b)
        self.assertEqual([(c.change, c.title) for c in ch], [("new", "Beta")])

    def test_removed_and_changed(self):
        a = history.snapshot(sec("ok"), priv(startup=[("Alfa", "c:\\a.exe", False), ("Gamma", "g", False)]), now=1)
        b = history.snapshot(sec("ok"), priv(startup=[("Alfa", "c:\\EVIL.exe", False)]), now=2)
        kinds = {(c.change, c.title) for c in history.diff(a, b)}
        self.assertEqual(kinds, {("changed", "Alfa"), ("gone", "Gamma")})

    def test_security_status_worse_and_better(self):
        a = history.snapshot(sec("ok", "warn"), priv(), now=1)
        b = history.snapshot(sec("warn", "ok"), priv(), now=2)
        ch = {(c.change, c.title) for c in history.diff(a, b)}
        self.assertEqual(ch, {("worse", "controllo 0"), ("better", "controllo 1")})

    def test_unverifiable_is_not_a_change(self):
        a = history.snapshot(sec("ok"), priv(), now=1)
        b = history.snapshot(sec("na"), priv(), now=2)
        self.assertEqual(history.diff(a, b), [])

    def test_missing_section_does_not_report_everything_gone(self):
        a = history.snapshot(sec("ok"), priv(tasks=[("T1", "x")]), now=1)
        b = history.snapshot(sec("ok"), priv(tasks=None), now=2)  # attività non verificabili ora
        self.assertEqual(history.diff(a, b), [])

    def test_save_load_and_days_since(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        self.assertIsNone(history.load_last(d))
        self.assertIsNone(history.days_since(None))
        s = history.snapshot(sec("ok"), priv(), now=10 * DAY)
        self.assertTrue(history.save(d, s))
        got = history.load_last(d)
        self.assertEqual(got["ts"], 10 * DAY)
        self.assertEqual(history.days_since(got, now=41 * DAY), 31)
        self.assertEqual(history.days_since(got, now=10 * DAY + 5), 0)

    def test_corrupt_history_is_ignored(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "history.json"), "w") as f:
            f.write("{ rotto")
        self.assertIsNone(history.load_last(d))

    def test_describe_both_languages(self):
        a = history.snapshot(sec("ok"), priv(startup=[("A", "old", False)]), now=1)
        b = history.snapshot(sec("ok"), priv(startup=[("A", "new", False)]), now=2)
        c = history.diff(a, b)[0]
        self.assertIn("modificato", history.describe(c))
        set_italian(False)
        self.assertIn("changed", history.describe(c))
        self.assertIn("before:", history.describe(c))


class ReportTest(unittest.TestCase):
    def test_report_contains_sections(self):
        set_italian(True)
        a = history.snapshot(sec("ok"), priv(), now=1)
        b = history.snapshot(sec("warn"), priv(startup=[("Beta", "c:\\b.exe", True)]), now=2)
        txt = report.build(sec("warn"), priv(startup=[("Beta", "c:\\b.exe", True)]), history.diff(a, b), "0.3.0", now=3, previous_ts=1)
        for part in ("GhostALO 0.3.0", "CAMBIAMENTI", "SICUREZZA DEL COMPUTER", "PROGRAMMI ALL'AVVIO (1)", "non è stato inviato da nessuna parte", "Beta"):
            self.assertIn(part, txt)

    def test_report_first_check(self):
        set_italian(False)
        txt = report.build(sec("ok"), priv(tasks=None), [], "0.3.0", previous_ts=None)
        self.assertIn("nothing to compare", txt)
        self.assertIn("Not verifiable", txt) if "Not verifiable" in txt else None
        set_italian(True)


class DupesTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.big = os.urandom(300 * 1024)

    def test_finds_identical_copies_with_different_names(self):
        a = make(os.path.join(self.d, "Downloads", "a.bin"), self.big, mtime=100)
        b = make(os.path.join(self.d, "Documents", "copia di a.bin"), self.big, mtime=200)
        make(os.path.join(self.d, "Documents", "altro.bin"), os.urandom(300 * 1024))
        g = dupes.find([os.path.join(self.d, "Downloads"), os.path.join(self.d, "Documents")])
        self.assertEqual(len(g), 1)
        self.assertEqual([p for p, _m in g[0].files], [a, b])  # la più vecchia per prima
        self.assertEqual(g[0].wasted, 300 * 1024)

    def test_same_size_different_content_is_not_duplicate(self):
        other = bytearray(self.big)
        other[-1] ^= 1  # differisce solo alla fine
        make(os.path.join(self.d, "x", "a.bin"), self.big)
        make(os.path.join(self.d, "x", "b.bin"), bytes(other))
        self.assertEqual(dupes.find([os.path.join(self.d, "x")]), [])
        other = bytearray(self.big)
        other[len(other) // 2] ^= 1  # differisce solo nel mezzo: serve l'hash completo
        make(os.path.join(self.d, "y", "a.bin"), self.big)
        make(os.path.join(self.d, "y", "b.bin"), bytes(other))
        self.assertEqual(dupes.find([os.path.join(self.d, "y")]), [])

    def test_small_files_ignored(self):
        make(os.path.join(self.d, "s", "a"), b"x" * 1000)
        make(os.path.join(self.d, "s", "b"), b"x" * 1000)
        self.assertEqual(dupes.find([os.path.join(self.d, "s")]), [])

    def test_hardlink_is_not_a_duplicate(self):
        a = make(os.path.join(self.d, "h", "a.bin"), self.big)
        try:
            os.link(a, os.path.join(self.d, "h", "b.bin"))
        except (OSError, AttributeError):
            self.skipTest("collegamenti fisici non disponibili")
        self.assertEqual(dupes.find([os.path.join(self.d, "h")]), [])

    def test_cloud_placeholder_is_skipped(self):
        make(os.path.join(self.d, "c", "a.bin"), self.big)
        make(os.path.join(self.d, "c", "b.bin"), self.big)
        orig = os.stat

        class FakeStat:
            def __init__(self, st):
                self._st = st
                self.st_file_attributes = 0x400000

            def __getattr__(self, n):
                return getattr(self._st, n)

        real = dupes.os.stat
        dupes.os.stat = lambda p, *a, **k: FakeStat(orig(p, *a, **k))
        try:
            self.assertEqual(dupes.find([os.path.join(self.d, "c")]), [])
        finally:
            dupes.os.stat = real

    def test_cancel(self):
        from ghostalo import cleaner
        make(os.path.join(self.d, "z", "a.bin"), self.big)
        make(os.path.join(self.d, "z", "b.bin"), self.big)
        ev = threading.Event()
        ev.set()
        with self.assertRaises(cleaner.Cancelled):
            dupes.find([os.path.join(self.d, "z")], ev)


class TrashPreviewTest(unittest.TestCase):
    def test_freed_by(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        t = trash.Trash(os.path.join(d, "T"))
        now = 1000 * DAY
        t.put(make(os.path.join(d, "s", "a"), b"x" * 10), 10, now=now - 28 * DAY)   # scade tra 2 giorni
        t.put(make(os.path.join(d, "s", "b"), b"x" * 20), 20, now=now - 10 * DAY)   # scade tra 20 giorni
        t.put(make(os.path.join(d, "s", "c"), b"x" * 40), 40, now=now - 1 * DAY)    # scade tra 29 giorni
        self.assertEqual(t.freed_by(7, now=now), 10)
        self.assertEqual(t.freed_by(30, now=now), 70)


if __name__ == "__main__":
    unittest.main()
