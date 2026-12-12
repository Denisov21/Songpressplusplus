# How to build the Windows installer

> **Starting with version 8.2** Songpress++ for Windows is distributed as **64-bit only**.
> The 32-bit installer is no longer built or published.

In order to build the Windows installer you need to download:

- Windows x64 binaries of `uv`, e.g. [Releases · astral-sh/uv](https://github.com/astral-sh/uv/releases/)
- The [NSIS compiler](https://nsis.sourceforge.io/Download) — download the **64-bit** build (`amd64` / `x64`).
  For CI/CD use: [Install NSIS compiler 64bit · GitHub Actions Marketplace](https://github.com/marketplace/actions/install-nsis-compiler)

Extract `uv.exe` from the zip into the `uv-x86_64\` subfolder (x86_64 / AMD64 architecture).
The `.nsi` script points directly to this subfolder: there is no need to copy `uv.exe` into the
root `installer\` folder.

> **Antivirus note — `uv.exe` is not a virus:** Some antivirus software may flag `uv.exe`
> as suspicious due to heuristic detection on next-generation executables. This is a
> **false positive**: `uv.exe` is a legitimate, safe, and widely adopted open-source tool
> in the Python ecosystem ([astral-sh/uv](https://github.com/astral-sh/uv)). If your
> antivirus blocks it, add an exception for the `installer/` folder.

Then launch the NSIS compiler and compile `songpress__x64.nsi`.

## Step-by-step compilation

1. Open the NSIS program
2. Click on **Compile NSI scripts**
3. Press **File → Load Script**
4. Select `songpress__x64.nsi`
5. Click **Compile**

## NSI file

NSI file encoding: **UTF-8 with BOM** (`EF BB BF`) or **UTF-16 LE with BOM** (`FF FE`).
The BOM is required by NSIS Unicode mode: without it the file is read as ANSI and
accents and symbols (e.g. `⚠`) appear garbled (`installerÃ`, `âš`).

The script contains:

```nsi
Unicode true
!include "MUI2.nsh"
```

No external DLLs or `!addplugindir` directives are needed: the installer uses the
**NScurl**, **ExecDos**, **nsExec** and **System** plugins, all bundled with NSIS.

The version number is read automatically from `pyproject.toml` via `!searchparse`,
so it does not need to be updated manually in the NSI script.

## Python version and dependencies

The script pins the Python version with `--python` in `uv tool install`. The value is **not
written in the `.nsi` file**: it is read at compile time from `pyproject.toml`, section
`[tool.songpress]`, key `installer-python` (if it is missing, compilation stops with an error).
Without it `uv` may pick a version so recent that some dependencies have no pre-built package
(wheel) yet: `uv` then tries to build them from source and the installation may fail. This
happened with Python 3.15: building Pillow 11.3.0 stopped with a `zlib` error.

Before changing `installer-python`, check on [PyPI](https://pypi.org) that every dependency with
compiled code (for example wxPython and Pillow) has a 64-bit wheel for that Python version and
that `pyproject.toml` allows those versions. Then recompile and test the installation.

## Internet connection check plugin

The installer uses **NScurl** (built-in NSIS) — no external DLL required.

```nsi
NScurl::http GET "http://1.1.1.1/" "$PLUGINSDIR\nettest.tmp" /TIMEOUT 10000 /END
Pop $0   ; "OK" or error string
Delete "$PLUGINSDIR\nettest.tmp"
```

URL: `http://1.1.1.1/` — Cloudflare's IP, always responds in milliseconds without SSL,
avoiding potential TLS hangs.

The check (if the option is ticked) runs **before** any previous version is removed: with no
connection the old version stays installed.

## Plugins used and Unicode folders

The script uses `Unicode true`, so NSIS loads plugins only from the `*-unicode` folders
of its `Plugins\` directory; for the 64-bit installer the folder is `amd64-unicode`.

The `*-ansi` folders are not used. Plugins used: `NScurl`, `ExecDos`, `nsExec`,
`nsDialogs`, `System`, `StartMenu`. All of them ship with the standard NSIS installation.

## Install screen: progress bar, spinner and uv log

`uv tool install` can take several minutes. To keep the installer from looking frozen
(stuck bar and motionless log) the script uses three functions:

| Function | What it does |
|----------|--------------|
| `BusyBarStart` / `BusyBarStop` | While `uv` runs, the progress bar switches to "marquee" mode (`PBS_MARQUEE`, `PBM_SETMARQUEE`) and scrolls continuously; it returns to normal afterwards. |
| `RunUvSpinner` | Starts `uv` asynchronously through `ExecDos` and, while it runs, shows a text spinner (`\|/-`) in the window subtitle, updated every 120 ms. When finished it restores the original subtitle. If `ExecDos` fails to start, it falls back to `nsExec` (no spinner). |
| `UvLogPump` | `uv` writes its output to a file (`cmd.exe /c ... > uv_install.log 2>&1`); on every loop the file is copied with `CopyFile` (because `uv` keeps it open for writing and `FileOpen` could not read it) and the new complete lines are shown in the log via `DetailPrint`. |

The spinner text is localized (`STR_WAIT_SPIN`, Italian/English). The temporary files
(`uv_install.log` and its copy `uv_install.log.rd`) live in `$PLUGINSDIR`, which NSIS
deletes when the installation ends.

`BusyBarStart` / `BusyBarStop` are also used while the previous version is being removed
(see [Uninstall and upgrade](#uninstall-and-upgrade)).

## Folder structure

```
installer/
├── songpress__x64.nsi
├── songpressplusplus.ico
├── uv-x86_64/               ← uv, 64-bit (x86_64 / AMD64)
│   └── uv.exe
└── tools/
    ├── rcedit-x64.exe
    └── set_iconx64.bat
```

`license.txt` and `pyproject.toml` live in the project root instead, one level above
`installer/`.

> The `plugins/` folder is not needed: the installer only uses plugins already
> bundled with NSIS (NScurl, ExecDos, nsExec, ...) and requires no external DLLs.

## tools/ folder

The `tools/` folder contains utilities used **during the build process only** — they are
not included in the installer or the final application.

| File | Purpose |
|------|---------|
| `rcedit-x64.exe` | Command-line tool to embed an icon into a Windows `.exe` file |
| `set_iconx64.bat` | Helper script that uses `rcedit-x64.exe` |

### How to use the bat script

Run `set_iconx64.bat` **after** building the application with cx_Freeze and **before**
compiling the NSIS installer, so that the final `.exe` already has the correct icon.

1. Double-click the bat (it will request administrator privileges automatically)
2. When prompted, drag and drop `SongPressPlusPlus.exe` onto the window (or paste its path)
3. When prompted, drag and drop `songpressplusplus.ico` onto the window (or paste its path)
4. The script will apply the icon, confirm success, and **automatically restart Explorer** to refresh the icon cache

> **Download rcedit**: https://github.com/electron/rcedit/releases — download
> `rcedit-x64.exe` and place it in the `tools/` folder.

> **Antivirus note**: Windows Defender may flag rcedit as `Exploit.PayloadProtect`.
> This is a **false positive** caused by the nature of the tool (it modifies exe binaries).
> To unblock it: Windows Security → Virus & threat protection → Protection history
> → select the detection → Actions → **Allow on device**.

The `installer\` folder can be placed anywhere inside the project tree.
The script uses `SRCDIR = "${__FILEDIR__}\.."`, so `pyproject.toml` is always
resolved relative to the `.nsi` file itself, regardless of the working directory
from which NSIS is launched.

## ⚠️ Do not install in Program Files

**Do not install Songpress++ into `C:\Program Files` or `C:\Program Files (x86)`.**

These folders are protected by UAC (User Account Control) and require administrator
privileges for any write operation. Songpress++ downloads and updates its packages at
runtime via `uv`: if installed in `Program Files`, these operations would fail silently
or produce access-denied errors.

Always use the default path suggested by the installer (`%LOCALAPPDATA%`), which
requires no elevated privileges.

## Install paths

| What | Path |
|------|------|
| Application | `%LOCALAPPDATA%\Songpress++\bin\SongPressPlusPlus.exe` |
| Song templates | `<install folder>\Songpress\templates\songs\` |
| Slides templates | `<install folder>\Songpress\templates\slides\` |
| Fonts | `<install folder>\Songpress\templates\fonts\` |
| Personal dictionary | `<install folder>\Songpress\user_dict.txt` |
| Startup log | `<install folder>\startup.log` |

`<install folder>` is the folder chosen in the installer (default:
`%LOCALAPPDATA%\Songpress++`). User data therefore lives **on the drive where Songpress++ is
installed**, not always on `C:`: if you install to `D:\Songpress++` the data is in
`D:\Songpress++\Songpress\`.

The entire `templates\` folder of the uv package is copied recursively into
`<install folder>\Songpress\templates\` at install time.

If an upgrade uses a folder different from the previous one, the installer **moves** the
`Songpress` folder to the new one (the user's files win; the original is deleted only if the
copy succeeds).

If the install folder is not writable, the program tries `X:\Songpress` on the same drive and
only as a last resort falls back to `%APPDATA%\Songpress++`.

The startup log `startup.log` (start-up and double-click diagnostics) is written to the
`<install folder>`, so it too lives **on the drive where Songpress++ is installed**. A single
place in the code writes it, `startup_log()` in `Globals.py`; if the installation is not
recognised (running from source) it falls back to the old `%LOCALAPPDATA%\Songpress++\startup.log`.

### Migration from earlier versions

On first launch, if `%APPDATA%\Songpress++` exists, the program **moves** its contents
(custom templates, configuration) into `<install folder>\Songpress\`: the user's files win
over those copied by the installer, and the old folder is removed only if it was emptied
completely. A marker file (`.migrated_from_appdata`) prevents the operation from being
repeated.

### Uninstall and upgrade

- **Normal uninstall**: the uninstaller **asks for confirmation** before removing
  `<install folder>\Songpress\` (default: **No**, i.e. keep it). A leftover in
  `%APPDATA%\Songpress++` (earlier versions) is asked about separately (default: No).
- **`startup.log`**: always removed by the uninstaller, without asking.
- **Upgrade**: the installer reads from the registry where the previous version is (even on
  another drive) and **suggests the same folder**. After the OK / Cancel warning, the removal is
  shown on the progress page (`-RemovePrevious` section, which must remain first). The old version
  is removed with `/S`, so user data is always kept. Uninstallers of earlier versions may still
  show the final removal message.
- **Previous version unreachable** (drive disconnected, letter changed): you can choose
  **Retry**, **Ignore** (install without removing it; automatic with `/S`) or **Abort**.
  When ignoring, data left on that drive is not moved.

## Fonts in the `templates\fonts\` folder — mandatory and optional

Songpress++ automatically loads every `.ttf` file in `templates\fonts\` as a
private font (`wx.Font.AddPrivateFont`) and uses its Unicode Musical Symbols
coverage (U+1D100–U+1D1FF) to draw and print musical symbols. It does not rely
on system-installed fonts: only the files in this folder matter.

| Font | Status | Notes |
|------|--------|-------|
| `FreeSerif.ttf` | **Mandatory** | The only indispensable font. It provides on-screen SMP coverage and is the file the print code rasterizes via FreeType (Pillow). Without it, musical symbols are not rendered. |
| `FreeSerifBold.ttf` | Optional | Registered but not needed: the symbol is always drawn upright at normal weight, so the bold variant is never requested. |
| `FreeSerifItalic.ttf` | Optional | Same as above — the italic variant is not used for symbols. |
| `FreeSerifBoldItalic.ttf` | Optional | Same as above — the bold-italic variant is not used. |
| Other `.ttf` (e.g. `Bravura.ttf`, `NotoMusic.ttf`, `NotoMusicRegular.ttf`) | Optional | Supported: if the user adds them they are loaded automatically to widen SMP coverage. Not shipped by default. |

In short: **keep `FreeSerif.ttf`**; the three FreeSerif Bold/Italic/BoldItalic
files can be removed with no effect on musical-symbol rendering (~1.8 MB saved).
On Windows 10/11 `Segoe UI Symbol` remains available as a system fallback, which
is not a file in this folder.

## Installer page options

Songpress++ suggests `%LOCALAPPDATA%\Songpress++` as the install folder (it can be
changed, except to «Program Files») and creates Start menu shortcuts. The options page lets you configure:

| Option | Default | Description |
|--------|---------|-------------|
| **Associate extensions** | ✔ | Associates `.crd .pro .chopro .chordpro .cho .tab .sng` with Songpress++ |
| **Check connection** | ✔ | Tests the Internet connection before downloading packages |
| **Desktop shortcut** | ✔ | Creates a `.lnk` shortcut on the Desktop |

The installer language (Italian/English) is selected at startup.

## File association and legacy ProgID cleanup

The installer registers file extensions under the ProgID `SongpressPlusPlus.ChordPro`
in the user registry (`HKCU\Software\Classes`).

Earlier versions of the installer used the incorrect ProgIDs `Songpress.crd` and
`Songpress.ChordPro`, which could prevent `.crd` files from opening with a double-click
even after reinstalling. The current `.nsi` script includes **automatic cleanup** of both
legacy ProgIDs:

- **During installation**: before registering the new associations, the script removes
  `HKCU\Software\Classes\Songpress.crd`, `HKCU\Software\Classes\Songpress.ChordPro` and
  their `OpenWithProgids` entries for each managed extension (`.crd`, `.pro`, `.chopro`,
  `.chordpro`, `.cho`, `.tab`, `.sng`).
- **During uninstallation**: both legacy ProgID keys and their `OpenWithProgids` entries
  are deleted; then the `APP_UNASSOCIATE` macro deletes, for each managed extension, the whole
  `HKCU\Software\Classes\.EXT` key, plus the
  `HKCU\Software\Classes\SongpressPlusPlus.ChordPro` key. Note: any associations of other
  programs registered for the user under the same `.EXT` keys are removed.

## Required disk space shown by the wizard

On the folder selection page the wizard shows the required space (for example
`Space required: 266.0 MB`). The value is **not calculated by NSIS**: it must be written **by hand**
in the `.nsi` file, on the `AddSize` line of `Section "Songpress++"`. When the real
installation size changes, update it by hand in `songpress__x64.nsi`.

Without `AddSize` the wizard would show only **100 KB**, because NSIS only counts the files
physically included in the package (in this case just the `.ico` icon). The bulk of the
installation — Python, uv packages, tools — is downloaded and installed at runtime by
`uv tool install`, and NSIS has no way to calculate it in advance: that is why the script
declares an estimate with `AddSize`:

```nsi
Section "Songpress++" SongpressSection
  SectionIn RO
  AddSize 272349   ; estimated size: ~266 MB (uv + Python + packages)
  SetOutPath "$INSTDIR"
```

The value `272349` is expressed in KB and equals about 266 MB (272349 ÷ 1024 ≈ 266 MB). If the real installation size changes
in the future, update this value by measuring the `$INSTDIR\bin`, `$INSTDIR\tools` and
`$INSTDIR\python` folders after a complete installation.

### How to measure the installation size

The `AddSize` value is measured by hand after a complete installation:

1. **Install on a clean machine**: remove any earlier version (choosing not to keep the
   `Songpress` folder), then install normally. At the end of the installation the installer
   already deletes `$INSTDIR\cache`, so the measurement does not include it.
2. **Measure the install folder** in PowerShell. Change the path if you installed elsewhere
   (for example on `E:`: `E:\Users\Utente\AppData\Local\Songpress++`):

   ```powershell
   $d = "$env:LOCALAPPDATA\Songpress++"
   $b = (Get-ChildItem $d -Recurse -File -Force | Measure-Object Length -Sum).Sum
   "{0:N0} KB  ({1:N1} MB)" -f ($b/1KB), ($b/1MB)
   ```

   The number in **KB** is the one to write in `AddSize` (for example `272349` ≈ 266 MB). To see
   which part weighs the most:

   ```powershell
   Get-ChildItem $d -Directory | ForEach-Object {
     $s = (Get-ChildItem $_.FullName -Recurse -File -Force | Measure-Object Length -Sum).Sum
     "{0,-12} {1,8:N1} MB" -f $_.Name, ($s/1MB)
   }
   ```

   Expected folders are `bin`, `tools` and `python`, plus `Songpress` (templates and fonts).
3. **Update `AddSize`** in `songpress__x64.nsi`. Rounding up by a few percent is advisable,
   so the wizard does not underestimate the space.

Use the **sum of bytes** as above: File Explorer's "Size on disk" is higher, because it counts
whole clusters for every file.

Alternatively, the graphical script `misura_installazione.py` (Python, standard library only) does
the same: it asks for the installation drive (for example `E:`), finds the Songpress++ folder,
shows the weight of each subfolder, the total and the suggested `AddSize` (+5 %), and can update
the `AddSize` line in the chosen `.nsi` files keeping the UTF-8 BOM and line endings. Run it with
`python misura_installazione.py`. Pick `songpress__x64.nsi`.

## Change program name and version

![Songpress++ change name and version](../src/songpressplusplus/img/GUIDE/Versione_en.png)

## Final result

If compilation succeeds, the following file will appear in the `installer/` folder:

```
songpress++64bit-setup.exe        ← 64-bit installer
```

### Recommended build order

1. Build the application with cx_Freeze
2. Run `tools\set_iconx64.bat` to embed the icon into `SongPressPlusPlus.exe`
3. Compile the NSIS script to generate the installer



## Missing icon on the exe and in the "Open with" menu — fixed in the .nsi file

![Songpress++ problema con Apri con](../src/songpressplusplus/img/GUIDE/Powershell_it.png)

**Symptom:** After installation, `SongPressPlusPlus.exe` shows no icon in File Explorer,
in the "Open with" context menu, and on the taskbar.

**Cause:** `uv tool install` generates the exe without an embedded icon.

**Fix applied in the `.nsi` script:** During installation, `rcedit` is extracted to
`$PLUGINSDIR` and automatically embeds the icon into the exe immediately after `uv`
creates it:

```nsi
; 6b. Embed icon into exe via rcedit
!if /FileExists "${SRCDIR}\installer\tools\rcedit-x64.exe"
  File "/oname=$PLUGINSDIR\rcedit.exe" "${SRCDIR}\installer\tools\rcedit-x64.exe"
!endif
${If} ${FileExists} "$PLUGINSDIR\rcedit.exe"
  nsExec::ExecToLog '"$PLUGINSDIR\rcedit.exe" "$SongpressExe" --set-icon "$INSTDIR\songpressplusplus.ico"'
  Pop $0
${EndIf}
```

`rcedit` is extracted to `$PLUGINSDIR` (NSIS temporary folder, deleted after installation)
and is not included in the final installation.

**Manual workaround (with older installers):** Use `tools\set_iconx64.bat`
— drag and drop the exe and ico when prompted. The bat automatically
refreshes the Windows icon cache and restarts Explorer.

> **Note:** If Songpress++ is reinstalled via `uv tool install` without recompiling the
> installer, the exe is overwritten and the icon is lost. Recompile the installer with
> the updated `.nsi` file to embed the icon automatically on every installation.

## Start menu shortcut missing — fixed in the .nsi file

**Symptom:** After a standard installation, Songpress++ does not appear in the Windows 11
Start menu app grid.

**Cause:** the shortcut may be missing if the main `Section` does not create it, or if Windows
does not refresh the Start menu cache right away.

**Fix applied in the `.nsi` script:** A fallback block in `Section -Post` recreates the shortcut
if missing and calls `SHChangeNotify` to notify Windows of the change. If the installation is
stopped by `Abort` (e.g. because `uv` fails), `-Post` is **not** run. The installer's finish page
also shows the message:

- 🇮🇹 *Per completare l'installazione e visualizzare Songpress++ nel menu Start, è consigliato riavviare il computer.*
- 🇬🇧 *To complete the installation and make Songpress++ appear in the Start menu, it is recommended to restart your computer.*

```nsi
; Section -Post — fallback shortcut + Windows notification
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

**Manual workaround (with older installers):** Create the shortcut manually:

1. Open `%APPDATA%\Microsoft\Windows\Start Menu\Programs\` in File Explorer
2. Create a new folder named `Songpress++`
3. Navigate to `%LOCALAPPDATA%\Songpress++\bin\`, right-click `SongPressPlusPlus.exe` → *Create shortcut*
4. Move the shortcut into the folder created in step 2

> **Note on the BOM:** NSIS requires `.nsi` files to have a BOM: UTF-8 (`EF BB BF`) or
> UTF-16 LE (`FF FE`). Without it accents and symbols appear garbled; a double BOM causes
> `Invalid command: "﻿;"` on line 1. Verify that the file starts with a single BOM
> followed by the first character `;`. When editing the file, save it as "UTF-8 with BOM".

## Notes

### SongpressOpen.pyw

After installation, the file `SongpressOpen.pyw` may appear in the `bin\` folder.
This is a leftover from the original Songpress by Luca Allulli and is not referenced
anywhere in the project (neither in `pyproject.toml` nor in the NSI scripts).
**It can be safely deleted.**

### Verify the uv Version (PowerShell)

Replace `<installer-path>` with the actual path to the `installer\` folder on your system.

**64-bit (`uv-x86_64`):**

```powershell
& "<installer-path>\uv-x86_64\uv.exe" --version
```

Example output:

```
uv 0.11.14 (3fdfdc7d4 2026-05-12 x86_64-pc-windows-msvc)
```

---
*This file is UTF-8 encoded without BOM.*
