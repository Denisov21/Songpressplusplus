# Struttura del progetto Songpress++

Descrizione di ogni file e cartella presente nel progetto.

---

## Cartelle radice

| Cartella | Descrizione |
| -------- | ----------- |
| `src/` | Codice sorgente dell'applicazione (vedi dettaglio sotto). |
| `installer/` | File per la creazione dell'installer. |
| `build/` | Output di compilazione e packaging. |
| `build_deb/` | Output della build del pacchetto **Debian/Ubuntu** (`.deb`) per Linux. Contiene la struttura di packaging (`DEBIAN/control`, gerarchia `usr/`, ecc.) e gli artefatti generati durante la creazione del pacchetto. |
| `build_appimage/` | Guide di installazione dell'**AppImage** (`INSTALLAZIONE_APPIMAGE.md`, `APPIMAGE_INSTALLATION.md`). |
| `build_tar/` | Guide di installazione dell'archivio **tar** (`INSTALLAZIONE_TAR.md`, `INSTALLATION_TAR.md`). |
| `buld_rpm/` | Guide di installazione del pacchetto **RPM** (`INSTALLAZIONE_RPM.md`, `RPM_INSTALLATION.md`). |
| `dist/` | Distribuzione finale: contiene i file pronti per la distribuzione (es. eseguibili PyInstaller, archivi). |
| `.venv-build/` | Ambiente virtuale Python dedicato alla build/packaging (es. PyInstaller). Separato dall'ambiente di sviluppo principale. |
| `.idea/` | Configurazione IDE (PyCharm). |
| `.git/` | Repository Git. |
| `.github/` | Configurazione GitHub: workflow di **GitHub Actions** (CI/CD), eventuali template per issue e pull request e altri file di automazione del repository. |
| `TOOLS UTILY/` | Raccolta di **strumenti di utilità** e script di supporto standalone (sviluppo, manutenzione, packaging, pulizia installazioni), non facenti parte del codice dell'applicazione (vedi dettaglio sotto). |

---

## File radice

### Configurazione

| File | Descrizione |
| ---- | ----------- |
| `pyproject.toml` | Configurazione del progetto Python (dipendenze, metadata, build system). Fonte unica di verità per versione app e dipendenze. |
| `.gitignore` | Elenco di file e cartelle esclusi dal controllo versione Git (es. `.venv-build/`, `.idea/`, `build/`, `dist/`, `__pycache__/`). Quindi non vengono caricate in Git. |
| `.gitattributes` | Attributi Git per la gestione dei fine riga e dei file binari. |

### Documentazione

| File | Descrizione |
| ---- | ----------- |
| `README.md` | Documentazione principale del progetto in inglese. |
| `README_italian.md` | Documentazione principale del progetto in italiano. |
| `struttura_progetto_it.md` | Questo file. Descrizione di ogni file e cartella del progetto. |
| `Elenco programmi, pacchetti Python e versioni utilizzate.md` | Elenco dei programmi, pacchetti Python e versioni utilizzate. |
| `GUIDA_sostituire_file_songpressplusplus.md` | Guida per sostituire un singolo file di Songpress++ già installato su Linux, senza reinstallare. |
| `patch_debian.md` | Elenco delle patch applicate al codice per la compatibilità con Linux/Debian: come verificarle e applicarle a mano. |

### Script di build e manutenzione

| File | Descrizione |
| ---- | ----------- |
| `build_deb.sh` | Costruisce il pacchetto **.deb**. |
| `build_rpm.sh` | Costruisce il pacchetto **.rpm**, con la stessa logica di `build_deb.sh`. |
| `build_tar.sh` | Costruisce l'archivio **.tar** (`.gz` / `.xz`) con `install.sh` e `uninstall.sh`, a partire dai file prodotti da `build_deb.sh`. |
| `build_appimage.sh` | Costruisce l'**AppImage**. |
| `rinormalizza_lf.bat` | Rinormalizza a LF i fine riga del repository Git (Windows). Non fa il push. |

### Licenza

| File | Descrizione |
| ---- | ----------- |
| `license.txt` | Testo completo della licenza del progetto. |
| `license.txt.tpl` | Template usato per generare `license.txt`. |

---

## Contenuto di `TOOLS UTILY/`

Strumenti di utilità e script di supporto standalone, **non** parte del codice dell'applicazione: servono durante sviluppo, manutenzione, packaging e pulizia delle installazioni. Vanno eseguiti singolarmente, di norma dalla cartella del progetto.

### Script Python (GUI / CLI)

