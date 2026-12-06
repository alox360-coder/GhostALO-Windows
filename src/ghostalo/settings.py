"""Impostazioni del programma (file JSON nel profilo dell'utente, mai inviato da nessuna parte)."""
import json
import os

FILE = "settings.json"


def load(base):
    try:
        with open(os.path.join(base, FILE), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(base, data):
    try:
        os.makedirs(base, exist_ok=True)
        tmp = os.path.join(base, FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, os.path.join(base, FILE))
        return True
    except OSError:
        return False


def update(base, **kw):
    d = load(base)
    d.update(kw)
    return save(base, d)
