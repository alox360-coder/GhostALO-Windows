"""Piccoli strumenti di privacy. Ognuno fa una sola cosa e dice se è riuscito."""
from . import winutil

# Cronologia di Esplora file / Esegui che l'utente può voler cancellare. Solo valori della sua chiave HKCU.
EXPLORER_KEYS = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\TypedPaths",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\RunMRU",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\WordWheelQuery",
)


def flush_dns():
    rc, _ = winutil.run(["ipconfig", "/flushdns"], 15)
    return rc == 0


def clear_clipboard():
    if not winutil.IS_WIN:
        return False
    try:
        import ctypes
        u = ctypes.windll.user32
        if not u.OpenClipboard(None):
            return False
        try:
            return bool(u.EmptyClipboard())
        finally:
            u.CloseClipboard()
    except Exception:
        return False


def clear_explorer_history():
    """Cancella i valori delle chiavi della cronologia (percorsi digitati, comandi di Esegui, ricerche). Restituisce quanti."""
    if winutil.winreg is None:
        return 0
    n = 0
    for path in EXPLORER_KEYS:
        names = [v for v, _ in winutil.reg_values("HKCU", path)]
        try:
            with winutil.winreg.OpenKey(winutil.winreg.HKEY_CURRENT_USER, path, 0, winutil.winreg.KEY_SET_VALUE) as k:
                for name in names:
                    try:
                        winutil.winreg.DeleteValue(k, name)
                        n += 1
                    except OSError:
                        pass
        except OSError:
            continue
    return n