| File | Descrizione |
| ---- | ----------- |
| `sync_deps_gui.py` | Programma con GUI (wxPython) che sincronizza versione app e dipendenze da `pyproject.toml` verso `src/install_check.vbs` (`APP_VERSION`, array `DEPS`, cicli) e `installer/Build-Portable.ps1` (array `$Deps`, preservando le voci extra come `cx_Freeze`). Valuta i marker di piattaforma, ha "Solo anteprima" e "Mostra differenze" (confronto versioni toml ↔ PS1), preferenze di carattere in `sync_deps_gui.prefs.json`. Va tenuto nella radice del progetto, accanto a `pyproject.toml`: `python sync_deps_gui.py`. |
| `aggiorna_versione_gui.py` | Programma con GUI (tkinter) **Aggiorna versione**: aggiorna il numero di versione di Songpress++ in `pyproject.toml` (solo la riga `version`, non le dipendenze), `README.md`, `README_italian.md` e, se presenti, nelle guide di build/installazione (`README_PORTABLE_BUILD_en/it.md`, `DEB_INSTALLATION.md`, `INSTALLAZIONE_DEB.md`, anche in `build/` e `build_deb/`). Non fa sostituzioni cieche: mostra ogni modifica con una casella da confermare o escludere, salta i riferimenti storici ("Fino alla 7.0.1") e può creare un backup `.bak`. Solo libreria standard. |
| `aggiorna_versione_gui.prefs.json` | Preferenze di `aggiorna_versione_gui.py`: stato del backup e delle singole caselle per file, lingua (`it`), carattere e dimensione, cursore sulle voci disattivate, icone. Generato dal programma e ricaricato all'avvio. |
| `FileTransferSongpress.py` | Programma con GUI (tkinter) per trasferire file nella cartella di Songpress++ installato: pulsante di ricerca automatica della cartella (controlla `/usr/lib/python3/dist-packages/songpressplusplus`), backup automatico, supporto `sudo` e pulizia di `__pycache__` e dei file `.pyc` nella destinazione dopo il trasferimento. |
| `cerca_png_nei_py.py` | Programma con GUI (tkinter) **Cerca PNG nei file Python**: scelto un PNG (o scritto il nome) e una cartella, cerca il nome in tutti i `.py` e risponde SÌ/NO con file e riga; opzioni per cercare anche senza `.png` e ignorare le maiuscole. Utile per sapere se un'icona di `img/` è ancora usata. Temi chiaro/scuro/sistema, italiano/inglese, Info sistema; configurazione in `~/.config/cerca_png_nei_py.json`. |
| `misura_installazione.py` | Programma con GUI (tkinter, Windows) che misura la dimensione dell'installazione di Songpress++ su un'unità (totale e dettaglio per sottocartella) e calcola il valore `AddSize` (KB, +5% di margine) per gli script NSIS: copia il numero o la riga completa e può aggiornare direttamente la riga `AddSize` nei file `.nsi` scelti, mantenendo BOM UTF-8 e fine riga. |
| `tooltip_test.py` | Programma di diagnostica (wxPython) che mostra dove compaiono i tooltip su wxGTK e wxMSW, confrontando tecniche diverse per CheckBox e RadioButton nudi o dentro una StaticBox. Conclusione: dentro una StaticBox i controlli vanno creati con parent `sbsizer.GetStaticBox()`. Include temi chiaro/scuro e "Info sistema" con copia negli appunti. |
| `menu_sorter.py` | Strumento standalone wxPython per l'ordinamento alfabetico delle voci di menu nei file **XRC** (wxWidgets) e **FBP** (wxFormBuilder). Carica il file, mostra i menu trovati in un pannello a sinistra e, per il menu selezionato, elenca i gruppi di voci (separati da separatori) con checkbox individuali per scegliere quali ordinare. Supporta "Ordina selezionati", "Ordina tutti" e salvataggio con backup automatico (`.bak`). I colori dell'interfaccia sono personalizzabili tramite `menu_sorter_colors.json` e un dialogo opzioni integrato. Eseguibile direttamente: `python menu_sorter.py`. |
| `menu_sorter_colors.json` | File di configurazione JSON dei colori dell'interfaccia di `menu_sorter.py`. Sovrascrive i valori predefiniti per le chiavi: `DARK_BG`, `PANEL_BG`, `ACCENT`, `ACCENT_LIGHT`, `TEXT_MAIN`, `TEXT_DIM`, `SUCCESS`, `WARNING`. Generato automaticamente dal dialogo Opzioni di `menu_sorter.py`; modificabile anche manualmente. |
| `songpress_cleanup.py` | Tool standalone con GUI (tkinter) per la pulizia completa di installazioni Songpress++ attuali o precedenti. Scansiona cartelle, sottocartelle, collegamenti e chiavi di registro su tutte le unità disponibili, mostra i risultati in una tabella interattiva e permette di eliminarli selettivamente (cartelle → cestino, chiavi registro → eliminazione definitiva). Include il pulsante **Ripristina associazioni** per reimpostare le associazioni file `.crd .pro .chopro .chordpro .cho .tab` senza reinstallare. Nessuna dipendenza esterna — solo librerie standard Windows. |
| `find_unused.py` | Strumento per individuare elementi **non utilizzati** nel progetto (es. funzioni, import, moduli o risorse mai referenziati), utile per ripulire il codice da parti morte prima di release/refactoring. |
| `verifica_rami.py` | Programma **Verifica rami delle icone**: controlla se le icone caricate dai moduli di Songpress++ usano l'SVG, il PNG o il ripiego, eseguendo le vere funzioni di caricamento. Non modifica i sorgenti. |
| `verifica_vettoriale.py` | Programma con GUI (tkinter) **Verifica icone vettoriali**: dice se un'icona è vettoriale o raster in base al contenuto del file, non all'estensione. Solo libreria standard. |

### Documentazione dei tool

| File | Descrizione |
| ---- | ----------- |
| `songpress_cleanup.md` | Documentazione di `songpress_cleanup.py`: avvio, funzionalità, strategia di ricerca cartelle, scansione in due fasi, chiavi di registro controllate. |
| `find_unused_guida.md` | Guida a `find_unused.py`: modalità d'uso, opzioni e interpretazione dei risultati. |
| `guida_associazioni_file.md` | Guida alla verifica e sistemazione delle associazioni file su Windows. Copre: verifica del registro, correzione manuale tramite PowerShell, separazione tra cartella programma (`%LOCALAPPDATA%`) e dati utente (`%APPDATA%`), test di avvio con log diagnostico, reinstallazione pulita e uso della scheda "Associazioni file" in Songpress++. |

### Script di shell (Linux)

| File | Descrizione |
| ---- | ----------- |
| `aggiorna_songpress.sh` | Script Bash che chiede il nome di un file (es. `MyPreferencesDialog.py`), lo prende da `~/Scaricati` e lo copia in `/usr/lib/python3/dist-packages/songpressplusplus` con `sudo`, creando prima un backup `.bak`; alla fine verifica con `cmp` che il file installato sia identico. Output con emoji. |
| `aggiorna_songpress_sh.md` | Documentazione dello script: creazione del collegamento simbolico (`ln -s`) nella cartella principale, `chmod +x` sull'originale, flusso di funzionamento e nota su `$0`/`readlink -f`. |

### Script del Registro di Windows

| File | Descrizione |
| ---- | ----------- |
| `fix_songpress_associations.reg` | ~~Script del Registro di Windows per correggere l'associazione dei file `.crd` (e affini) a Songpress++.~~ **Obsoleto** — le associazioni vengono ora gestite correttamente dal NSIS installer e dal tool `songpress_cleanup.py` (pulsante *Ripristina associazioni*). Conservato solo per riferimento. |

