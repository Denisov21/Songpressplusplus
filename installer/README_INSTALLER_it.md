# Come compilare il programma di installazione Windows

> **A partire dalla versione 8.2** Songpress++ per Windows viene distribuito **solo a 64 bit**.
> L'installer a 32 bit non viene più compilato né pubblicato.

Per compilare il programma di installazione Windows è necessario scaricare:

- I binari Windows x64 di `uv`, ad esempio [Releases · astral-sh/uv](https://github.com/astral-sh/uv/releases/)
- Il [compilatore NSIS](https://nsis.sourceforge.io/Download) — scaricare la versione **64 bit** (`amd64` / `x64`).
  Per uso in CI/CD: [Install NSIS compiler 64bit · GitHub Actions Marketplace](https://github.com/marketplace/actions/install-nsis-compiler)

Estrarre `uv.exe` dallo zip nella sottocartella `uv-x86_64\` (architettura x86_64 / AMD64).
Lo script `.nsi` punta direttamente a questa sottocartella: non è necessario copiare `uv.exe`
nella cartella `installer\` principale.

> **Nota antivirus — `uv.exe` non è un virus:** Alcuni antivirus potrebbero segnalare
> `uv.exe` come sospetto a causa dell'euristica sui file eseguibili di nuova generazione.
> Si tratta di un **falso positivo**: `uv.exe` è uno strumento open source legittimo,
> sicuro e ampiamente diffuso nella comunità Python
> ([astral-sh/uv](https://github.com/astral-sh/uv)). Se il tuo antivirus lo blocca,
> aggiungi un'eccezione per la cartella `installer/`.

Avviare poi il compilatore NSIS e compilare `songpress__x64.nsi`.

## Compilazione passo per passo

1. Apri il programma NSIS
2. Clicca su **Compile NSI scripts**
3. Premi **File → Load Script**
4. Seleziona `songpress__x64.nsi`
5. Clicca **Compile**

## File NSI

Codifica del file NSI: **UTF-8 con BOM** (`EF BB BF`) oppure **UTF-16 LE con BOM** (`FF FE`).
Il BOM è obbligatorio per la modalità Unicode di NSIS: senza BOM il file viene letto come ANSI
e accenti e simboli (es. `⚠`) compaiono rovinati (`installerÃ`, `âš`).

Lo script contiene:

```nsi
Unicode true
!include "MUI2.nsh"
```

Non sono necessarie DLL esterne né direttive `!addplugindir`: l'installer
usa i plugin **NScurl**, **ExecDos**, **nsExec** e **System**, tutti già inclusi in NSIS.

La versione viene letta automaticamente da `pyproject.toml` tramite `!searchparse`,
quindi non è necessario aggiornarla manualmente nello script NSI.

## Versione di Python e dipendenze

Lo script fissa la versione di Python con `--python` in `uv tool install`. Il valore **non è
scritto nel file `.nsi`**: viene letto in fase di compilazione da `pyproject.toml`, sezione
`[tool.songpress]`, chiave `installer-python` (se manca, la compilazione si ferma con un errore).
Senza questo parametro `uv` può scegliere una versione troppo recente, per cui alcune dipendenze
non hanno ancora un pacchetto pronto (wheel): `uv` prova allora a compilarle dai sorgenti e
l'installazione può fallire. È successo con Python 3.15: la compilazione di Pillow 11.3.0 si
fermava con un errore su `zlib`.

Prima di cambiare `installer-python`, controlla su [PyPI](https://pypi.org) che tutte le
dipendenze con codice compilato (ad esempio wxPython e Pillow) abbiano un wheel a 64 bit per
quella versione di Python e che `pyproject.toml` consenta quelle versioni. Poi ricompila e
prova l'installazione.

## Plugin per la verifica della connessione Internet

L'installer usa **NScurl** (built-in NSIS) — nessuna DLL esterna richiesta.

```nsi
NScurl::http GET "http://1.1.1.1/" "$PLUGINSDIR\nettest.tmp" /TIMEOUT 10000 /END
Pop $0   ; "OK" oppure stringa di errore
Delete "$PLUGINSDIR\nettest.tmp"
```

URL di test: `http://1.1.1.1/` — IP di Cloudflare, risponde sempre in pochi millisecondi
senza SSL, evitando possibili blocchi TLS.

Il test (se l'opzione è spuntata) viene eseguito **prima** di rimuovere un'eventuale versione
precedente: senza connessione la vecchia versione resta installata.

## Plugin usati e cartelle Unicode

Lo script usa `Unicode true`, quindi NSIS carica i plugin solo dalle cartelle `*-unicode`
della sua directory `Plugins\`; per l'installer a 64 bit la cartella è `amd64-unicode`.

Le cartelle `*-ansi` non vengono usate. Plugin utilizzati: `NScurl`, `ExecDos`, `nsExec`,
`nsDialogs`, `System`, `StartMenu`. Sono tutti presenti nell'installazione standard di NSIS.

## Schermata di installazione: barra, rotella e log di uv

`uv tool install` può durare diversi minuti. Per evitare che l'installer sembri bloccato
(barra ferma e log immobile) lo script usa tre funzioni:

| Funzione | Cosa fa |
|----------|---------|
| `BusyBarStart` / `BusyBarStop` | Durante `uv` la barra di avanzamento passa in modalità "marquee" (`PBS_MARQUEE`, `PBM_SETMARQUEE`) e scorre in continuazione; alla fine torna normale. |
| `RunUvSpinner` | Lancia `uv` in modo asincrono con `ExecDos` e, finché è in esecuzione, mostra nel sottotitolo della finestra una rotella di testo (`\|/-`) aggiornata ogni 120 ms. A fine installazione ripristina il sottotitolo originale. Se `ExecDos` non parte, ripiega su `nsExec` (senza rotella). |
| `UvLogPump` | `uv` scrive l'output su un file (`cmd.exe /c ... > uv_install.log 2>&1`); a ogni giro il file viene copiato con `CopyFile` (perché `uv` lo tiene aperto in scrittura e `FileOpen` non riuscirebbe a leggerlo) e le righe complete nuove sono mostrate nel log con `DetailPrint`. |

Il testo della rotella è localizzato (`STR_WAIT_SPIN`, italiano/inglese). I file temporanei
(`uv_install.log` e la copia `uv_install.log.rd`) stanno in `$PLUGINSDIR`, che NSIS elimina
al termine dell'installazione.

`BusyBarStart` / `BusyBarStop` sono usate anche durante la rimozione della versione precedente
(vedi [Disinstallazione e aggiornamento](#disinstallazione-e-aggiornamento)).

## Struttura delle cartelle

```
installer/
├── songpress__x64.nsi
├── songpressplusplus.ico
├── uv-x86_64/               ← uv a 64 bit (x86_64 / AMD64)
│   └── uv.exe
└── tools/
    ├── rcedit-x64.exe
    └── set_iconx64.bat
```

`license.txt` e `pyproject.toml` stanno invece nella radice del progetto, un livello sopra
`installer/`.

> La cartella `plugins/` non è necessaria: l'installer usa soltanto plugin
> già inclusi in NSIS (NScurl, ExecDos, nsExec, ...) e non richiede DLL esterne.

## Cartella tools/

La cartella `tools/` contiene utility usate **solo durante la build** — non vengono
incluse nell'installer né nell'applicazione finale.

| File | Scopo |
|------|-------|
| `rcedit-x64.exe` | Tool da riga di comando per incorporare un'icona in un `.exe` Windows |
| `set_iconx64.bat` | Script di supporto che usa `rcedit-x64.exe` |

### Come usare il bat

Eseguire `set_iconx64.bat` **dopo** aver compilato l'applicazione con cx_Freeze e **prima**
di compilare l'installer NSIS, in modo che il `.exe` finale abbia già l'icona corretta.

1. Fare doppio clic sul bat (richiederà i privilegi di amministratore automaticamente)
2. Quando richiesto, trascinare `SongPressPlusPlus.exe` nella finestra (oppure incollare il percorso)
3. Quando richiesto, trascinare `songpressplusplus.ico` nella finestra (oppure incollare il percorso)
4. Lo script applicherà l'icona, confermerà il successo e **riavvierà automaticamente Explorer** per aggiornare la cache delle icone

> **Download rcedit**: https://github.com/electron/rcedit/releases — scaricare
> `rcedit-x64.exe` e posizionarlo nella cartella `tools/`.

> **Nota antivirus**: Windows Defender potrebbe segnalare rcedit come `Exploit.PayloadProtect`.
> Si tratta di un **falso positivo** dovuto alla natura dello strumento (modifica binari exe).
> Per sbloccarlo: Sicurezza di Windows → Protezione da virus e minacce → Cronologia protezione
> → seleziona il rilevamento → Azioni → **Consenti nel dispositivo**.

La cartella `installer\` può essere posizionata ovunque all'interno dell'albero
del progetto. Lo script usa `SRCDIR = "${__FILEDIR__}\.."`, quindi `pyproject.toml`
viene sempre risolto in modo relativo al file `.nsi` stesso, indipendentemente
dalla directory di lavoro da cui viene lanciato NSIS.

## ⚠️ Non installare in Programmi

**Non installare Songpress++ nella cartella `C:\Program Files` o `C:\Program Files (x86)`.**

Queste cartelle sono protette da UAC (User Account Control) e richiedono privilegi di
amministratore per qualsiasi scrittura. Songpress++ scarica e aggiorna i propri pacchetti
a runtime tramite `uv`: se installato in `Program Files`, queste operazioni fallirebbero
silenziosamente o causerebbero errori di accesso negato.

Usare sempre il percorso predefinito proposto dall'installer (`%LOCALAPPDATA%`),
che non richiede privilegi elevati.

## Percorsi di installazione

| Cosa | Percorso |
|------|----------|
| Applicazione | `%LOCALAPPDATA%\Songpress++\bin\SongPressPlusPlus.exe` |
| Template canzoni | `<cartella di installazione>\Songpress\templates\songs\` |
| Template slide | `<cartella di installazione>\Songpress\templates\slides\` |
| Font | `<cartella di installazione>\Songpress\templates\fonts\` |
| Dizionario personale | `<cartella di installazione>\Songpress\user_dict.txt` |
| Log di avvio | `<cartella di installazione>\startup.log` |

`<cartella di installazione>` è la cartella scelta nell'installer (predefinita:
`%LOCALAPPDATA%\Songpress++`). I dati utente stanno quindi **sull'unità dove Songpress++ è
installato**, non sempre su `C:`: se si installa in `D:\Songpress++` i dati sono in
`D:\Songpress++\Songpress\`.

L'intera cartella `templates\` del pacchetto uv viene copiata ricorsivamente in
`<cartella di installazione>\Songpress\templates\` durante l'installazione.

Se in un aggiornamento si sceglie una cartella diversa dalla precedente, l'installer **sposta**
la cartella `Songpress` in quella nuova (i file dell'utente prevalgono; l'originale è cancellato
solo se la copia riesce).

Se la cartella di installazione non è scrivibile, il programma prova `X:\Songpress` sulla stessa
unità e solo in ultima istanza ripiega su `%APPDATA%\Songpress++`.

Il log di avvio `startup.log` (diagnostica di avvio e doppio clic sui file) viene scritto nella
`<cartella di installazione>`, quindi anch'esso **sull'unità dove Songpress++ è installato**. Lo scrive
un solo punto del codice, `startup_log()` in `Globals.py`; se l'installazione non viene riconosciuta
(esecuzione da sorgente) si ripiega sul vecchio percorso `%LOCALAPPDATA%\Songpress++\startup.log`.

### Migrazione dalle versioni precedenti

Al primo avvio, se esiste `%APPDATA%\Songpress++`, il programma **sposta** il suo contenuto
(template personalizzati, configurazione) in `<cartella di installazione>\Songpress\`:
i file dell'utente prevalgono su quelli copiati dall'installer e la vecchia cartella viene
rimossa solo se è stata svuotata del tutto. Un file marcatore (`.migrated_from_appdata`)
impedisce di ripetere l'operazione.

### Disinstallazione e aggiornamento

- **Disinstallazione normale**: l'uninstaller **chiede conferma** prima di rimuovere
  `<cartella di installazione>\Songpress\` (default: **No**, cioè conserva). Per un eventuale residuo in
  `%APPDATA%\Songpress++` (versioni precedenti) la domanda è separata (default: No).
- **`startup.log`**: viene sempre rimosso dall'uninstaller, senza chiedere conferma.
- **Aggiornamento**: l'installer legge dal registro dove si trova la versione precedente (anche su
  un'altra unità) e **propone la stessa cartella**. Dopo l'avviso OK / Annulla, la rimozione si
  vede nella pagina di avanzamento (sezione `-RemovePrevious`, che deve restare la prima).
  La vecchia versione è rimossa con `/S`, quindi i dati utente sono sempre conservati. Gli
  uninstaller delle versioni precedenti possono mostrare ancora il messaggio finale di rimozione.
- **Versione precedente irraggiungibile** (unità scollegata, lettera cambiata): si può scegliere
  **Riprova**, **Ignora** (installa senza rimuoverla; con `/S` è automatico) o **Interrompi**.
  Ignorando, i dati rimasti su quell'unità non vengono spostati.

## Font nella cartella `templates\fonts\` — obbligatori e facoltativi

Songpress++ carica automaticamente ogni file `.ttf` presente in
`templates\fonts\` come font privato (`wx.Font.AddPrivateFont`) e ne usa la
copertura Unicode Musical Symbols (U+1D100–U+1D1FF) per disegnare e stampare i
simboli musicali. Non dipende dai font installati nel sistema: contano solo i
file di questa cartella.

| Font | Stato | Note |
|------|-------|------|
| `FreeSerif.ttf` | **Obbligatorio** | Unico font indispensabile. Fornisce la copertura SMP a schermo ed è quello che il codice di stampa rasterizza via FreeType (Pillow). Senza questo file i simboli musicali non vengono resi. |
| `FreeSerifBold.ttf` | Facoltativo | Registrato ma non necessario: il simbolo è sempre disegnato in tondo e peso normale, quindi la variante grassetto non viene mai richiesta. |
| `FreeSerifItalic.ttf` | Facoltativo | Come sopra — la variante corsivo non è usata per i simboli. |
| `FreeSerifBoldItalic.ttf` | Facoltativo | Come sopra — la variante grassetto-corsivo non è usata. |
| Altri `.ttf` (es. `Bravura.ttf`, `NotoMusic.ttf`, `NotoMusicRegular.ttf`) | Facoltativi | Supportati: se aggiunti dall'utente vengono caricati automaticamente per ampliare la copertura SMP. Non inclusi di default. |

In breve: **tieni `FreeSerif.ttf`**; i tre file FreeSerif Bold/Italic/BoldItalic
si possono rimuovere senza alcun effetto sulla resa dei simboli musicali (~1,8 MB
risparmiati). Su Windows 10/11 resta comunque disponibile `Segoe UI Symbol` come
fallback di sistema, che non è un file di questa cartella.

## Opzioni della pagina di installazione

Songpress++ propone come cartella `%LOCALAPPDATA%\Songpress++` (modificabile, esclusa
«Programmi») e crea le scorciatoie nel menu Start. La pagina delle opzioni permette di configurare:

| Opzione | Default | Descrizione |
|---------|---------|-------------|
| **Associa estensioni** | ✔ | Associa `.crd .pro .chopro .chordpro .cho .tab .sng` a Songpress++ |
| **Verifica connessione** | ✔ | Testa la connessione Internet prima di scaricare i pacchetti |
| **Collegamento sul Desktop** | ✔ | Crea un collegamento `.lnk` sul Desktop |

La lingua dell'installer (italiano/inglese) viene selezionata all'avvio.

## Associazione file e pulizia ProgID legacy

L'installer registra le estensioni di file sotto il ProgID `SongpressPlusPlus.ChordPro`
nel registro utente (`HKCU\Software\Classes`).

Versioni precedenti dell'installer usavano i ProgID `Songpress.crd` e `Songpress.ChordPro`
(errati), che potevano impedire l'apertura dei file `.crd` con doppio clic anche dopo una
reinstallazione. Lo script `.nsi` attuale include una **pulizia automatica** di entrambi
i ProgID legacy:

- **In fase di installazione**: prima di registrare le nuove associazioni, vengono rimossi
  `HKCU\Software\Classes\Songpress.crd`, `HKCU\Software\Classes\Songpress.ChordPro` e le
  relative voci `OpenWithProgids` per tutte le estensioni gestite (`.crd`, `.pro`, `.chopro`,
  `.chordpro`, `.cho`, `.tab`, `.sng`).
- **In fase di disinstallazione**: vengono rimossi entrambi i ProgID legacy e le relative
  voci `OpenWithProgids`; successivamente la macro `APP_UNASSOCIATE` cancella, per ogni estensione
  gestita, l'intera chiave `HKCU\Software\Classes\.EXT`, più la chiave
  `HKCU\Software\Classes\SongpressPlusPlus.ChordPro`. Attenzione: eventuali associazioni di
  altri programmi registrate dall'utente sotto le stesse chiavi `.EXT` vengono rimosse.

## Spazio richiesto visualizzato dal wizard

Nella pagina di scelta della cartella il wizard mostra lo spazio richiesto (ad esempio
`Spazio richiesto: 266.0 MB`). Il valore **non è calcolato da NSIS**: va scritto **a mano**
nel file `.nsi`, nella riga `AddSize` della `Section "Songpress++"`. Quando la dimensione
reale dell'installazione cambia, va aggiornato a mano in `songpress__x64.nsi`.

Senza `AddSize` il wizard mostrerebbe solo **100 KB**, perché NSIS conta soltanto i file
fisicamente inclusi nel pacchetto (in questo caso la sola icona `.ico`). Il grosso
dell'installazione — Python, i pacchetti uv, i tool — viene scaricato e installato a
runtime da `uv tool install` e NSIS non può calcolarlo in anticipo: per questo lo script
dichiara una stima con `AddSize`:

```nsi
Section "Songpress++" SongpressSection
  SectionIn RO
  AddSize 272349   ; spazio stimato: ~266 MB (uv + Python + pacchetti)
  SetOutPath "$INSTDIR"
```

Il valore `272349` è espresso in KB e corrisponde a circa 266 MB (272349 ÷ 1024 ≈ 266 MB). Se l'installazione reale
cambia dimensione in futuro, aggiorna questo valore misurando le cartelle
`$INSTDIR\bin`, `$INSTDIR\tools` e `$INSTDIR\python` dopo un'installazione completa.

### Come ricavare la dimensione dell'installazione

Il valore per `AddSize` si misura a mano dopo un'installazione completa:

1. **Installa su una macchina pulita**: disinstalla ogni versione precedente (scegliendo di non
   conservare la cartella `Songpress`), poi installa normalmente. A fine installazione l'installer
   cancella già `$INSTDIR\cache`, quindi la misura non la include.
2. **Misura la cartella di installazione** in PowerShell. Cambia il percorso se hai installato altrove
   (ad esempio su `E:`: `E:\Users\Utente\AppData\Local\Songpress++`):

   ```powershell
   $d = "$env:LOCALAPPDATA\Songpress++"
   $b = (Get-ChildItem $d -Recurse -File -Force | Measure-Object Length -Sum).Sum
   "{0:N0} KB  ({1:N1} MB)" -f ($b/1KB), ($b/1MB)
   ```

   Il numero in **KB** è quello da scrivere in `AddSize` (ad esempio `272349` ≈ 266 MB). Per vedere
   quale parte pesa di più:

   ```powershell
   Get-ChildItem $d -Directory | ForEach-Object {
     $s = (Get-ChildItem $_.FullName -Recurse -File -Force | Measure-Object Length -Sum).Sum
     "{0,-12} {1,8:N1} MB" -f $_.Name, ($s/1MB)
   }
   ```

   Le cartelle da aspettarsi sono `bin`, `tools` e `python`, più `Songpress` (template e font).
3. **Aggiorna `AddSize`** in `songpress__x64.nsi`. Conviene arrotondare per eccesso di qualche
   percento, così il wizard non sottostima lo spazio.

Usa la **somma dei byte** come sopra: la "Dimensione su disco" di Esplora file è più alta, perché
conta i cluster interi per ogni file.

In alternativa, lo script grafico `misura_installazione.py` (Python, solo libreria standard) fa lo
stesso: chiede l'unità di installazione (ad esempio `E:`), trova la cartella di Songpress++, mostra
il peso di ogni sottocartella, il totale e l'`AddSize` suggerito (+5 %), e può aggiornare la riga
`AddSize` nei file `.nsi` scelti mantenendo BOM UTF-8 e fine riga. Avvio:
`python misura_installazione.py`. Scegli `songpress__x64.nsi`.

## Modifica nome e versione programma

![Songpress++ cambio nome e versione](../src/songpressplusplus/img/GUIDE/Versione_it.png)

## Risultato finale

Se la compilazione va a buon fine, nella cartella `installer/` apparirà il file:

```
songpress++64bit-setup.exe         ← installer a 64 bit
```

### Ordine di build consigliato

1. Compilare l'applicazione con cx_Freeze
2. Eseguire `tools\set_iconx64.bat` per incorporare l'icona in `SongPressPlusPlus.exe`
3. Compilare lo script NSIS per generare l'installer



## Icona mancante sull'exe e nel menu "Apri con" — risolto nel file .nsi

![Songpress++ problema con Apri con](../src/songpressplusplus/img/GUIDE/Powershell_it.png)

**Sintomo:** Dopo l'installazione, `SongPressPlusPlus.exe` non mostra l'icona in
Esplora file, nel menu contestuale "Apri con" e nella barra delle applicazioni.

**Causa:** `uv tool install` genera l'exe senza icona incorporata.

**Fix applicato nello script `.nsi`:** Durante l'installazione, `rcedit` viene estratto
in `$PLUGINSDIR` e incorpora automaticamente l'icona nell'exe subito dopo che `uv`
lo ha creato:

```nsi
; 6b. Incorpora icona nell'exe tramite rcedit
!if /FileExists "${SRCDIR}\installer\tools\rcedit-x64.exe"
  File "/oname=$PLUGINSDIR\rcedit.exe" "${SRCDIR}\installer\tools\rcedit-x64.exe"
!endif
${If} ${FileExists} "$PLUGINSDIR\rcedit.exe"
  nsExec::ExecToLog '"$PLUGINSDIR\rcedit.exe" "$SongpressExe" --set-icon "$INSTDIR\songpressplusplus.ico"'
  Pop $0
${EndIf}
```

`rcedit` viene estratto in `$PLUGINSDIR` (cartella temporanea di NSIS, eliminata al
termine) e non viene incluso nell'installazione finale.

**Workaround manuale (con installer precedenti):** Usare il bat `tools\set_iconx64.bat`
— trascinare l'exe e l'ico quando richiesto. Il bat
aggiorna automaticamente la cache icone di Windows e riavvia Explorer.

> **Nota:** Se si reinstalla Songpress++ tramite `uv tool install` senza ricompilare
> l'installer, l'exe viene sovrascritto e l'icona va persa. Ricompilare l'installer
> con il file `.nsi` aggiornato per incorporare l'icona automaticamente a ogni installazione.

## Collegamento nel menu Start mancante — risolto nel file .nsi

**Sintomo:** Dopo un'installazione standard, Songpress++ non appare nella griglia delle
app del menu Start di Windows 11.

**Causa:** il collegamento può mancare se non viene creato dalla `Section` principale, oppure
se Windows non aggiorna subito la cache del menu Start.

**Fix applicato nello script `.nsi`:** Nella `Section -Post` un blocco di fallback ricrea il
collegamento se mancante e forza l'aggiornamento della cache di Windows tramite
`SHChangeNotify`. Se l'installazione viene interrotta con `Abort` (ad esempio perché `uv`
fallisce), `-Post` **non** viene eseguita. Inoltre, nella pagina finale del wizard viene mostrato
il messaggio:

- 🇮🇹 *Per completare l'installazione e visualizzare Songpress++ nel menu Start, è consigliato riavviare il computer.*
- 🇬🇧 *To complete the installation and make Songpress++ appear in the Start menu, it is recommended to restart your computer.*

```nsi
; Section -Post — fallback collegamento + notifica Windows
${If} $SongpressExe == ""
  StrCpy $SongpressExe "$INSTDIR\bin\SongPressPlusPlus.exe"
${EndIf}
!insertmacro MUI_STARTMENU_GETFOLDER Application $ICONS_GROUP
${Unless} ${FileExists} "$SMPROGRAMS\$ICONS_GROUP\Songpress++.lnk"
  CreateDirectory "$SMPROGRAMS\$ICONS_GROUP"
  CreateShortCut "$SMPROGRAMS\$ICONS_GROUP\Songpress++.lnk" \
    "$SongpressExe" "" "$INSTDIR\songpressplusplus.ico" 0
${EndUnless}
System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, i 0, i 0)'
```

**Workaround manuale (con installer precedenti):** Creare manualmente il collegamento:

1. Aprire `%APPDATA%\Microsoft\Windows\Start Menu\Programs\` in Esplora file
2. Creare una nuova cartella chiamata `Songpress++`
3. Navigare in `%LOCALAPPDATA%\Songpress++\bin\`, clic destro su `SongPressPlusPlus.exe` → *Crea collegamento*
4. Spostare il collegamento nella cartella creata al passo 2

> **Nota sul BOM:** NSIS richiede che i file `.nsi` abbiano il BOM: UTF-8 (`EF BB BF`) oppure
> UTF-16 LE (`FF FE`). Senza BOM accenti e simboli risultano rovinati; un doppio BOM causa
> l'errore `Invalid command: "﻿;"` alla riga 1. Verificare che il file inizi con un solo BOM
> seguito dal primo carattere `;`. Se si modifica il file con un editor, salvarlo come
> "UTF-8 con BOM".

## Note

### SongpressOpen.pyw

Dopo l'installazione potrebbe essere presente nella cartella `bin\` il file
`SongpressOpen.pyw`. Si tratta di un residuo del Songpress originale di Luca Allulli
e non è referenziato da nessuna parte del progetto (né in `pyproject.toml` né negli
script NSI). **Può essere cancellato tranquillamente.**



### Verificare la versione di uv (PowerShell)

Sostituire `<percorso-installer>` con il percorso effettivo della cartella `installer\` sul proprio sistema.

**64 bit (`uv-x86_64`):**

```powershell
& "<percorso-installer>\uv-x86_64\uv.exe" --version
```

Esempio di output:

```
uv 0.11.14 (3fdfdc7d4 2026-05-12 x86_64-pc-windows-msvc)
```

---
*Questo file è codificato UTF-8 senza BOM.*
