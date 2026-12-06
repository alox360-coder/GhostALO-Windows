"""Ricerca di file duplicati (copie identiche). Non modifica niente: l'eliminazione passa dal cestino di GhostALO."""
import hashlib
import os

from . import cleaner

MIN_SIZE = 256 * 1024          # sotto questa dimensione non vale la pena
MAX_GROUPS = 100
CHUNK = 1024 * 1024
EDGE = 64 * 1024
# File che esistono solo "nella nuvola" (OneDrive ecc.): leggerli li scaricherebbe. Si saltano.
CLOUD_ATTRS = 0x1000 | 0x40000 | 0x400000


class Group:
    def __init__(self, size, files):
        self.size = size
        self.files = files  # lista di (percorso, data), la prima è la più vecchia

    @property
    def wasted(self):
        return self.size * (len(self.files) - 1)


def _is_cloud_placeholder(st):
    return bool(getattr(st, "st_file_attributes", 0) & CLOUD_ATTRS)


def _edge_key(path, size):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(EDGE))
        if size > 2 * EDGE:
            f.seek(size - EDGE)
            h.update(f.read(EDGE))
    return h.digest()


def _full_hash(path, cancel):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            cleaner._check(cancel)
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.digest()


def find(roots, cancel=None, min_size=MIN_SIZE):
    """Restituisce i gruppi di duplicati, dal più sprecone. Salta collegamenti fisici e file solo online."""
    by_size = {}
    for root in roots:
        if not os.path.isdir(root):
            continue
        for path, size, mtime in cleaner.walk_files(root, cancel, skip_dirs=("AppData", "$Recycle.Bin")):
            if size >= min_size:
                by_size.setdefault(size, []).append((path, mtime))
    groups = []
    for size, files in by_size.items():
        if len(files) < 2:
            continue
        cleaner._check(cancel)
        # stesso file raggiunto da due percorsi (collegamento fisico): non è uno spreco
        unique, seen = [], set()
        for path, mtime in files:
            try:
                st = os.stat(path)
            except OSError:
                continue
            if _is_cloud_placeholder(st):
                continue
            ident = (st.st_dev, st.st_ino) if st.st_ino else path
            if ident in seen:
                continue
            seen.add(ident)
            unique.append((path, mtime))
        if len(unique) < 2:
            continue
        by_edge = {}
        for path, mtime in unique:
            try:
                by_edge.setdefault(_edge_key(path, size), []).append((path, mtime))
            except OSError:
                continue
        for cand in by_edge.values():
            if len(cand) < 2:
                continue
            by_full = {}
            for path, mtime in cand:
                try:
                    by_full.setdefault(_full_hash(path, cancel), []).append((path, mtime))
                except OSError:
                    continue
            for same in by_full.values():
                if len(same) >= 2:
                    same.sort(key=lambda x: (x[1], len(x[0]), x[0]))
                    groups.append(Group(size, same))
    groups.sort(key=lambda g: g.wasted, reverse=True)
    return groups[:MAX_GROUPS]
