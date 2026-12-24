#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 Denisov21
# SPDX-License-Identifier: GPL-2.0-only
#
# Questo programma è software libero: puoi ridistribuirlo e/o modificarlo
# secondo i termini della GNU General Public License, versione 2, pubblicata
# dalla Free Software Foundation.
# È distribuito nella speranza che sia utile, ma SENZA ALCUNA GARANZIA, nemmeno
# quella implicita di commerciabilità o idoneità a uno scopo particolare.
# Il testo completo della licenza è nel file LICENSE.
"""
Dipendenze Python - elenca le dipendenze da installare per un file .py
Funziona su Windows e Linux. Richiede Python 3.10 o successivo.

Il file analizzato NON viene mai eseguito: viene solo letto (modulo ast).

Programma con sola interfaccia grafica (tkinter).
"""

import ast
import importlib.util
import os
import shlex
import sys
import threading
import time
import tokenize
from importlib import metadata
from pathlib import Path

if sys.version_info < (3, 10):
    sys.exit("Serve Python 3.10 o successivo.")

# nome usato in "import" -> nome del pacchetto su pip
PIP = {
    "cv2": "opencv-python", "PIL": "Pillow", "wx": "wxPython",
    "yaml": "PyYAML", "bs4": "beautifulsoup4", "sklearn": "scikit-learn",
    "skimage": "scikit-image", "serial": "pyserial", "usb": "pyusb",
    "Crypto": "pycryptodome", "Cryptodome": "pycryptodomex",
    "OpenSSL": "pyOpenSSL", "fitz": "PyMuPDF", "pymupdf": "PyMuPDF",
    "docx": "python-docx", "pptx": "python-pptx",
    "dateutil": "python-dateutil", "dotenv": "python-dotenv",
    "magic": "python-magic", "jwt": "PyJWT", "gi": "PyGObject",
    "cairo": "pycairo", "win32api": "pywin32", "win32con": "pywin32",
    "win32gui": "pywin32", "win32com": "pywin32", "win32print": "pywin32",
    "win32file": "pywin32", "win32event": "pywin32",
    "win32process": "pywin32", "win32clipboard": "pywin32",
    "win32service": "pywin32", "win32serviceutil": "pywin32",
    "pythoncom": "pywin32", "pywintypes": "pywin32",
    "attr": "attrs", "git": "GitPython", "Levenshtein": "python-Levenshtein",
    "MySQLdb": "mysqlclient", "psycopg2": "psycopg2-binary",
    "RPi": "RPi.GPIO", "smbus": "smbus", "speech_recognition": "SpeechRecognition",
    "telegram": "python-telegram-bot", "fpdf": "fpdf2", "zmq": "pyzmq",
    "OpenGL": "PyOpenGL", "pkg_resources": "setuptools",
    "markdown": "Markdown", "sqlcipher3": "sqlcipher3",
}

# nome usato in "import" -> pacchetto apt (Debian, Ubuntu, Raspberry Pi OS)
APT = {
    "cv2": "python3-opencv", "PIL": "python3-pil", "wx": "python3-wxgtk4.0",
    "yaml": "python3-yaml", "bs4": "python3-bs4", "sklearn": "python3-sklearn",
    "skimage": "python3-skimage", "serial": "python3-serial",
    "usb": "python3-usb", "Cryptodome": "python3-pycryptodome",
    "OpenSSL": "python3-openssl", "docx": "python3-docx",
    "dateutil": "python3-dateutil", "dotenv": "python3-dotenv",
    "magic": "python3-magic", "jwt": "python3-jwt", "gi": "python3-gi",
    "cairo": "python3-cairo", "numpy": "python3-numpy",
    "scipy": "python3-scipy", "pandas": "python3-pandas",
    "matplotlib": "python3-matplotlib", "requests": "python3-requests",
    "lxml": "python3-lxml", "openpyxl": "python3-openpyxl",
    "xlsxwriter": "python3-xlsxwriter", "reportlab": "python3-reportlab",
    "psutil": "python3-psutil", "flask": "python3-flask",
    "pytest": "python3-pytest", "setuptools": "python3-setuptools",
    "pkg_resources": "python3-setuptools", "RPi": "python3-rpi.gpio",
    "gpiozero": "python3-gpiozero", "smbus": "python3-smbus",
    "PyQt5": "python3-pyqt5", "PyQt6": "python3-pyqt6",
    "markdown": "python3-markdown", "chardet": "python3-chardet",
    "cryptography": "python3-cryptography", "pyqtgraph": "python3-pyqtgraph",
    "tqdm": "python3-tqdm", "pygame": "python3-pygame",
}

# moduli standard che su Linux possono richiedere un pacchetto a parte
STDLIB_APT = {"tkinter": "python3-tk", "turtle": "python3-tk"}

