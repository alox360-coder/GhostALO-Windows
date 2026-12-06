# GhostALO per Windows (beta)

Programma per Windows in stile terminale (verde su nero) per controllare sicurezza e privacy del PC e fare pulizia.
Versione "gemella" dell'app Android GhostALO: stessa filosofia, ma è un programma scritto da zero.

- **Controllo rapido**: un clic per vedere se qualcosa richiede attenzione. Distingue ciò che è stato controllato da ciò che non si è potuto verificare.
- **Sicurezza del computer**: antivirus registrato, Windows Defender, firewall, aggiornamenti, UAC, Desktop remoto, Secure Boot, BitLocker, account amministratore.
- **Controllo privacy**: programmi all'avvio, attività pianificate non Microsoft, programmi di accesso remoto o di monitoraggio, estensioni dei browser con accesso ampio, file hosts modificato, proxy di sistema.
- **Pulizia**: file temporanei, rapporti di errore, miniature, cache dei browser, elenco dei file recenti, cookie, installer vecchi in Download. Si vede l'elenco, si conferma, e prima di eliminare si ricontrolla che i file non siano cambiati.
- **File grandi e vecchi**: nella cartella utente, con soglia a scelta. I file vanno nel Cestino di GhostALO.
- **Cestino di GhostALO**: tutto ciò che la pulizia elimina viene spostato in un cestino del programma (nella cartella `%LOCALAPPDATA%\GhostALO\Trash`). Si può ripristinare, eliminare per sempre o svuotare, e si svuota da solo dopo 7, 15, 30 (predefinito), 60 o 90 giorni a scelta. Fino a quel momento lo spazio non si libera. GhostALO non elimina mai in modo definitivo senza il tuo comando o la scadenza.

## Limiti

- Non è un antivirus e non ha un database di malware: cerca indizi, non virus.
- Alcuni controlli richiedono i permessi di amministratore; se non sono verificabili lo dice, non li dà per buoni.
- Non invia nulla: non usa la rete.
- Il file `.exe` non è firmato digitalmente: Windows può mostrare l'avviso SmartScreen ("Esegui comunque").

## Scaricare e verificare

Gli `.exe` sono nella sezione **Releases**, con il file `GhostALO.exe.sha256`: confronta l'impronta SHA-256 del file scaricato.

## Sviluppo

```
python -m unittest discover -s tests -v
python -m PyInstaller --onefile --windowed --name GhostALO --paths src main.py
```

I test girano anche fuori da Windows (con un'interfaccia finta). La compilazione avviene in GitHub Actions (`.github/workflows/build.yml`).

## Novità 0.4

- **Cambiamenti dall'ultimo controllo**: il controllo rapido confronta con quello precedente (salvato solo sul tuo PC) e mostra cosa è nuovo, cambiato o sparito.
- **File duplicati**: trova copie identiche in Download, Documenti, Desktop, Immagini, Video e Musica; ne lasci almeno una, le altre vanno nel Cestino di GhostALO.
- **Rapporto in un file**: salva il risultato del controllo in un .txt scelto da te (non viene inviato da nessuna parte).
- **Promemoria**: se l'ultimo controllo è di oltre 30 giorni fa, il menu te lo ricorda (solo quando apri il programma).
- **Anteprima del cestino**: quanto spazio si libera svuotando ora, entro 7 e entro 30 giorni.

## Novità 0.5

- **Pulizia più approfondita**: cache di Discord, Teams, Slack, Spotify, Opera e Vivaldi, cache grafica (DirectX/NVIDIA/AMD), collegamenti rotti. Con i permessi di amministratore (il programma li chiede solo se premi "Riapri come amministratore") anche cache di Windows Update, registri e rapporti di errore di sistema, dump di memoria. Tutto passa dal Cestino di GhostALO. `Windows.old` non viene toccata.
- **Altri strumenti** (menu principale):
  - **Programmi installati**: elenco con dimensione dichiarata e data, per decidere cosa disinstallare (la disinstallazione la fa Windows).
  - **File sensibili**: cerca nei nomi dei file (mai nel contenuto) password, chiavi e codici di recupero lasciati in Download, Desktop e Documenti.
  - **Cancellazione sicura**: sovrascrive un file prima di eliminarlo. Sugli SSD, con OneDrive/sincronizzazioni e con le copie di ripristino di Windows non è una garanzia: la protezione vera è cifrare il disco.
  - **Pulizia automatica**: attività pianificata di Windows (solo per il tuo utente) ogni 7, 14 o 30 giorni; fa solo le voci sicure, salta i programmi aperti, tutto ripristinabile. Si disattiva dalla stessa schermata.
  - **Strumenti privacy rapidi**: cache DNS, appunti, cronologia di Esplora file.
  - **Cartelle vuote**.
