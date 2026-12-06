"""Prove: pulizia approfondita, cartelle vuote, programmi, file sensibili, cancellazione sicura, pulizia automatica."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from ghostalo import apps, auto, cleaner, clutter, schedule, sensitive, settings, tools, trash, wipe, winutil  # noqa: E402
from ghostalo.i18n import set_italian  # noqa: E402

DAY = 86400


def make(path, data=b"x", mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


class Base(unittest.TestCase):
    def setUp(self):
        set_italian(True)
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = {k: os.path.join(self.d, k) for k in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "WINDIR", "PROGRAMDATA")}
        self.env["TEMP"] = os.path.join(self.env["LOCALAPPDATA"], "Temp")
        os.makedirs(self.env["TEMP"])


class DeepCleanTest(Base):
    def keys(self, admin):
        return [c.key for c in cleaner.build_categories(self.env, admin=admin)]

    def test_system_items_only_with_admin(self):
        self.assertNotIn("wupdate", self.keys(False))
        self.assertNotIn("syslogs", self.keys(False))
        self.assertNotIn("memdump", self.keys(False))
        for k in ("wupdate", "syslogs", "memdump"):
            self.assertIn(k, self.keys(True))
        self.assertTrue(all(c.admin for c in cleaner.build_categories(self.env, admin=True) if c.key in ("wupdate", "syslogs", "memdump")))

    def test_app_and_shader_caches_found(self):
        L, R = self.env["LOCALAPPDATA"], self.env["APPDATA"]
        make(os.path.join(R, "discord", "Cache", "f1"), b"a" * 10)
        make(os.path.join(R, "discord", "Local Storage", "tokens"), b"b" * 10)  # NON è cache: da non toccare
        make(os.path.join(L, "D3DSCache", "s1"), b"c" * 10)
        make(os.path.join(L, "NVIDIA", "DXCache", "n1"), b"d" * 10)
        cats = cleaner.scan(cleaner.build_categories(self.env, admin=False))
        found = {c.key: [i.path for i in c.items] for c in cats}
        self.assertEqual(len(found["appcache"]), 1)
        self.assertNotIn("tokens", found["appcache"][0])
        self.assertEqual(len(found["shader"]), 2)

    def test_system_logs_only_old_and_memdump_exact(self):
        W, P = self.env["WINDIR"], self.env["PROGRAMDATA"]
        old = make(os.path.join(W, "Temp", "old.tmp"), b"1", mtime=1)
        make(os.path.join(W, "Temp", "new.tmp"), b"1", mtime=None)
        make(os.path.join(W, "MEMORY.DMP"), b"x" * 100)
        make(os.path.join(W, "notepad.exe"), b"x")  # file di Windows: mai
        make(os.path.join(W, "SoftwareDistribution", "Download", "u1"), b"z" * 5)
        make(os.path.join(P, "Microsoft", "Windows", "WER", "ReportArchive", "r1"), b"r", mtime=1)
        cats = {c.key: c for c in cleaner.scan(cleaner.build_categories(self.env, admin=True))}
        paths = [i.path for c in cats.values() for i in c.items]
        self.assertIn(old, paths)
        self.assertFalse([p for p in paths if p.endswith("new.tmp") or p.endswith("notepad.exe")])
        self.assertEqual([os.path.basename(i.path) for i in cats["memdump"].items], ["MEMORY.DMP"])
        self.assertEqual(len(cats["wupdate"].items), 1)

    def test_broken_shortcuts_category_uses_clutter(self):
        make(os.path.join(self.env["USERPROFILE"], "Desktop", "vecchio.lnk"), b"l", mtime=5)
        lnk = os.path.join(self.env["USERPROFILE"], "Desktop", "vecchio.lnk")
        with mock.patch.object(clutter, "find_broken_shortcuts", lambda roots, cancel=None: [(lnk, 1, 5, "C:\\x.exe")]):
            cats = {c.key: c for c in cleaner.scan(cleaner.build_categories(self.env, admin=False))}
        self.assertEqual([i.path for i in cats["brokenlnk"].items], [lnk])

    def test_delete_system_items_goes_to_trash(self):
        W = self.env["WINDIR"]
        p = make(os.path.join(W, "SoftwareDistribution", "Download", "u1"), b"z" * 5)
        cats = cleaner.scan(cleaner.build_categories(self.env, admin=True))
        t = trash.Trash(os.path.join(self.d, "T"))
        res = cleaner.delete(cats, trash=t)
        self.assertEqual(res.trashed, 5)
        self.assertFalse(os.path.exists(p))


class ClutterTest(Base):
    def test_empty_dirs_outermost_and_never_root(self):
        r = os.path.join(self.d, "r")
        for p in ("a/b/c", "a/x", "k/e1/e2", "z"):
            os.makedirs(os.path.join(r, p))
        make(os.path.join(r, "a", "x", "file"))
        make(os.path.join(r, "k", "doc.txt"))
        found = sorted(os.path.relpath(x, r).replace(os.sep, "/") for x in clutter.find_empty_dirs([r]))
        self.assertEqual(found, ["a/b", "k/e1", "z"])
        n = clutter.remove_empty_dirs(clutter.find_empty_dirs([r]), [r])
        self.assertEqual(n, 3)
        self.assertTrue(os.path.exists(os.path.join(r, "a", "x", "file")))
        self.assertTrue(os.path.exists(os.path.join(r, "k", "doc.txt")))
        self.assertTrue(os.path.isdir(r))

    def test_remove_refuses_outside_roots_and_non_empty(self):
        r = os.path.join(self.d, "r")
        other = os.path.join(self.d, "other")
        os.makedirs(other)
        os.makedirs(os.path.join(r, "e"))
        self.assertEqual(clutter.remove_empty_dirs([other], [r]), 0)
        self.assertTrue(os.path.isdir(other))
        make(os.path.join(r, "full", "f"))
        self.assertEqual(clutter.remove_empty_dirs([os.path.join(r, "full")], [r]), 0)
        self.assertTrue(os.path.exists(os.path.join(r, "full", "f")))

    def test_broken_shortcuts_only_local_missing_targets(self):
        a = make(os.path.join(self.d, "L", "a.lnk"))
        b = make(os.path.join(self.d, "L", "b.lnk"))
        c = make(os.path.join(self.d, "L", "c.lnk"))
        d = make(os.path.join(self.d, "L", "d.lnk"))
        good = make(os.path.join(self.d, "target.exe"))
        rows = [{"p": a, "t": "C:\\\\niente\\\\x.exe"}, {"p": b, "t": good}, {"p": c, "t": "\\\\\\\\server\\\\share\\\\f"}, {"p": d, "t": ""}]
        rows[0]["t"] = "Z:\\gone.exe"
        with mock.patch.object(clutter.winutil, "IS_WIN", True), \
                mock.patch.object(clutter.winutil, "powershell_json", lambda s, t=30: rows), \
                mock.patch.object(clutter, "_local_drive_exists", lambda p: p.startswith("Z:")):
            got = clutter.find_broken_shortcuts([os.path.join(self.d, "L")])
        self.assertEqual([g[0] for g in got], [a])

    def test_broken_shortcuts_not_windows(self):
        make(os.path.join(self.d, "L", "a.lnk"))
        with mock.patch.object(clutter.winutil, "IS_WIN", False):
            self.assertEqual(clutter.find_broken_shortcuts([os.path.join(self.d, "L")]), [])


class AppsTest(unittest.TestCase):
    def test_installed_filters_and_sorts(self):
        reg = {
            "A": {"DisplayName": "Grande", "EstimatedSize": 500000, "InstallDate": "20240131", "Publisher": "Ditta"},
            "B": {"DisplayName": "Piccolo", "EstimatedSize": 10},
            "C": {"DisplayName": "Componente", "SystemComponent": 1},
            "D": {"DisplayName": "Patch KB1", "ParentKeyName": "OperatingSystem"},
            "E": {"EstimatedSize": 5},
            "F": {"DisplayName": "Senza dimensione"},
        }

        def subkeys(h, p):
            return list(reg) if h == "HKLM" and "WOW6432Node" not in p else []

        def get(h, p, n):
            return reg[p.rsplit("\\", 1)[1]].get(n)

        with mock.patch.object(apps.winutil, "reg_subkeys", subkeys), mock.patch.object(apps.winutil, "reg_get", get):
            lst = apps.installed()
        self.assertEqual([a.name for a in lst], ["Grande", "Piccolo", "Senza dimensione"])
        self.assertEqual(lst[0].date, "2024-01-31")
        self.assertEqual(lst[0].size, 500000 * 1024)
        self.assertEqual(lst[2].size, 0)

    def test_registry_unavailable(self):
        with mock.patch.object(apps.winutil, "reg_subkeys", lambda h, p: []):
            self.assertEqual(apps.installed(), [])


class SensitiveTest(Base):
    def test_classify(self):
        set_italian(True)
        for n in ("id_rsa", "banca.kdbx", "Password banca.xlsx", "BACKUP_PASSPHRASE.txt", "wallet.dat", "chiave.pem", ".env", "Chiave BitLocker.txt"):
            self.assertIsNotNone(sensitive.classify(n), n)
        for n in ("foto.jpg", "relazione.docx", "setup.exe", "password.mp3", "musica.flac"):
            self.assertIsNone(sensitive.classify(n), n)

    def test_find_uses_names_only(self):
        h = os.path.join(self.d, "Downloads")
        make(os.path.join(h, "password banca.txt"), b"contenuto che non deve essere letto")
        make(os.path.join(h, "foto.jpg"))
        with mock.patch("builtins.open", side_effect=AssertionError("non si deve aprire nessun file")):
            hits = sensitive.find([h])
        self.assertEqual([os.path.basename(x.path) for x in hits], ["password banca.txt"])

    def test_english_reason(self):
        set_italian(False)
        try:
            self.assertEqual(sensitive.find([os.path.join(self.d, "nope")]), [])
            make(os.path.join(self.d, "D", "id_rsa"))
            self.assertEqual(sensitive.find([os.path.join(self.d, "D")])[0].reason, "Private SSH key")
        finally:
            set_italian(True)


class WipeTest(Base):
    def test_wipe_overwrites_then_removes(self):
        p = make(os.path.join(self.d, "s", "a.txt"), b"segretissimo" * 5000)
        seen = {}
        real_remove = os.remove

        def spy(path):
            seen["size_before_remove"] = os.path.getsize(path)
            real_remove(path)

        with mock.patch.object(wipe.os, "remove", spy), mock.patch.object(wipe.os, "urandom", wraps=os.urandom) as ur:
            ok, why = wipe.wipe_file(p, protected=[])
        self.assertTrue(ok, why)
        self.assertFalse(os.path.exists(p))
        self.assertEqual(os.listdir(os.path.join(self.d, "s")), [])
        self.assertEqual(seen["size_before_remove"], 0)
        self.assertTrue(ur.called)

    def test_refuses_system_missing_hardlink_symlink(self):
        sysd = os.path.join(self.d, "Windows")
        f = make(os.path.join(sysd, "x.dll"))
        self.assertEqual(wipe.wipe_file(f, protected=[sysd]), (False, "system"))
        self.assertTrue(os.path.exists(f))
        self.assertEqual(wipe.wipe_file(os.path.join(self.d, "nope"), protected=[]), (False, "missing"))
        a = make(os.path.join(self.d, "h", "a"))
        try:
            os.link(a, os.path.join(self.d, "h", "b"))
            self.assertEqual(wipe.wipe_file(a, protected=[]), (False, "hardlink"))
            self.assertTrue(os.path.exists(a))
        except (OSError, AttributeError):
            pass
        try:
            os.symlink(a, os.path.join(self.d, "h", "ln"))
            self.assertEqual(wipe.wipe_file(os.path.join(self.d, "h", "ln"), protected=[]), (False, "link"))
        except (OSError, AttributeError, NotImplementedError):
            pass

    def test_cancel_leaves_file(self):
        p = make(os.path.join(self.d, "c", "big"), b"x" * 3000)
        ev = threading.Event()
        ev.set()
        with self.assertRaises(cleaner.Cancelled):
            wipe.wipe_file(p, cancel=ev, protected=[])
        self.assertTrue(os.path.exists(p))

    def test_default_protected_dirs(self):
        with mock.patch.dict(os.environ, {"SystemRoot": os.path.join(self.d, "W")}):
            self.assertIn(os.path.join(self.d, "W"), wipe.system_dirs())


class AutoTest(Base):
    def test_auto_only_safe_categories_into_trash(self):
        base = os.path.join(self.d, "base")
        t1 = make(os.path.join(self.env["TEMP"], "x.tmp"), b"x" * 50, mtime=1)
        cookie = make(os.path.join(self.env["LOCALAPPDATA"], "Google", "Chrome", "User Data", "Default", "Network", "Cookies"), b"c")
        rec = make(os.path.join(self.env["APPDATA"], "Microsoft", "Windows", "Recent", "a.lnk"), b"r", mtime=1)
        dl = make(os.path.join(self.env["USERPROFILE"], "Downloads", "setup.exe"), b"s", mtime=1)
        with mock.patch.object(cleaner, "process_running", lambda c: []):
            res = auto.run(base, self.env, now=10 * DAY)
        self.assertEqual(res.trashed, 50)
        self.assertFalse(os.path.exists(t1))
        for keep in (cookie, rec, dl):
            self.assertTrue(os.path.exists(keep), keep)
        last = settings.load(base)["last_auto"]
        self.assertEqual(last["bytes"], 50)

    def test_auto_skips_running_programs(self):
        base = os.path.join(self.d, "base")
        c = make(os.path.join(self.env["LOCALAPPDATA"], "Google", "Chrome", "User Data", "Default", "Cache", "f"), b"c")
        with mock.patch.object(cleaner, "process_running", lambda cat: ["chrome.exe"] if cat.key == "browser" else []):
            auto.run(base, self.env)
        self.assertTrue(os.path.exists(c))


class ScheduleAndSettingsTest(Base):
    def test_settings_roundtrip_and_corrupt(self):
        b = os.path.join(self.d, "s")
        self.assertEqual(settings.load(b), {})
        self.assertTrue(settings.update(b, a=1))
        self.assertTrue(settings.update(b, b=2))
        self.assertEqual(settings.load(b), {"a": 1, "b": 2})
        with open(os.path.join(b, "settings.json"), "w") as f:
            f.write("{ rotto")
        self.assertEqual(settings.load(b), {})

    def test_no_schedule_from_source(self):
        self.assertIsNone(schedule.command())
        self.assertFalse(schedule.enable(7))

    def test_schedule_commands(self):
        calls = []
        with mock.patch.object(schedule.sys, "frozen", True, create=True), \
                mock.patch.object(schedule.sys, "executable", "C:\\Prog\\GhostALO.exe"), \
                mock.patch.object(schedule.winutil, "IS_WIN", True), \
                mock.patch.object(schedule.winutil, "run", lambda cmd, t=25: (calls.append(cmd), (0, ""))[1]):
            self.assertTrue(schedule.enable(7))
            self.assertFalse(schedule.enable(3))  # solo scelte previste
            self.assertTrue(schedule.is_enabled())
            self.assertTrue(schedule.disable())
        create = calls[0]
        self.assertIn("/TR", create)
        self.assertEqual(create[create.index("/TR") + 1], '"C:\\Prog\\GhostALO.exe" --auto-clean')
        self.assertEqual(create[create.index("/MO") + 1], "7")
        self.assertNotIn("/RU", create)  # niente account di sistema né password
        self.assertEqual(calls[1][:2], ["schtasks", "/Query"])
        self.assertEqual(calls[2][:2], ["schtasks", "/Delete"])


class ToolsTest(unittest.TestCase):
    def test_explorer_history_without_registry(self):
        with mock.patch.object(tools.winutil, "winreg", None):
            self.assertEqual(tools.clear_explorer_history(), 0)

    def test_clipboard_not_windows(self):
        with mock.patch.object(tools.winutil, "IS_WIN", False):
            self.assertFalse(tools.clear_clipboard())

    def test_flush_dns_result(self):
        with mock.patch.object(tools.winutil, "run", lambda c, t=25: (0, "")):
            self.assertTrue(tools.flush_dns())
        with mock.patch.object(tools.winutil, "run", lambda c, t=25: (None, "")):
            self.assertFalse(tools.flush_dns())


class TranslationsTest(unittest.TestCase):
    def test_every_literal_text_has_english(self):
        import ast
        from ghostalo.en import EN
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "ghostalo")
        missing = set()
        for fn in sorted(os.listdir(base)):
            if not fn.endswith(".py") or fn in ("en.py", "i18n.py"):
                continue
            with open(os.path.join(base, fn), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and getattr(n.func, "id", None) in ("tr", "trf") and n.args \
                        and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                    if n.args[0].value not in EN:
                        missing.add((fn, n.args[0].value))
        self.assertEqual(sorted(missing), [])


if __name__ == "__main__":
    unittest.main()
