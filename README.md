# Songpress++

Songpress++ is a free and easy-to-use program for typesetting songs on Windows (and Linux), generating high-quality songbooks.

Songpress++ is focused on song formatting. Once the song is ready, you can copy/paste it into your favorite application to give your songbook the look you want. Alternatively, you can print it or create a "Song Book".

## Installation on Windows

> **⚠️ From version 8.2, Songpress++ requires 64-bit Windows.** The 32-bit (x86)
> installer is no longer distributed. On 32-bit Windows, the 8.2 setup shows a
> message and closes without changing anything: any version already installed
> stays in place.

### End Users

1. Download and run `songpress++64bit-setup.exe`
2. The installer will guide you through the installation step by step
3. **No manual setup required**: the installer automatically downloads Python 3.14 (if not already present on the system) and all necessary packages directly from the internet
4. Available as either a portable or installable version

> **Note:** An internet connection is required during the first installation.

> **Note — `uv.exe` is not a virus:** The installer includes `uv.exe`, an open-source Python package manager ([astral-sh/uv](https://github.com/astral-sh/uv)). Some antivirus software may flag it as suspicious due to heuristic detection on next-generation executables. This is a **false positive**: `uv.exe` is a legitimate, safe, and widely adopted tool in the Python ecosystem. If your antivirus blocks it, add an exception for the Songpress++ installation folder.

All files are installed in a single folder within the current user's _User_ directory, allowing a clean uninstallation through its own uninstaller.

### Development

#### Prerequisites

- **Python >= 3.12** installed and added to PATH
- Install the required packages:

```
pip install -r requirements.txt
```

Then launch `src/Avvio SONGPRESS.vbs` or `src/Avvio SONGPRESS2.vbs`.

Alternatively, you can start the application directly with Python from the project root:

> **⚠️ Note:** the path below is just an **example** and **must be verified**. Replace it with the actual path where you cloned or extracted the project on your system.

```
cd E:\Users\Utente\Downloads\SongpressV33_OK\Songpressplusplus
python main.py
```

> **Note:** `main.py` must be run from the project root directory (`Songpressplusplus\`), where it is located, so that the `songpressPlusPlus` package is correctly found on the Python path.

There are two differences between the two launchers, both significant:

1. Python detection

`Avvio SONGPRESS2.vbs`: uses a static array of hardcoded versions (3.4 → 3.14) and tries them one by one with RegRead. Simple but fragile — if Python 3.15 is released, it won't be found.
`Avvio SONGPRESS.vbs`: uses reg query to dynamically query the registry, finding any installed 3.x version without a hardcoded list. More robust. Uses **"Add Python to PATH"** to detect the version in use.

1. Error messages

`Avvio SONGPRESS2.vbs`: short, technical messages (shows the raw path), with no title in the window.
`Avvio SONGPRESS.vbs`: more user-friendly messages, with the title "Songpress - Startup Error" and, if Python is missing, suggests where to download it (python.org) and what to do during installation.

In summary: `Avvio SONGPRESS2.vbs` is the development/debug version, `Avvio SONGPRESS.vbs` is the polished end-user version.

## Installation on Linux

> **🔑 Root privileges required.** Installing on Linux Debian requires root
> (administrator) privileges: the commands to install, remove and upgrade the
> package must be run with `sudo` (or as the `root` user). This is needed because
> the package writes to system directories
> (`/usr/lib/python3/dist-packages/`, `/usr/bin/`, `/usr/share/`) and, during
> `postinst`, installs the system-wide Python dependencies. **Building** the
> `.deb` with `build_deb.sh`, by contrast, does not require root.

> **ℹ️ No compilation, but Internet is required in both phases.** On Linux the
> only installation method is the `.deb` package, and wxPython is **never
> compiled**: it uses the **system** wxPython (`python3-wxgtk4.0`, resolved
> automatically by `apt`). An Internet connection is nonetheless required in
> **both phases**:
> - **Building the `.deb`** (`build_deb.sh`): `pip` downloads `hatchling` and the
>   build dependencies from PyPI to build Songpress++'s pure-Python wheel only
>   (not wxPython/wxWidgets).
> - **Installing the `.deb`**: `postinst` downloads from PyPI the three
>   dependencies it does not take from the Debian repositories (`python-pptx`,
>   `pyshortcuts`, `svglib`), and `apt` resolves the system ones (wxPython
>   included).
>
> Neither phase compiles wxPython/wxWidgets. Requirement: **Python ≥ 3.12**
> (declared in the `.deb`'s `Depends`, so `apt` verifies it automatically).

### Prerequisites

Make sure the following packages are installed on your system:

```bash
sudo apt install python3 python3-pip python3-venv fakeroot dpkg imagemagick
```

> **Wayland users:** to copy the song to the clipboard **as an image**, the
> `wl-clipboard` package (which provides `wl-copy`) is required. The `.deb`
> package lists it under `Recommends`, so `apt` installs it automatically. If
> you run from source on a Wayland session, install it manually:
> ```bash
> sudo apt install wl-clipboard
> ```
> On X11 sessions it is not needed. To find out which session you are on:
> ```bash
> # quick
> echo "$XDG_SESSION_TYPE"      # prints  wayland  or  x11
> # authoritative (systemd-logind, recommended on modern distros)
> loginctl show-session "$(loginctl --no-legend list-sessions | awk -v u="$USER" '$3==u {print $1; exit}')" -p Type --value
> ```

> **🔤 Fonts for PDF export.** The `.deb` depends on `fonts-liberation`
> (Liberation Sans, metric-compatible with Arial), so `apt` installs it
> automatically. It is needed because on Linux Arial is normally missing: with
> Liberation Sans available the song text is embedded in the PDF as true vector
> text; without it the export falls back to a bitmap, with squeezed letters. If
> you run from source, install it manually:
> ```bash
> sudo apt install fonts-liberation
> ```

---

### Building the .deb package

The `build_deb.sh` script is located in the project root, next to `pyproject.toml`.

> **🌐 An Internet connection is required.** Building the `.deb` downloads
> `hatchling` and the build dependencies from PyPI via `pip` to build
> Songpress++'s pure-Python wheel (wxPython is **not** touched here: it comes
> from `apt` at install time). The script warns you and asks for confirmation
> before starting; the prompt can be skipped with `-y`/`--yes` or
> `SPP_ASSUME_YES=1` (useful in CI).

#### 1. Enter the project folder

> **⚠️ Note:** the path below is just an **example** and **must be verified**. Replace it with the actual path where the project is located on your system.

```bash
cd /home/denis/Songpress_DEFINitiVO3/SongpressPlusPlus
```

#### 2. Make the script executable (first time only)

```bash
chmod +x build_deb.sh
```

#### 3. Run the script

```bash
./build_deb.sh
```

The script automatically performs the following steps:

- Reads the package name and version from `pyproject.toml`
- Builds the Python wheel using `pip` and `hatchling`
- Installs the wheel into the package tree
- Normalises the layout to comply with Debian Policy (files are moved from
  `usr/local/` to `usr/`, modules into `usr/lib/python3/dist-packages`)
- Creates a `GDK_BACKEND=x11` wrapper for Wayland compatibility
- Creates a lowercase symlink `songpressplusplus` → `SongpressPlusPlus`
- Generates the application menu entry (`.desktop` file), the `text/x-chordpro`
  MIME type and the `hicolor` icons
- Writes the `postinst`/`postrm` scripts (system cache updates and installation
  of the PyPI-only dependencies)
- Produces the final `.deb` file in the `build_deb/` folder

When done, you will see (the version number shown is only an **example** — it depends on the one in `pyproject.toml`):

```
✅  Package created: build_deb/songpressplusplus_8.2.0_all.deb
```

---

### Installing the .deb package

> **⚠️ Note:** the version number (`8.2.0`) is only an **example** and **must be verified**: use the one actually produced by the script, shown on screen at the end of the build.

```bash
sudo dpkg -i "build_deb/songpressplusplus_8.2.0_all.deb"
```

If any dependencies are missing:

```bash
sudo apt-get install -f
```

> **✅ Or, with a progress bar.** Installing with `apt` instead of `dpkg` shows
> a progress bar during installation and resolves dependencies automatically
> (so the separate `apt-get install -f` step is not needed):
>
> ```bash
> sudo apt install "build_deb/songpressplusplus_8.2.0_all.deb"
> ```

> **🌐 An Internet connection is required.** Three Python dependencies
> (`python-pptx`, `pyshortcuts` and `svglib`) are not taken from the Debian
> repositories: any that are missing are downloaded from PyPI during
> installation. The `postinst` warns you and asks for confirmation. `svglib`,
> used for the SVG icons in the PDFs created by CreaIndice, is optional: without
> it the program falls back to a rasterised PNG.
>
> **Installer language.** The installation messages follow the system locale:
> **Italian** on an Italian system, **English** on any other locale (English is
> the default, so any non-Italian system is covered). On a non-Italian system
> the prompt reads:
>
> ```
> 🌐  Continue and download the dependencies now? [Y/n]
> ```
>
> Answering `n` still installs the package, but you will have to finish the job
> manually:
>
> ```bash
> sudo pip3 install --break-system-packages 'python-pptx>=1.0.2,<2.0.0' 'pyshortcuts>=1.9.5,<2.0.0' 'svglib>=1.5.1,<2.0.0'
> ```
>
> Keep the quotes and the version limits: without them `pip` picks the latest
> releases, which may conflict with the application's requirements (for example
> `svglib` 2.x pulls in `reportlab` 5.x, while the app needs `reportlab<5`).
>
> The prompt only appears on a terminal: when installing from Discover or GDebi,
> or with `DEBIAN_FRONTEND=noninteractive`, the download starts unattended.

**Installation folder.** The package installs the program files into the system
`dist-packages` tree:

```
/usr/lib/python3/dist-packages/songpressplusplus/
```

and the executable into `/usr/bin/SongpressPlusPlus`.

> **⚠️ Note:** the path does **not** include the Python version (`python3`, not
> `python3.13`): this is the only system directory actually present in `sys.path`
> on Debian, so the package keeps working across Python upgrades. The folder is
> owned by `root` and is therefore read-only for the user: personal templates and
> themes are stored in the user data folder instead (see "Templates folder on
> Linux").

> **⚠️ Upgrading from an earlier version.** Up to 7.0.1 the package installed
> under `/usr/local/`, a path that Debian Policy reserves for the local
> administrator. Migration is **automatic**: the package `preinst` script
> removes the leftovers before unpacking and reports what it did.
>
> It only removes files from the old installation, and only after checking with
> `dpkg-query` that no package claims them; anything else under `/usr/local` is
> left alone.
>
> This matters because `/usr/local/bin` precedes `/usr/bin` in `PATH` and
> `/usr/local/lib/pythonX.Y/dist-packages` precedes `/usr/lib/python3/dist-packages`
> in `sys.path`: with the leftovers in place the app would keep loading the
> **old code** while appearing to be up to date. To check which copy is actually
> in use:
>
> ```bash
> python3 -c "import songpressplusplus, os; print(os.path.dirname(songpressplusplus.__file__))"
> ```

---

### Graphical installation (double-click)

Double-clicking a `.deb` file in a desktop environment (e.g. KDE Plasma) normally opens **Discover**. However, Discover's PackageKit backend handles **local** `.deb` files poorly when they have external dependencies and a `postinst` that downloads packages from PyPI/apt (like this one): it often fails to resolve the package's `Depends:`, so the installation stops halfway or does not start at all.

> **🌐 An Internet connection is required for the graphical install too.**
> Whatever tool you use (GDebi, Discover), installation runs the same
> `postinst`, which downloads the PyPI dependencies (`python-pptx`,
> `pyshortcuts`, `svglib`), while `apt` resolves the system ones (wxPython
> included). In a GUI the confirmation prompt **does not appear**
> (non-interactive frontend): the download starts automatically. Without a
> network the app may not start.

For a reliable graphical installation, use a **dedicated installer** that resolves dependencies. On Debian 13 (trixie) the package is **`gdebi`** (the GUI; `gdebi-core` is the command-line version only):

```bash
sudo apt install gdebi
```

> **Note:** older Debian versions also shipped `qapt-deb-installer` (QApt, the native Qt/KDE installer), but it has been **removed** from the repositories as of trixie; likewise `gdebi-kde` no longer has an installable package. Use `gdebi`.

Then, in Dolphin: right-click the `.deb` → _Open With…_ → choose "GDebi Package Installer", ticking the option to always use it for this file type. On the next double-click the `.deb` will be installed through a graphical dialog that resolves dependencies on its own.

> **Note:** GDebi's GUI is GTK-based, so on KDE it pulls in a few small GTK dependencies and looks slightly less native, but it works correctly. If it misbehaves, use the terminal `apt` method below, which is the most reliable.

> **✅ Alternatively (more robust): `apt` from the terminal.** Use `apt` instead of `dpkg`, so it resolves dependencies automatically from the repositories:
>
> ```bash
> sudo apt install ./songpressplusplus_8.2.0_all.deb
> ```
>
> The `./` prefix (or a full path) is **mandatory**: without at least one `/` in the name, `apt` treats the argument as the name of a package to look up in the repositories and returns "unable to locate package". If you are not in the `.deb`'s folder, pass the full path, e.g. `sudo apt install ~/…/build_deb/songpressplusplus_8.2.0_all.deb`.

> **ℹ️ "Unknown author" and "License: Unknown" in Discover.** Discover takes the "Author" and "License" fields from **AppStream** metadata (`metainfo.xml`), not from `DEBIAN/control` (which has no license field and only a `Maintainer`). Two consequences follow:
>
> - A `.deb` that is **not yet installed** is not in the AppStream pool (which indexes the `metainfo.xml` of *installed* packages, not the one bundled inside a `.deb` file), so until you install it Discover has nowhere to read these fields from. This is not a defect of the package: the data is present (`Maintainer` in `control`, license in `metainfo.xml` and `/usr/share/doc/<pkg>/copyright`) and becomes visible after installation, **provided** the two conditions below are met.
> - **For the app to appear at all in Discover's _Installed_ section** (with author and license) the `metainfo.xml` must satisfy two conditions, both handled by `build_deb.sh`:
>   1. **It must pass `appstreamcli validate` with no errors.** An error of this kind makes AppStream **silently discard** the whole component, so the app won't show up even after installation (some `validate` messages are only pedantic and do not block). Subtle example: `<icon type="local">` is invalid in a *metainfo* file — only `stock` and `remote` are allowed there (`local`/`cached` belong to distro-generated catalog metadata). The script uses `<icon type="stock">`.
>   2. **It must contain a `<pkgname>` matching the Debian `Package:` name.** A locally built `.deb` never passes through a distribution's AppStream catalog generator — the step that normally injects this tag — so Discover cannot link the installed package to the component, and the app stays invisible in _Installed_ even though the component is in the pool. The script adds `<pkgname>songpressplusplus</pkgname>`.
>
> The `postinst` runs `appstreamcli refresh-cache --force` automatically, so author and license appear right after `apt install`. To force a refresh manually (e.g. after editing the metadata by hand):
>
> ```bash
> sudo appstreamcli refresh-cache --force
> ```

> **AppStream ID (reverse-DNS).** The package uses the AppStream identifier
> `io.github.denisov21.songpressplusplus`, in reverse-DNS form as required by
> AppStream 1.0. The metadata file is installed accordingly at
> `/usr/share/metainfo/io.github.denisov21.songpressplusplus.metainfo.xml`.
> The `.desktop` file, the icon and the MIME type keep the short name
> `songpressplusplus` instead: the link between component and application is made
> through `<launchable type="desktop-id">`, so the file associations do not
> change. To check that the metadata is valid:
>
> ```bash
> appstreamcli validate /usr/share/metainfo/io.github.denisov21.songpressplusplus.metainfo.xml
> ```

---

### Upgrading to a new version

#### 1. Update the version in `pyproject.toml`

```toml
[project]
version = "8.2.0"   # ← change this number
```

#### 2. Remove the installed version, rebuild and reinstall

```bash
sudo dpkg -r songpressplusplus
./build_deb.sh
```

When the script finishes, `build_deb/` will contain the new `.deb` with the
updated version number. Install it using the command printed by the script, for example:

```bash
sudo dpkg -i "build_deb/songpressplusplus_8.2.0_all.deb"
```

> **Tip:** you don't need to remember the exact version number —
> you can use shell Tab completion after typing
> `sudo dpkg -i "build_deb/songpressplusplus_`, or simply copy the command
> that the script prints at the end of the build.

---

### Uninstalling

```bash
sudo dpkg -r songpressplusplus
```

---

### Launching the program

After installation, the program can be launched in three ways:

**From the terminal:**
```bash
SongpressPlusPlus
# or (lowercase)
songpressplusplus
```

**From the application menu** (KDE/GNOME): search for "Songpress" in the launcher.

> The installed wrapper automatically sets `GDK_BACKEND=x11` to ensure
> compatibility with wxPython on Wayland systems. No manual configuration is needed.
>
> The wrapper also filters seven kinds of known, harmless messages out of the
> console: six from GTK/wx and one debug message from the app itself (see "Linux
> technical notes"). The filter is targeted: errors, exceptions and Python
> tracebacks are **always** shown. To disable it and see
> the raw output:
>
> ```bash
> SONGPRESS_VERBOSE=1 SongpressPlusPlus
> ```

---

### Linux technical notes

- Tested on **Debian 13 / Ubuntu 24.04** with Python 3.13 and wxPython 4.2.3 GTK3
- GTK console messages (`gtk_image_menu_item_set_image`, `invalid cast from 'GtkMenuItem'`, `ScreenToClient cannot work...`) are harmless and do not indicate errors. The root cause is fixed by **Patch 11** (see `patch_debian.md`), which calls `SetBitmap()` before `Append()` as required by the wxWidgets documentation; the wrapper filters them anyway as a safety net for cases the patch does not reach. Apart from these, only the messages described in the following points are hidden
- The `gtk_combo_box_text_insert ... GTK_IS_COMBO_BOX_TEXT` critical appears **only on exit**: wxGTK repopulates/destroys a `ComboBox` while the underlying GTK widget is already being torn down, so it is no longer a valid combo. It is harmless (the app is quitting) and is filtered by the wrapper as well. With `SONGPRESS_VERBOSE=1` you can still see it, useful for debugging
- The `for_size smaller than min-size (29 < 30) ... owner GtkSpinButton` warning is a **layout-measurement** message: the `entry` node of the `GtkSpinButton` (the `wxSpinCtrl` widgets) has a `min-height` of 30px in the Breeze-GTK theme but is allocated 29px. The 1px discrepancy is purely cosmetic — the widget is drawn correctly — and depends on the theme/display scaling, not on the code. Filtered by the wrapper; visible again with `SONGPRESS_VERBOSE=1`
- The `Negative content width/height ... while allocating gadget` warnings (seen, for example, on `GtkScrollbar`, `GtkEntry`, `GtkRadioButton` and `GtkButton`) are **layout** messages too: during allocation, GTK finds that the space assigned to a widget is smaller than its borders and padding. They are normally harmless. The wrapper filters them on **any** widget; with `SONGPRESS_VERBOSE=1` they are visible again, useful if something in the interface is drawn incorrectly
- `BEATS mode='number' beats=2` lines (with any mode and number of beats) are **debug** messages from the app about chord duration beats and do not indicate a problem. The wrapper hides them; with `SONGPRESS_VERBOSE=1` they are visible again. When running from source, without the wrapper, they still appear
- The wrapper filters both standard error (GTK/wx warnings) and standard output (messages from the app). It also sets `PYTHONUNBUFFERED=1`, so messages that are not filtered show up in the terminal immediately
- GLib prints a blank line before each warning. The wrapper filter (the `spp_filtro` bash function) removes it together with the hidden message, so no gaps are left in the terminal
- On Wayland systems, the program automatically uses the X11 backend via XWayland
- On Wayland, **Copy as image** uses `wl-copy` (from the `wl-clipboard` package) to place the image on the clipboard, because wxGTK's own clipboard only advertises text formats on Wayland. The package is a `Recommends` of the `.deb`; if it is missing, the program shows a message explaining how to install it.

> **How to check whether you are on X11 or Wayland.** Quick way:
> ```bash
> echo "$XDG_SESSION_TYPE"      # prints  wayland  or  x11
> ```
> Authoritative way (systemd-logind, recommended on modern distros):
> ```bash
> loginctl show-session "$(loginctl --no-legend list-sessions | awk -v u="$USER" '$3==u {print $1; exit}')" -p Type --value
> ```

---

### File associations on Linux — important note

Songpress++ includes a **File Associations** tab in the Options dialog (`Tools → Options → File Associations`) with "Associate all" and "Disassociate all" buttons. On Linux, these buttons create local files under `~/.local/share/` that **conflict** with the system-wide associations already installed by the `.deb` package.

**Do not use "Associate all" on Linux** if you installed the `.deb` package: associations for `.crd`, `.cho`, `.chordpro`, `.chopro`, `.pro` and `.sng` are already correctly configured by the package and work without any manual intervention.

> **Note:** starting from the current version, the "Associate all", "Disassociate all" and "Apply now" buttons are **automatically disabled** on Linux when the program is launched from the `.deb` package. It is therefore not possible to accidentally create conflicting local associations.

If you accidentally clicked "Associate all" and want to restore the system associations, run the following commands in a terminal:

```bash
rm -f ~/.local/share/applications/songpress.desktop
rm -f ~/.local/share/mime/packages/songpress-mime.xml
rm -f ~/.local/share/mime/text/x-chordpro.xml
update-desktop-database ~/.local/share/applications
update-mime-database ~/.local/share/mime
kbuildsycoca6 --noincremental 2>/dev/null || true
```

After running these commands, double-clicking `.crd` files will use the `.deb` package associations again.

---

### File installation path

After installing the `.deb` package, the program files are copied to:

> **⚠️ Note:** the path no longer depends on the installed Python version (`python3`, not `python3.13`): it stays valid across system upgrades.

```
/usr/lib/python3/dist-packages/songpressplusplus/
```

### Templates folder on Linux

The **"Open templates folder"** button (`Tools → Options → General`) opens the templates folder with the desktop's default file manager (via `xdg-open`, provided by the `xdg-utils` package, which is a dependency of the `.deb`).

With the `.deb` installation, the package folder (`/usr/lib/python3/dist-packages/songpressplusplus/`) is owned by `root` and therefore **read-only** for the user: personal templates cannot be saved there. The final destination path is thus the **user data folder** (`glb.data_path`), which Songpress++ obtains from `wx.StandardPaths.GetUserDataDir()`:

```
~/.Songpress++/templates/
├── .seeded      ← marker: the templates have already been copied
├── fonts/       ← custom fonts used by preview and export
├── slides/      ← PowerPoint templates (.pptx) → presentation export
├── songs/       ← song templates (.crd) → "File → New from template" menu
└── themes/      ← editor colour themes (.ini)
```

All four subfolders are created automatically and match the ones found on Windows. Editor **themes** live here too: `_get_themes_dir()` derives from the same root, so themes and templates always stay together.

**Seeding on first run.** The package ships a fifth folder, `templates/local_dir/`, which is *not* a template folder: it is the **skeleton** of the user data folder (the same idea as `/etc/skel`). It is never re-created in the user's home — `TemplateSeed.seed_user_templates()` skips it and merges its sub-tree (`local_dir/templates/*`) straight into `~/.Songpress++/templates/`, together with the rest of the templates shipped with the package. The copy cannot be done from the `.deb` `postinst` (dpkg runs as `root` and does not know which home to write to), so it happens at the first launch **for each user**, with the correct owner and permissions. Existing user files are **never overwritten**, and the `.seeded` marker stops deleted files from silently reappearing at every launch. Deleting `.seeded` forces the copy again on the next start.

> **⚠️ Note:** on Linux wxWidgets uses the "classic" layout (`~/.<AppName>`), so the exact folder name depends on the `AppName` set by the application. To find out the actual path, just click **"Open templates folder"**: the file manager opens on exactly the folder in use.

**Resolution order.** Songpress++ picks the first **writable** `templates/` folder among these:

1. `glb.data_path/templates/` — user data folder (`~/.Songpress++/`)
2. `glb.path/templates/` — package folder: only usable for source installs, a *virtualenv* or **portable mode**; **skipped** with the system-wide `.deb`
3. `~/.Songpress++/templates/` — safety net, in case `glb.data_path` is not initialised yet

The check does not rely on `os.makedirs(exist_ok=True)` alone: on a system-wide install the folders **already exist** but are owned by `root`, so `makedirs()` would not fail. Each candidate is explicitly tested with `os.access(W_OK | X_OK)`, root and subfolders included.

**Portable mode.** If a `config.ini` file sits next to the package, `Globals.InitDataPath()` makes the data folder coincide with the package folder: options 1 and 2 then point to the same path and everything (configuration, themes and templates) stays inside the program folder. This obviously requires the program folder to be writable, so it is **not** usable with a system-wide `.deb` installation.

**Precedence.** The *"New from template"* menu reads from both roots (`glb.path` and `glb.data_path`): files in the user data folder **take precedence** over system-wide files of the same name installed by the package. To customise a pre-installed template, simply copy it into `~/.Songpress++/templates/songs/` and edit it.

## Installation on MAC

(Never tested)

## Languages Interface

- English
- Italian

## Main Features

### Editing
- Production of **high-quality guitar charts** (lyrics and chords)
- **Easy** to learn, fast to use
- **ChordPro autocomplete (IntelliSense)**: directives are suggested and completed automatically as you type, with smart bracket and colon insertion
- **Multi-Cursor Support**: create and edit with multiple simultaneous cursors
- **Find & Replace**: unified dialog with two tabs (Find / Replace), support for whole-word search, case sensitivity, and **regular expressions**, with configurable highlight colour and search history
### Tools
- **Syntax check**: validates ChordPro syntax and jumps directly to any error found in the document
- **Song Statistics** (`F8`): analyzes the open song and shows a summary dialog with difficulty rating (1–5 stars), structure breakdown (verses, choruses, bridges, pages), lyrics word count, chord complexity, and duration — either declared via `{duration:MM:SS}` or automatically estimated from `{tempo:}` and `{time:}`
- **New from template**: start a new song from a pre-built ChordPro template

### Chords
- **Chord transposition** with automatic key detection
- **Chord simplification** for beginner guitarists: identifies the easiest key to play and automatically transposes the song
- **Chord propagation**: copies chords from the first verse (or first chorus) to all subsequent verses (or choruses) with the same number of lines, with a single click
- **Chord integration**: merge chords from the clipboard into the current selection (*Paste chords*)
- **Move chord left / right**: shift individual chords along the lyric line for precise positioning
- **Remove chords**: strips all chords from the text, leaving lyrics only
- Support for various **chord notations**: American (C, D, E), Italian (Do, Re, Mi), French, German, and Portuguese; with notation conversion between systems
- Support for **ChordPro and Tab** chord formats (on two lines); automatic detection and conversion from Tab to ChordPro

> **Why prefer ChordPro format over Tab?**
>
> The **Tab** (or "two-line") format places chords above the lyrics on separate lines, aligned character by character. While straightforward to type, it has significant limitations: it is fragile when the font or text size changes, difficult to edit without breaking alignment, and not portable across different applications.
>
> **ChordPro** instead embeds chords directly inside the lyrics using square brackets (e.g. `Amaz[G]ing grace`), making them independent of visual formatting. The advantages are substantial:
> - **Robustness**: chords are bound to words, not columns — changing font or size never breaks the layout
> - **Editability**: adding or removing words does not require manually realigning all chords
> - **Reliable transposition**: automatic transposition works accurately because chords are structurally separate from the text
> - **Portability**: ChordPro is an open standard recognised by dozens of applications across all platforms
>
> For these reasons, Songpress++ supports **automatic conversion from Tab to ChordPro**, and it is recommended to convert songs to ChordPro format before working on them.

### Formatting & Layout
- **Chord positioning**: display chords above or below the lyrics
- **Show/hide chords**: slider control to show the full song, one chord pattern per verse only, or no chords at all
- **Verse and chorus labels**: toggle labels on or off, with customisable chorus label text
- **Custom verse labels**: insert verses with a custom label or without a label
- **Structured block insertion**: quickly insert verse, numbered verse, chorus, bridge, chord block, and grid blocks from the menu
- **Metadata fields**: insert title, subtitle, artist, composer, album, year, copyright, key, capo, tempo, time signature, and duration directly from the menu
- **Musical symbol insertion**: dedicated dialog for inserting special music symbols into the text
- **Chord diagram insertion** (*klavier*): insert fingering diagrams for chords, with configurable highlight colour and finger numbering
- **Line and page spacing**: insert custom line spacing, chord-top spacing, manual page breaks (`{new_page}`), and column breaks
- **Page break lines and column break lines**: visual guides shown in the preview panel
- **Duration beats display**: show rhythmic beat markers in the preview

### Preview & Print
- **Live preview panel**: the formatted song updates in real time as you edit; the panel is dockable and resizable
- **Tempo, time signature, and key display** in the preview header, with configurable icon size
- **Chord grid display**: configurable grid rendering mode (pipe style), default label, and sizing direction
- **Page size and margins**: configurable paper size and top/bottom/left/right margins, persisted across sessions
- **Multi-column layout**: print or preview the song in one or two columns per page
- **Two pages per sheet**: print two logical pages side by side on a single physical sheet
- **Fit to page / shrink to fit**: automatically scales the song to avoid content being clipped at the bottom
- **Print Preview**: full print preview before printing
- **Print**: print the song or export it to PDF, with support for explicit page breaks via `{new_page}` / `{np}` commands
- **Create Songbook**: generate a complete PDF collection from all songs in a selected folder

### Export & Clipboard
- Ability to **paste formatted songs** as a vector image into any Windows or Linux application (Affinity, Microsoft Word, LibreOffice, Microsoft Publisher, Inkscape, etc.)
- **Copy as image**: copies the formatted song (or selected verses) to the clipboard as a Windows Metafile (WMF) on Windows, or as SVG + PNG on Linux (on Wayland the PNG is placed on the clipboard via `wl-copy`)
- **Export to EMF** (Windows Metafile, Windows only) and to **SVG vector** format
- **Export to PNG** and **HTML** (complete web pages or fragments)
- **Copy plain text only**: copies the lyrics without chord markup to the clipboard

### Cleanup & Import
- **Cleanup of spurious blank lines**: automatically detects and removes extra blank lines (common in songs copied from web pages)
- **Normalize chord notation**: standardises inconsistent chord notation across the document
- **Normalize multiple spaces**: removes extra spaces from the text
- **Import from PDF**: extract song text from a PDF file and open it for editing

### Interface & Preferences
- **Bilingual interface**: English and Italian
- **Automatic system theme adaptation**: on **Linux** the user interface automatically reflects the system's light or dark theme and updates on the fly when the theme changes, with **no need to restart** the program. On **Windows** the interface reflects only the system's light theme.
- **Customisable editor**: configurable font face, size, background colour, selection colour, and per-element syntax colouring (normal text, chorus, chords, commands, attributes, comments, tab grid)
- **Integrated guide**: built-in help viewer with Markdown rendering, zoom control (50 %–200 %), light/dark theme, full-screen mode, and in-document search
- **Window position and size**: saves and restores the last window position and layout (AUI perspective)

## Screenshot program

### Windows operating system

![Songpress++ cambio nome e versione](src/songpressplusplus/img/GUIDE/Schermata_principale_en.png)

![Songpress++ menu contestuale](src/songpressplusplus/img/GUIDE/Menu_contestuale_en.png)

### Linux operating system (Debian)

![Songpress++ cambio nome e versione](src/songpressplusplus/img/GUIDE/Schermata_principale_linux_brezza_en.png)

![Songpress++ cambio nome e versione](src/songpressplusplus/img/GUIDE/Schermata_principale_linux_brezza_scuro_en.png)

![Songpress++ cambio nome e versione](src/songpressplusplus/img/GUIDE/Menu_contestuale_linux_brezza_en.png)

![Songpress++ cambio nome e versione](src/songpressplusplus/img/GUIDE/Menu_contestuale_linux_brezza_scuro_en.png)

## Adding a new ChordPro directive (developer guide)

Adding a new directive (e.g. `{mycommand: value}`) requires touching up to **six files**, depending on whether the directive is purely a metadata field, renders something visually, or has a dedicated UI action.

### 1. `Renderer.py` — parsing and execution *(always required)*

This is the core file. Inside the `Render()` method, locate the large `elif cmd == ...` chain and add a new branch:

```python
elif cmd == 'mycommand':
    a = self.GetAttribute()
    if a is not None and a.strip():
        # do something with a.strip()
```

**Metadata-only directives** (not displayed in the preview) go into the existing silent-consume tuple instead:

```python
elif cmd in ('sorttitle', 'keywords', ..., 'duration', 'mycommand'):
    self.GetAttribute()   # consume the value token without using it
```

### 2. `SyntaxChecker.py` — validation *(always required)*

Add `"mycommand"` to **two** sets inside `_validate_command()`:

- **`_KNOWN_COMMANDS`** — marks the directive as recognised (prevents "unknown command" errors).
- **`_REQUIRES_VALUE`** — if the directive must have a non-empty value; or **`_OPTIONAL_VALUE`** — if it can be used without a value to reset a default.

Optionally add a dedicated `_validate_mycommand()` function for format-level validation (see `_validate_beats_time()` as a reference), and call it at the bottom of `_validate_command()`.

### 3. `SongpressFrame.py` — IntelliSense and optional UI action *(always required)*

- Add `'mycommand'` to `_CHORDPRO_DIRECTIVES` — this makes it appear in the **Ctrl+Space** autocomplete popup.
- If the directive has no value (closes immediately with `}`), add it to `_DIRECTIVES_NO_VALUE`.
- If you want a **menu item** that inserts the directive, add an `OnInsertMycommand()` handler method and bind it with `Bind(self.OnInsertMycommand, 'insertMycommand')`.

### 4. `songpress.xrc` + `songpress_it.xrc` — menu items *(only if adding a menu entry)*

Add a `wxMenuItem` block in the appropriate `<object class="wxMenu">` section:

```xml
<object class="wxMenuItem" name="insertMycommand">
  <label>_My command {mycommand:}...</label>
  <accel></accel>
  <help>Insert ChordPro directive for ...</help>
</object>
```

Add the same block with the Italian label to `songpress_it.xrc`.

### 5. `gui.fbp` — wxFormBuilder source *(only if adding a menu entry)*

Add the corresponding `wxMenuItem` object in the wxFormBuilder project file, mirroring the XRC entry. This keeps the visual designer in sync with the XRC files.

### 6. `PreferencesDialog.po` + translation files *(only if adding UI strings)*

If the new directive introduces new translatable strings (labels, tooltips, error messages), add the corresponding `msgid` / `msgstr` pairs to the `.po` file.

---

### Quick reference — file checklist

| File | When to edit |
|---|---|
| `Renderer.py` | Always — add the `elif cmd == 'mycommand':` branch |
| `SyntaxChecker.py` | Always — add to `_KNOWN_COMMANDS` and `_REQUIRES_VALUE` / `_OPTIONAL_VALUE` |
| `SongpressFrame.py` | Always — add to `_CHORDPRO_DIRECTIVES`; optionally add menu handler |
| `songpress.xrc` | Only if adding a menu item (English UI) |
| `songpress_it.xrc` | Only if adding a menu item (Italian UI) |
| `gui.fbp` | Only if adding a menu item (wxFormBuilder source) |
| `PreferencesDialog.po` | Only if adding new translatable strings |

---

### Developer FAQ

**Can two `.po` files contain the same strings without conflicting?**

Yes, without any issue. `.po` files in gettext are **independent** of each other — each file is the catalog for a single module/domain, and wxPython loads each domain separately by name.

So if `SongbookExporter.po` and `SongpressFrame.po` both contain:

```po
msgid "Browse..."
msgstr "Sfoglia..."
```

there is no conflict, because at load time each module calls `wx.GetTranslation()` in the context of its own domain. The string is resolved against the correct catalog based on which `.mo` was loaded for that module.

The only case where a problem can arise is if a single shared domain is used for the entire project (as Django does with `django.po`): there, identical strings with different translations in two languages would overwrite each other. But with Songpress++'s structure — one `.po`/`.mo` per file — each catalog is isolated and duplicate strings are simply redundant, not conflicting.

**How does the built-in guide resolve image paths in `img/GUIDE/`?**

The guide Markdown files (e.g. `guida.md`) may contain image references in various forms depending on the editor used to write them:

```
![alt](../src/songpressPlusPlus/img/GUIDE/foto.png)   ← Typora / external editor
![alt](./img/GUIDE/foto.png)                           ← relative form
![alt](img/GUIDE/foto.png)                             ← minimal form
```

At runtime, `SongpressFrame.py` normalises all these variants with a single regex that captures any prefix before `img/GUIDE/`:

```python
# Before — only matched specific known prefixes (broke on capitalisation variants)
r'(!\[[^\]]*\]\()(?:\.\.\/src\/songpressPlusPlus\/|\.\/)?img\/GUIDE\/'

# After — matches any prefix before img/GUIDE/
r'(!\[[^\]]*\]\()(?:[^()]*?/)?img/GUIDE/'
```

The matched prefix is then replaced with an absolute `file:///` URL built from `os.path.dirname(__file__)`, so images load correctly both during development and when the package is installed via `uv tool install`.

### Linux: SVG export and display scaling

When the system display scale factor is not set to 1, the SVG output produced by the Copy as Image function may be incorrectly formatted. This is a known issue in the current version of wxPython. The underlying problem [has already been fixed upstream in wxWidgets](https://github.com/wxWidgets/wxWidgets/issues/25707) and will be automatically corrected as soon as the next version of wxPython is available.

## Credits

**Songpress++** is a fork of *Songpress by Luca Allulli - Skeed*, maintained and extended by Denisov21.

- Original project website: <http://www.skeed.it/songpress>
- Fork repository: <https://github.com/Denisov21/Songpressplusplus>

---

*File encoding: UTF-8*
