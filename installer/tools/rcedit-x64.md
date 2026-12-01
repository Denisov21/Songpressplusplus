# rcedit-x64.exe

[🇮🇹 Italiano](#-italiano) · [🇬🇧 English](#-english)

---

## 🇮🇹 Italiano

### Che cos'è
`rcedit-x64.exe` è la versione a 64 bit di **rcedit**, un programma da riga di comando che modifica le **risorse** dei file eseguibili di Windows: per esempio l'icona e le informazioni di versione. Il progetto originale è [electron/rcedit](https://github.com/electron/rcedit).

Non ha un'interfaccia grafica: si usa dal Prompt dei comandi o da uno script. Avviarlo con un doppio clic non basta, perché bisogna indicargli il file e l'operazione.

### Informazioni sul file
| Voce | Valore |
|---|---|
| Versione indicata nel file | 2.0.0 |
| Produttore indicato nel file | GitHub, Inc |
| Descrizione indicata nel file | Edit resources of exe |
| Tipo | Programma Windows a console, 64 bit (x86-64); richiede Windows a 64 bit |
| Versione minima di Windows nell'intestazione | 6.0 (Vista) |
| DLL importate | `KERNEL32.dll`, `USER32.dll`, `VERSION.dll` |
| SHA-256 | `3e7801db1a5edbec91b49a24a094aad776cb4515488ea5a4ca2289c400eade2a` |

Produttore e versione sono dati scritti nel file: da soli non ne provano l'origine. Per verificarla, confronta il file con quello scaricato dalla pagina ufficiale del progetto.

### A cosa serve con Songpress++
Serve a inserire l'icona di Songpress++ in `SongPressPlusPlus.exe`:

```bat
rcedit-x64.exe "SongPressPlusPlus.exe" --set-icon "songpressplusplus.ico"
```

Lo script `set_iconx64.bat` fa questa operazione in modo guidato: chiede l'exe e l'icona, lavora su una copia temporanea, ricopia il risultato sull'originale e aggiorna la cache delle icone, riavviando Explorer. Richiede i diritti di amministratore.

Lo script cerca `rcedit-x64.exe` nella propria cartella.

> ⚠️ Lo script non controlla l'ultima copia sull'originale: può scrivere che è andato tutto bene anche se la copia fallisce, per esempio con Songpress++ aperto. Chiudi il programma prima di avviarlo.

Anche l'installer `songpress__x64.nsi` usa questo file. Se in fase di compilazione lo trova in `installer\tools\` (oppure in `.\tools\`), lo include nell'installer e, durante l'installazione, lo usa per inserire l'icona in `SongPressPlusPlus.exe`. Se manca, la compilazione mostra un avviso e l'installer non include rcedit.

### Altre opzioni presenti nel programma
| Opzione | Funzione |
|---|---|
| `--help` | Mostra la guida |
| `--set-icon` | Imposta l'icona |
| `--set-file-version` | Imposta la versione del file |
| `--set-product-version` | Imposta la versione del prodotto |
| `--set-version-string` / `--get-version-string` | Scrive o legge un'informazione di versione |
| `--set-requested-execution-level` | Imposta il livello di privilegi richiesto |
| `--application-manifest` | Imposta il manifest dell'applicazione |
| `--set-resource-string` / `--get-resource-string` | Scrive o legge una stringa tra le risorse |
| `--set-rcdata` | Sostituisce dati binari tra le risorse |

> 💡 rcedit modifica direttamente il file indicato: conserva una copia dell'originale. La modifica di un exe firmato digitalmente rende la firma non più valida.

---

## 🇬🇧 English

### What it is
`rcedit-x64.exe` is the 64-bit version of **rcedit**, a command-line tool that edits the **resources** of Windows executable files, such as the icon and version information. The original project is [electron/rcedit](https://github.com/electron/rcedit).

It has no graphical interface: you run it from the Command Prompt or from a script. Double-clicking it is not enough, because you have to tell it which file to edit and what to do.

### File information
| Item | Value |
|---|---|
| Version stated in the file | 2.0.0 |
| Company stated in the file | GitHub, Inc |
| Description stated in the file | Edit resources of exe |
| Type | Windows console program, 64-bit (x86-64); requires 64-bit Windows |
| Minimum Windows version in the header | 6.0 (Vista) |
| Imported DLLs | `KERNEL32.dll`, `USER32.dll`, `VERSION.dll` |
| SHA-256 | `3e7801db1a5edbec91b49a24a094aad776cb4515488ea5a4ca2289c400eade2a` |

The company and version are data written inside the file: on their own they do not prove where it came from. To check this, compare the file with the one downloaded from the official project page.

### Its role with Songpress++
It embeds the Songpress++ icon into `SongPressPlusPlus.exe`:

```bat
rcedit-x64.exe "SongPressPlusPlus.exe" --set-icon "songpressplusplus.ico"
```

The `set_iconx64.bat` script guides you through this: it asks for the exe and the icon, works on a temporary copy, copies the result back over the original and refreshes the icon cache, restarting Explorer. It requires administrator rights.

The script looks for `rcedit-x64.exe` in its own folder.

> ⚠️ The script does not check the final copy back to the original: it can report success even if that copy fails, for example while Songpress++ is open. Close the program before running it.

The `songpress__x64.nsi` installer uses this file too. If it finds it at build time in `installer\tools\` (or `.\tools\`), it bundles it and, during installation, uses it to embed the icon into `SongPressPlusPlus.exe`. If the file is missing, the build shows a warning and the installer does not include rcedit.

### Other options found in the program
| Option | Purpose |
|---|---|
| `--help` | Shows the help text |
| `--set-icon` | Sets the icon |
| `--set-file-version` | Sets the file version |
| `--set-product-version` | Sets the product version |
| `--set-version-string` / `--get-version-string` | Writes or reads a version information field |
| `--set-requested-execution-level` | Sets the requested privilege level |
| `--application-manifest` | Sets the application manifest |
| `--set-resource-string` / `--get-resource-string` | Writes or reads a resource string |
| `--set-rcdata` | Replaces binary resource data |

> 💡 rcedit edits the target file directly, so keep a copy of the original. Editing a digitally signed exe invalidates its signature.