SOLO_WINDOWS = {"pywin32"}
SOLO_LINUX = {"RPi.GPIO", "smbus"}

ERRORI_IMPORT = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}


class Visitatore(ast.NodeVisitor):
    """Raccoglie gli import: (modulo, livello, nomi, nota, riga)."""

    def __init__(self):
        self.trovati = []
        self.note = []

    def _aggiungi(self, modulo, riga, livello=0, nomi=()):
        nota = self.note[-1] if self.note else ""
        self.trovati.append((modulo, livello, tuple(nomi), nota, riga))

    def _blocco(self, nodi, nota=""):
        if nota:
            self.note.append(nota)
        for n in nodi:
            self.visit(n)
        if nota:
            self.note.pop()

    def visit_Import(self, node):
        for a in node.names:
            self._aggiungi(a.name, node.lineno)

    def visit_ImportFrom(self, node):
        self._aggiungi(node.module or "", node.lineno, node.level,
                       [a.name for a in node.names])

    def visit_Call(self, node):
        f = node.func
        nome = getattr(f, "id", getattr(f, "attr", ""))
        if (nome in ("import_module", "__import__") and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and not node.args[0].value.startswith(".")):
            self._aggiungi(node.args[0].value, node.lineno)
        self.generic_visit(node)

    def visit_Try(self, node):
        protetto = False
        for h in node.handlers:
            if h.type is None:
                protetto = True
                continue
            tipi = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
            if any(getattr(t, "id", "") in ERRORI_IMPORT for t in tipi):
                protetto = True
        nota = "opzionale (dentro try)" if protetto else ""
        self._blocco(node.body, nota)
        for h in node.handlers:
            self._blocco(h.body, "alternativa (dentro except)" if protetto else "")
        self._blocco(node.orelse)
        self._blocco(node.finalbody)

    visit_TryStar = visit_Try

    def visit_If(self, node):
        test = ast.dump(node.test)
        nota = ""
        if "TYPE_CHECKING" in test:
            nota = "solo controllo dei tipi"
        elif any(s in test for s in ("'platform'", "id='platform'", "attr='name'), ")) \
                or ("id='os'" in test and "attr='name'" in test):
            nota = "dipende dal sistema operativo"
        self._blocco(node.body, nota)
        self._blocco(node.orelse, nota)


def leggi_import(percorso):
    # tokenize.open rispetta la codifica dichiarata nel file
    with tokenize.open(percorso) as f:
        sorgente = f.read()
    v = Visitatore()
    v.visit(ast.parse(sorgente, filename=str(percorso)))
    return v.trovati


def file_modulo(base, parti):
    """File locali coinvolti nell'import di base/parti[0]/parti[1]..."""
    file, cartella = [], base
    for p in parti:
        sotto = cartella / p
        if (cartella / f"{p}.py").is_file():
            file.append(cartella / f"{p}.py")
            break
        if not sotto.is_dir():
            break
        if (sotto / "__init__.py").is_file():
            file.append(sotto / "__init__.py")
        cartella = sotto
    return file


def e_locale(base, nome):
    if (base / f"{nome}.py").is_file() or (base / f"{nome}.pyw").is_file():
        return True
    cartella = base / nome
    return cartella.is_dir() and any(cartella.glob("*.py"))


def installato(nome):
    try:
        return importlib.util.find_spec(nome) is not None
    except (ImportError, ValueError):
        return False