### Sottocartelle di `TOOLS UTILY/`

| Cartella | Descrizione |
| -------- | ----------- |
| `dipendenze_py/` | Programma con GUI (tkinter) **Dipendenze Python** (`dipendenze_py.py`, Windows e Linux): elenca le librerie da installare per un file `.py`, senza eseguirlo, con i comandi di installazione. Contiene anche `avvia.bat`, `avvia.sh`, `LEGGIMI.txt` e `LICENSE`. |
| `fix2/` | Fix per l'**icona di Songpress++** su Windows (script batch + guida). Vedi dettaglio sotto. |

#### Contenuto di `fix2/`

| File | Descrizione |
| ---- | ----------- |
| `fix_icona_songpress.bat` | Script batch di Windows (one-shot, utente corrente) che corregge l'icona generica dei file `.crd .pro .chopro .chordpro .cho .tab .sng`: cancella la chiave `FileExts\.ext` (con `UserChoice`) per le 7 estensioni, notifica la shell (`SHChangeNotify`), aggiorna la cache icone e riavvia Explorer. Non tocca file e non richiede reinstallazione. |
| `fix_icona_songpress.md` | Documentazione del fix: la causa è `FileExts\.ext\UserChoice`, scritta da Explorer e rimasta puntata a un ProgID legacy cancellato. Descrive la macro NSI `APP_CLEAR_USERCHOICE` (in installazione e disinstallazione, x64 e x86, 7 estensioni), il fix per installazioni esistenti e cosa fare se l'icona resta generica. |

---

## Contenuto di `src/`

### Script VBScript

| File | Descrizione |
| ---- | ----------- |
| `install_check.vbs` | Verifica che Python >= 3.12 sia installato, installa o aggiorna le dipendenze e ne controlla le versioni. Dipendenze e versione app sincronizzate da `pyproject.toml` tramite `sync_deps_gui.py`. |
| `diagnostica.vbs` | Script di diagnostica dell'ambiente (Python, pacchetti, percorsi). |
| `Avvio SONGPRESS.vbs` | Avvia Songpress++ in modalità normale. |
| `Avvio SONGPRESS TEST.vbs` | Avvia Songpress++ in modalità test/debug. |

### Avvio della build portabile

| File | Descrizione |
| ---- | ----------- |
| `spp_frozen_main.py` | Punto di avvio per la build congelata con **cx_Freeze**: importa il package `songpressplusplus` e ne chiama `main()`, perché `main.py` usa import relativi e non può essere congelato direttamente. |

### Entry point e core

| File | Descrizione |
| ---- | ----------- |
| `main.py` | **Entry point** dell'applicazione. Avvia il programma, inizializza wxPython e lancia la finestra principale. |

### Finestre e frame

