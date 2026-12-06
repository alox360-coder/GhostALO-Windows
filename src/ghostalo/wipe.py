"""Cancellazione sicura: sovrascrive il contenuto di un file prima di eliminarlo.

Limiti (da dire all'utente): su dischi SSD e con la sincronizzazione cloud (OneDrive) o le copie di
ripristino di Windows, le vecchie copie dei dati possono restare altrove. La vera protezione è la cifratura del disco.
"""
import os
import stat
import uuid

from . import cleaner

CHUNK = 1024 * 1024
BLOCKED_NAMES = ("windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information")
CLOUD_ATTRS = 0x1000 | 0x40000 | 0x400000


def system_dirs():
    e = os.environ
    out = [e.get("SystemRoot") or r"C:\Windows", e.get("ProgramFiles") or r"C:\Program Files",
           e.get("ProgramFiles(x86)") or r"C:\Program Files (x86)", e.get("ProgramData") or r"C:\ProgramData"]
    return [d for d in out if d]


def check(path, protected=None):
    """None se il file si può cancellare in sicurezza, altrimenti il motivo del rifiuto (codice breve)."""
    try:
        if os.path.islink(path):
            return "link"
        st = os.stat(path, follow_symlinks=False)
    except OSError:
        return "missing"
    if not stat.S_ISREG(st.st_mode):
        return "notfile"
    if getattr(st, "st_file_attributes", 0) & CLOUD_ATTRS:
        return "cloud"
    if st.st_nlink > 1:
        return "hardlink"   # sovrascriverlo cambierebbe anche le altre copie collegate
    prot = protected if protected is not None else system_dirs()
    if cleaner._under(path, prot):
        return "system"
    return None


def wipe_file(path, passes=1, cancel=None, protected=None):
    """Sovrascrive con dati casuali, svuota, rinomina ed elimina. Restituisce (True, '') oppure (False, motivo)."""
    why = check(path, protected)
    if why:
        return False, why
    try:
        size = os.path.getsize(path)
        try:
            os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        except OSError:
            pass
        with open(path, "r+b", buffering=0) as f:
            for _ in range(max(1, passes)):
                f.seek(0)
                left = size
                while left > 0:
                    cleaner._check(cancel)
                    n = min(CHUNK, left)
                    f.write(os.urandom(n))
                    left -= n
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            f.truncate(0)
            f.flush()
        newp = os.path.join(os.path.dirname(path), uuid.uuid4().hex[:12])
        try:
            os.replace(path, newp)
        except OSError:
            newp = path
        os.remove(newp)
        return True, ""
    except cleaner.Cancelled:
        raise
    except OSError:
        return False, "locked"