def analizza(percorso):
    """Restituisce (dipendenze, moduli_standard, moduli_locali, avvisi)."""
    principale = Path(percorso).resolve()
    radice = principale.parent
    da_leggere, letti = [principale], set()
    esterni, standard, locali, avvisi = {}, set(), set(), []

    try:
        distribuzioni = metadata.packages_distributions()
    except Exception:
        distribuzioni = {}

    while da_leggere:
        attuale = da_leggere.pop(0)
        if attuale in letti:
            continue
        letti.add(attuale)
        try:
            imports = leggi_import(attuale)
        except (SyntaxError, UnicodeError, OSError, ValueError) as e:
            if attuale == principale:
                raise
            avvisi.append(f"Non riesco a leggere {attuale.name}: {e}")
            continue

        for modulo, livello, nomi, nota, riga in imports:
            if livello:  # import relativo: sempre locale
                base = attuale.parent
                for _ in range(livello - 1):
                    base = base.parent
                parti = modulo.split(".") if modulo else []
                for nome in nomi:
                    da_leggere += file_modulo(base, parti + [nome])
                da_leggere += file_modulo(base, parti)
                continue

            parti = modulo.split(".")
            top = parti[0]
            if top == "__future__":
                continue
            if top in sys.stdlib_module_names or top in sys.builtin_module_names:
                standard.add(top)
                if top not in STDLIB_APT:
                    continue
            else:
                base = next((b for b in (attuale.parent, radice) if e_locale(b, top)), None)
                if base is not None:
                    locali.add(top)
                    da_leggere += file_modulo(base, parti)
                    for nome in nomi:
                        da_leggere += file_modulo(base, parti + [nome])
                    continue

            voce = esterni.setdefault(top, {"note": [], "dove": []})
            voce["note"].append(nota)
            voce["dove"].append(f"{os.path.relpath(attuale, radice)}:{riga}")

    dipendenze = []
    for modulo, voce in sorted(esterni.items(), key=lambda x: x[0].lower()):
        presente = installato(modulo)
        if modulo in STDLIB_APT:
            pip, apt, incerto = "", STDLIB_APT[modulo], False
        else:
            pip, apt = PIP.get(modulo), APT.get(modulo, "")
            incerto = False
            if not pip:
                # se è installato, il nome vero del pacchetto è noto
                nomi_dist = sorted(set(distribuzioni.get(modulo, [])))
                if len(nomi_dist) == 1:
                    pip = nomi_dist[0]
                else:
                    pip = modulo
                    incerto = modulo not in APT
        # obbligatorio se almeno un import non ha condizioni
        obbligatorio = "" in voce["note"]
        note = [] if obbligatorio else sorted(set(voce["note"]))
        if modulo in STDLIB_APT:
            note.append("libreria standard: non si installa con pip")
        if pip in SOLO_WINDOWS:
            note.append("solo Windows")
        if pip in SOLO_LINUX:
            note.append("solo Linux / Raspberry Pi")
        if incerto:
            note.append("nome pip da verificare")
        dipendenze.append({
            "modulo": modulo, "pip": pip, "apt": apt, "installato": presente,
            "obbligatorio": obbligatorio, "note": ", ".join(note),
            "dove": voce["dove"], "incerto": incerto,
        })
    return dipendenze, sorted(standard), sorted(locali), avvisi


def seleziona(dip, solo_mancanti, opzionali):
    return [d for d in dip
            if (opzionali or d["obbligatorio"])
            and not (solo_mancanti and d["installato"])]


def adatto(d, windows):
    return d["pip"] not in (SOLO_LINUX if windows else SOLO_WINDOWS)


def virgolette(testo, windows):
    if windows:
        return f'"{testo}"' if " " in testo else testo
    return shlex.quote(testo)


def comandi(dip, windows=None):
    """Comandi di installazione per il sistema indicato."""
    if windows is None:
        windows = os.name == "nt"
    dip = [d for d in dip if adatto(d, windows)]
    pip = sorted({d["pip"] for d in dip if d["pip"]}, key=str.lower)
    righe = []
    if windows:
        if pip:
            righe.append("py -m pip install " + " ".join(virgolette(p, True) for p in pip))
        if any(d["modulo"] in STDLIB_APT for d in dip):
            righe.append("REM tkinter: reinstallare Python selezionando 'tcl/tk and IDLE'")
    else:
        apt = sorted({d["apt"] for d in dip if d["apt"]})
        resto = sorted({d["pip"] for d in dip if d["pip"] and not d["apt"]}, key=str.lower)
        if apt:
            righe.append("sudo apt install " + " ".join(apt))
        if resto:
            righe += [
                "# pacchetti senza nome apt in elenco: ambiente virtuale",
                "python3 -m venv --system-site-packages .venv",
                ".venv/bin/python -m pip install " + " ".join(virgolette(p, False) for p in resto),
            ]
    return "\n".join(righe) or "Niente da installare."


def requirements(dip):
    righe = []
    for d in dip:
        if not d["pip"]:
            continue
        riga = d["pip"]
        if d["pip"] in SOLO_WINDOWS:
            riga += '; sys_platform == "win32"'
        elif d["pip"] in SOLO_LINUX:
            riga += '; sys_platform == "linux"'
        if riga not in righe:
            righe.append(riga)
    return "".join(r + "\n" for r in sorted(righe, key=str.lower))


VERSIONE = "1.0"
AUTORE = "Denis Renzi"

RITARDO_ROTELLA = 0.4  # secondi prima di mostrare la rotella

# colori dell'interfaccia
C = {
    "sfondo": "#f1f4f9", "carta": "#ffffff", "bordo": "#dde3ec",
    "testata": "#172033", "testata2": "#a9b6cc", "testo": "#1c2536",
    "tenue": "#66728a", "blu": "#2f6fed", "blu2": "#2459c4",
    "rosso": "#c62839", "verde": "#18794e", "ambra": "#a15c00",
    "riga": "#f8fafc", "scelta": "#dbe7ff", "codice": "#111827",
    "codice2": "#e5e9f0",
}


