"""Prova il cestino di GhostALO: sposta, ripristina, svuota da solo, e non tocca file fuori dal cestino."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from ghostalo import cleaner, trash  # noqa: E402

DAY = 86400


def make(path, size=100, mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


class TrashTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.t = trash.Trash(os.path.join(self.d, "Trash"))

    def test_put_and_restore(self):
        p = make(os.path.join(self.d, "src", "a.tmp"), 123)
        self.assertTrue(self.t.put(p, 123, "temp"))
        self.t.flush()
        self.assertFalse(os.path.exists(p))
        t2 = trash.Trash(self.t.base)  # nuova istanza: legge l'elenco dal disco
        es = t2.entries()
        self.assertEqual(len(es), 1)
        self.assertEqual(t2.total(), (1, 123))
        ok, dest = t2.restore(es[0]["id"])
        self.assertTrue(ok)
        self.assertEqual(dest, os.path.abspath(p))
        self.assertTrue(os.path.exists(p))
        self.assertEqual(t2.total(), (0, 0))

    def test_restore_does_not_overwrite(self):
        p = make(os.path.join(self.d, "src", "a.txt"), 10)
        self.t.put(p, 10)
        make(p, 5)  # nel frattempo un altro file con lo stesso nome
        ok, dest = self.t.restore(self.t.entries()[0]["id"])
        self.assertTrue(ok)
        self.assertNotEqual(dest, os.path.abspath(p))
        self.assertIn("ripristinato", dest)
        self.assertEqual(os.path.getsize(p), 5)
        self.assertEqual(os.path.getsize(dest), 10)

    def test_restore_recreates_missing_folder(self):
        p = make(os.path.join(self.d, "gone", "deep", "a.txt"), 10)
        self.t.put(p, 10)
        shutil.rmtree(os.path.join(self.d, "gone"))
        ok, dest = self.t.restore(self.t.entries()[0]["id"])
        self.assertTrue(ok)
        self.assertTrue(os.path.exists(dest))

    def test_purge_removes_only_old(self):
        now = 1000 * DAY
        a = make(os.path.join(self.d, "s", "old.tmp"), 10)
        b = make(os.path.join(self.d, "s", "new.tmp"), 20)
        self.t.put(a, 10, now=now - 40 * DAY)
        self.t.put(b, 20, now=now - 2 * DAY)
        n, freed = self.t.purge(30, now=now)
        self.assertEqual((n, freed), (1, 10))
        self.assertEqual([e["name"] for e in self.t.entries()], ["new.tmp"])

    def test_default_and_set_days(self):
        self.assertEqual(self.t.days(), 30)
        self.assertTrue(self.t.set_days(7))
        self.assertEqual(self.t.days(), 7)
        self.assertFalse(self.t.set_days(5))
        self.assertEqual(self.t.days(), 7)

    def test_empty(self):
        for i in range(3):
            self.t.put(make(os.path.join(self.d, "s", "f%d" % i), 10), 10)
        n, b = self.t.empty()
        self.assertEqual((n, b), (3, 30))
        self.assertEqual(self.t.total(), (0, 0))
        self.assertEqual(os.listdir(self.t.files), [])

    def test_tampered_index_cannot_delete_outside_files(self):
        victim = make(os.path.join(self.d, "precious.txt"), 50)
        os.makedirs(self.t.base, exist_ok=True)
        with open(self.t.index_path, "w") as f:
            json.dump({"items": [{"id": "x", "orig": victim, "name": "../precious.txt", "size": 50, "ts": 1}]}, f)
        t = trash.Trash(self.t.base)
        t.purge(30, now=1000 * DAY)
        t.remove("x")
        t.empty()
        self.assertTrue(os.path.exists(victim))

    def test_restore_refuses_target_inside_trash(self):
        os.makedirs(self.t.files, exist_ok=True)
        make(os.path.join(self.t.files, "x__a.txt"), 5)
        with open(self.t.index_path, "w") as f:
            json.dump({"items": [{"id": "x", "orig": os.path.join(self.t.files, "evil.txt"), "name": "a.txt", "size": 5, "ts": 1}]}, f)
        ok, _ = trash.Trash(self.t.base).restore("x")
        self.assertFalse(ok)

    def test_corrupt_index_is_set_aside(self):
        os.makedirs(self.t.base, exist_ok=True)
        with open(self.t.index_path, "w") as f:
            f.write("{ non json")
        t = trash.Trash(self.t.base)
        self.assertEqual(t.entries(), [])
        self.assertTrue(os.path.exists(self.t.index_path + ".bad"))
        p = make(os.path.join(self.d, "s", "a"), 5)
        self.assertTrue(t.put(p, 5))

    def test_orphans_are_purged_when_old(self):
        os.makedirs(self.t.files, exist_ok=True)
        orphan = make(os.path.join(self.t.files, "zz__orphan"), 7, mtime=1)
        fresh = make(os.path.join(self.t.files, "yy__fresh"), 7)
        self.t.purge(30)
        self.assertFalse(os.path.exists(orphan))
        self.assertTrue(os.path.exists(fresh))

    def test_many_files_flush_in_batches(self):
        for i in range(trash.FLUSH_EVERY + 5):
            self.t.put(make(os.path.join(self.d, "s", "f%d" % i), 1), 1)
        self.assertTrue(os.path.exists(self.t.index_path))  # già scritto a metà lavoro
        self.t.flush()
        self.assertEqual(len(trash.Trash(self.t.base).entries()), trash.FLUSH_EVERY + 5)


class CleanerWithTrashTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.temp = os.path.join(self.d, "Temp")
        self.t = trash.Trash(os.path.join(self.d, "Trash"))

    def cat(self, name, mode="delete", size=300):
        p = make(os.path.join(self.temp, name), size, mtime=1)
        c = cleaner.Category("temp", "t", "h", mode, True, [self.temp])
        c.items = [cleaner.Item(p, size, 1.0)]
        return c, p

    def test_delete_moves_to_trash(self):
        c, p = self.cat("a.tmp")
        res = cleaner.delete([c], trash=self.t)
        self.assertEqual(res.trashed, 300)
        self.assertEqual(res.freed, 0)
        self.assertFalse(os.path.exists(p))
        self.assertEqual(self.t.total(), (1, 300))

    def test_recycle_mode_also_goes_to_trash(self):
        c, p = self.cat("big.iso", "recycle", 1000)
        res = cleaner.delete([c], trash=self.t)
        self.assertEqual(res.trashed, 1000)
        self.assertEqual(res.recycled, 0)

    def test_failed_move_never_deletes_for_good(self):
        c, p = self.cat("a.tmp")
        self.t.put = lambda *a, **k: False
        res = cleaner.delete([c], trash=self.t)
        self.assertEqual(res.failed, 1)
        self.assertTrue(os.path.exists(p))

    def test_changed_file_is_not_moved(self):
        c, p = self.cat("a.tmp")
        make(p, 999)
        res = cleaner.delete([c], trash=self.t)
        self.assertEqual(res.changed, 1)
        self.assertTrue(os.path.exists(p))


if __name__ == "__main__":
    unittest.main()