| File | Descrizione |
| ---- | ----------- |
| `SongpressFrame.py` | Finestra principale dell'applicazione. Gestisce il layout generale, la barra dei menu, la toolbar e il coordinamento tra editor e anteprima. Include il comando **Controlla aggiornamenti…** (delega a `UpdateChecker.py`) e il comando **Filigrana…** (aggiungi/rimuovi/configura la filigrana su anteprima, stampa ed export); `DrawOnDC` la disegna dietro al contenuto negli export basati su DC. Gestisce anche **Visualizza → Note accordo {voicing}** (`OnToggleVoicing`): mostra/nasconde le note `{voicing:}` nell'anteprima togliendo le direttive dal testo mostrato (`_strip_voicing_directives`, come per i commenti); lo stato è salvato in config (`show_voicing`) e la voce si disabilita con la pagina chiusa. Contiene anche **Strumenti › Statistiche brano…** (F8, `OnSongStatistics`): struttura, testo, accordi, metadati e valutazione della difficoltà, con una scheda per brano se il file ne contiene più di uno. Le funzioni `_chord_notes`, `_count_altered_chords` e `_chords_outside_key` ricavano le note di ogni accordo per elencare gli accordi con note alterate e le alterazioni oltre a quelle in chiave, secondo la tonalità di `{key:}`. |
| `SongpressToolbars.py` | Mixin `SongpressToolbarsMixin` che raccoglie la costruzione delle `AuiToolBar` di Songpress++ (*Standard*, *Format*, *Insert* e *View*): *Standard* (nuovo/apri/salva, stampa, modifica, copia come immagine, verifica sintassi, opzioni), *Format* (scelta font, etichette strofe, slider accordi, toggle anteprima) e *Insert* (tutti i comandi di inserimento: titolo, sottotitolo, accordo, ritornello, strofa, commento, interruzioni, blocchi, tempo, tonalità, durata, note e rivolto `{voicing:}`, tastiere, immagini, simboli musicali, interlinea) e *View* (anteprima, etichette, guida al passaggio del mouse e i pulsanti che replicano le voci del menu Visualizza: linee di interruzione, durata accordo, note accordo `{voicing}`, frecce, commenti). Le icone vengono cercate prima in `img/vector/<nome>.svg`, poi in `img/<nome>.png`. Ereditato da `SongpressFrame` ed attivato tramite `self._BuildToolbars()`. |
| `ChordProDirectives.py` | Unico punto di definizione delle direttive ChordPro e Songpress++ per l'intellisense dell'editor. Espone tre costanti: `DIRECTIVES` (lista ordinata completa mostrata nel popup di completamento), `SPPLUSPLUS_DIRECTIVES` (set delle direttive esclusive Songpress++, icona 🔧), `DIRECTIVES_NO_VALUE` (set delle direttive senza valore, chiuse con `}` direttamente). Importato da `SongpressFrame` tramite `from . import ChordProDirectives`. Per aggiungere o rimuovere una direttiva è sufficiente modificare questo file. |
| `ChordProDirectiveHelp.py` | Descrizioni brevi delle direttive ChordPro e Songpress++ mostrate come **tooltip** accanto alla voce evidenziata nel popup intellisense (`Ctrl+Spazio`). Contiene il dizionario `_HELP` (direttiva → descrizione in inglese + esempio opzionale), gli alias (`t`, `st`, `soc`, `eoc`, … → direttiva canonica) e la funzione `get_directive_help(nome)`, che restituisce il testo già tradotto tramite `wx.GetTranslation` (stringa vuota = nessun tooltip). Le traduzioni stanno in `ChordProDirectiveHelp.po`. Il tooltip è disegnato da `SongpressFrame` con una `wx.PopupWindow` e un timer (non con il calltip di Scintilla, che chiuderebbe l'elenco di completamento). Per aggiungere o modificare una descrizione basta editare `_HELP`; l'elenco delle direttive resta in `ChordProDirectives.py`. |
| `SDIMainFrame.py` | Frame base SDI (Single Document Interface) da cui `SongpressFrame` eredita. Fornisce la struttura base della finestra con supporto per apertura/salvataggio file. SetMinSize(wx.Size(370, 520)) |

### Editor e rendering

| File | Descrizione |
| ---- | ----------- |
| `Editor.py` | Componente editor di testo. Gestisce l'immissione del testo ChordPro, la colorazione sintattica e le interazioni con la tastiera. |
| `Renderer.py` | Motore di rendering principale. Converte il testo ChordPro in output grafico per l'anteprima e la stampa. |
| `PreviewCanvas.py` | Canvas wxPython che mostra l'anteprima formattata della canzone in tempo reale mentre si modifica. Disegna anche la filigrana **dietro** al brano quando abilitata (metodo `SetWatermark(cfg)`), così non ne oscura il testo. |
| `Watermark.py` | **Filigrana (watermark)** condivisa da anteprima, stampa ed esportazione. Espone `draw_watermark(dc, w, h, cfg)` che disegna un testo diagonale **dietro** al brano (per non oscurarne il testo) su qualsiasi `wx.DC` (schermo, PNG, SVG, EMF, EPS, stampante/CUPS, metafile); la trasparenza è **simulata** sfumando il colore verso il bianco del foglio, perché `SVGFileDC`/`PostScriptDC` non supportano l'alpha. Contiene anche `WatermarkDialog` (abilita/disabilita, testo, opacità, angolo, dimensione, colore, modalità mosaico). Usato da `SongpressFrame.DrawOnDC`, `PreviewCanvas`, `PrintDialog` e `PdfExporter`; impostazioni persistite nelle preferenze (attributi `watermark*`). Comando menu **File → Filigrana…**. |
| `SongTokenizer.py` | Tokenizer del formato ChordPro. Analizza il testo e lo scompone in token (accordi, comandi, testo) interpretabili dal renderer. |
| `MetaFields.py` | Definizione unica dei campi `{meta: campo valore}` per l'uso liturgico (tempo liturgico, momento della messa…) e dei loro valori, in inglese e nella lingua dell'interfaccia. Usato da `SongpressFrame`, `Renderer`, `ChordProDirectives` e `CreaIndice`: per aggiungere un campo o un valore basta modificare questo file. |
| `Tokenizer.py` | Tokenizer generico di supporto, usato da `SongTokenizer` o da altri moduli di parsing. |
| `SongBoxes.py` | Definisce le "box" (blocchi grafici) che compongono il layout di una canzone: strofe, ritornelli, sezioni accordi, ecc. |
| `SongDecorator.py` | Applica decorazioni visive alle box (bordi, sfondi, stili) in base al tipo di sezione. |
| `SongFormat.py` | Gestisce il formato di visualizzazione della canzone: margini, colonne, spaziatura. |
| `WordJoin.py` | **Unione con `_` delle parole spezzate** dagli accordi larghi. Il numero di `_` non si ricava contando le lettere (dipende da font, accordi consecutivi, note `{voicing:}`, frecce e direttive di stile): il brano viene quindi impaginato fuori schermo con lo stesso motore della pagina (`Renderer`, `SongFormat`, `SongDecorator`) e per ogni parola spezzata si misura il vuoto reale da riempire. `join_split_words(...)` ricalcola gli `_` nelle righe richieste (da `first` a `last`): quelli già presenti vengono tolti e rimessi nel numero giusto, quindi l'operazione si può ripetere; i blocchi tab e griglia e le righe di commento (`#`) sono esclusi e, se la corrispondenza tra accordi scritti e disegnati è incerta, la riga resta invariata. `remove_from_text(testo, carattere)` toglie un carattere dal testo lasciando intatte le direttive e i blocchi tab. Usato da `SongpressFrame`. |
| `HTML.py` | Esportazione della canzone in formato HTML. |

### Renderer specifici

| File | Descrizione |
| ---- | ----------- |
| `KlavierRenderer.py` | Renderer per le tastiere di pianoforte (`{taste:}` e `{fingering:}`). Disegna i tasti con le note dell'accordo evidenziate, i numeri delle dita, la freccia di direzione (`^` / `v` dopo l'accordo), il puntino colorato sul Do centrale (`middlec=show`) e dispone più tastiere affiancate, andando a capo quando nell'editor c'è una riga vuota tra due direttive. |
| `GuitarDiagramRenderer.py` | Renderer per i diagrammi di chitarra (`{define:}`). Disegna la tastiera con le dita posizionate. |
| `Voicing.py` | Logica della direttiva **`{voicing: ...}`**: le note dell'accordo (rivolto / disposizione) scritte sopra gli accordi della riga successiva, come `{beats_time:}` ma con testo. Non dipende da `wx`, tranne le funzioni di disegno che usano solo l'API di un DC. Contiene: lettura e scrittura del valore (`parse_voicing`, `format_voicing`, `validate_voicing`) con le opzioni `colour=` e `size=` (`small` / `medium` / `large`) e le voci tra parentesi tonde mostrate tra quadre; la scomposizione degli accordi in note (`parse_chord`, `chord_notes`, `max_inversion`, `build_entry`, `build_directive`: fondamentale, 1°, 2° e 3° rivolto, anche con basso `DO/MI`; le estensioni oltre la settima, come 9 e 11, non aggiungono note); `chords_in_line` (accordi `[..]` di una riga); `voicing_html` per l'esportazione HTML; `voicing_text`, `voicing_extent` e `draw_voicing` per `SongDecorator`. |
| `KeySignature.py` | **Armatura di chiave** (`{keysig: 3#}` / `{keysig: 2b}`): lettura del valore e disegno in SVG, senza dipendenze da `wx`. Accetta da 0 a 7 alterazioni (anche `###`, `bbb`, `2 bemolli`) e le opzioni `left` / `center` / `right`, `size=` (30–300%) e `clef=` (`g`/`sol` predefinita, `f`/`fa`, `both` per il doppio rigo del pianoforte con graffa). Espone `parse` (dati ed elementi non riconosciuti), `build_svg` e `data_uri`: l'SVG è passato al `Renderer` come `{image:}` incorporata, così zoom, stampa ed esportazioni grafiche funzionano come per le altre immagini. I tracciati di chiavi, graffa, diesis e bemolle vengono dal font **Bravura** (© Steinberg, SIL Open Font License 1.1). |
| `ChordArrow.py` | Funzioni di supporto per la **freccia di direzione dell'accordo**. Nei file `.crd` la freccia è un suffisso ASCII dentro le parentesi: `[DO^]` = su, `[DOv]` = giù (sono accettati anche i caratteri `↑` / `↓`). Espone `split_arrow(accordo)` (separa nome e direzione), `arrow_glyph(direzione)`, la costante `SUFFIX` e la sagoma vettoriale della freccia (`arrow_points`, ricavata da un'icona SVG e specchiata per la direzione opposta). `render_icon()` la rasterizza con **Pillow** a risoluzione reale del dispositivo (super-campionamento 8× e riduzione LANCZOS, con cache), così i bordi restano nitidi a qualsiasi zoom; restituisce `None` se Pillow manca. Importato da `SongpressFrame` (`split_arrow`, `SUFFIX`) e dai renderer. |

