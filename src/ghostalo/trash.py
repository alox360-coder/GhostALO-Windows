"""Cestino di GhostALO: i file eliminati dalla pulizia vengono spostati qui, si possono ripristinare
e il cestino si svuota da solo dopo un certo numero di giorni.

Struttura (dentro la cartella dati di GhostALO):
  Trash/files/<id>__<nome>   i file spostati
  Trash/index.json           l'elenco (percorso originale, dimensione, data)
  Trash/settings.json        giorni di conservazione
Ogni operazione sui file controlla che il percorso sia dentro Trash/files: anche se l'elenco venisse
modificato, GhostALO non tocca file fuori dal proprio cestino.
"""
import json
import os
import shutil
import time
import uuid

DAY = 86400
ALLOWED_DAYS = (7, 15, 30, 60, 90)
DEFAULT_DAYS = 30
MAX_COPY = 2 * 1024 ** 3  # fra dischi diversi lo spostamento è una copia: oltre 2 GB non si fa
FLUSH_EVERY = 200


def _inside(path, base):
    try:
        rp = os.path.realpath(path)
        rb = os.path.realpath(base)
        return rp.startswith(rb.rstrip("\\/") + os.sep)
    except OSError:
        return False


class Trash:
    def __init__(self, base):
        self.base = base
        self.files = os.path.join(base, "files")
        self.index_path = os.path.join(base, "index.json")
        self.cfg_path = os.path.join(base, "settings.json")
        self._items = None
        self._dirty = 0

    # ---------- elenco ----------

    def _load(self):
        if self._items is not None:
            return self._items
        items = []
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            raw = data.get("items", []) if isinstance(data, dict) else []
            for e in raw:
                if isinstance(e, dict) and all(k in e for k in ("id", "orig", "name", "size", "ts")):
                    items.append(e)
        except FileNotFoundError:
            pass
        except (ValueError, OSError):
            try:  # elenco rovinato: lo metto da parte, i file restano dove sono
                os.replace(self.index_path, self.index_path + ".bad")
            except OSError:
                pass
        self._items = items
        return items

    def flush(self):
        if self._items is None or not self._dirty:
            return True
        try:
            os.makedirs(self.base, exist_ok=True)
            tmp = self.index_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"items": self._items}, f, ensure_ascii=False)
            os.replace(tmp, self.index_path)
            self._dirty = 0
            return True
        except OSError:
            return False

    def _stored(self, e):
        return os.path.join(self.files, "%s__%s" % (e["id"], e["name"]))

    # ---------- impostazioni ----------

    def days(self):
        try:
            with open(self.cfg_path, "r", encoding="utf-8") as f:
                d = int(json.load(f).get("days", DEFAULT_DAYS))
            return d if d in ALLOWED_DAYS else DEFAULT_DAYS
        except (OSError, ValueError, AttributeError, TypeError):
            return DEFAULT_DAYS

    def set_days(self, d):
        if d not in ALLOWED_DAYS:
            return False
        try:
            os.makedirs(self.base, exist_ok=True)
            with open(self.cfg_path, "w", encoding="utf-8") as f:
                json.dump({"days": d}, f)
            return True
        except OSError:
            return False

    # ---------- operazioni ----------

    def put(self, path, size, cat_key="", now=None):
        """Sposta un file nel cestino. True se riuscito. Non elimina mai in modo definitivo."""
        items = self._load()
        now = now or time.time()
        e = {"id": uuid.uuid4().hex[:12], "orig": os.path.abspath(path), "name": os.path.basename(path),
             "size": int(size), "ts": now, "cat": cat_key}
        dest = self._stored(e)
        try:
            os.makedirs(self.files, exist_ok=True)
            try:
                os.replace(path, dest)
            except OSError:
                if size > MAX_COPY:
                    return False
                try:
                    shutil.move(path, dest)
                except OSError:
                    try:
                        if os.path.exists(dest):
                            os.remove(dest)
                    except OSError:
                        pass
                    return False
        except OSError:
            return False
        items.append(e)
        self._dirty += 1
        if self._dirty >= FLUSH_EVERY:
            self.flush()
        return True

    def entries(self):
        """Voci presenti, dalla più recente. Toglie dall'elenco quelle il cui file non esiste più."""
        items = self._load()
        keep = [e for e in items if os.path.isfile(self._stored(e))]
        if len(keep) != len(items):
            self._items = keep
            self._dirty += 1
            self.flush()
        return sorted(keep, key=lambda e: e["ts"], reverse=True)

    def total(self):
        es = self.entries()
        return len(es), sum(int(e["size"]) for e in es)

    def freed_by(self, horizon_days, now=None):
        """Byte che si libereranno da soli entro 'horizon_days' giorni (voci che scadono entro quel tempo)."""
        now = now or time.time()
        limit = now + horizon_days * DAY
        d = self.days()
        return sum(int(e["size"]) for e in self.entries() if e["ts"] + d * DAY <= limit)

    def _find(self, eid):
        for e in self._load():
            if e["id"] == eid:
                return e
        return None

    def restore(self, eid):
        """Rimette il file dov'era. Se lì c'è già un file con lo stesso nome, aggiunge ' (ripristinato)'."""
        e = self._find(eid)
        if e is None:
            return False, ""
        src = self._stored(e)
        if not _inside(src, self.files) or not os.path.isfile(src):
            return False, ""
        dest = e["orig"]
        if _inside(dest, self.base):
            return False, ""
        folder = os.path.dirname(dest)
        base, ext = os.path.splitext(os.path.basename(dest))
        n = 0
        while os.path.exists(dest):
            n += 1
            tag = " (ripristinato)" if n == 1 else " (ripristinato %d)" % n
            dest = os.path.join(folder, base + tag + ext)
        try:
            os.makedirs(folder, exist_ok=True)
            try:
                os.replace(src, dest)
            except OSError:
                shutil.move(src, dest)
        except OSError:
            return False, ""
        self._items = [x for x in self._load() if x["id"] != eid]
        self._dirty += 1
        self.flush()
        return True, dest

    def remove(self, eid):
        """Elimina definitivamente una voce dal cestino. Restituisce i byte liberati."""
        e = self._find(eid)
        if e is None:
            return 0
        src = self._stored(e)
        freed = 0
        if _inside(src, self.files) and os.path.isfile(src):
            try:
                os.remove(src)
                freed = int(e["size"])
            except OSError:
                return 0
        self._items = [x for x in self._load() if x["id"] != eid]
        self._dirty += 1
        self.flush()
        return freed

    def empty(self):
        n, b = 0, 0
        for e in list(self._load()):
            f = self.remove(e["id"])
            if f or not os.path.isfile(self._stored(e)):
                n += 1
                b += f
        return n, b

    def purge(self, days=None, now=None):
        """Elimina le voci più vecchie di 'days' giorni e i file orfani (non nell'elenco) altrettanto vecchi."""
        days = days or self.days()
        now = now or time.time()
        limit = now - days * DAY
        n, b = 0, 0
        for e in list(self._load()):
            if e["ts"] < limit:
                f = self.remove(e["id"])
                if f or not os.path.isfile(self._stored(e)):
                    n += 1
                    b += f
        try:
            known = {os.path.basename(self._stored(e)) for e in self._load()}
            for name in os.listdir(self.files):
                p = os.path.join(self.files, name)
                if name not in known and os.path.isfile(p) and os.path.getmtime(p) < limit and _inside(p, self.files):
                    try:
                        sz = os.path.getsize(p)
                        os.remove(p)
                        n += 1
                        b += sz
                    except OSError:
                        pass
        except OSError:
            pass
        return n, b
