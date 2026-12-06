"""Rapporto di testo del controllo, da salvare in un file scelto dall'utente. Non viene inviato da nessuna parte."""
import time

from . import history
from .i18n import tr, trf

TAG = {"ok": "[OK]", "info": "[i] ", "warn": "[!!]", "bad": "[XX]", "na": "[--]"}


def build(sec, priv, changes, version, now=None, previous_ts=None):
    now = now or time.time()
    L = []
    L.append("GhostALO %s - %s" % (version, tr("Rapporto del controllo")))
    L.append(tr("Data: ") + time.strftime("%Y-%m-%d %H:%M", time.localtime(now)))
    L.append("")
    L.append(tr("Questo file è stato creato sul tuo computer e non è stato inviato da nessuna parte. Contiene nomi di programmi e percorsi: controllalo prima di condividerlo."))
    L.append(tr("Non è un antivirus: i risultati sono indizi, non prove."))
    L.append("")
    L.append("== " + tr("CAMBIAMENTI DALL'ULTIMO CONTROLLO") + " ==")
    if previous_ts is None:
        L.append(tr("Primo controllo salvato: non c'è niente da confrontare."))
    else:
        L.append(tr("Controllo precedente: ") + time.strftime("%Y-%m-%d %H:%M", time.localtime(previous_ts)))
        if not changes:
            L.append(tr("Nessun cambiamento."))
        for c in changes:
            L.append(history.describe(c))
    L.append("")
    L.append("== " + tr("SICUREZZA DEL COMPUTER") + " ==")
    for c in sec:
        L.append("%s %s%s" % (TAG.get(c.status, "[?]"), c.title, (" - " + c.detail) if c.detail else ""))
    L.append("")
    L.append("== " + tr("DA VERIFICARE (PRIVACY)") + " ==")
    f = priv.findings()
    if not f:
        L.append(tr("Nessun segnale evidente."))
    for c in f:
        L.append("%s %s%s" % (TAG.get(c.status, "[?]"), c.title, (" - " + c.detail) if c.detail else ""))
    L.append("")
    L.append("== " + trf("PROGRAMMI ALL'AVVIO (%s)", len(priv.startup)) + " ==")
    for c in priv.startup:
        L.append("- %s: %s" % (c.title, c.detail))
    L.append("")
    L.append("== " + tr("ATTIVITÀ PIANIFICATE (NON MICROSOFT)") + " ==")
    if priv.tasks is None:
        L.append(tr("Non verificabile."))
    elif not priv.tasks:
        L.append(tr("Nessuna."))
    for c in priv.tasks or []:
        L.append("- %s: %s" % (c.title, c.detail))
    L.append("")
    L.append("== " + tr("ESTENSIONI DEL BROWSER") + " ==")
    if not priv.extensions:
        L.append(tr("Nessuna estensione trovata (Chrome, Edge, Brave)."))
    for c in priv.extensions:
        L.append("- %s - %s" % (c.title, c.detail))
    L.append("")
    if priv.proxy:
        L.append("== " + tr("PROXY") + " ==")
        L.append(priv.proxy.detail)
    return "\n".join(L) + "\n"
