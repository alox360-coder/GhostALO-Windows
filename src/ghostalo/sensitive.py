"""Cerca file con nomi che fanno pensare a password o chiavi lasciati in giro. Si guardano SOLO i nomi: il contenuto non viene mai letto."""
import os

from . import cleaner
from .i18n import tr

EXT = {
    ".pem": "Chiave o certificato", ".key": "Chiave", ".ppk": "Chiave SSH (PuTTY)", ".pfx": "Certificato con chiave privata",
    ".p12": "Certificato con chiave privata", ".kdbx": "Archivio password (KeePass)", ".kdb": "Archivio password (KeePass)",
    ".keystore": "Keystore", ".jks": "Keystore", ".wallet": "Portafoglio crypto",
}
EXACT = {
    "id_rsa": "Chiave SSH privata", "id_ed25519": "Chiave SSH privata", "id_ecdsa": "Chiave SSH privata", "id_dsa": "Chiave SSH privata",
    "wallet.dat": "Portafoglio crypto", ".env": "File di configurazione con segreti", "credentials": "Credenziali",
    ".netrc": "Credenziali di accesso", "secrets.json": "Segreti",
}
WORDS = (
    ("password", "Nome che parla di password"), ("passwd", "Nome che parla di password"),
    ("credenzial", "Nome che parla di credenziali"), ("credential", "Nome che parla di credenziali"),
    ("passphrase", "Frase segreta"), ("seed phrase", "Frase di recupero crypto"), ("seedphrase", "Frase di recupero crypto"),
    ("recovery key", "Chiave di ripristino"), ("recovery_key", "Chiave di ripristino"), ("bitlocker", "Chiave BitLocker"),
    ("backup code", "Codici di backup"), ("backup_code", "Codici di backup"), ("api key", "Chiave API"), ("api_key", "Chiave API"),
    ("apikey", "Chiave API"), ("secret", "Nome che parla di segreti"), ("private key", "Chiave privata"), ("private_key", "Chiave privata"),
    ("chiave privata", "Chiave privata"), ("2fa", "Codici di verifica in due passaggi"),
)
TEXTLIKE = (".txt", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".json", ".md", ".rtf", ".odt", ".pdf", ".log", ".ini", ".cfg", ".yml", ".yaml", "")


class Hit:
    def __init__(self, path, reason, size, mtime):
        self.path = path
        self.reason = reason
        self.size = size
        self.mtime = mtime


def classify(name):
    """Motivo (in italiano, tradotto dopo) per cui il nome è sospetto, oppure None."""
    low = name.lower()
    if low in EXACT:
        return EXACT[low]
    ext = os.path.splitext(low)[1]
    if ext in EXT:
        return EXT[ext]
    if ext in TEXTLIKE:
        for w, why in WORDS:
            if w in low:
                return why
    return None


def find(roots, cancel=None, limit=200):
    hits = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for path, size, mtime in cleaner.walk_files(root, cancel, skip_dirs=("AppData", "$Recycle.Bin", "node_modules", ".git", "site-packages")):
            why = classify(os.path.basename(path))
            if why:
                hits.append(Hit(path, tr(why), size, mtime))
                if len(hits) >= limit:
                    return hits
    hits.sort(key=lambda h: h.mtime, reverse=True)
    return hits
