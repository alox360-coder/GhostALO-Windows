"""Pulizia automatica senza finestre: solo voci sicure, solo se i programmi relativi sono chiusi,
tutto nel Cestino di GhostALO (ripristinabile). Mai file dell'utente, cookie, cronologia o voci di sistema."""
import os
import time

from . import cleaner, settings, trash, winutil

SAFE = ("temp", "dumps", "thumbs", "browser", "appcache", "shader")


def run(base=None, env=None, now=None):
    base = base or winutil.crash_dir()
    now = now or time.time()
    t = trash.Trash(os.path.join(base, "Trash"))
    cats = [c for c in cleaner.build_categories(env, admin=False) if c.key in SAFE]
    cats = [c for c in cats if not cleaner.process_running(c)]  # programma aperto: si salta, ci riprova la prossima volta
    cats = cleaner.scan(cats, now=now)
    res = cleaner.delete(cats, trash=t)
    t.purge()
    settings.update(base, last_auto={"ts": now, "bytes": res.trashed, "failed": res.failed})
    return res
