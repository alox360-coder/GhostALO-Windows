"""Programmi installati (dal registro di Windows). Sola lettura: per disinstallare si apre la schermata di Windows."""
from . import winutil

UNINSTALL = (
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
)


class App:
    def __init__(self, name, publisher="", version="", size=0, date="", location=""):
        self.name = name
        self.publisher = publisher
        self.version = version
        self.size = size          # byte (0 = sconosciuta)
        self.date = date          # AAAA-MM-GG oppure ''
        self.location = location


def _date(v):
    v = str(v or "")
    if len(v) == 8 and v.isdigit():
        return "%s-%s-%s" % (v[:4], v[4:6], v[6:])
    return ""


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def installed():
    """Elenco dei programmi (senza aggiornamenti di sistema né componenti), dal più pesante. Può essere vuoto."""
    seen = {}
    for hive, path in UNINSTALL:
        for key in winutil.reg_subkeys(hive, path):
            full = path + "\\" + key
            name = winutil.reg_get(hive, full, "DisplayName")
            if not name or not str(name).strip():
                continue
            if _int(winutil.reg_get(hive, full, "SystemComponent")) == 1:
                continue
            if winutil.reg_get(hive, full, "ParentKeyName") or winutil.reg_get(hive, full, "ParentDisplayName"):
                continue  # aggiornamenti e patch
            name = str(name).strip()
            a = App(name,
                    str(winutil.reg_get(hive, full, "Publisher") or "").strip(),
                    str(winutil.reg_get(hive, full, "DisplayVersion") or "").strip(),
                    _int(winutil.reg_get(hive, full, "EstimatedSize")) * 1024,
                    _date(winutil.reg_get(hive, full, "InstallDate")),
                    str(winutil.reg_get(hive, full, "InstallLocation") or "").strip())
            k = name.lower()
            if k not in seen or a.size > seen[k].size:
                seen[k] = a
    return sorted(seen.values(), key=lambda a: (-a.size, a.name.lower()))


def open_windows_uninstall():
    """Apre 'App installate' di Windows. True se riuscito."""
    try:
        import os
        os.startfile("ms-settings:appsfeatures")  # type: ignore[attr-defined]
        return True
    except Exception:
        return False