### Esportatori

| File | Descrizione |
| ---- | ----------- |
| `SongbookExporter.py` | Esporta una raccolta di canzoni come songbook PDF. Genera copertina, un brano per pagina (o più se lungo), indice finale con numero di pagina. Supporta: modalità 2 pagine per foglio, impostazione margini e formato carta, voci dell'indice cliccabili (link PDF interni), risoluzione automatica delle immagini `{image:}` relative alla cartella del file sorgente. |
| `CreaIndice.py` | **Indice dei canti in PDF o DOCX**, comando **File → Crea indice PDF…** (`showCreateIndexDialog`). Legge i file ChordPro di una cartella (e sottocartelle), ricava da ognuno il numero del canto (`{subtitle: Canto numero: 22}`) e il titolo (`{title:}`) e crea un indice ordinato per numero. L'indice può essere diviso in sezioni secondo un metadato (`{meta:}`, es. tempo liturgico o momento della messa, vedi `MetaFields.py`). Si può usare anche da solo: `python CreaIndice.py`. |
| `CanzonatorDialog.py` | Dialogo "Canzonatore": unisce più file ChordPro (`.crd`, `.cho`, `.chordpro`, `.chopro`, `.pro`, `.tab`, `.cpm`, `.sng`) in un unico file. Lista file con **Aggiungi file…**, **Aggiungi cartella…**, Rimuovi, Su/Giù e Svuota; il pulsante **Unisci** è attivo con almeno 2 file. Opzioni: separatore tra i brani (`{new_page}` o riga vuota), inserimento di `{new_song}` a fine brano, encoding di output (UTF-8 / Latin-1) e apertura del file unito nell'editor. Doppio clic su un file lo apre nell'editor (o con il programma predefinito). Al termine mostra un dialogo con link cliccabili al file e alla cartella di destinazione. Punto d'ingresso: `open_canzonatore(owner, parent_frame)`, chiamato da `SongpressFrame`. |
| `PdfExporter.py` | Esporta la canzone (o il canzoniere) in formato PDF. Applica la filigrana quando abilitata: su Linux/macOS tramite `SongpressPrintout` (CUPS), sul path Windows/reportlab disegnandola dietro al contenuto del bitmap di ogni segmento. |
| `PrintDialog.py` | Contiene `SongpressPrintout` (`wx.Printout`), il mixin `PrintManager` e il dialogo di configurazione della stampa: numero di pagine per foglio, colonne per pagina, scala e opzioni di layout. Usato da `SongpressFrame` prima di avviare la stampa o l'anteprima di stampa. `SongpressPrintout` disegna anche la filigrana (se abilitata) **dietro** al contenuto di ogni pagina, coprendo così sia la stampa sia l'export PDF via CUPS. |

### Preferenze e impostazioni

| File | Descrizione |
| ---- | ----------- |
| `Preferences.py` | Logica delle preferenze dell'applicazione (font, colori, layout, ecc.). |
| `PreferencesDialog.py` | Finestra di dialogo principale delle preferenze (wxPython). |
| `MyPreferencesDialog.py` | Variante o estensione della finestra preferenze, con personalizzazioni specifiche di Songpress. |
| `Pref.py` | Modulo di utilità per la lettura/scrittura delle preferenze su disco (es. file INI o registro). |

### Dialoghi

