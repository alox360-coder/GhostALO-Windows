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
                   a.show_big_home, a.show_trash, a.show_dupes_home, a.show_tools, a.show_sensitive_home, a.show_wipe_home,
                   a.show_auto, a.show_privacy_tools, a.show_empty_home, a.show_about):
            self.tk.reset_mock()
            fn()
            self.assertTrue(self.tk.Label.called or self.tk.Button.called)

    def test_error_results_render(self):
        a = self.app
        err = RuntimeError("boom")
        for fn in (a.render_quick, a.render_security, a.render_privacy, a.render_clean, a.render_big, a.render_deleted, a.render_dupes, a.render_apps, a.render_sensitive, a.render_wiped, a.render_empty):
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

    def test_apps_screen(self):
        from ghostalo import apps
        a = self.app
        with mock.patch.object(apps, "installed", lambda: [apps.App("Programma Uno", "Ditta", "1.0", 2048 * 1024, "2024-05-01")]):
            a.show_apps()
        self.assertIn("Programma Uno", self.texts())
        self.assertIn("2.0 MB", self.texts())

    def test_sensitive_to_trash_and_secure_wipe(self):
        home = os.path.join(self.d, "USERPROFILE")
        f1 = os.path.join(home, "Downloads", "password banca.txt")
        f2 = os.path.join(home, "Desktop", "id_rsa")
        for p in (f1, f2):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b"segreto")
        a = self.app
        a.start_sensitive()
        self.assertIn("Trovati 2 file", self.texts())
        # spunta solo il primo file
        self.tk.BooleanVar.return_value.get.return_value = True
        self.tk.Checkbutton.call_args_list[0].kwargs["command"]()
        self.tk.messagebox.askyesno.return_value = True
        btn = lambda t: [c for c in self.tk.Button.call_args_list if t in c.kwargs.get("text", "")][-1].kwargs["command"]
        btn("Cancella in modo sicuro")()
        self.assertEqual(sum(os.path.exists(p) for p in (f1, f2)), 1)
        self.assertIn("Cancellati in modo sicuro: 1", self.texts())

    def test_wipe_declined_keeps_file(self):
        p = os.path.join(self.d, "x.txt")
        with open(p, "wb") as f:
            f.write(b"x")
        self.tk.messagebox.askyesno.return_value = False
        self.app.confirm_wipe([p])
        self.assertTrue(os.path.exists(p))

    def test_wipe_pick_dialog_flow(self):
        p = os.path.join(self.d, "y.txt")
        with open(p, "wb") as f:
            f.write(b"y")
        self.tk.filedialog.askopenfilenames.return_value = (p,)
        self.tk.messagebox.askyesno.return_value = True
        self.app.pick_wipe()
        self.assertFalse(os.path.exists(p))

    def test_auto_screen_not_frozen_and_run_now(self):
        a = self.app
        a.show_auto()
        self.assertIn("solo nel programma installato", self.texts())
        a.auto_now()
        self.assertIn("Spostati nel Cestino di GhostALO", self.texts())  # old.tmp della prova
        self.assertFalse(os.path.exists(self.p))

    def test_empty_folders_flow(self):
        home = os.path.join(self.d, "USERPROFILE")
        os.makedirs(os.path.join(home, "Documents", "vuota"))
        keep = os.path.join(home, "Documents", "piena", "f.txt")
        os.makedirs(os.path.dirname(keep))
        with open(keep, "w") as f:
            f.write("x")
        self.tk.messagebox.askyesno.return_value = True
        a = self.app
        a.start_empty()
        self.assertIn("Trovate 1 cartelle vuote", self.texts())
        [c for c in self.tk.Button.call_args_list if "Togli le cartelle vuote" in c.kwargs.get("text", "")][-1].kwargs["command"]()
        self.assertFalse(os.path.exists(os.path.join(home, "Documents", "vuota")))
        self.assertTrue(os.path.exists(keep))

    def test_clean_offers_admin_when_not_admin(self):
        from ghostalo import winutil
        with mock.patch.object(winutil, "is_admin", lambda: False):
            self.app.show_clean_home()
        self.assertIn("richiede i permessi di amministratore", self.texts())
        self.assertTrue([c for c in self.tk.Button.call_args_list if "Riapri come amministratore" in c.kwargs.get("text", "")])

    def test_auto_clean_argument_runs_without_window(self):
        from ghostalo import auto
        with mock.patch.object(sys, "argv", ["GhostALO.exe", "--auto-clean"]), mock.patch.object(auto, "run") as r:
            self.ui.main()
        r.assert_called_once()
        self.tk.Tk.assert_not_called()

    def test_english(self):
        from ghostalo.i18n import set_italian
        set_italian(False)
        self.tk.reset_mock()
        self.app.show_about()
        self.assertIn("Limits", self.texts())


if __name__ == "__main__":
    unittest.main()
