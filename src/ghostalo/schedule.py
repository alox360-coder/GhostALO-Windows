"""Pulizia automatica: un'attività pianificata di Windows (solo per l'utente corrente, senza amministratore)
che lancia GhostALO con --auto-clean. Si può togliere in qualsiasi momento."""
import sys

from . import winutil

TASK = "GhostALO Pulizia automatica"
CHOICES = (7, 14, 30)


def command():
    """Comando da eseguire, solo per il programma installato (.exe). Dal codice sorgente non si pianifica."""
    if getattr(sys, "frozen", False):
        return '"%s" --auto-clean' % sys.executable
    return None


def enable(days):
    cmd = command()
    if cmd is None or days not in CHOICES or not winutil.IS_WIN:
        return False
    rc, _ = winutil.run(["schtasks", "/Create", "/F", "/TN", TASK, "/TR", cmd, "/SC", "DAILY", "/MO", str(days),
                         "/ST", "12:30", "/RL", "LIMITED"], 20)
    return rc == 0


def disable():
    if not winutil.IS_WIN:
        return False
    rc, _ = winutil.run(["schtasks", "/Delete", "/F", "/TN", TASK], 20)
    return rc == 0


def is_enabled():
    if not winutil.IS_WIN:
        return False
    rc, _ = winutil.run(["schtasks", "/Query", "/TN", TASK], 20)
    return rc == 0