| File | Descrizione |
| ---- | ----------- |
| `MyTransposeDialog.py` | Dialogo per la trasposizione degli accordi. Permette di scegliere il numero di semitoni e la direzione. |
| `TransposeDialog.py` | Versione base o alternativa del dialogo di trasposizione. |
| `MyNormalizeDialog.py` | Dialogo per la normalizzazione della notazione degli accordi (es. da inglese a italiano o viceversa). |
| `NormalizeDialog.py` | Versione base del dialogo di normalizzazione. |
| `MyNotationDialog.py` | Dialogo per la scelta della notazione musicale (italiana, inglese, ecc.). |
| `NotationDialog.py` | Versione base del dialogo di notazione. |
| `ListDialog.py` | Dialogo generico con lista di elementi selezionabili. |
| `MyListDialog.py` | Estensione/variante personalizzata di `ListDialog`. Fornisce la lista con comportamento adattato alle esigenze specifiche di Songpress++ (es. selezione notazione, selezione template). |
| `FontFaceDialog.py` | Dialogo per la scelta del font (faccia tipografica). |
| `FontComboBox.py` | Widget ComboBox per la selezione del font, usato nei dialoghi di formattazione. |
| `errdlg.py` | Dialogo per la visualizzazione degli errori dell'applicazione. |
| `MusicalSymbolDialog.py` | Dialogo modale per scegliere e inserire simboli musicali Unicode (U+1D100–U+1D1FF e altri) nell'editor. Organizza i simboli in schede tematiche (note, pause, alterazioni, dinamiche, ecc.) con griglia di selezione, anteprima del glifo e descrizione. Carica automaticamente font SMP dalla cartella `fonts/` (FreeSerif, Bravura, Noto Music) tramite `wx.Font.AddPrivateFont`; espone `get_smp_faces()` usata da `SongDecorator` per il rendering GDI+. |
| `VoicingDialog.py` | Mixin `VoicingDialogMixin` con il comando **Inserisci → Note e rivolto accordo {voicing:}…** (`OnInsertVoicing`). Agisce sulla riga di accordi vicina al cursore (anche multicursore) o su tutte quelle selezionate, escluse le griglie. Per ogni accordo propone nessuna scritta, posizione fondamentale, rivolti o note personalizzate scritte a mano (quelle non riconosciute sono evidenziate e ignorate), con anteprima della direttiva. Opzioni: **Applica a tutti**, note tra parentesi `[ ]`, colore e dimensione del testo (piccolo / medio / grande). **Applica all'intero brano…** inserisce la direttiva sopra ogni riga di accordi che non ne ha già una. Se una `{voicing:}` è già presente la finestra si apre con i suoi valori e la sostituisce, oppure la toglie se non resta nessuna nota. L'inserimento è un'unica azione annullabile; opzioni, dimensione e posizione della finestra vengono ricordate. Le funzioni sull'editor in cima al file non dipendono da `wx`. Usa `Voicing.py`; ereditato da `SongpressFrame` e richiamato anche da *Modifica direttiva* nel menu contestuale. |
| `SyntaxCheckerDialog.py` | Dialogo che mostra l'elenco degli errori rilevati da `SyntaxChecker`. Permette di navigare direttamente alla riga errata nell'editor con un doppio clic. |

### Controllo ortografico

| File | Descrizione |
| ---- | ----------- |
| `SpellChecker.py` | Modulo completo di **controllo ortografico** basato su **PyEnchant/Hunspell**, con import "morbido" di `enchant` (se manca, l'app non va in crash). Filtra accordi e direttive ChordPro dal testo da controllare (`iter_words(merge_chords=True)`) e gestisce un **dizionario personale cross-platform** (Debian + Windows) e i percorsi `ENCHANT_CONFIG_DIR`/dizionari utente scrivibili. Espone: `SpellSettings` (lingua, avvio con ondina live, colore, persistenza impostazioni); `SpellChecker` (motore: `check`, `suggest`, `add`, `ignore_session`, `errors_in`); `LiveHighlighter` (**ondina rossa live** su Scintilla/`StyledTextCtrl` con refresh differito); `SpellCheckDialog` (dialogo "Controllo ortografia" stile Word: ignora, ignora tutto, aggiungi, cambia, cambia tutto, cambio lingua); `SpellPrefsDialog` (opzioni: lingua, ondina all'avvio, colore, gestione dizionario personale); `DictInstallerDialog` (installazione/rimozione dizionari con download automatico dai dizionari LibreOffice, utile soprattutto su Windows); `SpellManager` (façade integrata in `SongpressFrame`: dialogo `spellCheck` con F6, toggle ondina live `spellLive`, preferenze e installer dizionari). |

### Trasposizione e normalizzazione

| File | Descrizione |
| ---- | ----------- |
| `Transpose.py` | Logica di trasposizione degli accordi. Calcola la trasposizione di ogni accordo in base ai semitoni indicati. |
| `EditDistance.py` | Calcola la distanza di modifica (Levenshtein) tra stringhe. Usato nella normalizzazione o nel riconoscimento degli accordi. |
| `chordpro_import.py` | Converte in ChordPro gli accordi **attaccati al testo** (`LAProtegga il nostro popoSOLlo` → `[LA]Protegga il nostro popo[SOL]lo`), nella notazione corrente; lascia intatti direttive, commenti e testo già tra parentesi quadre. Non dipende da `wx`. Comando **Converti accordi in linea in ChordPro** (voce XRC `chordProImport`). |

### Decoratori

| File | Descrizione |
| ---- | ----------- |
| `DecoSlider.py` | Slider personalizzato usato nei pannelli di decorazione/formattazione. |
| `MyDecoSlider.py` | Variante del `DecoSlider` con personalizzazioni specifiche. |

### Internazionalizzazione (i18n)

| File | Descrizione |
| ---- | ----------- |
| `i18n.py` | Gestione dell'internazionalizzazione. Carica i cataloghi di traduzione `.po`/`.mo` e fornisce la funzione `_()` per le stringhe localizzate. |

### Utilità e strumenti

