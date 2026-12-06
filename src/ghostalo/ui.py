"""Interfaccia in stile terminale (verde su nero). Le scansioni girano in un thread a parte."""
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from . import (VERSION, apps, auto, checks, cleaner, clutter, dupes, history, report, schedule, sensitive,
               settings, tools, trash, winutil, wipe)
from .i18n import tr, trf

BG = "#000000"
GREEN = "#00FF41"
DARK = "#00E63B"
GREY = "#00A329"
ORANGE = "#FFB000"
RED = "#FF3B30"
FONT = ("Consolas", 11)
FONT_B = ("Consolas", 11, "bold")
WRAP = 820


def fmt(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0


def new_trash():
    return trash.Trash(os.path.join(winutil.crash_dir(), "Trash"))


def items(n):
    return tr("1 elemento") if n == 1 else trf("%s elementi", n)


class App:
    def __init__(self, root):
        self.root = root
        root.title("GhostALO")
        try:
            root.iconbitmap(winutil.resource_path("ghostalo.ico"))
        except Exception:
            pass
        root.configure(bg=BG)
        root.geometry("900x720")
        root.minsize(760, 520)
        self.q = queue.Queue()
        self.cancel = threading.Event()
        self.token = 0
        self.screen = "menu"
        self.canvas = tk.Canvas(root, bg=BG, highlightthickness=0)
        self.bar = tk.Scrollbar(root, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.box = tk.Frame(self.canvas, bg=BG)
        self.win = self.canvas.create_window((0, 0), window=self.box, anchor="nw")
        self.box.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        root.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))
        root.report_callback_exception = self.on_error
        self.poll()
        self.show_menu()

    # ---------- infrastruttura ----------

    def poll(self):
        try:
            while True:
                fn = self.q.get_nowait()
                fn()
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def run_bg(self, fn, done):
        """Esegue fn in un thread; done(risultato) gira nel thread dell'interfaccia."""
        self.cancel.set()
        self.cancel = threading.Event()
        cancel = self.cancel
        my = self.token

        def job():
            try:
                res = fn(cancel)
            except cleaner.Cancelled:
                return
            except Exception as e:  # mai bloccare l'interfaccia
                res = e
            self.q.put(lambda: done(res) if my == self.token else None)

        threading.Thread(target=job, daemon=True).start()

    def on_error(self, exc, val, tb):
        import traceback
        txt = "".join(traceback.format_exception(exc, val, tb))
        path = os.path.join(winutil.crash_dir(), "crash.txt")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("GhostALO %s\n%s\n\n%s" % (VERSION, time.ctime(), txt))
        except OSError:
            path = "?"
        messagebox.showerror("GhostALO", tr("Si è verificato un errore. Il rapporto è salvato qui (non è stato inviato da nessuna parte):") + "\n" + path)

    def reset(self):
        self.token += 1
        self.cancel.set()
        for w in self.box.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)

    def label(self, text, color=DARK, bold=False, size=11, pad=4):
        lb = tk.Label(self.box, text=text, fg=color, bg=BG, justify="left", anchor="w",
                      font=("Consolas", size, "bold" if bold else "normal"), wraplength=WRAP)
        lb.pack(fill="x", padx=16, pady=pad)
        return lb

    def title(self, s):
        self.label("> %s_" % s, GREEN, True, 20, 6)
        self.label("=" * 60, GREY, False, 10, 0)

    def section(self, s):
        self.label("## %s ##" % s, GREEN, True, 13, 10)

    def button(self, text, action):
        b = tk.Button(self.box, text=text, command=action, fg=GREEN, bg=BG, activebackground="#004D14",
                      activeforeground=GREEN, relief="solid", bd=1, anchor="w", justify="left",
                      font=FONT_B, padx=10, pady=6, cursor="hand2")
        b.pack(fill="x", padx=16, pady=5)
        return b

    def check(self, text, value, on_change):
        var = tk.BooleanVar(value=value)

        def changed():
            on_change(var.get())

        cb = tk.Checkbutton(self.box, text=text, variable=var, command=changed, fg=GREEN, bg=BG,
                            selectcolor=BG, activebackground=BG, activeforeground=GREEN, anchor="w",
                            justify="left", font=FONT_B, wraplength=WRAP)
        cb.pack(fill="x", padx=16, pady=3)
        return var

    def back(self):
        self.button(tr("[<] Menu principale"), self.show_menu)

    # ---------- menu ----------

    def show_menu(self):
        self.reset()
        self.screen = "menu"
        self.label("> GhostALO_", GREEN, True, 26, 4)
        self.label(tr("Versione") + " " + VERSION + " (beta) - " + tr("per Windows"), GREY, False, 10, 1)
        self.label(tr("Tutto resta nel computer: nessun dato viene inviato."), GREY, False, 10, 1)
        self.label("=" * 60, GREY, False, 10, 0)
        d = history.days_since(history.load_last(winutil.crash_dir()))
        if d is None:
            self.label(tr("[i] Non hai ancora fatto un controllo: premi CONTROLLO RAPIDO."), ORANGE, False, 10, 4)
        elif d >= history.REMIND_AFTER_DAYS:
            self.label(trf("[!] L'ultimo controllo è di %s giorni fa: conviene rifarlo.", d), ORANGE, True, 10, 4)
        else:
            self.label(tr("Ultimo controllo: oggi.") if d == 0 else trf("Ultimo controllo: %s giorni fa.", d), GREY, False, 10, 4)
        self.button(tr("[>] CONTROLLO RAPIDO\n     un clic: sicurezza e privacy del PC"), self.show_quick)
        self.button(tr("[S] Sicurezza del computer\n     antivirus, firewall, aggiornamenti, cifratura"), self.show_security)
        self.button(tr("[P] Controllo privacy\n     avvio automatico, accesso remoto, estensioni, proxy"), self.show_privacy)
        self.button(tr("[C] Pulizia\n     temporanei, cache, cookie, file recenti"), self.show_clean_home)
        self.button(tr("[G] File grandi e vecchi\n     trova i file che occupano più spazio"), self.show_big_home)
        self.button(tr("[D] File duplicati\n     copie identiche: ne tieni una, le altre vanno nel cestino"), self.show_dupes_home)
        self.button(tr("[T] Cestino di GhostALO\n     ripristina i file eliminati dalla pulizia"), self.show_trash)
        self.button(tr("[+] Altri strumenti\n     programmi installati, file sensibili, cancellazione sicura, pulizia automatica"), self.show_tools)
        self.button(tr("[?] Informazioni e limiti"), self.show_about)

    # ---------- controllo rapido ----------

    def show_quick(self):
        self.reset()
        self.screen = "quick"
        self.title(tr("CONTROLLO_RAPIDO"))
        self.label(tr("Controllo il computer…"), GREY)

        def work(cancel):
            return checks.run_security(), checks.run_privacy()

        self.run_bg(work, self.render_quick)

    def render_quick(self, res):
        self.reset()
        self.screen = "quickReport"
        self.title(tr("CONTROLLO_RAPIDO"))
        if isinstance(res, Exception):
            self.label(tr("Non sono riuscito a completare il controllo."), RED)
            self.button(tr("[>] Riprova"), self.show_quick)
            self.back()
            return
        sec, priv = res
        base = winutil.crash_dir()
        prev = history.load_last(base)
        snap = history.snapshot(sec, priv)
        changes = history.diff(prev, snap)
        history.save(base, snap)
        self.last_quick = (sec, priv, changes, prev["ts"] if prev else None)
        rows = [c for c in sec if c.status in ("warn", "bad", "info")]
        rows += priv.findings()
        rows.sort(key=lambda c: -checks.RANK[c.status])
        na = [c for c in sec if c.status == "na"]
        worst = max([checks.RANK[c.status] for c in rows] or [0])
        incomplete = len(na) >= 3 or priv.incomplete()
        if worst >= 3:
            self.label(tr("[XX] PROBLEMI DA RISOLVERE"), RED, True, 18, 8)
        elif worst >= 2:
            self.label(tr("[!!] DA VERIFICARE") + " (%d)" % len(rows), ORANGE, True, 18, 8)
            self.label(tr("Segnali che richiedono un controllo tuo: non sono la prova di un'infezione."), GREY, False, 10, 2)
        elif incomplete:
            self.label(tr("[??] CONTROLLO INCOMPLETO"), ORANGE, True, 18, 8)
        else:
            self.label(tr("[OK] NESSUN SEGNALE RILEVATO"), GREEN, True, 18, 8)
        self.section(tr("CAMBIAMENTI DALL'ULTIMO CONTROLLO"))
        if prev is None:
            self.label(tr("Primo controllo: l'ho salvato (solo nel tuo computer) per confrontarlo la prossima volta."), GREY, False, 10, 2)
        else:
            self.label(tr("Controllo precedente: ") + time.strftime("%Y-%m-%d %H:%M", time.localtime(prev["ts"])), GREY, False, 10, 2)
            if not changes:
                self.label(tr("Nessun cambiamento."), GREEN, False, 11, 2)
            for c in changes[:30]:
                col = ORANGE if c.change in ("worse", "new", "changed") else (GREEN if c.change == "better" else GREY)
                self.label(history.describe(c), col, False, 10, 3)
            if len(changes) > 30:
                self.label(trf("… e altri %s cambiamenti (nel rapporto salvato).", len(changes) - 30), GREY, False, 10, 2)
        self.section(tr("CONTROLLI ESEGUITI"))
        done = [c for c in sec if c.status != "na"]
        self.label("[v] " + trf("Sicurezza del computer: %s controlli completati", len(done)), GREY, False, 10, 1)
        if na:
            self.label("[--] " + trf("%s controlli non verificabili (di solito servono i permessi di amministratore)", len(na)), ORANGE, False, 10, 1)
        self.label("[v] " + tr("Privacy: avvio automatico, attività pianificate, accesso remoto, estensioni, file hosts, proxy"), GREY, False, 10, 1)
        for c in rows:
            col = RED if c.status == "bad" else (ORANGE if c.status == "warn" else DARK)
            self.label(("[XX] " if c.status == "bad" else "[!!] " if c.status == "warn" else "[i] ") + c.title + ("\n   " + c.detail if c.detail else ""), col, False, 11, 4)
        self.label(tr("Nessun segnale non significa nessun virus: questo programma non è un antivirus e non ha un database di malware."), GREY, False, 10, 8)
        self.button(tr("[>] Salva il rapporto in un file"), self.save_report)
        self.button(tr("[>] Dettagli sicurezza"), self.show_security)
        self.button(tr("[>] Dettagli privacy"), self.show_privacy)
        self.button(tr("[>] Ripeti controllo"), self.show_quick)
        self.back()

    def save_report(self):
        last = getattr(self, "last_quick", None)
        if not last:
            return
        sec, priv, changes, pts = last
        text = report.build(sec, priv, changes, VERSION, previous_ts=pts)
        path = filedialog.asksaveasfilename(title=tr("Salva il rapporto"), defaultextension=".txt",
                                            initialfile="GhostALO-rapporto-%s.txt" % time.strftime("%Y-%m-%d"),
                                            filetypes=[(tr("File di testo"), "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            messagebox.showinfo("GhostALO", tr("Rapporto salvato qui (non è stato inviato da nessuna parte):") + "\n" + path)
        except OSError:
            messagebox.showerror("GhostALO", tr("Non sono riuscito a salvare il file."))

    # ---------- sicurezza ----------

    def show_security(self):
        self.reset()
        self.screen = "security"
        self.title(tr("SICUREZZA_DEL_COMPUTER"))
        self.label(tr("Controllo…"), GREY)
        self.run_bg(lambda cancel: checks.run_security(), self.render_security)

    def render_security(self, res):
        self.reset()
        self.title(tr("SICUREZZA_DEL_COMPUTER"))
        if isinstance(res, Exception):
            self.label(tr("Non sono riuscito a completare il controllo."), RED)
            self.back()
            return
        tag = {"ok": "[OK] ", "info": "[i]  ", "warn": "[!!] ", "bad": "[XX] ", "na": "[--] "}
        col = {"ok": GREEN, "info": DARK, "warn": ORANGE, "bad": RED, "na": GREY}
        for c in res:
            self.label(tag[c.status] + c.title + "\n     " + c.detail, col[c.status], False, 11, 5)
        if not winutil.is_admin():
            self.label(tr("Alcuni controlli sono più completi se avvii il programma come amministratore (clic destro > Esegui come amministratore)."), GREY, False, 10, 8)
        self.button(tr("[>] Ripeti controllo"), self.show_security)
        self.back()

    # ---------- privacy ----------

    def show_privacy(self):
        self.reset()
        self.screen = "privacy"
        self.title(tr("CONTROLLO_PRIVACY"))
        self.label(tr("Controllo…"), GREY)
        self.run_bg(lambda cancel: checks.run_privacy(), self.render_privacy)

    def render_privacy(self, r):
        self.reset()
        self.title(tr("CONTROLLO_PRIVACY"))
        if isinstance(r, Exception):
            self.label(tr("Non sono riuscito a completare il controllo."), RED)
            self.back()
            return
        self.label(tr("Sono indizi, non prove: molti programmi legittimi si avviano da soli o permettono l'accesso remoto."), GREY, False, 10, 4)
        self.section(tr("DA VERIFICARE"))
        f = r.findings()
        if not f:
            self.label(tr("Nessun segnale evidente."), GREEN)
        for c in f:
            self.label(("[!!] " if c.status in ("warn", "bad") else "[i] ") + c.title + ("\n     " + c.detail if c.detail else ""), ORANGE if c.status in ("warn", "bad") else DARK, False, 11, 4)
        self.section(tr("PROGRAMMI ALL'AVVIO") + " (%d)" % len(r.startup))
        for c in r.startup:
            self.label("- " + c.title + "\n    " + c.detail, ORANGE if c.status == "warn" else GREY, False, 10, 2)
        self.section(tr("ATTIVITÀ PIANIFICATE (NON MICROSOFT)"))
        if r.tasks is None:
            self.label("[--] " + tr("Non verificabile."), GREY)
        elif not r.tasks:
            self.label(tr("Nessuna."), GREY)
        for c in (r.tasks or []):
            self.label("- " + c.title + "\n    " + c.detail, ORANGE if c.status == "warn" else GREY, False, 10, 2)
        self.section(tr("ESTENSIONI DEL BROWSER"))
        if not r.extensions:
            self.label(tr("Nessuna estensione trovata (Chrome, Edge, Brave)."), GREY)
        for c in r.extensions:
            self.label("- " + c.title + " - " + c.detail, DARK if c.status == "info" else GREY, False, 10, 2)
        self.section(tr("PROXY"))
        if r.proxy:
            self.label(r.proxy.detail, ORANGE if r.proxy.status == "warn" else GREY)
        self.button(tr("[>] Ripeti controllo"), self.show_privacy)
        self.back()

    # ---------- pulizia ----------

    def show_clean_home(self):
        self.reset()
        self.screen = "cleanHome"
        self.title(tr("PULIZIA"))
        self.label(tr("Cerca file inutili e mostra cosa occupano. Prima di eliminare vedi l'elenco e ti viene chiesta conferma. Quello che elimini non sparisce subito: va nel Cestino di GhostALO, dove resta per qualche giorno e puoi ripristinarlo."), GREY, False, 11, 4)
        if winutil.is_admin():
            self.label(tr("[ok] Hai i permessi di amministratore: la scansione include anche le voci di sistema."), GREEN, False, 10, 2)
        else:
            self.label(tr("La pulizia approfondita di Windows (aggiornamenti scaricati, registri di sistema, dump di memoria) richiede i permessi di amministratore."), GREY, False, 10, 2)
            self.button(tr("[>] Riapri come amministratore"), self.ask_admin)
        if os.path.isdir(os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, "Windows.old")):
            self.label(tr("Esiste la cartella Windows.old (la vecchia versione di Windows, di solito molti GB). GhostALO non la tocca: toglierla in sicurezza spetta alla pulizia di Windows."), ORANGE, False, 10, 4)
            self.button(tr("[>] Apri Archiviazione di Windows"), lambda: winutil.open_path("ms-settings:storagesense"))
        self.button(tr("[>] Avvia scansione"), self.start_clean_scan)
        self.back()

    def ask_admin(self):
        if messagebox.askyesno("GhostALO", tr("GhostALO si chiuderà e si riaprirà con i permessi di amministratore: Windows ti chiederà conferma. Continuare?")):
            if winutil.relaunch_as_admin():
                self.root.destroy()
            else:
                messagebox.showerror("GhostALO", tr("Non è stato possibile riaprire il programma come amministratore."))

    def start_clean_scan(self):
        self.reset()
        self.screen = "cleanScan"
        self.title(tr("PULIZIA"))
        self.label(tr("Scansione in corso…"), GREY)
        self.button(tr("[x] Annulla"), self.show_clean_home)

        def work(cancel):
            cats = cleaner.build_categories()
            return cleaner.scan(cats, cancel)

        self.run_bg(work, self.render_clean)

    def render_clean(self, cats):
        self.reset()
        self.screen = "cleanReport"
        self.title(tr("RISULTATO_PULIZIA"))
        if isinstance(cats, Exception):
            self.label(tr("Non sono riuscito a completare la scansione."), RED)
            self.button(tr("[>] Riprova"), self.start_clean_scan)
            self.back()
            return
        if not cats:
            self.label(tr("Non ho trovato niente da pulire."), GREEN, True, 14)
            self.back()
            return
        self.label(tr("Spunta ciò che vuoi eliminare."), GREY, False, 10, 2)
        total = self.label("", ORANGE, True, 11, 6)
        state = {c.key: c.checked for c in cats}

        def upd():
            sel = [c for c in cats if state[c.key]]
            total.config(text=trf("Selezionato: %s", fmt(sum(c.bytes for c in sel))))

        for c in cats:
            def mk(cat):
                def ch(v):
                    state[cat.key] = v
                    upd()
                return ch
            self.check("%s%s - %s, %s" % (c.title, tr(" [sistema]") if c.admin else "", items(c.count), fmt(c.bytes)), c.checked, mk(c))
            self.label(c.hint, GREY, False, 10, 0)
            running = cleaner.process_running(c)
            if running:
                self.label(tr("[!!] Chiudi prima: ") + ", ".join(running), ORANGE, False, 10, 0)
            for it in c.items[:3]:
                self.label("   " + it.path, GREY, False, 9, 0)
        upd()

        def go():
            sel = [c for c in cats if state[c.key]]
            if not sel:
                messagebox.showinfo("GhostALO", tr("Nessuna voce selezionata."))
                return
            n = sum(c.count for c in sel)
            b = sum(c.bytes for c in sel)
            msg = trf("Verranno spostati nel Cestino di GhostALO %s (", items(n)) + fmt(b) + trf("). Potrai ripristinarli; si svuota da solo dopo %s giorni. Continuare?", new_trash().days())
            if messagebox.askyesno(tr("Conferma eliminazione"), msg):
                self.do_delete(sel)

        self.button(tr("[>] Elimina selezionati"), go)
        self.button(tr("[>] Ripeti scansione"), self.start_clean_scan)
        self.back()

    def do_delete(self, sel):
        self.reset()
        self.screen = "cleanDelete"
        self.title(tr("ELIMINAZIONE"))
        self.label(tr("Eliminazione in corso…"), GREEN, True, 14)
        self.run_bg(lambda cancel: cleaner.delete(sel, trash=new_trash()), self.render_deleted)

    def render_deleted(self, res):
        self.reset()
        self.title(tr("PULIZIA_COMPLETATA"))
        if isinstance(res, Exception):
            self.label(tr("Si è verificato un errore durante l'eliminazione."), RED)
        else:
            if res.freed:
                self.label(tr("Spazio liberato: ") + fmt(res.freed), GREEN, True, 16, 6)
            if res.trashed:
                self.label(tr("Spostati nel Cestino di GhostALO: ") + fmt(res.trashed), GREEN, True, 16, 6)
                self.label(trf("Li puoi ripristinare dal menu Cestino. Lo spazio si libera quando il cestino si svuota (da solo dopo %s giorni, o quando lo svuoti tu).", new_trash().days()), GREY, False, 10, 0)
                self.button(tr("[T] Apri il Cestino di GhostALO"), self.show_trash)
            if res.recycled:
                self.label(tr("Spostati nel Cestino: ") + fmt(res.recycled), GREEN, True, 14, 4)
                self.label(tr("Lo spazio si libera quando svuoti il Cestino di Windows."), GREY, False, 10, 0)
            if res.changed:
                self.label(trf("%s file sono cambiati dopo la scansione e non sono stati toccati.", res.changed), ORANGE)
            if res.failed:
                self.label(trf("%s file non è stato possibile eliminarli (in uso o protetti).", res.failed), ORANGE)
            if not (res.freed or res.trashed or res.recycled or res.changed or res.failed):
                self.label(tr("Non c'era niente da eliminare."), GREY, False, 11, 4)
        self.button(tr("[>] Nuova scansione"), self.start_clean_scan)
        self.back()

    # ---------- file grandi ----------

    big_mb = 500
    big_days = 90

    def show_big_home(self):
        self.reset()
        self.screen = "bigHome"
        self.title(tr("FILE_GRANDI_E_VECCHI"))
        self.label(tr("Cerca nella tua cartella utente (esclusa AppData) i file pesanti non modificati da tempo. Vedi l'elenco e confermi tu; i file vanno nel Cestino di GhostALO."), GREY, False, 11, 4)
        self.section(tr("DIMENSIONE MINIMA"))
        for m in (100, 500, 1000):
            self.button(("[x] " if m == self.big_mb else "[ ] ") + "%d MB" % m, lambda m=m: self.set_big(m, None))
        self.section(tr("NON MODIFICATI DA"))
        for d in (30, 90, 365):
            self.button(("[x] " if d == self.big_days else "[ ] ") + trf("%s giorni", d), lambda d=d: self.set_big(None, d))
        self.button(tr("[>] Avvia scansione"), self.start_big_scan)
        self.back()

    def set_big(self, mb, days):
        if mb:
            self.big_mb = mb
        if days:
            self.big_days = days
        self.show_big_home()

    def start_big_scan(self):
        self.reset()
        self.screen = "bigScan"
        self.title(tr("FILE_GRANDI_E_VECCHI"))
        self.label(tr("Scansione in corso…"), GREY)
        self.button(tr("[x] Annulla"), self.show_big_home)
        mb, days = self.big_mb, self.big_days
        home = cleaner.default_env()["USERPROFILE"]
        self.run_bg(lambda cancel: cleaner.scan_big(home, mb, days, cancel), self.render_big)

    def render_big(self, cat):
        self.reset()
        self.screen = "bigReport"
        self.title(tr("FILE_GRANDI_E_VECCHI"))
        if isinstance(cat, Exception):
            self.label(tr("Non sono riuscito a completare la scansione."), RED)
            self.button(tr("[<] Cambia criteri"), self.show_big_home)
            self.back()
            return
        if not cat.items:
            self.label(tr("Nessun file trovato con questi criteri."), GREEN)
            self.button(tr("[<] Cambia criteri"), self.show_big_home)
            self.back()
            return
        chosen = set()
        total = self.label("", ORANGE, True, 11, 6)

        def upd():
            total.config(text=trf("Selezionati: %s file, %s", len(chosen), fmt(sum(i.size for i in cat.items if i.path in chosen))))

        for it in cat.items:
            def mk(item):
                def ch(v):
                    (chosen.add if v else chosen.discard)(item.path)
                    upd()
                return ch
            age = int((time.time() - it.mtime) / 86400)
            self.check("%s\n%s - %s\n%s" % (os.path.basename(it.path), fmt(it.size), trf("%s giorni", age), os.path.dirname(it.path)), False, mk(it))
        upd()

        def go():
            sel = [i for i in cat.items if i.path in chosen]
            if not sel:
                messagebox.showinfo("GhostALO", tr("Nessun file selezionato."))
                return
            if messagebox.askyesno(tr("Eliminare questi file?"), trf("%s file, %s. Vanno nel Cestino di GhostALO e puoi ripristinarli.", len(sel), fmt(sum(i.size for i in sel)))):
                c2 = cleaner.Category("big", cat.title, cat.hint, "recycle", False, cat.roots)
                c2.items = sel
                self.do_delete([c2])

        self.button(tr("[>] Elimina i selezionati"), go)
        self.button(tr("[<] Cambia criteri"), self.show_big_home)
        self.back()

    # ---------- file duplicati ----------

    def dupe_roots(self):
        home = cleaner.default_env()["USERPROFILE"]
        return [os.path.join(home, n) for n in ("Downloads", "Documents", "Desktop", "Pictures", "Videos", "Music")]

    def show_dupes_home(self):
        self.reset()
        self.screen = "dupesHome"
        self.title(tr("FILE_DUPLICATI"))
        self.label(tr("Cerca copie identiche (stesso contenuto, anche con nomi diversi) in Download, Documenti, Desktop, Immagini, Video e Musica. Ne tieni almeno una per gruppo; le altre vanno nel Cestino di GhostALO e le puoi ripristinare. Si guardano solo file da 256 KB in su, e quelli che esistono solo online (OneDrive) vengono saltati."), GREY, False, 11, 4)
        self.label(tr("Con molti file può richiedere qualche minuto: puoi annullare."), GREY, False, 10, 2)
        self.button(tr("[>] Avvia scansione"), self.start_dupes_scan)
        self.back()

    def start_dupes_scan(self):
        self.reset()
        self.screen = "dupesScan"
        self.title(tr("FILE_DUPLICATI"))
        self.label(tr("Scansione in corso…"), GREY)
        self.button(tr("[x] Annulla"), self.show_dupes_home)
        roots = self.dupe_roots()
        self.run_bg(lambda cancel: dupes.find(roots, cancel), self.render_dupes)

    def render_dupes(self, groups, preselect=False):
        self.reset()
        self.screen = "dupesReport"
        self.title(tr("FILE_DUPLICATI"))
        if isinstance(groups, Exception):
            self.label(tr("Non sono riuscito a completare la scansione."), RED)
            self.button(tr("[>] Riprova"), self.start_dupes_scan)
            self.back()
            return
        if not groups:
            self.label(tr("Non ho trovato file duplicati."), GREEN, True, 14)
            self.back()
            return
        self.groups = groups
        chosen = set()
        if preselect:
            for g in groups:
                chosen.update(p for p, _m in g.files[1:])
        waste = sum(g.wasted for g in groups)
        self.label(trf("Trovati %s gruppi di copie: si sprecano ", len(groups)) + fmt(waste) + ".", ORANGE, True, 12, 4)
        self.label(tr("Spunta le copie da eliminare. In ogni gruppo ne devi lasciare almeno una."), GREY, False, 10, 2)
        total = self.label("", ORANGE, True, 11, 6)
        sizes = {p: g.size for g in groups for p, _m in g.files}

        def upd():
            total.config(text=trf("Selezionati: %s file, ", len(chosen)) + fmt(sum(sizes[p] for p in chosen)))

        def auto():
            self.render_dupes(groups, True)

        self.button(tr("[>] Seleziona tutte le copie tranne la più vecchia di ogni gruppo"), auto)
        for g in groups[:40]:
            self.label(trf("%s copie da ", len(g.files)) + fmt(g.size) + " (" + fmt(g.wasted) + tr(" sprecati") + ")", GREEN, True, 11, 6)
            for i, (path, mtime) in enumerate(g.files):
                def mk(pp):
                    def ch(v):
                        (chosen.add if v else chosen.discard)(pp)
                        upd()
                    return ch
                when = time.strftime("%Y-%m-%d", time.localtime(mtime))
                old = tr(" - la più vecchia") if i == 0 else ""
                self.check("%s\n%s - %s%s" % (os.path.basename(path), when, os.path.dirname(path), old), path in chosen, mk(path))
        if len(groups) > 40:
            self.label(trf("… e altri %s gruppi (non mostrati).", len(groups) - 40), GREY, False, 10, 2)
        upd()

        def go():
            if not chosen:
                messagebox.showinfo("GhostALO", tr("Nessun file selezionato."))
                return
            items_sel = []
            for g in groups:
                sel = [(p, m) for p, m in g.files if p in chosen]
                if not sel:
                    continue
                keep = [p for p, _m in g.files if p not in chosen and os.path.isfile(p)]
                if not keep:
                    messagebox.showwarning("GhostALO", tr("In un gruppo hai selezionato tutte le copie (o quelle da tenere non esistono più). Lasciane almeno una."))
                    return
                items_sel += [cleaner.Item(p, g.size, m) for p, m in sel]
            if messagebox.askyesno(tr("Eliminare questi file?"), trf("%s file, %s. Vanno nel Cestino di GhostALO e puoi ripristinarli.", len(items_sel), fmt(sum(i.size for i in items_sel)))):
                cat = cleaner.Category("dupes", tr("File duplicati"), "", "recycle", False, self.dupe_roots())
                cat.items = items_sel
                self.do_delete([cat])

        self.button(tr("[>] Elimina i selezionati"), go)
        self.button(tr("[>] Ripeti scansione"), self.start_dupes_scan)
        self.back()

    # ---------- altri strumenti ----------

    def show_tools(self):
        self.reset()
        self.screen = "tools"
        self.title(tr("ALTRI_STRUMENTI"))
        self.button(tr("[A] Programmi installati\n     elenco con dimensione e data, per decidere cosa disinstallare"), self.show_apps)
        self.button(tr("[K] File sensibili\n     cerca password e chiavi lasciate in Download, Desktop e Documenti"), self.show_sensitive_home)
        self.button(tr("[X] Cancellazione sicura\n     sovrascrive un file prima di eliminarlo"), self.show_wipe_home)
        self.button(tr("[E] Pulizia automatica\n     ogni tot giorni, solo voci sicure, tutto ripristinabile"), self.show_auto)
        self.button(tr("[R] Strumenti privacy rapidi\n     cache DNS, appunti, cronologia di Esplora file"), self.show_privacy_tools)
        self.button(tr("[O] Cartelle vuote\n     trova e togli le cartelle senza file"), self.show_empty_home)
        self.back()

    # ---------- programmi installati ----------

    def show_apps(self):
        self.reset()
        self.screen = "apps"
        self.title(tr("PROGRAMMI_INSTALLATI"))
        self.label(tr("Leggo l'elenco dei programmi…"), GREY)
        self.run_bg(lambda cancel: apps.installed(), self.render_apps)

    def render_apps(self, lst):
        self.reset()
        self.screen = "appsReport"
        self.title(tr("PROGRAMMI_INSTALLATI"))
        if isinstance(lst, Exception) or not lst:
            self.label(tr("Non sono riuscito a leggere l'elenco dei programmi."), RED)
            self.back()
            return
        known = sum(a.size for a in lst)
        self.label(trf("%s programmi. Spazio dichiarato dai programmi stessi: ", len(lst)) + fmt(known) + ".", ORANGE, True, 12, 4)
        self.label(tr("Le dimensioni sono quelle che ogni programma dichiara a Windows: possono mancare o essere approssimate. GhostALO non disinstalla niente: per farlo apri la schermata di Windows."), GREY, False, 10, 2)
        self.button(tr("[>] Apri la disinstallazione di Windows"), lambda: winutil.open_path("ms-settings:appsfeatures"))
        for a in lst[:80]:
            size = fmt(a.size) if a.size else tr("dimensione sconosciuta")
            extra = " - ".join(x for x in (a.publisher, a.version, (tr("installato il ") + a.date) if a.date else "") if x)
            self.label("%s - %s" % (a.name, size), GREEN, True, 11, 4)
            if extra:
                self.label("   " + extra, GREY, False, 9, 0)
        if len(lst) > 80:
            self.label(trf("… e altri %s programmi.", len(lst) - 80), GREY, False, 10, 2)
        self.back()

    # ---------- file sensibili ----------

    def show_sensitive_home(self):
        self.reset()
        self.screen = "sensHome"
        self.title(tr("FILE_SENSIBILI"))
        self.label(tr("Cerca in Download, Desktop e Documenti file il cui NOME fa pensare a password, chiavi o codici di recupero (per esempio 'password banca.txt' o file .pem, .kdbx, .pfx). Il contenuto dei file non viene mai letto. Sono solo indizi: potrebbero non essere segreti."), GREY, False, 11, 4)
        self.button(tr("[>] Avvia ricerca"), self.start_sensitive)
        self.back()

    def start_sensitive(self):
        self.reset()
        self.screen = "sensScan"
        self.title(tr("FILE_SENSIBILI"))
        self.label(tr("Ricerca in corso…"), GREY)
        self.button(tr("[x] Annulla"), self.show_sensitive_home)
        h = cleaner.default_env()["USERPROFILE"]
        roots = [os.path.join(h, n) for n in ("Downloads", "Desktop", "Documents")]
        self.run_bg(lambda cancel: sensitive.find(roots, cancel), self.render_sensitive)

    def render_sensitive(self, hits):
        self.reset()
        self.screen = "sensReport"
        self.title(tr("FILE_SENSIBILI"))
        if isinstance(hits, Exception):
            self.label(tr("Non sono riuscito a completare la ricerca."), RED)
            self.button(tr("[>] Riprova"), self.start_sensitive)
            self.back()
            return
        if not hits:
            self.label(tr("Non ho trovato file con nomi sospetti."), GREEN, True, 14)
            self.back()
            return
        chosen = set()
        self.label(trf("Trovati %s file da controllare.", len(hits)), ORANGE, True, 12, 4)
        self.label(tr("Spunta quelli che vuoi eliminare. Se servono, meglio tenerli in un posto cifrato (un gestore di password) e non in una cartella normale."), GREY, False, 10, 2)
        total = self.label("", ORANGE, True, 11, 6)

        def upd():
            total.config(text=trf("Selezionati: %s file", len(chosen)))

        for h in hits[:60]:
            def mk(pp):
                def ch(v):
                    (chosen.add if v else chosen.discard)(pp)
                    upd()
                return ch
            when = time.strftime("%Y-%m-%d", time.localtime(h.mtime))
            self.check("%s\n%s - %s - %s" % (os.path.basename(h.path), h.reason, when, os.path.dirname(h.path)), False, mk(h.path))
        if len(hits) > 60:
            self.label(trf("… e altri %s file (non mostrati).", len(hits) - 60), GREY, False, 10, 2)
        upd()
        by_path = {h.path: h for h in hits}

        def sel():
            return [by_path[p] for p in chosen if p in by_path]

        def to_trash():
            s = sel()
            if not s:
                messagebox.showinfo("GhostALO", tr("Nessun file selezionato."))
                return
            if messagebox.askyesno(tr("Eliminare questi file?"), trf("%s file vanno nel Cestino di GhostALO e puoi ripristinarli.", len(s))):
                cat = cleaner.Category("sensitive", tr("File sensibili"), "", "recycle", False,
                                       [cleaner.default_env()["USERPROFILE"]])
                cat.items = [cleaner.Item(h.path, h.size, h.mtime) for h in s]
                self.do_delete([cat])

        def wipe_sel():
            s = sel()
            if not s:
                messagebox.showinfo("GhostALO", tr("Nessun file selezionato."))
                return
            self.confirm_wipe([h.path for h in s])

        self.button(tr("[>] Sposta nel Cestino di GhostALO"), to_trash)
        self.button(tr("[>] Cancella in modo sicuro (non ripristinabile)"), wipe_sel)
        self.button(tr("[>] Ripeti ricerca"), self.start_sensitive)
        self.back()

    # ---------- cancellazione sicura ----------

    def show_wipe_home(self):
        self.reset()
        self.screen = "wipeHome"
        self.title(tr("CANCELLAZIONE_SICURA"))
        self.label(tr("Sovrascrive il contenuto del file con dati casuali e poi lo elimina: non finisce nel cestino e NON si può recuperare."), GREY, False, 11, 4)
        self.label(tr("Limiti onesti: sui dischi SSD, con OneDrive o altre sincronizzazioni e con le copie di ripristino di Windows, delle vecchie copie dei dati possono restare altrove. La protezione vera è cifrare il disco (BitLocker). Non funziona su file di Windows e dei programmi."), ORANGE, False, 10, 4)
        self.button(tr("[>] Scegli i file…"), self.pick_wipe)
        self.back()

    def pick_wipe(self):
        paths = filedialog.askopenfilenames(title=tr("Scegli i file da cancellare in modo sicuro"))
        if paths:
            self.confirm_wipe(list(paths))

    def confirm_wipe(self, paths):
        names = "\n".join("• " + os.path.basename(p) for p in paths[:8])
        if len(paths) > 8:
            names += "\n" + trf("… e altri %s", len(paths) - 8)
        msg = trf("Stai per cancellare in modo definitivo %s file:", len(paths)) + "\n\n" + names + "\n\n" + tr("Non sarà possibile recuperarli. Continuare?")
        if not messagebox.askyesno(tr("Cancellazione definitiva"), msg, icon="warning", default="no"):
            return
        self.reset()
        self.screen = "wipeRun"
        self.title(tr("CANCELLAZIONE_SICURA"))
        self.label(tr("Cancellazione in corso…"), GREEN, True, 14)

        def work(cancel):
            return [(p,) + wipe.wipe_file(p, 1, cancel) for p in paths]

        self.run_bg(work, self.render_wiped)

    WIPE_WHY = {
        "link": "è un collegamento", "missing": "non esiste più", "notfile": "non è un file normale",
        "cloud": "esiste solo online (cloud)", "hardlink": "ha altre copie collegate", "system": "è un file di Windows o di un programma",
        "locked": "è in uso o protetto",
    }

    def render_wiped(self, res):
        self.reset()
        self.screen = "wipeDone"
        self.title(tr("CANCELLAZIONE_SICURA"))
        if isinstance(res, Exception):
            self.label(tr("Si è verificato un errore."), RED)
            self.back()
            return
        ok = [r for r in res if r[1]]
        bad = [r for r in res if not r[1]]
        if ok:
            self.label(trf("Cancellati in modo sicuro: %s file.", len(ok)), GREEN, True, 14, 6)
        for p, _o, why in bad:
            self.label(os.path.basename(p) + " - " + tr(self.WIPE_WHY.get(why, "non è stato possibile")), ORANGE, False, 10, 2)
        self.back()

    # ---------- pulizia automatica ----------

    def show_auto(self):
        self.reset()
        self.screen = "auto"
        self.title(tr("PULIZIA_AUTOMATICA"))
        self.label(tr("Ogni tot giorni GhostALO fa una pulizia silenziosa delle sole voci sicure: temporanei, cache di browser e programmi, cache grafica, miniature, rapporti di errore. Mai i tuoi file, cookie, cronologia o voci di sistema. Tutto va nel Cestino di GhostALO e lo puoi ripristinare. Salta i programmi che in quel momento sono aperti."), GREY, False, 11, 4)
        self.label(tr("Parte solo se il PC è acceso e hai fatto l'accesso all'ora prevista (12:30). Si può togliere in qualsiasi momento."), GREY, False, 10, 2)
        base = winutil.crash_dir()
        last = settings.load(base).get("last_auto")
        if last:
            self.label(tr("Ultima pulizia automatica: ") + time.strftime("%Y-%m-%d %H:%M", time.localtime(last.get("ts", 0))) + ", " + fmt(last.get("bytes", 0)) + tr(" nel Cestino"), GREEN, False, 10, 4)
        if schedule.command() is None:
            self.label(tr("La pulizia automatica è disponibile solo nel programma installato (non quando si avvia dal codice sorgente)."), ORANGE, False, 10, 4)
        elif schedule.is_enabled():
            self.label(tr("[ok] La pulizia automatica è ATTIVA."), GREEN, True, 12, 6)
            self.button(tr("[x] Disattiva"), self.auto_off)
        else:
            self.label(tr("La pulizia automatica è spenta."), GREY, False, 11, 6)
            for d in schedule.CHOICES:
                self.button(trf("[>] Attiva: ogni %s giorni", d), (lambda dd: lambda: self.auto_on(dd))(d))
        self.button(tr("[>] Esegui una pulizia automatica adesso"), self.auto_now)
        self.back()

    def auto_on(self, days):
        if schedule.enable(days):
            messagebox.showinfo("GhostALO", trf("Fatto: pulizia automatica ogni %s giorni.", days))
        else:
            messagebox.showerror("GhostALO", tr("Non è stato possibile creare l'attività pianificata."))
        self.show_auto()

    def auto_off(self):
        if schedule.disable():
            messagebox.showinfo("GhostALO", tr("Pulizia automatica disattivata."))
        else:
            messagebox.showerror("GhostALO", tr("Non è stato possibile disattivarla. Puoi toglierla dall'Utilità di pianificazione di Windows."))
        self.show_auto()

    def auto_now(self):
        self.reset()
        self.screen = "autoRun"
        self.title(tr("PULIZIA_AUTOMATICA"))
        self.label(tr("Pulizia in corso…"), GREEN, True, 14)
        self.run_bg(lambda cancel: auto.run(), self.render_deleted)

    # ---------- strumenti privacy rapidi ----------

    def show_privacy_tools(self):
        self.reset()
        self.screen = "privTools"
        self.title(tr("STRUMENTI_PRIVACY"))
        self.label(tr("Azioni rapide. Queste NON sono ripristinabili, ma non toccano i tuoi file."), GREY, False, 11, 4)

        def dns():
            messagebox.showinfo("GhostALO", tr("Cache DNS svuotata.") if tools.flush_dns() else tr("Non è stato possibile svuotare la cache DNS."))

        def clip():
            messagebox.showinfo("GhostALO", tr("Appunti svuotati.") if tools.clear_clipboard() else tr("Non è stato possibile svuotare gli appunti."))

        def hist():
            if messagebox.askyesno("GhostALO", tr("Cancello i percorsi digitati in Esplora file, i comandi di Esegui e le ricerche recenti? Non si può annullare.")):
                messagebox.showinfo("GhostALO", trf("Voci cancellate: %s.", tools.clear_explorer_history()))

        self.button(tr("[>] Svuota la cache DNS\n     dimentica i siti visitati di recente a livello di rete locale"), dns)
        self.button(tr("[>] Svuota gli appunti\n     toglie ciò che hai copiato (anche password)"), clip)
        self.button(tr("[>] Cancella la cronologia di Esplora file\n     percorsi digitati, comandi di Esegui, ricerche"), hist)
        self.label(tr("I file recenti e le jump list si puliscono dalla Pulizia (voce 'Elenco dei file recenti')."), GREY, False, 10, 4)
        self.back()

    # ---------- cartelle vuote ----------

    def show_empty_home(self):
        self.reset()
        self.screen = "emptyHome"
        self.title(tr("CARTELLE_VUOTE"))
        self.label(tr("Cerca cartelle senza alcun file in Download, Documenti, Desktop, Immagini, Video e Musica. Una cartella vuota non contiene niente da ripristinare: se le togli, non si perde nessun dato. I collegamenti rotti si trovano nella Pulizia."), GREY, False, 11, 4)
        self.button(tr("[>] Avvia ricerca"), self.start_empty)
        self.back()

    def start_empty(self):
        self.reset()
        self.screen = "emptyScan"
        self.title(tr("CARTELLE_VUOTE"))
        self.label(tr("Ricerca in corso…"), GREY)
        self.button(tr("[x] Annulla"), self.show_empty_home)
        roots = self.dupe_roots()
        self.run_bg(lambda cancel: clutter.find_empty_dirs(roots, cancel), self.render_empty)

    def render_empty(self, dirs):
        self.reset()
        self.screen = "emptyReport"
        self.title(tr("CARTELLE_VUOTE"))
        if isinstance(dirs, Exception):
            self.label(tr("Non sono riuscito a completare la ricerca."), RED)
            self.back()
            return
        if not dirs:
            self.label(tr("Non ho trovato cartelle vuote."), GREEN, True, 14)
            self.back()
            return
        self.label(trf("Trovate %s cartelle vuote.", len(dirs)), ORANGE, True, 12, 4)
        for d in dirs[:40]:
            self.label(d, GREY, False, 9, 0)
        if len(dirs) > 40:
            self.label(trf("… e altre %s.", len(dirs) - 40), GREY, False, 10, 2)

        def go():
            if messagebox.askyesno(tr("Togliere le cartelle vuote?"), trf("%s cartelle vuote verranno eliminate.", len(dirs))):
                n = clutter.remove_empty_dirs(dirs, self.dupe_roots())
                messagebox.showinfo("GhostALO", trf("Cartelle tolte: %s.", n))
                self.show_empty_home()

        self.button(tr("[>] Togli le cartelle vuote"), go)
        self.back()

    # ---------- cestino di GhostALO ----------

    def show_trash(self):
        self.reset()
        self.screen = "trash"
        self.title(tr("CESTINO"))
        t = new_trash()
        entries = t.entries()
        n, b = len(entries), sum(int(e["size"]) for e in entries)
        self.label(trf("Dentro: %s, ", items(n)) + fmt(b) + ".", GREEN, True, 13, 4)
        self.label(trf("Il cestino si svuota da solo: i file restano %s giorni, poi vengono eliminati per sempre.", t.days()), GREY, False, 10, 2)
        if entries:
            self.label(tr("Spazio recuperabile: ") + trf("svuotando adesso %s; da solo entro 7 giorni %s, entro 30 giorni %s.", fmt(b), fmt(t.freed_by(7)), fmt(t.freed_by(30))), ORANGE, False, 10, 2)
        self.section(tr("GIORNI DI CONSERVAZIONE"))
        for d in trash.ALLOWED_DAYS:
            self.button(("[x] " if d == t.days() else "[ ] ") + trf("%s giorni", d), lambda d=d: self.set_trash_days(d))
        if not entries:
            self.label(tr("Il cestino è vuoto."), GREY, False, 11, 6)
            self.back()
            return
        self.section(tr("FILE NEL CESTINO"))
        chosen = set()
        total = self.label("", ORANGE, True, 11, 6)

        def upd():
            total.config(text=trf("Selezionati: %s file, ", len(chosen)) + fmt(sum(int(e["size"]) for e in entries if e["id"] in chosen)))

        shown = entries[:150]
        for e in shown:
            def mk(eid):
                def ch(v):
                    (chosen.add if v else chosen.discard)(eid)
                    upd()
                return ch
            left = max(0, int(t.days() - (time.time() - e["ts"]) / 86400))
            self.check("%s\n%s - %s\n%s" % (e["name"], fmt(e["size"]), trf("sparisce tra %s giorni", left), os.path.dirname(e["orig"])), False, mk(e["id"]))
        if len(entries) > len(shown):
            self.label(trf("… e altri %s file (non mostrati).", len(entries) - len(shown)), GREY, False, 10, 2)
        upd()

        def restore():
            if not chosen:
                messagebox.showinfo("GhostALO", tr("Nessun file selezionato."))
                return
            ok = 0
            tt = new_trash()
            for eid in list(chosen):
                good, _dest = tt.restore(eid)
                ok += 1 if good else 0
            messagebox.showinfo("GhostALO", trf("Ripristinati %s file.", ok) + ("" if ok == len(chosen) else "\n" + trf("%s non è stato possibile ripristinarli.", len(chosen) - ok)))
            self.show_trash()

        def delete_sel():
            if not chosen:
                messagebox.showinfo("GhostALO", tr("Nessun file selezionato."))
                return
            if messagebox.askyesno(tr("Eliminare per sempre?"), trf("%s file verranno eliminati definitivamente e non si potranno più ripristinare. Continuare?", len(chosen))):
                tt = new_trash()
                for eid in list(chosen):
                    tt.remove(eid)
                self.show_trash()

        def empty_all():
            if messagebox.askyesno(tr("Svuotare il cestino?"), trf("Tutti i %s file verranno eliminati definitivamente e non si potranno più ripristinare. Continuare?", n)):
                new_trash().empty()
                self.show_trash()

        self.button(tr("[>] Ripristina i selezionati"), restore)
        self.button(tr("[x] Elimina per sempre i selezionati"), delete_sel)
        self.button(tr("[x] Svuota tutto il cestino"), empty_all)
        self.back()

    def set_trash_days(self, d):
        new_trash().set_days(d)
        self.show_trash()

    # ---------- info ----------

    def show_about(self):
        self.reset()
        self.screen = "about"
        self.title("INFO")
        self.label(tr("GhostALO per Windows usa solo funzioni ufficiali di Windows. Non invia nulla, non ha un database di malware e non elimina niente senza la tua conferma."), DARK)
        self.section(tr("Limiti"))
        self.label(tr("• Non è un antivirus: cerca indizi, non virus.\n• Alcuni controlli richiedono i permessi di amministratore.\n• I risultati sono indizi, non prove.\n• Quello che elimini va nel Cestino di GhostALO e si svuota da solo dopo alcuni giorni: fino ad allora lo spazio non si libera.\n• Se sospetti un controllo nascosto del PC, il ripristino di Windows è la soluzione più sicura (salva prima i dati e cambia le password da un altro dispositivo)."), GREY, False, 11, 4)
        self.back()


def main():
    from . import i18n
    import sys
    if "--auto-clean" in sys.argv[1:]:
        try:
            auto.run()  # pulizia silenziosa, senza finestre
        except Exception:
            pass
        return
    i18n.init()
    root = tk.Tk()
    App(root)
    threading.Thread(target=lambda: new_trash().purge(), daemon=True).start()
    root.mainloop()