def interfaccia(file_iniziale=None):
    import tkinter as tk
    from tkinter import filedialog, font as tkfont, messagebox, ttk

    if os.name == "nt":  # testo nitido sugli schermi ad alta risoluzione
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass

    root = tk.Tk()
    root.title("Dipendenze Python")
    scala = max(1.0, root.winfo_fpixels("1i") / 96)

    def px(n):
        return int(n * scala)

    larghezza = min(px(1100), root.winfo_screenwidth() - 40)
    altezza = min(px(760), root.winfo_screenheight() - 80)
    root.geometry(f"{larghezza}x{altezza}")
    root.minsize(min(px(880), larghezza), min(px(620), altezza))
    root.configure(bg=C["sfondo"])

    famiglie = set(tkfont.families())
    base = next((f for f in ("Segoe UI", "Inter", "Cantarell", "Noto Sans", "DejaVu Sans")
                 if f in famiglie), tkfont.nametofont("TkDefaultFont").actual("family"))
    mono = next((f for f in ("Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Liberation Mono")
                 if f in famiglie), tkfont.nametofont("TkFixedFont").actual("family"))

    stile = ttk.Style(root)
    stile.theme_use("clam")
    stile.configure(".", font=(base, 10), background=C["sfondo"], foreground=C["testo"])

    def stile_bottone(nome, sfondo, sopra, testo, bordo):
        stile.configure(nome, background=sfondo, foreground=testo, bordercolor=bordo,
                        lightcolor=sfondo, darkcolor=sfondo, focuscolor=testo,
                        padding=(px(14), px(6)), relief="flat")
        stile.map(nome, background=[("disabled", C["bordo"]), ("active", sopra)],
                  lightcolor=[("disabled", C["bordo"]), ("active", sopra)],
                  darkcolor=[("disabled", C["bordo"]), ("active", sopra)],
                  foreground=[("disabled", C["tenue"])])

    stile_bottone("Primario.TButton", C["blu"], C["blu2"], "#ffffff", C["blu"])
    stile_bottone("Secondario.TButton", C["carta"], C["sfondo"], C["testo"], C["bordo"])

    stile.configure("Scheda.TCheckbutton", background=C["sfondo"], focuscolor=C["blu"],
                    indicatorbackground=C["carta"], indicatorforeground="#ffffff",
                    indicatorsize=px(14), indicatormargin=(0, 0, px(6), 0))
    stile.map("Scheda.TCheckbutton", background=[("active", C["sfondo"])],
              indicatorbackground=[("selected", C["blu"])])

    # interruttore Windows / Linux: due pulsanti affiancati
    stile.layout("Segmento.TRadiobutton", [("Button.border", {"sticky": "nswe", "children": [
        ("Button.padding", {"sticky": "nswe", "children": [
            ("Button.label", {"sticky": "nswe"})]})]})])
    stile.configure("Segmento.TRadiobutton", background=C["carta"], bordercolor=C["bordo"],
                    lightcolor=C["carta"], darkcolor=C["carta"],
                    padding=(px(14), px(4)), anchor="center")
    stato_scelto = [("selected", C["testata"]), ("active", C["scelta"])]
    stile.map("Segmento.TRadiobutton", background=stato_scelto,
              lightcolor=stato_scelto, darkcolor=stato_scelto,
              foreground=[("selected", "#ffffff")])

    stile.configure("Treeview", background=C["carta"], fieldbackground=C["carta"],
                    rowheight=px(32), borderwidth=0, font=(base, 10))
    stile.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    stile.map("Treeview", background=[("selected", C["scelta"])],
              foreground=[("selected", C["testo"])])
    stile.configure("Treeview.Heading", background=C["carta"], foreground=C["tenue"],
                    font=(base, 9, "bold"), relief="flat", padding=(px(6), px(8)),
                    bordercolor=C["bordo"], lightcolor=C["carta"], darkcolor=C["carta"])
    stile.map("Treeview.Heading", background=[("active", C["carta"])])
    for barra_stile in ("Vertical.TScrollbar",):
        stile.configure(barra_stile, background=C["bordo"], troughcolor=C["carta"],
                        bordercolor=C["carta"], lightcolor=C["bordo"],
                        darkcolor=C["bordo"], arrowcolor=C["tenue"])

    percorso = tk.StringVar()
    nome_file = tk.StringVar(value="Nessun file selezionato")
    solo_mancanti = tk.BooleanVar(value=True)
    opzionali = tk.BooleanVar(value=False)
    sistema = tk.StringVar(value="Windows" if os.name == "nt" else "Linux")
    dettaglio = tk.StringVar()
    info = tk.StringVar()
    risultato = {"dip": []}
    lavoro = {"attivo": False, "angolo": 90, "comparsa": None}

    def cornice(genitore, **kw):
        return tk.Frame(genitore, bg=C["carta"], highlightthickness=1,
                        highlightbackground=C["bordo"], highlightcolor=C["bordo"], **kw)

    def etichetta(genitore, sfondo, colore, dim=10, peso="normal", **kw):
        return tk.Label(genitore, bg=sfondo, fg=colore, font=(base, dim, peso),
                        anchor="w", justify="left", **kw)

    def adatta_testo(widget):
        widget.bind("<Configure>", lambda e: widget.configure(wraplength=e.width - px(4)))

    def a_scomparsa(barra):
        """Mostra la barra di scorrimento solo quando serve."""
        def imposta(inizio, fine):
            if float(inizio) <= 0 and float(fine) >= 1:
                barra.grid_remove()
            else:
                barra.grid()
            barra.set(inizio, fine)
        return imposta

    # ---- finestre del menu ? ----
    def finestra_dialogo(titolo):
        d = tk.Toplevel(root, bg=C["sfondo"])
        d.title(titolo)
        d.transient(root)
        d.bind("<Escape>", lambda e: d.destroy())
        return d

    def mostra_dialogo(d, larg, alt):
        larg = min(larg, root.winfo_screenwidth() - 40)
        alt = min(alt, root.winfo_screenheight() - 80)
        root.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - larg) // 2
        y = root.winfo_rooty() + (root.winfo_height() - alt) // 2
        d.geometry(f"{larg}x{alt}+{max(0, x)}+{max(0, y)}")
        d.wait_visibility()
        d.grab_set()
        d.focus_set()

    def pulsante_chiudi(d):
        barra = tk.Frame(d, bg=C["sfondo"], padx=px(16), pady=px(12))
        barra.pack(side="bottom", fill="x")
        ttk.Button(barra, text="Chiudi", style="Primario.TButton",
                   command=d.destroy).pack(side="right")
        return barra

    def mostra_info():
        d = finestra_dialogo("Info")
        d.resizable(False, False)
        cima = tk.Frame(d, bg=C["testata"], padx=px(20), pady=px(14))
        cima.pack(side="top", fill="x")
        etichetta(cima, C["testata"], "#ffffff", 15, "bold",
                  text="Dipendenze Python").pack(fill="x")
        etichetta(cima, C["testata"], C["testata2"], 10,
                  text=f"Versione {VERSIONE}").pack(fill="x")
        pulsante_chiudi(d)
        corpo = etichetta(
            d, C["sfondo"], C["testo"], 10,
            text="Elenca le dipendenze da installare per un file Python,\n"
                 "su Windows e Linux. Il file analizzato non viene eseguito.\n\n"
                 f"Copyright © 2026 {AUTORE}\n"
                 "Software libero con licenza GNU GPL versione 2,\n"
                 "distribuito senza alcuna garanzia.")
        corpo.pack(fill="both", expand=True, padx=px(20), pady=(px(14), 0))
        d.update_idletasks()
        mostra_dialogo(d, max(px(440), d.winfo_reqwidth()), d.winfo_reqheight())

    def mostra_licenza():
        try:
            licenza = (Path(__file__).resolve().parent / "LICENSE").read_text(
                encoding="utf-8")
        except (OSError, UnicodeError):
            licenza = ("File LICENSE non trovato nella cartella del programma.\n\n"
                       "Testo della GNU GPL versione 2:\n"
                       "https://www.gnu.org/licenses/old-licenses/gpl-2.0.html")
        d = finestra_dialogo("Licenza GNU GPL-2")
        pulsante_chiudi(d)
        area = cornice(d)
        area.pack(side="top", fill="both", expand=True, padx=px(16), pady=(px(16), 0))
        scorri = ttk.Scrollbar(area, orient="vertical")
        scorri.pack(side="right", fill="y")
        t = tk.Text(area, wrap="word", font=(mono, 10), bg=C["carta"], fg=C["testo"],
                    relief="flat", bd=0, highlightthickness=0, padx=px(12),
                    pady=px(10), width=1, height=1, yscrollcommand=scorri.set)
        scorri.configure(command=t.yview)
        t.pack(side="left", fill="both", expand=True)
        t.insert("1.0", licenza)
        t.configure(state="disabled")
        mostra_dialogo(d, px(720), px(560))

    def esci(_evento=None):
        root.destroy()

    # ---- barra dei menu ----
    # (su Windows la barra usa i colori di sistema)
    aspetto_menu = dict(bg=C["carta"], fg=C["testo"], activebackground=C["scelta"],
                        activeforeground=C["testo"], font=(base, 10), bd=0,
                        activeborderwidth=0)
    barra_menu = tk.Menu(root, **aspetto_menu)
    menu_file = tk.Menu(barra_menu, tearoff=0, **aspetto_menu)
    menu_file.add_command(label="Esci", accelerator="Ctrl+Q", command=esci)
    menu_aiuto = tk.Menu(barra_menu, tearoff=0, **aspetto_menu)
    menu_aiuto.add_command(label="Info", command=mostra_info)
    menu_aiuto.add_command(label="Licenza GNU GPL-2", command=mostra_licenza)
    barra_menu.add_cascade(label="File", menu=menu_file)
    barra_menu.add_cascade(label="?", menu=menu_aiuto)
    root.configure(menu=barra_menu)
    root.bind_all("<Control-q>", esci)

    # ---- testata ----
    testata = tk.Frame(root, bg=C["testata"], padx=px(20), pady=px(14))
    testata.pack(side="top", fill="x")
    pulsante_apri = ttk.Button(testata, text="Apri file…", style="Primario.TButton")
    pulsante_apri.pack(side="right")
    titoli_box = tk.Frame(testata, bg=C["testata"])
    titoli_box.pack(side="left", fill="x", expand=True)
    etichetta(titoli_box, C["testata"], "#ffffff", 17, "bold",
              text="Dipendenze Python").pack(fill="x")
    etichetta(titoli_box, C["testata"], C["testata2"], 10,
              textvariable=nome_file, width=1).pack(fill="x")

    # ---- riquadri con i conteggi ----
    schede = tk.Frame(root, bg=C["sfondo"], padx=px(14), pady=px(12))
    schede.pack(side="top", fill="x")
    numeri = {}
    for i, (chiave, titolo, colore) in enumerate((
            ("totale", "Dipendenze", C["blu"]), ("mancanti", "Mancanti", C["rosso"]),
            ("presenti", "Installate", C["verde"]), ("facoltative", "Facoltative", C["ambra"]))):
        schede.columnconfigure(i, weight=1, uniform="scheda")
        box = cornice(schede)
        box.grid(row=0, column=i, sticky="nsew", padx=px(6))
        tk.Frame(box, bg=colore, width=px(5)).pack(side="left", fill="y")
        numeri[chiave] = etichetta(box, C["carta"], colore, 20, "bold", text="–")
        numeri[chiave].pack(side="left", padx=(px(14), px(10)), pady=px(6))
        etichetta(box, C["carta"], C["tenue"], 10, text=titolo).pack(side="left")

    # le parti in basso si impacchettano prima, per non essere mai tagliate
    fondo = tk.Frame(root, bg=C["sfondo"], padx=px(20), pady=px(12))
    fondo.pack(side="bottom", fill="x")

    barra_cmd = tk.Frame(fondo, bg=C["sfondo"])
    barra_cmd.pack(fill="x")
    etichetta(barra_cmd, C["sfondo"], C["testo"], 11, "bold",
              text="Installazione").pack(side="left", padx=(0, px(14)))
    for s in ("Windows", "Linux"):
        ttk.Radiobutton(barra_cmd, text=s, value=s, variable=sistema,
                        style="Segmento.TRadiobutton",
                        command=lambda: aggiorna_comandi()).pack(side="left")
    for testo_casella, var in (("Includi facoltative", opzionali),
                               ("Solo mancanti", solo_mancanti)):
        ttk.Checkbutton(barra_cmd, text=testo_casella, variable=var,
                        style="Scheda.TCheckbutton",
                        command=lambda: aggiorna_comandi()).pack(side="right", padx=(px(14), 0))

    riquadro_codice = tk.Frame(fondo, bg=C["codice"])
    riquadro_codice.pack(fill="x", pady=px(8))
    riquadro_codice.columnconfigure(0, weight=1)
    scorri_cmd = ttk.Scrollbar(riquadro_codice, orient="vertical")
    scorri_cmd.grid(row=0, column=1, sticky="ns")
    testo = tk.Text(riquadro_codice, height=4, width=1, wrap="word", font=(mono, 10),
                    bg=C["codice"], fg=C["codice2"], relief="flat", bd=0,
                    highlightthickness=0, padx=px(14), pady=px(10),
                    selectbackground=C["blu"], selectforeground="#ffffff",
                    yscrollcommand=a_scomparsa(scorri_cmd))
    scorri_cmd.configure(command=testo.yview)
    testo.grid(row=0, column=0, sticky="ew")
    testo.tag_configure("commento", foreground="#8fa0bd")

    azioni = tk.Frame(fondo, bg=C["sfondo"])
    azioni.pack(fill="x")
    pulsante_copia = ttk.Button(azioni, text="Copia comandi", style="Primario.TButton")
    pulsante_copia.pack(side="right")
    pulsante_salva = ttk.Button(azioni, text="Salva requirements.txt…",
                                style="Secondario.TButton")
    pulsante_salva.pack(side="right", padx=px(8))
    etichetta(azioni, C["sfondo"], C["tenue"], 9,
              text=f"Controllo eseguito con Python {sys.version.split()[0]}").pack(side="left")

    sotto = tk.Frame(root, bg=C["sfondo"], padx=px(20))
    sotto.pack(side="bottom", fill="x", pady=(px(6), 0))
    for var, colore in ((dettaglio, C["testo"]), (info, C["tenue"])):
        riga_info = etichetta(sotto, C["sfondo"], colore, 9, textvariable=var, width=1)
        riga_info.pack(fill="x")
        adatta_testo(riga_info)

    # ---- tabella ----
    centro = cornice(root)
    centro.pack(side="top", fill="both", expand=True, padx=px(20))
    colonne = ("stato", "modulo", "pip", "apt", "tipo", "note")
    intestazioni = ("Stato", "Import", "Pacchetto pip", "Pacchetto apt", "Tipo", "Note")
    tabella = ttk.Treeview(centro, columns=colonne, show="headings", height=4,
                           selectmode="browse")
    for c, t, w in zip(colonne, intestazioni, (115, 125, 145, 145, 105, 200)):
        tabella.heading(c, text=t, anchor="w")
        tabella.column(c, width=px(w), minwidth=px(80), anchor="w", stretch=(c == "note"))
    centro.rowconfigure(0, weight=1)
    centro.columnconfigure(0, weight=1)
    verticale = ttk.Scrollbar(centro, orient="vertical", command=tabella.yview)
    tabella.configure(yscrollcommand=a_scomparsa(verticale))
    tabella.grid(row=0, column=0, sticky="nsew")
    verticale.grid(row=0, column=1, sticky="ns")
    tabella.tag_configure("pari", background=C["riga"])
    tabella.tag_configure("manca", foreground=C["rosso"])
    tabella.tag_configure("facoltativa", foreground=C["ambra"])
    tabella.tag_configure("presente", foreground=C["verde"])

    # messaggio al centro quando la tabella è vuota
    vuoto = etichetta(centro, C["carta"], C["tenue"], 12)

    def mostra_vuoto(messaggio):
        vuoto.configure(text=messaggio, justify="center", anchor="center")
        vuoto.place(relx=0.5, rely=0.58, anchor="center")

    # rotella che gira sopra la tabella durante l'analisi
    attesa = tk.Frame(centro, bg=C["carta"])
    gruppo = tk.Frame(attesa, bg=C["carta"])
    gruppo.place(relx=0.5, rely=0.5, anchor="center")
    lato, spessore = px(54), px(6)
    rotella = tk.Canvas(gruppo, width=lato, height=lato, bg=C["carta"],
                        highlightthickness=0)
    rotella.pack()
    riquadro = (spessore, spessore, lato - spessore, lato - spessore)
    rotella.create_oval(*riquadro, outline=C["bordo"], width=spessore)
    arco = rotella.create_arc(*riquadro, start=90, extent=100, style="arc",
                              outline=C["blu"], width=spessore)
    etichetta(gruppo, C["carta"], C["tenue"], 11,
              text="Analisi in corso…").pack(pady=(px(8), 0))

    def gira():
        if lavoro["attivo"] and lavoro["comparsa"] is not None:
            lavoro["angolo"] = (lavoro["angolo"] - 10) % 360
            rotella.itemconfigure(arco, start=lavoro["angolo"])
            root.after(25, gira)

    def occupato(attivo):
        lavoro["attivo"] = attivo
        pulsante_apri.state(["disabled" if attivo else "!disabled"])
        root.configure(cursor="watch" if attivo else "")
        if attivo:
            lavoro["comparsa"] = None
            pulsante_copia.state(["disabled"])
            pulsante_salva.state(["disabled"])
        else:
            attesa.place_forget()

    def mostra_rotella():
        lavoro["comparsa"] = time.monotonic()
        attesa.place(x=0, y=0, relwidth=1, relheight=1)
        attesa.lift()
        gira()

    def aggiorna_comandi():
        scelte = seleziona(risultato["dip"], solo_mancanti.get(), opzionali.get())
        testo.configure(state="normal")
        testo.delete("1.0", "end")
        if percorso.get():
            for riga in comandi(scelte, sistema.get() == "Windows").splitlines(True):
                commento = riga.startswith(("#", "REM "))
                testo.insert("end", riga, "commento" if commento else "")
        else:
            testo.insert("end", "# qui compariranno i comandi di installazione", "commento")
        testo.configure(state="disabled")
        attivo = "!disabled" if percorso.get() and not lavoro["attivo"] else "disabled"
        pulsante_copia.state([attivo])
        pulsante_salva.state([attivo])

    def carica(nome):
        if lavoro["attivo"]:
            return
        esito = {}

        def in_parallelo():  # qui non si deve toccare la finestra
            try:
                esito["dati"] = analizza(nome)
            except Exception as e:
                esito["errore"] = e

        inizio = time.monotonic()
        occupato(True)
        filo = threading.Thread(target=in_parallelo, daemon=True)
        filo.start()

        def controlla():
            adesso, comparsa = time.monotonic(), lavoro["comparsa"]
            # la rotella compare solo se l'analisi supera 0,4 secondi
            if filo.is_alive() and comparsa is None and adesso - inizio >= RITARDO_ROTELLA:
                mostra_rotella()
                comparsa = lavoro["comparsa"]
            # una volta comparsa resta almeno mezzo secondo, per non lampeggiare
            if filo.is_alive() or (comparsa is not None and adesso - comparsa < 0.5):
                root.after(40, controlla)
                return
            occupato(False)
            if "errore" in esito:
                aggiorna_comandi()
                messagebox.showerror(
                    "Errore", f"Impossibile analizzare il file:\n{esito['errore']}")
                return
            mostra_risultato(nome, *esito["dati"])

        controlla()

    def mostra_risultato(nome, dip, standard, locali, avvisi):
        percorso.set(str(Path(nome).resolve()))
        nome_file.set(percorso.get())
        risultato["dip"] = dip
        tabella.delete(*tabella.get_children())
        for i, d in enumerate(dip):
            if d["installato"]:
                segno, colore = "✔  Installata", "presente"
            elif d["obbligatorio"]:
                segno, colore = "✖  Manca", "manca"
            else:
                segno, colore = "○  Manca", "facoltativa"
            tabella.insert("", "end", iid=str(i), values=(
                segno, d["modulo"], d["pip"] or "-", d["apt"] or "-",
                "Obbligatoria" if d["obbligatorio"] else "Facoltativa", d["note"]),
                tags=(colore, "pari") if i % 2 else (colore,))
        presenti = sum(d["installato"] for d in dip)
        for chiave, valore in (("totale", len(dip)), ("mancanti", len(dip) - presenti),
                               ("presenti", presenti),
                               ("facoltative", sum(not d["obbligatorio"] for d in dip))):
            numeri[chiave].configure(text=str(valore))
        if dip:
            vuoto.place_forget()
            dettaglio.set("Seleziona una riga per vedere i dettagli.")
        else:
            mostra_vuoto("Nessuna dipendenza esterna rilevata")
            dettaglio.set("")
        righe = [f"Moduli locali: {', '.join(locali) or '-'}",
                 f"Libreria standard: {', '.join(standard) or '-'}"]
        righe += [f"Attenzione: {a}" for a in avvisi]
        info.set("\n".join(righe))
        aggiorna_comandi()

    def mostra_dettaglio(_evento=None):
        scelta = tabella.selection()
        if not scelta:
            return
        d = risultato["dip"][int(scelta[0])]
        dove = ", ".join(d["dove"][:5])
        if len(d["dove"]) > 5:
            dove += f" e altri {len(d['dove']) - 5}"
        dettaglio.set(f"{d['modulo']}  •  importato in: {dove}"
                      + (f"  •  {d['note']}" if d["note"] else ""))

    def scegli(_evento=None):
        if lavoro["attivo"]:
            return
        nome = filedialog.askopenfilename(
            title="Scegli un file Python",
            filetypes=[("File Python", "*.py *.pyw"), ("Tutti i file", "*")])
        if nome:
            carica(nome)

    def copia():
        root.clipboard_clear()
        root.clipboard_append(testo.get("1.0", "end-1c"))
        pulsante_copia.configure(text="✔  Copiato")
        root.after(1500, lambda: pulsante_copia.configure(text="Copia comandi"))

    def salva():
        nome = filedialog.asksaveasfilename(
            title="Salva requirements.txt", initialfile="requirements.txt",
            initialdir=str(Path(percorso.get()).parent), defaultextension=".txt")
        if not nome:
            return
        if Path(nome).resolve() == Path(percorso.get()):
            messagebox.showerror("Errore", "Non sovrascrivo il file analizzato.")
            return
        try:
            Path(nome).write_text(requirements(
                seleziona(risultato["dip"], False, opzionali.get())), encoding="utf-8")
        except OSError as e:
            messagebox.showerror("Errore", str(e))

    pulsante_apri.configure(command=scegli)
    pulsante_copia.configure(command=copia)
    pulsante_salva.configure(command=salva)
    tabella.bind("<<TreeviewSelect>>", mostra_dettaglio)
    root.bind("<Control-o>", scegli)

    mostra_vuoto("Premi «Apri file…» (Ctrl+O)\nper analizzare un programma Python")
    aggiorna_comandi()
    if file_iniziale:
        root.after(100, lambda: carica(file_iniziale))
    root.mainloop()


def main():
    # facoltativo: file passato all'avvio (es. trascinato sul programma)
    interfaccia(sys.argv[1] if len(sys.argv) > 1 else None)


if __name__ == "__main__":
    main()
