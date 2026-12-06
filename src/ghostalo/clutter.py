"""Disordine: cartelle vuote e collegamenti (.lnk) rotti. Cerca soltanto; elimina solo ciò che è davvero inutile."""
import os

from . import cleaner, winutil

EMPTY_SKIP = ("AppData", "$Recycle.Bin", ".git", "node_modules", "OneDrive")


def find_empty_dirs(roots, cancel=None, limit=300):
    """Cartelle senza alcun file (nemmeno in sottocartelle). Non segue collegamenti. Le radici non vengono mai incluse."""
    found = []
    skip = {s.lower() for s in EMPTY_SKIP}
    for root in roots:
        if not os.path.isdir(root):
            continue
        _walk_empty(root, root, found, skip, cancel, limit)
        if len(found) >= limit:
            break
    return found[:limit]


def _walk_empty(root, d, found, skip, cancel, limit):
    """True se d (esclusa) non contiene file. Riempie 'found' con le cartelle vuote più esterne."""
    cleaner._check(cancel)
    try:
        entries = list(os.scandir(d))
    except OSError:
        return False
    has_file = False
    empty_children = []
    for e in entries:
        try:
            if e.is_symlink() or getattr(e, "is_junction", lambda: False)():
                has_file = True
            elif e.is_dir(follow_symlinks=False):
                if e.name.lower() in skip:
                    has_file = True
                elif _walk_empty(root, e.path, found, skip, cancel, limit):
                    empty_children.append(e.path)
                else:
                    has_file = True
            else:
                has_file = True
        except OSError:
            has_file = True
    if has_file:
        # i figli vuoti sono eliminabili da soli
        for c in empty_children:
            if len(found) < limit:
                found.append(c)
        return False
    if d == root:
        return False
    return True  # il genitore deciderà se elencare questa o una più esterna


def remove_empty_dirs(dirs, roots):
    """Toglie le cartelle vuote (rmdir elimina solo cartelle davvero vuote). Restituisce quante ne ha tolte."""
    n = 0
    for d in sorted(dirs, key=len, reverse=True):
        if not cleaner._under(d, roots) or os.path.islink(d):
            continue
        for sub, _dn, _fn in sorted(os.walk(d, topdown=False), key=lambda t: len(t[0]), reverse=True):
            try:
                os.rmdir(sub)
                if sub == d:
                    n += 1
            except OSError:
                break
    return n


_PS = r"""
$sh = New-Object -ComObject WScript.Shell
$out = @()
foreach ($p in @(%s)) {
  try { $t = $sh.CreateShortcut($p).TargetPath } catch { continue }
  if ($t) { $out += [pscustomobject]@{ p = $p; t = $t } }
}
ConvertTo-Json -InputObject @($out) -Compress
"""


def _local_drive_exists(path):
    drive = os.path.splitdrive(path)[0]
    return bool(drive) and not drive.startswith("\\\\") and os.path.exists(drive + "\\")


def find_broken_shortcuts(roots, cancel=None, limit=300):
    """(percorso, dimensione, data, destinazione) dei collegamenti il cui bersaglio non esiste più.
    Si ignorano quelli senza destinazione, di rete o su dischi non collegati."""
    lnks = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for path, size, mtime in cleaner.walk_files(root, cancel, limit=50000):
            if path.lower().endswith(".lnk"):
                lnks.append((path, size, mtime))
                if len(lnks) >= 2000:
                    break
    if not lnks or not winutil.IS_WIN:
        return []
    by_path = {p: (s, m) for p, s, m in lnks}
    quoted = ",".join("'" + p.replace("'", "''") + "'" for p in by_path)
    data = winutil.powershell_json(_PS % quoted, 60)
    out = []
    for row in data or []:
        p, t = row.get("p"), row.get("t") or ""
        if p not in by_path or not t or not _local_drive_exists(t):
            continue
        if not os.path.exists(t):
            out.append((p, by_path[p][0], by_path[p][1], t))
            if len(out) >= limit:
                break
    return out

