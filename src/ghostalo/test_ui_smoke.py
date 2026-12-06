"""Prova l'interfaccia con un tkinter finto: scova errori di nomi e di logica in tutte le schermate."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))


class UiSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tk = mock.MagicMock()
        patcher = mock.patch.dict(sys.modules, {"tkinter": self.tk, "tkinter.messagebox": self.tk.messagebox})
        patcher.start()
        self.addCleanup(patcher.stop)
        import importlib
        import ghostalo
        sys.modules.pop("ghostalo.ui", None)
        if hasattr(ghostalo, "ui"):
            delattr(ghostalo, "ui")
        ui = importlib.import_module("ghostalo.ui")
        from ghostalo import cleaner
        from ghostalo.i18n import set_italian
        set_italian(True)
        self.ui = ui
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        env = {k: os.path.join(self.d, k) for k in ("LOCALAPPDATA", "APPDATA", "USERPROFILE")}
        env["TEMP"] = os.path.join(env["LOCALAPPDATA"], "Temp")
        os.makedirs(env["TEMP"])
        p = os.path.join(env["TEMP"], "old.tmp")
        with open(p, "wb") as f:
            f.write(b"x" * 100)
        os.utime(p, (1, 1))
        self.p = p
        mock.patch.object(cleaner, "default_env", lambda: env).start()
        from ghostalo import winutil
        mock.patch.object(winutil, "crash_dir", lambda: os.path.join(self.d, "crash")).start()
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(ui.App, "run_bg", lambda s, fn, done: done(fn(threading.Event()))).start()
        mock.patch.object(ui.App, "poll", lambda s: None).start()
        self.app = ui.App(mock.MagicMock())

    def texts(self):
        out = []
        for call in self.tk.Label.call_args_list:
            out.append(call.kwargs.get("text", ""))
        return "\n".join(out)

    def test_all_screens_render(self):
        a = self.app
        for fn in (a.show_menu, a.show_quick, a.show_security, a.show_privacy, a.show_clean_home,
                   a.show_big_home, a.show_trash, a.show_dupes_home, a.show_about):
            self.tk.reset_mock()
            fn()
            self.assertTrue(self.tk.Label.called or self.tk.Button.called)

    def test_error_results_render(self):
        a = self.app
        err = RuntimeError("boom")
        for fn in (a.render_quick, a.render_security, a.render_privacy, a.render_clean, a.render_big, a.render_deleted, a.render_dupes):
            fn(err)

    def test_clean_flow_deletes_after_confirm(self):
        a = self.app
        self.tk.messagebox.askyesno.return_value = True
        a.start_clean_scan()
        self.assertIn("File temporanei", self.texts() + "".join(str(c) for c in self.tk.Checkbutton.call_args_list))
        buttons = [c for c in self.tk.Button.call_args_list if "Elimina selezionati" in c.kwargs.get("text", "")]
        self.assertTrue(buttons)
        buttons[0].kwargs["command"]()
        self.assertFalse(os.path.exists(self.p))
        self.assertIn("Cestino di GhostALO", self.texts())

    def test_trash_screen_restore_and_empty(self):
        a = self.app
        self.tk.messagebox.askyesno.return_value = True
        a.start_clean_scan()
        [c for c in self.tk.Button.call_args_list if "Elimina selezionati" in c.kwargs.get("text", "")][0].kwargs["command"]()
        self.assertFalse(os.path.exists(self.p))
        self.tk.reset_mock()
        a.show_trash()
        self.assertIn("old.tmp", "".join(str(c) for c in self.tk.Checkbutton.call_args_list))
        # spunta la voce e ripristina
        cb = self.tk.Checkbutton.call_args_list[0].kwargs["command"]
        var = self.tk.BooleanVar.return_value
        var.get.return_value = True
        cb()
        [c for c in self.tk.Button.call_args_list if "Ripristina i selezionati" in c.kwargs.get("text", "")][0].kwargs["command"]()
        self.assertTrue(os.path.exists(self.p))

    def test_clean_flow_declined_keeps_file(self):
        a = self.app
        self.tk.messagebox.askyesno.return_value = False
        a.start_clean_scan()
        buttons = [c for c in self.tk.Button.call_args_list if "Elimina selezionati" in c.kwargs.get("text", "")]
        buttons[0].kwargs["command"]()
        self.assertTrue(os.path.exists(self.p))

    def test_quick_check_shows_changes_and_saves_report(self):
        from ghostalo import checks, winutil
        a = self.app
        sec = [checks.Check("ok", "Antivirus", "x")]
        p1 = checks.PrivacyReport()
        p1.tasks, p1.hosts = [], []
        a.render_quick((sec, p1))
        self.assertIn("Primo controllo", self.texts())
        p2 = checks.PrivacyReport()
        p2.tasks, p2.hosts = [], []
        p2.startup = [checks.Check("warn", "NuovoProgramma", "c:\\temp\\n.exe")]
        self.tk.reset_mock()
        a.render_quick((sec, p2))
        self.assertIn("NuovoProgramma", self.texts())
        out = os.path.join(self.d, "rapporto.txt")
        self.tk.filedialog.asksaveasfilename.return_value = out
        a.save_report()
        with open(out, encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("NuovoProgramma", txt)
        self.assertIn("non è stato inviato da nessuna parte", txt)

    def test_menu_reminder_for_old_check(self):
        import time
        from ghostalo import history, winutil
        history.save(winutil.crash_dir(), {"v": 1, "ts": time.time() - 45 * 86400, "kinds": [], "items": {}})
        self.tk.reset_mock()
        self.app.show_menu()
        self.assertIn("45 giorni fa", self.texts())

    def test_dupes_flow(self):
        env_home = os.path.join(self.d, "USERPROFILE")
        data = os.urandom(300 * 1024)
        a1 = os.path.join(env_home, "Downloads", "a.bin")
        a2 = os.path.join(env_home, "Documents", "a copia.bin")
        for p, m in ((a1, 100), (a2, 200)):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
            os.utime(p, (m, m))
        a = self.app
        self.tk.messagebox.askyesno.return_value = True
        a.start_dupes_scan()
        self.assertIn("si sprecano", self.texts())
        a.render_dupes(a.groups, True)  # tutte le copie tranne la più vecchia
        [c for c in self.tk.Button.call_args_list if "Elimina i selezionati" in c.kwargs.get("text", "")][-1].kwargs["command"]()
        self.assertTrue(os.path.exists(a1))
        self.assertFalse(os.path.exists(a2))

    def test_dupes_refuses_to_delete_every_copy(self):
        env_home = os.path.join(self.d, "USERPROFILE")
        data = os.urandom(300 * 1024)
        paths = [os.path.join(env_home, "Downloads", "a.bin"), os.path.join(env_home, "Documents", "b.bin")]
        for p in paths:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        a = self.app
        a.start_dupes_scan()
        # spunta tutte le copie, una per una, come farebbe l'utente
        self.tk.BooleanVar.return_value.get.return_value = True
        for c in self.tk.Checkbutton.call_args_list:
            c.kwargs["command"]()
        self.tk.messagebox.askyesno.return_value = True
        [c for c in self.tk.Button.call_args_list if "Elimina i selezionati" in c.kwargs.get("text", "")][0].kwargs["command"]()
        for p in paths:
            self.assertTrue(os.path.exists(p))
        self.assertTrue(self.tk.messagebox.showwarning.called)

    def test_english(self):
        from ghostalo.i18n import set_italian
        set_italian(False)
        self.tk.reset_mock()
        self.app.show_about()
        self.assertIn("Limits", self.texts())


if __name__ == "__main__":
    unittest.main()