| File | Descrizione |
| ---- | ----------- |
| `Globals.py` | Variabili e costanti globali condivise tra i moduli dell'applicazione. |
| `TemplateSeed.py` | Copia i template distribuiti con il programma nella cartella template dell'utente al primo avvio, senza mai sovrascrivere i file già presenti. Usato da `Globals.py` e `MyPreferencesDialog.py`. |
| `CopyAIBeatsPrompt.py` | Mixin `CopyAIBeatsPromptMixin` che aggiunge il comando **"Copy IA {beats_time} prompt"** (Ctrl+Shift+B): costruisce un prompt pronto all'uso da incollare in un terminale AI per l'aggiunta automatica di direttive `{beats_time:}` da uno spartito PDF, e lo copia negli appunti. Il nome del file `.crd` e quello del corrispondente `.pdf` vengono rilevati automaticamente dal documento aperto. Ereditato da `SongpressFrame`. |
| `ScreenRuler.py` | Mixin `ScreenRulerMixin` che aggiunge il comando **Strumenti › Righello a schermo** (F9, voce XRC `screenRuler`; se assente dall'XRC viene creata da codice): righello a schermo stile PowerToys per misurare larghezza e altezza di testo ed elementi visibili. Cattura lo schermo e lo mostra a tutto schermo con una barra di strumenti: modalità *Riquadro* (con "Adatta al contenuto"), *Spaziatura*, *Orizzontale*, *Verticale*; tolleranza colore, unità (px, pt, mm, cm, in), croce di misura attivabile, zoom della vista 1×–16× che non altera le misure, copia della misura negli appunti. Su Wayland la cattura usa grim/spectacle, xdg-desktop-portal (via PyGObject o `gdbus`) o gnome-screenshot. Icone: `img/screenRuler.png`, `img/close.png`. Ereditato da `SongpressFrame` ed attivato tramite `self._InstallScreenRuler()`. Eseguibile anche da solo per test: `python3 ScreenRuler.py`. |
| `UpdateChecker.py` | **Controllo aggiornamenti** (Windows e Linux), comando **? › Controlla aggiornamenti…** (voce XRC `checkUpdates`). Interroga GitHub (`releases/latest` del repository, con ripiego sui tag se non ci sono release) in un thread, quindi l'interfaccia non si blocca; usa solo la libreria standard (`urllib`). Il programma **non scarica né installa nulla da solo**. Se c'è una nuova versione apre una finestra con le versioni, il nome del file adatto al computer, le **modifiche** (note della release, ripulite dal Markdown da `clean_release_notes` e accorciate oltre 6000 caratteri) e i pulsanti **Scarica** (solo se c'è il file giusto), **Apri la pagina** e **Chiudi**: i primi due aprono nel browser il file o la pagina della release. Negli altri casi mostra un semplice messaggio: già aggiornato, versione installata più recente di quella pubblicata, versione non confrontabile (es. `dev`), errore di connessione. La versione installata è seguita dall'**architettura** del programma (`get_architecture`, `version_with_architecture`: `64 bit`, `x86 (32 bit)` oppure `<cpu> (<bit> bit)`, es. `aarch64 (64 bit)`), ricavata da Python in esecuzione e non dal sistema operativo. `pick_asset` sceglie il file: su Windows a 64 bit solo l'installer `.exe` a 64 bit (anche se è installata la vecchia versione x86), su Windows a 32 bit solo un installer x86, senza ripiegare su quello a 64 bit; su Linux il pacchetto `.deb`; altrove nessun file. Dalla **8.2** Songpress++ per Windows è solo a 64 bit: su un Windows a 32 bit (`is_windows_64bit`, `is_unsupported_system`) un messaggio avvisa che il computer non riceverà altri aggiornamenti. `fetch_latest_release` restituisce `(tag, url, assets, note)`; `fetch_latest_version`, senza note, resta per compatibilità. La logica non dipende da `wx` e si può provare da sola, tranne `build_message`, che usa `wx` per le traduzioni; la parte grafica è in `check_for_updates()` e `_show_update_dialog()`. La versione installata è `glb.VERSION` (letta da `pyproject.toml`). Chiamato da `SongpressFrame.OnCheckUpdates`. |
| `SyntaxChecker.py` | Controllo sintattico del formato ChordPro. Verifica parentesi quadre (accordi) e graffe (comandi): rileva parentesi non chiuse, accordi vuoti `[]`, comandi sconosciuti e comandi privi di valore obbligatorio. Valida anche le opzioni tastiera di `{taste:}` / `{fingering:}` (`start=`, `octave=`, `middlec=`, `hand=`). Restituisce una lista di `SyntaxError` con riga, colonna e messaggio. |
| `utils.py` | Utilità condivise tra i moduli. Fornisce `undo_action(stc)`: context manager che raggruppa le modifiche su una `StyledTextCtrl` in un'unica azione annullabile, con supporto al nesting (le chiamate innestate sono no-op). Fornisce `temp_dir(keep=False)`: context manager che crea una directory temporanea e la elimina all'uscita (se `keep=True` la mantiene e ne registra il percorso nel log). |
| `Enumerate.py` | Fornisce una classe o funzione di enumerazione (compatibilità con versioni Python precedenti). |
| `songimpress.py` | Importazione o integrazione con il formato SongImpress (LibreOffice Impress). |

### Documentazione utente

| File | Descrizione |
| ---- | ----------- |
| `guida.md` | Guida utente completa di Songpress++ in italiano. Documenta comandi ChordPro supportati, sintassi delle direttive, funzionalità dell'editor e dell'anteprima. |
| `guida_en.md` | Versione inglese della guida utente completa (`guida.md`). |
| `guida_comandi_songpress.md` | Riferimento rapido ai comandi e alle scorciatoie di Songpress++ in italiano (comprende `{voicing:}`). |
| `guida_comandi_songpress_en.md` | Versione inglese del riferimento rapido ai comandi (`guida_comandi_songpress.md`). |

### Sottocartelle di `src/`

| Cartella | Descrizione |
| -------- | ----------- |
| `songpressplusplus/` | Package principale dell'applicazione. |
| `xrc/` | File di risorse wxPython in formato XRC (XML Resource). Definiscono il layout delle finestre in modo dichiarativo. |
| `templates/` | Template di canzone predefiniti, usati per la creazione di nuovi file. |
| `img/` | Immagini e icone dell'interfaccia grafica. |
| `decorators/` | Moduli o risorse per le decorazioni visive delle sezioni (stili grafici dei blocchi). |
| `locale/` | Cataloghi di traduzione compilati (`.mo`) e sorgenti (`.po`), organizzati per lingua (es. `locale/it/LC_MESSAGES/`). |
| `__pycache__/` | Cache dei bytecode Python (`.pyc`). Generata automaticamente. |

---

## File di localizzazione (`.po` / `.mo`)

I file `.po` sono le **traduzioni** sorgente (uno per lingua, nella cartella `locale/`).
I file `.mo` sono le versioni **compilate** dei `.po`, lette a runtime da wxPython.

| File `.po` / `.mo` | Modulo di riferimento |
| ------------------- | --------------------- |
| `CompositePropertyPanel.po` / `.mo` | Catalogo residuo: il modulo `CompositePropertyPanel.py` non esiste più. |
| `CanzonatorDialog.po` / `.mo` | `CanzonatorDialog.py` |
| `CopyAIBeatsPrompt.po` / `.mo` | `CopyAIBeatsPrompt.py` — prompt AI per `{beats_time}`, messaggi di conferma ed errore. |
| `CreaIndice.po` / `.mo` | `CreaIndice.py` — finestra e testi dell'indice PDF/DOCX. |
| `chordpro_import.po` / `.mo` | Messaggi della conversione degli accordi in linea (`chordpro_import.py`, mostrati da `SongpressFrame.py`). |
| `ChordProDirectiveHelp.po` / `.mo` | `ChordProDirectiveHelp.py` — descrizioni dei tooltip delle direttive. |
| `Editor.po` / `.mo` | `Editor.py` |
| `errdlg.po` / `.mo` | `errdlg.py` |
| `FontFaceDialog.po` / `.mo` | `FontFaceDialog.py` |
| `main.po` / `.mo` | `main.py` — stringhe dell'entry point (es. messaggi di avvio o errori fatali). |
| `MusicalSymbolDialog.po` / `.mo` | `MusicalSymbolDialog.py` |
| `MyPreferencesDialog.po` / `.mo` | `MyPreferencesDialog.py` |
| `NormalizeDialog.po` / `.mo` | `NormalizeDialog.py` / `MyNormalizeDialog.py` |
| `PrintDialog.po` / `.mo` | `PrintDialog.py` — opzioni di stampa: pagine per foglio, colonne, scala. |
| `NotationDialog.po` / `.mo` | `NotationDialog.py` / `MyNotationDialog.py` |
| `PreferencesDialog.po` / `.mo` | `PreferencesDialog.py` |
| `PreviewCanvas.po` / `.mo` | `PreviewCanvas.py` |
| `Renderer.po` / `.mo` | `Renderer.py` — eventuali messaggi localizzati del motore di rendering. |
| `SDIMainFrame.po` / `.mo` | `SDIMainFrame.py` |
| `SimplePropertyPanel.po` / `.mo` | Catalogo residuo: il modulo `SimplePropertyPanel.py` non esiste più. |
| `SongbookExporter.po` / `.mo` | `SongbookExporter.py` |
| `ScreenRuler.po` / `.mo` | `ScreenRuler.py` — righello a schermo: voce di menu, modalità di misura, opzioni della barra (adatta al contenuto, croce, tolleranza, unità, zoom), tooltip e messaggio di errore di cattura. |
| `SongpressToolbars.po` / `.mo` | `SongpressToolbars.py` — etichette e tooltip delle toolbar (Standard, Format, Insert, View). |
| `SongpressFrame.po` / `.mo` | `SongpressFrame.py` e `MetaFields.py` (nomi e valori dei metadati). |
| `songimpress.po` / `.mo` | `songimpress.py` — importazione/integrazione con il formato SongImpress (LibreOffice Impress): messaggi ed etichette localizzati. |
| `spellcheck.po` / `.mo` | `SpellChecker.py` — controllo ortografico: dialogo stile Word, opzioni ortografia, installer dizionari e messaggi correlati (il nome del catalogo è `spellcheck`, diverso dal nome del modulo). |
| `SyntaxCheckerDialog.po` / `.mo` | `SyntaxCheckerDialog.py` e `SyntaxChecker.py` — messaggi del controllo sintassi, incluse le opzioni tastiera (`start=`, `octave=`, `middlec=`) e `{linespacing: N rel}`. |
| `Transpose.po` / `.mo` | `Transpose.py` |
| `TransposeDialog.po` / `.mo` | `TransposeDialog.py` / `MyTransposeDialog.py` |
| `UpdateChecker.po` / `.mo` | `UpdateChecker.py` — controllo aggiornamenti: titolo, messaggio di controllo in corso, messaggi di esito (compreso l'avviso per Windows a 32 bit), elenco delle modifiche e pulsanti Scarica / Apri la pagina / Chiudi. |
| `voicing.po` / `.mo` | `VoicingDialog.py` — finestra delle note e dei rivolti `{voicing:}` (il nome del catalogo è `voicing`, minuscolo e diverso dal nome del modulo). |
| `Watermark.po` / `.mo` | `Watermark.py` — dialogo filigrana: titolo, abilitazione, testo, opacità, angolo, dimensione, colore, mosaico e nota informativa. |

### File `.pot` (template POT)

I file `.pot` sono i **template gettext** generati automaticamente dall'estrazione delle stringhe con `pygettext` o `xgettext`. Servono come punto di partenza per creare nuove traduzioni e per aggiornare i `.po` esistenti tramite `msgmerge`. Non contengono traduzioni — solo i `msgid` originali.

I `.pot` presenti nel progetto corrispondono ai moduli già elencati nella tabella sopra:
`errdlg.pot`, `FontFaceDialog.pot`, `MyPreferences.pot`, `MyPreferencesDialog.pot`, `NormalizeDialog.pot`, `NotationDialog.pot`, `PreferencesDialog.pot`, `PreviewCanvas.pot`, `SimplePropertyPanel.pot`, `Transpose.pot`, `TransposeDialog.pot`.

---

## Codifica dei file

Tutti i file di testo del progetto (`.py`, `.md`, `.po`, `.vbs`, `.toml`, `.json`, `.txt`, `.xrc`, `.fbp`) devono essere salvati in codifica **UTF-8** (senza BOM).

Fa eccezione lo script dell'installer `songpress__x64.nsi`, che va salvato in **UTF-8 con BOM**.

I file `.mo` sono binari e non hanno una codifica di testo propria.



---
*Questo file è codificato UTF-8 senza BOM.*
