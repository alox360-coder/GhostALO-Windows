"""Cosa è cambiato dall'ultimo controllo. L'istantanea resta solo nel computer (cartella dati di GhostALO)."""
import json
import os
import time

from . import checks
from .i18n import tr

DAY = 86400
REMIND_AFTER_DAYS = 30
LISTS = ("startup", "task", "remote", "ext")


def snapshot(sec, priv, now=None):
    """Riassume i risultati dei controlli in un dizionario semplice, adatto a essere confrontato."""
    now = now or time.time()
    items, kinds = {}, set()

    def add(kind, key, title, detail, status):
        items["%s:%s" % (kind, key)] = {"k": kind, "t": str(title), "d": str(detail or ""), "s": status}

    if sec:
        kinds.add("sec")
        for i, c in enumerate(sec):  # chiave = posizione: i titoli cambiano con la lingua
            add("sec", i, c.title, c.detail, c.status)
    kinds.update(("startup", "remote", "ext"))
    for c in priv.startup or []:
        add("startup", c.title.lower(), c.title, c.detail, c.status)
    for c in priv.remote or []:
        add("remote", c.title.lower(), c.title, c.detail, c.status)
    for c in priv.extensions or []:
        add("ext", c.title.lower(), c.title, c.detail, c.status)
    if priv.tasks is not None:
        kinds.add("task")
        for c in priv.tasks:
            add("task", c.title.lower(), c.title, c.detail, c.status)
    if priv.hosts is not None:
        kinds.add("hosts")
        if priv.hosts:
            add("hosts", "hosts", "hosts", str(len(priv.hosts)), "info")
    if priv.proxy is not None and priv.proxy.status != "na":
        kinds.add("proxy")
        add("proxy", "proxy", priv.proxy.title, priv.proxy.detail, priv.proxy.status)
    return {"v": 1, "ts": now, "kinds": sorted(kinds), "items": items}


class Change:
    def __init__(self, change, kind, title, detail="", old_detail=""):
        self.change = change    # new | gone | changed | worse | better
        self.kind = kind
        self.title = title
        self.detail = detail
        self.old_detail = old_detail


ORDER = {"worse": 0, "new": 1, "changed": 2, "gone": 3, "better": 4}


def diff(old, new):
    """Differenze fra due istantanee. Confronta solo le sezioni presenti in entrambe."""
    if not old or not new:
        return []
    kinds = set(old.get("kinds", [])) & set(new.get("kinds", []))
    o, n = old.get("items", {}), new.get("items", {})
    out = []
    for key, v in n.items():
        k = v["k"]
        if k not in kinds:
            continue
        if key not in o:
            if k != "sec":
                out.append(Change("new", k, v["t"], v["d"]))
            continue
        p = o[key]
        if k == "sec":
            if "na" in (p["s"], v["s"]):
                continue
            a, b = checks.RANK.get(p["s"], 0), checks.RANK.get(v["s"], 0)
            if b > a:
                out.append(Change("worse", k, v["t"], v["d"], p["d"]))
            elif b < a:
                out.append(Change("better", k, v["t"], v["d"], p["d"]))
        elif p["d"] != v["d"]:
            out.append(Change("changed", k, v["t"], v["d"], p["d"]))
    for key, p in o.items():
        if p["k"] in kinds and p["k"] != "sec" and key not in n:
            out.append(Change("gone", p["k"], p["t"], p["d"]))
    out.sort(key=lambda c: ORDER[c.change])
    return out


KIND_NAME = {"sec": "Sicurezza", "startup": "Avvio automatico", "task": "Attività pianificata",
             "remote": "Accesso remoto o monitoraggio", "ext": "Estensione del browser",
             "hosts": "File hosts", "proxy": "Proxy"}
CHANGE_TAG = {"worse": "[!!]", "new": "[+]", "changed": "[~]", "gone": "[-]", "better": "[v]"}
CHANGE_NAME = {"worse": "peggiorato", "new": "nuovo", "changed": "modificato", "gone": "non c'è più", "better": "migliorato"}


def describe(c):
    """Testo di una riga di cambiamento, nella lingua corrente."""
    head = "%s %s: %s (%s)" % (CHANGE_TAG[c.change], tr(KIND_NAME.get(c.kind, c.kind)), c.title, tr(CHANGE_NAME[c.change]))
    if c.change == "changed" and c.old_detail:
        return head + "\n     " + tr("prima: ") + c.old_detail[:160] + "\n     " + tr("ora: ") + c.detail[:160]
    return head + ("\n     " + c.detail[:160] if c.detail else "")


# ---------- salvataggio ----------

def _path(base):
    return os.path.join(base, "history.json")


def load_last(base):
    try:
        with open(_path(base), "r", encoding="utf-8") as f:
            d = json.load(f)
        s = d.get("last") if isinstance(d, dict) else None
        return s if isinstance(s, dict) and "items" in s and "ts" in s else None
    except (OSError, ValueError):
        return None


def save(base, snap):
    try:
        os.makedirs(base, exist_ok=True)
        tmp = _path(base) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"last": snap}, f, ensure_ascii=False)
        os.replace(tmp, _path(base))
        return True
    except OSError:
        return False


def days_since(snap, now=None):
    """Giorni dall'ultimo controllo salvato; None se non ce n'è."""
    if not snap:
        return None
    now = now or time.time()
    return max(0, int((now - float(snap["ts"])) // DAY))
